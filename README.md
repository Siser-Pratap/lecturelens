# LectureLens

Chat with any lecture video. Paste a YouTube link to get notes, a quiz, and answers that jump to the exact timestamp.

> Prototype in progress. See [phase-workplan.md](phase-workplan.md) for the plan.

## Stack

React (Vite) + Tailwind · FastAPI · sentence-transformers · ChromaDB · LLM API

## Run locally

**Backend** (Python 3.10+; developed on 3.12. On macOS the system `python3` is 3.9, so use `python3.12`)

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your Gemini API key (needed from Phase 3)
uvicorn main:app --reload
```

API docs: http://localhost:8000/docs

**Tests**

```bash
cd backend && source .venv/bin/activate
python -m pytest -q tests
```

**Try Phase 1** (with the backend running)

```bash
curl -X POST localhost:8000/process -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=8hly31xKli0"}'
```

**Try Phase 2** (after processing the video above)

```bash
curl -X POST localhost:8000/search -H "Content-Type: application/json" \
  -d '{"video_id": "8hly31xKli0", "question": "what is recursion?"}'
```

The first `/process` call downloads the embedding model (~90 MB), so it is slow once.
Embeddings are stored in `backend/chroma_data/` and survive restarts.

**Try Phase 3** (needs `LLM_API_KEY` in `backend/.env`)

```bash
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"video_id": "8hly31xKli0", "question": "what is recursion?"}'
```

Returns `answer` (with `[mm:ss]` citations), `covered`, `citations` (timestamp + `start_time` in seconds,
for seeking the player) and `sources` (the chunks the answer could use).

**Try Phase 4**

```bash
curl -X POST localhost:8000/notes -H "Content-Type: application/json" -d '{"video_id": "8hly31xKli0"}'
curl -X POST localhost:8000/quiz  -H "Content-Type: application/json" -d '{"video_id": "8hly31xKli0", "num_questions": 10}'
```

`/notes` returns Markdown notes with `[mm:ss]` labels on headings (plus `sections` with `start_time`).
`/quiz` returns questions with `options`, `answer_index`, `explanation` and the `timestamp` to review.
Long videos take longer: ~5 s for a 45-minute lecture, ~30 s for a 5-hour one.

**Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

App: http://localhost:5173
