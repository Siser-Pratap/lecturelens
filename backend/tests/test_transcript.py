import pytest

from transcript import TranscriptError, chunk_segments, extract_video_id, format_timestamp

ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={ID}",
    f"https://www.youtube.com/watch?v={ID}&t=42s",
    f"https://youtu.be/{ID}",
    f"https://youtu.be/{ID}?si=abc",
    f"https://m.youtube.com/watch?v={ID}",
    f"https://www.youtube.com/embed/{ID}",
    f"https://www.youtube.com/shorts/{ID}",
    f"youtube.com/watch?v={ID}",
    ID,
])
def test_extract_video_id(url):
    assert extract_video_id(url) == ID


@pytest.mark.parametrize("url", ["", "https://google.com", "https://youtube.com/watch?v=short"])
def test_extract_video_id_invalid(url):
    with pytest.raises(TranscriptError):
        extract_video_id(url)


def test_format_timestamp():
    assert format_timestamp(0) == "00:00"
    assert format_timestamp(125.9) == "02:05"
    assert format_timestamp(3725) == "1:02:05"


def test_chunking_keeps_start_times_and_all_words():
    # 100 segments of 10 words, 5 seconds apart
    segs = [{"text": " ".join(["w"] * 10), "start": i * 5.0, "duration": 5.0} for i in range(100)]
    chunks = chunk_segments(segs, chunk_words=300)
    assert len(chunks) == 4  # 300 + 300 + 300 + 100 words
    assert [c["start_time"] for c in chunks] == [0.0, 150.0, 300.0, 450.0]
    assert sum(len(c["text"].split()) for c in chunks) == 1000
    assert chunks[1]["timestamp"] == "02:30"
