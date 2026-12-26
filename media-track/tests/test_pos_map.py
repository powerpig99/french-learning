"""Unit tests for Lexique 3.83 loader, UD -> Lexique POS mapping, quote sanitation, English filter, and PROPN filtering."""

from pathlib import Path
from types import SimpleNamespace

from fr_media.config import load_config
from fr_media.pos_map import (
    FrenchLemmatizer,
    LexiqueIndex,
    clean_french_lemma,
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


def test_clean_french_lemma_quote_sanitation_and_elisions() -> None:
    assert clean_french_lemma('porte"-monnaie') == "porte-monnaie"
    assert clean_french_lemma("«affaire»-là") == "affaire-là"
    assert clean_french_lemma(" «Lâcher!» ") == "lâcher"
    assert clean_french_lemma("l'eau") == "eau"
    assert clean_french_lemma("aujourd'hui") == "aujourd'hui"


def test_lexique_ligature_fallback_and_english_code_switch_filter(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    # French œ ligatures must map cleanly onto Lexique 3.83's iso-8859-1 'oe' entries
    for word in ("œil", "cœur", "œuvre", "sœur"):
        freq, _ = lex.lookup(word, "NOUN")
        assert freq > 10.0, f"Expected Lexique hit for {word}, got {freq}"
        assert lex.has_lemma(word)

    # Pure-English uninflected code-switches are skipped (including spaCy-truncated lemmas like awesome->awesom)
    for en_word in ("perfect", "offline", "awesome", "somebody", "sorry", "whatever", "please"):
        assert lex.is_uninflected_english_loan(en_word), en_word
    assert lex.is_uninflected_english_loan("awesom", surface="awesome")

    # Established French borrowings, French-English homographs, and inflected French verbs MUST be preserved
    for fr_word in (
        "cool",
        "job",
        "boss",
        "parking",
        "shopping",
        "week-end",
        "match",
        "film",
        "look",
        "pull",
        "ok",
        "issue",
        "grave",
        "place",
        "pain",
        "but",
        "car",
        "fin",
        "checker",
        "stresser",
    ):
        assert not lex.is_uninflected_english_loan(fr_word), fr_word


def test_propn_mid_sentence_oov_filter_and_quote_digit_cleanup(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    fake_doc = [
        SimpleNamespace(i=0, text="Sernine", lemma_="Sernine", pos_="NOUN", is_sent_start=True, is_space=False, is_punct=False, like_num=False, is_stop=False),
        SimpleNamespace(i=1, text="connait", lemma_="connaître", pos_="VERB", is_sent_start=False, is_space=False, is_punct=False, like_num=False, is_stop=False),
        # Mid-sentence capitalized OOV proper name mistagged as NOUN -> filtered out
        SimpleNamespace(i=2, text="Pellegrini", lemma_="Pellegrini", pos_="NOUN", is_sent_start=False, is_space=False, is_punct=False, like_num=False, is_stop=False),
        # Mid-sentence capitalized real French word present in Lexique -> preserved
        SimpleNamespace(i=3, text="Reine", lemma_="reine", pos_="NOUN", is_sent_start=False, is_space=False, is_punct=False, like_num=False, is_stop=False),
        # Internal quote artifact -> sanitized
        SimpleNamespace(i=4, text='porte"-monnaie', lemma_='porte"-monnaie', pos_="NOUN", is_sent_start=False, is_space=False, is_punct=False, like_num=False, is_stop=False),
        # Alphanumeric code with digits -> rejected by VALID_FR_LEMMA_RE
        SimpleNamespace(i=5, text="P3", lemma_="p3", pos_="NOUN", is_sent_start=False, is_space=False, is_punct=False, like_num=False, is_stop=False),
    ]
    toks = FrenchLemmatizer._extract_tokens(fake_doc, lexique=lex)
    lemmas = [t.lemma for t in toks]
    assert "pellegrini" not in lemmas
    assert "p3" not in lemmas
    assert "reine" in lemmas
    assert "connaître" in lemmas
    assert "porte-monnaie" in lemmas
    assert "sernine" in lemmas  # Sentence-initial token stays when not tagged PROPN by spaCy
