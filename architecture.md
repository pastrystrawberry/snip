# Snip Backend Architecture

This document describes the backend behavior wired in `backend/app` as currently implemented. The companion [architecture.excalidraw](architecture.excalidraw) contains a visual system overview and the principal request flows.

## System Overview

Snip is a FastAPI URL-shortener API. HTTP routes validate requests with Pydantic schemas, resolve dependencies, apply domain checks in route handlers and services, and use SQLAlchemy sessions for PostgreSQL access. PostgreSQL stores tenant, user, workspace, URL, authentication-session, OAuth-account, password-reset, and click data. MinIO stores generated QR-code SVG objects. Google OpenID Connect is used for optional social sign-in; SMTP is used for password-reset delivery.

```mermaid
flowchart LR
    Client[Browser or API client] -->|HTTP and JSON| API[FastAPI app]
    API --> Routes[Mounted route handlers]
    Routes --> Auth[JWT and role dependencies]
    Routes --> ORM[SQLAlchemy models and services]
    ORM --> PG[(PostgreSQL)]
    Routes --> QR[QR SVG generation]
    QR --> MinIO[(MinIO object storage)]
    Auth --> Google[Google OpenID Connect]
    Routes --> Mail[Password-reset background task]
    Mail --> SMTP[SMTP server]
    Visitor[Public visitor] -->|GET short UID| Redirect[Public redirect route]
    Redirect --> PG
```

### Application startup and shared dependencies

- `backend/app/main.py` creates the FastAPI application, adds Starlette's signed-session middleware for OAuth state and handoff data, and mounts the auth, user, tenant, workspace, URL, analytics, redirect, and health routes.
- `get_db()` in `backend/app/database.py` creates one SQLAlchemy session per request and closes it after the request. Alembic owns schema migrations; the app does not create the relational schema at startup.
- Startup calls `create_bucket()` in `backend/app/core/storage.py`. MinIO configuration is checked when the storage module is imported, and the startup hook creates the configured bucket if it does not exist.
- `/` and `/health` are simple application responses; `/health` does not probe PostgreSQL, MinIO, Google, or SMTP.

## Domain and Data Model

- **Tenant** is the company boundary. It owns users, workspaces, and URLs.
- **User** belongs to one tenant and has one of four roles: `admin`, `coordinator`, `member`, or `viewer`.
- **Workspace** belongs to a tenant. **WorkspaceMember** joins users and workspaces; composite foreign keys enforce that both belong to the same tenant.
- **URL** belongs to a tenant, creator user, and workspace. Its unique short `uid`, original destination, active flag, optional expiry, custom-alias flag, and click counter are stored in PostgreSQL.
- **URLClick** records each successful redirect with timestamp, referrer, user agent, and optional country code. Country is currently recorded as `null` by the redirect handler.
- **AuthSession** stores a SHA-256 hash of a refresh token (or short-lived Google handoff token), expiry, and optional revocation time. Raw refresh tokens are returned to clients, not persisted.
- **OAuthAccount** links a Google subject to a Snip user. **PasswordResetCode** stores a hash, expiry, and used time for one-time reset codes or links.

The models also define **Invitation**, **UserSecurity** (including 2FA fields), and **AuditLog**. These are not currently exposed as active invitation, 2FA, or audit-log workflows in the mounted routes reviewed here.

## Request Authentication and Authorization

Password login produces a short-lived JWT access token and a random refresh token. The access token contains the user ID (`sub`), tenant ID, role, and expiry. `get_current_user()` verifies the JWT, loads the user and tenant, and rejects disabled accounts. Protected handlers then apply role and workspace-membership checks as appropriate. Tenant ID is included in lookups and in composite database constraints to keep tenant-owned resources separated.

Role checks in the current code are specific to each route family:

- Only admins can use `require_admin` operations, including creating tenant users and deactivating a tenant.
- Admins and coordinators can create/update/delete workspaces, manage workspace members, and list tenant users.
- Viewers cannot create, update, or deactivate URLs.
- URL update/deactivation additionally requires the creator to be the caller unless the caller is an admin or coordinator.
- URL listing, detail, QR, and analytics require membership in the relevant workspace; tenant admins/coordinators can see all workspaces in the workspace list, but URL access still checks workspace membership.

## Implemented Flows

### Tenant and user onboarding

`POST /auth/register` validates that the email domain matches the supplied company domain, then creates a tenant and its first admin user. It does **not** create a workspace. An admin or coordinator must create one before a member can create links. Duplicate email/domain and invalid registration conditions are returned as conflicts.

`POST /users/` is admin-only. It creates a same-domain user in the admin's tenant, generates a temporary password, marks the account as needing a password change, and sets a 24-hour password-expiry timestamp. The endpoint returns the temporary password in its response; it does not deliver an invitation or email. `GET /users/` is available to admins/coordinators. The `backend/app/users/update.py` file is empty and no user-update route is mounted.

### Password authentication and sessions

1. `POST /auth/login` finds a user by normalized email, checks the bcrypt password hash and active user/tenant state, and creates an `AuthSession`.
2. The response includes a JWT access token and a new random refresh token. Only the refresh-token SHA-256 hash is saved in `auth_sessions`.
3. Protected routes use `Authorization: Bearer <access-token>`. The shared dependency validates token claims and reloads the active user and tenant from PostgreSQL.
4. `POST /auth/refresh` hashes the presented refresh token, validates its session and expiry, then rotates the refresh token and issues a new access token.
5. Authenticated `POST /auth/logout` revokes the matching user's refresh session. Existing access JWTs remain valid until their expiry because the request dependency does not consult the session table.
6. `GET /auth/me` returns the authenticated user identity and tenant ID.

### Google sign-in and registration

Google OAuth routes live under `/auth/google` and use the signed Starlette session cookie for OAuth state and temporary handoff/registration data. `/auth/google/login` redirects to Google when client credentials are configured. The callback validates the returned identity and verified email. An already-linked identity receives a short-lived, one-time handoff; the frontend exchanges it with `POST /auth/google/session` for the same access/refresh session pair used by password login. A new identity is held in a registration session, then `POST /auth/google/complete-registration` creates a tenant, admin user, OAuth link, and session after company details are submitted. Existing account-email conflicts are not silently linked.

### Workspace and membership management

- `POST /workspaces` requires an admin/coordinator, creates a tenant-owned workspace, and automatically adds its creator as a member.
- `GET /workspaces` returns all workspaces for admins/coordinators and only memberships for other roles.
- `PUT /workspaces/{workspace_id}` and `DELETE /workspaces/{workspace_id}` require an admin/coordinator. Deleting a workspace cascades to its members and URLs through ORM relationships.
- `GET /workspaces/{workspace_id}/members` allows a member with workspace access, or an admin/coordinator, to list members.
- `POST /workspaces/{workspace_id}/members` and `DELETE /workspaces/{workspace_id}/members/{user_id}` require an admin/coordinator. Added users must belong to the same tenant.

### Short-link lifecycle, redirect, and analytics

- `POST /urls/` requires an active authenticated user, a workspace in their tenant, workspace membership, and a non-viewer role. It accepts a validated custom alias or generates a random 7-character UID, then stores the URL with tenant, creator, and workspace IDs.
- `GET /urls/` lists links from workspaces the caller belongs to, with pagination and optional workspace filtering. `GET /urls/{uid}` retrieves one link after tenant and membership checks.
- `PATCH /urls/{uid}` changes the destination, active flag, or expiry. `DELETE /urls/{uid}` is a soft deactivation (`is_active = false`), not a database delete. Both enforce workspace membership, non-viewer role, and creator ownership unless admin/coordinator.
- Public `GET /{uid}` does not require authentication. It returns 404 for an unknown UID and 410 for an inactive or expired link; otherwise it increments `clicks_count`, inserts a `URLClick`, commits, and responds with HTTP 302 to the destination.
- `GET /analytics/{url_id}` requires authentication, tenant ownership, and workspace membership, then returns all recorded click events ordered newest first. The response count is derived from the returned click rows.

### QR-code generation and storage

`GET /urls/{uid}/qr` requires authentication and membership in the URL's workspace. The handler builds an SVG QR code for `PUBLIC_BASE_URL/<uid>` (or the request-derived redirect URL when no base URL is configured), uploads it to MinIO under `tenants/<tenant_id>/qrcodes/<uid>.svg`, and returns the SVG body directly. MinIO is private storage here; the API does not return a public object URL. Storage errors are returned as HTTP 503.

### Password reset

`POST /auth/forgot-password` always returns a generic response to avoid confirming whether an email exists. For an active account it invalidates prior unused reset records, stores a hash of a six-digit code or random link token, and sets a 10-minute expiry. SMTP delivery is scheduled with FastAPI `BackgroundTasks`. `POST /auth/reset-password` validates the submitted token hash, expiry, and unused state; hashes the new password with bcrypt; marks the reset record used; and revokes all active refresh sessions for that user.

## Route Inventory

| Area | Mounted routes |
|---|---|
| Health | `GET /`, `GET /health` |
| Authentication | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| Google OAuth | `GET /auth/google/status`, `GET /auth/google/login`, `GET /auth/google/callback`, `POST /auth/google/session`, `GET /auth/google/registration-session`, `POST /auth/google/complete-registration` |
| Password reset | `POST /auth/forgot-password`, `POST /auth/reset-password` |
| Users | `POST /users/`, `GET /users/` |
| Tenants | `GET /tenants/`, `DELETE /tenants/` |
| Workspaces | `POST /workspaces`, `GET /workspaces`, `PUT /workspaces/{workspace_id}`, `DELETE /workspaces/{workspace_id}` |
| Workspace members | `GET /workspaces/{workspace_id}/members`, `POST /workspaces/{workspace_id}/members`, `DELETE /workspaces/{workspace_id}/members/{user_id}` |
| URLs | `POST /urls/`, `GET /urls/`, `GET /urls/{uid}`, `GET /urls/{uid}/qr`, `PATCH /urls/{uid}`, `DELETE /urls/{uid}` |
| Redirect and analytics | `GET /{uid}`, `GET /analytics/{url_id}` |

## Runtime Configuration and Operational Notes

The backend reads PostgreSQL settings (`DB_*`), JWT settings (`SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`), the required Starlette session key (`SESSION_SECRET_KEY`), MinIO settings (`MINIO_*`), and optional Google/SMTP settings from environment variables or `backend/.env`. The app imports the storage client and checks MinIO configuration during module import; startup also needs MinIO reachable to create/check the bucket. Alembic migrations must be applied separately with `alembic upgrade head`.

## Source Map

- App setup and route registration: [backend/app/main.py](backend/app/main.py)
- Database session and engine: [backend/app/database.py](backend/app/database.py)
- Models and tenant/workspace constraints: [backend/app/models.py](backend/app/models.py)
- JWT and role dependencies: [backend/app/dependencies.py](backend/app/dependencies.py), [backend/app/core/permissions.py](backend/app/core/permissions.py), [backend/app/core/security.py](backend/app/core/security.py)
- Auth services and routes: [backend/app/auth/authservice.py](backend/app/auth/authservice.py), [backend/app/auth/google.py](backend/app/auth/google.py), [backend/app/auth/password_reset.py](backend/app/auth/password_reset.py)
- URL, redirect, and analytics routes: [backend/app/urls](backend/app/urls), [backend/app/analytics/clicks.py](backend/app/analytics/clicks.py)
- Workspace, user, and tenant routes: [backend/app/workspaces](backend/app/workspaces), [backend/app/users](backend/app/users), [backend/app/tenants](backend/app/tenants)
- QR storage and email delivery: [backend/app/core/storage.py](backend/app/core/storage.py), [backend/app/core/email.py](backend/app/core/email.py)
