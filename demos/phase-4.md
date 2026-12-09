# Phase 4 Demo: Accounts and Privacy

## Prerequisites

Python 3.11+ and the project dependencies. Local runs use `./data/rbuta.sqlite3` by default; set `RBUTA_AUTH_DB`, `RBUTA_LIBRARY_DB`, and `RBUTA_RESEARCH_DB` to `:memory:` for an ephemeral run. The `.gitignore` excludes local SQLite database files.

Set a current privacy notice version before starting the API:

```sh
export RBUTA_PRIVACY_NOTICE_VERSION=1
uvicorn services.api.main:app --reload
```

## Register and inspect an account

First read the disclosure and use its current version in registration:

```sh
curl http://127.0.0.1:8000/v1/privacy/notice
curl -X POST http://127.0.0.1:8000/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"learner@example.org","password":"a-long-demo-passphrase","privacy_notice_version":"1","privacy_notice_accepted":true}'
```

Registration creates a `learner` account and returns an opaque bearer token that expires after 24 hours. An unknown or stale notice version is rejected. Roles cannot be supplied or elevated during registration. Keep the token secret; the database stores only its SHA-256 hash.

Use the returned token to inspect the account and export its account/session metadata:

```sh
curl http://127.0.0.1:8000/v1/auth/me -H 'Authorization: Bearer <access-token>'
curl http://127.0.0.1:8000/v1/auth/export -H 'Authorization: Bearer <access-token>'
```

The export excludes password verifiers and session-token hashes. Logout revokes the current token:

```sh
curl -X POST http://127.0.0.1:8000/v1/auth/logout \
  -H 'Authorization: Bearer <access-token>'
```

Account deletion requires a current token and password confirmation. It deletes the account and cascades its sessions; it does not delete the shared licensed-source library:

```sh
curl -X DELETE http://127.0.0.1:8000/v1/auth/me \
  -H 'Authorization: Bearer <access-token>' \
  -H 'Content-Type: application/json' \
  -d '{"password":"a-long-demo-passphrase"}'
```

## Security boundaries

Passwords are stored as PBKDF2-HMAC-SHA256 verifiers with per-account salts. Access tokens are random, opaque, stored hashed, revocable, and expire after 24 hours. Accounts receive only the `learner` role; the library intake endpoint still uses the separate `RBUTA_LIBRARY_ADMIN_TOKEN` credential.

This is a local/staging foundation, not production identity infrastructure. SQLite is not encrypted by the application, login rate limiting and account recovery are not implemented, the mobile sign-in screen (**Me → Settings → Account and cited lessons**) keeps the token in memory only, and the notice is not legal advice or a DPDP compliance certification. Do not expose the API publicly without HTTPS, abuse controls, operational key management, and reviewed legal/privacy terms.
