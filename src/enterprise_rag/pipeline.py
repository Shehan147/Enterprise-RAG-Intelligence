"""End-to-end secure RAG pipeline."""

from __future__ import annotations

from enterprise_rag.config import settings
from enterprise_rag.generation.ollama_client import (
    OllamaGenerator,
    chunks_to_citations,
    compute_confidence,
)
from enterprise_rag.models import AskRequest, AskResponse
from enterprise_rag.rbac import get_rbac_context, is_sensitive_query
from enterprise_rag.retrieval.hybrid import HybridRetriever
from enterprise_rag.routing.query_router import route_query


class EnterpriseRAGPipeline:
    def __init__(self) -> None:
        self.retriever = HybridRetriever()
        self.generator = OllamaGenerator()

    async def ask(self, request: AskRequest) -> AskResponse:
        sensitive, reason = is_sensitive_query(request.question)
        if sensitive:
            rbac = get_rbac_context(request.user_id)
            return AskResponse(
                answer=reason or "Query blocked by security policy.",
                confidence=0.0,
                citations=[],
                routing=route_query(request.question, rbac.allowed_sources),
                rbac=rbac,
                retrieval_trace=self._empty_trace(request.question),
                refused=True,
                refusal_reason=reason,
                model=settings.ollama_model,
            )

        rbac = get_rbac_context(request.user_id)
        routing = route_query(request.question, rbac.allowed_sources)
        chunks, trace = self.retriever.retrieve(
            request.question,
            rbac,
            routing,
            top_k=request.top_k,
        )

        withheld = trace.chunks_denied
        if not chunks:
            return AskResponse(
                answer=(
                    "No authorized information was found for your question. "
                    "This may be due to RBAC restrictions or no matching records in accessible silos."
                ),
                confidence=0.0,
                citations=[],
                routing=routing,
                rbac=rbac,
                retrieval_trace=trace,
                refused=False,
                withheld_count=withheld,
                model=settings.ollama_model,
                raw_context_count=0,
            )

        ollama_ok, _ = await self.generator.health()
        if ollama_ok:
            try:
                answer = await self.generator.generate(request.question, chunks)
            except Exception:
                answer = self.generator.generate_fallback(request.question, chunks)
        else:
            answer = self.generator.generate_fallback(request.question, chunks)

        confidence = compute_confidence(chunks)
        if confidence < settings.min_confidence:
            answer += (
                "\n\n_Note: Retrieval confidence is low; verify citations against source systems._"
            )

        return AskResponse(
            answer=answer,
            confidence=confidence,
            citations=chunks_to_citations(chunks),
            routing=routing,
            rbac=rbac,
            retrieval_trace=trace,
            refused=False,
            withheld_count=withheld,
            model=settings.ollama_model,
            raw_context_count=len(chunks),
        )

    def ask_sync(self, request: AskRequest) -> AskResponse:
        import asyncio

        return asyncio.run(self.ask(request))

    @staticmethod
    def _empty_trace(question: str):
        from enterprise_rag.models import RetrievalTrace

        return RetrievalTrace(
            query=question,
            routed_sources=[],
            chunks_retrieved=0,
            chunks_after_rbac=0,
            chunks_denied=0,
        )
