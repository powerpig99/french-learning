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


def test_lexique_verb_stub_resolution_and_corrupt_entries_excluded(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    # Valid infinitives recognized; Lexique's corrupt finite VER entries excluded
    assert lex.is_verb_lemma("demander")
    assert lex.is_verb_lemma("planter")
    assert lex.is_verb_lemma("être")
    assert not lex.is_verb_lemma("demande")
    assert not lex.is_verb_lemma("pler")
    assert not lex.is_verb_lemma("sais")
    assert not lex.is_verb_lemma("aurai")

    # Non-infinitive finite verb stubs & enclitic imperatives resolve cleanly to canonical infinitives
    cases = {
        "demande": "demander",
        "fixe": "fixer",
        "donne": "donner",
        "pose": "poser",
        "plante": "planter",
        "dépêche": "dépêcher",
        "attrape": "attraper",
        "couche": "coucher",
        "garde": "garder",
        "compte": "compter",
        "saoule": "saouler",
        "pose-la-moi": "poser",
        "a.": "avoir",
    }
    for surf, expected in cases.items():
        assert lex.resolve_verb_lemma(surf) == expected, f"{surf} -> {lex.resolve_verb_lemma(surf)}"


def test_extract_tokens_verb_stubs_suis_and_interjections_unit(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")

    def _tok(i: int, text: str, lemma: str, pos: str, *, dep: str = "", children: list = (), sent_start: bool = False):
        return SimpleNamespace(
            i=i,
            text=text,
            lemma_=lemma,
            pos_=pos,
            dep_=dep,
            children=children,
            is_sent_start=sent_start,
            is_space=False,
            is_punct=False,
            like_num=False,
            is_stop=False,
        )

    # Synthetic tokens covering all three spaCy failure modes
    je_child = SimpleNamespace(text="je", dep_="nsubj", pos_="PRON")
    y_child = SimpleNamespace(text="y", dep_="iobj", pos_="PRON")
    te_child = SimpleNamespace(text="te", dep_="obj", pos_="PRON")
    fake_doc = [
        _tok(0, "OK", "ok", "NOUN", sent_start=True),
        _tok(1, "Voilà", "voilà", "VERB"),
        _tok(2, "oui", "oui", "ADJ"),
        _tok(3, "Chut", "choir", "VERB"),
        _tok(4, "Si", "si", "VERB"),
        _tok(5, "demande", "demande", "VERB"),
        _tok(6, "plante", "pler", "VERB"),
        _tok(7, "saoule", "soûl", "VERB"),
        # Copular/locative 'j'y suis' -> normalized to ('être', 'AUX')
        _tok(8, "suis", "suivre", "VERB", children=[je_child, y_child]),
        # Genuine transitive 'je te suis' -> preserved as ('suivre', 'VERB')
        _tok(9, "suis", "suivre", "VERB", children=[je_child, te_child]),
        # Genuine imperative 'Suis-moi !' (no nsubj) -> preserved as ('suivre', 'VERB')
        _tok(10, "Suis", "suivre", "VERB", children=[]),
    ]
    toks = FrenchLemmatizer._extract_tokens(fake_doc, lexique=lex)
    pairs = [(t.surface, t.lemma, t.pos) for t in toks]
    assert ("OK", "ok", "INTJ") in pairs
    assert ("Voilà", "voilà", "INTJ") in pairs
    assert ("oui", "oui", "INTJ") in pairs
    assert ("Chut", "chut", "INTJ") in pairs
    assert ("Si", "si", "ADV") in pairs
    assert ("demande", "demander", "VERB") in pairs
    assert ("plante", "planter", "VERB") in pairs
    assert ("saoule", "saouler", "VERB") in pairs
    assert pairs[8] == ("suis", "être", "AUX")
    assert pairs[9] == ("suis", "suivre", "VERB")
    assert pairs[10] == ("Suis", "suivre", "VERB")


def test_real_spacy_suis_verb_stubs_and_interjections(tmp_path: Path) -> None:
    """Integration check against real fr_dep_news_trf for confirmed Lupin S01E02-E05 regressions."""
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    lemmatizer = FrenchLemmatizer("fr_dep_news_trf", lexique=lex)

    # 1. Locative/copular 'suis' -> 'être' (AUX)
    for loc_sent in (
        "Ça fait plus de 30 ans que je suis dans la maison.",
        "Eh bien, j'en suis toujours sur Paul Sernine.",
        "Bon eh bien tu as vu, j'y suis.",
        "Je l'ai retrouvé, je suis avec lui dans le train.",
    ):
        suis_toks = [t for t in lemmatizer.lemmatize(loc_sent) if t.surface.lower() == "suis"]
        assert suis_toks and all(t.lemma == "être" and t.pos == "AUX" for t in suis_toks), (loc_sent, suis_toks)

    # 2. Genuine 'suivre' (transitive, imperative, bare intransitive) preserved as 'suivre'
    for follow_sent in (
        "Je te suis.",
        "Je ne vous suis pas.",
        "Suis-moi !",
        "Tu vas trop vite, je ne suis plus.",
    ):
        suis_toks = [t for t in lemmatizer.lemmatize(follow_sent) if t.surface.lower() == "suis"]
        assert suis_toks and all(t.lemma == "suivre" and t.pos == "VERB" for t in suis_toks), (follow_sent, suis_toks)

    # 3. Finite VERB stubs & garbled back-formations resolve to canonical infinitives
    verb_checks = [
        ("Je te demande de m'excuser.", "demande", "demander"),
        ("Et c'est moi qui les fixe.", "fixe", "fixer"),
        ("Si je te donne un nom, tu arrêtes ?", "donne", "donner"),
        ("C'est Fabienne qui pose la bonne question !", "pose", "poser"),
        ("Il me plante toujours.", "plante", "planter"),
    ]
    for sent, surf, expected_lem in verb_checks:
        hits = [t for t in lemmatizer.lemmatize(sent) if t.surface.lower() == surf]
        assert hits and hits[0].lemma == expected_lem, (sent, hits)

    # 4. Basic interjections/presentatives normalized out of content POS
    for sent, surf in (
        ("OK. Merci pour le bouquin.", "ok"),
        ("Voilà, c'est tout, c'est ça, l'histoire.", "voilà"),
        ("Ah oui ? Alors que ce n'est pas le cas ?", "oui"),
        ("Bravo, mon fils.", "bravo"),
    ):
        hits = [t for t in lemmatizer.lemmatize(sent) if t.surface.lower() == surf]
        assert hits and hits[0].pos == "INTJ" and hits[0].lemma == surf, (sent, hits)

    # 5. S02 recap: irregular pre-vocalic ADJ allomorphs (bel/fol/mol -> beau/fou/mou),
    #    hyphen-split Lexique compounds (là-bas, peut-être, week-end, rendez-vous) while
    #    preserving verb+pronoun inversions (Est-ce), and lexicalized participle ADJs (sacré)
    for sent, surf, expected_lem, expected_pos in (
        ("C'est une belle initiative !", "belle", "beau", "ADJ"),
        ("Tu vas voir, ils ont les plus belles éditions ici.", "belles", "beau", "ADJ"),
        ("C'est une idée folle.", "folle", "fou", "ADJ"),
        ("Pour moi, un enfant, c'est sacré.", "sacré", "sacré", "ADJ"),
        ("Pellegrini sera assis là-bas, au deuxième balcon.", "là-bas", "là-bas", "ADV"),
        ("Peut-être qu'il vient.", "peut-être", "peut-être", "ADV"),
        ("J'ai rendez-vous ce week-end.", "rendez-vous", "rendez-vous", "NOUN"),
        ("J'ai rendez-vous ce week-end.", "week-end", "week-end", "NOUN"),
    ):
        toks = lemmatizer.lemmatize(sent)
        hits = [t for t in toks if t.surface.lower() == surf]
        assert hits and hits[0].lemma == expected_lem and hits[0].pos == expected_pos, (sent, toks)

    # Ensure verb+pronoun inversion 'Est-ce que' stays split (not merged into ADV 'est-ce')
    est_ce_toks = lemmatizer.lemmatize("Est-ce que tu sais où il habite ?")
    assert any(t.lemma == "être" for t in est_ce_toks)
    assert not any(t.lemma == "est-ce" for t in est_ce_toks)

    # 6. S03 recap: finite VERB surface-vs-lemma verification against Lexique 3.83
    #    (tue/tues -> tuer, traite -> traiter, alliez -> aller) while preserving past
    #    participle 'tue/tues' of 'taire', plus enclitic -là/-ci -> ADV and 'de quoi' -> PRON
    for sent, surf, expected_lem, expected_pos in (
        ("Dès qu'on en a fini avec le tableau, on tue Mariama.", "tue", "tuer", "VERB"),
        ("Tu tues la femme de Diop, je m'occupe de la vieille.", "tues", "tuer", "VERB"),
        ("Il me traite de menteur, là.", "traite", "traiter", "VERB"),
        ("Je savais que vous alliez dire ça.", "alliez", "aller", "VERB"),
        ("Elle s'est tue toute la soirée.", "tue", "taire", "VERB"),
        ("Elles se sont tues.", "tues", "taire", "VERB"),
        ("Cette beauté-là, elle n'appartient à personne.", "-là", "là", "ADV"),
        ("Ils veulent cette nuit-là et ce soir-ci.", "ci", "ci", "ADV"),
        ("Donc si je trouve de quoi lui mettre la pression, il ne pourra rien refuser.", "quoi", "quoi", "PRON"),
    ):
        toks = lemmatizer.lemmatize(sent)
        hits = [t for t in toks if t.surface.lower() == surf]
        assert hits and hits[0].lemma == expected_lem and hits[0].pos == expected_pos, (sent, toks)
