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

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import class_03_data as data
from class_build import ClassBuild

BUILD = ClassBuild(
    number=3,
    data=data,
    date="27/12",
    # Fixed deterministic IDs for genanki; never change them after the first import.
    model_id=1847291043,
    deck_id=2048917317,
    deck_title="Time, Routine, Aller & Culture",
    sections=lambda plan: {
        "sophie": plan.passage(data.SOPHIE_PASSAGE),
        "routinePassage": plan.passage(data.ROUTINE_PASSAGE),
        "dentistDialogue": plan.dialogue(data.DENTIST_DIALOGUE),
        "recallNumbers": plan.numbers(data.RECALL_NUMBERS),
        "timeEarItems": plan.ear_items(data.TIME_EAR_ITEMS),
        "pronTraps": plan.pron_traps(data.PRON_TRAPS),
    },
)

if __name__ == "__main__":
    BUILD.main()
