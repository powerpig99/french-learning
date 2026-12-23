"""Unit tests for Lexique 3.83 loader, UD -> Lexique POS mapping, and tutoring TSV extractor."""

from pathlib import Path

from fr_media.config import load_config
from fr_media.pos_map import (
    LexiqueIndex,
    extract_tutoring_sentences,
    lexique_cgram_to_ud,
)


def test_lexique_cache_and_ud_mapping(tmp_path: Path) -> None:
    cache_tsv = tmp_path / "lexique383.tsv"
    lex = LexiqueIndex(cache_tsv)
    assert cache_tsv.exists()
    assert len(lex._rows_sorted) > 20000

    # High-frequency French verb & noun lookups across UD -> Lexique tags
    freq_etre, _ = lex.lookup("être", "VERB")
    freq_avoir, _ = lex.lookup("avoir", "AUX")
    freq_cle, genre_cle = lex.lookup("clé", "NOUN")
    assert freq_etre > 1000.0
    assert freq_avoir > 1000.0
    assert freq_cle > 10.0
    assert genre_cle == "f"

    # Reflexive verb fallback ("se lever" -> "lever")
    freq_refl, _ = lex.lookup("se lever", "VERB")
    assert freq_refl > 5.0

    # Top lemmas helper returns valid (lemma, UD POS) tuples
    top50 = lex.top_lemmas(50)
    assert len(top50) == 50
    assert all(isinstance(lem, str) and isinstance(pos, str) for lem, pos in top50)


def test_lexique_cgram_to_ud() -> None:
    assert lexique_cgram_to_ud("VER") == "VERB"
    assert lexique_cgram_to_ud("NOM") == "NOUN"
    assert lexique_cgram_to_ud("PRO:per") == "PRON"
    assert lexique_cgram_to_ud("ART:def") == "DET"
    assert lexique_cgram_to_ud("PRE") == "ADP"


def test_extract_tutoring_sentences() -> None:
    cfg = load_config()
    sentences = extract_tutoring_sentences(cfg)
    # Class 1 (150) + Class 2 (150) = 300 tutoring sentences
    assert len(sentences) >= 300
    assert any("Je ne comprends pas." in s for s in sentences)
    assert any("Je m'appelle Lucas." in s for s in sentences)
