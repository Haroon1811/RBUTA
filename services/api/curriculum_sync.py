from __future__ import annotations

import json
import os
import sys

from services.api.curriculum_updates import (
    CurriculumUpdateRepository,
    CurriculumUpdateService,
)


def main() -> int:
    database_path = os.getenv("RBUTA_LIBRARY_DB", "./data/rbuta.sqlite3")
    if database_path == ":memory:":
        print("Set RBUTA_LIBRARY_DB to a persistent SQLite path for scheduled source updates.", file=sys.stderr)
        return 2

    repository = CurriculumUpdateRepository(database_path)
    try:
        result = CurriculumUpdateService(repository).sync()
        print(json.dumps(result, ensure_ascii=False))
        return 1 if result["errors"] else 0
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        repository.close()


if __name__ == "__main__":
    raise SystemExit(main())
