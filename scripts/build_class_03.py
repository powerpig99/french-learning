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
    # Hub card on index.html (`code` and *emphasis* markup).
    hub_badge='Cours 3',
    hub_title='Dates, 12h/24h Time, Daily Routine, `Aller` & `Futur Proche`, Reflexives & Culture',
    hub_summary=(
        'Follows all 25 slides of *Cours de français 3* in order: Class 2 recall warm-up (Ex. 1–8 + '
        'Sophie audio studio), days/months/seasons/dates (`le premier`, `mars`, `août` + Birthday '
        'Builder), 12h & 24h Clock Ear Trainer, daily routine studio + Routine Builder + Dentist phone '
        'dialogue, `aller` & `futur proche`, places/countries (`au / en / aux / du / des`), reflexive '
        'verbs, time prepositions (`au printemps`, `le lundi` vs `lundi`), French culture, 4 immersion '
        'role-plays, and a 16-question Class 4 mock test.'
    ),
    hub_notes_label='Original Slides Transcription',
)

if __name__ == "__main__":
    BUILD.main()
