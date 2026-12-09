from __future__ import annotations

import argparse
import json
import os

from services.api.library import LibraryRepository


def main() -> None:
    parser = argparse.ArgumentParser(description="Process queued Rbuta library ingestion jobs.")
    parser.add_argument("--limit", type=int, default=100, choices=range(1, 1001))
    args = parser.parse_args()
    database_path = os.getenv("RBUTA_LIBRARY_DB", ":memory:")
    if database_path == ":memory:":
        parser.error("Set RBUTA_LIBRARY_DB to a shared SQLite path when running a separate worker process.")

    repository = LibraryRepository(database_path)
    jobs = repository.process_all_jobs(args.limit)
    print(json.dumps({"processed": len(jobs), "jobs": jobs}, ensure_ascii=False))


if __name__ == "__main__":
    main()