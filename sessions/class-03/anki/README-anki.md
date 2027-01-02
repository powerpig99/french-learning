# Class 3 Anki Deck — Time, Daily Routine, `Aller` & Culture (110 Notes + Native Audio)

## Files in This Folder

- **`class-03-french-mastery.apkg`** — Ready-to-import Anki package containing **110 real France French sentences** and **220 embedded neural audio files** (`fr-FR-DeniseNeural` & `fr-FR-HenriNeural` at both **Natural** speed and **Slow 0.75×** speed).
- **`class-03-french-mastery.tsv`** — UTF-8 tab-separated backup of every note, field, and tag.

## How to Sync or Import into Anki

### Option 1 — Automatic AnkiConnect + AnkiWeb Sync (Default on Build)
With Anki Desktop installed (and AnkiConnect add-on `2055492159` enabled), running `build_class_03.py` pushes all 110 notes + 220 MP3s idempotently and triggers AnkiWeb cloud sync by default (gracefully warning if Anki is offline while still writing `.apkg`/`.tsv`; pass `--no-anki-sync` to skip). To sync existing MP3s without rebuilding audio:
```bash
uv run --with edge-tts --with genanki python3 scripts/build_class_03.py --anki-only
```
*(Existing card scheduling is always preserved and only changed fields are updated.)*

### Option 2 — Offline `.apkg` Import
1. Open **Anki** on macOS (or transfer the `.apkg` to iPhone/iPad/Android).
2. Double-click `class-03-french-mastery.apkg` (or choose **`File → Import...`**).
3. Click **Import** — Anki automatically creates the nested subdeck right alongside Class 1 and Class 2:
   `French Tutoring::Class 03 — Time, Routine, Aller & Culture`
   with all 220 audio clips embedded (100% offline!).

## Card Design (3 Card Types per Note: Recognition + Dictation + Production)

Every note generates **3 cards** (`110` notes → `330` cards total):

1. **Card 1 — `Recognition & Listening (FR → EN)`:** Category badge, Register (`Formal · vous`, `Casual · tu`, `Neutral`, `Spoken`), real French sentence with target grammar/vocab highlighted, **auto-playing Natural speed audio**, plus a one-click **`👁 Blur / Reveal Text`** button for blind listening drills. Back adds **Slow (0.75×)** audio, English, IPA/liaison cues (`mars` *MARSS*, `neuf‿heures` *nuh-VUHR*, `nous‿allons` *noo-zah-LOHN*, `au printemps` *oh pran-TAHN*), Grammar Note, and Speaking Reflex.
2. **Card 2 — `Dictation (Audio → Type FR)`:** Auto-plays **Natural** speed audio with native **`{{type:French}}`**, a clickable **French accent & symbol bar** (`é è ê ë à â ç î ï ô ù û ü œ ' « » — →` + `⇧` uppercase toggle; auto-hides on iOS), and an optional **`💡 English Hint`** toggle. Back shows the color-coded character diff (differences only in capitalization, punctuation or spacing, and a space for a hyphen, count as correct; accents still matter), **Slow (0.75×)** audio, highlighted French, English, IPA/liaison, Grammar, and Speaking Reflex.
3. **Card 3 — `Production (EN → Type FR)`:** Shows the **English** prompt + Register (`vous` vs. `tu`) with **`{{type:French}}`** and the French accent bar. Back shows the color-coded character diff (differences only in capitalization, punctuation or spacing, and a space for a hyphen, count as correct; accents still matter), highlighted French, **Natural** & **Slow (0.75×)** audio, IPA/liaison, Grammar, and Speaking Reflex.
- Full **Light Mode** & **Dark Mode** support across Anki Desktop, AnkiWeb, AnkiMobile, and AnkiDroid.

## Recommended Settings for Your 7-Day Sprint (~2 hrs/day)

- **New cards/day:** `22` (unlocks all 110 Class 3 cards across Days 1–5; Days 6–7 = 100% review consolidation alongside your Class 1 & Class 2 reviews!)
- **Maximum reviews/day:** `9999`
- **FSRS:** Keep **ON** (`Desired Retention: 0.90`).
- **How to study each card:** Listen first → **speak the French sentence OUT LOUD** matching rhythm & liaison → flip to verify meaning & listen to the Slow (0.75×) clip whenever a liaison or vowel surprises you.

## Tag Structure (`Class03::...`)

| Tag | Cards | Focus |
|---|---|---|
| `Class03::01_Class2_Recall_Warmup` | 10 | Sophie's full text (incl. `drôle`) + 61–100 number traps (`quatre-vingt-un`) |
| `Class03::02_Days_Months_Seasons_Dates` | 11 | Days, months (`mars`, `août`), seasons, dates (`le premier`) & birthdays |
| `Class03::03_Telling_Time_12h_24h` | 14 | 12h (`et quart / et demie / moins le quart / midi / minuit`) & 24h schedules |
| `Class03::04_Daily_Routine_Frequency` | 14 | Routine verbs, `tôt/tard`, frequency ladder (`ne… jamais`) & Slide 15 passage |
| `Class03::05_Schedule_QA_Appointments` | 11 | Slide 16 schedule Q&A & Slide 17 dentist appointment dialogue |
| `Class03::06_Aller_Futur_Proche` | 11 | Irregular `aller`, `futur proche`, negative `ne vais pas`, future markers |
| `Class03::07_Places_Countries_Prepositions` | 11 | `au / à la / à l' / aux`, cities (`à`), countries (`en/au/aux`) & `venir de/du/des` |
| `Class03::08_Reflexive_Verbs_Pronominaux` | 9 | `se lever`, `se coucher`, `se reposer`, negation & futur proche |
| `Class03::09_Time_Prepositions_Habits` | 8 | `à + heure`, `le lundi` vs `lundi`, `en + mois/saison` vs `au printemps`, `de… à…`, `tous les jours` |
| `Class03::10_French_Culture_Real_Life` | 11 | 35h week, 5 weeks leave, Sunday/Monday closures, `l'apéro`, `métro, boulot, dodo`, 11 holidays |
