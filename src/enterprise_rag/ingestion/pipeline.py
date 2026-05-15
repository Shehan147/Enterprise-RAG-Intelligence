"""Ingest all enterprise silos into Chroma with embeddings."""

from __future__ import annotations

from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from enterprise_rag.config import settings
from enterprise_rag.embeddings import get_embedding_model
from enterprise_rag.ingestion.parsers import (
    parse_csv,
    parse_jsonl,
    parse_pdf,
    parse_text_file,
)
from enterprise_rag.models import DataSource, IngestStats


SOURCE_DIRS: dict[DataSource, str] = {
    DataSource.DOCUMENTS: "documents",
    DataSource.SQL: "sql",
    DataSource.JSON_LOGS: "json_logs",
    DataSource.REPORTS: "reports",
    DataSource.COMPLIANCE: "compliance",
    DataSource.OPERATIONAL: "operational",
}


def _collect_chunks(data_root: Path) -> list[tuple[str, dict]]:
    all_chunks: list[tuple[str, dict]] = []

    for source, subdir in SOURCE_DIRS.items():
        folder = data_root / subdir
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            # Skip PDF when .txt exists (same content; avoids duplicate chunk IDs)
            if path.suffix.lower() == ".pdf" and path.with_suffix(".txt").exists():
                continue
            parsed: list = []
            suffix = path.suffix.lower()
            if suffix == ".pdf":
                parsed = parse_pdf(path, source)
            elif suffix == ".csv":
                parsed = parse_csv(path, source)
            elif suffix == ".jsonl":
                parsed = parse_jsonl(path, source)
            elif suffix in {".txt", ".md"}:
                parsed = parse_text_file(path, source)
            else:
                continue
            for text, meta in parsed:
                all_chunks.append(
                    (
                        text,
                        {
                            "chunk_id": meta.chunk_id,
                            "source": meta.source.value,
                            "file_path": meta.file_path,
                            "classification": meta.classification,
                            "allowed_roles": ",".join(meta.allowed_roles),
                            "tags": ",".join(meta.tags),
                            "denied_tags": ",".join(meta.denied_tags),
                            "row_ref": meta.row_ref or "",
                            "chunk_index": meta.chunk_index,
                            "text_preview": text[:200],
                        },
                    )
                )
    return all_chunks


def ingest_all(reset: bool = True) -> IngestStats:
    data_root = settings.resolved_data_dir
    chroma_path = settings.resolved_chroma_dir
    chroma_path.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(
        path=str(chroma_path),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    if reset:
        try:
            client.delete_collection(settings.collection_name)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    chunks = _collect_chunks(data_root)
    if not chunks:
        return IngestStats(files_processed=0, chunks_created=0)

    model, mode = get_embedding_model()
    texts = [c[0] for c in chunks]
    metadatas = [c[1] for c in chunks]
    ids = [m["chunk_id"] for m in metadatas]
    if model is None:
        raise RuntimeError(
            "Cannot ingest without embedding model. Connect to the internet and run: "
            "python scripts/download_model.py"
        )
    embeddings = model.encode(texts, show_progress_bar=True).tolist()

    # Chroma batch limit
    batch = 100
    for i in range(0, len(ids), batch):
        collection.add(
            ids=ids[i : i + batch],
            documents=texts[i : i + batch],
            metadatas=metadatas[i : i + batch],
            embeddings=embeddings[i : i + batch],
        )

    by_source: dict[str, int] = {}
    files = set()
    for _, m in chunks:
        by_source[m["source"]] = by_source.get(m["source"], 0) + 1
        files.add(m["file_path"])

    return IngestStats(
        files_processed=len(files),
        chunks_created=len(chunks),
        by_source=by_source,
    )
