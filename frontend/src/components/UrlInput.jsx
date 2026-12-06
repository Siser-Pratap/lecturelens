import { useState } from "react";

export default function UrlInput({ onSubmit, loading, compact = false }) {
  const [url, setUrl] = useState("");

  function submit(e) {
    e.preventDefault();
    if (url.trim() && !loading) onSubmit(url.trim());
  }

  return (
    <form onSubmit={submit} className={`flex w-full gap-2 ${compact ? "max-w-xl" : "max-w-2xl"}`}>
      <label htmlFor="video-url" className="sr-only">
        YouTube video link
      </label>
      <input
        id="video-url"
        type="text"
        inputMode="url"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="Paste a YouTube lecture link…"
        disabled={loading}
        className={`min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-4 text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 disabled:bg-slate-100 ${
          compact ? "py-2 text-sm" : "py-3 text-base"
        }`}
      />
      <button
        type="submit"
        disabled={loading || !url.trim()}
        className={`shrink-0 rounded-lg bg-indigo-600 font-semibold text-white shadow-sm transition hover:bg-indigo-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-indigo-300 ${
          compact ? "px-4 py-2 text-sm" : "px-6 py-3"
        }`}
      >
        {loading ? "Processing…" : compact ? "Load" : "Process video"}
      </button>
    </form>
  );
}
