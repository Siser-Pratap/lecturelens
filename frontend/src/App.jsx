import { useCallback, useRef, useState } from "react";
import { processVideo } from "./api";
import { formatTime } from "./timestamps";
import Chat from "./components/Chat";
import Notes from "./components/Notes";
import Quiz from "./components/Quiz";
import { ErrorBox, Spinner } from "./components/Status";
import UrlInput from "./components/UrlInput";
import VideoPlayer from "./components/VideoPlayer";

const TABS = [
  { id: "notes", label: "Notes" },
  { id: "quiz", label: "Quiz" },
  { id: "chat", label: "Chat" },
];

function Logo() {
  return (
    <span className="flex items-center gap-2 text-lg font-bold text-slate-900">
      <span className="grid h-7 w-7 place-items-center rounded-lg bg-indigo-600 text-white">
        <svg viewBox="0 0 20 20" className="h-4 w-4" fill="currentColor" aria-hidden="true">
          <path d="M6.3 4.2v11.6a.6.6 0 0 0 .92.5l9.1-5.8a.6.6 0 0 0 0-1l-9.1-5.8a.6.6 0 0 0-.92.5Z" />
        </svg>
      </span>
      LectureLens
    </span>
  );
}

/** Everything for one processed video. Remounted (fresh state) when the video changes. */
function Workspace({ video }) {
  const playerRef = useRef(null);
  const [tab, setTab] = useState("notes");
  const [opened, setOpened] = useState({ notes: true }); // tabs mount on first visit, then stay mounted
  const [topics, setTopics] = useState([]); // notes' section topics, used for chat suggestions

  const seek = useCallback((seconds) => {
    playerRef.current?.seekTo(seconds);
    // on small screens the player is above the panel: bring it into view
    if (window.matchMedia("(max-width: 1023px)").matches) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, []);

  function openTab(id) {
    setTab(id);
    setOpened((prev) => ({ ...prev, [id]: true }));
  }

  return (
    <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <section className="lg:sticky lg:top-6 lg:self-start">
        <VideoPlayer ref={playerRef} videoId={video.video_id} />
        <p className="mt-3 text-sm text-slate-500">
          {formatTime(video.duration_seconds)} long · split into {video.chunk_count} searchable sections
        </p>
      </section>

      <section className="flex min-h-[32rem] flex-col rounded-xl bg-white shadow-sm ring-1 ring-slate-200 lg:h-[calc(100vh-7.5rem)]">
        <div role="tablist" aria-label="Study tools" className="flex shrink-0 gap-1 border-b border-slate-200 px-3 pt-3">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              id={`tab-${t.id}`}
              aria-selected={tab === t.id}
              aria-controls={`panel-${t.id}`}
              onClick={() => openTab(t.id)}
              className={`-mb-px rounded-t-md border-b-2 px-4 py-2 text-sm font-semibold transition ${
                tab === t.id ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {TABS.map((t) => (
          <div
            key={t.id}
            role="tabpanel"
            id={`panel-${t.id}`}
            aria-labelledby={`tab-${t.id}`}
            hidden={tab !== t.id}
            className={`min-h-0 flex-1 p-4 sm:p-5 ${t.id === "chat" ? "flex flex-col" : "overflow-y-auto"}`}
          >
            {opened[t.id] && t.id === "notes" && <Notes videoId={video.video_id} active={tab === "notes"} onSeek={seek} onTopics={setTopics} />}
            {opened[t.id] && t.id === "quiz" && <Quiz videoId={video.video_id} active={tab === "quiz"} onSeek={seek} />}
            {opened[t.id] && t.id === "chat" && <Chat videoId={video.video_id} onSeek={seek} topics={topics} />}
          </div>
        ))}
      </section>
    </div>
  );
}

export default function App() {
  const [video, setVideo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleUrl(url) {
    setLoading(true);
    setError(null);
    try {
      setVideo(await processVideo(url));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const processingNote = (
    <div className="flex items-center gap-3 text-sm text-slate-600" role="status">
      <Spinner />
      <span>Fetching the transcript and indexing it… The very first video also downloads the AI model (about a minute).</span>
    </div>
  );

  if (!video) {
    return (
      <div className="min-h-screen bg-slate-50">
        <header className="mx-auto max-w-7xl px-4 py-5">
          <Logo />
        </header>
        <main className="mx-auto flex max-w-3xl flex-col items-center px-4 pt-16 text-center sm:pt-24">
          <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">Study any lecture video</h1>
          <p className="mt-4 max-w-xl text-lg text-slate-600">
            Paste a YouTube link to get notes, a quiz, and a chat that answers from the lecture and jumps to the exact moment.
          </p>
          <div className="mt-10 flex w-full flex-col items-center gap-4">
            <UrlInput onSubmit={handleUrl} loading={loading} />
            {loading && processingNote}
            {error && (
              <div className="w-full max-w-2xl text-left">
                <ErrorBox message={error} />
              </div>
            )}
          </div>
          <p className="mt-10 text-xs text-slate-400">Works with videos that have captions (auto-generated captions are fine).</p>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <Logo />
          <UrlInput onSubmit={handleUrl} loading={loading} compact />
        </div>
        {(loading || error) && (
          <div className="mx-auto max-w-7xl px-4 pb-3">{loading ? processingNote : <ErrorBox message={error} />}</div>
        )}
      </header>
      <main>
        <Workspace key={video.video_id} video={video} />
      </main>
    </div>
  );
}
