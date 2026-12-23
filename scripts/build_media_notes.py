#!/usr/bin/env python3
"""
Builds copyright-safe public Media Immersion study workbooks under `media-notes/<slug>/`:
1. Native Metropolitan France neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural (+0%) and Slow (0.75x / -25%) speeds using edge-tts.
   Enforces exact-text audio bindings via resolve_exact_clip() (no borrowed mismatched clips).
2. Structured JavaScript dataset (`media-notes/<slug>/data.js`) powering the calm
   Class-style left-sidebar interactive web workbook.

Usage:
  uv run --with edge-tts python3 scripts/build_media_notes.py lupin-s01e01-c01
"""

from __future__ import annotations

import asyncio
import importlib
import json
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


def prepare_tts_text(text: str) -> str:
    out = (text or "").strip()
    for src, dst in TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    return out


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
        spoken = (tts_override or clean).strip()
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
    generated = 0
    reused = 0

    async def _one(filename: str, text: str, voice_code: str, rate: str) -> None:
        nonlocal generated, reused
        out = audio_dir / filename
        if out.exists() and out.stat().st_size > 1000:
            reused += 1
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
                        return
                except Exception:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(1.0 + attempt)

    await asyncio.gather(*(_one(f, t, v, r) for f, t, v, r in jobs))
    return generated, reused


def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else "lupin-s01e01-c01"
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
    elapsed = time.time() - t0
    print(
        f"Built media-notes/{slug}: {len(jobs)} audio clips "
        f"(generated={generated}, reused={reused}), {len(payload['vocab'])} vocab, "
        f"{len(payload['grammar'])} grammar, {len(payload['cultural'])} cultural, "
        f"{len(payload['ear_drills'])} ear + {len(payload['situational_drills'])} situational drills "
        f"in {elapsed:.1f}s -> {data_js}"
    )


if __name__ == "__main__":
    main()
