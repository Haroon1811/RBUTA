import contextlib
import importlib
import json
import sys
from pathlib import Path

from rag.loaders import LoadLimits, SOURCE_ADAPTERS, _base_metadata, _validate_archive


def main() -> None:
    request = json.load(sys.stdin)
    try:
        for module_name in request["adapter_modules"]:
            importlib.import_module(module_name)
        extension = request["extension"]
        path = Path(request["path"])
        limits = LoadLimits(**request["limits"])
        if path.stat().st_size > limits.max_file_bytes:
            raise ValueError("Per-file size limit exceeded")
        _validate_archive(path, limits)
        with contextlib.redirect_stdout(sys.stderr):
            text, extracted_metadata = SOURCE_ADAPTERS[extension](path)
        if not isinstance(text, str) or not isinstance(extracted_metadata, dict):
            raise TypeError("Source adapter returned an invalid result")
        if len(text) > limits.max_extracted_characters:
            raise ValueError("Extracted text limit exceeded")
        metadata = _base_metadata(path)
        metadata.update(extracted_metadata)
        json.dump({"text": text, "metadata": metadata}, sys.stdout, default=str)
    except Exception as error:
        json.dump({"error_type": type(error).__name__}, sys.stdout)


if __name__ == "__main__":
    main()