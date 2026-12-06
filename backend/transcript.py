"""Phase 1: fetch a YouTube transcript and split it into timestamped chunks."""

import re
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHUNK_WORDS = 400  # target size of one chunk


class TranscriptError(Exception):
    """Raised with a user-friendly message when a transcript can't be fetched."""


def extract_video_id(url: str) -> str:
    """Return the 11-character video ID from common YouTube URL formats."""
    url = url.strip()
    if VIDEO_ID_PATTERN.match(url):  # a bare ID was pasted
        return url

    parsed = urlparse(url if "://" in url else "https://" + url)
    host = parsed.netloc.lower().removeprefix("www.").removeprefix("m.")

    video_id = None
    if host == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        else:
            # /embed/ID, /shorts/ID, /live/ID
            parts = parsed.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live"}:
                video_id = parts[1]

    if not video_id or not VIDEO_ID_PATTERN.match(video_id):
        raise TranscriptError("That doesn't look like a valid YouTube video link.")
    return video_id


def fetch_segments(video_id: str) -> list[dict]:
    """Fetch transcript segments as [{text, start, duration}], preferring English."""
    api = YouTubeTranscriptApi()
    try:
        try:
            fetched = api.fetch(video_id, languages=["en", "en-US", "en-GB", "hi"])
        except NoTranscriptFound:
            # Fall back to whatever language the video has
            first = next(iter(api.list(video_id)))
            fetched = first.fetch()
    except TranscriptsDisabled:
        raise TranscriptError("This video has no captions, so it can't be processed.")
    except VideoUnavailable:
        raise TranscriptError("This video is unavailable or private.")
    except StopIteration:
        raise TranscriptError("No transcript was found for this video.")
    except Exception as exc:  # network errors, blocked requests, etc.
        raise TranscriptError(f"Couldn't fetch the transcript: {type(exc).__name__}")

    return [
        {"text": s.text.replace("\n", " ").strip(), "start": s.start, "duration": s.duration}
        for s in fetched
        if s.text.strip()
    ]


def chunk_segments(segments: list[dict], chunk_words: int = CHUNK_WORDS) -> list[dict]:
    """Group consecutive segments into ~chunk_words-word chunks.

    Each chunk keeps the start time of its first segment, so an answer that
    cites this chunk can seek the video to the right moment.
    """
    chunks = []
    current_texts, current_words, current_start = [], 0, None

    for seg in segments:
        if current_start is None:
            current_start = seg["start"]
        current_texts.append(seg["text"])
        current_words += len(seg["text"].split())

        if current_words >= chunk_words:
            chunks.append(_make_chunk(len(chunks), current_start, current_texts))
            current_texts, current_words, current_start = [], 0, None

    if current_texts:  # leftover words at the end
        chunks.append(_make_chunk(len(chunks), current_start, current_texts))
    return chunks


def _make_chunk(index: int, start: float, texts: list[str]) -> dict:
    return {
        "index": index,
        "start_time": round(start, 2),
        "timestamp": format_timestamp(start),
        "text": " ".join(texts),
    }


def format_timestamp(seconds: float) -> str:
    """125.4 -> '02:05', 3725 -> '1:02:05'."""
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
