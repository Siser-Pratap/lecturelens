"""Phase 4: study notes and a multiple-choice quiz for a processed video.

Notes: long lectures don't fit well in one prompt, so the transcript is split
into ~40-minute batches, each batch is summarised (in parallel), and the parts
are merged into one set of notes.

Quiz: questions come from excerpts spread across the whole video. The JSON is
validated question by question; if too few are valid, we retry once.
"""

import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from chat import clean_citations, to_seconds
from llm import LLMError, ask_llm

NOTES_BATCH_WORDS = 6000  # ~40 minutes of speech per notes batch
NOTES_WORKERS = 4  # parallel LLM calls (kept low for free-tier rate limits)
QUIZ_MAX_WORDS = 15000  # excerpt budget for one quiz prompt
QUIZ_QUESTIONS = 10
QUIZ_MIN_QUESTIONS = 5  # after the retry, accept a shorter quiz rather than failing
OPTIONS_PER_QUESTION = 4

Ask = Callable[..., str]


def _words(chunk: dict) -> int:
    return len(chunk["text"].split())


def _excerpts(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{c['timestamp']}] {c['text']}" for c in chunks)


# ---------------------------------------------------------------- notes

NOTES_PART_PROMPT = """You are writing study notes for part {part} of {total} of a lecture video,
using only the transcript excerpts below. Each excerpt starts with the time label
where it begins. The excerpts are auto-generated captions, so expect small errors.

Write Markdown:
- One "### " heading per topic, ending with the time label where that topic
  starts, copied exactly from the excerpts, e.g. "### Binary search [1:34:15]".
- Under each heading, 2-6 concise bullet points: definitions, key ideas, steps,
  and examples. Use short code snippets only if the lecture shows code.
- Skip greetings, sponsor messages, and filler.
- Write maths as plain text, e.g. O(n log n), not LaTeX.
- Use only the excerpts, not outside knowledge.

Excerpts:
{excerpts}"""

NOTES_COMBINE_PROMPT = """Below are study notes for consecutive parts of one lecture video, in order.
Merge them into a single set of study notes in Markdown with this structure:

# <a short title for the lecture>
<a 2-3 sentence overview of what the lecture covers>

## <topic heading> [time label]
- bullet points

(one "## " section per main topic, in lecture order; merge topics that continue
from one part into the next; you may keep "### " sub-headings for sub-topics)

## Key takeaways
- 5-8 bullets with the most important ideas

Rules:
- Keep each heading's time label exactly as written in the notes; never invent one.
- Do not add information that is not in the notes.
- Write maths as plain text, e.g. O(n log n), not LaTeX.

Notes:
{parts}"""


LATEX_REPLACEMENTS = [
    (r"\\mathcal\{O\}", "O"), (r"\\Theta", "Θ"), (r"\\Omega", "Ω"), (r"\\times", "×"),
    (r"\\cdot", "·"), (r"\\le(q)?\b", "≤"), (r"\\ge(q)?\b", "≥"), (r"\\log\b", "log"),
    (r"\\(text|mathrm)\{([^{}]*)\}", r"\2"),
]


def strip_latex(text: str) -> str:
    """'$O(n \\log n)$' -> 'O(n log n)'. Only touches short inline $...$ spans, not code."""
    def plain(match: re.Match) -> str:
        inner = match.group(1)
        for pattern, repl in LATEX_REPLACEMENTS:
            inner = re.sub(pattern, repl, inner)
        return re.sub(r"\s+", " ", inner).strip()

    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.S)  # leave code untouched
    return "".join(p if p.startswith("`") else re.sub(r"\$(\S(?:[^$\n]{0,78}\S)?)\$", plain, p) for p in parts)


def batch_chunks(chunks: list[dict], max_words: int = NOTES_BATCH_WORDS) -> list[list[dict]]:
    """Split chunks (in playback order) into consecutive batches of about max_words."""
    batches, current, words = [], [], 0
    for chunk in chunks:
        if current and words + _words(chunk) > max_words:
            batches.append(current)
            current, words = [], 0
        current.append(chunk)
        words += _words(chunk)
    if current:
        batches.append(current)
    return batches


def generate_notes(chunks: list[dict], ask: Ask = ask_llm) -> dict:
    if not chunks:
        raise ValueError("No transcript chunks to summarise.")
    batches = batch_chunks(chunks)

    def summarise(item):
        i, batch = item
        return ask(NOTES_PART_PROMPT.format(part=i + 1, total=len(batches), excerpts=_excerpts(batch)), temperature=0.3)

    with ThreadPoolExecutor(max_workers=NOTES_WORKERS) as pool:
        parts = list(pool.map(summarise, enumerate(batches)))  # map keeps lecture order

    merged = ask(NOTES_COMBINE_PROMPT.format(parts="\n\n---\n\n".join(parts)), temperature=0.3)
    notes, cited = clean_citations(strip_latex(merged), chunks)
    return {
        "notes": notes,  # Markdown with [mm:ss] labels on headings
        "sections": [{"timestamp": c["timestamp"], "start_time": c["start_time"]} for c in cited],
        "llm_calls": len(batches) + 1,
    }


# ---------------------------------------------------------------- quiz

QUIZ_PROMPT = """Write {n} multiple-choice questions that test a student's understanding of
this lecture, using only the transcript excerpts below. Each excerpt starts with
the time label where it begins. The excerpts are auto-generated captions.

Rules:
- Spread the questions across the whole lecture, not just the beginning.
- Test concepts and reasoning, not trivia (exact wording, the speaker, numbers
  mentioned in passing, sponsor messages).
- Each question has one correct "answer" and 3 "wrong_options". Wrong options
  must be plausible but clearly wrong to someone who understood the lecture.
- The answer and the wrong options must have the same length and level of
  detail (within a few words of each other). Do not make the answer the
  longest, most specific, or most carefully qualified option.
- Do not write options like "All of the above" or "None of the above".
- Write maths as plain text, e.g. O(n log n), not LaTeX.
- "explanation": one sentence saying why the answer is right.
- "timestamp": the time label of the excerpt the question is based on,
  copied exactly, e.g. "12:34".

Reply with JSON only, in this shape:
{{"questions": [{{"question": "...", "answer": "...",
"wrong_options": ["...", "...", "..."], "explanation": "...", "timestamp": "12:34"}}]}}

Excerpts:
{excerpts}"""


def spread_chunks(chunks: list[dict], max_words: int = QUIZ_MAX_WORDS) -> list[dict]:
    """All chunks if they fit, else evenly spaced ones covering the whole video."""
    total = sum(_words(c) for c in chunks)
    if total <= max_words:
        return chunks
    keep = max(1, len(chunks) * max_words // total)
    step = len(chunks) / keep
    return [chunks[int(i * step)] for i in range(keep)]


def parse_json(raw: str):
    """json.loads that tolerates a ```json fence around the reply."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    return json.loads(text)


def validate_questions(data, chunks: list[dict]) -> list[dict]:
    """Keep only well-formed questions; turn {answer, wrong_options} into options + answer_index."""
    items = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    by_second = {int(c["start_time"]): c for c in chunks}

    valid, seen = [], set()
    for q in items:
        if not isinstance(q, dict):
            continue
        question = str(q.get("question") or "").strip()
        answer = str(q.get("answer") or "").strip()
        wrong = q.get("wrong_options")
        if not question or question.lower() in seen or not answer:
            continue
        if not isinstance(wrong, list) or len(wrong) != OPTIONS_PER_QUESTION - 1:
            continue
        options = [answer] + [str(o).strip() for o in wrong]
        if any(not o for o in options) or len({o.lower() for o in options}) != OPTIONS_PER_QUESTION:
            continue

        chunk = None
        try:
            chunk = by_second.get(to_seconds(str(q.get("timestamp", "")).strip("[] ")))
        except ValueError:
            pass  # not a time label; the question is still fine without one

        question, options = strip_latex(question), [strip_latex(o) for o in options]
        seen.add(question.lower())
        valid.append({
            "question": question,
            "options": options,
            "answer_index": 0,  # the answer goes first here; shuffle_options moves it
            "explanation": strip_latex(str(q.get("explanation") or "").strip()),
            "timestamp": chunk["timestamp"] if chunk else None,
            "start_time": chunk["start_time"] if chunk else None,
        })
    return valid


def shuffle_options(question: dict, rng: random.Random) -> dict:
    """LLMs favour certain answer positions; shuffle so the answer could be anywhere."""
    order = list(range(OPTIONS_PER_QUESTION))
    rng.shuffle(order)
    return {
        **question,
        "options": [question["options"][i] for i in order],
        "answer_index": order.index(question["answer_index"]),
    }


def generate_quiz(
    chunks: list[dict], n: int = QUIZ_QUESTIONS, ask: Ask = ask_llm, rng: Optional[random.Random] = None
) -> dict:
    if not chunks:
        raise ValueError("No transcript chunks to build a quiz from.")
    rng = rng or random.Random()
    selected = spread_chunks(chunks)
    prompt = QUIZ_PROMPT.format(n=n, excerpts=_excerpts(selected))

    best: list[dict] = []
    for attempt in range(2):  # first try + one retry
        raw = ask(prompt, temperature=0.4, json_mode=True)
        try:
            questions = validate_questions(parse_json(raw), selected)
        except (json.JSONDecodeError, ValueError):
            questions = []
        if len(questions) > len(best):
            best = questions
        if len(best) >= n:
            break

    if len(best) < min(n, QUIZ_MIN_QUESTIONS):
        raise LLMError("Couldn't build a valid quiz for this video. Please try again.")
    return {"questions": [shuffle_options(q, rng) for q in best[:n]], "attempts": attempt + 1}
