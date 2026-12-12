import time

from rag.loaders import register_source_adapter


def load_slow_file(path):
    time.sleep(3)
    return "finished", {}


register_source_adapter(".slow", load_slow_file, replace=True)