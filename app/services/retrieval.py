"""Finding similar past projects. Two interchangeable retrievers behind one interface.

- ChromaRetriever: semantic search with a multilingual embedding model (finds meaning, works for Arabic).
- KeywordRetriever: plain word overlap, no downloads. Used as a safety net if Chroma cannot start.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.services.projects import PastProject, retrieve_similar
from app.services.rfp import render_segments, segment_rfp

log = logging.getLogger(__name__)

CHUNK_CHARS = 500  # small embedding models read about 128 tokens, so we search by chunk
MAX_CHUNKS = 40


class Retriever(Protocol):
    kind: str  # 'semantic' or 'keyword'

    def search(self, rfp_text: str, k: int = 3) -> list[tuple[PastProject, float]]: ...


class KeywordRetriever:
    kind = "keyword"

    def __init__(self, projects: list[PastProject]) -> None:
        self._projects = projects

    def search(self, rfp_text: str, k: int = 3) -> list[tuple[PastProject, float]]:
        return retrieve_similar(rfp_text, self._projects, k)


def chunk_rfp(rfp_text: str, size: int = CHUNK_CHARS, limit: int = MAX_CHUNKS) -> list[str]:
    """Merge segments into chunks of about `size` characters. Keep at most `limit`, spread evenly."""
    chunks: list[str] = []
    buffer = ""
    for segment in segment_rfp(rfp_text):
        if buffer and len(buffer) + len(segment.text) > size:
            chunks.append(buffer)
            buffer = ""
        buffer = f"{buffer} {segment.text}".strip()
    if buffer:
        chunks.append(buffer)
    if len(chunks) > limit:
        step = len(chunks) / limit
        chunks = [chunks[int(i * step)] for i in range(limit)]
    return chunks


def project_document(p: PastProject) -> str:
    return f"{p.title}. {p.summary} Tags: {', '.join(p.tech_tags)}"


class ChromaRetriever:
    kind = "semantic"

    def __init__(self, projects: list[PastProject], path: Path, embedding_function, name: str = "past_projects") -> None:
        import chromadb  # imported here so the keyword retriever works without it

        self._projects = {p.id: p for p in projects if p.split == "train"}  # test projects stay hidden
        self._client = chromadb.PersistentClient(path=str(path))
        self._collection = self._client.get_or_create_collection(
            name=name,
            embedding_function=embedding_function,
            configuration={"hnsw": {"space": "cosine"}},
        )
        self.sync()

    def sync(self) -> int:
        """Make the index match past_projects.json. Only new or changed projects are embedded again."""
        existing = self._collection.get(include=["metadatas"])
        known = {i: (m or {}).get("doc_hash") for i, m in zip(existing["ids"], existing["metadatas"])}
        stale = [i for i in known if i not in self._projects]
        if stale:
            self._collection.delete(ids=stale)
        todo, docs, metas = [], [], []
        for pid, p in self._projects.items():
            doc = project_document(p)
            digest = hashlib.sha1(doc.encode("utf-8")).hexdigest()[:16]
            if known.get(pid) != digest:
                todo.append(pid)
                docs.append(doc)
                metas.append({"doc_hash": digest, "estimated_hours": p.estimated_hours, "actual_hours": p.actual_hours})
        if todo:
            self._collection.upsert(ids=todo, documents=docs, metadatas=metas)
        return len(todo)

    def search(self, rfp_text: str, k: int = 3) -> list[tuple[PastProject, float]]:
        chunks = chunk_rfp(rfp_text)
        total = self._collection.count()
        if not chunks or total == 0:
            return []
        result = self._collection.query(query_texts=chunks, n_results=min(3, total), include=["distances"])
        sims: dict[str, list[float]] = {}
        for ids_row, dist_row in zip(result["ids"], result["distances"]):
            for pid, dist in zip(ids_row, dist_row):
                sims.setdefault(pid, []).append(max(0.0, 1.0 - dist))  # cosine distance -> similarity
        # a project is relevant if it matches several parts of the RFP: average its two best chunks
        scored = [(pid, sum(sorted(v, reverse=True)[:2]) / 2) for pid, v in sims.items()]
        scored.sort(key=lambda x: x[1], reverse=True)
        return [(self._projects[pid], score) for pid, score in scored[:k] if pid in self._projects]


@dataclass
class RetrieverBundle:
    retriever: Retriever
    warnings: list[str] = field(default_factory=list)


def build_embedding_function(model_name: str):
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

    return SentenceTransformerEmbeddingFunction(model_name=model_name)


def make_retriever(mode: str, projects: list[PastProject], chroma_dir: Path, model_name: str) -> RetrieverBundle:
    if mode == "keyword":
        return RetrieverBundle(KeywordRetriever(projects))
    try:
        retriever = ChromaRetriever(projects, chroma_dir, build_embedding_function(model_name))
        return RetrieverBundle(retriever)
    except Exception as exc:  # missing model, no internet on first run, broken install
        log.warning("Chroma retriever unavailable: %s", exc)
        return RetrieverBundle(
            KeywordRetriever(projects),
            [f"Semantic search is unavailable ({type(exc).__name__}), so keyword search was used."],
        )
