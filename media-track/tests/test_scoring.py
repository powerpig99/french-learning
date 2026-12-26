"""Unit tests for Stage 3 dual-mode scoring (bridge_a1_a2 vs strict_i_plus_1), MWEs, and dedup."""

from pathlib import Path

from fr_media.config import PipelineConfig
from fr_media.models import AlignedLine, ExtractedMwe
from fr_media.pos_map import LexiqueIndex, TokenLemma
from fr_media.stage3_filter import (
    _is_clean_single_speaker,
    _is_likely_english_only,
    _line_within_bounds,
    score_and_select_candidates,
)


def _line(
    lid: str,
    start: float,
    end: float,
    verbatim: str,
    standard: str | None = None,
    diff_type: str = "clean_match",
    chunk_idx: int = 1,
) -> AlignedLine:
    return AlignedLine(
        line_id=lid,
        seg_id=f"seg_{lid}",
        chunk_idx=chunk_idx,
        start=start,
        end=end,
        asr_text=verbatim,
        srt_text=standard or verbatim,
        diff_type=diff_type,  # type: ignore[arg-type]
        adjudicated_verbatim=verbatim,
        standard_written=standard or verbatim,
        reduction_notes=["ne-drop"] if diff_type == "spoken_reduction" else [],
    )


def test_dual_mode_bridge_vs_strict_and_dedup(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()

    known_keys = {
        ("je", "PRON"),
        ("avoir", "AUX"),
        ("avoir", "VERB"),
        ("être", "AUX"),
        ("être", "VERB"),
        ("le", "DET"),
        ("un", "DET"),
        ("ne", "ADV"),
        ("pas", "ADV"),
        ("ce", "PRON"),
        ("tu", "PRON"),
        ("il", "PRON"),
        ("sur", "ADP"),
    }
    known_strings = {k[0] for k in known_keys}

    lines = [
        # L1: strict i+1 (1 high-freq unknown: clé)
        _line("ep_0001", 1.0, 3.5, "J'ai pas la clé.", "Je n'ai pas la clé.", diff_type="spoken_reduction"),
        # L2: duplicate target (clé) in chunk 2 without spoken reduction -> dedup keeps L1 (higher ROI!)
        _line("ep_0002", 620.0, 622.5, "Tu as la clé ?", "Tu as la clé ?", chunk_idx=2),
        # L3: bridge i+2 (2 high-freq unknowns: voir + maison) -> accepted in bridge, rejected in strict
        _line("ep_0003", 10.0, 13.0, "Je vois la grande maison.", "Je vois la grande maison."),
        # L4: low-frequency one-off (rare word -> guide_only, never Anki)
        _line("ep_0004", 15.0, 18.0, "Il a un ornithorynque.", "Il a un ornithorynque."),
        # L5: 0 unknown single lemmas, but extracted opaque MWE ("quand même")
        _line("ep_0005", 20.0, 22.8, "C'est pas mal quand même.", "Ce n'est pas mal quand même.", diff_type="spoken_reduction"),
    ]
    line_tokens = {
        "ep_0001": [TokenLemma("Je", "je", "PRON"), TokenLemma("ai", "avoir", "VERB"), TokenLemma("la", "le", "DET"), TokenLemma("clé", "clé", "NOUN")],
        "ep_0002": [TokenLemma("Tu", "tu", "PRON"), TokenLemma("as", "avoir", "VERB"), TokenLemma("la", "le", "DET"), TokenLemma("clé", "clé", "NOUN")],
        "ep_0003": [TokenLemma("Je", "je", "PRON"), TokenLemma("vois", "voir", "VERB"), TokenLemma("la", "le", "DET"), TokenLemma("maison", "maison", "NOUN")],
        "ep_0004": [TokenLemma("Il", "il", "PRON"), TokenLemma("a", "avoir", "VERB"), TokenLemma("un", "un", "DET"), TokenLemma("ornithorynque", "ornithorynque", "NOUN")],
        "ep_0005": [TokenLemma("Ce", "ce", "PRON"), TokenLemma("est", "être", "VERB"), TokenLemma("pas", "pas", "ADV")],
    }
    mwes = [
        ExtractedMwe(line_id="ep_0005", expression="quand même", canonical_mwe="quand même", is_spoken_chunk=True)
    ]

    # Bridge A1/A2 mode: accepts clé (deduped with ep_count=2!), i+2 (voir/maison), and MWE; routes ornithorynque to guide_only
    bridge_doc = score_and_select_candidates(
        "ep", lines, line_tokens, known_keys, known_strings, lex, cfg, mwe_items=mwes, mode="bridge_a1_a2"
    )
    bridge_targets = {c.target_lemma: c for c in bridge_doc.candidates}
    assert "clé" in bridge_targets
    assert bridge_targets["clé"].ep_count == 2
    assert bridge_targets["clé"].line_id == "ep_0001"  # Kept spoken-reduction line over duplicate
    assert "quand même" in bridge_targets
    assert any(t in bridge_targets for t in ("voir", "maison"))  # High-freq i+2 allowed in bridge
    assert "ornithorynque" not in bridge_targets
    assert any(g.target_lemma == "ornithorynque" for g in bridge_doc.guide_only)

    # Strict i+1 mode: rejects i+2 (voir/maison), keeps clé + quand même
    strict_doc = score_and_select_candidates(
        "ep", lines, line_tokens, known_keys, known_strings, lex, cfg, mwe_items=mwes, mode="strict_i_plus_1"
    )
    strict_targets = {c.target_lemma for c in strict_doc.candidates}
    assert "clé" in strict_targets
    assert "quand même" in strict_targets
    assert "voir" not in strict_targets and "maison" not in strict_targets


def test_mwe_inflected_surface_matching_and_function_word_exclusion(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    lines = [
        # Conjugated verb inside MWE ("inquiète" -> lemma "inquiéter") + 1 extra unknown ("rentrer")
        _line(
            "ep_0010",
            10.0,
            12.2,
            "Je vais te faire rentrer, t'inquiète pas.",
            "Je vais te faire rentrer, ne t'inquiète pas.",
            diff_type="spoken_reduction",
        ),
        # Closed-class PRON ("quoi") should NOT become a standalone target
        _line("ep_0011", 15.0, 17.0, "Et moi, je fais quoi ?", "Et moi, je fais quoi ?"),
        # Trailing-ellipsis fragment should be excluded from flashcards
        _line("ep_0012", 20.0, 22.0, "Je voulais voir si c'était…", "Je voulais voir si c'était…"),
    ]
    line_tokens = {
        "ep_0010": [
            TokenLemma("rentrer", "rentrer", "VERB"),
            TokenLemma("inquiète", "inquiéter", "VERB"),
        ],
        "ep_0011": [TokenLemma("quoi", "quoi", "PRON")],
        "ep_0012": [TokenLemma("voulais", "vouloir", "VERB")],
    }
    mwes = [
        ExtractedMwe(
            line_id="ep_0010",
            expression="t'inquiète pas",
            canonical_mwe="t'inquiète pas",
            is_spoken_chunk=True,
        )
    ]
    doc = score_and_select_candidates(
        "ep", lines, line_tokens, set(), set(), lex, cfg, mwe_items=mwes, mode="bridge_a1_a2"
    )
    targets = [c.target_lemma for c in doc.candidates]
    assert targets == ["t'inquiète pas"]


def test_uncapped_whole_episode_and_existing_line_exclusion(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    assert cfg.nlp.bridge_a1_a2.cards_per_chunk_cap is None

    lines = [
        _line("ep_01", 1.0, 3.0, "Je cherche la clé.", chunk_idx=1),
        _line("ep_02", 610.0, 613.0, "Je vois la maison.", chunk_idx=2),
        # Trailing-comma incomplete clause should be skipped
        _line("ep_03", 620.0, 623.0, "Puis il ouvre la porte,", chunk_idx=2),
        # Lowercase continuation fragment should be skipped
        _line("ep_03b", 624.0, 626.5, "et les produits qui entrent.", chunk_idx=2),
        # Missing terminal punctuation fragment should be skipped
        _line("ep_03c", 627.0, 629.5, "Sauf les poubelles qui sortent", chunk_idx=2),
        # Valid quoted sentence should be accepted
        _line("ep_03d", 630.0, 632.5, '"On garde le livre."', chunk_idx=2),
        # Zero-frequency fragment ("end") even if ep_count>=2 should route to guide_only
        _line("ep_04", 633.0, 636.0, "Je pars ce week-end.", chunk_idx=2),
        _line("ep_05", 640.0, 643.0, "Bon week-end à tous.", chunk_idx=2),
    ]
    line_tokens = {
        "ep_01": [TokenLemma("clé", "clé", "NOUN")],
        "ep_02": [TokenLemma("maison", "maison", "NOUN")],
        "ep_03": [TokenLemma("porte", "porte", "NOUN")],
        "ep_03b": [TokenLemma("produit", "produit", "NOUN")],
        "ep_03c": [TokenLemma("sortent", "sortir", "VERB")],
        "ep_03d": [TokenLemma("livre", "livre", "NOUN")],
        "ep_04": [TokenLemma("end", "end", "NOUN")],
        "ep_05": [TokenLemma("end", "end", "NOUN")],
    }
    doc = score_and_select_candidates(
        "ep",
        lines,
        line_tokens,
        set(),
        set(),
        lex,
        cfg,
        mode="bridge_a1_a2",
        existing_line_ids={"ep_01"},
    )
    targets = [c.target_lemma for c in doc.candidates]
    assert targets == ["maison", "livre"]
    assert any(g.target_lemma == "end" for g in doc.guide_only)


def test_mwe_guard_rejects_single_word_and_preserves_elided_locutions(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    lines = [
        _line("ep_m1", 1.0, 3.5, "C'est carrément un truc de fou.", "C'est carrément un truc de fou."),
        _line("ep_m2", 4.0, 6.5, "D'ailleurs, je viens tout juste d'arriver.", "D'ailleurs, je viens tout juste d'arriver."),
    ]
    line_tokens = {
        "ep_m1": [TokenLemma("carrément", "carrément", "ADV")],
        "ep_m2": [TokenLemma("ailleurs", "ailleurs", "ADV")],
    }
    mwes = [
        ExtractedMwe(line_id="ep_m1", expression="carrément", canonical_mwe="carrément", is_spoken_chunk=True),
        ExtractedMwe(line_id="ep_m2", expression="d'ailleurs", canonical_mwe="d'ailleurs", is_spoken_chunk=True),
    ]
    doc = score_and_select_candidates(
        "ep", lines, line_tokens, {("carrément", "ADV"), ("ailleurs", "ADV")}, {"carrément", "ailleurs"}, lex, cfg, mwe_items=mwes, mode="strict_i_plus_1"
    )
    assert [c.target_lemma for c in doc.candidates] == ["d'ailleurs"]


def test_english_line_and_single_dash_two_speaker_filters() -> None:
    assert _is_likely_english_only("Warm it up, la la-la la la.")
    assert _is_likely_english_only("No hard feelings.")
    assert _is_likely_english_only("Sorry, I don't know.")
    assert not _is_likely_english_only("C'est vraiment cool, ce job.")
    assert not _is_likely_english_only("Il a un bon parking devant la gare.")
    assert not _is_likely_english_only("Le but est simple.")

    assert not _is_clean_single_speaker(_line("e1", 1.0, 4.0, "Tu viens ? -Non."))
    assert not _is_clean_single_speaker(_line("e2", 1.0, 4.0, "Tu viens ? - Non, je reste."))
    assert not _is_clean_single_speaker(_line("e3", 1.0, 4.0, "-Salut ! -Salut !"))
    assert not _is_clean_single_speaker(_line("e4", 1.0, 4.0, "Warm it up, la la-la la la."))
    assert not _is_clean_single_speaker(_line("e5", 1.0, 4.0, "Je voulais te dire -"))
    assert _is_clean_single_speaker(_line("e6", 1.0, 4.0, "C'est un arc-en-ciel magnifique."))
    assert _is_clean_single_speaker(_line("e7", 1.0, 4.0, "Il a un nouveau job."))


def test_stage3_honors_config_bounds_in_strict_mode(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()  # min_words=3, max_words=18, min_duration_sec=1.2, max_duration_sec=7.5

    # 3 words, 1.3s duration -> previously blocked by hardcoded strict min_words=4 / min_dur=1.5!
    ok_3w = _line("ep_3w", 1.0, 2.3, "Je garde l'indice.", "Je garde l'indice.")
    too_short_dur = _line("ep_short", 5.0, 5.9, "Je garde la clé.", "Je garde la clé.")  # 0.9s < 1.2s
    too_few_words = _line("ep_2w", 8.0, 10.0, "Bonne clé.", "Bonne clé.")  # 2 words < 3

    assert _line_within_bounds(ok_3w, cfg)
    assert not _line_within_bounds(too_short_dur, cfg)
    assert not _line_within_bounds(too_few_words, cfg)

    line_tokens = {
        "ep_3w": [TokenLemma("Je", "je", "PRON"), TokenLemma("garde", "garder", "VERB"), TokenLemma("indice", "indice", "NOUN")],
        "ep_short": [TokenLemma("Je", "je", "PRON"), TokenLemma("garde", "garder", "VERB"), TokenLemma("clé", "clé", "NOUN")],
        "ep_2w": [TokenLemma("Bonne", "bon", "ADJ"), TokenLemma("clé", "clé", "NOUN")],
    }
    known = {("je", "PRON"), ("garder", "VERB"), ("bon", "ADJ")}
    doc = score_and_select_candidates(
        "ep", [ok_3w, too_short_dur, too_few_words], line_tokens, known, {k[0] for k in known}, lex, cfg, mode="strict_i_plus_1"
    )
    assert [c.target_lemma for c in doc.candidates] == ["indice"]


def test_uninflected_english_code_switch_skipped_in_stage3(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    lines = [
        # Uninflected English 'awesome' (even with spaCy lemma 'awesom') must NOT block 'montre' from strict i+1!
        _line("ep_en", 1.0, 3.8, "C'est vraiment awesome, cette montre.", "C'est vraiment awesome, cette montre."),
        # Established French borrowing 'job' MUST stay eligible as a French vocabulary target
        _line("ep_loan", 5.0, 7.8, "Figure-toi que j'ai un job.", "Figure-toi que j'ai un job."),
    ]
    line_tokens = {
        "ep_en": [
            TokenLemma("vraiment", "vraiment", "ADV"),
            TokenLemma("awesome", "awesom", "ADJ"),
            TokenLemma("montre", "montre", "NOUN"),
        ],
        "ep_loan": [
            TokenLemma("avoir", "avoir", "VERB"),
            TokenLemma("job", "job", "NOUN"),
        ],
    }
    known = {("vraiment", "ADV"), ("avoir", "VERB")}
    doc = score_and_select_candidates(
        "ep", lines, line_tokens, known, {k[0] for k in known}, lex, cfg, mode="strict_i_plus_1"
    )
    assert [c.target_lemma for c in doc.candidates] == ["montre", "job"]


def test_known_mwe_span_masking_suppresses_constituents_and_preserves_outside_words(tmp_path: Path) -> None:
    """Already-known MWEs mask their own constituent tokens while leaving outside/standalone words eligible."""
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()

    known_keys = {
        ("être en train de", "MWE"),
        ("en fait", "MWE"),
        ("se foutre de la gueule de", "MWE"),
        ("venir de", "MWE"),
        ("ça fait (+ durée) que", "MWE"),
        ("avoir", "VERB"),
        ("être", "AUX"),
        ("faire", "VERB"),
        ("prendre", "VERB"),
        ("dire", "VERB"),
        ("savoir", "VERB"),
        ("foutre", "VERB"),
        ("fort", "ADJ"),
        ("grand", "ADJ"),
        ("malade", "NOUN"),
        ("regarder", "VERB"),
    }
    known_strings = {k[0] for k in known_keys}

    lines = [
        # L1: 'train' ONLY inside known 'être en train de' -> suppressed (no bogus 'train' card)
        _line("ep_mwe1", 1.0, 3.5, "C'est ça que tu es en train de me dire ?"),
        # L2: 'train' inside known 'être en train de' AND standalone 'le train' -> standalone 'train' preserved!
        _line("ep_mwe2", 5.0, 7.8, "Je suis en train de prendre le train."),
        # L3: 'fait' ONLY inside known 'en fait' -> suppressed
        _line("ep_mwe3", 10.0, 12.5, "Vous êtes deux grands malades, en fait."),
        # L4: 'fait' inside known 'en fait' AND standalone 'ce fait' -> standalone 'fait' preserved!
        _line("ep_mwe4", 15.0, 17.8, "En fait, ce fait est important."),
        # L5: known 'se foutre de la gueule de' masks 'gueule' and promotes outside 'capacité' to strict i+1!
        _line("ep_mwe5", 20.0, 23.0, "Vous avez une forte capacité à vous foutre de ma gueule."),
        # L6: known 'venir de' with variable arg 'tomber' in expression='vient de tomber' -> 'tomber' NOT masked!
        _line("ep_mwe6", 25.0, 28.0, "Regarde, ça vient de tomber sur Twitter."),
        # L7: known 'ça fait (+ durée) que' with variable arg 'années' -> 'année' NOT masked!
        _line("ep_mwe7", 30.0, 33.0, "Ça faisait des années que je savais."),
    ]
    line_tokens = {
        "ep_mwe1": [
            TokenLemma("tu", "tu", "PRON"),
            TokenLemma("es", "être", "AUX"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("train", "train", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("dire", "dire", "VERB"),
        ],
        "ep_mwe2": [
            TokenLemma("Je", "je", "PRON"),
            TokenLemma("suis", "être", "AUX"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("train", "train", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("prendre", "prendre", "VERB"),
            TokenLemma("le", "le", "DET"),
            TokenLemma("train", "train", "NOUN"),
        ],
        "ep_mwe3": [
            TokenLemma("grands", "grand", "ADJ"),
            TokenLemma("malades", "malade", "NOUN"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("fait", "fait", "NOUN"),
        ],
        "ep_mwe4": [
            TokenLemma("En", "en", "ADP"),
            TokenLemma("fait", "fait", "NOUN"),
            TokenLemma("ce", "ce", "DET"),
            TokenLemma("fait", "fait", "NOUN"),
            TokenLemma("est", "être", "AUX"),
            TokenLemma("important", "important", "ADJ"),
        ],
        "ep_mwe5": [
            TokenLemma("avez", "avoir", "VERB"),
            TokenLemma("forte", "fort", "ADJ"),
            TokenLemma("capacité", "capacité", "NOUN"),
            TokenLemma("à", "à", "ADP"),
            TokenLemma("vous", "vous", "PRON"),
            TokenLemma("foutre", "foutre", "VERB"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("ma", "mon", "DET"),
            TokenLemma("gueule", "gueule", "NOUN"),
        ],
        "ep_mwe6": [
            TokenLemma("Regarde", "regarder", "VERB"),
            TokenLemma("vient", "venir", "VERB"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("tomber", "tomber", "VERB"),
        ],
        "ep_mwe7": [
            TokenLemma("Ça", "cela", "PRON"),
            TokenLemma("faisait", "faire", "VERB"),
            TokenLemma("des", "un", "DET"),
            TokenLemma("années", "année", "NOUN"),
            TokenLemma("que", "que", "SCONJ"),
            TokenLemma("savais", "savoir", "VERB"),
        ],
    }
    mwes = [
        ExtractedMwe(line_id="ep_mwe1", expression="es en train de", canonical_mwe="être en train de"),
        ExtractedMwe(line_id="ep_mwe2", expression="en train de", canonical_mwe="être en train de"),
        ExtractedMwe(line_id="ep_mwe3", expression="en fait", canonical_mwe="en fait"),
        ExtractedMwe(line_id="ep_mwe4", expression="En fait", canonical_mwe="en fait"),
        ExtractedMwe(line_id="ep_mwe5", expression="vous foutre de ma gueule", canonical_mwe="se foutre de la gueule de"),
        ExtractedMwe(line_id="ep_mwe6", expression="vient de tomber", canonical_mwe="venir de"),
        ExtractedMwe(line_id="ep_mwe7", expression="Ça faisait des années que", canonical_mwe="ça fait (+ durée) que"),
    ]

    doc = score_and_select_candidates(
        "ep", lines, line_tokens, known_keys, known_strings, lex, cfg, mwe_items=mwes, mode="strict_i_plus_1"
    )
    by_lid = {c.line_id: c for c in doc.candidates}
    assert "ep_mwe1" not in by_lid  # Suppressed inside known MWE
    assert "ep_mwe3" not in by_lid  # Suppressed inside known MWE
    assert by_lid["ep_mwe2"].target_lemma == "train"  # Standalone 'le train' preserved!
    assert by_lid["ep_mwe5"].target_lemma == "capacité"
    assert by_lid["ep_mwe5"].unknown_count == 1
    assert by_lid["ep_mwe6"].target_lemma == "tomber"
    assert by_lid["ep_mwe7"].target_lemma == "année"

    # In bridge mode, ep_mwe4 (standalone 'fait' + 'important') keeps 'fait' unmasked alongside 'important'
    doc_bridge = score_and_select_candidates(
        "ep", [lines[3]], {"ep_mwe4": line_tokens["ep_mwe4"]}, known_keys, known_strings, lex, cfg, mwe_items=[mwes[3]], mode="bridge_a1_a2"
    )
    assert len(doc_bridge.candidates) == 1
    assert {doc_bridge.candidates[0].target_lemma, *doc_bridge.candidates[0].secondary_unknowns} == {"fait", "important"}


def test_duplicate_lemma_across_pos_not_double_counted(tmp_path: Path) -> None:
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    lines = [_line("ep_dup", 1.0, 3.8, "Il a un truc sérieux, un autre truc.")]
    line_tokens = {
        "ep_dup": [
            TokenLemma("truc", "truc", "NOUN"),
            TokenLemma("truc", "truc", "ADV"),
        ]
    }
    doc = score_and_select_candidates(
        "ep", lines, line_tokens, set(), set(), lex, cfg, mode="strict_i_plus_1"
    )
    assert len(doc.candidates) == 1
    assert doc.candidates[0].target_lemma == "truc"
    assert doc.candidates[0].unknown_count == 1
    assert doc.candidates[0].secondary_unknowns == []


def test_secondary_known_mwe_masking_on_multi_mwe_lines_and_literal_guards(tmp_path: Path) -> None:
    """Secondary known MWEs on multi-MWE lines are masked strictly without affecting literal uses."""
    lex = LexiqueIndex(tmp_path / "lexique383.tsv")
    cfg = PipelineConfig()
    known_keys = {
        ("laisser tomber", "MWE"),
        ("se barrer", "MWE"),
        ("avoir raison", "MWE"),
        ("avoir", "AUX"),
        ("avoir", "VERB"),
        ("être", "AUX"),
        ("laisser", "VERB"),
        ("tomber", "VERB"),
        ("bon", "ADJ"),
        ("route", "NOUN"),
    }
    known_strings = {k[0] for k in known_keys}

    lines = [
        # L1: 2 known MWEs ('laisser tomber' emitted by LLM + 'se barrer' secondary) -> both masked!
        _line("ep_2mwe", 1.0, 4.0, "Il a laissé tomber ça en se barrant."),
        # L2: negated compound tense reflexive ('ne t'es pas barré') -> masked!
        _line("ep_neg_refl", 5.0, 8.0, "Tu ne t'es pas barré ?"),
        # L3: literal non-reflexive 'barrer la route' -> NOT masked!
        _line("ep_lit_barrer", 10.0, 13.0, "Il a barré la route."),
        # L4: literal 'avoir une bonne raison' (intervening adj/det) -> NOT masked as 'avoir raison'!
        _line("ep_lit_raison", 15.0, 18.0, "J'ai une bonne raison."),
    ]
    line_tokens = {
        "ep_2mwe": [
            TokenLemma("Il", "il", "PRON"),
            TokenLemma("a", "avoir", "AUX"),
            TokenLemma("laissé", "laisser", "VERB"),
            TokenLemma("tomber", "tomber", "VERB"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("se", "se", "PRON"),
            TokenLemma("barrant", "barrer", "VERB"),
        ],
        "ep_neg_refl": [
            TokenLemma("Tu", "tu", "PRON"),
            TokenLemma("ne", "ne", "ADV"),
            TokenLemma("t'", "te", "PRON"),
            TokenLemma("es", "être", "AUX"),
            TokenLemma("pas", "pas", "ADV"),
            TokenLemma("barré", "barrer", "VERB"),
        ],
        "ep_lit_barrer": [
            TokenLemma("Il", "il", "PRON"),
            TokenLemma("a", "avoir", "AUX"),
            TokenLemma("barré", "barrer", "VERB"),
            TokenLemma("la", "le", "DET"),
            TokenLemma("route", "route", "NOUN"),
        ],
        "ep_lit_raison": [
            TokenLemma("J'", "je", "PRON"),
            TokenLemma("ai", "avoir", "VERB"),
            TokenLemma("une", "un", "DET"),
            TokenLemma("bonne", "bon", "ADJ"),
            TokenLemma("raison", "raison", "NOUN"),
        ],
    }
    mwes = [
        ExtractedMwe(line_id="ep_2mwe", expression="laissé tomber", canonical_mwe="laisser tomber"),
    ]
    doc = score_and_select_candidates(
        "ep", lines, line_tokens, known_keys, known_strings, lex, cfg, mwe_items=mwes, mode="strict_i_plus_1"
    )
    by_lid = {c.line_id: c for c in doc.candidates}
    assert "ep_2mwe" not in by_lid
    assert "ep_neg_refl" not in by_lid
    assert by_lid["ep_lit_barrer"].target_lemma == "barrer"
    assert by_lid["ep_lit_raison"].target_lemma == "raison"


def test_idiom_swap_lexically_faithful_scoring_and_register_notes_rendering(
    tmp_path: Path, monkeypatch
) -> None:
    """
    Verify D1-A contract:
    1. `idiom_swap` keeps authentic spoken colloquialisms/verlan lexically untranslated in
       `standard_written` (expanding only contractions/elisions/ne-drop), so Stage 3 targets
       the actually spoken lemma (`choper`) and cleanly masks spoken MWEs (`foutre en l'air`)
       with zero phantom standard-synonym secondary unknowns.
    2. Both Markdown (`render_markdown_guide`) and HTML (`build_scene_reader`) render
       `reduction_notes` even when `standard_written == adjudicated_verbatim`.
    """
    from fr_media.models import AlignedEpisodeDocument, GuideTaskResponse
    from fr_media.stage4_guide import render_markdown_guide
    from fr_media.stage5_reader import build_scene_reader

    lex_path = tmp_path / "lexique383.tsv"
    lex_path.write_text(
        "ortho\tlemme\tcgram\tgenre\tfreqlemfilms2\n"
        "chopé\tchoper\tVER\t\t17.69\n"
        "foutue\tfoutre\tVER\t\t400.67\n"
        "vie\tvie\tNOM\tf\t1021.22\n"
        "air\tair\tNOM\tm\t485.18\n",
        encoding="utf-8",
    )
    lex = LexiqueIndex(lex_path)
    cfg = PipelineConfig()

    known_keys = {
        ("je", "PRON"),
        ("ne", "ADV"),
        ("savoir", "VERB"),
        ("pas", "ADV"),
        ("où", "ADV"),
        ("tu", "PRON"),
        ("avoir", "AUX"),
        ("ça", "PRON"),
        ("mon", "DET"),
        ("vie", "NOUN"),
        ("aussi", "ADV"),
        ("il", "PRON"),
        ("le", "PRON"),
        ("le", "DET"),
        ("en", "ADP"),
        ("air", "NOUN"),
    }
    known_strings = {k[0] for k in known_keys}

    # Line 1: contraction + colloquialism (standard_written != adjudicated_verbatim, keeps 'chopé')
    ln_choper = AlignedLine(
        line_id="ep_choper",
        seg_id="seg_ep_choper",
        chunk_idx=1,
        start=1.0,
        end=4.0,
        asr_text="Chais pas où t'as chopé ça.",
        srt_text="Je ne sais pas où tu as eu ça.",
        diff_type="idiom_swap",
        adjudicated_verbatim="Chais pas où t'as chopé ça.",
        standard_written="Je ne sais pas où tu as chopé ça.",
        reduction_notes=[
            "je ne sais pas → chais pas",
            "tu as → t'as",
            "choper (colloquial) = obtenir / avoir",
        ],
    )
    # Line 2: pure colloquial MWE (standard_written == adjudicated_verbatim, keeps 'foutue en l'air')
    ln_foutre = AlignedLine(
        line_id="ep_foutre",
        seg_id="seg_ep_foutre",
        chunk_idx=1,
        start=6.0,
        end=9.0,
        asr_text="Ma vie aussi, il l'a foutue en l'air.",
        srt_text="Ma vie aussi, il l'a détruite.",
        diff_type="idiom_swap",
        adjudicated_verbatim="Ma vie aussi, il l'a foutue en l'air.",
        standard_written="Ma vie aussi, il l'a foutue en l'air.",
        reduction_notes=["foutre en l'air (colloquial) = détruire"],
    )

    line_tokens = {
        "ep_choper": [
            TokenLemma("Je", "je", "PRON"),
            TokenLemma("ne", "ne", "ADV"),
            TokenLemma("sais", "savoir", "VERB"),
            TokenLemma("pas", "pas", "ADV"),
            TokenLemma("où", "où", "ADV"),
            TokenLemma("tu", "tu", "PRON"),
            TokenLemma("as", "avoir", "AUX"),
            TokenLemma("chopé", "choper", "VERB"),
            TokenLemma("ça", "ça", "PRON"),
        ],
        "ep_foutre": [
            TokenLemma("Ma", "mon", "DET"),
            TokenLemma("vie", "vie", "NOUN"),
            TokenLemma("aussi", "aussi", "ADV"),
            TokenLemma("il", "il", "PRON"),
            TokenLemma("l'", "le", "PRON"),
            TokenLemma("a", "avoir", "AUX"),
            TokenLemma("foutue", "foutre", "VERB"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("l'", "le", "DET"),
            TokenLemma("air", "air", "NOUN"),
        ],
    }
    mwes = [
        ExtractedMwe(
            line_id="ep_foutre",
            expression="foutue en l'air",
            canonical_mwe="foutre en l'air",
            is_spoken_chunk=False,
        )
    ]

    doc = score_and_select_candidates(
        "ep",
        [ln_choper, ln_foutre],
        line_tokens,
        known_keys,
        known_strings,
        lex,
        cfg,
        mwe_items=mwes,
        mode="strict_i_plus_1",
    )
    by_lid = {c.line_id: c for c in doc.candidates}
    assert by_lid["ep_choper"].target_lemma == "choper"
    assert by_lid["ep_choper"].has_spoken_reduction is True
    assert by_lid["ep_foutre"].target_lemma == "foutre en l'air"
    assert by_lid["ep_foutre"].secondary_unknowns == []
    assert by_lid["ep_foutre"].unknown_count == 1

    # Verify Markdown and HTML transcript rendering preserve reduction_notes on both lines
    guide = GuideTaskResponse(
        episode_id="ep_idiom",
        chunk_idx=0,
        scene_title="Idiom Test",
        scene_summary="Testing register notes.",
    )
    md = render_markdown_guide("ep_idiom", 0, guide, [ln_choper, ln_foutre], [])
    assert "- Standard: Je ne sais pas où tu as chopé ça. — *je ne sais pas → chais pas; tu as → t'as; choper (colloquial) = obtenir / avoir*" in md
    assert "- Register / note: *foutre en l'air (colloquial) = détruire*" in md

    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))
    ep_dir = cfg.episode_dir("ep_idiom")
    (ep_dir / "work").mkdir(parents=True)
    aligned_doc = AlignedEpisodeDocument(
        episode_id="ep_idiom",
        duration_sec=10.0,
        lines=[ln_choper, ln_foutre],
    )
    (ep_dir / "work" / "aligned_lines.json").write_text(
        aligned_doc.model_dump_json(indent=2), encoding="utf-8"
    )
    html_path, _ = build_scene_reader("ep_idiom", 0, cfg)
    html_out = html_path.read_text(encoding="utf-8")
    assert "<strong>Standard FR:</strong> Je ne sais pas où tu as chopé ça." in html_out
    assert "choper (colloquial) = obtenir / avoir" in html_out
    assert "<strong>Register / note:</strong> <em>foutre en l&#39;air (colloquial) = détruire</em>" in html_out


def test_intra_episode_selected_mwe_masks_same_episode_constituent_fragments(tmp_path: Path) -> None:
    """
    S02 recap regression: when an MWE ('en bas de chez', 'à côté de') is selected as a new
    card candidate on one line of an episode, Pass 2 must also mask its constituent span on
    other lines of the SAME episode where the MWE recurs without a second MWE extraction
    (preventing duplicate fragment cards like 'bas' / 'côté'), while leaving genuine
    standalone occurrences outside the MWE span fully eligible.
    """
    lex_path = tmp_path / "lexique383.tsv"
    lex_path.write_text(
        "ortho\tlemme\tcgram\tgenre\tfreqlemfilms2\n"
        "bas\tbas\tNOM\tm\t120.0\n"
        "côté\tcôté\tNOM\tm\t310.0\n"
        "droit\tdroit\tADJ\tm\t150.0\n",
        encoding="utf-8",
    )
    lex = LexiqueIndex(lex_path)
    cfg = PipelineConfig()

    known_keys = {
        ("ce", "PRON"),
        ("être", "AUX"),
        ("être", "VERB"),
        ("qui", "PRON"),
        ("le", "DET"),
        ("type", "NOUN"),
        ("en", "ADP"),
        ("de", "ADP"),
        ("chez", "ADP"),
        ("vous", "PRON"),
        ("à", "ADP"),
        ("il", "PRON"),
        ("se", "PRON"),
        ("asseoir", "VERB"),
        ("toi", "PRON"),
        ("gars", "NOUN"),
        ("regarder", "VERB"),
        ("droit", "ADJ"),
    }
    known_strings = {k[0] for k in known_keys}

    lines = [
        _line("ep_mwe1", 1.0, 4.0, "C'était qui, les types en bas de chez vous ?"),
        _line("ep_mwe1_repeat", 6.0, 9.0, "C'était qui, les types en bas de chez vous ?"),
        _line("ep_mwe2", 11.0, 14.0, "Il s'est assis à côté de toi ?"),
        _line("ep_mwe2_repeat", 16.0, 19.0, "Le gars à côté de toi est assis."),
        _line("ep_standalone_cote", 21.0, 24.0, "Regarde le côté droit."),
    ]
    line_tokens = {
        "ep_mwe1": [
            TokenLemma("C'", "ce", "PRON"),
            TokenLemma("était", "être", "AUX"),
            TokenLemma("qui", "qui", "PRON"),
            TokenLemma("les", "le", "DET"),
            TokenLemma("types", "type", "NOUN"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("bas", "bas", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("chez", "chez", "ADP"),
            TokenLemma("vous", "vous", "PRON"),
        ],
        "ep_mwe1_repeat": [
            TokenLemma("C'", "ce", "PRON"),
            TokenLemma("était", "être", "AUX"),
            TokenLemma("qui", "qui", "PRON"),
            TokenLemma("les", "le", "DET"),
            TokenLemma("types", "type", "NOUN"),
            TokenLemma("en", "en", "ADP"),
            TokenLemma("bas", "bas", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("chez", "chez", "ADP"),
            TokenLemma("vous", "vous", "PRON"),
        ],
        "ep_mwe2": [
            TokenLemma("Il", "il", "PRON"),
            TokenLemma("s'", "se", "PRON"),
            TokenLemma("est", "être", "AUX"),
            TokenLemma("assis", "asseoir", "VERB"),
            TokenLemma("à", "à", "ADP"),
            TokenLemma("côté", "côté", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("toi", "toi", "PRON"),
        ],
        "ep_mwe2_repeat": [
            TokenLemma("Le", "le", "DET"),
            TokenLemma("gars", "gars", "NOUN"),
            TokenLemma("à", "à", "ADP"),
            TokenLemma("côté", "côté", "NOUN"),
            TokenLemma("de", "de", "ADP"),
            TokenLemma("toi", "toi", "PRON"),
            TokenLemma("est", "être", "AUX"),
            TokenLemma("assis", "asseoir", "VERB"),
        ],
        "ep_standalone_cote": [
            TokenLemma("Regarde", "regarder", "VERB"),
            TokenLemma("le", "le", "DET"),
            TokenLemma("côté", "côté", "NOUN"),
            TokenLemma("droit", "droit", "ADJ"),
        ],
    }
    mwes = [
        ExtractedMwe(line_id="ep_mwe1", expression="en bas de chez", canonical_mwe="en bas de chez"),
        ExtractedMwe(line_id="ep_mwe2", expression="à côté de", canonical_mwe="à côté de"),
    ]

    doc = score_and_select_candidates(
        "ep", lines, line_tokens, known_keys, known_strings, lex, cfg, mwe_items=mwes, mode="bridge_a1_a2"
    )
    by_lid = {c.line_id: c for c in doc.candidates}
    assert by_lid["ep_mwe1"].target_lemma == "en bas de chez"
    assert by_lid["ep_mwe2"].target_lemma == "à côté de"
    assert "ep_mwe1_repeat" not in by_lid
    assert "ep_mwe2_repeat" not in by_lid
    # Standalone 'côté' outside 'à côté de' remains fully eligible
    assert by_lid["ep_standalone_cote"].target_lemma == "côté"

