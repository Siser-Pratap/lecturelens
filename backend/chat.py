"""Phase 3: answer a question about a video, citing [mm:ss] timestamps.

Flow: search the video's chunks -> if nothing is relevant enough, say "not
covered" without calling the LLM -> otherwise ask the LLM to answer only from
those chunks -> keep only timestamps that belong to the chunks we sent.
"""

import re
from typing import Callable

from formatting import strip_latex
from llm import ask_llm

TOP_K = 8  # 8 chunks x ~200 words = ~1,600 words of context
# Measured with 200-word chunks on two lectures: on-topic questions scored 0.42-0.80,
# off-topic ones at most 0.31. Below this we skip the LLM entirely.
MIN_SCORE = 0.35
NOT_COVERED_TOKEN = "NOT_COVERED"
NOT_COVERED_ANSWER = "This isn't covered in this video."

# [12:34], [1:02:05], and grouped ones like [12:34, 1:02:05] (models sometimes do that)
LABEL = r"\d{1,2}(?::\d{1,2}){1,2}"  # loose on purpose: [3:5:31] -> 3:05:31
TIMESTAMP_RE = re.compile(rf"\[\s*({LABEL}(?:\s*[,;]\s*{LABEL})*)\s*\]")

PROMPT = """You are a teaching assistant helping a student understand a lecture video.
Answer the question using ONLY the transcript excerpts below. Each excerpt starts
with a time label showing where it begins in the video. The excerpts are
auto-generated captions, so expect small transcription errors.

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


def build_prompt(question: str, chunks: list[dict]) -> str:
    ordered = sorted(chunks, key=lambda c: c["start_time"])  # playback order reads naturally
    excerpts = "\n\n".join(f"[{c['timestamp']}] {c['text']}" for c in ordered)
    return PROMPT.format(token=NOT_COVERED_TOKEN, excerpts=excerpts, question=question.strip())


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
    chunks = store.search(video_id, question, k=TOP_K)
    not_covered = {"answer": NOT_COVERED_ANSWER, "covered": False, "citations": [], "sources": []}

    if not chunks or chunks[0]["score"] < MIN_SCORE:
        return not_covered  # nothing relevant: don't spend an LLM call

    raw = ask(build_prompt(question, chunks))
    if raw.strip().upper().startswith(NOT_COVERED_TOKEN):  # the model says the excerpts lack the answer
        return not_covered

    answer, cited = clean_citations(strip_latex(raw), chunks)
    return {
        "answer": answer,
        "covered": True,
        # what the answer cites, in order: the frontend turns these into seek buttons
        "citations": [{"timestamp": c["timestamp"], "start_time": c["start_time"]} for c in cited],
        # everything the answer was allowed to use, best match first
        "sources": [_source(c) for c in chunks],
    }

