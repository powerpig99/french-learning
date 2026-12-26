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

