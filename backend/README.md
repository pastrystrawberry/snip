# Short URL QR codes

Each URL response includes a `qr_code_url` path, such as
`/urls/abc123/qr`. Request that authenticated endpoint to download an SVG QR
code for the short link.

Set `PUBLIC_BASE_URL` to the public origin used for short-link redirects (for
example, `https://sho.rt`). If it is unset, the API derives the origin from the
incoming request.

## Google OAuth and password reset

Copy `.env.example` to `.env` and set `SESSION_SECRET_KEY`, the Google OAuth
client credentials, and SMTP settings. In Google Cloud Console, allow the
exact `GOOGLE_REDIRECT_URI` as an authorized redirect URI. For local Vite development the default callback is
`http://localhost:5173/api/auth/google/callback`; Vite proxies it to the API.
Add this exact URI under the OAuth client's authorized redirect URIs in Google
Cloud Console. The backend reports the effective URI at
`/auth/google/status` as `redirect_uri`. `localhost`, `127.0.0.1`, and a LAN
address are different OAuth origins; use the same one for the frontend,
`FRONTEND_URL`, and `GOOGLE_REDIRECT_URI`.

Start the API from the `backend` directory so Vite's `/api` proxy can reach it:

```sh
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Check `http://localhost:8000/health` before opening the frontend. The frontend
uses `http://127.0.0.1:8000` as its default proxy target; if the API runs
elsewhere, set `SNIP_API_TARGET` in `frontend/.env.local` and restart Vite.
Set `FRONTEND_URL` to the public frontend origin. In production, route the
frontend and API through the same origin so the signed, one-time OAuth
handoff can be exchanged without exposing tokens in the URL.

Password reset can deliver either a six-digit code or a one-time link. Both
are valid for 10 minutes and can be used once; SMTP must be configured for
delivery.

Generated QR-code SVGs are stored in the configured MinIO bucket at
`tenants/<tenant_id>/qrcodes/<short_url_uid>.svg`. Set `MINIO_ENDPOINT`,
`MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET_NAME`, and
`MINIO_SECURE` in the backend environment. The authenticated QR endpoint still
returns the SVG directly to preserve the existing API; the object is private
and is not exposed as a public bucket URL.