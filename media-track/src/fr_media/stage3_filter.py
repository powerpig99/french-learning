"""Stage 3: Full-episode spaCy lemmatization, Lexique 3.83 lookup, MWE extraction, and dual-mode scoring."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Literal

from rich.console import Console

from fr_media.backup import DataSafetyError
from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.llm import (
    cleanup_stale_task_files,
    dispatch_or_prepare_task,
    load_validated_response,
    split_balanced,
)
from fr_media.models import (
    AlignedEpisodeDocument,
    AlignedLine,
    ApprovedCardsDocument,
    CandidatesDocument,
    CardCandidate,
    ExtractedMwe,
    MweTaskBatch,
    MweTaskItem,
    MweTaskResponse,
    ShardedTaskManifest,
    TaskShardRef,
)
from fr_media.pos_map import FrenchLemmatizer, LexiqueIndex, TokenLemma

console = Console()

MULTI_SPEAKER_DASH_RE = re.compile(
    r"(?:^|\s)[-–—]\s*\S+.*(?:^|\s)[-–—]\s*\S+|[.!?…»\"”]\s+[-–—]\s*[A-ZÀ-ÖØ-Þ]"
)
CONTENT_TARGET_POS = {"VERB", "NOUN", "ADJ", "ADV"}
TRIVIAL_ADV_LEMMAS = {
    "ne",
    "pas",
    "non",
    "oui",
    "ouais",
    "là",
    "ici",
    "très",
    "bien",
    "plus",
    "aussi",
    "si",
    "où",
    "quand",
    "comment",
    "alors",
    "donc",
    "hein",
    "ben",
    "bah",
    "peu",
}

# Pure-English lyrics/dialogue stopwords (excludes French homographs like 'on', 'me', 'ma',
# 'but', 'or', 'car', 'son', 'ton', 'mon', 'as', 'point', 'fine', 'living', 'stop').
ENGLISH_STOPWORDS = {
    "the", "and", "you", "your", "that", "this", "with", "from", "have", "what",
    "when", "where", "which", "would", "could", "should", "must", "can't", "don't",
    "won't", "i'm", "it's", "let's", "there", "their", "about", "because", "really",
    "anyone", "wrong", "hard", "feelings", "judge", "asking", "exist", "were", "was",
    "they", "our", "all", "can", "will", "make", "not", "own", "just", "know", "think",
    "want", "need", "born", "choose", "rules", "meant", "die", "valid", "sorry",
    "please", "thank", "thanks", "yes", "nope", "yeah", "okay", "fuck", "fucking",
    "warm", "come", "back", "here", "now", "never", "always", "everybody", "somebody",
    "nothing", "something", "whatever", "hello", "goodbye", "bye", "is", "are", "be",
    "we", "my", "it", "of", "to", "in", "up", "out", "down",
}
FR_ELISION_GUARD_RE = re.compile(r"(?:^|\s)(?:c|d|j|l|m|n|s|t|qu)['’]", flags=re.IGNORECASE)


def compute_roi_score(
    freqlemfilms2: float,
    ep_count: int,
    *,
    has_spoken_reduction: bool = False,
    unknown_count: int = 1,
    is_mwe: bool = False,
    is_bridge_mode: bool = False,
) -> float:
    base = math.log10(max(0.0, freqlemfilms2) + 1.0)
    recurrence = 0.8 * min(max(ep_count - 1, 0), 3)
    spoken_bonus = 0.5 if has_spoken_reduction else 0.0
    i2_penalty = 0.6 if unknown_count >= 2 else 0.0
    mwe_bonus = 0.8 if (is_mwe and is_bridge_mode) else (0.4 if is_mwe else 0.0)
    return round(base + recurrence + spoken_bonus + mwe_bonus - i2_penalty, 4)


def _word_count(text: str) -> int:
    # Count alphabetic French words (excluding pure digits or single-letter unit stubs like "8 h")
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-zÀ-ÖØ-öø-ÿ]+)?", text or "")
    return sum(1 for w in words if len(w) >= 2 or w.lower() in {"a", "à", "y"})


def _is_likely_english_only(text: str) -> bool:
    """Detect predominantly English lines (e.g. English theme songs or pure-English replies)."""
    low = (text or "").lower()
    if not low.strip():
        return False
    # Any French diacritic/ligature or French clitic elision guarantees French dialogue
    if any(ch in low for ch in "àâäæçéèêëîïôöœùûüÿ"):
        return False
    if FR_ELISION_GUARD_RE.search(low):
        return False
    tokens = re.findall(r"[a-z']+", low)
    if not tokens:
        return False
    en_hits = sum(1 for t in tokens if t in ENGLISH_STOPWORDS)
    return (en_hits >= 2 and (en_hits / len(tokens)) >= 0.35) or (
        len(tokens) <= 2 and en_hits == len(tokens)
    )


VALID_UTTERANCE_START_RE = re.compile(r'^[«"“\'(\[]?[A-ZÀ-ÖØ-Þ0-9]')
VALID_UTTERANCE_END_RE = re.compile(r'[.!?][»"”\')\] ]*$')
MWE_WORD_RE = re.compile(r"[a-zà-öø-ÿœæ]+", flags=re.IGNORECASE)
PAREN_SLOT_RE = re.compile(r"\([^)]*\)")
REFL_CLITIC_FORMS: frozenset[str] = frozenset({"se", "s", "me", "m", "te", "t", "nous", "vous"})
MWE_BRIDGE_LEMMAS: frozenset[str] = frozenset({"ne", "pas", "plus", "jamais", "rien"})


def _norm_lig(word: str) -> str:
    return word.replace("œ", "oe").replace("æ", "ae")


def _compile_known_mwes(
    known_keys: set[tuple[str, str]], lexique: LexiqueIndex | None = None
) -> list[list[tuple[str, bool, str | None]]]:
    """Precompile already-known MWEs into ordered (word_norm, is_leading_refl, verb_norm) tuples."""
    compiled: list[list[tuple[str, bool, str | None]]] = []
    for lem, pos in sorted(known_keys):
        if pos != "MWE":
            continue
        clean = PAREN_SLOT_RE.sub(" ", lem.strip().lower())
        words = MWE_WORD_RE.findall(clean)
        if len(words) < 2:
            continue
        spec: list[tuple[str, bool, str | None]] = []
        for wi, w in enumerate(words):
            w_norm = _norm_lig(w)
            is_refl = wi == 0 and w_norm in {"se", "s"}
            verb_lem = None if (is_refl or lexique is None) else lexique.resolve_verb_lemma(w)
            verb_norm = _norm_lig(verb_lem) if verb_lem else None
            spec.append((w_norm, is_refl, verb_norm))
        compiled.append(spec)
    return compiled


def _strict_known_mwe_token_indices(
    tokens: list[TokenLemma],
    compiled_known_mwes: list[list[tuple[str, bool, str | None]]],
) -> set[int]:
    """
    Deterministically mask token spans of already-known MWEs on multi-MWE lines where the
    1-MWE-per-line Stage 3 extractor could only emit one expression (e.g., 'laisser tomber' +
    'se barrer', or 'avoir besoin de' + 'en fait').
    Requires ALL constituent words in exact left-to-right order with gaps <= 2 tokens strictly
    limited to auxiliaries (AUX) or negation particles ('ne'/'pas'/'plus'/'jamais'/'rien'), so
    literal/non-idiomatic uses ('J'ai une bonne raison', 'Il a barré la route', 'dans le train')
    are never masked.
    """
    covered: set[int] = set()
    if not tokens or not compiled_known_mwes:
        return covered

    n = len(tokens)
    tok_lemmas = [_norm_lig((t.lemma or "").lower()) for t in tokens]
    tok_surfs = [
        {_norm_lig(p) for p in MWE_WORD_RE.findall((t.surface or "").lower())}
        for t in tokens
    ]
    tok_raw_surf = [(t.surface or "").lower().strip("'’") for t in tokens]
    line_vocab: set[str] = set(tok_lemmas)
    for sp in tok_surfs:
        line_vocab.update(sp)
    has_refl_pron = any(
        tokens[i].pos == "PRON"
        and (tok_lemmas[i] in REFL_CLITIC_FORMS or tok_raw_surf[i] in REFL_CLITIC_FORMS)
        for i in range(n)
    )

    def _tok_matches(idx: int, w_norm: str, is_refl: bool, verb_norm: str | None) -> bool:
        tok = tokens[idx]
        if is_refl:
            return tok.pos == "PRON" and (
                tok_lemmas[idx] in REFL_CLITIC_FORMS or tok_raw_surf[idx] in REFL_CLITIC_FORMS
            )
        if tok_lemmas[idx] == w_norm or w_norm in tok_surfs[idx]:
            return True
        if verb_norm is not None and tok.pos in ("VERB", "AUX") and tok_lemmas[idx] == verb_norm:
            return True
        return False

    def _gap_allowed(prev_idx: int, next_idx: int) -> bool:
        gap = next_idx - prev_idx - 1
        if gap == 0:
            return True
        if gap > 2:
            return False
        for mid_i in range(prev_idx + 1, next_idx):
            mid = tokens[mid_i]
            if mid.pos != "AUX" and tok_lemmas[mid_i] not in MWE_BRIDGE_LEMMAS:
                return False
        return True

    for spec in compiled_known_mwes:
        # Fast pre-filter before index matching
        possible = True
        for w_norm, is_refl, verb_norm in spec:
            if is_refl:
                if not has_refl_pron:
                    possible = False
                    break
            elif w_norm not in line_vocab and (verb_norm is None or verb_norm not in line_vocab):
                possible = False
                break
        if not possible:
            continue

        slot_hits: list[list[int]] = []
        for w_norm, is_refl, verb_norm in spec:
            hits = [i for i in range(n) if _tok_matches(i, w_norm, is_refl, verb_norm)]
            if not hits:
                slot_hits = []
                break
            slot_hits.append(hits)
        if not slot_hits:
            continue

        def _dfs(wi: int, prev_idx: int | None, path: list[int]) -> None:
            if wi == len(slot_hits):
                covered.update(path)
                return
            for i in slot_hits[wi]:
                if prev_idx is None:
                    _dfs(wi + 1, i, [i])
                elif i > prev_idx and _gap_allowed(prev_idx, i):
                    _dfs(wi + 1, i, path + [i])

        _dfs(0, None, [])

    return covered


def _mwe_covered_token_indices(
    tokens: list[TokenLemma],
    mwe: ExtractedMwe,
    lexique: LexiqueIndex | None = None,
) -> set[int]:
    """
    Locate token indices in `tokens` belonging to `mwe.canonical_mwe`'s own constituents.
    - Strips parenthetical variable-slot annotations (e.g., '(+ durée)', '(+ inf.)') and matches
      against `canonical_mwe` (never blindly against `mwe.expression`), so variable arguments
      like 'tomber' in 'vient de tomber' or 'années' in 'Ça faisait des années que' stay unmasked.
    - Uses tightest-cluster assignment bounded by `canonical_mwe` slot multiplicity so a standalone
      occurrence of the same word outside the MWE span (e.g., 'Je suis en train de prendre le train'
      or 'En fait, ce fait est important') remains unmasked and eligible for single-word scoring.
    """
    clean_canon = PAREN_SLOT_RE.sub(" ", (mwe.canonical_mwe or "").strip().lower())
    canon_words = MWE_WORD_RE.findall(clean_canon)
    if len(canon_words) < 2 or not tokens:
        return set()

    tok_lemmas = [_norm_lig((t.lemma or "").lower()) for t in tokens]
    tok_surfs = [
        {_norm_lig(p) for p in MWE_WORD_RE.findall((t.surface or "").lower())}
        for t in tokens
    ]
    slot_candidates: list[list[int]] = []
    for w in canon_words:
        w_norm = _norm_lig(w)
        verb_lem = lexique.resolve_verb_lemma(w) if lexique is not None else None
        verb_norm = _norm_lig(verb_lem) if verb_lem else None
        cands: list[int] = []
        for idx, tok in enumerate(tokens):
            if (
                tok_lemmas[idx] == w_norm
                or w_norm in tok_surfs[idx]
                or (
                    verb_norm is not None
                    and tok.pos in ("VERB", "AUX")
                    and tok_lemmas[idx] == verb_norm
                )
            ):
                cands.append(idx)
        if cands:
            slot_candidates.append(cands)

    if not slot_candidates:
        return set()

    covered: set[int] = set()
    max_repeat_span = len(canon_words) + 3

    for iteration in range(4):
        avail_slots = [
            [i for i in cands if i not in covered]
            for cands in slot_candidates
        ]
        avail_slots = [c for c in avail_slots if c]
        if not avail_slots:
            break

        # Prefer anchoring on content-POS matching slots so tight span centers on lexical core
        anchor_slot_idx = next(
            (
                s_i
                for s_i, cands in enumerate(avail_slots)
                if any(tokens[i].pos in CONTENT_TARGET_POS for i in cands)
            ),
            0,
        )

        best_chosen: list[int] | None = None
        best_key: tuple[int, int, int, int] | None = None
        for anchor in avail_slots[anchor_slot_idx]:
            chosen_map: dict[int, int] = {anchor_slot_idx: anchor}
            used: set[int] = {anchor}
            # Process slots with fewest candidates first for crisp greedy matching
            other_slots = sorted(
                (s_i for s_i in range(len(avail_slots)) if s_i != anchor_slot_idx),
                key=lambda s_i: (len(avail_slots[s_i]), abs(s_i - anchor_slot_idx)),
            )
            for s_i in other_slots:
                cands = [i for i in avail_slots[s_i] if i not in used]
                if not cands:
                    continue
                # Pick nearest token to anchor (preferring matching relative order on tie)
                expected_side = -1 if s_i < anchor_slot_idx else 1
                pick = min(
                    cands,
                    key=lambda i: (
                        abs(i - anchor),
                        0 if (i - anchor) * expected_side > 0 else 1,
                        i,
                    ),
                )
                chosen_map[s_i] = pick
                used.add(pick)

            chosen_indices = [chosen_map[s_i] for s_i in sorted(chosen_map)]
            matched_cnt = len(chosen_indices)
            content_cnt = sum(1 for i in chosen_indices if tokens[i].pos in CONTENT_TARGET_POS)
            span_w = max(chosen_indices) - min(chosen_indices) if chosen_indices else 0
            inversions = sum(
                1
                for a_i in range(len(chosen_indices))
                for b_i in range(a_i + 1, len(chosen_indices))
                if chosen_indices[a_i] > chosen_indices[b_i]
            )
            # Maximize matched slots & content slots, minimize span width & order inversions
            key = (-matched_cnt, -content_cnt, span_w, inversions)
            if best_key is None or key < best_key:
                best_key = key
                best_chosen = chosen_indices

        if not best_chosen:
            break
        span_w = max(best_chosen) - min(best_chosen)
        if iteration > 0 and (len(best_chosen) < 2 or span_w > max_repeat_span):
            break
        covered.update(best_chosen)

    return covered


def _extract_unknowns(
    tokens: list[TokenLemma],
    known_keys: set[tuple[str, str]],
    known_lemmas_any_pos: set[str],
    lexique: LexiqueIndex,
    *,
    masked_indices: set[int] | None = None,
) -> list[tuple[str, str, float]]:
    """Collect deduplicated unknown lexical content lemmas outside `masked_indices`."""
    masked = masked_indices or set()
    by_lemma: dict[str, tuple[str, str, float]] = {}
    for idx, tok in enumerate(tokens):
        if idx in masked:
            continue
        if tok.pos not in CONTENT_TARGET_POS:
            continue
        if tok.pos == "ADV" and tok.lemma in TRIVIAL_ADV_LEMMAS:
            continue
        key = (tok.lemma, tok.pos)
        if key in known_keys or tok.lemma in known_lemmas_any_pos:
            continue
        if lexique.is_uninflected_english_loan(tok.lemma, tok.surface):
            continue
        freq, _genre = lexique.lookup(tok.lemma, tok.pos)
        prev = by_lemma.get(tok.lemma)
        if prev is None or freq > prev[2]:
            by_lemma[tok.lemma] = (tok.lemma, tok.pos, freq)
    return list(by_lemma.values())


def _line_within_bounds(line: AlignedLine, cfg: PipelineConfig) -> bool:
    wc = _word_count(line.adjudicated_verbatim)
    if wc < cfg.nlp.min_words or wc > cfg.nlp.max_words:
        return False
    dur = round(line.end - line.start, 3)
    if dur < cfg.nlp.min_duration_sec or dur > cfg.nlp.max_duration_sec:
        return False
    return True


def _is_clean_single_speaker(line: AlignedLine) -> bool:
    txt = (line.adjudicated_verbatim or "").strip()
    if not txt:
        return False
    if MULTI_SPEAKER_DASH_RE.search(txt):
        return False
    # Exclude truncated mid-sentence fragments (ellipsis, dangling comma/dash, lowercase continuation, or missing terminal punctuation)
    if txt.endswith(("…", "...", ",", "-", "–")):
        return False
    if _is_likely_english_only(txt):
        return False
    if not VALID_UTTERANCE_START_RE.match(txt):
        return False
    if not VALID_UTTERANCE_END_RE.search(txt):
        return False
    return True


def score_and_select_candidates(
    episode_id: str,
    lines: list[AlignedLine],
    line_tokens: dict[str, list[TokenLemma]],
    known_keys: set[tuple[str, str]],
    known_lemmas_any_pos: set[str],
    lexique: LexiqueIndex,
    cfg: PipelineConfig,
    *,
    mwe_items: list[ExtractedMwe] | None = None,
    mode: Literal["bridge_a1_a2", "strict_i_plus_1"] | None = None,
    chunk_filter: int | None = None,
    existing_line_ids: set[str] | None = None,
    existing_card_ids: set[str] | None = None,
) -> CandidatesDocument:
    """
    Pure scoring & dual-mode selection engine (directly unit-testable without spaCy or LLM).
    Computes episode-wide ep_count and deduplicates to at most 1 card per target lemma per episode.
    """
    active_mode = mode or cfg.nlp.mode
    is_bridge = active_mode == "bridge_a1_a2"
    skip_lines = existing_line_ids or set()
    used_cids = set(existing_card_ids or set())

    # Episode-wide lemma recurrence count (on standard_written tokens)
    ep_counts: Counter[tuple[str, str]] = Counter()
    for tokens in line_tokens.values():
        seen_in_line = {(t.lemma, t.pos) for t in tokens}
        for key in seen_in_line:
            ep_counts[key] += 1

    mwe_by_line: dict[str, ExtractedMwe] = {m.line_id: m for m in (mwe_items or [])}
    mwe_ep_counts: Counter[str] = Counter(m.canonical_mwe.strip().lower() for m in (mwe_items or []))
    compiled_known_mwes = _compile_known_mwes(known_keys, lexique=lexique)

    raw_candidates: list[CardCandidate] = []
    guide_only: list[CardCandidate] = []
    card_seq = 0

    def _next_card_id(cidx: int) -> str:
        nonlocal card_seq
        while True:
            card_seq += 1
            cid = f"{episode_id}_c{cidx:02d}_{card_seq:04d}"
            if cid not in used_cids:
                used_cids.add(cid)
                return cid

    eligible_lines: list[AlignedLine] = [
        line
        for line in lines
        if (chunk_filter is None or line.chunk_idx == chunk_filter)
        and line.line_id not in skip_lines
        and _line_within_bounds(line, cfg)
        and _is_clean_single_speaker(line)
    ]

    # Pass 1 (Case A): Evaluate extracted MWEs / spoken survival chunks first so any MWE
    # selected in this episode is also masked during Pass 2 single-word scoring (preventing
    # same-episode fragment duplicates like 'bas' inside 'en bas de chez' or 'côté' inside
    # 'à côté de' when the MWE recurs on another line without a second MWE extraction).
    mwe_handled_lines: set[str] = set()
    episode_selected_mwes: set[tuple[str, str]] = set()
    extra_mwe_masks: dict[str, set[int]] = {}

    for line in eligible_lines:
        mwe = mwe_by_line.get(line.line_id)
        if mwe is None:
            continue
        tokens = line_tokens.get(line.line_id, [])
        has_reduction = line.diff_type in ("spoken_reduction", "idiom_swap") or bool(line.reduction_notes)
        masked_mwe_indices: set[int] = _strict_known_mwe_token_indices(tokens, compiled_known_mwes)

        canon_mwe = " ".join(mwe.canonical_mwe.strip().lower().split())
        mwe_key = (canon_mwe, "MWE")
        mwe_token_count = len(MWE_WORD_RE.findall(PAREN_SLOT_RE.sub(" ", canon_mwe)))
        if mwe_token_count < 2:
            continue
        covered_idx = _mwe_covered_token_indices(tokens, mwe, lexique=lexique)
        is_known_mwe = mwe_key in known_keys or canon_mwe in known_lemmas_any_pos
        if not is_known_mwe:
            non_mwe_unknowns = _extract_unknowns(
                tokens,
                known_keys,
                known_lemmas_any_pos,
                lexique,
                masked_indices=covered_idx | masked_mwe_indices,
            )
            max_extra = 1 if is_bridge else 0
            if len(non_mwe_unknowns) <= max_extra:
                mwe_count = max(1, mwe_ep_counts[canon_mwe])
                # Calibrated spoken-corpus proxy frequency so idioms compete fairly with top single words
                proxy_freq = 450.0 if mwe.is_spoken_chunk else 220.0
                score = compute_roi_score(
                    proxy_freq,
                    mwe_count,
                    has_spoken_reduction=has_reduction,
                    unknown_count=1 + len(non_mwe_unknowns),
                    is_mwe=True,
                    is_bridge_mode=is_bridge,
                )
                raw_candidates.append(
                    CardCandidate(
                        card_id=_next_card_id(line.chunk_idx),
                        line_id=line.line_id,
                        chunk_idx=line.chunk_idx,
                        start=line.start,
                        end=line.end,
                        speaker=line.speaker,
                        sentence_verbatim=line.adjudicated_verbatim,
                        sentence_standard=line.standard_written,
                        target_lemma=canon_mwe,
                        target_pos="MWE",
                        secondary_unknowns=[u[0] for u in non_mwe_unknowns],
                        unknown_count=1 + len(non_mwe_unknowns),
                        freqlemfilms2=proxy_freq,
                        ep_count=mwe_count,
                        roi_score=score,
                        is_mwe=True,
                        has_spoken_reduction=has_reduction,
                        reduction_notes=line.reduction_notes,
                        tier="card_candidate",
                    )
                )
                mwe_handled_lines.add(line.line_id)
                episode_selected_mwes.add(mwe_key)
        else:
            # Mask already-known MWE constituent tokens so single-word scoring does not
            # emit fallback cards from inside an already-known opaque MWE span, while
            # leaving unknown words (and standalone occurrences of the same word) outside
            # the span fully eligible.
            extra_mwe_masks[line.line_id] = covered_idx

    compiled_all_mwes = (
        _compile_known_mwes(known_keys | episode_selected_mwes, lexique=lexique)
        if episode_selected_mwes
        else compiled_known_mwes
    )

    # Pass 2 (Case B): Single-word i+1 / i+2 scoring on remaining eligible lines
    for line in eligible_lines:
        if line.line_id in mwe_handled_lines:
            continue

        tokens = line_tokens.get(line.line_id, [])
        has_reduction = line.diff_type in ("spoken_reduction", "idiom_swap") or bool(line.reduction_notes)
        masked_mwe_indices = _strict_known_mwe_token_indices(tokens, compiled_all_mwes)
        if line.line_id in extra_mwe_masks:
            masked_mwe_indices |= extra_mwe_masks[line.line_id]

        unknowns = _extract_unknowns(
            tokens, known_keys, known_lemmas_any_pos, lexique, masked_indices=masked_mwe_indices
        )

        if not unknowns:
            continue

        # Sort unknowns by frequency descending so the primary target in i+2 is the highest-ROI lemma
        unknowns.sort(key=lambda u: (-u[2], u[0]))
        primary_lemma, primary_pos, primary_freq = unknowns[0]
        ep_c = max(1, ep_counts[(primary_lemma, primary_pos)])

        if len(unknowns) == 1:
            min_freq = cfg.nlp.bridge_a1_a2.min_freqlemfilms2_for_i1 if is_bridge else cfg.nlp.strict_i_plus_1.min_freqlemfilms2
            score = compute_roi_score(
                primary_freq,
                ep_c,
                has_spoken_reduction=has_reduction,
                unknown_count=1,
                is_mwe=False,
                is_bridge_mode=is_bridge,
            )
            cand = CardCandidate(
                card_id=_next_card_id(line.chunk_idx),
                line_id=line.line_id,
                chunk_idx=line.chunk_idx,
                start=line.start,
                end=line.end,
                speaker=line.speaker,
                sentence_verbatim=line.adjudicated_verbatim,
                sentence_standard=line.standard_written,
                target_lemma=primary_lemma,
                target_pos=primary_pos,
                secondary_unknowns=[],
                unknown_count=1,
                freqlemfilms2=round(primary_freq, 3),
                ep_count=ep_c,
                roi_score=score,
                is_mwe=False,
                has_spoken_reduction=has_reduction,
                reduction_notes=line.reduction_notes,
                tier="card_candidate" if (primary_freq > 0.0 and (primary_freq >= min_freq or ep_c >= 2)) else "guide_only",
            )
            if cand.tier == "card_candidate":
                raw_candidates.append(cand)
            else:
                guide_only.append(cand)
        elif is_bridge and len(unknowns) <= cfg.nlp.bridge_a1_a2.max_unknown_lemmas:
            min_f2 = cfg.nlp.bridge_a1_a2.min_freqlemfilms2_for_i2
            all_high_roi = all(
                (u_freq > 0.0 and (u_freq >= min_f2 or ep_counts[(u_lem, u_pos)] >= 2))
                for u_lem, u_pos, u_freq in unknowns
            )
            if all_high_roi:
                score = compute_roi_score(
                    primary_freq,
                    ep_c,
                    has_spoken_reduction=has_reduction,
                    unknown_count=len(unknowns),
                    is_mwe=False,
                    is_bridge_mode=True,
                )
                raw_candidates.append(
                    CardCandidate(
                        card_id=_next_card_id(line.chunk_idx),
                        line_id=line.line_id,
                        chunk_idx=line.chunk_idx,
                        start=line.start,
                        end=line.end,
                        speaker=line.speaker,
                        sentence_verbatim=line.adjudicated_verbatim,
                        sentence_standard=line.standard_written,
                        target_lemma=primary_lemma,
                        target_pos=primary_pos,
                        secondary_unknowns=[u[0] for u in unknowns[1:]],
                        unknown_count=len(unknowns),
                        freqlemfilms2=round(primary_freq, 3),
                        ep_count=ep_c,
                        roi_score=score,
                        is_mwe=False,
                        has_spoken_reduction=has_reduction,
                        reduction_notes=line.reduction_notes,
                        tier="card_candidate",
                    )
                )

    # Deduplicate to at most 1 card per (target_lemma, target_pos) keeping highest ROI score
    best_by_target: dict[tuple[str, str], CardCandidate] = {}
    for cand in sorted(raw_candidates, key=lambda c: (-c.roi_score, c.start)):
        key = (cand.target_lemma, cand.target_pos)
        if key not in best_by_target:
            best_by_target[key] = cand

    # Enforce optional per-chunk cap (None / <=0 = unlimited, content-driven across the whole episode)
    cap = cfg.nlp.bridge_a1_a2.cards_per_chunk_cap if is_bridge else cfg.nlp.strict_i_plus_1.cards_per_chunk_cap
    by_chunk: dict[int, list[CardCandidate]] = {}
    for cand in best_by_target.values():
        by_chunk.setdefault(cand.chunk_idx, []).append(cand)

    final_candidates: list[CardCandidate] = []
    for cidx in sorted(by_chunk.keys()):
        chunk_pool = sorted(by_chunk[cidx], key=lambda c: (-c.roi_score, c.start))
        if cap is not None and cap > 0:
            chunk_pool = chunk_pool[:cap]
        chunk_pool.sort(key=lambda c: c.start)
        final_candidates.extend(chunk_pool)

    # Deduplicate guide_only items by target_lemma
    seen_go: set[str] = set()
    final_guide_only: list[CardCandidate] = []
    for g in guide_only:
        if g.target_lemma not in seen_go:
            seen_go.add(g.target_lemma)
            final_guide_only.append(g)

    return CandidatesDocument(
        episode_id=episode_id,
        mode=active_mode,
        candidates=final_candidates,
        guide_only=final_guide_only,
    )


def prepare_filter(
    episode_id: str,
    cfg: PipelineConfig,
    *,
    mode_override: Literal["bridge_a1_a2", "strict_i_plus_1"] | None = None,
    llm_backend_override: str | None = None,
) -> tuple[Path, Path | None]:
    """Run full-episode spaCy lemmatization and stage the Stage 3 MWE extraction task."""
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    aligned_path = work_dir / "aligned_lines.json"
    if not aligned_path.exists():
        raise FileNotFoundError(f"Stage 2 output missing: {aligned_path}. Run `prepare-diff` / `apply-diff` first.")

    aligned = AlignedEpisodeDocument.model_validate_json(aligned_path.read_text(encoding="utf-8"))
    mode = mode_override or cfg.nlp.mode

    db = LedgerDB(cfg.db_path)
    # Treat both 'known' and currently 'learning' (e.g. Class 1/2) lemmas as scaffolded so we avoid duplicates
    known_keys = db.get_known_set(include_learning=True)
    known_strings = db.get_known_lemma_strings(include_learning=True)
    existing_lines, _existing_cids = _load_existing_approved_refs(ep_dir)

    console.print(f"[cyan]Lemmatizing {len(aligned.lines)} lines with {cfg.nlp.spacy_model}...[/cyan]")
    lexique = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
    lemmatizer = FrenchLemmatizer(cfg.nlp.spacy_model, lexique=lexique)
    token_lists = lemmatizer.lemmatize_batch([ln.standard_written for ln in aligned.lines])

    analysis_payload: dict[str, list[dict[str, object]]] = {}
    mwe_items: list[MweTaskItem] = []

    for ln, toks in zip(aligned.lines, token_lists):
        analysis_payload[ln.line_id] = [
            {"surface": t.surface, "lemma": t.lemma, "pos": t.pos, "is_stop": t.is_stop}
            for t in toks
        ]
        if (
            not toks
            or ln.line_id in existing_lines
            or not _line_within_bounds(ln, cfg)
            or not _is_clean_single_speaker(ln)
        ):
            continue
        content_toks = [
            t
            for t in toks
            if t.pos in CONTENT_TARGET_POS
            and not (t.pos == "ADV" and t.lemma in TRIVIAL_ADV_LEMMAS)
            and not lexique.is_uninflected_english_loan(t.lemma, t.surface)
        ]
        unique_toks = {(t.lemma, t.pos) for t in content_toks}
        unknown_cnt = sum(
            1 for lem, pos in unique_toks if (lem, pos) not in known_keys and lem not in known_strings
        )
        known_ratio = round(1.0 - (unknown_cnt / max(1, len(unique_toks))), 3)
        max_mwe_unknowns = 1 if mode == "strict_i_plus_1" else 3
        if unknown_cnt == 0:
            mwe_items.append(
                MweTaskItem(
                    line_id=ln.line_id,
                    chunk_idx=ln.chunk_idx,
                    adjudicated_verbatim=ln.adjudicated_verbatim,
                    standard_written=ln.standard_written,
                    unknown_count=0,
                    known_ratio=known_ratio,
                )
            )
        elif unknown_cnt <= max_mwe_unknowns:
            mwe_items.append(
                MweTaskItem(
                    line_id=ln.line_id,
                    chunk_idx=ln.chunk_idx,
                    adjudicated_verbatim=ln.adjudicated_verbatim,
                    standard_written=ln.standard_written,
                    unknown_count=unknown_cnt,
                    known_ratio=known_ratio,
                )
            )

    analysis_path = work_dir / "nlp_analysis.json"
    analysis_path.write_text(json.dumps(analysis_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    tasks_dir = work_dir / "tasks"
    request_path = tasks_dir / "stage3_mwe_request.json"
    response_path = tasks_dir / "stage3_mwe_response.json"
    manifest_path = tasks_dir / "stage3_mwe_manifest.json"
    prompt_path = cfg.prompts_dir / "mwe_extractor.md"

    if not mwe_items:
        # Write empty valid response so apply_filter runs smoothly
        cleanup_stale_task_files(
            tasks_dir,
            ["stage3_mwe_manifest.json", "stage3_mwe_request.json", "stage3_mwe_shard*_request.json"],
        )
        empty_resp = MweTaskResponse(episode_id=episode_id, items=[])
        tasks_dir.mkdir(parents=True, exist_ok=True)
        response_path.write_text(empty_resp.model_dump_json(indent=2), encoding="utf-8")
        return analysis_path, None

    threshold = cfg.llm.mwe_shard_threshold
    if threshold is not None and threshold > 0 and len(mwe_items) > threshold:
        shards_data = split_balanced(mwe_items, threshold)
        shard_refs: list[TaskShardRef] = []
        keep_files: set[Path] = {manifest_path}
        all_auto = True
        for s_idx, shard_items in enumerate(shards_data, start=1):
            s_req = tasks_dir / f"stage3_mwe_shard{s_idx:02d}_request.json"
            s_resp = tasks_dir / f"stage3_mwe_shard{s_idx:02d}_response.json"
            keep_files.add(s_req)
            batch = MweTaskBatch(
                episode_id=episode_id,
                mode=mode,
                shard_idx=s_idx,
                total_shards=len(shards_data),
                prompt_file=str(prompt_path),
                expected_response_path=str(s_resp),
                items=shard_items,
            )
            auto_resp = dispatch_or_prepare_task(
                request_payload=batch,
                request_path=s_req,
                response_path=s_resp,
                prompt_path=prompt_path,
                response_model=MweTaskResponse,
                cfg=cfg,
                backend_override=llm_backend_override,
            )
            if auto_resp is None:
                all_auto = False
            shard_refs.append(
                TaskShardRef(
                    shard_idx=s_idx,
                    label=f"shard{s_idx:02d}",
                    item_count=len(shard_items),
                    prompt_file=str(prompt_path),
                    request_path=str(s_req),
                    response_path=str(s_resp),
                )
            )
        manifest = ShardedTaskManifest(
            stage="stage3_mwe",
            episode_id=episode_id,
            total_items=len(mwe_items),
            shard_threshold=threshold,
            expected_merged_response_path=str(response_path),
            shards=shard_refs,
        )
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        cleanup_stale_task_files(
            tasks_dir,
            ["stage3_mwe_request.json", "stage3_mwe_shard*_request.json"],
            keep=keep_files,
        )
        if all_auto:
            return analysis_path, None
        return analysis_path, manifest_path

    cleanup_stale_task_files(
        tasks_dir,
        ["stage3_mwe_manifest.json", "stage3_mwe_shard*_request.json"],
    )
    batch = MweTaskBatch(
        episode_id=episode_id,
        mode=mode,
        prompt_file=str(prompt_path),
        expected_response_path=str(response_path),
        items=mwe_items,
    )
    auto_resp = dispatch_or_prepare_task(
        request_payload=batch,
        request_path=request_path,
        response_path=response_path,
        prompt_path=prompt_path,
        response_model=MweTaskResponse,
        cfg=cfg,
        backend_override=llm_backend_override,
    )
    if auto_resp is not None:
        return analysis_path, None
    return analysis_path, request_path


def _load_existing_approved_refs(ep_dir: Path) -> tuple[set[str], set[str]]:
    """Collect line_ids and card_ids already turned into approved cards for this episode."""
    curation_dir = ep_dir / "curation"
    if not curation_dir.exists():
        return set(), set()
    line_ids: set[str] = set()
    card_ids: set[str] = set()
    for p in sorted(curation_dir.glob("approved_cards_*.json")):
        try:
            doc = ApprovedCardsDocument.model_validate_json(p.read_text(encoding="utf-8"))
            for c in doc.cards:
                if c.line_id:
                    line_ids.add(c.line_id)
                if c.card_id:
                    card_ids.add(c.card_id)
        except ValueError as exc:
            raise DataSafetyError(f"Cannot read {p}; fix or restore it before re-filtering: {exc}") from exc
    return line_ids, card_ids


def apply_filter(
    episode_id: str,
    cfg: PipelineConfig,
    *,
    chunk_idx: int | None = None,
    mode_override: Literal["bridge_a1_a2", "strict_i_plus_1"] | None = None,
    ignore_existing_cards: bool = False,
) -> CandidatesDocument:
    """Merge validated MWEs, score candidates across the episode, and write work/candidates.json."""
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    aligned = AlignedEpisodeDocument.model_validate_json(
        (work_dir / "aligned_lines.json").read_text(encoding="utf-8")
    )
    analysis_raw = json.loads((work_dir / "nlp_analysis.json").read_text(encoding="utf-8"))
    line_tokens = {
        lid: [TokenLemma(**t) for t in toks] for lid, toks in analysis_raw.items()
    }

    tasks_dir = work_dir / "tasks"
    manifest_path = tasks_dir / "stage3_mwe_manifest.json"
    response_path = tasks_dir / "stage3_mwe_response.json"
    mwe_items: list[ExtractedMwe] = []
    if manifest_path.exists():
        manifest = ShardedTaskManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        seen_line_ids: set[str] = set()
        for shard in manifest.shards:
            s_req = MweTaskBatch.model_validate_json(Path(shard.request_path).read_text(encoding="utf-8"))
            s_resp = load_validated_response(Path(shard.response_path), MweTaskResponse)
            allowed_ids = {item.line_id for item in s_req.items}
            invalid = sorted({item.line_id for item in s_resp.items} - allowed_ids)
            if invalid:
                raise ValueError(
                    f"{Path(shard.response_path).name} contains unknown line_id(s): {invalid[:5]}"
                )
            for item in s_resp.items:
                if item.line_id not in seen_line_ids:
                    seen_line_ids.add(item.line_id)
                    mwe_items.append(item)
        response_path.write_text(
            MweTaskResponse(episode_id=episode_id, items=mwe_items).model_dump_json(indent=2),
            encoding="utf-8",
        )
    elif response_path.exists():
        mwe_resp = load_validated_response(response_path, MweTaskResponse)
        mwe_items = mwe_resp.items

    db = LedgerDB(cfg.db_path)
    known_keys = db.get_known_set(include_learning=True)
    known_strings = db.get_known_lemma_strings(include_learning=True)
    lexique = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
    existing_lines, existing_cids = (set(), set()) if ignore_existing_cards else _load_existing_approved_refs(ep_dir)
    if not ignore_existing_cards:
        # Never hand a card_id that already lives in Anki to a different card.
        existing_cids = existing_cids | db.get_synced_card_ids(episode_id)

    doc = score_and_select_candidates(
        episode_id=episode_id,
        lines=aligned.lines,
        line_tokens=line_tokens,
        known_keys=known_keys,
        known_lemmas_any_pos=known_strings,
        lexique=lexique,
        cfg=cfg,
        mwe_items=mwe_items,
        mode=mode_override,
        chunk_filter=chunk_idx,
        existing_line_ids=existing_lines,
        existing_card_ids=existing_cids,
    )
    out_path = work_dir / "candidates.json"
    out_path.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
    db.update_episode_status(episode_id, "filtered")
    return doc
