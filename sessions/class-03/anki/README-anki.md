# Class 3 Anki Deck — Time, Daily Routine, `Aller` & Culture (150 Notes + Native Audio)

## Files in This Folder

- **`class-03-french-mastery.apkg`** — Ready-to-import Anki package containing **150 real France French sentences** and **300 embedded neural audio files** (`fr-FR-DeniseNeural` & `fr-FR-HenriNeural` at both **Natural** speed and **Slow 0.75×** speed).
- **`class-03-french-mastery.tsv`** — UTF-8 tab-separated backup of every note, field, and tag.

## How to Sync or Import into Anki

### Option 1 — Automatic AnkiConnect + AnkiWeb Sync (Default on Build)
With Anki Desktop installed (and AnkiConnect add-on `2055492159` enabled), running `build_class_03.py` pushes all 150 notes + 300 MP3s idempotently and triggers AnkiWeb cloud sync by default (gracefully warning if Anki is offline while still writing `.apkg`/`.tsv`; pass `--no-anki-sync` to skip). To sync existing MP3s without rebuilding audio:
```bash
uv run --with edge-tts --with genanki python3 scripts/build_class_03.py --anki-only
```
*(Existing card scheduling is always preserved and only changed fields are updated.)*

### Option 2 — Offline `.apkg` Import
1. Open **Anki** on macOS (or transfer the `.apkg` to iPhone/iPad/Android).
2. Double-click `class-03-french-mastery.apkg` (or choose **`File → Import...`**).
3. Click **Import** — Anki automatically creates the nested subdeck right alongside Class 1 and Class 2:
   `French Tutoring::Class 03 — Time, Routine, Aller & Culture`
   with all 300 audio clips embedded (100% offline!).

## Card Design (Same Clean Speaking-First Architecture as Classes 1 & 2)

- **Front:** Category badge, Register (`Formal · vous`, `Casual · tu`, `Neutral`, `Spoken`), Real French sentence with target grammar/vocab highlighted, **auto-playing Natural speed audio**, plus a one-click **`👁 Blur / Reveal Text`** button for blind listening drills!
- **Back:** Both **Natural** and **Slow (0.75×)** audio players, natural English translation, **IPA + intuitive sound/liaison cues** (`mars` *MARSS*, `neuf‿heures` *nuh-VUHR*, `nous‿allons` *noo-zah-LOHN*, `au printemps` *oh pran-TAHN*), concise **Grammar & Usage Note**, and a **Live Speaking Reflex** cue.
- Full **Light Mode** & **Dark Mode** support across Anki Desktop, AnkiMobile, and AnkiDroid.

## Recommended Settings for Your 7-Day Sprint (~2 hrs/day)

- **New cards/day:** `30` (unlocks all 150 Class 3 cards across Days 1–5; Days 6–7 = 100% review consolidation alongside your Class 1 & Class 2 reviews!)
- **Maximum reviews/day:** `9999`
- **FSRS:** Keep **ON** (`Desired Retention: 0.90`).
- **How to study each card:** Listen first → **speak the French sentence OUT LOUD** matching rhythm & liaison → flip to verify meaning & listen to the Slow (0.75×) clip whenever a liaison or vowel surprises you.

## Tag Structure (`Class03::...`)

| Tag | Cards | Focus |
|---|---|---|
| `Class03::01_Class2_Recall_Warmup` | 15 | Slides 2–9 recall exercises (incl. Sophie's full text & numbers 61–100) |
| `Class03::02_Days_Months_Seasons_Dates` | 15 | Days, months (`mars`, `août`), seasons, dates (`le premier`) & birthdays |
| `Class03::03_Telling_Time_12h_24h` | 16 | 12h (`et quart / et demie / moins le quart / midi / minuit`) & 24h schedules |
| `Class03::04_Daily_Routine_Frequency` | 16 | Routine verbs, `tôt/tard`, frequency ladder (`ne… jamais`) & Slide 15 passage |
| `Class03::05_Schedule_QA_Appointments` | 12 | Slide 16 schedule Q&A & Slide 17 dentist appointment dialogue |
| `Class03::06_Aller_Futur_Proche` | 16 | Irregular `aller`, `futur proche`, negative `ne vais pas`, future markers |
| `Class03::07_Places_Countries_Prepositions` | 16 | `au / à la / à l' / aux`, cities (`à`), countries (`en/au/aux`) & `venir de/du/des` |
| `Class03::08_Reflexive_Verbs_Pronominaux` | 15 | `se lever`, `se coucher`, `s'appeler`, `se reposer`, `m'/t'/s'`, negation & futur proche |
| `Class03::09_Time_Prepositions_Habits` | 15 | `à + heure`, `le lundi` vs `lundi`, `en + mois/saison` vs `au printemps`, `de… à…`, `tous les jours` |
| `Class03::10_French_Culture_Real_Life` | 14 | 35h week, 5 weeks leave, Sunday/Monday closures, `l'apéro`, `métro, boulot, dodo`, 11 holidays |
