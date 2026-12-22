# Server-side sessions instead of JWTs

The original brief called for access and refresh tokens. We use server-side sessions identified by a Secure, HttpOnly cookie, because there is one web app and one API: logout and revocation take effect immediately, page scripts cannot read the credential, and there is no refresh logic to get wrong.

## Consequences

- Each authenticated request needs a session lookup in the database.
- Cookie authentication requires CSRF protection on state-changing requests.
- A future mobile app or third-party API client may need a token scheme as well.
