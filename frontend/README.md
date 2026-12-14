# Snip frontend

The frontend is a React/Vite application styled to follow the supplied Snip
screen references. It connects to the FastAPI backend for authentication,
workspaces, workspace access, short links, QR codes, and click analytics.

## Run locally

1. Start the backend using the setup in `../backend/README.md`.
2. In this directory, install dependencies and start Vite:

   ```sh
   npm install
   npm run dev
   ```

Vite proxies `/api/*` to `http://127.0.0.1:8000` by default, removing the
`/api` prefix before forwarding. Set `SNIP_API_TARGET` in `.env.local` if the
backend runs at a different address. See `.env.example`.

Set `VITE_SHORT_LINK_ORIGIN` to the public short-link origin used by the API
when displaying and copying short URLs. For a production build, set
`VITE_API_BASE_URL` to the API origin or provide a same-origin `/api` reverse
proxy; the Vite development proxy is not included in production builds. Google
OAuth specifically requires the same-origin `/api` proxy described below.

## Google sign-in and password reset

Configure `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the backend
environment. Set `FRONTEND_URL` to the public frontend origin and
`GOOGLE_REDIRECT_URI` to the callback URL routed to the backend. For local
development with the Vite proxy, use:

```text
FRONTEND_URL=http://localhost:5173
GOOGLE_REDIRECT_URI=http://localhost:5173/api/auth/google/callback
```

Add the same callback URL to the Google OAuth client's authorized redirect
URIs. Keep the frontend and API on the same origin (using a reverse proxy in
production) so the signed OAuth session cookie can be exchanged securely; the
OAuth tokens are not placed in the redirect URL.

Password reset supports both an emailed one-time code and an emailed reset
link. Configure `FRONTEND_URL` in the backend so reset links point to the
public frontend. Both options expire after 10 minutes and can only be used
once. SMTP must be configured on the backend to deliver either option.

## API-backed screens

- Sign in, workspace registration, forgot-password, and reset-password
- Home, workspace list/create/edit/delete, and workspace member management
- Create, edit, deactivate, search, and CSV export for short links
- Per-link click analytics and authenticated SVG QR-code download

The backend's click response does not currently include unique visitors or
aggregate click totals, so those values are not fabricated in the interface.
The links page follows the API's 100-item pagination in bounded batches.

The provided mockups also show admin two-step verification, forced password
change on first sign-in, audit history, and 30-day trash retention. The current
API does not expose those workflows, so the frontend does not simulate them.
