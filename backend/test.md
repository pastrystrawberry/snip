# Snip Backend: Startup and Postman Test Guide

This guide covers the FastAPI backend only: starting its dependencies,
exercising the registered endpoints in Postman, authentication and reset
workflows, QR generation and MinIO storage, and the current analytics behavior.

> **Important:** examples use local values and placeholders. Replace IDs,
> passwords, and tokens with values returned by your own API. Never paste real
> secrets into this document, Postman screenshots, or source control.

## 1. What needs to be running

Snip's backend connects to:

1. **PostgreSQL** for users, tenants, workspaces, links, sessions, and click
   events.
2. **MinIO** for the generated QR-code SVG objects. MinIO exposes an S3
   compatible API endpoint (normally port `9000`) and a browser console
   (normally port `9001`).
3. **SMTP** only for password-reset email delivery.
4. **Google OAuth** only for the Google sign-in workflow.

Start the existing MinIO container in a terminal:

```bash
docker start snip-minio
```

The MinIO Console URL is opened in a **browser**, not run as a terminal
command:

```text
http://localhost:9001/login
```

Sign in using the MinIO root/user credentials configured for that container.
The backend connects to MinIO's API at `MINIO_ENDPOINT` (often
`localhost:9000`), not to the console port `9001`. Check that the services are
running:

```bash
docker ps
```

PostgreSQL must also be running and reachable with the backend database
settings. Its setup varies by machine; use the existing PostgreSQL service or
container configured for this project.

## 2. Configure and start the backend

Open a terminal in the backend directory:

```bash
cd ~/Desktop/snip/backend
```

Create `backend/.env` from `.env.example` if you do not already have one, and
fill in the required local values. Do not overwrite an existing `.env`.
At minimum, the current code expects:

```dotenv
# PostgreSQL (read by app/database.py)
DB_USER=your_database_user
DB_PASSWORD=your_database_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=snip_db

# Required app/session signing secrets. Use unique random values locally.
SECRET_KEY=replace_with_a_long_random_jwt_secret
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
SESSION_SECRET_KEY=replace_with_a_different_long_random_session_secret

# MinIO API connection (use the actual credentials of your container)
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=your_minio_access_key
MINIO_SECRET_KEY=your_minio_secret_key
MINIO_BUCKET_NAME=snip
MINIO_SECURE=false

# Public URL encoded in generated QR codes; use the origin that resolves
# to this backend's short-link redirect in your environment.
PUBLIC_BASE_URL=http://localhost:8000

# Optional for reset-email delivery
SMTP_HOST=
SMTP_PORT=587
SMTP_FROM=
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_STARTTLS=true

# Optional Google OAuth settings
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
FRONTEND_URL=http://localhost:5173
GOOGLE_REDIRECT_URI=http://localhost:5173/api/auth/google/callback
```

The example is illustrative: use the credentials and ports configured in your
PostgreSQL and MinIO services. `SESSION_SECRET_KEY` and `SECRET_KEY` are
different settings and both are required by the current application. Google
and SMTP settings can be left unconfigured if you are not testing those
features.

Install the project's Python dependencies in the environment you use for the
backend. Verify FastAPI, Uvicorn, SQLAlchemy, the PostgreSQL driver, Authlib,
python-jose, bcrypt, python-dotenv, MinIO, and qrcode are available. Note that
the current `backend/requirements.txt` lists only QR/MinIO packages, not every
runtime dependency imported by the app.

From `backend/`, apply database migrations if this is a fresh or outdated
database:

```bash
alembic upgrade head
```

Start the API:

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The application startup hook calls `create_bucket()`, which checks for
`MINIO_BUCKET_NAME` and creates the bucket if it does not exist. Startup
therefore requires valid, reachable MinIO configuration as well as a valid
`SESSION_SECRET_KEY`.

Check these URLs in a browser or Postman:

- `GET http://localhost:8000/` — basic API message.
- `GET http://localhost:8000/health` — expected `{"status":"healthy"}`.
- `GET http://localhost:8000/docs` — interactive OpenAPI documentation.
- `GET http://localhost:8000/auth/google/status` — reports Google enablement
  and the callback URI, whether or not Google credentials are configured.

## 3. Postman setup

Create a Postman environment with:

| Variable | Initial value | Use |
|---|---|---|
| `baseUrl` | `http://localhost:8000` | Backend origin |
| `accessToken` | empty | JWT from login or Google registration |
| `refreshToken` | empty | Opaque refresh token from login |
| `workspaceId` | empty | Workspace ID from create/list response |
| `userId` | empty | Member ID from create/list response |
| `shortUid` | empty | Short-link UID from create response |
| `urlId` | empty | Numeric URL ID for analytics |

For authenticated requests, use Postman's **Authorization → Bearer Token** and
set the value to `{{accessToken}}`. The equivalent header is:

```text
Authorization: Bearer {{accessToken}}
```

For JSON requests, set:

```text
Content-Type: application/json
```

Save response values into environment variables manually, or use Postman
Tests scripts such as:

```javascript
const body = pm.response.json();
if (body.access_token) pm.environment.set("accessToken", body.access_token);
if (body.refresh_token) pm.environment.set("refreshToken", body.refresh_token);
```

For endpoints whose response wraps tokens or IDs, adjust the script to the
actual response shape shown below.

## 4. Main end-to-end test workflow

### Step 1: Register the first admin and tenant

`POST {{baseUrl}}/auth/register`

Body → raw → JSON:

```json
{
  "name": "Alex Admin",
  "email": "alex@example.test",
  "password": "replace-with-a-strong-password",
  "company_name": "Example Studio",
  "domain_name": "example.test"
}
```

The email domain must match `domain_name`. Registration creates the tenant and
its first admin; it does not log the admin in. Expected status: `201 Created`.
Then sign in.

For repeat tests, use a fresh email and domain or remove test data using an
appropriate database reset. Registration conflicts normally return `409`.

### Step 2: Log in and capture tokens

`POST {{baseUrl}}/auth/login`

```json
{
  "email": "alex@example.test",
  "password": "replace-with-a-strong-password"
}
```

On success, the response includes `user`, `access_token`, `refresh_token`, and
`token_type`. Save both tokens. Use the access token as a Bearer token for
protected requests. Invalid credentials return `401`.

### Step 3: Confirm identity and tenant

`GET {{baseUrl}}/auth/me` — Bearer token required.

Expected response includes the current user ID, name, email, role, and
`tenant_id`.

`GET {{baseUrl}}/tenants/` — Bearer token required.

Returns the current user's tenant details.

### Step 4: Create and list a workspace

`POST {{baseUrl}}/workspaces` — admin or coordinator.

```json
{
  "name": "Launch Team",
  "description": "Workspace for launch links"
}
```

The creator is automatically added as a workspace member. Save its returned
`id` as `workspaceId`.

`GET {{baseUrl}}/workspaces` — Bearer token required. Admins/coordinators see
tenant workspaces; other roles are limited to workspaces they belong to.

### Step 5: Create a short URL

`POST {{baseUrl}}/urls/` — Bearer token required, workspace membership
required, viewers cannot create links.

```json
{
  "original_url": "https://www.example.com/product",
  "workspace_id": 1
}
```

Replace `workspace_id` with `{{workspaceId}}`. To use a custom alias:

```json
{
  "original_url": "https://www.example.com/product",
  "workspace_id": 1,
  "custom_alias": "launch-page"
}
```

The response contains the `uid`, numeric `id`, and `qr_code_url`. Save `uid` as
`shortUid` and `id` as `urlId`.

### Step 6: Follow the public short link and create analytics

`GET {{baseUrl}}/{{shortUid}}` — no Bearer token required.

For example, `GET http://localhost:8000/{{shortUid}}`. The backend checks that
the short URL is active and not expired, records a click, increments its
counter, and replies with an HTTP `302` redirect to `original_url`.

In Postman, disable **Automatically follow redirects** if you want to inspect
the initial `302` and its `Location` header. Otherwise Postman may follow the
redirect and show the destination response.

### Step 7: Generate and store the QR code

`GET {{baseUrl}}/urls/{{shortUid}}/qr` — Bearer token required, and the caller
must be a member of the URL's workspace.

The response is an SVG (`image/svg+xml`). Save it from Postman using **Send and
Download**, or inspect the response body. The backend also stores the same SVG
in MinIO under:

```text
tenants/<tenant_id>/qrcodes/<shortUid>.svg
```

The endpoint currently returns the generated SVG directly; it does not return
a public MinIO object URL. Storage errors are logged and return `503`.

In the MinIO Console (`http://localhost:9001/login`), open the configured
bucket (`MINIO_BUCKET_NAME`), then browse the `tenants/<tenant_id>/qrcodes/`
path. The QR endpoint uploads again each time it is requested, using the same
object key for that short link.

Scan the downloaded QR code with a phone. It encodes the public short URL,
not the original destination. Opening it should hit the redirect endpoint and
count as a click.

### Step 8: Read link analytics

`GET {{baseUrl}}/analytics/{{urlId}}` — Bearer token required and the caller
must be a member of the link's workspace.

The response includes `total_clicks` and click records with timestamps,
referrer, user agent, and country code. Make a few requests to the public
short-link endpoint, then call analytics again.

### Step 9: List, read, edit, and deactivate URLs

- `GET {{baseUrl}}/urls/?page=1&limit=20` — list links visible in the caller's
  workspaces.
- `GET {{baseUrl}}/urls/?page=1&limit=20&workspace_id={{workspaceId}}` — list
  links for one workspace; requires membership.
- `GET {{baseUrl}}/urls/{{shortUid}}` — get one link; requires membership.
- `PATCH {{baseUrl}}/urls/{{shortUid}}` — update an owned link, or an admin /
  coordinator link. Viewers cannot update.

  ```json
  {
    "original_url": "https://www.example.com/new-destination",
    "expires_at": null
  }
  ```

- `DELETE {{baseUrl}}/urls/{{shortUid}}` — deactivates the link (soft
  deactivation); viewers cannot deactivate. The public redirect should then
  return `410 Gone`.

Pagination is limited to `1 <= limit <= 100`.

## 5. All registered backend endpoints

`{{baseUrl}}` means `http://localhost:8000`. “Auth required” means the
`Authorization: Bearer {{accessToken}}` header is required.

### Health and authentication

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/` | No | Basic API message |
| GET | `/health` | No | Health check |
| POST | `/auth/register` | No | Register tenant and first admin |
| POST | `/auth/login` | No | Email/password login; returns access and refresh tokens |
| GET | `/auth/me` | Yes | Current identity and tenant |
| POST | `/auth/refresh` | No | Rotate refresh token and issue new token pair |
| POST | `/auth/logout` | Yes | Revoke this user's supplied refresh token |
| POST | `/auth/forgot-password` | No | Request OTP or magic-link email |
| POST | `/auth/reset-password` | No | Set password using OTP or reset token |

### Google OAuth

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/auth/google/status` | No | Report OAuth configuration and callback URI |
| GET | `/auth/google/login` | Browser session | Begin Google OAuth redirect |
| GET | `/auth/google/callback` | Browser session | Google redirects here after consent |
| POST | `/auth/google/session` | Signed session cookie | Exchange one-time handoff for Snip tokens |
| GET | `/auth/google/registration-session` | Signed session cookie | Read verified name/email for first-time registration |
| POST | `/auth/google/complete-registration` | Signed session cookie | Create tenant/admin/OAuth link for new Google identity |

Google endpoints are primarily a browser redirect/session flow; do not try to
call `/callback` by manually fabricating a Postman request. Use the browser
flow with Google credentials and exact authorized redirect URI. The callback
uses the signed Starlette session cookie, so Postman must preserve cookies if
you manually test the later session exchanges.

### Tenants, members, and workspaces

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/tenants/` | Yes | Get current tenant |
| DELETE | `/tenants/` | Admin | Deactivate current tenant |
| GET | `/users/` | Admin/coordinator | List tenant users |
| POST | `/users/` | Admin | Create a tenant user and return temporary password |
| GET | `/workspaces` | Yes | List caller-visible workspaces |
| POST | `/workspaces` | Admin/coordinator | Create workspace and add creator as member |
| PUT | `/workspaces/{workspace_id}` | Admin/coordinator | Replace workspace name/description |
| DELETE | `/workspaces/{workspace_id}` | Admin/coordinator | Delete workspace and associated data |
| GET | `/workspaces/{workspace_id}/members` | Yes, access checked | List members |
| POST | `/workspaces/{workspace_id}/members?user_id={id}` | Admin/coordinator | Add existing tenant user |
| DELETE | `/workspaces/{workspace_id}/members/{user_id}` | Admin/coordinator | Remove workspace member |

Create a member as an admin:

`POST {{baseUrl}}/users/`

```json
{
  "name": "Morgan Member",
  "email": "morgan@example.test",
  "role": "member"
}
```

The email domain must match the tenant domain. The response includes a
temporary password once. It is not automatically added to a workspace. To add
the user:

`POST {{baseUrl}}/workspaces/{{workspaceId}}/members?user_id={{userId}}`

The supported roles are `admin`, `coordinator`, `member`, and `viewer`. The
user create route rejects creating an additional `admin`; the first admin is
created through registration.

### URLs and analytics

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/urls/` | Yes; workspace member | Create short URL |
| GET | `/urls/` | Yes | Paginated list filtered to caller's workspaces |
| GET | `/urls/{uid}` | Yes; workspace member | Read one link |
| GET | `/urls/{uid}/qr` | Yes; workspace member | Generate, upload, and return QR SVG |
| PATCH | `/urls/{uid}` | Yes; membership/ownership policy | Update destination/status/expiry |
| DELETE | `/urls/{uid}` | Yes; membership/ownership policy | Deactivate link |
| GET | `/{uid}` | No | Record click and redirect to destination |
| GET | `/analytics/{url_id}` | Yes; workspace member | Read click events and total |

The public redirect route is mounted at the root, so a link is
`http://localhost:8000/<uid>`, not `/redirect/<uid>`.

### Things that look modeled but do not currently have working API routes

- **TOTP / authenticator-app two-factor authentication:** the `UserSecurity`
  model has a field named `totp_secret_encrypted` and an enabled flag, but this
  router set has no enroll, verify, enable, disable, or login-challenge
  endpoints. The model name alone does not demonstrate that encryption is
  implemented. TOTP cannot currently be tested through Postman.
- **User update/status:** `UserUpdate` and `UserStatusUpdate` schemas exist, but
  no user update route is registered in the current `app/users/update.py`.
- **Tenant update:** schemas exist, but only get and deactivate routes are
  registered.
- **Magic links for password reset:** reset links are implemented as password
  reset tokens, not passwordless sign-in links.

## 6. User creation and temporary-password test

1. Log in as the first admin and save `access_token`.
2. Call `POST /users/` with a `member` or `viewer` role.
3. Save the returned `user_id` as `userId` and copy `temporary_password`
   securely; the API does not provide an endpoint to retrieve it again.
4. Add that user to a workspace as shown above.
5. Sign in with `POST /auth/login` using the created email and temporary
   password.

The service marks the account `must_change_password` and sets a 24-hour
`password_expires_at`. The current login implementation does not visibly
enforce that flag/expiry or expose a password-change route, so treat forced
password change as a stored state, not a fully implemented workflow.

## 7. Refresh tokens and JWTs in plain language

- **Access token (JWT):** a short-lived signed pass. In this app it normally
  expires after 30 minutes. Send it as a Bearer token for protected endpoints.
  It carries a user ID, tenant ID, role, and expiry. It is signed, not
  encrypted; anyone holding it can read its claims.
- **Refresh token:** a longer-lived random key (currently seven days) used to
  get a replacement access token without asking for the password again. The
  database stores its SHA-256 hash, not the raw key. `/auth/refresh` rotates
  the refresh token, so update Postman's `refreshToken` to the new value each
  time.
- **Logout:** `POST /auth/logout` revokes the refresh-token session. The
  already-issued access JWT is not immediately revoked by this endpoint and
  can remain usable until it expires.

Refresh request:

`POST {{baseUrl}}/auth/refresh`

```json
{
  "refresh_token": "{{refreshToken}}"
}
```

Copy both returned tokens over the old Postman values. To log out:

`POST {{baseUrl}}/auth/logout` with Bearer access token:

```json
{
  "refresh_token": "{{refreshToken}}"
}
```

## 8. Password reset with OTP or magic link

### Request a six-digit OTP

`POST {{baseUrl}}/auth/forgot-password`

```json
{
  "email": "alex@example.test",
  "method": "otp"
}
```

### Request a reset link instead

```json
{
  "email": "alex@example.test",
  "method": "link"
}
```

Both use the same generic response whether or not the user exists. This is
intentional to avoid revealing registered email addresses. For a real account,
the backend sends email using the configured SMTP server. `FRONTEND_URL` is
used to construct the link. The user follows the link or copies the OTP, then
submits:

`POST {{baseUrl}}/auth/reset-password`

```json
{
  "reset_token": "123456",
  "new_password": "a-new-strong-password"
}
```

For the link method, `reset_token` is the long token from the email URL, not
the whole URL. Tokens expire after ten minutes, are stored as hashes, and can
only be used once. Starting a new reset invalidates earlier unused reset
tokens for that user. A successful reset updates the password and revokes
active refresh-token sessions.

Without SMTP credentials and a reachable SMTP server, the API can accept the
request but email delivery will fail in the background task. For local
Postman-only testing, use a configured local mail catcher or test SMTP setup;
do not expect the API response to reveal the OTP.

## 9. Google OAuth test flow

Google OAuth uses a real browser redirect and Google Cloud configuration; a
plain Postman request cannot complete Google's sign-in screen.

1. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
2. Set `FRONTEND_URL` to the browser frontend origin.
3. Set `GOOGLE_REDIRECT_URI` to the exact callback URI used in Google Cloud
   Console's authorized redirect URIs.
4. Check `GET /auth/google/status`; `enabled` should be `true`. Copy
   `redirect_uri` exactly.
5. Open `GET /auth/google/login` in a browser. Sign in at Google and accept
   consent.
6. A first-time Google identity is sent to the company registration step.
   Submit `POST /auth/google/complete-registration` while retaining the
   signed session cookie:

   ```json
   {
     "company_name": "Example Studio",
     "domain_name": "example.test"
   }
   ```

7. An already-linked Google identity goes through the `/auth/google/session`
   handoff to receive Snip tokens.

Google settings and callback URIs must match exactly, including protocol,
hostname, port, and path. Do not send access tokens in redirect query
parameters. For first-time registration, the intended company domain should
match the verified email's domain. **Current backend caveat:** the
`complete_google_registration` handler checks whether the submitted domain is
already registered but does not compare it with the verified Google email's
domain. Do not treat this rule as enforced until the backend adds that check.

## 10. How QR generation and MinIO/S3 storage work

Think of a QR code as a printed way to type a URL: it contains the short URL
text, not the image destination itself. The backend:

1. Finds the requested short link and checks tenant and workspace membership.
2. Builds the short URL from `PUBLIC_BASE_URL` (recommended), or falls back to
   the request-derived redirect URL.
3. Uses the `qrcode` Python package to encode that URL and renders an SVG in
   memory.
4. Uploads the SVG bytes using `upload_bytes()` in
   `app/core/storage.py` to the MinIO bucket at
   `tenants/<tenant_id>/qrcodes/<uid>.svg`.
5. Returns the same SVG directly to the authenticated API caller as
   `image/svg+xml`.

No separate QR row or object URL is returned. Calling the QR endpoint again
regenerates and overwrites that object's key. A MinIO error causes the endpoint
to return `503` rather than silently pretending the upload succeeded.

MinIO is useful here because it is an S3-compatible object store: files are
kept outside the relational database, can be stored and retrieved by object
key, and the same API pattern can later work with AWS S3 or another compatible
service. This avoids putting binary SVG data into PostgreSQL and makes future
storage scaling, backup, lifecycle rules, and CDN delivery possible. The
current QR route still returns the SVG from the API and does not expose a
public bucket URL; bucket privacy is therefore preserved.

The bucket creation logic runs at backend startup. If MinIO is not available
or the credentials/endpoint are wrong, startup or the QR request can fail.
Confirm the API endpoint and credentials are configured separately from the
web console login.

## 11. Analytics: what gets counted

In simple terms, when someone visits `http://localhost:8000/<uid>`, the
redirect handler finds the link, checks that it is active and not expired,
then:

1. Adds one to `urls.clicks_count`.
2. Saves one `URLClick` row with the time, browser referrer, and user-agent.
   `country_code` is currently stored as `null`.
3. Commits those changes and sends a `302` redirect to the destination.

The analytics API reads the click rows for that URL and returns those events
plus `total_clicks` (currently computed as the number of rows fetched).
Repeated visits count repeatedly. This is a **click/visit count**, not a
unique-person count: there is no user identity, cookie de-duplication, bot
filter, or unique-visitor calculation in this implementation. Automated
crawlers, link previews, and browser prefetches may therefore count too.

Under high concurrent traffic, the current Python `clicks_count += 1` is a
read-modify-write and can lose increments. The click rows are the event
records, but the analytics endpoint loads all of them into memory, which can
become slow for a very popular link. Those are scaling/correctness limitations
to address before treating the number as billing-grade analytics.

## 12. Useful Postman negative checks

- Call `GET /auth/me` without a token: expect `401`.
- Call a protected URL endpoint with an expired/invalid token: expect `401`.
- Try to create a link as a viewer: expect `403`.
- Try to access a workspace or URL from another tenant: expect not found or
  forbidden, never another tenant's data.
- Call the public redirect with a nonexistent UID: expect `404`.
- Deactivate a link, then call its public redirect: expect `410`.
- Request analytics or QR for an inaccessible workspace link: expect `403`.
- Submit an invalid pagination limit (`0` or `101`): expect `400`.
- Call reset-password with an invalid, expired, or already-used token: expect
  `400`.
- Stop MinIO after backend startup, request a QR, and verify a storage failure
  is surfaced as `503`; restart MinIO before continuing.

## 13. Source files for the backend workflows

- App setup and route registration: `app/main.py`
- Database config/session dependency: `app/database.py`
- Auth/JWT/refresh dependencies: `app/dependencies.py`,
  `app/core/security.py`, and `app/auth/`
- QR generation and URL read/list endpoints: `app/urls/get.py`
- QR object storage and bucket startup: `app/core/storage.py`
- Public redirects and click recording: `app/urls/redirect.py`
- Analytics response: `app/analytics/clicks.py`
- Database tables and relationships: `app/models.py`
- Database migrations: `alembic/versions/`
