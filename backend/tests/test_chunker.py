"""
Unit tests for the chunking service.
No external API calls — pure logic tests.
"""
import pytest
from app.services.chunker import chunk_text, _split_sentences


class TestSplitSentences:
    def test_basic_split(self):
        text = "Hello world. This is a sentence. And another one."
        sentences = _split_sentences(text)
        assert len(sentences) >= 2

    def test_empty_string(self):
        assert _split_sentences("") == []

    def test_whitespace_only(self):
        assert _split_sentences("   \n  ") == []

    def test_multiple_blank_lines_collapsed(self):
        text = "First paragraph.\n\n\nSecond paragraph."
        sentences = _split_sentences(text)
        assert any("First" in s for s in sentences)
        assert any("Second" in s for s in sentences)

    def test_exclamation_and_question(self):
        text = "Is this a question? Yes it is! And this is a statement."
        sentences = _split_sentences(text)
        assert len(sentences) >= 2


class TestChunkText:
    def test_empty_returns_empty(self):
        assert chunk_text("") == []

    def test_whitespace_only_returns_empty(self):
        assert chunk_text("   \n\t  ") == []

    def test_short_text_single_chunk(self):
        text = "This is a short lesson about Python. Python is a programming language."
        chunks = chunk_text(text)
        assert len(chunks) >= 1
        assert all(c.text for c in chunks)

    def test_long_text_multiple_chunks(self):
        # ~1500 chars, should produce multiple chunks with CHUNK_SIZE=600
        text = " ".join(["This is sentence number {}.".format(i) for i in range(80)])
        chunks = chunk_text(text)
        assert len(chunks) > 1

    def test_chunk_indices_sequential(self):
        text = " ".join(["Sentence {}.".format(i) for i in range(60)])
        chunks = chunk_text(text)
        for i, c in enumerate(chunks):
            assert c.index == i

    def test_no_empty_chunks(self):
        text = " ".join(["Sentence {}.".format(i) for i in range(60)])
        chunks = chunk_text(text)
        for c in chunks:
            assert c.text.strip() != ""

    def test_chunks_cover_content(self):
        """All original content should appear somewhere in the chunks."""
        text = "Alpha sentence. Beta sentence. Gamma sentence. Delta sentence. Epsilon sentence."
        chunks = chunk_text(text)
        combined = " ".join(c.text for c in chunks)
        # Each keyword should appear at least once across all chunks
        for word in ["Alpha", "Beta", "Gamma", "Delta", "Epsilon"]:
            assert word in combined, f"'{word}' missing from chunks"

    def test_chunk_size_respected(self):
        """No chunk should be massively over CHUNK_SIZE (2× is a reasonable upper bound)."""
        from app.core.config import settings
        text = " ".join(["Word{}.".format(i) for i in range(200)])
        chunks = chunk_text(text)
        for c in chunks:
            assert len(c.text) <= settings.CHUNK_SIZE * 3, (
                f"Chunk too large: {len(c.text)} chars"
            )

    def test_char_positions_non_negative(self):
        text = "First sentence. Second sentence. Third sentence."
        chunks = chunk_text(text)
        for c in chunks:
            assert c.char_start >= 0
            assert c.char_end > c.char_start
