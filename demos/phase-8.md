# Phase 8 Demo: Readiness and Database Recovery

Phase 8 adds an API readiness probe for the four configured SQLite repositories and a dependency-free command to create or restore integrity-checked database snapshots. It does not change provider licensing, enable live sources, or make the service production-ready.

## Readiness

`/health` is a liveness endpoint. `/health/ready` runs `SELECT 1` against the library, account, Build, and research repositories and returns `503` if any check fails:

```sh
curl -i http://127.0.0.1:8000/health/ready
```

Compose now uses `/health/ready` for its container health check. Readiness does not validate provider credentials, data freshness, news licensing, or publication gates.

## Back up a local database

The default local setup stores the combined library, account, Build, and research database at `./data/rbuta.sqlite3`:

```sh
python -m services.api.database_ops backup \
  --database ./data/rbuta.sqlite3 \
  --destination ./backups/rbuta-2026-11-27.sqlite3
```

The command writes to a temporary file, verifies SQLite integrity, then atomically replaces the requested backup destination. Backup files are created with owner-only permissions (`0600`). Protect and copy them off the machine; the application does not encrypt backups.

For Compose, create the snapshot in the separate `rbuta_backups` volume and copy it out:

```sh
docker compose exec -T api python -m services.api.database_ops backup \
  --database /data/rbuta.sqlite3 \
  --destination /backups/rbuta-2026-11-27.sqlite3
mkdir -p ./backups
docker compose cp api:/backups/rbuta-2026-11-27.sqlite3 ./backups/
```

## Restore

Stop the API before restoring. The restore command checks the snapshot and restored database before atomically replacing the destination. It refuses to overwrite a database with unresolved `-wal` or `-shm` sidecars.

Local restore:

```sh
python -m services.api.database_ops restore \
  --backup ./backups/rbuta-2026-11-27.sqlite3 \
  --database ./data/rbuta.sqlite3
```

Compose restore:

```sh
docker compose cp ./backups/rbuta-2026-11-27.sqlite3 api:/backups/restore.sqlite3
docker compose stop api
docker compose run --rm --no-deps api python -m services.api.database_ops restore \
  --backup /backups/restore.sqlite3 \
  --database /data/rbuta.sqlite3
docker compose start api
```

Run a readiness check after restore. A backup is only operationally useful after a restore has been rehearsed and the resulting account, library, Build, and research data have been verified.
