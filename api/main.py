"""FastAPI service for the Enterprise RAG assistant."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from enterprise_rag import __version__
from enterprise_rag.config import settings
from enterprise_rag.ingestion import ingest_all
from enterprise_rag.models import AskRequest, AskResponse, HealthResponse, IngestStats
from enterprise_rag.pipeline import EnterpriseRAGPipeline
from enterprise_rag.rbac import list_demo_users

UI_PATH = Path(__file__).parent / "static" / "index.html"
pipeline: EnterpriseRAGPipeline | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pipeline
    pipeline = EnterpriseRAGPipeline()
    chroma_db = settings.resolved_chroma_dir / "chroma.sqlite3"
    need_ingest = not chroma_db.exists()
    if not need_ingest:
        pipeline.retriever.warmup()
        need_ingest = pipeline.retriever.chunk_count == 0
    if need_ingest:
        ingest_all(reset=True)
        pipeline.retriever._loaded = False
    pipeline.retriever.warmup()
    yield


app = FastAPI(
    title="ACME Enterprise RAG",
    description="Secure, context-aware multi-silo RAG with RBAC",
    version=__version__,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def root_ui():
    return HTMLResponse(UI_PATH.read_text(encoding="utf-8"))


@app.get("/health", response_model=HealthResponse)
async def health():
    assert pipeline
    ok, detail = await pipeline.generator.health()
    try:
        count = pipeline.retriever.chunk_count
        ready = count > 0
    except Exception:
        count = 0
        ready = False
    return HealthResponse(
        status="healthy" if ready else "degraded",
        version=__version__,
        ollama_reachable=ok,
        ollama_model=settings.ollama_model,
        index_ready=ready,
        chunk_count=count,
        details={
            "ollama": detail,
            "retrieval_mode": pipeline.retriever.retrieval_mode,
        },
    )


@app.get("/users")
async def users():
    return {"users": list_demo_users()}


@app.post("/ingest", response_model=IngestStats)
async def ingest(reset: bool = True):
    return ingest_all(reset=reset)


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest):
    assert pipeline
    return await pipeline.ask(request)
