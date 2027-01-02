#!/usr/bin/env python3
"""
Builds all Class 2 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all cards, exercises, situational replies,
   role-play models, pronunciation traps, and rapid-fire grammar reflex drills.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-02/workbook/data.js) for the Interactive Web Workbook.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import class_02_data as data
from class_build import ClassBuild

BUILD = ClassBuild(
    number=2,
    data=data,
    date="22/12",
    # Fixed deterministic IDs for genanki; never change them after the first import.
    model_id=1847291042,
    deck_id=2048917316,
    deck_title="Family, Tastes & Grammar",
    sections=lambda plan: {
        "lucas": plan.passage(data.LUCAS_PASSAGE),
        "catherine": plan.passage(data.CATHERINE_PASSAGE),
        "recallNumbers": plan.numbers(data.RECALL_NUMBERS),
        "earPairs": plan.ear_pairs(data.EAR_PAIRS),
        "pronTraps": plan.pron_traps(data.PRON_TRAPS),
    },
)

if __name__ == "__main__":
    BUILD.main()
