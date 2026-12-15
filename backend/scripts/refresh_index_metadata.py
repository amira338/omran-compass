"""Refresh the version fields (status, superseded, in_use) in the chunk metadata from the registry,
without recomputing any embedding. Run after a guide is added, verified or superseded.

Run from backend/:  python -m scripts.refresh_index_metadata
"""
import sys

from app.core.config import settings
from app.retrieval.store import GuideIndex
from app.retrieval.versions import version_info


def main() -> int:
    index = GuideIndex(settings.chroma_dir, settings.embedding_model)
    info = version_info()
    changed = index.set_version_fields(info)
    print(f"{changed} of {index.count()} chunks updated | "
          f"superseded: {sorted(g for g, v in info.items() if v['superseded'])} | "
          f"in use: {sorted(g for g, v in info.items() if v['in_use'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
