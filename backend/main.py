from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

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


@app.post("/search")
def search(req: SearchRequest):
    store = get_store()
    if store.count(req.video_id) == 0:
        raise HTTPException(status_code=404, detail="This video hasn't been processed yet.")
    return {"results": store.search(req.video_id, req.question, req.k)}
