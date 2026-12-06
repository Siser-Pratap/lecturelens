import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getNotes } from "../api";
import { MarkdownWithTimestamps } from "../timestamps";
import { ErrorBox, Loading } from "./Status";

/** "## Binary search [31:20]" headings -> ["Binary search", ...] (skips "Key takeaways") */
function sectionTopics(markdown) {
  return markdown
    .split("\n")
    .filter((line) => line.startsWith("## "))
    .map((line) => line.slice(3).replace(/\s*\[[^\]]*\]\s*$/, "").trim())
    .filter((topic) => topic && topic.toLowerCase() !== "key takeaways");
}

export default function Notes({ videoId, active, onSeek, onTopics }) {
  const [state, setState] = useState({ status: "idle" });
  const requestRef = useRef(0); // only the latest request may update the screen
  const startedRef = useRef(false);

  const load = useCallback(() => {
    const id = ++requestRef.current;
    setState({ status: "loading" });
    getNotes(videoId)
      .then((data) => {
        if (id !== requestRef.current) return;
        setState({ status: "done", data });
        onTopics?.(sectionTopics(data.notes));
      })
      .catch((err) => id === requestRef.current && setState({ status: "error", message: err.message }));
  }, [videoId, onTopics]);

  // Generate notes the first time the tab is opened (once, even under StrictMode's double effects)
  useEffect(() => {
    if (active && !startedRef.current) {
      startedRef.current = true;
      load();
    }
  }, [active, load]);

  const lookup = useMemo(
    () => Object.fromEntries((state.data?.sections ?? []).map((s) => [s.timestamp, s.start_time])),
    [state.data]
  );

  if (state.status === "idle" || state.status === "loading") {
    return <Loading title="Writing your notes…" hint="About 5 seconds for a short lecture, up to 30 seconds for a long one." />;
  }
  if (state.status === "error") return <ErrorBox message={state.message} onRetry={load} />;

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-2 text-xs text-slate-500">
        <span>Click a timestamp to jump to that part of the video.</span>
        <button type="button" onClick={load} className="shrink-0 font-medium text-indigo-600 hover:text-indigo-500">
          Regenerate
        </button>
      </div>
      <MarkdownWithTimestamps onSeek={onSeek} lookup={lookup} className="prose-sm prose-h1:text-xl prose-h2:mt-6 prose-h2:text-base prose-h3:text-sm">
        {state.data.notes}
      </MarkdownWithTimestamps>
    </div>
  );
}
