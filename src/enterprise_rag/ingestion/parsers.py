"""Multi-format parsers for enterprise data silos."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

from enterprise_rag.models import ChunkMetadata, DataSource


def make_chunk_id(path: Path, index: int | str) -> str:
    """Unique ID per file (txt + pdf with same stem must not collide)."""
    return f"{path.name}::{index}"


def _parse_header_metadata(text: str) -> dict:
    meta: dict = {
        "classification": "internal",
        "allowed_roles": [],
        "tags": [],
        "denied_tags": [],
    }
    for line in text.split("\n")[:8]:
        if "Classification:" in line:
            m = re.search(r"Classification:\s*(\w+)", line, re.I)
            if m:
                meta["classification"] = m.group(1).lower()
        if "Allowed roles:" in line:
            m = re.search(r"Allowed roles:\s*(.+)", line, re.I)
            if m:
                meta["allowed_roles"] = [r.strip() for r in m.group(1).split(",")]
        if "Tags:" in line:
            m = re.search(r"Tags:\s*(.+)", line, re.I)
            if m:
                meta["tags"] = [t.strip() for t in m.group(1).split(",")]
        if "Source:" in line:
            m = re.search(r"Source:\s*(\w+)", line, re.I)
            if m:
                meta["source_override"] = m.group(1).lower()
    return meta


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(text) <= chunk_size:
        return [text] if text else []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        if end < len(text):
            break_at = chunk.rfind("\n")
            if break_at > chunk_size // 2:
                chunk = chunk[:break_at]
                end = start + break_at
        chunks.append(chunk.strip())
        start = max(start + 1, end - overlap)
    return [c for c in chunks if c]


def parse_text_file(path: Path, source: DataSource) -> list[tuple[str, ChunkMetadata]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    header = _parse_header_metadata(raw)
    src = header.get("source_override", source.value)
    try:
        ds = DataSource(src)
    except ValueError:
        ds = source

    parts = chunk_text(raw)
    results: list[tuple[str, ChunkMetadata]] = []
    for i, part in enumerate(parts):
        cid = make_chunk_id(path, i)
        rel = path.name
        meta = ChunkMetadata(
            chunk_id=cid,
            source=ds,
            file_path=rel,
            classification=header["classification"],
            allowed_roles=header["allowed_roles"],
            tags=header["tags"],
            denied_tags=header["denied_tags"],
            chunk_index=i,
        )
        results.append((part, meta))
    return results


def parse_pdf(path: Path, source: DataSource = DataSource.DOCUMENTS) -> list[tuple[str, ChunkMetadata]]:
    reader = PdfReader(str(path))
    full = "\n".join(page.extract_text() or "" for page in reader.pages)
    header = _parse_header_metadata(full)
    parts = chunk_text(full)
    results: list[tuple[str, ChunkMetadata]] = []
    for i, part in enumerate(parts):
        cid = make_chunk_id(path, i)
        meta = ChunkMetadata(
            chunk_id=cid,
            source=source,
            file_path=path.name,
            classification=header.get("classification", "internal"),
            allowed_roles=header.get("allowed_roles", []),
            tags=header.get("tags", []),
            chunk_index=i,
        )
        results.append((part, meta))
    return results


def parse_csv(path: Path, source: DataSource = DataSource.SQL) -> list[tuple[str, ChunkMetadata]]:
    df = pd.read_csv(path)
    results: list[tuple[str, ChunkMetadata]] = []
    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        classification = str(row_dict.pop("classification", "internal")).lower()
        text = f"Table {path.stem} row {idx}: " + ", ".join(f"{k}={v}" for k, v in row_dict.items())
        meta = ChunkMetadata(
            chunk_id=make_chunk_id(path, f"row-{idx}"),
            source=source,
            file_path=str(path.name),
            classification=classification,
            row_ref=f"{path.stem}.row-{idx}",
            chunk_index=int(idx),
        )
        results.append((text, meta))
    return results


def parse_jsonl(path: Path, source: DataSource = DataSource.JSON_LOGS) -> list[tuple[str, ChunkMetadata]]:
    results: list[tuple[str, ChunkMetadata]] = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            classification = str(obj.pop("classification", "confidential")).lower()
            text = json.dumps(obj, ensure_ascii=False)
            meta = ChunkMetadata(
                chunk_id=make_chunk_id(path, f"line-{i}"),
                source=source,
                file_path=str(path.name),
                classification=classification,
                row_ref=f"{path.stem}.line-{i}",
                chunk_index=i,
            )
            results.append((text, meta))
    return results
