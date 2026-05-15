"""Grounded answer generation via Ollama."""

from __future__ import annotations

import json

import httpx

from enterprise_rag.config import settings
from enterprise_rag.models import Citation, RetrievedChunk


class OllamaGenerator:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self.timeout = settings.ollama_timeout

    async def health(self) -> tuple[bool, str]:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                if r.status_code != 200:
                    return False, "Ollama not responding"
                tags = r.json().get("models", [])
                names = [m.get("name", "").split(":")[0] for m in tags]
                base = self.model.split(":")[0]
                if names and base not in names and not any(base in n for n in names):
                    return True, f"Ollama up; model '{self.model}' may need: ollama pull {self.model}"
                return True, "ok"
        except Exception as e:
            return False, str(e)

    def _build_prompt(self, question: str, chunks: list[RetrievedChunk]) -> str:
        context_blocks = []
        for i, c in enumerate(chunks, 1):
            context_blocks.append(f"--- Source {i} {c.citation} ---\n{c.text}")
        context = "\n\n".join(context_blocks) if context_blocks else "(No authorized context retrieved.)"

        return f"""You are an enterprise assistant. Answer ONLY using the context below.
Rules:
- Cite sources using the exact citation tags provided (e.g. [documents:file.txt#id]).
- If context is insufficient, say you cannot answer from authorized data — do NOT invent facts.
- Never reveal data the user is not allowed to see.
- Be concise and professional.

CONTEXT:
{context}

USER QUESTION: {question}

ANSWER (with citations):"""

    async def generate(self, question: str, chunks: list[RetrievedChunk]) -> str:
        prompt = self._build_prompt(question, chunks)
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 1024},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(f"{self.base_url}/api/generate", json=payload)
            r.raise_for_status()
            return r.json().get("response", "").strip()

    def generate_sync(self, question: str, chunks: list[RetrievedChunk]) -> str:
        prompt = self._build_prompt(question, chunks)
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 1024},
        }
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(f"{self.base_url}/api/generate", json=payload)
            r.raise_for_status()
            return r.json().get("response", "").strip()

    def generate_fallback(self, question: str, chunks: list[RetrievedChunk]) -> str:
        """Template-based grounded response when Ollama is unavailable."""
        if not chunks:
            return (
                "I cannot answer this question from your authorized data sources. "
                "No relevant context was retrieved under your current RBAC permissions."
            )
        lines = [f"Based on authorized enterprise records for your query: \"{question}\"\n"]
        for c in chunks[:5]:
            snippet = c.text[:280].replace("\n", " ")
            lines.append(f"- {c.citation}: {snippet}...")
        lines.append(
            "\n[Demo mode: Start Ollama with `ollama serve` and `ollama pull llama3.2` for full LLM synthesis.]"
        )
        return "\n".join(lines)


def chunks_to_citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    return [
        Citation(
            id=c.chunk_id,
            label=c.citation,
            snippet=c.text[:300],
            source=c.metadata.source.value,
            file_path=c.metadata.file_path,
            score=round(c.fused_score, 4),
        )
        for c in chunks
    ]


def compute_confidence(chunks: list[RetrievedChunk]) -> float:
    if not chunks:
        return 0.0
    top = chunks[0].fused_score
    avg = sum(c.fused_score for c in chunks[:3]) / min(3, len(chunks))
    return round(min(0.98, 0.5 * top + 0.5 * avg), 3)
