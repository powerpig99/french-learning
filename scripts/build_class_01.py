#!/usr/bin/env python3
"""
Builds all Class 1 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies, and role-plays.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-01/workbook/data.js) for the Interactive Web Workbook.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import class_01_data as data
from class_build import ClassBuild

BUILD = ClassBuild(
    number=1,
    data=data,
    date="17/12",
    # Fixed deterministic IDs for genanki; never change them after the first import.
    model_id=1847291041,
    deck_id=2048917315,
    deck_title="Real Sentence Mastery",
    sections=lambda plan: {
        "emma": plan.passage(data.EMMA_PASSAGE),
        "numbers": plan.numbers(data.NUMBERS_0_99),
    },
    extra={"verbDrills": data.VERB_DRILLS},
    # Hub card on index.html (`code` and *emphasis* markup).
    hub_badge='17/12',
    hub_title='Survival Phrases, Introductions, Numbers (0–99), Core Grammar & Culture',
    hub_summary=(
        "A calm, single-column linear workbook following the exact lesson flow from Class 1: *Today's "
        'Plan (Day 1–7)* launcher, 7 guided chapters (*Learn → Listen & Shadow → Practice Now*), '
        'situational tutor simulator, number ear trainer, Part IV self-grading exercises, personal bio '
        'builder, and a quiet searchable audio reference index.'
    ),
    hub_notes_label='Original Notes Transcription',
)

if __name__ == "__main__":
    BUILD.main()
