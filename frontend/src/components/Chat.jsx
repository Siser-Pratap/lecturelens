import { useEffect, useMemo, useRef, useState } from "react";
import { askQuestion } from "../api";
import { MarkdownWithTimestamps, TimestampButton } from "../timestamps";
import { Spinner } from "./Status";

/**
 * Suggested questions come from the notes' section topics: generic ones ("What is this lecture
 * about?") match no single passage and often score under the "not covered" cut-off, while
 * "Explain: <topic>" scored 0.53-0.75 on real lectures. Picks 3 topics spread across the video.
 */
function suggestionsFrom(topics) {
  if (!topics?.length) return [];
  const picks = topics.length <= 3 ? topics : [0, 1, 2].map((i) => topics[Math.round((i * (topics.length - 1)) / 2)]);
  return [...new Set(picks)].map((t) => `Explain: ${t}`);
}

function AssistantMessage({ message, onSeek }) {
  const lookup = useMemo(
    () => Object.fromEntries((message.citations ?? []).map((c) => [c.timestamp, c.start_time])),
    [message.citations]
  );

  if (message.error) {
    return <div className="rounded-2xl rounded-tl-sm bg-red-50 px-4 py-3 text-sm text-red-800">{message.error}</div>;
  }
  if (!message.covered) {
    return (
      <div className="rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-3 text-sm text-slate-600">
        {message.answer} Try asking about something the lecture discusses.
      </div>
    );
  }
  return (
    <div className="rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm ring-1 ring-slate-200">
      <MarkdownWithTimestamps onSeek={onSeek} lookup={lookup} className="prose-sm prose-p:my-2 prose-ul:my-2 prose-li:my-0.5">
        {message.answer}
      </MarkdownWithTimestamps>
      {message.citations?.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-slate-100 pt-2 text-xs text-slate-500">
          <span className="mr-1">Jump to:</span>
          {message.citations.map((c) => (
            <TimestampButton key={c.timestamp} label={c.timestamp} seconds={c.start_time} onSeek={onSeek} />
          ))}
        </div>
      )}
    </div>
  );
}

export default function Chat({ videoId, onSeek, topics }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const endRef = useRef(null);
  const suggestions = useMemo(() => suggestionsFrom(topics), [topics]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, loading]);

  async function send(question) {
    const text = question.trim();
    if (!text || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text }]);
    setLoading(true);
    try {
      const data = await askQuestion(videoId, text);
      setMessages((prev) => [...prev, { role: "assistant", ...data }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", error: err.message }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-64 flex-1 space-y-4 overflow-y-auto pb-4">
        {messages.length === 0 && (
          <div className="py-8 text-center">
            <p className="font-medium text-slate-700">Ask anything about this lecture</p>
            <p className="mt-1 text-sm text-slate-500">Answers come only from the video and link to the moment it was said.</p>
            <div className="mt-5 flex flex-col items-center gap-2">
              {suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => send(s)}
                  className="rounded-full bg-white px-4 py-1.5 text-sm text-slate-700 ring-1 ring-slate-200 hover:bg-indigo-50 hover:ring-indigo-200"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white">{m.text}</div>
            </div>
          ) : (
            <div key={i} className="max-w-[95%]">
              <AssistantMessage message={m} onSeek={onSeek} />
            </div>
          )
        )}

        {loading && (
          <div className="flex items-center gap-2 text-sm text-slate-500" role="status">
            <Spinner className="h-4 w-4" /> Searching the lecture…
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
        className="flex gap-2 border-t border-slate-200 pt-3"
      >
        <label htmlFor="chat-input" className="sr-only">
          Your question
        </label>
        <input
          id="chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question about the lecture…"
          maxLength={1000}
          className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:bg-indigo-300"
        >
          Ask
        </button>
      </form>
    </div>
  );
}
