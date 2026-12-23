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
  uv run --with edge-tts python3 scripts/build_media_notes.py lupin-s01e01
"""

from __future__ import annotations

import asyncio
import html
import importlib
import json
import re
import sys
import time
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

VOICES = {
    "F": "fr-FR-DeniseNeural",
    "M": "fr-FR-HenriNeural",
}
SLOW_RATE = "-25%"

TTS_LIAISON_PATCHES = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
    (" → ", " ... "),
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
        <a href="https://powerpig99.github.io/not-a-toe/" target="_blank" rel="noopener noreferrer">🌌 Not a ToE</a>
        <span>·</span>
        <a href="https://github.com/powerpig99/french-learning" target="_blank" rel="noopener noreferrer">GitHub</a>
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

    vocab_out = []
    index_rows = []
    for item in mod.VOCAB_ITEMS:
        norm_fn, slow_fn = resolve_exact_clip(
            item["spoken"], item["voice"], item["id"], item.get("tts_spoken")
        )
        rec = dict(item)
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
                "english": item["english"],
                "ipa_cue": item["ipa_cue"],
                "audio": rec["audio"],
                "slow_audio": rec["slow_audio"],
            }
        )

    grammar_out = []
    for grp in mod.GRAMMAR_PATTERNS:
        g_rec = dict(grp)
        ex_list = []
        for ex in grp["examples"]:
            norm_fn, slow_fn = resolve_exact_clip(
                ex["spoken"], ex["voice"], ex["id"], ex.get("tts_spoken")
            )
            e_rec = dict(ex)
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


async def synthesize_all(jobs: list[tuple[str, str, str, str]], audio_dir: Path) -> tuple[int, int]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(5)
    total = len(jobs)
    generated = 0
    reused = 0
    done = 0
    t0 = time.time()

    async def _one(filename: str, text: str, voice_code: str, rate: str) -> None:
        nonlocal generated, reused, done
        out = audio_dir / filename
        if out.exists() and out.stat().st_size > 1000:
            reused += 1
            done += 1
            return
        voice = VOICES[voice_code]
        spoken = prepare_tts_text(text)
        async with sem:
            for attempt in range(3):
                try:
                    comm = edge_tts.Communicate(text=spoken, voice=voice, rate=rate)
                    await comm.save(str(out))
                    if out.exists() and out.stat().st_size > 500:
                        generated += 1
                        done += 1
                        if done % 25 == 0 or done == total:
                            print(
                                f"  [audio {done}/{total}] generated={generated} reused={reused} ({time.time() - t0:.1f}s)",
                                flush=True,
                            )
                        return
                except Exception:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(1.0 + attempt)

    await asyncio.gather(*(_one(f, t, v, r) for f, t, v, r in jobs))
    return generated, reused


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
        entries.append(
            {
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
        )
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
    slug = sys.argv[1] if len(sys.argv) > 1 else "lupin-s01e01"
    mod_name = f"media_{slug.replace('-', '_')}_data"
    mod = importlib.import_module(mod_name)

    out_dir = ROOT / "media-notes" / slug
    audio_dir = out_dir / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    jobs, payload = build_audio_and_payload(mod)
    generated, reused = asyncio.run(synthesize_all(jobs, audio_dir))

    data_js = out_dir / "data.js"
    data_js.write_text(
        "// Auto-generated by scripts/build_media_notes.py — copyright-safe study notes\n"
        f"window.MEDIA_NOTES_DATA = {json.dumps(payload, ensure_ascii=False, indent=2)};\n",
        encoding="utf-8",
    )
    shell_html = out_dir / "index.html"
    shell_html.write_text(render_shell_html(payload["meta"]), encoding="utf-8")
    catalog_js = rebuild_catalog()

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
