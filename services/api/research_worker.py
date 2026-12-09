from __future__ import annotations

import argparse
import json
import os

from services.api.library import LibraryRepository, LibraryService, seed_starter_library
from services.api.research import (
    DailyResearchService,
    ResearchPublicationConfig,
    ResearchRepository,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the daily Rbuta research draft.")
    library_path = os.getenv("RBUTA_LIBRARY_DB", ":memory:")
    if library_path == ":memory:":
        parser.error("Set RBUTA_LIBRARY_DB to a persistent SQLite path for a scheduled worker.")

    library_repository = LibraryRepository(library_path)
    library = LibraryService(library_repository)
    if os.getenv("RBUTA_LIBRARY_SEED_SAMPLE", "true").lower() == "true":
        seed_starter_library(library)
        library.process_all_jobs()

    research_path = os.getenv("RBUTA_RESEARCH_DB", library_path)
    research_repository = ResearchRepository(research_path)
    service = DailyResearchService(
        library,
        research_repository,
        config=ResearchPublicationConfig(
            allow_sample=os.getenv("RBUTA_ALLOW_SAMPLE_RESEARCH", "false").lower() == "true",
            evals_passed=os.getenv("RBUTA_RESEARCH_EVALS_PASSED", "false").lower() == "true",
            max_data_age_days=max(0, int(os.getenv("RBUTA_RESEARCH_MAX_DATA_AGE_DAYS", "3"))),
            require_recent_news=os.getenv("RBUTA_REQUIRE_RECENT_NEWS", "true").lower() == "true",
        ),
    )
    print(json.dumps(service.generate(), ensure_ascii=False))
    research_repository.close()
    library_repository.close()


if __name__ == "__main__":
    main()