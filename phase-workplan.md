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

- [x] `UrlInput`: paste link, "processing…" state
- [x] `VideoPlayer`: YouTube IFrame API, exposes `seekTo(seconds)`
- [x] Tabs: Notes | Quiz | Chat
- [x] `Chat`: regex `[mm:ss]` in answers → buttons that seek the player
- [x] `Quiz`: choose answer, show right/wrong, final score

**Done when:** the full flow works in the browser without touching the terminal.

Result: tested end to end in Chrome (Playwright, desktop + 390 px mobile) on MIT 6.006 Lecture 1:
invalid link -> error; process -> player; notes, quiz (10 questions -> score + review) and chat all work,
and every timestamp click moves the player to the right second (e.g. 15:21 -> 921.8 s). Notes/quiz
load once per video and keep their state when switching tabs. Bugs found and fixed while testing:
StrictMode's double effect sent two quiz/notes requests and the later reply replaced a quiz mid-answer;
chat answers could contain LaTeX.

Found while testing (retrieval quality, not UI): "what is the word RAM model?" misses the chunk that
introduces it (rank 5, score 0.11), because 400-word chunks mix topics and the term appears only at
the end of one. Smaller, overlapping chunks would fix this and make timestamps more precise.

**Follow-up: chunk size re-tuned.** Measured on 13 questions across both lectures (does search return
the chunk where the topic is named, with the same ~1,600 words sent to the LLM):

| Chunks | Top k | Found | Lowest on-topic score | Highest off-topic score |
|---|---|---|---|---|
| 400 words | 4 | 5/13 | 0.27 | 0.30 |
| **200 words** | **8** | **10/13** | **0.42** | **0.31** |
| 200 words, 50 overlap | 8 | 9/13 | 0.37 | 0.33 |
| 150 words | 10 | 8/13 | 0.33 | 0.29 |

Chose 200 words, no overlap, k=8, cut-off 0.35 (no overlap keeps notes/quiz free of repeated text).
"word RAM" now ranks 1st (36:12) and is answered 3/3 times. Most remaining misses were questions whose
topic is named in passing long before it is taught; there the top hit is the actual explanation.
Side effects fixed: generic chat suggestions no longer cleared the cut-off on long lectures, so
suggestions are now built from the notes' section topics ("Explain: <topic>", scores 0.53-0.75);
Gemini sometimes wrote quiz timestamps without colons ("23335" for 2:33:35), now normalised.

## Phase 6 – Polish for demo (1 day)

- [x] Errors: invalid URL, no captions, LLM failure
- [x] Pick 2 good demo videos, test end to end
- [x] README: setup steps, architecture diagram, screenshots
- [ ] Record a 2-minute backup demo video (to do by hand: headless test browsers can't play YouTube video)

**Done when:** someone else can clone, follow the README and run it.

Result: copied exactly the files git ships into an empty folder, followed the README (new venv,
`pip install`, `.env`, `npm install`, both servers) and ran the browser test against an empty database:
all steps passed. Error messages now cover: invalid link, no captions, empty captions, age-restricted,
unplayable, YouTube blocking the network, no internet, invalid API key, unknown model, rate limit/quota,
timeout, and backend not running (each checked by tests; LLM failure and backend down also checked in
the browser). Demo videos: MIT 6.006 Lecture 1 (46 min) and the freeCodeCamp algorithms course (5 h 22 min).
`npm audit` flagged postcss-selector-parser (build-time only, via the typography plugin); an npm
`overrides` entry pins the patched 6.1.x, giving 0 vulnerabilities.

**Total: ~7–9 working days.**

---

## Things to watch for

- **No captions:** some videos have none — show a clear error; pick demo videos with captions.
- **YouTube blocking:** transcript fetching works locally but can be blocked from cloud servers. Only matters if deployed later.
- **Model download:** the embedding model downloads ~90 MB on first run, so the first request is slow.

---

## After the prototype: fixes from trying it

**Broad questions got "not covered".** "What's this video about?" and "What does this video teach
us?" scored 0.21-0.35 against every chunk (under the 0.35 cut-off), because an overview question matches
no single ~80-second passage. A misspelled word ("physiscs": 0.06 vs "physics": 0.48) has the same
effect. Fixes in `chat.py`:
- Overview questions are detected by embedding similarity to 11 example questions (overview questions
  0.52-0.93, specific ones mostly 0.10-0.40; threshold 0.5). They are answered from 8 chunks spread across
  the video plus the 4 best matches, with no cut-off. A wrong guess is harmless because the best matches
  are still included.
- Videos with 8 chunks or fewer (about 11 minutes or less) are sent whole, and Gemini decides.
Checked live: overview questions now answered on a 6-minute clip, a 46-minute and a 5-hour lecture;
off-topic questions are still refused; specific questions unchanged.

