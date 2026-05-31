from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str
    start_char: int
    end_char: int


def split_text_into_chunks(
    raw_text: str,
    *,
    max_chars: int = 1200,
    overlap_chars: int = 120,
) -> list[TextChunk]:
    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError(
            "overlap_chars must be non-negative and smaller than max_chars"
        )

    source_start = len(raw_text) - len(raw_text.lstrip())
    source_end = len(raw_text.rstrip())
    text = raw_text[source_start:source_end]
    if not text:
        return []

    chunks: list[TextChunk] = []
    cursor = 0

    while cursor < len(text):
        hard_end = min(cursor + max_chars, len(text))
        chunk_end = (
            len(text)
            if hard_end == len(text)
            else _find_chunk_boundary(text, cursor, hard_end)
        )
        chunk_text = text[cursor:chunk_end].strip()

        if chunk_text:
            leading_space = len(text[cursor:chunk_end]) - len(
                text[cursor:chunk_end].lstrip()
            )
            trailing_space = len(text[cursor:chunk_end].rstrip())
            start_char = source_start + cursor + leading_space
            end_char = source_start + cursor + trailing_space
            chunks.append(
                TextChunk(
                    index=len(chunks),
                    text=chunk_text,
                    start_char=start_char,
                    end_char=end_char,
                )
            )

        if chunk_end >= len(text):
            break

        next_cursor = _find_overlap_start(text, cursor, chunk_end, overlap_chars)
        while next_cursor < len(text) and text[next_cursor].isspace():
            next_cursor += 1
        cursor = next_cursor

    return chunks


def _find_chunk_boundary(text: str, start: int, hard_end: int) -> int:
    min_end = start + max(1, (hard_end - start) // 2)
    window = text[start:hard_end]

    for separator in ("\n\n", "\n", ". ", " "):
        position = window.rfind(separator)
        if position == -1:
            continue

        candidate = start + position + len(separator)
        if candidate >= min_end:
            return candidate

    return hard_end


def _find_overlap_start(
    text: str,
    chunk_start: int,
    chunk_end: int,
    overlap_chars: int,
) -> int:
    if overlap_chars == 0:
        return chunk_end

    target = max(chunk_end - overlap_chars, chunk_start + 1)
    for index in range(target, chunk_start, -1):
        if text[index - 1].isspace():
            return index

    return target
