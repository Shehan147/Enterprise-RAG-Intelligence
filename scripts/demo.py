#!/usr/bin/env python3
"""CLI demo: same question, different roles — proves RBAC."""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from enterprise_rag.config import settings
from enterprise_rag.ingestion import ingest_all
from enterprise_rag.models import AskRequest
from enterprise_rag.pipeline import EnterpriseRAGPipeline

console = Console()

DEMO_QUESTION = "What is the CEO total compensation package?"
USERS = ["david.kim", "carol.wright", "frank.guest", "bob.martinez"]


async def run() -> None:
    chroma_db = settings.resolved_chroma_dir / "chroma.sqlite3"
    if not chroma_db.exists():
        console.print("[yellow]Index not found — running ingestion...[/yellow]")
        ingest_all(reset=True)

    pipeline = EnterpriseRAGPipeline()
    console.print(Panel(f"[bold]Question:[/bold] {DEMO_QUESTION}", title="RBAC Demo"))

    for uid in USERS:
        resp = await pipeline.ask(AskRequest(user_id=uid, question=DEMO_QUESTION))
        console.print(f"\n[bold cyan]{uid}[/bold cyan] roles={resp.rbac.roles}")
        console.print(f"  Confidence: {resp.confidence} | Withheld: {resp.withheld_count} | Citations: {len(resp.citations)}")
        if resp.refused:
            console.print(f"  [red]REFUSED:[/red] {resp.refusal_reason or resp.answer}")
        else:
            console.print(Markdown(resp.answer[:600] + ("..." if len(resp.answer) > 600 else "")))


if __name__ == "__main__":
    asyncio.run(run())
