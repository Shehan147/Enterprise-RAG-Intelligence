#!/usr/bin/env python3
"""Download embedding model into project models/ folder (run once with internet)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sentence_transformers import SentenceTransformer

from enterprise_rag.config import settings

def main() -> None:
    name = settings.embedding_model
    dest = settings.resolved_models_dir / name.replace("/", "_")
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {name} to {dest} ...")
    model = SentenceTransformer(name)
    model.save(str(dest))
    print("Done. You can run offline using the local copy.")


if __name__ == "__main__":
    main()
