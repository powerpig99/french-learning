#!/usr/bin/env python3
"""
Builds all Class 1 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies, and role-plays.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-01/workbook/data.js) for the Interactive Web Workbook.
"""

import asyncio
import json
import sys
from pathlib import Path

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
from tutoring_common import (
    SLOW_RATE,
    build_anki_package as build_shared_anki_package,
    generate_all_audio,
    parse_build_args,
    prepare_tts_text,
    sync_to_ankiconnect,
    validate_cards,
)

SESSION_DIR = ROOT / "sessions" / "class-01"
WORKBOOK_DIR = SESSION_DIR / "workbook"
AUDIO_DIR = WORKBOOK_DIR / "audio"
ANKI_DIR = SESSION_DIR / "anki"

# Fixed deterministic IDs for genanki so future re-imports cleanly update notes
MODEL_ID = 1847291041
DECK_ID = 2048917315
MODEL_NAME = "French Class 1 — Real Sentence Mastery (Audio Normal + Slow)"
DECK_NAME = "French Tutoring::Class 01 — Real Sentence Mastery"
TAG_PREFIX = "Class01"
GUID_NAMESPACE = "french-learning-class-01"
FILE_STEM = "class-01-french-mastery"

# Shared TTS liaison & pause normalization lives in tutoring_common.prepare_tts_text()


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

    def resolve_exact_clip(text: str, voice_code: str, fallback_stem: str, tts_override: str = None, need_slow: bool = True):
        """Reuse an existing CARDS clip ONLY when french text matches verbatim and no tts_override is set."""
        clean = text.strip()
        if not tts_override:
            exact = card_by_exact_text.get(clean)
            if exact is not None:
                norm_fn = f"{exact['id']}.mp3"
                slow_fn = f"{exact['id']}_slow.mp3"
                return norm_fn, slow_fn, exact["french"]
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

    # 2. Emma's full read-aloud passage (normal + slow)
    emma_spoken = EMMA_PASSAGE.get("tts_text", EMMA_PASSAGE["french"])
    add_job(f"{EMMA_PASSAGE['id']}.mp3", emma_spoken, EMMA_PASSAGE["voice"], "+0%")
    add_job(f"{EMMA_PASSAGE['id']}_slow.mp3", emma_spoken, EMMA_PASSAGE["voice"], SLOW_RATE)

    # 3. All 100 numbers 0-99
    for num in NUMBERS_0_99:
        add_job(f"{num['id']}.mp3", num.get("tts_text", num["word"]), num["voice"], "+0%")

    # 4. Situational reflex prompts + exact-text model replies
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

    # 5. Role-play partner turns + exact-text user model replies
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

    # 6. Exercises — exact-text audio for EVERY item['full']!
    resolved_exercises = {}
    for ex_key, ex in EXERCISES.items():
        items_out = []
        for idx, item in enumerate(ex["items"], 1):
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

    # 7. Validate all mockTest audio_id references exist in planned jobs!
    for idx, mq in enumerate(MOCK_TEST, 1):
        aid = mq.get("audio_id")
        if aid:
            assert f"{aid}.mp3" in job_text_by_file, f"Mock test Q{idx} references missing audio_id {aid}"

    return jobs, resolved_situations, resolved_roleplays, resolved_exercises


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
                **{k: v for k, v in c.items() if k != "tts_text"},
                "audioNormal": f"audio/{c['id']}.mp3",
                "audioSlow": f"audio/{c['id']}_slow.mp3",
            }
            for c in CARDS
        ],
        "emma": {
            **{k: v for k, v in EMMA_PASSAGE.items() if k != "tts_text"},
            "audioNormal": f"audio/{EMMA_PASSAGE['id']}.mp3",
            "audioSlow": f"audio/{EMMA_PASSAGE['id']}_slow.mp3",
        },
        "numbers": [
            {
                **{k: v for k, v in n.items() if k != "tts_text"},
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


def validate_data():
    validate_cards(CARDS, CATEGORIES)
    card_ids = {c["id"] for c in CARDS}
    for cid in EMMA_PASSAGE["sentences"]:
        assert cid in card_ids, f"Missing Emma sentence ref {cid}"


def main():
    args = parse_build_args("Class 1")
    validate_data()
    if args.anki_only:
        sync_to_ankiconnect(
            cards=CARDS,
            categories=CATEGORIES,
            audio_dir=AUDIO_DIR,
            model_name=MODEL_NAME,
            deck_name=DECK_NAME,
            tag_prefix=TAG_PREFIX,
            sync_ankiweb=not args.no_ankiweb_sync,
            strict=True,
        )
        print("CLASS 1 ANKICONNECT SYNC SUCCEEDED!")
        return

    jobs, resolved_situations, resolved_roleplays, resolved_exercises = build_audio_plan()
    manifest_path = ROOT / "scripts" / "audio_manifests" / f"{FILE_STEM}.json"
    total_audio, generated_files = asyncio.run(
        generate_all_audio(jobs, AUDIO_DIR, prepare_tts_text, manifest_path=manifest_path)
    )
    build_shared_anki_package(
        cards=CARDS,
        categories=CATEGORIES,
        audio_dir=AUDIO_DIR,
        anki_dir=ANKI_DIR,
        model_id=MODEL_ID,
        deck_id=DECK_ID,
        model_name=MODEL_NAME,
        deck_name=DECK_NAME,
        tag_prefix=TAG_PREFIX,
        guid_namespace=GUID_NAMESPACE,
        file_stem=FILE_STEM,
    )
    build_workbook_data_js(total_audio, resolved_situations, resolved_roleplays, resolved_exercises)
    if not args.no_anki_sync:
        sync_to_ankiconnect(
            cards=CARDS,
            categories=CATEGORIES,
            audio_dir=AUDIO_DIR,
            model_name=MODEL_NAME,
            deck_name=DECK_NAME,
            tag_prefix=TAG_PREFIX,
            sync_ankiweb=not args.no_ankiweb_sync,
            strict=False,
            force_media_upload=False,
            changed_media=set(generated_files),
        )
    print("ALL CLASS 1 BUILD STEPS SUCCEEDED!")


if __name__ == "__main__":
    main()
