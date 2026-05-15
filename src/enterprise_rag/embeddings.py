"""Load embedding model with offline / cached fallback."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from enterprise_rag.config import settings

logger = logging.getLogger(__name__)

_MODEL = None
_MODE: str | None = None  # hybrid | bm25_only


def get_embedding_model():
    """Return (model or None, mode). mode is 'hybrid' or 'bm25_only'."""
    global _MODEL, _MODE
    if _MODE is not None:
        return _MODEL, _MODE

    from sentence_transformers import SentenceTransformer

    name = settings.embedding_model
    local_dir = settings.resolved_models_dir / name.replace("/", "_")

    candidates: list[tuple[str, dict]] = []
    if local_dir.is_dir():
        candidates.append((str(local_dir), {"local_files_only": True}))
    candidates.append((name, {"local_files_only": True}))
    candidates.append((name, {}))

    last_error: Exception | None = None
    for path, kwargs in candidates:
        try:
            if kwargs.get("local_files_only"):
                os.environ["HF_HUB_OFFLINE"] = "1"
            model = SentenceTransformer(path, **kwargs)
            _MODEL = model
            _MODE = "hybrid"
            logger.info("Embedding model loaded (%s) from %s", _MODE, path)
            return _MODEL, _MODE
        except Exception as exc:
            last_error = exc
            logger.warning("Could not load embedder from %s: %s", path, exc)

    _MODEL = None
    _MODE = "bm25_only"
    logger.warning(
        "Running in BM25-only mode (no semantic search). %s",
        last_error or "Model not cached — connect once to download, or run scripts/download_model.py",
    )
    return _MODEL, _MODE


def embedding_mode() -> str:
    """Current mode after first load attempt."""
    if _MODE is None:
        get_embedding_model()
    return _MODE or "bm25_only"
