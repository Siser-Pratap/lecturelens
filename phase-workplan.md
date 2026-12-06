# LectureLens – Phase-wise Work Plan (Prototype)

**Goal:** a working end-to-end prototype running locally.
Paste a YouTube URL → transcript → notes → quiz → chat with clickable timestamps.

**Out of scope for the prototype:** login, user library, Whisper fallback, caching, deployment, Node backend.

---

## Stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | React (Vite) + Tailwind | Existing stack |
| Backend | Python FastAPI | All AI libraries are in Python |
| Transcript | `youtube-transcript-api` | Captions with timestamps, no API key |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) | Free, runs on CPU |
| Vector store | ChromaDB (local) | No setup or account |
| LLM | Google Gemini | Wrapped in one function, easy to swap |

## Folder structure

```
lecturelens/
├── phase-workplan.md
├── README.md
├── backend/
│   ├── main.py          # FastAPI routes
│   ├── transcript.py    # fetch + chunk
│   ├── vectorstore.py   # embed + store + search
│   ├── llm.py           # one function to call the LLM
│   ├── generate.py      # notes + quiz prompts
│   ├── requirements.txt
│   └── .env             # LLM API key (never committed)
└── frontend/
    └── src/
        ├── App.jsx
        └── components/
            ├── UrlInput.jsx
            ├── VideoPlayer.jsx
            ├── Notes.jsx
            ├── Quiz.jsx
            └── Chat.jsx
```

---

## Phase 0 – Setup (½ day)

- [x] Create folders, Python virtual env, FastAPI hello-world
- [x] Vite React app with Tailwind
- [x] Get an LLM API key (needed from Phase 3), put it in `backend/.env` (Gemini, as `LLM_API_KEY`)
- [x] Git repo + GitHub remote (github.com/Siser-Pratap/lecturelens), `.gitignore` (venv, node_modules, .env, chroma data)

**Done when:** `localhost:8000/docs` opens, and the React app calls `/health` and shows "ok".

## Phase 1 – Transcript and chunking (1 day)

- [x] `transcript.py`: extract video ID from `youtube.com/watch?v=` and `youtu.be/` URLs
- [x] Fetch transcript segments (text + start time)
- [x] Group segments into ~300–500 word chunks, each keeping `start_time`
- [x] Endpoint `POST /process` with `{url}` → video ID + chunk count

**Done when:** a real lecture URL returns sensible chunks with correct start times (spot-check against the video).

## Phase 2 – Embeddings and retrieval (1 day)

- [x] `vectorstore.py`: embed each chunk, store in ChromaDB with metadata `{video_id, start_time}`
- [x] `search(video_id, question, k=4)` → top chunks with scores
- [x] Write a manual NumPy cosine-similarity version once and compare with ChromaDB (interview prep)
- [x] Endpoint `POST /search` with `{video_id, question, k}` (for checking retrieval)

Result (5h22m algorithms lecture, 137 chunks): "what is recursion?" → top hit at 1:43:43 (score 0.72);
an off-topic question ("how do I bake sourdough bread?") scores only ~0.14, so a "not covered" cut-off
around 0.3 looks right for Phase 3. NumPy and ChromaDB give identical rankings and scores.

**Done when:** "what is recursion?" returns chunks that actually discuss recursion.

## Phase 3 – Chat with timestamps (1–2 days)

- [x] `llm.py`: single `ask_llm(prompt)` function
- [x] Endpoint `POST /chat` with `{video_id, question}`
- [x] Prompt gives each chunk with its `[mm:ss]` label; answer only from chunks, cite timestamps, else "not covered in this video"
- [x] If best similarity is very low, return "not covered" without calling the LLM

**Done when:** answers carry correct timestamps and off-topic questions get "not covered".

Result: model `gemini-3.5-flash-lite` (~1 s per answer; `gemini-3.8-flash` took 60 s+, `gemini-2.5-flash`
is no longer offered to new keys). Answers cite the right chunks; invented timestamps are dropped and
grouped ones like `[1:41:11, 4:40:30]` are split into one label per bracket. "Not covered" works in two
layers: cut-off 0.3 skips the LLM (sourdough 0.14, neural networks 0.295), and the LLM itself refuses
near misses (Dijkstra 0.40, dynamic programming 0.36). Note: a citation points to the start of a
~400-word chunk (~2-3 min), not the exact sentence.

## Phase 4 – Notes and quiz (1 day)

- [x] `generate.py`: notes prompt (headings + bullets)
- [x] Quiz prompt: 10 MCQs returned as JSON; validate, retry once on bad JSON
- [x] Long videos: summarise in batches of chunks, then combine
- [x] Endpoints `POST /notes`, `POST /quiz`

**Done when:** both return well-structured output for a 30–60 minute lecture.

Result: MIT 6.006 Lecture 1 (46 min, 15 chunks) gives 4-section notes in ~5 s (2 LLM calls) and a
10-question quiz in ~5 s spread from 00:00 to 44:46. The 5h22m lecture gives notes in ~30 s
(10 parallel batches + 1 merge). Fixes found by testing on real output:
- Gemini writes LaTeX (`$O(n)$`) even when told not to, so `strip_latex` converts it to plain text.
- The correct quiz option was usually the longest (9/10 on one quiz). Asking for `answer` +
  `wrong_options` separately with a same-length rule brought the answer/wrong length ratio to ~1.0;
  options are then shuffled in code (LLMs also favour certain answer positions).
- Labels like `[3:5:31]` are now normalised to `[3:05:31]`.
Known limits: for very long videos the merge step mostly concatenates part notes (~75 headings for 5 h),
and a few headings lose their label when the model invents a time that matches no chunk.

## Phase 5 – Frontend (2 days)

- [ ] `UrlInput`: paste link, "processing…" state
- [ ] `VideoPlayer`: YouTube IFrame API, exposes `seekTo(seconds)`
- [ ] Tabs: Notes | Quiz | Chat
- [ ] `Chat`: regex `[mm:ss]` in answers → buttons that seek the player
- [ ] `Quiz`: choose answer, show right/wrong, final score

**Done when:** the full flow works in the browser without touching the terminal.

## Phase 6 – Polish for demo (1 day)

- [ ] Errors: invalid URL, no captions, LLM failure
- [ ] Pick 2 good demo videos, test end to end
- [ ] README: setup steps, architecture diagram, screenshots
- [ ] Record a 2-minute backup demo video

**Done when:** someone else can clone, follow the README and run it.

**Total: ~7–9 working days.**

---

## Things to watch for

- **No captions:** some videos have none — show a clear error; pick demo videos with captions.
- **YouTube blocking:** transcript fetching works locally but can be blocked from cloud servers. Only matters if deployed later.
- **Model download:** the embedding model downloads ~90 MB on first run, so the first request is slow.
