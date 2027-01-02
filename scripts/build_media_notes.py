#!/usr/bin/env python3
"""
Builds copyright-safe public Media Immersion study workbooks under `media-notes/<slug>/`:
1. Native Metropolitan France neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural (+0%) and Slow (0.75x / -25%) speeds using edge-tts.
   Enforces exact-text audio bindings via resolve_exact_clip() and applies centralized
   French liaison & spoken contraction TTS overrides.
2. Structured JavaScript dataset (`media-notes/<slug>/data.js`) + thin `index.html`
   shell referencing shared `media-notes/assets/{styles.css,app.js}`.
3. Rebuilds `media-notes/catalog.js` so root `index.html` renders all guides dynamically
   with zero manual HTML/JS edits per episode or movie.

Usage:
  uv run --directory media-track python ../scripts/build_media_notes.py lupin-s01e01
  uv run --directory media-track python ../scripts/build_media_notes.py lupin-s01e02 --verify-only
  uv run --directory media-track python ../scripts/build_media_notes.py --catalog-only
  python3 scripts/build_media_notes.py --all --no-tts      # rebuild data.js/index.html, audio untouched
  python3 scripts/build_media_notes.py --all --verify-only --episodes-dir /path/to/episodes

Authoring guidelines for `scripts/media_<slug>_data.py`:
- Vocab: 60 items is a ceiling, not a target. Prefer fewer, high-value expressions.
  Verification prints non-blocking advisories for oversized guides, rare words
  (Lexique < 2 per million) and near-duplicates of terms in earlier guides.
- Levels: vocab and grammar items get an approximate CEFR-style `level`
  ("A2", "B1" or "B2+"). Vocab levels come from Lexique frequency and are stored in
  `scripts/media_levels.json` (refresh with `python3 scripts/media_notes_quality.py`).
  Set `"level"` on a vocab item or grammar pattern to override the stored value.
- `standard`: write it as the same sentence with spoken reductions restored
  (ne-drop, t'as, y'a, elisions). The UI shows it only when such a reduction is
  detected (`show_standard` in data.js); set `"show_standard"` on an item to override.
  `has_reduction` still means spoken != standard.
- Ear drills: options are shuffled at render time. Keep all options similar in length
  and plausibility, put explanations in `explain`, and don't quote the audio in
  `question`. Verification fails when correct answers are systematically the longest.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import importlib
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    import edge_tts
except ImportError:  # only needed to synthesize audio
    edge_tts = None

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from tutoring_common import (
    audio_spec_hash,
    reconcile_audio_manifest,
    write_audio_manifest,
)
import media_notes_quality as quality

VOICES = {
    "F": "fr-FR-DeniseNeural",
    "M": "fr-FR-HenriNeural",
}
SLOW_RATE = "-25%"

WORD_RE = re.compile(r"[a-zà-öø-ÿœæ]+", flags=re.IGNORECASE)
NEG_NE_PLUS_STD_RE = re.compile(
    r"\b(?:ne\s+|n['’])(?:(?!\bpas\b|[,;.!?]).){0,60}\bplus\b",
    flags=re.IGNORECASE,
)
SPOKEN_NE_RE = re.compile(r"\b(?:ne\s+|n['’])", flags=re.IGNORECASE)
SPOKEN_NEG_PLUS_CONS_RE = re.compile(
    r"(?<!\bnon\s)\bplus\b(?=$|[\s,;:.!?»”\"'\)\]-]+(?:[bcdfghjklmnpqrstvwxzç]|$))",
    flags=re.IGNORECASE,
)
IMPERATIVE_ES_EN_RE = re.compile(
    r"\b[a-zà-öø-ÿœæ]+es-en\b",
    flags=re.IGNORECASE,
)

TTS_LIAISON_PATCHES = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
    (" → ", " ... "),
    (" -> ", " ... "),
]

# Spoken tu-elision regex patches so fr-FR-*Neural never spells out 'T';
# negative lookbehind preserves standard reflexive 'tu t'es' (e.g. "Tu t'es surpassé").
TTS_CONTRACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bT['’]as\b"), "Ta"),
    (re.compile(r"\bt['’]as\b"), "ta"),
    (re.compile(r"(?<!\b[Tt]u\s)\bT['’]es\b"), "Té"),
    (re.compile(r"(?<!\b[Tt]u\s)\bt['’]es\b"), "té"),
    (re.compile(r"\bT['’]auras\b"), "Toras"),
    (re.compile(r"\bt['’]auras\b"), "toras"),
]


def prepare_tts_text(text: str) -> str:
    out = (text or "").strip()
    for src, dst in TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    for pat, dst in TTS_CONTRACTION_PATTERNS:
        out = pat.sub(dst, out)
    return out


def render_shell_html(meta: dict) -> str:
    short_title = html.escape(meta.get("short_title") or meta.get("slug") or "Media Immersion")
    eyebrow = html.escape(meta.get("eyebrow") or "Media Immersion")
    desc = html.escape(meta.get("lead") or "Original French Media Immersion study notes with neural audio.")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{short_title} — French Media Immersion Study Notes</title>
  <meta name="description" content="{desc}" />
  <link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🎬</text></svg>" />
  <link rel="stylesheet" href="../assets/styles.css" />
</head>
<body>
  <div class="tricolor-bar"></div>

  <div class="mobile-bar">
    <button id="btnMobileMenu" class="btn" type="button">☰ Chapters</button>
    <strong id="mobileTitle" style="font-family:var(--font-display); font-size:15px;">{short_title}</strong>
    <button id="btnMobileTheme" class="btn" type="button">🌙</button>
  </div>
  <div id="sidebarBackdrop" class="sidebar-backdrop"></div>

  <div class="shell">
    <aside id="sidebar" class="sidebar" aria-label="Immersion Notes Navigation">
      <div class="sb-brand">
        <a class="sb-back-link" href="../../index.html">← All Sessions &amp; Immersion</a>
        <div class="sb-eyebrow" id="sbEyebrow">{eyebrow}</div>
        <h1 class="sb-title" id="sbTitle">{short_title}</h1>
        <div class="sb-progress-wrap">
          <div class="sb-progress-meta">
            <span>Notes Progress</span>
            <span id="sbProgressText">0 / 4 chapters</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" id="sbProgressBar" style="width:0%"></div>
          </div>
        </div>
      </div>

      <div class="sb-group-label">Start Here</div>
      <nav class="sb-nav">
        <button class="sb-link active" data-view="brief" type="button">
          <span class="sb-num">★</span>
          <span class="sb-label">Brief &amp; Act Map</span>
        </button>
      </nav>

      <div class="sb-group-label" style="margin-top:8px;">Guided Path (In Order)</div>
      <nav class="sb-nav">
        <button class="sb-link" data-view="vocab" type="button">
          <span class="sb-num">1</span>
          <span class="sb-label" id="navVocabLabel">New Words &amp; Expressions</span>
        </button>
        <button class="sb-link" data-view="grammar" type="button">
          <span class="sb-num">2</span>
          <span class="sb-label" id="navGrammarLabel">Spoken Grammar &amp; Reductions</span>
        </button>
        <button class="sb-link" data-view="culture" type="button">
          <span class="sb-num">3</span>
          <span class="sb-label" id="navCultureLabel">Slang, Idioms &amp; Culture</span>
        </button>
        <button class="sb-link" data-view="drills" type="button">
          <span class="sb-num">4</span>
          <span class="sb-label">Ear Trainer &amp; Reflex Drills</span>
        </button>
      </nav>

      <div class="sb-group-label" style="margin-top:8px;">Reference</div>
      <nav class="sb-nav">
        <button class="sb-link" data-view="index" type="button">
          <span class="sb-num">⌕</span>
          <span class="sb-label">All Expressions &amp; Sentences</span>
        </button>
      </nav>

      <div class="sb-footer">
        <button id="btnSpeedToggle" class="sb-util-btn" type="button" title="Toggle default click speed">🔊 1.0×</button>
        <button id="btnThemeToggle" class="sb-util-btn" type="button">🌙 Dark</button>
      </div>
      <div class="sb-ext-links">
        <a href="../../sessions/class-02/workbook/index.html">Class 2</a>
        <span>·</span>
        <a href="https://powerpig99.github.io/finnish-learning/" target="_blank" rel="noopener noreferrer">🇫🇮 Finnish</a>
        <span>·</span>
        <a href="https://powerpig99.github.io/not-a-toe/" target="_blank" rel="noopener noreferrer">🌌 Not a ToE</a>
      </div>
    </aside>

    <main class="content-area">
      <div id="stageRoot" class="chapter"></div>
    </main>
  </div>

  <script src="data.js"></script>
  <script src="../assets/app.js"></script>
</body>
</html>
"""


def build_audio_and_payload(mod) -> tuple[list[tuple[str, str, str, str]], dict]:
    jobs: list[tuple[str, str, str, str]] = []
    job_spec: dict[str, tuple[str, str, str]] = {}
    exact_by_text: dict[tuple[str, str], tuple[str, str]] = {}

    def add_job(filename: str, text: str, voice_code: str, rate: str) -> None:
        spec = (text, voice_code, rate)
        if filename in job_spec:
            assert job_spec[filename] == spec, f"Conflicting TTS job for {filename}: {job_spec[filename]} vs {spec}"
            return
        job_spec[filename] = spec
        jobs.append((filename, text, voice_code, rate))

    def resolve_exact_clip(
        display_text: str,
        voice_code: str,
        stem: str,
        tts_override: str | None = None,
    ) -> tuple[str, str]:
        clean = display_text.strip()
        spoken = prepare_tts_text(tts_override or clean)
        key = (spoken, voice_code)
        if key in exact_by_text:
            return exact_by_text[key]
        norm_fn = f"{stem}.mp3"
        slow_fn = f"{stem}_slow.mp3"
        add_job(norm_fn, spoken, voice_code, "+0%")
        add_job(slow_fn, spoken, voice_code, SLOW_RATE)
        exact_by_text[key] = (norm_fn, slow_fn)
        return norm_fn, slow_fn

    slug = mod.META.get("slug", "")
    vocab_out = []
    index_rows = []
    for item in mod.VOCAB_ITEMS:
        norm_fn, slow_fn = resolve_exact_clip(
            item["spoken"], item["voice"], item["id"], item.get("tts_spoken")
        )
        rec = dict(item)
        rec["show_standard"] = quality.show_standard(item)
        level = quality.resolve_vocab(slug, item).get("level")
        if level:
            rec["level"] = level
        rec["audio"] = f"audio/{norm_fn}"
        rec["slow_audio"] = f"audio/{slow_fn}"
        rec.pop("tts_spoken", None)
        vocab_out.append(rec)
        index_rows.append(
            {
                "id": item["id"],
                "act": item.get("act", 0),
                "group": "vocab",
                "group_label": "New Words & Expressions",
                "term": item["term"],
                "register": item["register"],
                "french": item["spoken"],
                "standard": item["standard"] if item["standard"] != item["spoken"] else "",
                "show_standard": rec["show_standard"],
                **({"level": level} if level else {}),
                "english": item["english"],
                "ipa_cue": item["ipa_cue"],
                "audio": rec["audio"],
                "slow_audio": rec["slow_audio"],
            }
        )

    grammar_out = []
    for g_idx, grp in enumerate(mod.GRAMMAR_PATTERNS):
        g_rec = dict(grp)
        g_rec["level"] = quality.resolve_grammar(slug, grp, g_idx)
        ex_list = []
        for ex in grp["examples"]:
            norm_fn, slow_fn = resolve_exact_clip(
                ex["spoken"], ex["voice"], ex["id"], ex.get("tts_spoken")
            )
            e_rec = dict(ex)
            e_rec["show_standard"] = quality.show_standard(ex)
            e_rec["audio"] = f"audio/{norm_fn}"
            e_rec["slow_audio"] = f"audio/{slow_fn}"
            e_rec.pop("tts_spoken", None)
            ex_list.append(e_rec)
            index_rows.append(
                {
                    "id": ex["id"],
                    "group": "grammar",
                    "group_label": "Grammar Patterns",
                    "term": grp["title"],
                    "register": ex.get("note", "Spoken Pattern"),
                    "french": ex["spoken"],
                    "standard": ex["standard"] if ex["standard"] != ex["spoken"] else "",
                    "show_standard": e_rec["show_standard"],
                    "level": g_rec["level"],
                    "english": ex["english"],
                    "ipa_cue": ex.get("note", ""),
                    "audio": e_rec["audio"],
                    "slow_audio": e_rec["slow_audio"],
                }
            )
        g_rec["examples"] = ex_list
        grammar_out.append(g_rec)

    cultural_out = []
    for item in mod.CULTURAL_NOTES:
        norm_fn, slow_fn = resolve_exact_clip(
            item["french"], item["voice"], item["id"], item.get("tts_french")
        )
        rec = dict(item)
        rec["audio"] = f"audio/{norm_fn}"
        rec["slow_audio"] = f"audio/{slow_fn}"
        rec.pop("tts_french", None)
        cultural_out.append(rec)
        index_rows.append(
            {
                "id": item["id"],
                "act": item.get("act", 0),
                "group": "culture",
                "group_label": "Slang & Culture",
                "term": item["term"],
                "register": item["register"],
                "french": item["french"],
                "standard": "",
                "english": item["english"],
                "ipa_cue": item["ipa_cue"],
                "audio": rec["audio"],
                "slow_audio": rec["slow_audio"],
            }
        )

    ear_out = []
    for item in mod.EAR_DRILLS:
        norm_fn, slow_fn = resolve_exact_clip(
            item["spoken"], item["voice"], item["id"], item.get("tts_spoken")
        )
        rec = dict(item)
        rec["show_standard"] = quality.show_standard(item)
        rec["audio"] = f"audio/{norm_fn}"
        rec["slow_audio"] = f"audio/{slow_fn}"
        rec.pop("tts_spoken", None)
        ear_out.append(rec)

    sit_out = []
    for item in mod.SITUATIONAL_DRILLS:
        norm_fn, slow_fn = resolve_exact_clip(
            item["model_spoken"], item["voice"], item["id"], item.get("tts_spoken")
        )
        rec = dict(item)
        rec["show_standard"] = quality.show_standard(item, "model_spoken", "model_standard")
        rec["audio"] = f"audio/{norm_fn}"
        rec["slow_audio"] = f"audio/{slow_fn}"
        rec.pop("tts_spoken", None)
        sit_out.append(rec)

    payload = {
        "meta": dict(mod.META, audio_clip_count=len(jobs), index_count=len(index_rows)),
        "acts": list(getattr(mod, "ACTS", [])),
        "vocab": vocab_out,
        "grammar": grammar_out,
        "cultural": cultural_out,
        "ear_drills": ear_out,
        "situational_drills": sit_out,
        "reference_index": index_rows,
    }
    return jobs, payload


def stale_audio_clips(jobs: list[tuple[str, str, str, str]], audio_dir: Path, manifest_path: Path) -> list[str]:
    """Clips that are missing or whose manifest hash no longer matches the text. Read-only."""
    prev = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    stale = []
    for fn, txt, vc, rt in jobs:
        spec = audio_spec_hash(prepare_tts_text(txt), VOICES[vc], rt)
        entry = prev.get(fn)
        if isinstance(entry, dict):
            entry = audio_spec_hash(entry["tts_input"], entry["voice"], entry["rate"])
        out = audio_dir / fn
        if entry != spec or not out.exists() or out.stat().st_size <= 1000:
            stale.append(fn)
    return stale + sorted(set(prev) - {fn for fn, *_ in jobs})


async def synthesize_all(
    jobs: list[tuple[str, str, str, str]],
    audio_dir: Path,
    manifest_path: Path | None = None,
) -> tuple[int, int]:
    if edge_tts is None:
        raise SystemExit("edge_tts is not installed; run via `uv run --directory media-track` or pass --no-tts.")
    audio_dir.mkdir(parents=True, exist_ok=True)
    jobs_specs = {
        fn: audio_spec_hash(prepare_tts_text(txt), VOICES[vc], rt)
        for fn, txt, vc, rt in jobs
    }
    reconcile_audio_manifest(jobs_specs, audio_dir, manifest_path)

    sem = asyncio.Semaphore(4)
    total = len(jobs)
    generated = 0
    reused = 0
    fallbacks = 0
    done = 0
    t0 = time.time()
    failed: list[tuple[str, str, str, str]] = []

    async def _try_save(
        filename: str,
        text: str,
        voice_code: str,
        rate: str,
        *,
        attempts: int,
        base_delay: float,
        timeout_sec: float,
    ) -> bool:
        nonlocal generated, reused, fallbacks, done
        out = audio_dir / filename
        if out.exists() and out.stat().st_size > 1000:
            reused += 1
            done += 1
            return True
        voice = VOICES[voice_code]
        spoken = prepare_tts_text(text)
        tmp = out.with_suffix(".mp3.tmp")
        for attempt in range(attempts):
            used_fallback = bool(attempt >= attempts - 1 and VOICES["F"] != voice)
            active_voice = VOICES["F"] if used_fallback else voice
            try:
                comm = edge_tts.Communicate(
                    text=spoken, voice=active_voice, rate=rate, max_retries=0
                )
                await asyncio.wait_for(comm.save(str(tmp)), timeout=timeout_sec)
                if tmp.exists() and tmp.stat().st_size > 500:
                    tmp.replace(out)
                    generated += 1
                    if used_fallback:
                        fallbacks += 1
                    done += 1
                    if done % 20 == 0 or done == total:
                        fb_note = f" fallback_f={fallbacks}" if fallbacks else ""
                        print(
                            f"  [audio {done}/{total}] generated={generated} reused={reused}{fb_note} ({time.time() - t0:.1f}s)",
                            flush=True,
                        )
                    await asyncio.sleep(0.1)
                    return True
            except Exception:
                tmp.unlink(missing_ok=True)
                if attempt < attempts - 1:
                    await asyncio.sleep(base_delay * (attempt + 1))
        return False

    async def _one(filename: str, text: str, voice_code: str, rate: str) -> None:
        out = audio_dir / filename
        if out.exists() and out.stat().st_size > 1000:
            await _try_save(filename, text, voice_code, rate, attempts=1, base_delay=0.0, timeout_sec=10.0)
            return
        async with sem:
            ok = await _try_save(
                filename, text, voice_code, rate, attempts=3, base_delay=0.5, timeout_sec=10.0
            )
            if not ok:
                failed.append((filename, text, voice_code, rate))

    await asyncio.gather(*(_one(f, t, v, r) for f, t, v, r in jobs))

    if failed:
        print(
            f"  [audio retry] {len(failed)} clip(s) hit transient TTS throttle; cooling down 3s then retrying sequentially...",
            flush=True,
        )
        await asyncio.sleep(3.0)
        still_failed: list[str] = []
        for filename, text, voice_code, rate in failed:
            ok = await _try_save(
                filename, text, voice_code, rate, attempts=4, base_delay=1.5, timeout_sec=12.0
            )
            if not ok:
                still_failed.append(filename)
        if still_failed:
            raise RuntimeError(
                f"Edge TTS synthesis failed after sequential retry for {len(still_failed)} clip(s): {still_failed[:10]}"
            )

    if manifest_path:
        write_audio_manifest(jobs_specs, manifest_path)
    return generated, reused


def _norm_words(text: str) -> list[str]:
    return [w.lower() for w in WORD_RE.findall(text or "")]


def _ngrams(words: list[str], n: int = 4) -> set[tuple[str, ...]]:
    if len(words) < n:
        return set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def verify_media_notes_module(
    mod,
    slug: str,
    *,
    check_copyright: bool = True,
    extra_excluded_names: set[str] | None = None,
    episodes_dir: Path | None = None,
    require_transcript: bool = False,
) -> dict[str, int]:
    """
    Validate module schema completeness, `has_reduction` consistency, and full-field
    copyright safety (0 exact overlaps on study sentences, 0 4-gram overlaps & 0 excluded
    character names across all prose/metadata fields) BEFORE running Edge TTS.
    """
    errors: list[str] = []
    meta = getattr(mod, "META", None) or {}
    for req_key in (
        "slug",
        "order",
        "storage_key",
        "short_title",
        "card_title",
        "card_summary",
        "title",
        "lead",
        "context_summary",
        "total_chapters",
    ):
        if not meta.get(req_key):
            errors.append(f"META missing required field: {req_key}")
    if meta.get("slug") != slug:
        errors.append(f"META['slug']={meta.get('slug')!r} does not match requested slug {slug!r}")
    if meta.get("total_chapters") != 4:
        errors.append(
            f"META['total_chapters']={meta.get('total_chapters')!r} must be 4 (matching render_shell_html)"
        )

    seen_ids: set[str] = set()
    study_sentences: list[tuple[str, str]] = []

    def _check_item(item: dict, section: str, text_fields: tuple[str, ...]) -> None:
        item_id = (item.get("id") or "").strip()
        if not item_id:
            errors.append(f"{section}: item missing 'id'")
        elif item_id in seen_ids:
            errors.append(f"{section}: duplicate id {item_id!r}")
        else:
            seen_ids.add(item_id)
        voice = item.get("voice")
        if voice not in VOICES:
            errors.append(f"{section} {item_id}: invalid voice {voice!r}")
        for fld in text_fields:
            val = (item.get(fld) or "").strip()
            if not val:
                errors.append(f"{section} {item_id}: empty field {fld!r}")
            else:
                study_sentences.append((f"{item_id}:{fld}", val))

    acts = getattr(mod, "ACTS", [])
    vocab = getattr(mod, "VOCAB_ITEMS", [])
    grammar = getattr(mod, "GRAMMAR_PATTERNS", [])
    cultural = getattr(mod, "CULTURAL_NOTES", [])
    ear = getattr(mod, "EAR_DRILLS", [])
    sit = getattr(mod, "SITUATIONAL_DRILLS", [])

    if not acts:
        errors.append("ACTS is empty")
    if not vocab:
        errors.append("VOCAB_ITEMS is empty")
    if not grammar:
        errors.append("GRAMMAR_PATTERNS is empty")
    if not cultural:
        errors.append("CULTURAL_NOTES is empty")
    if not ear:
        errors.append("EAR_DRILLS is empty")
    if not sit:
        errors.append("SITUATIONAL_DRILLS is empty")

    tts_advisories: list[str] = []

    def _check_tts_advisories(
        item_id: str, spoken: str, standard: str, tts_override: str | None
    ) -> None:
        if (tts_override or "").strip():
            return
        if (
            NEG_NE_PLUS_STD_RE.search(standard or "")
            and not SPOKEN_NE_RE.search(spoken or "")
            and SPOKEN_NEG_PLUS_CONS_RE.search(spoken or "")
        ):
            tts_advisories.append(
                f"{item_id}: ne-dropped negative 'plus' before consonant/pause without tts_spoken "
                f"(verify fr-FR-*Neural pronounces /ply/ not /plys/): {spoken!r}"
            )
        es_en = IMPERATIVE_ES_EN_RE.search(spoken or "")
        if es_en:
            tts_advisories.append(
                f"{item_id}: imperative '{es_en.group(0)}' without tts_spoken/tts_french "
                f"(fr-FR-*Neural drops /z/ liaison; patch e.g. '<stem> zan' & listen-verify): {spoken!r}"
            )

    for it in vocab:
        _check_item(it, "VOCAB_ITEMS", ("spoken", "standard"))
        _check_tts_advisories(it.get("id", ""), it.get("spoken", ""), it.get("standard", ""), it.get("tts_spoken"))
        for fld in ("term", "pos", "register", "meaning", "usage", "english", "ipa_cue"):
            if not str(it.get(fld) or "").strip():
                errors.append(f"VOCAB_ITEMS {it.get('id')}: empty field {fld!r}")
        if "level" in it and it["level"] not in quality.LEVELS:
            errors.append(f"VOCAB_ITEMS {it.get('id')}: level must be one of {quality.LEVELS}")
        if "has_reduction" in it:
            actual_diff = (it.get("spoken") or "").strip() != (it.get("standard") or "").strip()
            if bool(it["has_reduction"]) != actual_diff:
                errors.append(
                    f"VOCAB_ITEMS {it.get('id')}: has_reduction={it['has_reduction']!r} "
                    f"mismatches spoken!=standard ({actual_diff})"
                )
    for grp in grammar:
        if "level" in grp and grp["level"] not in quality.LEVELS:
            errors.append(f"GRAMMAR_PATTERNS {grp.get('id')}: level must be one of {quality.LEVELS}")
        for ex in grp.get("examples") or []:
            _check_item(ex, "GRAMMAR_PATTERNS", ("spoken", "standard"))
            _check_tts_advisories(ex.get("id", ""), ex.get("spoken", ""), ex.get("standard", ""), ex.get("tts_spoken"))
            if not str(ex.get("english") or "").strip():
                errors.append(f"GRAMMAR_PATTERNS {ex.get('id')}: empty field 'english'")
    for it in cultural:
        _check_item(it, "CULTURAL_NOTES", ("french",))
        _check_tts_advisories(it.get("id", ""), it.get("french", ""), it.get("french", ""), it.get("tts_french"))
        for fld in ("term", "register", "explanation", "english", "ipa_cue"):
            if not str(it.get(fld) or "").strip():
                errors.append(f"CULTURAL_NOTES {it.get('id')}: empty field {fld!r}")
    for it in ear:
        _check_item(it, "EAR_DRILLS", ("spoken", "standard"))
        _check_tts_advisories(it.get("id", ""), it.get("spoken", ""), it.get("standard", ""), it.get("tts_spoken"))
        for fld in ("question", "english", "explain"):
            if not str(it.get(fld) or "").strip():
                errors.append(f"EAR_DRILLS {it.get('id')}: empty field {fld!r}")
        opts = it.get("options") or []
        corr = it.get("correct")
        if not isinstance(opts, list) or len(opts) < 2 or not isinstance(corr, int) or not (0 <= corr < len(opts)):
            errors.append(f"EAR_DRILLS {it.get('id')}: invalid options/correct")
        elif len({str(o).strip().lower() for o in opts}) != len(opts):
            errors.append(f"EAR_DRILLS {it.get('id')}: duplicate options")
    errors.extend(quality.check_option_balance(ear))
    for it in sit:
        _check_item(it, "SITUATIONAL_DRILLS", ("model_spoken", "model_standard"))
        _check_tts_advisories(
            it.get("id", ""), it.get("model_spoken", ""), it.get("model_standard", ""), it.get("tts_spoken")
        )
        for fld in ("prompt", "hint", "english"):
            if not str(it.get(fld) or "").strip():
                errors.append(f"SITUATIONAL_DRILLS {it.get('id')}: empty field {fld!r}")

    def _iter_all_strings(obj, path: str = ""):
        if isinstance(obj, str):
            yield path, obj
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("excluded_names", "storage_key", "slug"):
                    continue
                yield from _iter_all_strings(v, f"{path}.{k}" if path else str(k))
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                yield from _iter_all_strings(v, f"{path}[{idx}]")

    all_fields: list[tuple[str, str]] = []
    for sec_name, sec_val in (
        ("META", meta),
        ("ACTS", acts),
        ("VOCAB_ITEMS", vocab),
        ("GRAMMAR_PATTERNS", grammar),
        ("CULTURAL_NOTES", cultural),
        ("EAR_DRILLS", ear),
        ("SITUATIONAL_DRILLS", sit),
    ):
        all_fields.extend(_iter_all_strings(sec_val, sec_name))

    exact_hits = 0
    ngram_hits = 0
    char_hits = 0
    transcript_lines = 0

    if check_copyright and not meta.get("own_authored"):
        excluded_names: set[str] = set()
        for extra in meta.get("excluded_names") or []:
            excluded_names.add(str(extra).strip().lower())
        if extra_excluded_names:
            excluded_names |= {n.strip().lower() for n in extra_excluded_names if n.strip()}

        ep_id = slug.replace("-", "_")
        base = Path(episodes_dir or os.environ.get("MEDIA_NOTES_EPISODES_DIR") or ROOT / "media-track" / "episodes")
        aligned_path = base / ep_id / "work" / "aligned_lines.json"
        ep_sents: set[str] = set()
        ep_4grams: set[tuple[str, ...]] = set()
        if aligned_path.exists():
            aligned = json.loads(aligned_path.read_text(encoding="utf-8"))
            transcript_lines = len(aligned.get("lines") or [])
            for ln in aligned.get("lines") or []:
                for fld in ("adjudicated_verbatim", "standard_written", "srt_text", "asr_text"):
                    words = _norm_words(ln.get(fld, ""))
                    if words:
                        ep_sents.add(" ".join(words))
                        ep_4grams |= _ngrams(words, 4)

        if require_transcript and not ep_sents:
            errors.append(f"COPYRIGHT check impossible: no transcript lines at {aligned_path}")

        for label, sent in study_sentences:
            words = _norm_words(sent)
            joined = " ".join(words)
            if ep_sents and joined in ep_sents:
                exact_hits += 1
                errors.append(f"COPYRIGHT exact overlap in {label}: {sent!r}")

        for label, val in all_fields:
            words = _norm_words(val)
            if ep_4grams:
                ov = _ngrams(words, 4) & ep_4grams
                if ov:
                    ngram_hits += 1
                    sample = " ".join(sorted(ov)[0])
                    errors.append(f"COPYRIGHT 4-gram overlap ({sample!r}) in {label}: {val!r}")
            name_ov = set(words) & excluded_names
            if name_ov:
                char_hits += 1
                errors.append(f"COPYRIGHT character name {sorted(name_ov)} in {label}: {val!r}")

    if errors:
        preview = "\n".join(f"  - {e}" for e in errors[:25])
        more = f"\n  ... (+{len(errors) - 25} more)" if len(errors) > 25 else ""
        raise SystemExit(
            f"Verification FAILED for {slug} ({len(errors)} issue(s)):\n{preview}{more}"
        )

    if tts_advisories:
        print(f"  [TTS homograph/liaison advisory] {len(tts_advisories)} item(s) to listen-check or patch with tts_spoken:", flush=True)
        for adv in tts_advisories:
            print(f"    - {adv}", flush=True)

    balance = quality.option_length_stats(ear)
    return {
        "transcript_lines": transcript_lines,
        "longest_correct": balance["longest"],
        "fields": len(all_fields),
        "sentences": len(study_sentences),
        "exact_overlap": exact_hits,
        "fourgram_overlap": ngram_hits,
        "character_names": char_hits,
        "tts_advisories": len(tts_advisories),
        "vocab": len(vocab),
        "grammar": len(grammar),
        "cultural": len(cultural),
        "ear": len(ear),
        "situational": len(sit),
    }


def rebuild_catalog() -> Path:
    """Scan all `media-notes/*/data.js` and write `media-notes/catalog.js` for root `index.html`."""
    media_root = ROOT / "media-notes"
    entries: list[dict] = []
    for data_js in sorted(media_root.glob("*/data.js")):
        slug_dir = data_js.parent
        if slug_dir.name == "assets":
            continue
        raw = data_js.read_text(encoding="utf-8")
        marker = "window.MEDIA_NOTES_DATA = "
        if marker not in raw:
            continue
        payload = json.loads(raw.split(marker, 1)[1].rstrip(";\n "))
        meta = payload.get("meta", {})
        slug = meta.get("slug") or slug_dir.name
        acts = payload.get("acts") or []
        entry = {
            "slug": slug,
            "order": int(meta.get("order", 0)),
            "href": f"media-notes/{slug}/index.html",
            "storage_key": meta.get("storage_key", f"french_media_{slug.replace('-', '_')}_v1"),
            "badge": meta.get("badge") or meta.get("eyebrow") or meta.get("short_title") or slug,
            "short_title": meta.get("short_title") or slug,
            "card_title": meta.get("card_title") or meta.get("title") or slug,
            "card_summary": meta.get("card_summary") or meta.get("lead") or "",
            "total_chapters": int(meta.get("total_chapters", 4)),
            "acts_count": len(acts),
            "vocab_count": len(payload.get("vocab") or []),
            "grammar_count": len(payload.get("grammar") or []),
            "cultural_count": len(payload.get("cultural") or []),
            "audio_clip_count": int(meta.get("audio_clip_count", 0)),
        }
        for opt_key in ("own_authored", "media_type", "source_url", "source_label", "group_key", "group_label"):
            if meta.get(opt_key) is not None:
                entry[opt_key] = meta[opt_key]
        entries.append(entry)
    # Newest/highest order first, breaking ties reverse-alphabetically by slug
    entries.sort(key=lambda e: (-e["order"], e["slug"]), reverse=False)
    catalog_path = media_root / "catalog.js"
    catalog_path.write_text(
        "// Auto-generated by scripts/build_media_notes.py — do not hand-edit\n"
        f"window.MEDIA_NOTES_CATALOG = {json.dumps(entries, ensure_ascii=False, indent=2)};\n",
        encoding="utf-8",
    )
    return catalog_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build & verify copyright-safe French Media Immersion study notes.")
    parser.add_argument("slug", nargs="?", default="lupin-s01e01", help="Episode or movie slug (e.g. lupin-s01e02)")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Validate schema, has_reduction parity, and full-field copyright safety without synthesizing audio.",
    )
    parser.add_argument(
        "--skip-copyright-check",
        action="store_true",
        help="Skip episode overlap verification (for legacy rebuilds only).",
    )
    parser.add_argument(
        "--catalog-only",
        action="store_true",
        help="Only rebuild media-notes/catalog.js from existing media-notes/*/data.js files.",
    )
    parser.add_argument(
        "--extra-names",
        default="",
        help="Comma-separated extra character names to forbid in public study notes.",
    )
    parser.add_argument("--all", action="store_true", help="Process every scripts/media_*_data.py guide.")
    parser.add_argument(
        "--no-tts",
        action="store_true",
        help="Rebuild data.js and index.html without TTS; fails if any audio clip is missing or stale.",
    )
    parser.add_argument(
        "--episodes-dir",
        type=Path,
        default=None,
        help="Directory holding <ep>/work/aligned_lines.json (env MEDIA_NOTES_EPISODES_DIR; "
        "default media-track/episodes). When set explicitly, a missing transcript is an error.",
    )
    parser.add_argument(
        "--require-transcript",
        action="store_true",
        help="Fail when the transcript for the copyright check is missing.",
    )
    parser.add_argument("--quiet-advisories", action="store_true", help="Print only advisory counts.")
    args = parser.parse_args()

    if args.catalog_only:
        catalog_js = rebuild_catalog()
        print(f"Rebuilt {catalog_js}", flush=True)
        return

    if args.all:
        slugs = [n[len("media_"):-len("_data")].replace("_", "-") for n in quality.guide_modules()]
    else:
        slugs = [args.slug.strip().replace("_", "-")]
    failures = []
    for slug in slugs:
        try:
            process_guide(slug, args)
        except SystemExit as exc:
            if not args.all:
                raise
            print(exc, file=sys.stderr, flush=True)
            failures.append(slug)
    if args.all and not args.verify_only:
        rebuild_catalog()
    if failures:
        raise SystemExit(f"{len(failures)} guide(s) failed: {', '.join(failures)}")


def process_guide(slug: str, args: argparse.Namespace) -> None:
    mod_name = f"media_{slug.replace('-', '_')}_data"
    mod = importlib.import_module(mod_name)

    extra_names = {n.strip().lower() for n in args.extra_names.split(",") if n.strip()}
    explicit_dir = bool(args.episodes_dir or os.environ.get("MEDIA_NOTES_EPISODES_DIR"))
    stats = verify_media_notes_module(
        mod,
        slug,
        check_copyright=not args.skip_copyright_check,
        extra_excluded_names=extra_names,
        episodes_dir=args.episodes_dir,
        require_transcript=args.require_transcript or explicit_dir,
    )
    for kind, items in quality.advisories(mod, slug).items():
        print(f"  [advisory: {kind}] {len(items)} item(s)", flush=True)
        if not args.quiet_advisories:
            for adv in items:
                print(f"    - {adv}", flush=True)
    jobs, payload = build_audio_and_payload(mod)
    if args.skip_copyright_check:
        copyright_note = "copyright=skipped"
    elif mod.META.get("own_authored"):
        copyright_note = "copyright=own-authored"
    elif stats["transcript_lines"]:
        copyright_note = f"copyright=checked({stats['transcript_lines']} lines)"
    else:
        copyright_note = "copyright=NO-TRANSCRIPT"
    print(
        f"Verified {slug}: {stats['fields']} fields ({stats['sentences']} sentences), {copyright_note}, "
        f"exact={stats['exact_overlap']}, 4gram={stats['fourgram_overlap']}, chars={stats['character_names']}, "
        f"longest_correct={stats['longest_correct']}/{stats['ear']}, "
        f"audio_jobs={len(jobs)} ({stats['vocab']} vocab, {stats['grammar']} grammar, "
        f"{stats['cultural']} cultural, {stats['ear']} ear + {stats['situational']} sit)",
        flush=True,
    )
    if args.verify_only:
        return

    out_dir = ROOT / "media-notes" / slug
    audio_dir = out_dir / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    manifest_path = ROOT / "scripts" / "audio_manifests" / f"media-{slug}.json"
    if args.no_tts:
        stale = stale_audio_clips(jobs, audio_dir, manifest_path)
        if stale:
            raise SystemExit(
                f"--no-tts: {len(stale)} audio clip(s) for {slug} are missing or changed: {stale[:10]}. "
                "Run the full build for this guide."
            )
        generated, reused = 0, len(jobs)
    else:
        generated, reused = asyncio.run(synthesize_all(jobs, audio_dir, manifest_path=manifest_path))

    data_js = out_dir / "data.js"
    data_js.write_text(
        "// Auto-generated by scripts/build_media_notes.py — copyright-safe study notes\n"
        f"window.MEDIA_NOTES_DATA = {json.dumps(payload, ensure_ascii=False, indent=2)};\n",
        encoding="utf-8",
    )
    shell_html = out_dir / "index.html"
    shell_html.write_text(render_shell_html(payload["meta"]), encoding="utf-8")
    catalog_js = ROOT / "media-notes" / "catalog.js" if args.all else rebuild_catalog()

    elapsed = time.time() - t0
    print(
        f"Built media-notes/{slug}: {len(jobs)} audio clips "
        f"(generated={generated}, reused={reused}), {len(payload['vocab'])} vocab, "
        f"{len(payload['grammar'])} grammar, {len(payload['cultural'])} cultural, "
        f"{len(payload['ear_drills'])} ear + {len(payload['situational_drills'])} situational drills "
        f"in {elapsed:.1f}s -> {data_js}, {shell_html.name}, {catalog_js.name}",
        flush=True,
    )


if __name__ == "__main__":
    main()
