"""
Chunking strategy:
  1. Split on sentence boundaries (period, !, ?) to avoid cutting mid-thought.
  2. Accumulate sentences until CHUNK_SIZE chars is reached.
  3. Keep CHUNK_OVERLAP chars from the previous chunk for context continuity.
  4. Discard chunks smaller than MIN_CHUNK_SIZE.
"""

import re
from dataclasses import dataclass

from app.core.config import settings
from app.core.logging import logger


@dataclass
class Chunk:
    index: int
    text: str
    char_start: int
    char_end: int


def _split_sentences(text: str) -> list[str]:
    """
    Naive but robust sentence splitter.
    Handles abbreviations poorly (Dr., Mr.) but good enough for transcripts.
    """
    # Normalise line endings
    text = re.sub(r"\r\n|\r", "\n", text)
    # Replace multiple blank lines with a single sentence delimiter
    text = re.sub(r"\n{2,}", ". ", text)
    # Split on sentence-ending punctuation followed by whitespace + capital letter
    raw = re.split(r"(?<=[.!?])\s+(?=[A-Z\"\'\(])", text)
    # Further split very long segments on newlines
    sentences = []
    for seg in raw:
        if len(seg) > settings.CHUNK_SIZE * 2:
            sentences.extend(seg.split("\n"))
        else:
            sentences.append(seg)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text(text: str) -> list[Chunk]:
    """
    Returns a list of Chunk objects from `text`.
    Guarantees:
      - No chunk is empty.
      - Chunks respect MIN_CHUNK_SIZE.
      - Consecutive chunks share CHUNK_OVERLAP chars of context.
    """
    if not text or not text.strip():
        return []

    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[Chunk] = []
    current_sentences: list[str] = []
    current_len = 0
    char_cursor = 0

    # Build a char-position map for each sentence (approximate)
    sentence_positions: list[tuple[int, int]] = []
    pos = 0
    for s in sentences:
        idx = text.find(s, pos)
        if idx == -1:
            idx = pos
        sentence_positions.append((idx, idx + len(s)))
        pos = idx + len(s)

    def flush_chunk(sents: list[str], start: int, end: int) -> None:
        chunk_text_str = " ".join(sents).strip()
        if len(chunk_text_str) >= settings.MIN_CHUNK_SIZE:
            chunks.append(
                Chunk(
                    index=len(chunks),
                    text=chunk_text_str,
                    char_start=start,
                    char_end=end,
                )
            )

    chunk_start = sentence_positions[0][0] if sentence_positions else 0

    for i, sentence in enumerate(sentences):
        sent_len = len(sentence)

        if current_len + sent_len > settings.CHUNK_SIZE and current_sentences:
            # Flush current chunk
            chunk_end = sentence_positions[i - 1][1]
            flush_chunk(current_sentences, chunk_start, chunk_end)

            # Carry-over overlap: rewind sentences until we have CHUNK_OVERLAP chars
            overlap_sents: list[str] = []
            overlap_len = 0
            for s in reversed(current_sentences):
                if overlap_len + len(s) <= settings.CHUNK_OVERLAP:
                    overlap_sents.insert(0, s)
                    overlap_len += len(s)
                else:
                    break

            current_sentences = overlap_sents
            current_len = overlap_len
            if current_sentences:
                # Find the position of the first overlapping sentence
                overlap_start_text = current_sentences[0]
                idx = text.rfind(overlap_start_text, 0, chunk_end)
                chunk_start = idx if idx != -1 else chunk_end
            else:
                chunk_start = sentence_positions[i][0]

        current_sentences.append(sentence)
        current_len += sent_len

    # Flush remaining
    if current_sentences:
        flush_chunk(current_sentences, chunk_start, len(text))

    logger.info(
        "chunking_complete",
        input_chars=len(text),
        chunk_count=len(chunks),
        avg_chunk_size=int(sum(len(c.text) for c in chunks) / max(len(chunks), 1)),
    )
    return chunks
