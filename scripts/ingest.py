#!/usr/bin/env python3
"""Index all enterprise data silos."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.console import Console
from rich.table import Table

from enterprise_rag.ingestion import ingest_all

console = Console()


def main() -> None:
    console.print("[bold]Enterprise RAG — Ingestion[/bold]")
    stats = ingest_all(reset=True)
    table = Table(title="Ingest complete")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("Files", str(stats.files_processed))
    table.add_row("Chunks", str(stats.chunks_created))
    for src, n in sorted(stats.by_source.items()):
        table.add_row(f"Source: {src}", str(n))
    console.print(table)


if __name__ == "__main__":
    main()
