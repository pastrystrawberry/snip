# Backend Code Review Interview: Snip

An SDE-3 interview guide for probing whether a candidate can reason about this
backend beyond naming framework features. It is intentionally backend-only.
Questions refer to the current FastAPI, SQLAlchemy, PostgreSQL, OAuth, and
authentication implementation in `app/`.

## How to run the interview

- Ask the primary question first. Let the candidate inspect the relevant code
  and explain the current behavior before asking for a redesign.
- Use the follow-ups to test whether they can reason through threat models,
  failure modes, race conditions, data invariants, and operational constraints.
- Do not reward confident answers that overlook what the code actually does.
- A strong candidate distinguishes an immediate bug from a design trade-off,
  proposes a test, and prioritizes a safe incremental correction.
- The answers below are interviewer notes, not a script that must be recited.

## 1. Trace the Google OAuth sign-in from start to finish

**Question:** Walk me through a returning Google user's sign-in from
`GET /auth/google/login` to a usable Snip API session. Which system owns each
step, and where does the app trust data?

**Answer key:**

1. `/auth/google/login` checks that the Google client ID and secret are present,
   then Authlib creates an authorization redirect. It uses
   `GOOGLE_REDIRECT_URI`, or derives the callback from `FRONTEND_URL`.
2. Google authenticates the user and redirects to `/auth/google/callback`.
   Authlib's `authorize_access_token` handles the authorization-code exchange
   and validates the OAuth transaction, including the state associated with
   the Starlette session.
3. The callback reads the OIDC `userinfo` claim set. It requires `sub`,
   `email`, and `email_verified`; `sub` is the provider's stable identity key.
4. It looks up `OAuthAccount` by `(provider="google",
   provider_user_id=sub)`. For a linked user it verifies that the user and
   tenant are active.
5. Instead of putting bearer tokens in a redirect URL, it creates a random
   five-minute handoff value, stores only its SHA-256 hash in `AuthSession`,
   and puts the raw handoff value in the signed Starlette session cookie.
6. It redirects the browser back to the frontend with a non-secret status
   marker. The frontend calls `POST /auth/google/session`; the backend consumes
   the cookie value, finds and revokes the handoff row, and issues the normal
   access/refresh-token pair via `create_user_session`.
7. API requests use the access JWT. The refresh token is opaque and stored
   server-side as a hash.

The OAuth provider proves an identity; Snip must separately decide whether
that identity maps to a local user and whether that user is currently
authorized. The trusted external identifier is the pair `(provider, sub)`,
not an email address supplied by the browser.

**Follow-ups to grill:**

- Why should `sub` be preferred over email as the permanent account key?
- What should happen if the Google email changes after account creation?
- What is protected by OAuth `state`; what is protected by OIDC `nonce`?
- What if an attacker sends a callback without completing `/login`?
- How would you make this flow work behind a reverse proxy without trusting an
  arbitrary `Host` header?

**Listen for:** protocol-level understanding, the difference between
authentication and local authorization, and separation of provider identity
from application identity.

## 2. Find the Google OAuth account-linking and registration risks

**Question:** Review `complete_google_registration`. What invariants should
hold when creating a tenant, the first admin, and the OAuth account? Which
ones are not fully enforced by the current handler?

**Answer key:**

Creation must be an atomic transaction. A successful operation should create
exactly one tenant, one admin user belonging to that tenant, and one OAuth
account linking the user to the verified Google `sub`. A failure at any point
must leave none of those partial rows committed. The current handler uses
`flush()` for intermediate IDs and eventually calls `create_user_session`,
which commits the session and all pending rows together; its `IntegrityError`
path rolls back.

The handler checks for a duplicate provider identity and duplicate email
before insertion, and the database has a unique constraint on
`(provider, provider_user_id)`. Those application checks improve messages but
do not replace constraints: simultaneous requests can both pass a pre-check.
The tenant's unique domain constraint and OAuth unique constraint are the
final arbiters under races. Email itself does not have a database uniqueness
constraint in the shown `User` model, so concurrent registrations may still
create duplicate email accounts unless that invariant is added at the schema
level.

A more serious business invariant is that the requested tenant domain should
be justified by the Google identity. The current handler normalizes
`data.domain_name` and checks whether another tenant already uses it, but it
does not check that the verified Google email's domain equals the requested
domain. A user with a verified personal address could claim an unrelated
company domain if it is unclaimed. The check should compare canonicalized
email domain to the requested domain (and possibly require domain ownership
verification for stronger guarantees).

Other improvements include normalizing all identity fields consistently,
using database transactions explicitly, handling uniqueness races without
leaking internals, and avoiding broad exception handling that hides the
failure cause from logs.

**Follow-ups:**

- Why can `SELECT ... WHERE email = ?` followed by `INSERT` not enforce
  uniqueness under concurrency?
- What DB constraints should exist for `User.email`, provider identity, and
  tenant domain?
- How would you test two concurrent requests attempting the same sign-up?
- Is a verified mailbox proof of control of every domain the user types?

## 3. Is the OAuth handoff really single-use?

**Question:** The Google handoff is stored in the `AuthSession` table. Trace
how `/auth/google/session` consumes it, then inspect `/auth/refresh`. Is there
any way the handoff row can be used as more than a handoff?

**Answer key:**

The intended behavior is a short-lived, single-use exchange: a random
high-entropy handoff is stored in the signed session cookie; its hash is stored
in a row; `/session` locks that row, checks it is unrevoked and unexpired,
revokes it, then creates a normal session.

However, the same table and `refresh_token_hash` column represent both
handoffs and refresh-token sessions. `/auth/refresh` accepts any valid,
unexpired, unrevoked row in that table. Therefore the raw handoff value also
matches the refresh-token lookup and can be exchanged through `/auth/refresh`
before the five-minute expiry. It is not type-separated from a refresh token.
The session endpoint's row lock does not protect the refresh endpoint, which
does not lock or mark the handoff as consumed. A replay/race can undermine the
single-use property.

A robust design gives handoffs their own table and purpose-specific endpoint,
or adds a token/session type and enforces it in every endpoint. Consumption
should be atomic (conditional `UPDATE ... WHERE used_at IS NULL AND expires_at
> now RETURNING ...`, or an equivalent locked transaction), and the code
should not be accepted by refresh-token logic. Keep only a hash at rest and
avoid logging the raw code. Add a test proving a handoff cannot refresh and a
test for simultaneous consume attempts.

**Follow-ups:**

- Is `SELECT ... FOR UPDATE` sufficient if another code path doesn't acquire a
  compatible lock?
- What isolation level does the database use, and what property does the
  transaction actually guarantee?
- How would you handle the case where the DB commits consumption but the
  response is lost?

## 4. Explain the access JWT and the opaque refresh token

**Question:** Why does Snip have both an access JWT and a refresh token? What
claims are included in the access token, and which state remains in the
database?

**Answer key:**

`create_access_token` signs a JWT with `sub` (user ID), `tenant_id`, `role`,
and `exp`. It is short-lived (30 minutes by default). `get_current_user`
verifies the signature and expiry, parses the IDs, then loads the user and
tenant from the database and checks they remain active. This DB lookup allows
deactivation to take effect even before the JWT expires.

The refresh token is a cryptographically random opaque string. Only its
SHA-256 hash is stored in `AuthSession`, with user, expiry, and revocation
state. The client presents the raw token to `/auth/refresh`; the backend hashes
it, validates the session and active user/tenant, then rotates the refresh
token and returns a new access token.

The split limits how long a stolen access token works and permits server-side
session revocation. A signed JWT is not encrypted; never put secrets or
sensitive personal information in it. A trade-off here is that embedding role
in the JWT is redundant because `get_current_user` fetches the user. If
authorization uses only the database-loaded user role, role changes apply
immediately; if code trusts the JWT role, stale authorization can persist.

**Follow-ups:**

- What is the effect of rotating the JWT signing key?
- What is the effect of changing a user's role while their JWT is still valid?
- Why is a random refresh token stored as SHA-256 hash, while passwords use
  bcrypt?
- What claims should be checked in addition to signature and `exp` in a
  larger multi-service system (`iss`, `aud`, `iat`, `jti`)?

## 5. Critique refresh-token rotation under concurrency and replay

**Question:** Review `/auth/refresh`. What happens if a client submits the same
refresh token twice concurrently? What should happen if an old rotated token
is replayed?

**Answer key:**

The handler finds a session by token hash and checks revoked/expiry and
account status, then overwrites the hash with a new token. It does not lock the
row or use a conditional update. Concurrent requests can both read the old
hash and both mint a result; the final DB write wins, so one returned refresh
token may already be invalid. A client can see intermittent sign-outs.

Rotation should be atomic. One approach is a transaction with
`SELECT ... FOR UPDATE`; another is a compare-and-swap `UPDATE` matching the
old hash and expected active state, requiring exactly one updated row. A
session family or token-generation identifier can support reuse detection:
if an already-rotated token is replayed, revoke the token family or all
sessions, depending on the risk policy. Reuse detection is only possible if
the system retains enough state to distinguish a replay from a random invalid
token.

The code currently replaces the one hash in place, which makes the current
token invalid after rotation but doesn't record its lineage or identify reuse.
Operational concerns include retry semantics, lost responses, multiple app
tabs, and synchronized clients.

**Follow-ups:**

- Which API contract should a client use after a network timeout where the
  server may have committed rotation?
- Would you store a token-family ID or one row per token generation?
- How do you keep retries safe without making refresh tokens reusable?

## 6. What does logout mean in this design?

**Question:** Does `POST /auth/logout` invalidate the current access JWT? What
is the exact effect of the implementation, and what would you change?

**Answer key:**

Logout requires a valid access token via `get_current_user`, receives a
refresh token in the request body, hashes it and revokes a matching active
`AuthSession` for that user. It does not revoke the access JWT itself. The
JWT remains cryptographically valid until expiry, but every protected request
loads the user and tenant; there is no session-ID or token-version check in
the JWT, so the revoked refresh session doesn't make the access token invalid.

Possible designs:

- Accept the short residual access-token window and document logout as
  refresh-session revocation.
- Include a session ID (`sid`) in access tokens and check session state on
  protected requests (more DB/cache work).
- Maintain a token version or revocation list, with its own consistency and
  storage costs.

Also consider whether the refresh token belongs in the logout request body or
is tied to the authenticated session; the endpoint does bind revocation to the
current user, which prevents revoking another user's token.

**Follow-ups:** Should logout be idempotent? What status should an already
revoked session return? How should “log out all devices” differ from a
single-session logout?

## 7. Password-reset flow: enumeration, hashing, and abuse controls

**Question:** Compare the OTP and magic-link reset paths in
`password_reset.py`. What security properties are implemented, and what is
missing for production?

**Answer key:**

Both paths return the same generic message for unknown/inactive users, which
reduces direct account enumeration. Before creating a new request, the handler
marks the user's earlier unused requests as used. OTPs are six decimal digits;
magic links use `secrets.token_urlsafe(32)`. The database stores SHA-256 hashes
only. Both expire after ten minutes. The consume endpoint hashes the submitted
token, filters for unused and unexpired records, locks the row, changes the
password, marks the reset row used, revokes active refresh sessions, and commits
those changes together.

The OTP has only one million possibilities. A plain SHA-256 hash is fast to
brute-force after a database leak; online guessing also needs a strict attempt
limit. Add per-account and per-IP rate limits, attempt counters/lockout or
challenge policy, delivery throttles, monitoring, and possibly a keyed HMAC
for short OTP hashes. Return consistent status/body/timing where practical.
The high-entropy link token is much less vulnerable to offline guessing, but
still needs rate limits and leakage controls: query strings can land in browser
history, reverse-proxy logs, analytics, and `Referer` headers. A fragment or
dedicated exchange flow, `Referrer-Policy: no-referrer`, and prompt removal
from the URL can help.

The request rows are not explicitly deleted after expiration; add cleanup and
indexes appropriate to access patterns. SMTP delivery is a background task;
a database commit can succeed while email fails. A durable outbox/retry
mechanism is preferable for reliable delivery. Do not log codes or link tokens.
Also check whether every authentication session, including special-purpose
handoffs, is safe to revoke as part of password reset.

**Follow-ups:**

- Why does constant-time comparison matter or not matter for a DB lookup by
  fixed hash?
- How would you avoid the “email queued but DB row missing” or “DB row exists,
  email failed” consistency gap?
- What should the API return if SMTP is down without leaking whether the
  account exists?
- How do you test expiry boundaries and exactly-once token consumption?

## 8. Is the reset consume transaction concurrency-safe?

**Question:** The reset endpoint uses `with_for_update()`. Explain what it
prevents, what it does not prevent, and what should be atomic with password
change.

**Answer key:**

The row lock is intended to prevent two concurrent requests from both
consuming the same reset row. The filter also checks unused and unexpired
before selection. Under a database that honors row locks, the second request
should wait and then see the row as used after the first commit, depending on
transaction isolation and query behavior.

The password update, marking the reset row used, and revoking the user's
active refresh sessions must commit in one transaction. The current code does
that. The code should be tested against the actual PostgreSQL backend; SQLite
unit tests won't faithfully reproduce `FOR UPDATE` semantics. A conditional
update that claims the token and checks the affected-row count is another
clear, portable design where supported.

The exception handling in the transaction catches any `Exception`, rolls back,
and converts it to a generic 500. That prevents partial commits, but broad
catches should be logged with a correlation ID and should not hide programmer
errors from observability.

**Follow-ups:** What if password hashing is expensive while holding a DB lock?
Would you validate and hash before acquiring the lock, and what race would
remain? How would you keep the request idempotent after a lost response?

## 9. Find the multi-tenant security boundary

**Question:** Explain how the backend prevents a user from reading or mutating
another tenant's data. Trace one URL read or workspace member request.

**Answer key:**

`get_current_user` validates the JWT, loads the user constrained by both user
ID and tenant ID, then verifies that user and tenant are active. Routes should
derive tenant scope from that trusted database-loaded user, not accept a
tenant ID from an untrusted request body.

For example, URL lookup filters by both UID and `current_user.tenant_id`, then
checks membership of the URL's workspace. The workspace-member endpoint first
loads the workspace scoped to the current tenant, then permits either a member
of that workspace or an admin/coordinator to list its members. It joins
membership and user rows using tenant IDs, further reducing cross-tenant
confusion.

The database also uses composite foreign keys such as `(user_id, tenant_id)`
and `(workspace_id, tenant_id)` so a URL or membership cannot point to an
entity in a different tenant, even if application code makes a mistake.
These are defense-in-depth; route checks are still needed to prevent
unauthorized access within the same tenant.

Candidate should suggest centralizing policy helpers or repository scoping
without weakening explicit checks, and testing cross-tenant IDs for every
resource endpoint. IDs are not secrets; authorization must not depend on their
being hard to guess.

**Follow-ups:**

- What would happen if a route loads `URL` by `uid` alone?
- Why is tenant filtering not sufficient for workspace-scoped records?
- How can a background job preserve the same tenant boundary?
- How would you design negative authorization tests?

## 10. Separate role authorization from resource authorization

**Question:** What is the difference between checking a user's role and
checking their access to a specific workspace? Does this code consistently
enforce both?

**Answer key:**

Role-based authorization answers “what kind of action may this principal
perform?” Resource-based authorization answers “may this principal perform it
on this specific object?” The implementation uses dependencies such as
`require_admin` and `require_workspace_creator` for role checks, then checks
tenant ownership and workspace membership in routes.

Those are separate dimensions. A coordinator may create a workspace but may
not automatically be a member of every workspace for every route. The
workspace listing intentionally shows all tenant workspaces to admins and
coordinators, while ordinary users see only memberships. URL creation requires
workspace membership even for elevated roles. Whether that behavior is
intended should be explicit and consistent.

A good policy matrix should define actions (list, read, create, update,
deactivate, add/remove member) against roles and resource state. The candidate
should inspect every endpoint in the family rather than assuming a dependency
on one route protects sibling routes. In this code, link create/update/delete
deny viewers; update/delete also limit non-elevated users to their own links.

**Follow-ups:** What status should be returned for “resource doesn't exist”
versus “resource exists but user can't access it”? What information leaks from
that choice? Which routes risk inconsistent policy?

## 11. Why use composite foreign keys for tenant integrity?

**Question:** Explain the composite foreign keys in `WorkspaceMember` and
`URL`. What invariant do they encode, and what limitations remain?

**Answer key:**

`WorkspaceMember` references `(workspace_id, tenant_id)` to
`workspaces(id, tenant_id)` and `(user_id, tenant_id)` to
`users(id, tenant_id)`. It also binds `added_by` to a user in the same tenant.
The URL model similarly constrains its user and workspace to the same tenant.
The referenced `(id, tenant_id)` pairs have unique constraints to satisfy
relational database requirements for composite references. This makes
cross-tenant associations impossible at the database layer.

The constraints don't decide whether the actor is allowed to create the
association, whether the user is active, or whether the workspace is active.
Those are authorization/business rules. The schema also needs indexes aligned
with joins and uniqueness; uniqueness on `(workspace_id, user_id)` prevents
duplicate membership, while tenant columns may be needed in additional
indexes for query plans.

**Follow-ups:** What happens if a tenant is deleted? What `ON DELETE` policy
would be appropriate for each relationship? Why should the DB be the final
authority for uniqueness?

## 12. Analyze races in workspace membership and user creation

**Question:** `add_workspace_member` first checks for a membership, then
inserts. Is it race-safe? How should it behave if two requests add the same
person at once?

**Answer key:**

The pre-check gives a friendly 409 in the common case, but two transactions
can both observe no row and both insert. The database unique constraint on
`(workspace_id, user_id)` prevents duplicate persisted memberships, but one
request will raise `IntegrityError`. The route currently does not catch that
exception, so the loser may return a 500 rather than the intended 409.

Keep the unique constraint and handle the expected constraint violation
specifically after rollback, or use a database-native insert-on-conflict
operation. Avoid swallowing unrelated integrity failures as “already a
member.” A similar pre-check race exists for tenant domains and OAuth
identities. Email uniqueness is not established by the current `User` model,
so that should be added if globally unique email is a required invariant.

**Follow-ups:** What makes an upsert idempotent? Why should we not catch every
`IntegrityError` and return “already exists”? What integration test would
exercise the race?

## 13. Review the short-link creation algorithm

**Question:** The URL endpoint generates a seven-character alias from letters
and digits, or accepts a custom alias. Evaluate collision handling,
concurrency, abuse, and scalability.

**Answer key:**

The generated ID uses `secrets.choice`, which is appropriate for unpredictable
aliases. Seven base-62 characters yield about `62^7` possible strings, but
collision probability rises with the number of generated aliases (birthday
bound). The current loop checks whether an ID exists and retries, but two
requests can generate/check the same free ID concurrently. The unique DB
constraint on `uid` is necessary; the loser should catch that specific
violation and retry within a bounded attempt count. Unbounded retry loops or a
database outage can hang requests.

Custom aliases need normalization and a strict allowed-character/length
policy to avoid ambiguous, abusive, or route-conflicting slugs. The code checks
existing alias globally, and `uid` is globally unique; decide whether that is
the intended namespace. Add rate limits, abuse reporting/blocklists, phishing
controls, and a plan for capacity and alias allocation.

Input URL validation should restrict schemes to `http` and `https` unless
other schemes are intentionally supported. A shortener is an open redirect by
design, but allowing `javascript:` or dangerous schemes creates avoidable
abuse. Validate at creation and consider how redirects interact with browser
security.

**Follow-ups:** How do you calculate expected collisions at a given scale?
When would you move to pre-generated IDs or a dedicated sequence? Should an
alias remain reserved after deactivation/deletion?

## 14. Is click counting correct under load?

**Question:** `redirect_url` increments `clicks_count`, inserts a
`URLClick`, commits, then returns a 302. What correctness and latency problems
do you see?

**Answer key:**

The Python read-modify-write (`url.clicks_count += 1`) can lose increments if
two requests load the same old count and both write old+1. Use an atomic SQL
increment (`UPDATE urls SET clicks_count = clicks_count + 1`) or derive counts
from click events. The click event insert and counter update should be in one
transaction if the count is meant to equal recorded events. At high traffic,
writing analytics synchronously adds latency and can make redirects fail when
analytics storage is unhealthy.

Alternatives include an append-only event queue and asynchronous aggregation,
with defined delivery guarantees and eventual consistency. If each click must
be durable before redirect, persist synchronously but tune indexes and
connection capacity. The handler stores raw referrer and user agent; retention,
privacy, size limits, and data minimization must be considered. Country is
always `None` today.

The redirect is `302` (temporary). It checks active and expiry state first.
Depending on whether the short URL is intended to be stable, `302` versus `307`
or a permanent redirect affects caching and HTTP method preservation. For a
shortener, `GET` redirects are expected; caching should be deliberate because
cached redirects bypass click accounting.

**Follow-ups:** Is the analytics counter authoritative or a cache? How do you
make event ingestion idempotent? What does a redirect do during a queue
outage?

## 15. Review analytics query complexity and data exposure

**Question:** `get_url_analytics` loads every click row and uses `len(clicks)`
for the total. What are the consequences, and how would you design a scalable
response?

**Answer key:**

This is O(number of clicks) in database reads, network transfer, and Python
memory for a request that only needs a count and possibly a page. Use SQL
`COUNT(*)` for totals and cursor/time-based pagination for individual click
records. Add indexes such as `(url_id, clicked_at)` and enforce tenant access
through the URL lookup and membership check. For large-scale analytics,
consider rollups or an analytics store, but keep the transactional source of
truth and freshness contract clear.

The response schema and endpoint should limit which fields are exposed;
referrer, user agent, and IP-derived location can be sensitive. Apply retention
and aggregation policies and don't return unbounded records.

**Follow-ups:** Offset versus keyset pagination? How would you compute daily
counts across time zones? How do you protect this endpoint from scraping or
expensive queries?

## 16. Password hashing and credential lifecycle

**Question:** Describe the current password hashing implementation and
temporary-password flow. What would you review before shipping it?

**Answer key:**

Passwords are hashed with bcrypt and a generated salt, then verified with
`bcrypt.checkpw`; plaintext should never be persisted. Admin-created members
get a random `token_urlsafe(12)` temporary password, which is hashed and
returned once in the create-user response. The user is marked
`must_change_password=True` with a 24-hour expiry timestamp.

Review bcrypt's configured cost and latency under production load, its maximum
input handling, and whether the chosen library/backend has safe limits.
Temporary credentials must be delivered over an authenticated, TLS-protected
channel and not logged or stored by the frontend. The one-time response should
be clearly handled and should not be retrievable later. Verify that every
password-auth route enforces `must_change_password` and `password_expires_at`;
the shown `login_users` function doesn't enforce either, so the flag may not
actually force a change. There is also no invitation acceptance flow shown
that would let a member set a password before the temporary password expires.

Prefer an invitation with a one-time hashed token and expiry over exposing a
temporary password when product requirements permit. Ensure reset-password
revokes sessions, which the current reset path does.

**Follow-ups:** Why is a salted slow hash appropriate for passwords but not
necessarily a high-entropy refresh token? How do you migrate bcrypt cost
parameters? What happens when a temporary credential expires?

## 17. Error handling and observability in OAuth and auth routes

**Question:** The Google callback catches `HTTPException` and broad
`Exception`, then redirects to a generic frontend error. What is good about
that and what is dangerous?

**Answer key:**

A generic user-facing message avoids exposing internal details or provider
responses, and returning the user to the app is better UX than a traceback.
However, both expected domain errors (e.g. inactive account, existing email)
and unexpected bugs become the same `?oauth=error`. The broad exception path
rolls back but does not log the exception, correlation ID, or sanitized
diagnostic context. That makes debugging production failures difficult.

Keep a generic external response while logging structured internal errors:
request/correlation ID, failure category, provider error code, and safe
context; never log authorization codes, access tokens, secrets, or raw
handoff/reset tokens. Treat expected OAuth errors separately from database
errors and programming errors. Map known conflicts to clear safe status or
user-facing states, and preserve rollback guarantees.

**Follow-ups:** Which fields are safe to log? How would you trace one login
across proxy, app, and provider? What metrics detect a broken callback URI?

## 18. Trace database session lifecycle and transaction boundaries

**Question:** How is a SQLAlchemy `Session` created and closed? When should
handlers commit, flush, rollback, or leave transaction ownership to a service
layer?

**Answer key:**

`get_db` creates a `SessionLocal`, yields it to FastAPI dependency injection,
and closes it in `finally`. A `flush()` sends pending SQL and obtains generated
IDs without committing, allowing related rows to be built in the same
transaction. `commit()` makes all pending changes durable. On failures, a
rollback is required before reusing a session.

Transaction ownership should be deliberate. A service operation that creates
multiple related records should ideally own a clear transaction boundary,
with route handlers translating domain errors into HTTP responses. If a
helper commits internally, callers cannot compose it atomically with later
work. `create_user_session` commits, so in Google registration it also commits
pending tenant/user/OAuth rows; that works as one transaction, but couples
session creation to persistence and deserves explicit tests.

Avoid long-running work (SMTP/network calls) inside open transactions. The
password-reset path commits the reset row before scheduling background email,
which avoids holding a DB transaction open during SMTP but creates a delivery
reliability gap. Use an outbox if delivery must be reliable.

**Follow-ups:** What does `expire_on_commit` do? How should the dependency
react if a handler raised after a partial flush? Which layer owns rollback?

## 19. Review schema constraints and migration safety

**Question:** How would you verify that SQLAlchemy models, migrations, and the
deployed database agree? What risks are present in schema evolution?

**Answer key:**

Models are not the deployed schema; Alembic migration history is. Inspect
`alembic/versions`, run `alembic current`, `alembic history`, and compare
metadata with a generated migration in a disposable environment. Review
generated migrations manually for lock duration, backfills, nullability,
indexes, uniqueness, and downgrade behavior. Test upgrade from a production-like
snapshot and test rollback if supported.

The repo has an initial migration and later migrations for workspaces and
password-reset codes. OAuth accounts and auth sessions appear in the initial
migration; ensure the current model has no un-migrated changes and confirm
composite FK definitions against the actual PostgreSQL schema. A change to a
model alone does not update production. Use expand/migrate/contract for
zero-downtime changes and coordinate application compatibility with old and
new schemas.

**Follow-ups:** How do you add a non-null column to a large table safely?
Would you deploy code before or after the migration? How do you backfill
without a long blocking transaction?

## 20. API validation and status-code semantics

**Question:** What does Pydantic validate here, and what is still business
logic? Review the use of `400`, `401`, `403`, `404`, `409`, and `410`.

**Answer key:**

Pydantic models validate request shape and basic constraints such as email
format, lengths, enum selection (`Literal["otp", "link"]`), and required
fields. They do not prove that a company owns a domain, that a URL scheme is
safe, that a user belongs to a tenant, or that a role permits the operation.
Those are business and authorization checks.

Typical semantics: `400` malformed/invalid operation; `401` missing or invalid
authentication; `403` authenticated but forbidden; `404` resource missing
(sometimes intentionally also used to conceal unauthorized existence); `409`
state/uniqueness conflict; `410` known resource is permanently inactive or
expired. Make these choices consistent and avoid exposing cross-tenant resource
existence through different responses.

For signup, `409` for duplicate email/domain is reasonable; login should use a
generic response for wrong password, missing user, and inactive user to avoid
enumeration. Reset-start should always return a generic success-shaped
response. Validate path/query limits in the schema rather than only manually
where possible.

**Follow-ups:** What does FastAPI return for request validation errors? Should
unknown fields be rejected? How would you version a breaking API change?

## 21. Configuration and secret management

**Question:** Identify the security-sensitive configuration in this backend.
How should it be loaded, validated, rotated, and kept out of source control?

**Answer key:**

Important values include `SECRET_KEY` for JWT signing, `SESSION_SECRET_KEY`
for Starlette's signed session cookie, Google client secret, database
credentials, SMTP credentials, and redirect/frontend/public URL settings.
The app loads `.env` files but production should use a secret manager or
orchestrator-injected environment variables. `.env` must remain ignored and
example files must contain placeholders only.

Fail fast on required values and validate formats/relationships (e.g. paired
SMTP username/password; exact callback URI). Use distinct secrets per
environment, sufficient entropy, access controls, rotation procedure, and
redaction in logs. Changing JWT `SECRET_KEY` invalidates outstanding access
tokens; rotating the session secret invalidates OAuth/session cookies. Secret
rotation may need a key ring or staged migration to avoid abrupt global
logout.

Never construct redirect URIs from an untrusted request host in production.
Behind a reverse proxy, trust forwarded headers only from configured proxy
addresses and use an explicit configured canonical URL.

**Follow-ups:** What is the blast radius if `SESSION_SECRET_KEY` leaks? How do
you rotate JWT keys without taking down every active session? Which values can
be public?

## 22. Capacity, pagination, and indexes

**Question:** Identify backend endpoints whose cost grows with data volume.
What would you measure and improve before traffic increases 100x?

**Answer key:**

`get_url_analytics` loads every click; tenant user/workspace listing returns
all rows; URL lists are paginated with a maximum `limit=100`; URL short-ID
collision checks issue repeated queries; redirect writes an event and updates
a counter synchronously. These should be profiled with realistic data and
query plans.

Add indexes based on actual predicates and joins: tenant/resource lookups,
membership by `(tenant_id, user_id, workspace_id)`, URL by `uid`, click events
by `(url_id, clicked_at)`, reset tokens by unique hash and expiry/used
cleanup. Avoid adding indexes blindly because they increase write cost.
Introduce cursor pagination for large changing datasets; enforce maximum
page sizes. Track p50/p95/p99 latency, DB pool saturation, query duration,
error rates, redirect throughput, email delivery, and queue backlog.

**Follow-ups:** How do you use `EXPLAIN ANALYZE` safely? What are the costs of
count queries? Which endpoints can tolerate eventual consistency?

## 23. Testing plan: prove the important invariants

**Question:** Design a backend test plan for OAuth, password reset, and
multi-tenant workspace/URL access. Which tests are unit, integration, or
concurrency tests?

**Answer key:**

- **Unit:** token generation/hash behavior; domain/email normalization;
  authorization policy decisions; URL validation; expiry helper boundaries.
- **API integration:** use FastAPI `TestClient` or HTTPX with dependency
  overrides and a disposable PostgreSQL database. Test request validation,
  status codes, response schemas, and commits/rollbacks.
- **OAuth:** mock Authlib/provider HTTP at the boundary; verify state failure,
  unverified email rejection, existing linked user, email collision, new
  registration, inactive user/tenant, and that no token appears in redirect
  query parameters. Test exact callback configuration separately.
- **Reset:** unknown account gets the same generic response; only token hash
  is stored; OTP/link expires; used/previous token is rejected; correct
  password hash is written; all relevant sessions are revoked; simultaneous
  consumes produce one success; email failure is observable and retry policy
  is clear.
- **Authorization:** user A cannot read user B's tenant or workspace data even
  with guessed IDs; member access and viewer restrictions; admin/coordinator
  operations; disabled user/tenant; cross-tenant composite-FK rejection.
- **Concurrency/integration:** duplicate registration, alias collision,
  duplicate membership, and refresh rotation against PostgreSQL. SQLite is not
  a faithful substitute for Postgres row locks and constraint behavior.
- **Operational:** migration from prior schema, secret/config validation,
  health/readiness endpoints, SMTP outage, DB outage, and logs with secrets
  redacted.

Tests should assert persisted state and side effects, not only status codes.
Keep OAuth/SMTP network calls mocked in routine CI; use a separate controlled
environment for provider integration.

**Follow-ups:** Which test would have caught the handoff/session-type issue?
How do you make time-dependent tests deterministic? What would you assert
after a forced exception between `flush()` and `commit()`?

## 24. Prioritize a code-review response

**Question:** You have one day before launch. What are your top backend risks
in this code, and how do you prioritize them?

**Answer key:**

A strong candidate first confirms deployment context and threat model, then
prioritizes by exploitability and impact rather than cosmetic cleanup. Likely
high-priority findings from the current implementation include:

1. **OAuth tenant-domain ownership:** Google registration accepts a requested
   tenant domain without comparing it to the verified Google email domain.
   Prevent unauthorized claims before launch.
2. **Handoff token type confusion:** OAuth handoffs are stored as ordinary
   `AuthSession` refresh rows and `/auth/refresh` accepts them. Separate token
   purposes and test single-use behavior.
3. **Reset OTP abuse:** six-digit codes have no visible rate/attempt limit.
   Add online throttling, monitoring, and secure delivery handling.
4. **Concurrency correctness:** refresh rotation, click counter increments,
   aliases, and membership inserts need atomic DB-level enforcement and
   specific error mapping.
5. **Account/schema uniqueness:** decide whether email is globally unique and
   enforce that in PostgreSQL, including normalization and migration.
6. **Production observability and deployment config:** broad exception
   handling should be diagnosable without leaking secrets; verify exact OAuth
   callback, proxy trust, HTTPS, and secret handling.

They should separate blockers from follow-up work, explain the smallest safe
remediation, and name a regression test for each fix. A candidate who only
lists “add logging,” “use Redis,” or “rewrite in microservices” without
describing the current invariant or failure mode has not demonstrated depth.

## SDE-3 evaluation rubric

Score each area from 1 to 4:

| Area | 1 — Weak | 2 — Developing | 3 — Strong | 4 — SDE-3 depth |
|---|---|---|---|---|
| Code reading | Guesses from names | Understands happy path | Traces actual branches and persistence | Finds hidden cross-endpoint interactions |
| Security | Lists generic OWASP terms | Identifies obvious auth checks | Threat-models OAuth, tokens, reset, tenancy | Finds token-type confusion, enumeration and abuse controls |
| Data integrity | Relies on pre-checks | Knows transactions/constraints | Explains races and composite FKs | Proposes atomic DB operations and safe migration plan |
| API design | Focuses on status codes only | Knows basic REST semantics | Handles idempotency, privacy, versioning | Makes explicit consistency and compatibility trade-offs |
| Operations | Assumes local success | Mentions env and logs | Covers secrets, pools, metrics, failure modes | Prioritizes rollout, incident detection, and recovery |
| Testing | Happy-path tests | Adds negative cases | Tests tenant isolation and persistence | Includes realistic Postgres concurrency and failure injection |

**Strong hire signal:** The candidate first explains what the code does, then
identifies an invariant that is not actually enforced, estimates the impact,
proposes a minimal safe change, and describes a test that would fail before
the change and pass after it.
