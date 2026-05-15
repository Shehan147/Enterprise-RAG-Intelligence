"""Hybrid semantic + BM25 retrieval with RBAC enforcement."""

from __future__ import annotations

import logging

import chromadb
from chromadb.config import Settings as ChromaSettings
from rank_bm25 import BM25Okapi

from enterprise_rag.config import settings
from enterprise_rag.embeddings import embedding_mode, get_embedding_model
from enterprise_rag.models import (
    ChunkMetadata,
    DataSource,
    RBACDecision,
    RetrievedChunk,
    RetrievalTrace,
    RoutingDecision,
)
from enterprise_rag.rbac import chunk_allowed_for_user

logger = logging.getLogger(__name__)


class HybridRetriever:
    def __init__(self) -> None:
        self._embedder = None
        self._mode = "bm25_only"
        self._collection = None
        self._bm25: BM25Okapi | None = None
        self._corpus_ids: list[str] = []
        self._corpus_texts: list[str] = []
        self._corpus_metas: list[dict] = []
        self._loaded = False

    def warmup(self) -> str:
        """Load index at startup. Returns retrieval mode."""
        self._ensure_loaded()
        return self._mode

    @property
    def retrieval_mode(self) -> str:
        return self._mode

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return

        chroma_path = settings.resolved_chroma_dir
        client = chromadb.PersistentClient(
            path=str(chroma_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = client.get_collection(settings.collection_name)

        data = self._collection.get(include=["documents", "metadatas"])
        self._corpus_ids = data["ids"] or []
        self._corpus_texts = data["documents"] or []
        self._corpus_metas = data["metadatas"] or []
        if not self._corpus_ids:
            self._bm25 = None
            self._embedder, self._mode = get_embedding_model()
            self._loaded = True
            logger.warning("Index is empty — run: python scripts/ingest.py")
            return
        tokenized = [doc.lower().split() for doc in self._corpus_texts]
        self._bm25 = BM25Okapi(tokenized)

        self._embedder, self._mode = get_embedding_model()
        self._loaded = True
        logger.info("Retriever ready: %s chunks, mode=%s", len(self._corpus_ids), self._mode)

    @property
    def chunk_count(self) -> int:
        self._ensure_loaded()
        return len(self._corpus_ids)

    def _meta_from_dict(self, d: dict) -> ChunkMetadata:
        return ChunkMetadata(
            chunk_id=d["chunk_id"],
            source=DataSource(d["source"]),
            file_path=d["file_path"],
            classification=d.get("classification", "internal"),
            allowed_roles=[r for r in d.get("allowed_roles", "").split(",") if r],
            tags=[t for t in d.get("tags", "").split(",") if t],
            denied_tags=[t for t in d.get("denied_tags", "").split(",") if t],
            row_ref=d.get("row_ref") or None,
            chunk_index=int(d.get("chunk_index", 0)),
        )

    def _build_chunk(
        self,
        idx: int,
        sem_scores: dict[str, float],
        bm25_raw,
        bm25_max: float,
        alpha: float,
    ) -> RetrievedChunk | None:
        cid = self._corpus_ids[idx]
        text = self._corpus_texts[idx]
        meta = self._meta_from_dict(self._corpus_metas[idx])
        s_score = sem_scores.get(cid, 0.0)
        b_score = float(bm25_raw[idx]) / bm25_max
        if self._mode == "bm25_only":
            fused = b_score
        else:
            fused = alpha * s_score + (1 - alpha) * b_score
        citation = f"[{meta.source.value}:{meta.file_path}#{meta.chunk_id}]"
        if meta.row_ref:
            citation = f"[{meta.source.value}:{meta.row_ref}]"
        return RetrievedChunk(
            chunk_id=cid,
            text=text,
            metadata=meta,
            semantic_score=s_score,
            bm25_score=b_score,
            fused_score=fused,
            citation=citation,
        )

    def retrieve(
        self,
        question: str,
        rbac: RBACDecision,
        routing: RoutingDecision,
        top_k: int | None = None,
    ) -> tuple[list[RetrievedChunk], RetrievalTrace]:
        self._ensure_loaded()
        if not self._corpus_ids or self._bm25 is None:
            trace = RetrievalTrace(
                query=question,
                routed_sources=[s.value for s in routing.selected_sources],
                chunks_retrieved=0,
                chunks_after_rbac=0,
                chunks_denied=0,
            )
            return [], trace
        k = top_k or settings.top_k
        alpha = settings.hybrid_alpha

        sem_scores: dict[str, float] = {}
        total_sem = 0

        if self._mode == "hybrid" and self._embedder is not None:
            q_emb = self._embedder.encode([question]).tolist()
            sem_results = self._collection.query(
                query_embeddings=q_emb,
                n_results=min(k * 4, max(len(self._corpus_ids), 1)),
                include=["documents", "metadatas", "distances"],
            )
            total_sem = len(sem_results["ids"][0])
            for i, cid in enumerate(sem_results["ids"][0]):
                dist = sem_results["distances"][0][i]
                sem_scores[cid] = max(0.0, 1.0 - dist)
            sem_ids = set(sem_results["ids"][0])
        else:
            sem_ids = set()

        bm25_raw = self._bm25.get_scores(question.lower().split())
        bm25_max = max(bm25_raw) if len(bm25_raw) else 1.0
        bm25_max = bm25_max or 1.0

        candidates: dict[str, RetrievedChunk] = {}
        denied = 0

        indices = range(len(self._corpus_ids))
        if self._mode == "bm25_only":
            indices = sorted(indices, key=lambda i: bm25_raw[i], reverse=True)[: k * 6]
        else:
            indices = list(indices)

        for idx in indices:
            meta = self._meta_from_dict(self._corpus_metas[idx])
            if meta.source.value not in rbac.allowed_sources:
                denied += 1
                continue
            if not chunk_allowed_for_user(meta, rbac):
                denied += 1
                continue

            chunk = self._build_chunk(idx, sem_scores, bm25_raw, bm25_max, alpha)
            if chunk.fused_score <= 0 and self._mode == "bm25_only":
                continue
            candidates[chunk.chunk_id] = chunk

        for cid in sem_ids:
            if cid in candidates:
                continue
            idx = self._corpus_ids.index(cid)
            meta = self._meta_from_dict(self._corpus_metas[idx])
            if not chunk_allowed_for_user(meta, rbac):
                denied += 1
                continue
            candidates[cid] = self._build_chunk(idx, sem_scores, bm25_raw, bm25_max, alpha)

        ranked = sorted(candidates.values(), key=lambda c: c.fused_score, reverse=True)[:k]

        trace = RetrievalTrace(
            query=question,
            routed_sources=[s.value for s in routing.selected_sources],
            chunks_retrieved=total_sem if total_sem else len(indices),
            chunks_after_rbac=len(ranked),
            chunks_denied=denied,
            top_scores=[round(c.fused_score, 4) for c in ranked[:5]],
        )
        return ranked, trace
