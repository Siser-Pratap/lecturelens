"""Vector store tests with a tiny fake embedder, so they run fast and offline."""

import re

import numpy as np
import pytest

from vectorstore import VectorStore

VOCAB = ["recursion", "function", "calls", "itself", "loop", "array", "index", "sorting", "pivot", "graph", "node"]


def fake_embed(texts):
    """Bag-of-words over a small vocabulary: shared words -> similar vectors."""
    vecs = []
    for text in texts:
        words = re.findall(r"[a-z]+", text.lower())
        v = np.array([words.count(w) for w in VOCAB], dtype=np.float32) + 0.01
        vecs.append(v / np.linalg.norm(v))
    return np.stack(vecs)


CHUNKS = [
    {"index": 0, "start_time": 0.0, "timestamp": "00:00", "text": "an array is a list and each index points to a slot"},
    {"index": 1, "start_time": 185.5, "timestamp": "03:05", "text": "recursion is when a function calls itself, recursion needs a base case"},
    {"index": 2, "start_time": 410.0, "timestamp": "06:50", "text": "quick sorting picks a pivot and splits the array"},
    {"index": 3, "start_time": 702.2, "timestamp": "11:42", "text": "a graph is made of node and edge, visit each node with a loop"},
]


@pytest.fixture
def store(tmp_path):
    s = VectorStore(path=tmp_path / "chroma", embed_fn=fake_embed)
    s.add_chunks("vid00000001", CHUNKS)
    return s


def test_add_and_get_chunks_in_order(store):
    assert store.count("vid00000001") == 4
    chunks = store.get_chunks("vid00000001")
    assert [c["index"] for c in chunks] == [0, 1, 2, 3]
    assert chunks[1] == CHUNKS[1]  # text and timestamps survive the round trip


def test_search_finds_relevant_chunk_with_start_time(store):
    results = store.search("vid00000001", "what is recursion?", k=2)
    assert len(results) == 2
    assert results[0]["index"] == 1
    assert results[0]["start_time"] == 185.5
    assert results[0]["timestamp"] == "03:05"
    assert results[0]["score"] > results[1]["score"]


def test_search_is_limited_to_one_video(store):
    store.add_chunks("vid00000002", [{"index": 0, "start_time": 5.0, "timestamp": "00:05", "text": "recursion recursion"}])
    results = store.search("vid00000001", "recursion", k=10)
    assert len(results) == 4  # k is capped at the video's chunk count
    assert all(r["text"] != "recursion recursion" for r in results)


def test_reprocessing_replaces_old_chunks(store):
    store.add_chunks("vid00000001", CHUNKS[:2])
    assert store.count("vid00000001") == 2


def test_unknown_video_returns_nothing(store):
    assert store.search("nothinghere", "recursion") == []
    assert store.search_numpy("nothinghere", "recursion") == []


@pytest.mark.parametrize("question", ["what is recursion?", "how does the pivot work", "graph node loop"])
def test_numpy_search_matches_chromadb(store, question):
    chroma = store.search("vid00000001", question, k=4)
    manual = store.search_numpy("vid00000001", question, k=4)
    assert [r["index"] for r in chroma] == [r["index"] for r in manual]
    assert [r["score"] for r in chroma] == pytest.approx([r["score"] for r in manual], abs=1e-3)
