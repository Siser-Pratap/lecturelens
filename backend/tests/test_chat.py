"""Chat tests with a stub store and a fake LLM: no network, no model download."""

import pytest
from fastapi.testclient import TestClient

import main
from chat import MIN_SCORE, NOT_COVERED_ANSWER, answer_question, build_prompt, clean_citations, to_seconds
from llm import LLMError

CHUNKS = [
    {"index": 5, "start_time": 6223.4, "timestamp": "1:43:43", "text": "call the function on smaller sub-lists", "score": 0.72},
    {"index": 4, "start_time": 6071.0, "timestamp": "1:41:11", "text": "more about recursion and why it matters", "score": 0.63},
    {"index": 0, "start_time": 125.9, "timestamp": "02:05", "text": "welcome to the course", "score": 0.41},
]


class StubStore:
    def __init__(self, results):
        self.results = results

    def search(self, video_id, question, k=4):
        return self.results[:k]

    def count(self, video_id):
        return len(self.results)


class FakeLLM:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.reply


def test_to_seconds():
    assert to_seconds("02:05") == 125
    assert to_seconds("2:05") == 125
    assert to_seconds("1:43:43") == 6223


def test_prompt_lists_excerpts_in_playback_order_with_labels():
    prompt = build_prompt("what is recursion?", CHUNKS)
    assert prompt.index("[02:05]") < prompt.index("[1:41:11]") < prompt.index("[1:43:43]")
    assert "Question: what is recursion?" in prompt
    assert "NOT_COVERED" in prompt


def test_clean_citations_keeps_real_drops_invented_and_normalises():
    answer = "Recursion calls itself [1:43:43]. It matters [1:41:11]. Intro [2:05]. Made up [9:99:99]."
    cleaned, cited = clean_citations(answer, CHUNKS)
    assert cleaned == "Recursion calls itself [1:43:43]. It matters [1:41:11]. Intro [02:05]. Made up."
    assert [c["timestamp"] for c in cited] == ["1:43:43", "1:41:11", "02:05"]


def test_clean_citations_accepts_single_digit_parts():
    cleaned, _ = clean_citations("See [1:41:11] and [1:41:11] vs [2:5].", CHUNKS)
    assert cleaned == "See [1:41:11] and [1:41:11] vs [02:05]."


def test_clean_citations_splits_grouped_labels():
    cleaned, cited = clean_citations("Base cases [1:41:11, 9:99:99; 1:43:43].", CHUNKS)
    assert cleaned == "Base cases [1:41:11][1:43:43]."
    assert [c["timestamp"] for c in cited] == ["1:41:11", "1:43:43"]


def test_answer_returns_citations_and_sources():
    llm = FakeLLM("A function that calls itself on smaller inputs [1:43:43], see also [1:41:11] and [1:43:43].")
    result = answer_question(StubStore(CHUNKS), "vid", "what is recursion?", ask=llm)
    assert result["covered"] is True
    assert result["citations"] == [
        {"timestamp": "1:43:43", "start_time": 6223.4},
        {"timestamp": "1:41:11", "start_time": 6071.0},
    ]
    assert [s["timestamp"] for s in result["sources"]] == ["1:43:43", "1:41:11", "02:05"]
    assert len(llm.prompts) == 1


def test_answer_strips_latex():
    llm = FakeLLM("Linear time for $n$ items, $O(n)$ [1:43:43].")
    result = answer_question(StubStore(CHUNKS), "vid", "q", ask=llm)
    assert result["answer"] == "Linear time for n items, O(n) [1:43:43]."


def test_low_similarity_skips_the_llm():
    weak = [{**c, "score": MIN_SCORE - 0.15} for c in CHUNKS]
    llm = FakeLLM("should not be called")
    result = answer_question(StubStore(weak), "vid", "how do I bake bread?", ask=llm)
    assert result == {"answer": NOT_COVERED_ANSWER, "covered": False, "citations": [], "sources": []}
    assert llm.prompts == []


@pytest.mark.parametrize("reply", ["NOT_COVERED", "not_covered.", "  NOT_COVERED\n"])
def test_llm_says_not_covered(reply):
    result = answer_question(StubStore(CHUNKS), "vid", "unrelated?", ask=FakeLLM(reply))
    assert result["covered"] is False
    assert result["answer"] == NOT_COVERED_ANSWER


# ---------- endpoint ----------

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "get_store", lambda: StubStore(CHUNKS))
    return TestClient(main.app)


def test_chat_endpoint_unprocessed_video_is_404(monkeypatch):
    monkeypatch.setattr(main, "get_store", lambda: StubStore([]))
    res = TestClient(main.app).post("/chat", json={"video_id": "nope", "question": "hi"})
    assert res.status_code == 404


def test_chat_endpoint_llm_failure_is_502(client, monkeypatch):
    def broken(*args, **kwargs):
        raise LLMError("The AI service failed (Timeout). Please try again.")

    monkeypatch.setattr(main, "answer_question", broken)
    res = client.post("/chat", json={"video_id": "vid", "question": "what is recursion?"})
    assert res.status_code == 502
    assert "AI service failed" in res.json()["detail"]


def test_chat_endpoint_rejects_empty_question(client):
    assert client.post("/chat", json={"video_id": "vid", "question": ""}).status_code == 422


# ---------- LLM error messages ----------

from llm import _friendly_message


class _ApiError(Exception):
    def __init__(self, code, text=""):
        super().__init__(text)
        self.code = code


@pytest.mark.parametrize("exc, expected", [
    (_ApiError(429), "busy or the free quota"),
    (_ApiError(400, "API key not valid. Please pass a valid API key."), "rejected the API key"),
    (_ApiError(403), "rejected the API key"),
    (_ApiError(404), "model 'gemini-x' isn't available"),
    (TimeoutError("timed out"), "took too long"),
    (_ApiError(500), "The AI service failed (_ApiError)"),
])
def test_llm_error_messages(exc, expected):
    assert expected in _friendly_message(exc, "gemini-x")
