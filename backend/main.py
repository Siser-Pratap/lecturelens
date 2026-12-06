from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from transcript import TranscriptError, chunk_segments, extract_video_id, fetch_segments

app = FastAPI(title="LectureLens API")

# Allow the Vite dev server to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for the prototype: video_id -> list of chunks
CHUNKS: dict[str, list[dict]] = {}


class ProcessRequest(BaseModel):
    url: str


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
    CHUNKS[video_id] = chunks
    return {
        "video_id": video_id,
        "chunk_count": len(chunks),
        "duration_seconds": round(segments[-1]["start"] + segments[-1]["duration"]) if segments else 0,
        "preview": chunks[:2],  # first two chunks, handy for checking
    }
