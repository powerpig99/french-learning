#!/usr/bin/env python3
"""
Builds all Class 3 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies,
   role-play models, pronunciation traps, time ear trainer clips, and rapid-fire grammar reflex drills.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-03/workbook/data.js) for the Interactive Web Workbook.
"""

import asyncio
import json
import sys
from pathlib import Path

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
from tutoring_common import (
    SLOW_RATE,
    build_anki_package as build_shared_anki_package,
    generate_all_audio,
    parse_build_args,
    sync_to_ankiconnect,
)

SESSION_DIR = ROOT / "sessions" / "class-03"
WORKBOOK_DIR = SESSION_DIR / "workbook"
AUDIO_DIR = WORKBOOK_DIR / "audio"
ANKI_DIR = SESSION_DIR / "anki"

# Fixed deterministic IDs for genanki (distinct from Class 1 & Class 2 so all 3 decks coexist cleanly!)
MODEL_ID = 1847291043
DECK_ID = 2048917317
MODEL_NAME = "French Class 3 — Real Sentence Mastery (Audio Normal + Slow)"
DECK_NAME = "French Tutoring::Class 03 — Time, Routine, Aller & Culture"
TAG_PREFIX = "Class03"
GUID_NAMESPACE = "french-learning-class-03"
FILE_STEM = "class-03-french-mastery"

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
    args = parse_build_args("Class 3")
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
    total_audio, newly_generated = asyncio.run(generate_all_audio(jobs, AUDIO_DIR, prepare_tts_text))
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
    build_workbook_data_js(
        total_audio,
        resolved_time_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    )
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
            force_media_upload=newly_generated > 0,
        )
    print("ALL CLASS 3 BUILD STEPS SUCCEEDED!")


if __name__ == "__main__":
    main()
