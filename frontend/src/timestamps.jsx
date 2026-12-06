import { Children, cloneElement, isValidElement, useMemo } from "react";
import ReactMarkdown from "react-markdown";

// [12:34] or [1:02:05], the format the backend guarantees
const TIMESTAMP_RE = /\[(\d{1,2}(?::\d{2}){1,2})\]/g;

/** "02:05" -> 125, "1:02:05" -> 3725 */
export function toSeconds(label) {
  return label.split(":").reduce((total, part) => total * 60 + Number(part), 0);
}

/** "125.4" -> "02:05" (same format as the backend) */
export function formatTime(seconds) {
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export function TimestampButton({ label, seconds, onSeek }) {
  return (
    <button
      type="button"
      onClick={() => onSeek(seconds ?? toSeconds(label))}
      className="mx-0.5 inline-flex items-center gap-1 rounded-md bg-indigo-50 px-1.5 py-0.5 align-baseline font-mono text-[0.8em] font-medium text-indigo-700 ring-1 ring-indigo-200 transition hover:bg-indigo-100 hover:ring-indigo-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
      title={`Jump to ${label}`}
    >
      <svg viewBox="0 0 16 16" className="h-3 w-3" fill="currentColor" aria-hidden="true">
        <path d="M4.5 3.2v9.6a.5.5 0 0 0 .76.43l7.7-4.8a.5.5 0 0 0 0-.86l-7.7-4.8a.5.5 0 0 0-.76.43Z" />
      </svg>
      {label}
    </button>
  );
}

/** Split a string into text and timestamp buttons. */
function splitText(text, onSeek, lookup) {
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(TIMESTAMP_RE)) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    const label = match[1];
    parts.push(<TimestampButton key={`${match.index}-${label}`} label={label} seconds={lookup?.[label]} onSeek={onSeek} />);
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

/** Walk React children (as react-markdown produces them) and turn [mm:ss] into buttons. */
export function linkTimestamps(children, onSeek, lookup) {
  return Children.map(children, (child) => {
    if (typeof child === "string") return splitText(child, onSeek, lookup);
    if (isValidElement(child) && child.props.children && child.type !== "code" && child.type !== "pre") {
      return cloneElement(child, undefined, linkTimestamps(child.props.children, onSeek, lookup));
    }
    return child;
  });
}

/** Plain text (no Markdown) with clickable timestamps. */
export function TimestampText({ text, onSeek, lookup }) {
  return <>{splitText(text, onSeek, lookup)}</>;
}

/** Markdown with clickable [mm:ss] labels. `lookup` maps label -> exact start seconds. */
export function MarkdownWithTimestamps({ children, onSeek, lookup, className = "" }) {
  const components = useMemo(() => {
    const wrap = (Tag) =>
      function Wrapped({ node, children: kids, ...props }) {
        return <Tag {...props}>{linkTimestamps(kids, onSeek, lookup)}</Tag>;
      };
    return Object.fromEntries(["p", "li", "h1", "h2", "h3", "h4", "td"].map((tag) => [tag, wrap(tag)]));
  }, [onSeek, lookup]);

  return (
    <div className={`prose prose-slate max-w-none prose-headings:scroll-mt-4 ${className}`}>
      <ReactMarkdown components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
