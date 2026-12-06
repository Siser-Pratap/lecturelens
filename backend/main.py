from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from chat import answer_question
from generate import generate_notes, generate_quiz
from llm import LLMError
from transcript import TranscriptError, chunk_segments, extract_video_id, fetch_segments
from vectorstore import get_store

app = FastAPI(title="LectureLens API")

# Allow the Vite dev server to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProcessRequest(BaseModel):
    url: str


class SearchRequest(BaseModel):
    video_id: str
    question: str = Field(min_length=1)
    k: int = Field(default=4, ge=1, le=20)


class ChatRequest(BaseModel):
    video_id: str
    question: str = Field(min_length=1, max_length=1000)


class VideoRequest(BaseModel):
    video_id: str


class QuizRequest(BaseModel):
    video_id: str
    num_questions: int = Field(default=10, ge=3, le=20)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/process")
def process(req: ProcessRequest):
    try:
        video_id = extract_video_id(req.url)
        segments = fetch_segments(video_id)
    except TranscriptError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    chunks = chunk_segments(segments)
    get_store().add_chunks(video_id, chunks)  # embed + store in ChromaDB
    return {
        "video_id": video_id,
        "chunk_count": len(chunks),
        "duration_seconds": round(segments[-1]["start"] + segments[-1]["duration"]) if segments else 0,
        "preview": chunks[:2],  # first two chunks, handy for checking
    }


def _require_processed(video_id: str):
    store = get_store()
    if store.count(video_id) == 0:
        raise HTTPException(status_code=404, detail="This video hasn't been processed yet.")
    return store


@app.post("/search")
def search(req: SearchRequest):
    store = _require_processed(req.video_id)
    return {"results": store.search(req.video_id, req.question, req.k)}


@app.post("/chat")
def chat(req: ChatRequest):
    store = _require_processed(req.video_id)
    try:
        return answer_question(store, req.video_id, req.question)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/notes")
def notes(req: VideoRequest):
    store = _require_processed(req.video_id)
    try:
        return generate_notes(store.get_chunks(req.video_id))
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/quiz")
def quiz(req: QuizRequest):
    store = _require_processed(req.video_id)
    try:
        return generate_quiz(store.get_chunks(req.video_id), n=req.num_questions)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
