"""Notes and quiz tests with a fake LLM: no network."""

import json
import random
import re

import pytest

from generate import (
    batch_chunks,
    generate_notes,
    generate_quiz,
    normalise_label,
    parse_json,
    shuffle_options,
    spread_chunks,
    validate_questions,
)
from formatting import strip_latex
from llm import LLMError
from transcript import format_timestamp


def make_chunks(n, words=400, gap=150.0):
    return [
        {"index": i, "start_time": i * gap, "timestamp": format_timestamp(i * gap), "text": " ".join(["word"] * words)}
        for i in range(n)
    ]


def good_question(i, ts="00:00"):
    return {
        "question": f"Question {i}?",
        "answer": f"right {i}",
        "wrong_options": [f"wrong a{i}", f"wrong b{i}", f"wrong c{i}"],
        "explanation": "Because.",
        "timestamp": ts,
    }


class ScriptedLLM:
    """Returns the scripted replies in order (or a function of the prompt)."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, prompt, **kwargs):
        self.calls.append({"prompt": prompt, **kwargs})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return reply(prompt) if callable(reply) else reply


# ---------------------------------------------------------------- notes

def test_batch_chunks_keeps_order_and_respects_budget():
    batches = batch_chunks(make_chunks(10), max_words=1000)  # 400 words each -> 2 per batch
    assert [len(b) for b in batches] == [2, 2, 2, 2, 2]
    assert [c["index"] for b in batches for c in b] == list(range(10))


def test_batch_chunks_oversized_chunk_gets_own_batch():
    assert [len(b) for b in batch_chunks(make_chunks(3, words=2000), max_words=1000)] == [1, 1, 1]


def test_notes_summarises_each_batch_then_merges():
    chunks = make_chunks(40)  # 16,000 words -> 3 batches of 6,000 words max

    def reply(prompt):
        if prompt.startswith("Below are study notes"):
            return "# Lecture\nOverview.\n\n## Part one [00:00]\n- a\n  - nested\n\n## Part two [12:30]\n- b\n\n## Bad [9:59:59]\n- c"
        first = re.search(r"\[(\d+:\d+(?::\d+)?)\]", prompt.split("Excerpts:")[1]).group(1)
        return f"### Topic [{first}]\n- point"

    llm = ScriptedLLM(reply)
    result = generate_notes(chunks, ask=llm)

    part_prompts = [c["prompt"] for c in llm.calls if "part " in c["prompt"][:60]]
    assert len(part_prompts) == 3 and result["llm_calls"] == 4
    merge_prompt = llm.calls[-1]["prompt"]
    # parts reach the merge step in lecture order even though they ran in parallel
    assert merge_prompt.index("### Topic [00:00]") < merge_prompt.index("### Topic [37:30]") < merge_prompt.index("### Topic [1:15:00]")
    # real labels kept, invented one dropped, nested bullet indentation preserved
    assert "## Part two [12:30]" in result["notes"]
    assert "[9:59:59]" not in result["notes"]
    assert "\n  - nested" in result["notes"]
    assert result["sections"] == [{"timestamp": "00:00", "start_time": 0.0}, {"timestamp": "12:30", "start_time": 750.0}]


def test_notes_with_no_chunks():
    with pytest.raises(ValueError):
        generate_notes([], ask=ScriptedLLM("x"))


# ---------------------------------------------------------------- quiz

def test_spread_chunks_covers_whole_video():
    chunks = make_chunks(100)  # 40,000 words
    picked = spread_chunks(chunks, max_words=10000)
    assert len(picked) == 25
    assert picked[0]["index"] == 0 and picked[-1]["index"] >= 95
    assert spread_chunks(chunks[:5], max_words=10000) == chunks[:5]


def test_parse_json_handles_code_fences():
    assert parse_json('```json\n{"questions": []}\n```') == {"questions": []}


def test_validate_questions_filters_bad_ones():
    chunks = make_chunks(3)
    items = [
        good_question(1, ts="02:30"),
        good_question(2, ts="[2:30]"),  # brackets + no leading zero: still matched
        good_question(3, ts="7:77:77"),  # unknown timestamp -> kept, but without one
        {**good_question(4), "wrong_options": ["a", "b"]},  # only 2 wrong options
        {**good_question(5), "wrong_options": ["a", "A", "b"]},  # duplicate options
        {**good_question(6), "wrong_options": ["right 6", "b", "c"]},  # answer repeated as a wrong option
        {**good_question(7), "answer": ""},  # no answer
        {**good_question(8), "question": " "},  # empty question
        good_question(1),  # duplicate question
        "not a dict",
    ]
    valid = validate_questions({"questions": items}, chunks)
    assert [q["question"] for q in valid] == ["Question 1?", "Question 2?", "Question 3?"]
    assert [q["timestamp"] for q in valid] == ["02:30", "02:30", None]
    assert valid[0]["start_time"] == 150.0
    assert valid[0]["options"][valid[0]["answer_index"]] == "right 1"


def test_strip_latex():
    assert strip_latex("runs in $O(n \\log n)$ time") == "runs in O(n log n) time"
    assert strip_latex("$\\mathcal{O}(1)$ and $n \\times n$") == "O(1) and n × n"
    assert strip_latex("costs $5 and $10 per month") == "costs $5 and $10 per month"  # money stays
    assert strip_latex("use `echo $HOME$x` here") == "use `echo $HOME$x` here"  # code stays


@pytest.mark.parametrize("raw, expected", [
    ("12:34", "12:34"), ("[1:02:05]", "1:02:05"), ("23335", "2:33:35"), ("50112", "5:01:12"),
    ("2501", "25:01"), ("130", "1:30"), ("12", "12"), ("abc", "abc"),
])
def test_normalise_label(raw, expected):
    assert normalise_label(raw) == expected


def test_shuffle_keeps_the_correct_answer():
    q = validate_questions([good_question(1)], make_chunks(1))[0]
    positions = set()
    for seed in range(20):
        s = shuffle_options(q, random.Random(seed))
        assert s["options"][s["answer_index"]] == "right 1"
        assert sorted(s["options"]) == sorted(q["options"])
        positions.add(s["answer_index"])
    assert len(positions) > 1  # the answer actually moves around


def test_quiz_happy_path_uses_json_mode():
    llm = ScriptedLLM(json.dumps({"questions": [good_question(i) for i in range(12)]}))
    result = generate_quiz(make_chunks(3), n=10, ask=llm, rng=random.Random(0))
    assert len(result["questions"]) == 10 and result["attempts"] == 1
    assert llm.calls[0]["json_mode"] is True


def test_quiz_retries_once_after_bad_json():
    llm = ScriptedLLM("this is not json", json.dumps({"questions": [good_question(i) for i in range(10)]}))
    result = generate_quiz(make_chunks(3), n=10, ask=llm)
    assert len(result["questions"]) == 10 and result["attempts"] == 2


def test_quiz_accepts_short_quiz_after_retry():
    llm = ScriptedLLM(json.dumps({"questions": [good_question(i) for i in range(6)]}))
    result = generate_quiz(make_chunks(3), n=10, ask=llm)
    assert len(result["questions"]) == 6 and len(llm.calls) == 2


def test_quiz_fails_when_still_bad_after_retry():
    with pytest.raises(LLMError):
        generate_quiz(make_chunks(3), n=10, ask=ScriptedLLM("{}"))
