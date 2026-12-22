#!/usr/bin/env python3
"""
Builds all Class 1 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies, and role-plays.
2. Ready-to-import Anki package (.apkg) with embedded normal + slow audio + .tsv backup.
3. Structured JavaScript dataset (sessions/class-01/workbook/data.js) for the Interactive Web Workbook.
"""

import asyncio
import csv
import json
import sys
import time
from pathlib import Path

import edge_tts
import genanki

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from class_01_data import (
    CARDS,
    CATEGORIES,
    EMMA_PASSAGE,
    EXERCISES,
    MOCK_TEST,
    NUMBERS_0_99,
    ROLEPLAYS,
    SITUATIONAL_DRILLS,
    VERB_DRILLS,
)

SESSION_DIR = ROOT / "sessions" / "class-01"
WORKBOOK_DIR = SESSION_DIR / "workbook"
AUDIO_DIR = WORKBOOK_DIR / "audio"
ANKI_DIR = SESSION_DIR / "anki"

VOICES = {
    "F": "fr-FR-DeniseNeural",
    "M": "fr-FR-HenriNeural",
}

SLOW_RATE = "-25%"

# Fixed deterministic IDs for genanki so future re-imports cleanly update notes
MODEL_ID = 1847291041
DECK_ID = 2048917315


# Microsoft Edge French G2P applies the general "no liaison after interrogative 'comment'"
# rule to the fixed expression "Comment allez-vous ?", dropping the classic [t] liaison
# (/kɔ.mɑ̃.t‿a.le.vu/). We normalize ONLY the TTS input string so displayed text stays standard.
TTS_LIAISON_PATCHES = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
]


def prepare_tts_text(text: str) -> str:
    out = text
    for src, dst in TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    return out


def build_audio_plan():
    """
    Build all TTS jobs AND exact-text resolved audio mappings so every displayed
    exercise, situational model reply, and role-play model reply matches its MP3 verbatim.
    """
    jobs = []
    job_text_by_file = {}
    cards_by_id = {c["id"]: c for c in CARDS}
    card_by_exact_text = {c["french"].strip(): c for c in CARDS}

    def add_job(filename: str, text: str, voice_code: str, rate: str):
        if filename in job_text_by_file:
            assert job_text_by_file[filename] == (text, voice_code, rate), (
                f"Conflicting TTS job for {filename}: {job_text_by_file[filename]} vs {(text, voice_code, rate)}"
            )
            return
        job_text_by_file[filename] = (text, voice_code, rate)
        jobs.append((filename, text, voice_code, rate))

    def resolve_exact_clip(text: str, voice_code: str, fallback_stem: str, need_slow: bool = True):
        """Reuse an existing CARDS clip ONLY when french text matches verbatim; else synthesize dedicated MP3."""
        clean = text.strip()
        exact = card_by_exact_text.get(clean)
        if exact is not None:
            norm_fn = f"{exact['id']}.mp3"
            slow_fn = f"{exact['id']}_slow.mp3"
            return norm_fn, slow_fn, exact["french"]
        norm_fn = f"{fallback_stem}.mp3"
        slow_fn = f"{fallback_stem}_slow.mp3"
        add_job(norm_fn, clean, voice_code, "+0%")
        if need_slow:
            add_job(slow_fn, clean, voice_code, SLOW_RATE)
        return norm_fn, slow_fn, clean

    # 1. All 150 Anki / workbook sentences (normal + slow)
    for c in CARDS:
        add_job(f"{c['id']}.mp3", c["french"], c["voice"], "+0%")
        add_job(f"{c['id']}_slow.mp3", c["french"], c["voice"], SLOW_RATE)

    # 2. Emma's full read-aloud passage (normal + slow)
    add_job(f"{EMMA_PASSAGE['id']}.mp3", EMMA_PASSAGE["french"], EMMA_PASSAGE["voice"], "+0%")
    add_job(f"{EMMA_PASSAGE['id']}_slow.mp3", EMMA_PASSAGE["french"], EMMA_PASSAGE["voice"], SLOW_RATE)

    # 3. All 100 numbers 0-99
    for num in NUMBERS_0_99:
        add_job(f"{num['id']}.mp3", num["word"], num["voice"], "+0%")

    # 4. Situational reflex prompts + exact-text model replies
    resolved_situations = []
    for sit in SITUATIONAL_DRILLS:
        prompt_fn = f"{sit['id']}.mp3"
        add_job(prompt_fn, sit["prompt_fr"], sit["voice"], "+0%")
        reply_voice = "M" if sit["voice"] == "F" else "F"
        norm_fn, slow_fn, bound_text = resolve_exact_clip(
            sit["ideal_fr"], reply_voice, f"sit_ideal_{sit['id']}", need_slow=True
        )
        assert bound_text.strip() == sit["ideal_fr"].strip()
        resolved_situations.append({
            **sit,
            "promptAudio": f"audio/{prompt_fn}",
            "idealAudio": f"audio/{norm_fn}",
            "idealAudioSlow": f"audio/{slow_fn}",
        })

    # 5. Role-play partner turns + exact-text user model replies
    resolved_roleplays = []
    for rp in ROLEPLAYS:
        user_voice = "M" if rp["voice"] == "F" else "F"
        turns_out = []
        for t in rp["turns"]:
            p_norm = f"{t['id']}.mp3"
            p_slow = f"{t['id']}_slow.mp3"
            add_job(p_norm, t["partner_fr"], rp["voice"], "+0%")
            add_job(p_slow, t["partner_fr"], rp["voice"], SLOW_RATE)
            s_norm, s_slow, bound_text = resolve_exact_clip(
                t["sample_fr"], user_voice, f"rp_sample_{t['id']}", need_slow=True
            )
            assert bound_text.strip() == t["sample_fr"].strip()
            turns_out.append({
                **t,
                "partnerAudio": f"audio/{p_norm}",
                "partnerAudioSlow": f"audio/{p_slow}",
                "sampleAudio": f"audio/{s_norm}",
                "sampleAudioSlow": f"audio/{s_slow}",
            })
        resolved_roleplays.append({**rp, "turns": turns_out})

    # 6. Exercises — exact-text audio for EVERY item['full']!
    resolved_exercises = {}
    for ex_key, ex in EXERCISES.items():
        items_out = []
        for idx, item in enumerate(ex["items"], 1):
            ref_card = cards_by_id.get(item.get("audio_ref", ""))
            voice = ref_card["voice"] if ref_card else ("F" if idx % 2 == 0 else "M")
            norm_fn, slow_fn, bound_text = resolve_exact_clip(
                item["full"], voice, f"ex_{ex_key}_{idx:02d}", need_slow=True
            )
            assert bound_text.strip() == item["full"].strip()
            items_out.append({
                **item,
                "audio": f"audio/{norm_fn}",
                "audioSlow": f"audio/{slow_fn}",
            })
        resolved_exercises[ex_key] = {**ex, "items": items_out}

    return jobs, resolved_situations, resolved_roleplays, resolved_exercises


async def synthesize_one(sem: asyncio.Semaphore, filename: str, text: str, voice_code: str, rate: str, stats: dict):
    out_path = AUDIO_DIR / filename
    if out_path.exists() and out_path.stat().st_size > 1000:
        stats["skipped"] += 1
        return

    voice = VOICES[voice_code]
    tts_input = prepare_tts_text(text)
    tmp_path = AUDIO_DIR / f".tmp_{filename}"

    for attempt in range(1, 5):
        async with sem:
            try:
                comm = edge_tts.Communicate(tts_input, voice, rate=rate)
                data = bytearray()
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        data.extend(chunk["data"])
                if len(data) < 500:
                    raise RuntimeError(f"Empty audio ({len(data)} bytes) for {filename}")
                tmp_path.write_bytes(data)
                tmp_path.replace(out_path)
                stats["generated"] += 1
                done = stats["generated"] + stats["skipped"]
                if done % 50 == 0 or done == stats["total"]:
                    print(f"  [audio] {done}/{stats['total']} ready (generated={stats['generated']}, cached={stats['skipped']})", flush=True)
                return
            except Exception as exc:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                if attempt == 4:
                    stats["failed"].append((filename, str(exc)))
                    print(f"  [ERROR] Failed {filename}: {exc}", flush=True)
                    return
                await asyncio.sleep(0.8 * attempt)


async def generate_all_audio(jobs):
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    stats = {"total": len(jobs), "generated": 0, "skipped": 0, "failed": []}
    print(f"Generating {len(jobs)} France French neural MP3 files into {AUDIO_DIR}...", flush=True)
    t0 = time.time()
    sem = asyncio.Semaphore(6)
    tasks = [synthesize_one(sem, fn, txt, vc, rt, stats) for fn, txt, vc, rt in jobs]
    await asyncio.gather(*tasks)
    elapsed = time.time() - t0
    print(f"Audio done in {elapsed:.1f}s — generated={stats['generated']}, cached={stats['skipped']}, failed={len(stats['failed'])}", flush=True)
    if stats["failed"]:
        raise RuntimeError(f"{len(stats['failed'])} audio files failed: {stats['failed'][:5]}")


ANKI_CSS = """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 18px;
  line-height: 1.5;
  color: #1c2434;
  background-color: #f6f7fb;
  margin: 0;
  padding: 18px 14px;
  text-align: left;
}
.nightMode .card {
  color: #e8edf7;
  background-color: #131822;
}
.wrap {
  max-width: 640px;
  margin: 0 auto;
  background: #ffffff;
  border-radius: 16px;
  padding: 22px 24px;
  box-shadow: 0 6px 24px rgba(15, 23, 42, 0.08);
  border: 1px solid #e5e9f2;
}
.nightMode .wrap {
  background: #1c2331;
  border-color: #2d374c;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 16px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.pill {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  background: #eef2ff;
  color: #3730a3;
}
.nightMode .pill {
  background: #273056;
  color: #c7d2fe;
}
.reg {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
}
.nightMode .reg {
  background: #283244;
  color: #cbd5e1;
}
.voice {
  margin-left: auto;
  color: #64748b;
  font-weight: 500;
}
.nightMode .voice {
  color: #94a3b8;
}
.fr-sentence {
  font-size: 27px;
  font-weight: 650;
  line-height: 1.38;
  color: #0f172a;
  margin: 10px 0 16px 0;
  letter-spacing: -0.01em;
}
.nightMode .fr-sentence {
  color: #f8fafc;
}
.fr-sentence.blurred {
  filter: blur(9px);
  user-select: none;
  cursor: pointer;
}
.hl {
  color: #1d4ed8;
  background: rgba(59, 130, 246, 0.11);
  padding: 1px 5px;
  border-radius: 6px;
}
.nightMode .hl {
  color: #93c5fd;
  background: rgba(96, 165, 250, 0.18);
}
.audio-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.audio-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.nightMode .audio-chip {
  background: #232c3d;
  border-color: #354158;
  color: #cbd5e1;
}
.toggle-btn {
  margin-left: auto;
  background: transparent;
  border: 1px dashed #cbd5e1;
  color: #64748b;
  border-radius: 8px;
  padding: 5px 10px;
  font-size: 12px;
  cursor: pointer;
}
.nightMode .toggle-btn {
  border-color: #475569;
  color: #94a3b8;
}
hr.divider {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 18px 0;
}
.nightMode hr.divider {
  border-top-color: #334155;
}
.english {
  font-size: 21px;
  font-weight: 600;
  color: #0f766e;
  margin-bottom: 14px;
}
.nightMode .english {
  color: #5eead4;
}
.pron-box {
  background: #f8fafc;
  border-left: 3px solid #3b82f6;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 12px;
}
.nightMode .pron-box {
  background: #232c3e;
  border-left-color: #60a5fa;
}
.ipa {
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 15px;
  color: #1e40af;
  font-weight: 600;
}
.nightMode .ipa {
  color: #93c5fd;
}
.sound-cue {
  font-size: 14px;
  color: #475569;
  margin-top: 3px;
}
.nightMode .sound-cue {
  color: #cbd5e1;
}
.note-box {
  font-size: 15px;
  color: #334155;
  background: #fffbeb;
  border-left: 3px solid #f59e0b;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 12px;
}
.nightMode .note-box {
  background: #2b2619;
  color: #fde68a;
  border-left-color: #fbbf24;
}
.speak-box {
  font-size: 14px;
  color: #3730a3;
  background: #eef2ff;
  border-radius: 8px;
  padding: 9px 13px;
  margin-top: 10px;
}
.nightMode .speak-box {
  background: #222947;
  color: #c7d2fe;
}
.label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 700;
  opacity: 0.75;
  display: block;
  margin-bottom: 2px;
}
"""

ANKI_FRONT = """
<div class="wrap">
  <div class="meta">
    <span class="pill">{{Category}}</span>
    <span class="reg">{{Register}}</span>
    <span class="voice">{{VoiceLabel}}</span>
  </div>

  <div id="frText" class="fr-sentence">{{FrenchHTML}}</div>

  <div class="audio-row">
    <div class="audio-chip">🔊 Natural {{AudioNormal}}</div>
    <button type="button" class="toggle-btn" onclick="var el=document.getElementById('frText'); el.classList.toggle('blurred');">👁 Blur / Reveal Text</button>
  </div>
</div>
"""

ANKI_BACK = """
{{FrontSide}}

<div class="wrap back-card" style="margin-top: 12px;">
  <div class="audio-row" style="margin-top: 0; margin-bottom: 14px;">
    <div class="audio-chip">🐢 Slow (0.75×) {{AudioSlow}}</div>
  </div>

  <div class="english">{{English}}</div>

  <div class="pron-box">
    <span class="label">Pronunciation &amp; Liaison</span>
    <div class="ipa">{{IPA}}</div>
    <div class="sound-cue">{{SoundCue}}</div>
  </div>

  <div class="note-box">
    <span class="label">Grammar &amp; Usage Note</span>
    {{GrammarNote}}
  </div>

  <div class="speak-box">
    <span class="label">Live Speaking Reflex</span>
    {{SpeakingCue}}
  </div>
</div>
<script>
  (function() {
    var fr = document.getElementById('frText');
    if (fr) fr.classList.remove('blurred');
    var btn = document.querySelector('.toggle-btn');
    if (btn) btn.style.display = 'none';
  })();
</script>
"""


def build_anki_package():
    ANKI_DIR.mkdir(parents=True, exist_ok=True)
    cat_title_map = {k: title for k, title, _ in CATEGORIES}

    model = genanki.Model(
        MODEL_ID,
        "French Class 1 — Real Sentence Mastery (Audio Normal + Slow)",
        fields=[
            {"name": "NoteID"},
            {"name": "Category"},
            {"name": "Register"},
            {"name": "VoiceLabel"},
            {"name": "French"},
            {"name": "FrenchHTML"},
            {"name": "English"},
            {"name": "IPA"},
            {"name": "SoundCue"},
            {"name": "GrammarNote"},
            {"name": "SpeakingCue"},
            {"name": "AudioNormal"},
            {"name": "AudioSlow"},
        ],
        templates=[
            {
                "name": "Recognition & Listening (FR → EN)",
                "qfmt": ANKI_FRONT,
                "afmt": ANKI_BACK,
            }
        ],
        css=ANKI_CSS,
    )

    deck = genanki.Deck(DECK_ID, "French Tutoring::Class 01 — Real Sentence Mastery")
    media_files = []

    tsv_path = ANKI_DIR / "class-01-french-mastery.tsv"
    tsv_rows = []

    for c in CARDS:
        normal_fn = f"{c['id']}.mp3"
        slow_fn = f"{c['id']}_slow.mp3"
        normal_path = AUDIO_DIR / normal_fn
        slow_path = AUDIO_DIR / slow_fn
        assert normal_path.exists() and normal_path.stat().st_size > 1000, f"Missing {normal_path}"
        assert slow_path.exists() and slow_path.stat().st_size > 1000, f"Missing {slow_path}"
        media_files.extend([str(normal_path), str(slow_path)])

        cat_label = cat_title_map[c["cat_key"]]
        voice_label = "♀ Denise (FR)" if c["voice"] == "F" else "♂ Henri (FR)"
        tag_full = f"Class01::{c['cat_key']}"
        reg_tag = "Register::" + c["register"].split()[0].replace("(", "").replace(")", "")
        tags = ["Class01", tag_full, reg_tag]

        fields = [
            c["id"],
            cat_label,
            c["register"],
            voice_label,
            c["french"],
            c["french_html"],
            c["english"],
            c["ipa"],
            c["sound_cue"],
            c["grammar_note"],
            c["speaking_cue"],
            f"[sound:{normal_fn}]",
            f"[sound:{slow_fn}]",
        ]

        note = genanki.Note(
            model=model,
            fields=fields,
            tags=tags,
            guid=genanki.guid_for("french-learning-class-01", c["id"]),
        )
        deck.add_note(note)
        tsv_rows.append(fields + [" ".join(tags)])

    apkg_path = ANKI_DIR / "class-01-french-mastery.apkg"
    pkg = genanki.Package(deck)
    pkg.media_files = media_files
    pkg.write_to_file(str(apkg_path))

    with tsv_path.open("w", encoding="utf-8", newline="") as f:
        f.write("#separator:tab\n")
        f.write("#html:true\n")
        f.write("#tags column:14\n")
        f.write("#columns:NoteID\tCategory\tRegister\tVoiceLabel\tFrench\tFrenchHTML\tEnglish\tIPA\tSoundCue\tGrammarNote\tSpeakingCue\tAudioNormal\tAudioSlow\tTags\n")
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        for row in tsv_rows:
            writer.writerow(row)

    print(f"Built Anki package: {apkg_path} ({apkg_path.stat().st_size / (1024*1024):.2f} MB, {len(CARDS)} notes, {len(media_files)} audio files)")
    print(f"Built TSV backup:   {tsv_path} ({len(tsv_rows)} rows)")


def build_workbook_data_js(total_audio_count, resolved_situations, resolved_roleplays, resolved_exercises):
    WORKBOOK_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "session": "Class 1",
            "date": "17/12",
            "totalCards": len(CARDS),
            "totalAudio": total_audio_count,
            "voices": {"F": "Denise (fr-FR)", "M": "Henri (fr-FR)"},
        },
        "categories": [
            {"key": k, "title": t, "frTitle": fr} for k, t, fr in CATEGORIES
        ],
        "cards": [
            {
                **c,
                "audioNormal": f"audio/{c['id']}.mp3",
                "audioSlow": f"audio/{c['id']}_slow.mp3",
            }
            for c in CARDS
        ],
        "emma": {
            **EMMA_PASSAGE,
            "audioNormal": f"audio/{EMMA_PASSAGE['id']}.mp3",
            "audioSlow": f"audio/{EMMA_PASSAGE['id']}_slow.mp3",
        },
        "numbers": [
            {
                **n,
                "audio": f"audio/{n['id']}.mp3",
            }
            for n in NUMBERS_0_99
        ],
        "situations": resolved_situations,
        "roleplays": resolved_roleplays,
        "exercises": resolved_exercises,
        "verbDrills": VERB_DRILLS,
        "mockTest": MOCK_TEST,
    }
    data_js_path = WORKBOOK_DIR / "data.js"
    data_js_path.write_text(
        "window.CLASS_01_DATA = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print(f"Built workbook data: {data_js_path} ({data_js_path.stat().st_size / 1024:.1f} KB)")


def main():
    jobs, resolved_situations, resolved_roleplays, resolved_exercises = build_audio_plan()
    asyncio.run(generate_all_audio(jobs))
    build_anki_package()
    build_workbook_data_js(len(jobs), resolved_situations, resolved_roleplays, resolved_exercises)
    print("ALL CLASS 1 BUILD STEPS SUCCEEDED!")


if __name__ == "__main__":
    main()
