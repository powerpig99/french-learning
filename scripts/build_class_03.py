#!/usr/bin/env python3
"""
Builds all Class 3 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies,
   role-play models, pronunciation traps, time ear trainer clips, and rapid-fire grammar reflex drills.
2. Ready-to-import Anki package (.apkg) with embedded normal + slow audio + .tsv backup.
3. Structured JavaScript dataset (sessions/class-03/workbook/data.js) for the Interactive Web Workbook.
"""

import argparse
import asyncio
import base64
import csv
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import edge_tts
import genanki

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from class_03_data import (
    CARDS,
    CATEGORIES,
    DENTIST_DIALOGUE,
    EXERCISES,
    GRAMMAR_REFLEX_DRILLS,
    MOCK_TEST,
    PRON_TRAPS,
    RECALL_NUMBERS,
    ROLEPLAYS,
    ROUTINE_PASSAGE,
    SITUATIONAL_DRILLS,
    SOPHIE_PASSAGE,
    TIME_EAR_ITEMS,
)

SESSION_DIR = ROOT / "sessions" / "class-03"
WORKBOOK_DIR = SESSION_DIR / "workbook"
AUDIO_DIR = WORKBOOK_DIR / "audio"
ANKI_DIR = SESSION_DIR / "anki"

VOICES = {
    "F": "fr-FR-DeniseNeural",
    "M": "fr-FR-HenriNeural",
}

SLOW_RATE = "-25%"

# Fixed deterministic IDs for genanki (distinct from Class 1 & Class 2 so all 3 decks coexist cleanly!)
MODEL_ID = 1847291043
DECK_ID = 2048917317
MODEL_NAME = "French Class 3 — Real Sentence Mastery (Audio Normal + Slow)"
DECK_NAME = "French Tutoring::Class 03 — Time, Routine, Aller & Culture"
CARD_TEMPLATE_NAME = "Recognition & Listening (FR → EN)"
ANKICONNECT_URL = "http://127.0.0.1:8765"
NOTE_FIELD_NAMES = [
    "NoteID",
    "Category",
    "Register",
    "VoiceLabel",
    "French",
    "FrenchHTML",
    "English",
    "IPA",
    "SoundCue",
    "GrammarNote",
    "SpeakingCue",
    "AudioNormal",
    "AudioSlow",
]


# Normalize ONLY the TTS input string so displayed text stays standard while
# ensuring natural French liaisons and clean pauses on arrow contrast cards.
TTS_LIAISON_PATCHES = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
    (" → ", " ... "),
    ("1er ", "premier "),
]


def prepare_tts_text(text: str) -> str:
    out = text
    for src, dst in TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    return out


def validate_data():
    card_ids = {c["id"] for c in CARDS}
    assert len(card_ids) == len(CARDS) == 150, f"Duplicate or wrong card count: {len(card_ids)}"
    cat_keys = {k for k, _, _ in CATEGORIES}
    for c in CARDS:
        assert c["cat_key"] in cat_keys, f"Unknown category {c['cat_key']} on {c['id']}"
    for cid in SOPHIE_PASSAGE["sentences"]:
        assert cid in card_ids, f"Missing Sophie sentence ref {cid}"
    for cid in ROUTINE_PASSAGE["sentences"]:
        assert cid in card_ids, f"Missing Routine sentence ref {cid}"
    for line in DENTIST_DIALOGUE["lines"]:
        assert line["card_id"] in card_ids, f"Missing Dentist dialogue ref {line['card_id']}"


def build_audio_plan():
    """
    Build all TTS jobs AND exact-text resolved audio mappings so every displayed
    exercise, situational model reply, role-play model reply, pronunciation trap,
    time ear clip, and rapid-fire grammar drill matches its MP3 verbatim.
    """
    jobs = []
    job_spec_by_file = {}
    cards_by_id = {c["id"]: c for c in CARDS}
    card_by_exact_text = {c["french"].strip(): c for c in CARDS}

    def add_job(filename: str, text: str, voice_code: str, rate: str):
        if filename in job_spec_by_file:
            assert job_spec_by_file[filename] == (text, voice_code, rate), (
                f"Conflicting TTS job for {filename}: {job_spec_by_file[filename]} vs {(text, voice_code, rate)}"
            )
            return
        job_spec_by_file[filename] = (text, voice_code, rate)
        jobs.append((filename, text, voice_code, rate))

    def resolve_exact_clip(display_text: str, voice_code: str, fallback_stem: str, tts_override: str = None, need_slow: bool = True):
        """Reuse an existing CARDS clip ONLY when french text matches verbatim and no tts_override is set."""
        clean = display_text.strip()
        if not tts_override:
            exact = card_by_exact_text.get(clean)
            if exact is not None:
                return f"{exact['id']}.mp3", f"{exact['id']}_slow.mp3", exact["french"]
        spoken = (tts_override or clean).strip()
        norm_fn = f"{fallback_stem}.mp3"
        slow_fn = f"{fallback_stem}_slow.mp3"
        add_job(norm_fn, spoken, voice_code, "+0%")
        if need_slow:
            add_job(slow_fn, spoken, voice_code, SLOW_RATE)
        return norm_fn, slow_fn, clean

    # 1. All 150 Anki / workbook sentences (normal + slow; honors per-card optional tts_text)
    for c in CARDS:
        spoken = c.get("tts_text", c["french"])
        add_job(f"{c['id']}.mp3", spoken, c["voice"], "+0%")
        add_job(f"{c['id']}_slow.mp3", spoken, c["voice"], SLOW_RATE)

    # 2. Sophie (Slide 9) & Routine (Slide 15) full passages (normal + slow)
    for passage in (SOPHIE_PASSAGE, ROUTINE_PASSAGE):
        spoken = passage.get("tts_text", passage["french"])
        add_job(f"{passage['id']}.mp3", spoken, passage["voice"], "+0%")
        add_job(f"{passage['id']}_slow.mp3", spoken, passage["voice"], SLOW_RATE)

    # 3. Slide 7 Recall numbers 61–100 (8 numbers, crisp natural audio)
    for num in RECALL_NUMBERS:
        add_job(f"{num['id']}.mp3", num.get("tts_text", num["word"]), num["voice"], "+0%")

    # 4. Chapter 3 Clock & Time Ear Trainer (12 mystery clock clips, natural + slow)
    resolved_time_ear = []
    for te in TIME_EAR_ITEMS:
        spoken = te.get("tts_text", te["french"])
        add_job(f"{te['id']}.mp3", spoken, te["voice"], "+0%")
        add_job(f"{te['id']}_slow.mp3", spoken, te["voice"], SLOW_RATE)
        resolved_time_ear.append({
            **{k: v for k, v in te.items() if k != "tts_text"},
            "audio": f"audio/{te['id']}.mp3",
            "audioSlow": f"audio/{te['id']}_slow.mp3",
        })

    # 5. Chapter 2 Pronunciation Trap Soundboard (8 clips)
    resolved_pron_traps = []
    for pt in PRON_TRAPS:
        add_job(f"{pt['a']['id']}.mp3", pt["a"].get("tts_text", pt["a"]["text"]), pt["a"]["voice"], "+0%")
        add_job(f"{pt['b']['id']}.mp3", pt["b"].get("tts_text", pt["b"]["text"]), pt["b"]["voice"], "+0%")
        resolved_pron_traps.append({
            "id": pt["id"],
            "title": pt["title"],
            "note": pt["note"],
            "a": {k: v for k, v in pt["a"].items() if k != "tts_text"} | {"audio": f"audio/{pt['a']['id']}.mp3"},
            "b": {k: v for k, v in pt["b"].items() if k != "tts_text"} | {"audio": f"audio/{pt['b']['id']}.mp3"},
        })

    # 6. Situational reflex prompts + exact-text model replies
    resolved_situations = []
    for sit in SITUATIONAL_DRILLS:
        prompt_fn = f"{sit['id']}.mp3"
        add_job(prompt_fn, sit.get("prompt_tts", sit["prompt_fr"]), sit["voice"], "+0%")
        reply_voice = "M" if sit["voice"] == "F" else "F"
        norm_fn, slow_fn, bound_text = resolve_exact_clip(
            sit["ideal_fr"],
            reply_voice,
            f"sit_ideal_{sit['id']}",
            tts_override=sit.get("ideal_tts"),
            need_slow=True,
        )
        assert bound_text.strip() == sit["ideal_fr"].strip()
        resolved_situations.append({
            **{k: v for k, v in sit.items() if k not in ("prompt_tts", "ideal_tts")},
            "promptAudio": f"audio/{prompt_fn}",
            "idealAudio": f"audio/{norm_fn}",
            "idealAudioSlow": f"audio/{slow_fn}",
        })

    # 7. Role-play partner turns + exact-text user model replies
    resolved_roleplays = []
    for rp in ROLEPLAYS:
        user_voice = "M" if rp["voice"] == "F" else "F"
        turns_out = []
        for t in rp["turns"]:
            p_norm = f"{t['id']}.mp3"
            p_slow = f"{t['id']}_slow.mp3"
            p_spoken = t.get("partner_tts", t["partner_fr"])
            add_job(p_norm, p_spoken, rp["voice"], "+0%")
            add_job(p_slow, p_spoken, rp["voice"], SLOW_RATE)
            s_norm, s_slow, bound_text = resolve_exact_clip(
                t["sample_fr"],
                user_voice,
                f"rp_sample_{t['id']}",
                tts_override=t.get("sample_tts"),
                need_slow=True,
            )
            assert bound_text.strip() == t["sample_fr"].strip()
            turns_out.append({
                **{k: v for k, v in t.items() if k not in ("partner_tts", "sample_tts")},
                "partnerAudio": f"audio/{p_norm}",
                "partnerAudioSlow": f"audio/{p_slow}",
                "sampleAudio": f"audio/{s_norm}",
                "sampleAudioSlow": f"audio/{s_slow}",
            })
        resolved_roleplays.append({**rp, "turns": turns_out})

    # 8. Exercises — exact-text audio for EVERY single item!
    resolved_exercises = {}
    for ex_key, ex in EXERCISES.items():
        items_out = []
        for idx, item in enumerate(ex["items"], 1):
            if "direct_audio" in item:
                direct_fn = Path(item["direct_audio"]).name
                assert direct_fn in job_spec_by_file, f"Missing direct_audio job {direct_fn}"
                items_out.append({
                    **item,
                    "audio": item["direct_audio"],
                })
                continue
            ref_card = cards_by_id.get(item.get("audio_ref", ""))
            voice = ref_card["voice"] if ref_card else ("F" if idx % 2 == 0 else "M")
            norm_fn, slow_fn, bound_text = resolve_exact_clip(
                item["full"],
                voice,
                f"ex_{ex_key}_{idx:02d}",
                tts_override=item.get("tts_text"),
                need_slow=True,
            )
            assert bound_text.strip() == item["full"].strip()
            clean_item = {k: v for k, v in item.items() if k != "tts_text"}
            items_out.append({
                **clean_item,
                "audio": f"audio/{norm_fn}",
                "audioSlow": f"audio/{slow_fn}",
            })
        resolved_exercises[ex_key] = {**ex, "items": items_out}

    # 9. Chapter 6 Rapid-Fire Grammar Reflex Drills (exact-text audio!)
    resolved_grammar_drills = []
    for gd in GRAMMAR_REFLEX_DRILLS:
        norm_fn, _, bound_text = resolve_exact_clip(
            gd["full"],
            gd["voice"],
            f"grd_{gd['id']}",
            tts_override=gd.get("tts_text"),
            need_slow=False,
        )
        assert bound_text.strip() == gd["full"].strip()
        resolved_grammar_drills.append({
            **{k: v for k, v in gd.items() if k != "tts_text"},
            "audio": f"audio/{norm_fn}",
        })

    # 10. Validate all mockTest audio_id references exist in planned jobs!
    for idx, mq in enumerate(MOCK_TEST, 1):
        aid = mq.get("audio_id")
        if aid:
            assert f"{aid}.mp3" in job_spec_by_file, f"Mock test Q{idx} references missing audio_id {aid}"

    return (
        jobs,
        resolved_time_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    )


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
    return len(jobs)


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


def build_note_records():
    """Return structured note dicts shared by both .apkg/.tsv export and AnkiConnect sync."""
    cat_title_map = {k: title for k, title, _ in CATEGORIES}
    records = []
    for c in CARDS:
        normal_fn = f"{c['id']}.mp3"
        slow_fn = f"{c['id']}_slow.mp3"
        normal_path = AUDIO_DIR / normal_fn
        slow_path = AUDIO_DIR / slow_fn
        assert normal_path.exists() and normal_path.stat().st_size > 1000, f"Missing {normal_path}"
        assert slow_path.exists() and slow_path.stat().st_size > 1000, f"Missing {slow_path}"

        cat_label = cat_title_map[c["cat_key"]]
        voice_label = "♀ Denise (FR)" if c["voice"] == "F" else "♂ Henri (FR)"
        tag_full = f"Class03::{c['cat_key']}"
        reg_tag = "Register::" + c["register"].split()[0].replace("(", "").replace(")", "")
        tags = ["Class03", tag_full, reg_tag]

        field_values = [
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
        records.append({
            "id": c["id"],
            "fields": dict(zip(NOTE_FIELD_NAMES, field_values)),
            "field_values": field_values,
            "tags": tags,
            "media": [(normal_fn, normal_path), (slow_fn, slow_path)],
        })
    return records


def build_anki_package():
    ANKI_DIR.mkdir(parents=True, exist_ok=True)
    records = build_note_records()

    model = genanki.Model(
        MODEL_ID,
        MODEL_NAME,
        fields=[{"name": n} for n in NOTE_FIELD_NAMES],
        templates=[
            {
                "name": CARD_TEMPLATE_NAME,
                "qfmt": ANKI_FRONT,
                "afmt": ANKI_BACK,
            }
        ],
        css=ANKI_CSS,
    )

    deck = genanki.Deck(DECK_ID, DECK_NAME)
    media_files = []
    tsv_path = ANKI_DIR / "class-03-french-mastery.tsv"
    tsv_rows = []

    for rec in records:
        for _, mpath in rec["media"]:
            media_files.append(str(mpath))
        note = genanki.Note(
            model=model,
            fields=rec["field_values"],
            tags=rec["tags"],
            guid=genanki.guid_for("french-learning-class-03", rec["id"]),
        )
        deck.add_note(note)
        tsv_rows.append(rec["field_values"] + [" ".join(rec["tags"])])

    apkg_path = ANKI_DIR / "class-03-french-mastery.apkg"
    pkg = genanki.Package(deck)
    pkg.media_files = media_files
    pkg.write_to_file(str(apkg_path))

    with tsv_path.open("w", encoding="utf-8", newline="") as f:
        f.write("#separator:tab\n")
        f.write("#html:true\n")
        f.write("#tags column:14\n")
        f.write("#columns:" + "\t".join(NOTE_FIELD_NAMES) + "\tTags\n")
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        for row in tsv_rows:
            writer.writerow(row)

    print(f"Built Anki package: {apkg_path} ({apkg_path.stat().st_size / (1024*1024):.2f} MB, {len(CARDS)} notes, {len(media_files)} audio files)")
    print(f"Built TSV backup:   {tsv_path} ({len(tsv_rows)} rows)")


def ankiconnect_invoke(action: str, timeout: float = 30.0, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        ANKICONNECT_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if body.get("error"):
        raise RuntimeError(f"AnkiConnect '{action}' error: {body['error']}")
    return body.get("result")


def ensure_ankiconnect_reachable(wait_sec: float = 15.0) -> bool:
    try:
        if ankiconnect_invoke("version", timeout=5.0):
            return True
    except Exception:
        pass
    if sys.platform == "darwin" and Path("/Applications/Anki.app").exists():
        print("Anki Desktop is closed — launching quietly in the background...", flush=True)
        subprocess.run(["open", "-g", "-a", "Anki"], check=False, capture_output=True)
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            time.sleep(0.5)
            try:
                if ankiconnect_invoke("version", timeout=5.0):
                    return True
            except Exception:
                pass
    return False


def sync_to_ankiconnect(sync_ankiweb: bool = True):
    """Idempotently push Class 3 deck, note type, 300 MP3s, and 150 notes via AnkiConnect + AnkiWeb sync."""
    if not ensure_ankiconnect_reachable():
        raise RuntimeError(f"Cannot reach AnkiConnect at {ANKICONNECT_URL}. Open Anki Desktop first.")

    ankiconnect_invoke("createDeck", deck=DECK_NAME)
    models = set(ankiconnect_invoke("modelNames") or [])
    if MODEL_NAME not in models:
        ankiconnect_invoke(
            "createModel",
            modelName=MODEL_NAME,
            inOrderFields=NOTE_FIELD_NAMES,
            css=ANKI_CSS,
            cardTemplates=[
                {
                    "Name": CARD_TEMPLATE_NAME,
                    "Front": ANKI_FRONT,
                    "Back": ANKI_BACK,
                }
            ],
        )
    else:
        ankiconnect_invoke(
            "updateModelTemplates",
            model={
                "name": MODEL_NAME,
                "templates": {
                    CARD_TEMPLATE_NAME: {"Front": ANKI_FRONT, "Back": ANKI_BACK},
                },
            },
        )
        ankiconnect_invoke("updateModelStyling", model={"name": MODEL_NAME, "css": ANKI_CSS})

    # Inspect existing notes in the target deck so updates preserve scheduling and adds stay duplicate-free
    existing_by_id = {}
    live_ids = ankiconnect_invoke("findNotes", query=f'deck:"{DECK_NAME}"') or []
    if live_ids:
        for ni in ankiconnect_invoke("notesInfo", timeout=60.0, notes=live_ids) or []:
            nid = int(ni["noteId"])
            cid = (ni.get("fields", {}).get("NoteID", {}).get("value") or "").strip()
            if cid:
                existing_by_id[cid] = (nid, {k: v.get("value", "") for k, v in ni.get("fields", {}).items()})

    records = build_note_records()
    uploaded = 0
    for rec in records:
        for fname, mpath in rec["media"]:
            b64 = base64.b64encode(mpath.read_bytes()).decode("ascii")
            ankiconnect_invoke("storeMediaFile", filename=fname, data=b64)
            uploaded += 1

    to_add = []
    updated = 0
    skipped = 0
    for rec in records:
        if rec["id"] in existing_by_id:
            nid, live_fields = existing_by_id[rec["id"]]
            changed = {k: v for k, v in rec["fields"].items() if live_fields.get(k, "") != v}
            if changed:
                ankiconnect_invoke("updateNoteFields", note={"id": nid, "fields": changed})
                updated += 1
            else:
                skipped += 1
        else:
            to_add.append({
                "deckName": DECK_NAME,
                "modelName": MODEL_NAME,
                "fields": rec["fields"],
                "options": {"allowDuplicate": False},
                "tags": rec["tags"],
            })

    added = 0
    if to_add:
        results = ankiconnect_invoke("addNotes", timeout=60.0, notes=to_add) or []
        added = sum(1 for r in results if r is not None)
        assert added == len(to_add), f"Expected to add {len(to_add)} notes, got {added}: {results}"

    final_ids = ankiconnect_invoke("findNotes", query=f'deck:"{DECK_NAME}"') or []
    assert len(final_ids) == len(CARDS), f"Expected {len(CARDS)} notes in '{DECK_NAME}', found {len(final_ids)}"

    ankiweb_ok = False
    if sync_ankiweb:
        ankiconnect_invoke("sync", timeout=180.0)
        ankiweb_ok = True

    print(
        f"AnkiConnect synced '{DECK_NAME}': added={added}, updated={updated}, unchanged={skipped}, "
        f"media_stored={uploaded}, live_total={len(final_ids)}, ankiweb_synced={ankiweb_ok}",
        flush=True,
    )


def build_workbook_data_js(
    total_audio_count,
    resolved_time_ear,
    resolved_pron_traps,
    resolved_situations,
    resolved_roleplays,
    resolved_exercises,
    resolved_grammar_drills,
):
    WORKBOOK_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "session": "Class 3",
            "date": "27/12",
            "totalCards": len(CARDS),
            "totalAudio": total_audio_count,
            "voices": {"F": "Denise (fr-FR)", "M": "Henri (fr-FR)"},
        },
        "categories": [
            {"key": k, "title": t, "frTitle": fr} for k, t, fr in CATEGORIES
        ],
        "cards": [
            {
                **{k: v for k, v in c.items() if k != "tts_text"},
                "audioNormal": f"audio/{c['id']}.mp3",
                "audioSlow": f"audio/{c['id']}_slow.mp3",
            }
            for c in CARDS
        ],
        "sophie": {
            **{k: v for k, v in SOPHIE_PASSAGE.items() if k != "tts_text"},
            "audioNormal": f"audio/{SOPHIE_PASSAGE['id']}.mp3",
            "audioSlow": f"audio/{SOPHIE_PASSAGE['id']}_slow.mp3",
        },
        "routinePassage": {
            **{k: v for k, v in ROUTINE_PASSAGE.items() if k != "tts_text"},
            "audioNormal": f"audio/{ROUTINE_PASSAGE['id']}.mp3",
            "audioSlow": f"audio/{ROUTINE_PASSAGE['id']}_slow.mp3",
        },
        "dentistDialogue": DENTIST_DIALOGUE,
        "recallNumbers": [
            {
                **{k: v for k, v in n.items() if k != "tts_text"},
                "audio": f"audio/{n['id']}.mp3",
            }
            for n in RECALL_NUMBERS
        ],
        "timeEarItems": resolved_time_ear,
        "pronTraps": resolved_pron_traps,
        "situations": resolved_situations,
        "roleplays": resolved_roleplays,
        "exercises": resolved_exercises,
        "grammarDrills": resolved_grammar_drills,
        "mockTest": MOCK_TEST,
    }
    data_js_path = WORKBOOK_DIR / "data.js"
    data_js_path.write_text(
        "window.CLASS_03_DATA = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print(f"Built workbook data: {data_js_path} ({data_js_path.stat().st_size / 1024:.1f} KB)")


def main():
    parser = argparse.ArgumentParser(description="Build Class 3 audio, workbook data, .apkg, and optionally sync via AnkiConnect.")
    parser.add_argument("--anki-sync", action="store_true", help="Push deck, 300 MP3s & 150 notes directly to Anki Desktop via AnkiConnect and sync AnkiWeb.")
    parser.add_argument("--anki-only", action="store_true", help="Only run AnkiConnect push + AnkiWeb sync (reuses existing MP3s).")
    parser.add_argument("--no-ankiweb-sync", action="store_true", help="Skip AnkiWeb cloud sync after local AnkiConnect push.")
    args = parser.parse_args()

    validate_data()
    if args.anki_only:
        sync_to_ankiconnect(sync_ankiweb=not args.no_ankiweb_sync)
        print("CLASS 3 ANKICONNECT SYNC SUCCEEDED!")
        return

    (
        jobs,
        resolved_time_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    ) = build_audio_plan()
    total_audio = asyncio.run(generate_all_audio(jobs))
    build_anki_package()
    build_workbook_data_js(
        total_audio,
        resolved_time_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    )
    if args.anki_sync:
        sync_to_ankiconnect(sync_ankiweb=not args.no_ankiweb_sync)
    print("ALL CLASS 3 BUILD STEPS SUCCEEDED!")


if __name__ == "__main__":
    main()
