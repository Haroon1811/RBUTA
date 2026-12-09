# Local Container Runbook

This Compose setup is for local evaluation and staging smoke tests. It binds the API to loopback, runs the process as a non-root user, uses a read-only container filesystem, drops Linux capabilities, and persists the SQLite database and backups in separate named volumes. Sample mode remains enabled by default; live sources and research publication remain disabled unless explicitly configured.

## Start and verify

```sh
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/health
```

Set `RBUTA_LIBRARY_ADMIN_TOKEN` in the shell before starting if you need the manual library admin routes. Keep it out of source control. To inspect logs:

```sh
docker compose logs -f api
```

Stop without removing the persisted database:

```sh
docker compose down
```

## Operational boundaries

- This setup has no TLS termination, centralized secret manager, distributed rate limiting, backup automation, metrics, alerting, or production identity provider.
- Do not bind the API publicly or expose it through a proxy until HTTPS, authentication abuse controls, privacy/legal review, secret handling, backups/restore tests, and an incident plan are in place.
- Do not enable live market/news data from Compose flags alone. Follow [the real-source rollout runbook](enabling-real-sources.md) and obtain the provider's written rights first.
- SQLite is stored unencrypted in the named volume. Protect the host and volume backups; use `:memory:` for data that must not persist.
- The health check queries the library, account, and research databases. It does not assert that a live provider, licensed content source, or publication gate is ready.
- Use [the database backup/restore runbook](../../demos/phase-8.md) to create and verify backups. Copy backups off the Docker host; the backup volume alone is not disaster recovery.
