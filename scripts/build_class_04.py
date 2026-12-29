#!/usr/bin/env python3
"""
Builds all Class 4 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all 150 cards (single-source french_html),
   Emma & Restaurant studios, Quantity & Price Ear Trainer, Pronunciation Trap Soundboard,
   16 situational reflex drills, 4 multi-turn role-plays, 8 self-grading exercises, and
   24 rapid-fire grammar reflex items.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-04/workbook/data.js) for the Interactive Web Workbook.
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from class_04_data import (
    CARDS,
    CATEGORIES,
    EMMA_PASSAGE,
    EXERCISES,
    GRAMMAR_REFLEX_DRILLS,
    MOCK_TEST,
    PRON_TRAPS,
    RESTAURANT_DIALOGUE,
    ROLEPLAYS,
    SHOP_EAR_ITEMS,
    SITUATIONAL_DRILLS,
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

SESSION_DIR = ROOT / "sessions" / "class-04"
WORKBOOK_DIR = SESSION_DIR / "workbook"
AUDIO_DIR = WORKBOOK_DIR / "audio"
ANKI_DIR = SESSION_DIR / "anki"

# Fixed deterministic IDs for genanki (distinct from Classes 1–3 so all 4 decks coexist cleanly!)
MODEL_ID = 1847291044
DECK_ID = 2048917318
MODEL_NAME = "French Class 4 — Real Sentence Mastery (Audio Normal + Slow)"
DECK_NAME = "French Tutoring::Class 04 — Food, Restaurant, Partitives & Verbs"
TAG_PREFIX = "Class04"
GUID_NAMESPACE = "french-learning-class-04"
FILE_STEM = "class-04-french-mastery"


def validate_data():
    validate_cards(CARDS, CATEGORIES)
    card_ids = {c["id"] for c in CARDS}
    seen_texts = set()
    for c in CARDS:
        key = c["french"].strip()
        assert key not in seen_texts, f"Duplicate card sentence on {c['id']}: {key!r}"
        seen_texts.add(key)
    for cid in EMMA_PASSAGE["sentences"]:
        assert cid in card_ids, f"Missing Emma sentence ref {cid}"
    for line in RESTAURANT_DIALOGUE["lines"]:
        assert line["card_id"] in card_ids, f"Missing Restaurant dialogue ref {line['card_id']}"


def build_audio_plan():
    """
    Build all TTS jobs AND exact-text resolved audio mappings so every displayed
    exercise, situational model reply, role-play model reply, pronunciation trap,
    quantity/price ear clip, and rapid-fire grammar drill matches its MP3 verbatim.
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

    def resolve_exact_clip(
        display_text: str,
        voice_code: str,
        fallback_stem: str,
        tts_override: str = None,
        need_slow: bool = True,
    ):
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

    # 2. Emma (Slide 6) full passage (normal + slow)
    emma_spoken = EMMA_PASSAGE.get("tts_text", EMMA_PASSAGE["french"])
    add_job(f"{EMMA_PASSAGE['id']}.mp3", emma_spoken, EMMA_PASSAGE["voice"], "+0%")
    add_job(f"{EMMA_PASSAGE['id']}_slow.mp3", emma_spoken, EMMA_PASSAGE["voice"], SLOW_RATE)

    # 3. Chapter 3 Quantity & Price Ear Trainer (12 market/shop clips, natural + slow)
    resolved_shop_ear = []
    for se in SHOP_EAR_ITEMS:
        spoken = se.get("tts_text", se["french"])
        add_job(f"{se['id']}.mp3", spoken, se["voice"], "+0%")
        add_job(f"{se['id']}_slow.mp3", spoken, se["voice"], SLOW_RATE)
        resolved_shop_ear.append({
            **{k: v for k, v in se.items() if k != "tts_text"},
            "audio": f"audio/{se['id']}.mp3",
            "audioSlow": f"audio/{se['id']}_slow.mp3",
        })

    # 4. Chapter 2 Pronunciation Trap Soundboard (8 clips)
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

    # 5. Situational reflex prompts + exact-text model replies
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

    # 6. Role-play partner turns + exact-text user model replies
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

    # 7. Exercises — exact-text audio for EVERY single item!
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

    # 8. Chapter 6 Rapid-Fire Grammar Reflex Drills (exact-text audio!)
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

    # 9. Validate all mockTest audio_id references exist in planned jobs!
    for idx, mq in enumerate(MOCK_TEST, 1):
        aid = mq.get("audio_id")
        if aid:
            assert f"{aid}.mp3" in job_spec_by_file, f"Mock test Q{idx} references missing audio_id {aid}"

    return (
        jobs,
        resolved_shop_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    )


def build_workbook_data_js(
    total_audio_count,
    resolved_shop_ear,
    resolved_pron_traps,
    resolved_situations,
    resolved_roleplays,
    resolved_exercises,
    resolved_grammar_drills,
):
    WORKBOOK_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "session": "Class 4",
            "date": "29/12",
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
        "restaurantDialogue": RESTAURANT_DIALOGUE,
        "shopEarItems": resolved_shop_ear,
        "pronTraps": resolved_pron_traps,
        "situations": resolved_situations,
        "roleplays": resolved_roleplays,
        "exercises": resolved_exercises,
        "grammarDrills": resolved_grammar_drills,
        "mockTest": MOCK_TEST,
    }
    data_js_path = WORKBOOK_DIR / "data.js"
    data_js_path.write_text(
        "window.CLASS_04_DATA = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print(f"Built workbook data: {data_js_path} ({data_js_path.stat().st_size / 1024:.1f} KB)")


def main():
    args = parse_build_args("Class 4")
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
        print("CLASS 4 ANKICONNECT SYNC SUCCEEDED!")
        return

    (
        jobs,
        resolved_shop_ear,
        resolved_pron_traps,
        resolved_situations,
        resolved_roleplays,
        resolved_exercises,
        resolved_grammar_drills,
    ) = build_audio_plan()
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
    build_workbook_data_js(
        total_audio,
        resolved_shop_ear,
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
            force_media_upload=False,
            changed_media=set(generated_files),
        )
    print("ALL CLASS 4 BUILD STEPS SUCCEEDED!")


if __name__ == "__main__":
    main()
