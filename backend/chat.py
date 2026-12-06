"""Phase 3: answer a question about a video, citing [mm:ss] timestamps.

Flow: search the video's chunks -> if nothing is relevant enough, say "not
covered" without calling the LLM -> otherwise ask the LLM to answer only from
those chunks -> keep only timestamps that belong to the chunks we sent.
"""

import re
from typing import Callable

import numpy as np

from formatting import strip_latex
from llm import ask_llm

TOP_K = 8  # 8 chunks x ~200 words = ~1,600 words of context
# Measured with 200-word chunks on two lectures: on-topic questions scored 0.42-0.80,
# off-topic ones at most 0.31. Below this we skip the LLM entirely.
MIN_SCORE = 0.35

# Broad questions ("What's this video about?") match no single chunk well, so they used to score
# under MIN_SCORE. We spot them by similarity to these examples (same embedding model) and answer
# from chunks spread across the whole video plus the best matches. Measured: overview questions
# scored 0.52-0.93 against these, specific ones mostly 0.10-0.40. A false positive is harmless
# because the best-matching chunks are still included.
OVERVIEW_EXAMPLES = [
    "What is this video about?",
    "Summarize this lecture.",
    "What are the main topics covered in this video?",
    "What does this lecture teach?",
    "What will I learn from this video?",
    "Give me an overview of the lecture.",
    "What are the key takeaways?",
    "What is the main idea of this video?",
    "What's the gist of this talk?",
    "What is the main point the speaker makes?",
    "TL;DR of this video",
]
OVERVIEW_MIN_SIMILARITY = 0.5
OVERVIEW_SPREAD = 8  # chunks sampled evenly across the video
OVERVIEW_TOP = 4  # plus the best matches for the question

NOT_COVERED_TOKEN = "NOT_COVERED"
NOT_COVERED_ANSWER = "This isn't covered in this video."

# [12:34], [1:02:05], and grouped ones like [12:34, 1:02:05] (models sometimes do that)
LABEL = r"\d{1,2}(?::\d{1,2}){1,2}"  # loose on purpose: [3:5:31] -> 3:05:31
TIMESTAMP_RE = re.compile(rf"\[\s*({LABEL}(?:\s*[,;]\s*{LABEL})*)\s*\]")

PROMPT = """You are a teaching assistant helping a student understand a lecture video.
Answer the question using ONLY the transcript excerpts below. Each excerpt starts
with a time label showing where it begins in the video. The excerpts are
auto-generated captions, so expect small transcription errors.{note}

Rules:
- Use only the excerpts, not outside knowledge.
- After each point, cite the excerpt it came from with its time label in square
  brackets, exactly as written, for example [12:34]. Cite one label per bracket.
- Be clear and concise: 2-6 sentences, or a few short bullet points.
- Write maths as plain text, e.g. O(n log n), not LaTeX.
- Don't comment on the excerpts' wording or whether an exact phrase appears;
  just answer the question.
- If the excerpts do not answer the question, reply with exactly: {token}

Excerpts:
{excerpts}

Question: {question}
Answer:"""


NOTES = {
    "search": "",
    "overview": "\nThe excerpts are samples from across the whole video, so you can describe\nwhat the video covers overall.",
    "whole": "\nThe excerpts are the complete transcript of the video.",
}


def build_prompt(question: str, chunks: list[dict], mode: str = "search") -> str:
    ordered = sorted(chunks, key=lambda c: c["start_time"])  # playback order reads naturally
    excerpts = "\n\n".join(f"[{c['timestamp']}] {c['text']}" for c in ordered)
    return PROMPT.format(token=NOT_COVERED_TOKEN, excerpts=excerpts, question=question.strip(), note=NOTES[mode])


def is_overview_question(store, question: str) -> bool:
    """True for broad questions about the whole video, judged by meaning (handles any wording)."""
    vectors = store.embed(OVERVIEW_EXAMPLES + [question])
    examples, q = vectors[:-1], vectors[-1]
    similarity = examples @ q / (np.linalg.norm(examples, axis=1) * np.linalg.norm(q))
    return float(similarity.max()) >= OVERVIEW_MIN_SIMILARITY


def spread(chunks: list[dict], n: int) -> list[dict]:
    """n chunks evenly spaced from first to last (all of them if there are fewer)."""
    if len(chunks) <= n:
        return chunks
    return [chunks[round(i * (len(chunks) - 1) / (n - 1))] for i in range(n)]


def select_chunks(store, video_id: str, question: str) -> tuple[str, list[dict]]:
    """Pick the excerpts for a question. Returns (mode, chunks)."""
    if store.count(video_id) <= TOP_K:
        # The whole video fits in one prompt: send all of it and let the LLM judge relevance.
        # (Also rescues typos like "physiscs", which embed poorly.)
        return "whole", store.get_chunks(video_id)
    if is_overview_question(store, question):
        best = store.search(video_id, question, k=OVERVIEW_TOP)
        picked = {c["index"]: c for c in spread(store.get_chunks(video_id), OVERVIEW_SPREAD)}
        picked.update({c["index"]: c for c in best})
        return "overview", list(picked.values())
    return "search", store.search(video_id, question, k=TOP_K)


def to_seconds(label: str) -> int:
    """'02:05' -> 125, '1:02:05' -> 3725."""
    seconds = 0
    for part in label.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds


def clean_citations(answer: str, chunks: list[dict]) -> tuple[str, list[dict]]:
    """Keep citations that match a chunk we sent (normalising e.g. [2:05] -> [02:05]);
    drop invented ones. Returns the cleaned answer and the cited chunks in order."""
    by_second = {int(c["start_time"]): c for c in chunks}
    cited: list[dict] = []

    def replace(match: re.Match) -> str:
        labels = []
        for label in re.split(r"\s*[,;]\s*", match.group(1)):
            chunk = by_second.get(to_seconds(label))
            if chunk is None:
                continue  # the model made this timestamp up
            if chunk not in cited:
                cited.append(chunk)
            labels.append(f"[{chunk['timestamp']}]")
        return "".join(labels)  # one label per bracket, e.g. [01:05][12:34]

    cleaned = TIMESTAMP_RE.sub(replace, answer)
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)  # tidy spaces left by removed labels
    cleaned = re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned).strip()  # keep line-start indentation
    return cleaned, cited


def _source(chunk: dict) -> dict:
    return {
        "timestamp": chunk["timestamp"],
        "start_time": chunk["start_time"],
        "score": chunk.get("score"),
        "text": chunk["text"],
    }


def answer_question(store, video_id: str, question: str, ask: Callable[[str], str] = ask_llm) -> dict:
    mode, chunks = select_chunks(store, video_id, question)
    not_covered = {"answer": NOT_COVERED_ANSWER, "covered": False, "citations": [], "sources": []}

    if not chunks or (mode == "search" and chunks[0]["score"] < MIN_SCORE):
        return not_covered  # nothing relevant: don't spend an LLM call

    raw = ask(build_prompt(question, chunks, mode))
    if raw.strip().upper().startswith(NOT_COVERED_TOKEN):  # the model says the excerpts lack the answer
        return not_covered

    answer, cited = clean_citations(strip_latex(raw), chunks)
    return {
        "answer": answer,
        "covered": True,
        # what the answer cites, in order: the frontend turns these into seek buttons
        "citations": [{"timestamp": c["timestamp"], "start_time": c["start_time"]} for c in cited],
        # everything the answer was allowed to use (best match first when searched)
        "sources": [_source(c) for c in chunks],
    }

