from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DataSource(str, Enum):
    DOCUMENTS = "documents"
    SQL = "sql"
    JSON_LOGS = "json_logs"
    REPORTS = "reports"
    COMPLIANCE = "compliance"
    OPERATIONAL = "operational"


class ChunkMetadata(BaseModel):
    chunk_id: str
    source: DataSource
    file_path: str
    classification: str = "internal"
    allowed_roles: list[str] = Field(default_factory=list)
    denied_tags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    row_ref: str | None = None
    chunk_index: int = 0


class RetrievedChunk(BaseModel):
    chunk_id: str
    text: str
    metadata: ChunkMetadata
    semantic_score: float = 0.0
    bm25_score: float = 0.0
    fused_score: float = 0.0
    citation: str = ""


class RoutingDecision(BaseModel):
    intent: str
    selected_sources: list[DataSource]
    reasoning: str
    keywords: list[str] = Field(default_factory=list)


class RBACDecision(BaseModel):
    user_id: str
    roles: list[str]
    allowed_sources: list[str]
    max_classification: str
    denied_tags: list[str] = Field(default_factory=list)


class RetrievalTrace(BaseModel):
    query: str
    routed_sources: list[str]
    chunks_retrieved: int
    chunks_after_rbac: int
    chunks_denied: int
    top_scores: list[float] = Field(default_factory=list)


class AskRequest(BaseModel):
    user_id: str
    question: str
    top_k: int | None = None


class Citation(BaseModel):
    id: str
    label: str
    snippet: str
    source: str
    file_path: str
    score: float


class AskResponse(BaseModel):
    answer: str
    confidence: float
    citations: list[Citation]
    routing: RoutingDecision
    rbac: RBACDecision
    retrieval_trace: RetrievalTrace
    refused: bool = False
    refusal_reason: str | None = None
    withheld_count: int = 0
    model: str = ""
    raw_context_count: int = 0


class IngestStats(BaseModel):
    files_processed: int
    chunks_created: int
    by_source: dict[str, int] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    version: str
    ollama_reachable: bool
    ollama_model: str
    index_ready: bool
    chunk_count: int = 0
    details: dict[str, Any] = Field(default_factory=dict)
