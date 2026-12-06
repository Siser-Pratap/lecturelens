# LectureLens

Paste a YouTube lecture link and get **study notes**, a **quiz**, and a **chat** that answers questions
from the lecture. Every answer cites `[mm:ss]` timestamps you can click to jump the video to that moment.

| Notes | Quiz | Chat |
|---|---|---|
| ![Notes with clickable timestamps](docs/screenshots/notes.png) | ![Quiz with feedback](docs/screenshots/quiz.png) | ![Chat answer citing timestamps](docs/screenshots/chat.png) |

- **Notes:** headings and bullet points for the whole lecture, each section linked to where it starts.
- **Quiz:** 10 multiple-choice questions spread across the video, with explanations and a "review at" link.
- **Chat:** answers come only from the lecture. Off-topic questions get "This isn't covered in this video."

Works with any YouTube video that has captions (auto-generated captions are fine).

## How it works

```mermaid
flowchart LR
    subgraph process["1 · Process a video (POST /process)"]
        A["YouTube link"] --> B["Fetch captions<br/>youtube-transcript-api"]
        B --> C["Split into ~200-word chunks<br/>each keeps its start time"]
        C --> D["Embed chunks<br/>all-MiniLM-L6-v2"]
        D --> E[("ChromaDB<br/>backend/chroma_data")]
    end
    subgraph ask["2 · Ask a question (POST /chat)"]
        Q["Question"] --> S["Embed it and find the<br/>8 most similar chunks"]
        S -->|"best score below 0.35"| N["Reply 'not covered'<br/>without calling the LLM"]
        S -->|"relevant"| P["Prompt Gemini with<br/>excerpts labelled mm:ss"]
        P --> V["Keep only timestamps<br/>that match real chunks"]
    end
    E --> S
    V --> UI["React app: each timestamp<br/>seeks the YouTube player"]
```

- **Notes** (`POST /notes`): the transcript is split into ~40-minute batches, each is summarised in
  parallel, then the parts are merged into one set of notes.
- **Quiz** (`POST /quiz`): Gemini returns JSON with an answer and three wrong options per question. Each
  question is validated, a bad reply is retried once, and the options are shuffled in code.
- **Broad questions** ("What's this video about?") match no single passage, so they are recognised by
  meaning and answered from passages spread across the whole video plus the best matches.
- **Short videos** (8 chunks or fewer) are sent to Gemini whole, so it can judge relevance itself.
- Timestamps the model invents are removed, so every button points to a real moment in the video.

| Layer | Choice |
|---|---|
| Frontend | React 19 (Vite) + Tailwind CSS, YouTube IFrame API |
| Backend | Python FastAPI |
| Transcripts | `youtube-transcript-api` (no API key needed) |
| Embeddings | `sentence-transformers` `all-MiniLM-L6-v2` (runs on CPU) |
| Vector store | ChromaDB, stored locally |
| LLM | Google Gemini (`gemini-3.5-flash-lite` by default); all calls go through `backend/llm.py` |

## Run it locally

**You need:** Python 3.10+ (developed on 3.12), Node.js 20.19+ and a free
[Gemini API key](https://aistudio.google.com/apikey).

### 1. Backend

```bash
git clone https://github.com/Siser-Pratap/lecturelens.git
cd lecturelens/backend
python3.12 -m venv .venv          # on macOS the system python3 is 3.9, which is too old
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt   # includes PyTorch, so this takes a few minutes
cp .env.example .env              # then put your Gemini key in .env as LLM_API_KEY
uvicorn main:app --reload
```

The API runs on http://localhost:8000 (interactive docs at http://localhost:8000/docs).

### 2. Frontend (in a second terminal)

```bash
cd lecturelens/frontend
npm install
npm run dev
```

Open http://localhost:5173 and paste a lecture link.

> The **first** video you process downloads the embedding model (~90 MB), so it takes about a minute.
> After that, processing a video takes a few seconds.

### Demo videos

| Video | Length | What to try |
|---|---|---|
| [MIT 6.006 Lecture 1: Algorithms and Computation](https://www.youtube.com/watch?v=ZA-tUyM_y7s) | 46 min | Ask "what is the word RAM model?"; notes and quiz take ~5 s each |
| [Algorithms and Data Structures (freeCodeCamp)](https://www.youtube.com/watch?v=8hly31xKli0) | 5 h 22 min | Ask "what is recursion?"; notes take ~30 s for a video this long |

## Configuration

Settings live in `backend/.env` (copy `backend/.env.example`):

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `LLM_API_KEY` | yes | | Your Gemini API key |
| `LLM_MODEL` | no | `gemini-3.5-flash-lite` | Any Gemini model your key can use |

If the backend isn't on `http://localhost:8000`, start the frontend with
`VITE_API_URL=http://host:port npm run dev`.

## API

All endpoints take and return JSON. `video_id` is the 11-character YouTube ID returned by `/process`.

| Endpoint | Body | Returns |
|---|---|---|
| `GET /health` | | `{"status": "ok"}` |
| `POST /process` | `{"url"}` | `video_id`, `chunk_count`, `duration_seconds` |
| `POST /chat` | `{"video_id", "question"}` | `answer` (Markdown with `[mm:ss]`), `covered`, `citations` (`timestamp`, `start_time`), `sources` |
| `POST /notes` | `{"video_id"}` | `notes` (Markdown), `sections` (`timestamp`, `start_time`) |
| `POST /quiz` | `{"video_id", "num_questions"?}` | `questions` (`question`, `options`, `answer_index`, `explanation`, `timestamp`, `start_time`) |
| `POST /search` | `{"video_id", "question", "k"?}` | the most similar chunks with scores (for debugging retrieval) |

Errors return `{"detail": "<readable message>"}`: 400 for a bad link or a video without captions,
404 if the video hasn't been processed, 502 if the AI service fails.

```bash
curl -X POST localhost:8000/process -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=ZA-tUyM_y7s"}'
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"video_id": "ZA-tUyM_y7s", "question": "what is the word RAM model?"}'
```

## Tests

```bash
cd backend && source .venv/bin/activate
python -m pytest -q tests
```

The tests use a fake embedder and a fake LLM, so they run offline in about a second.

## Project structure

```
backend/
  main.py          FastAPI routes
  transcript.py    URL parsing, caption fetching, chunking
  vectorstore.py   embeddings + ChromaDB search (and a NumPy version for comparison)
  chat.py          question answering with timestamp citations
  generate.py      notes and quiz
  llm.py           the only file that calls Gemini
  formatting.py    text clean-up (LaTeX to plain text)
  tests/
frontend/src/
  App.jsx          layout, tabs, processing state
  api.js           backend calls
  timestamps.jsx   Markdown rendering with [mm:ss] seek buttons
  components/      UrlInput, VideoPlayer, Notes, Quiz, Chat, Status
```

## Limitations

- Only videos with captions work. Caption fetching can be blocked from cloud servers, so this is meant
  to run locally.
- A timestamp points to the start of a ~200-word chunk (about 80 seconds), not the exact sentence.
- For very long videos (several hours) the notes are long and follow the lecture order closely.
- Notes and quizzes are generated fresh each time; nothing is saved except the embeddings.

See [phase-workplan.md](phase-workplan.md) for how the prototype was built and what was measured
along the way.
