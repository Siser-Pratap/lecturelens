"""Phase 2: embed transcript chunks, store them in ChromaDB, and search them.

Every chunk is stored with metadata {video_id, index, start_time, timestamp},
so a search result can always point back to a moment in the video.
"""

from pathlib import Path
from typing import Callable, Optional

import numpy as np

MODEL_NAME = "all-MiniLM-L6-v2"
DEFAULT_PATH = Path(__file__).parent / "chroma_data"
COLLECTION = "chunks"

EmbedFn = Callable[[list[str]], np.ndarray]


def _load_model_embedder() -> EmbedFn:
    """Load the sentence-transformers model (downloads ~90 MB on first use)."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL_NAME)

    def embed(texts: list[str]) -> np.ndarray:
        # Normalised vectors: cosine similarity becomes a plain dot product
        return model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    return embed


class VectorStore:
    def __init__(self, path: Optional[Path] = DEFAULT_PATH, embed_fn: Optional[EmbedFn] = None):
        import chromadb

        # path=None keeps everything in memory (used by the tests)
        self.client = chromadb.EphemeralClient() if path is None else chromadb.PersistentClient(path=str(path))
        self.collection = self.client.get_or_create_collection(
            COLLECTION,
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,  # we always pass our own embeddings
        )
        self._embed_fn = embed_fn

    def embed(self, texts: list[str]) -> np.ndarray:
        if self._embed_fn is None:  # load the model only when first needed
            self._embed_fn = _load_model_embedder()
        return np.asarray(self._embed_fn(texts), dtype=np.float32)

    # ---------- write ----------

    def add_chunks(self, video_id: str, chunks: list[dict]) -> int:
        """Embed and store a video's chunks, replacing any earlier copy."""
        self.collection.delete(where={"video_id": video_id})
        if not chunks:
            return 0
        self.collection.add(
            ids=[f"{video_id}:{c['index']}" for c in chunks],
            embeddings=self.embed([c["text"] for c in chunks]),
            documents=[c["text"] for c in chunks],
            metadatas=[
                {
                    "video_id": video_id,
                    "index": c["index"],
                    "start_time": c["start_time"],
                    "timestamp": c["timestamp"],
                }
                for c in chunks
            ],
        )
        return len(chunks)

    # ---------- read ----------

    def count(self, video_id: str) -> int:
        return len(self.collection.get(where={"video_id": video_id}, include=[])["ids"])

    def get_chunks(self, video_id: str) -> list[dict]:
        """All chunks of a video in playback order (used for notes and quiz later)."""
        res = self.collection.get(where={"video_id": video_id}, include=["documents", "metadatas"])
        chunks = [_to_chunk(doc, meta) for doc, meta in zip(res["documents"], res["metadatas"])]
        return sorted(chunks, key=lambda c: c["index"])

    def search(self, video_id: str, question: str, k: int = 4) -> list[dict]:
        """Top-k chunks of one video for a question, best first, with a similarity score."""
        n = min(k, self.count(video_id))
        if n == 0:
            return []
        res = self.collection.query(
            query_embeddings=self.embed([question]),
            n_results=n,
            where={"video_id": video_id},
            include=["documents", "metadatas", "distances"],
        )
        return [
            {**_to_chunk(doc, meta), "score": round(1.0 - dist, 4)}  # cosine distance -> similarity
            for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
        ]

    def search_numpy(self, video_id: str, question: str, k: int = 4) -> list[dict]:
        """The same search done by hand with NumPy, to compare with ChromaDB.

        cosine(a, b) = (a . b) / (|a| * |b|)
        """
        res = self.collection.get(where={"video_id": video_id}, include=["documents", "metadatas", "embeddings"])
        if len(res["ids"]) == 0:
            return []
        matrix = np.asarray(res["embeddings"], dtype=np.float32)  # (n_chunks, dim)
        query = self.embed([question])[0]  # (dim,)

        scores = matrix @ query / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(query))
        top = np.argsort(-scores)[:k]  # highest similarity first
        return [
            {**_to_chunk(res["documents"][i], res["metadatas"][i]), "score": round(float(scores[i]), 4)}
            for i in top
        ]


def _to_chunk(text: str, meta: dict) -> dict:
    return {
        "index": meta["index"],
        "start_time": meta["start_time"],
        "timestamp": meta["timestamp"],
        "text": text,
    }


_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    """The shared store used by the API (created on first use)."""
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
