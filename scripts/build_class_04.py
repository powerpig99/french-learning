#!/usr/bin/env python3
"""
Builds all Class 4 deliverables:
1. Native Metropolitan France French neural MP3 audio (fr-FR-DeniseNeural & fr-FR-HenriNeural)
   at both Natural speed and Slow (0.75x / -25%) speed using edge-tts.
   Enforces exact-text audio bindings across all session cards (single-source french_html),
   Emma & Restaurant studios, Quantity & Price Ear Trainer, Pronunciation Trap Soundboard,
   16 situational reflex drills, 4 multi-turn role-plays, 8 self-grading exercises, and
   24 rapid-fire grammar reflex items.
2. Ready-to-import Anki package (.apkg) + .tsv backup AND default-on AnkiConnect + AnkiWeb sync.
3. Structured JavaScript dataset (sessions/class-04/workbook/data.js) for the Interactive Web Workbook.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import class_04_data as data
from class_build import ClassBuild

BUILD = ClassBuild(
    number=4,
    data=data,
    date="29/12",
    # Fixed deterministic IDs for genanki; never change them after the first import.
    model_id=1847291044,
    deck_id=2048917318,
    deck_title="Food, Restaurant, Partitives & Verbs",
    sections=lambda plan: {
        "emma": plan.passage(data.EMMA_PASSAGE),
        "restaurantDialogue": plan.dialogue(data.RESTAURANT_DIALOGUE),
        "shopEarItems": plan.ear_items(data.SHOP_EAR_ITEMS),
        "pronTraps": plan.pron_traps(data.PRON_TRAPS),
    },
    # Hub card on index.html (`code` and *emphasis* markup).
    hub_badge='Cours 4',
    hub_title='Food & Drinks, Market Quantities, Restaurant Ordering, Partitives, `Prendre`, `Boire` & `Il y a`',
    hub_summary=(
        'Follows all 25 slides of *Cours de français 4* in order: Class 3 recall warm-up (Ex. 1–6 + Emma '
        'audio studio), food/drinks/meals & tastes (`un œuf` vs. `des œufs` & Meal Builder), Quantity & '
        "Price Ear Trainer (`toujours de / d'`), restaurant Client/Serveur dialogue studio + *bœuf "
        "bourguignon* + Bistro Order Builder, partitives (`du / de la / de l' / des` → `pas de`) & "
        'invariable `Il y a`, `prendre` & `boire` + polite `je voudrais`, Part IV exercises, French '
        'dining culture, 4 immersion role-plays, and a 16-question Class 4 mastery mock test.'
    ),
    hub_notes_label='Original Slides Transcription',
)

if __name__ == "__main__":
    BUILD.main()
