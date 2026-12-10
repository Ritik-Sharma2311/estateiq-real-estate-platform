# Security

This is a demonstration project, but it is built with production habits. This page states what is implemented and
what the known trade-offs are.

## Authentication

* Passwords are hashed with **Argon2id** (`argon2-cffi` defaults); plaintext is never logged (the JSON logger
  redacts keys such as `password`, `token`, `authorization`).
* **Access tokens** are JWTs (HS256) that live 15 minutes. **Refresh tokens** are random 256-bit values, stored only as
  SHA-256 hashes, valid 14 days, and **rotated on every use**. Presenting an already-used refresh token revokes the
  whole token family (reuse detection). Deactivating a user revokes all of their tokens.
* **Login lockout:** 5 consecutive failures for an account lock it for 15 minutes (`429`). Responses for an unknown email
  and a wrong password are identical, and a dummy hash is verified for unknown emails to even out timing.
* `JWT_SECRET` is required, must be at least 16 characters, and has no default.

## Authorisation

* Roles: `CONSUMER`, `AGENT`, `ADMIN`, enforced with a `require_roles` dependency on every protected route, in each
  service (not only at the gateway).
* **Object-level checks:** agents modify only their own listings; consumers see only their own favourites,
  enquiries and notifications. Accessing someone else's record returns `404`, not `403`.
* Admins cannot change their own role or deactivate themselves.
* The gateway strips client-supplied `x-user-id` / `x-user-role` before setting its own.

## Input and abuse controls

* Pydantic validation on every request body and query; database `CHECK` constraints as a second line.
* Request body limit (1 MB, 6 MB for uploads) at the gateway and in each service.
* Image uploads are size-limited, must declare an allowed type, are verified with Pillow, and the type is detected
  from the bytes (not the filename or declared header); they are stored under a generated key, never the client's
  filename.
* Rate limits in the gateway (see [API.md](API.md)). CORS allow-list from `CORS_ORIGINS`.
* nginx adds `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy` headers.
* SQL is parameterised through SQLAlchemy; the benchmark script uses bound parameters.

## Secrets

Nothing secret is committed. Configuration comes from environment variables; `.env` is git-ignored and
`.env.example` documents every variable with placeholders. Compose refuses to start without `JWT_SECRET`,
`POSTGRES_PASSWORD` and `S3_SECRET_KEY`. The demo accounts and the default MinIO/Postgres values in `.env.example`
are for local use only.

## Known trade-offs and gaps

* **Refresh token in `localStorage`.** Simple and works across tabs, but readable by any script that runs on the
  page (XSS). Mitigations here: short access-token life, rotation with reuse detection, no `dangerouslySetInnerHTML`,
  a strict-by-default React rendering path. A production deployment would normally move the refresh token to an
  `HttpOnly; Secure; SameSite` cookie set by the gateway and add a Content-Security-Policy.
* No CSRF concerns today because tokens are sent in headers, not cookies; that changes if cookies are adopted.
* HS256 with a shared secret means every service that verifies tokens holds the signing key. Asymmetric keys
  (RS256/EdDSA) with a JWKS endpoint are the usual next step.
* Login lockout and rate limiting depend on Redis and fail open when it is unreachable (availability over strictness).
* No email verification or password-reset flow, no MFA, no audit-log UI.
* The map uses a public OpenStreetMap tile endpoint by default; its usage policy is not meant for heavy traffic.

## Reporting

Please open a private security advisory on the GitHub repository rather than a public issue.
