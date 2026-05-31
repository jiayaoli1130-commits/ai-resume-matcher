from __future__ import annotations

import pytest

from app.services.experience_chunking import split_text_into_chunks


def test_split_text_into_chunks_splits_long_text_with_metadata() -> None:
    raw_text = "Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu."
    chunks = split_text_into_chunks(
        raw_text,
        max_chars=25,
        overlap_chars=5,
    )

    assert len(chunks) > 1
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.text for chunk in chunks)
    assert all(len(chunk.text) <= 25 for chunk in chunks)
    assert chunks[0].start_char == 0
    assert chunks[-1].end_char == len(raw_text)
    assert chunks[1].start_char < chunks[0].end_char
    assert raw_text[chunks[-1].start_char : chunks[-1].end_char] == chunks[-1].text


def test_split_text_into_chunks_returns_empty_list_for_blank_text() -> None:
    assert split_text_into_chunks(" \n\t ") == []


def test_split_text_into_chunks_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError, match="overlap_chars"):
        split_text_into_chunks("hello", max_chars=10, overlap_chars=10)
