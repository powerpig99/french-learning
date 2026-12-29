# Class 4 Anki Deck — Food, Restaurant, Partitives & Verbs (150 Notes + Native Audio)

## Files in This Folder

- **`class-04-french-mastery.apkg`** — Ready-to-import Anki package containing **150 real France French sentences** and **300 embedded neural audio files** (`fr-FR-DeniseNeural` & `fr-FR-HenriNeural` at both **Natural** speed and **Slow 0.75×** speed).
- **`class-04-french-mastery.tsv`** — UTF-8 tab-separated backup of every note, field, and tag.

## How to Sync or Import into Anki

### Option 1 — Automatic AnkiConnect + AnkiWeb Sync (Default on Build)
With Anki Desktop installed (and AnkiConnect add-on `2055492159` enabled), running `build_class_04.py` pushes all 150 notes + 300 MP3s idempotently and triggers AnkiWeb cloud sync by default (gracefully warning if Anki is offline while still writing `.apkg`/`.tsv`; pass `--no-anki-sync` to skip). To sync existing MP3s without rebuilding audio:
```bash
uv run --with edge-tts --with genanki python3 scripts/build_class_04.py --anki-only
```
*(Existing card scheduling is always preserved and only changed fields are updated.)*

### Option 2 — Offline `.apkg` Import
1. Open **Anki** on macOS (or transfer the `.apkg` to iPhone/iPad/Android).
2. Double-click `class-04-french-mastery.apkg` (or choose **`File → Import...`**).
3. Click **Import** — Anki automatically creates the nested subdeck right alongside Classes 1–3:
   `French Tutoring::Class 04 — Food, Restaurant, Partitives & Verbs`
   with all 300 audio clips embedded (100% offline!).

## Card Design (Same Clean Speaking-First Architecture as Classes 1–3)

- **Front:** Category badge, Register (`Formal · vous`, `Casual · tu`, `Neutral`, `Spoken`), Real French sentence with target grammar/vocab highlighted, **auto-playing Natural speed audio**, plus a one-click **`👁 Blur / Reveal Text`** button for blind listening drills!
- **Back:** Both **Natural** and **Slow (0.75×)** audio players, natural English translation, **IPA + intuitive sound/liaison cues** (`des œufs` *day-ZUH*, `ils prennent` *eel PREN*, `ils boivent` *eel BWAHV*, `bon appétit` *bon-nah-pay-TEE*), concise **Grammar & Usage Note**, and a **Live Speaking Reflex** cue.
- Full **Light Mode** & **Dark Mode** support across Anki Desktop, AnkiMobile, and AnkiDroid.

## Recommended Settings for Your 7-Day Sprint (~2 hrs/day)

- **New cards/day:** `30` (unlocks all 150 Class 4 cards across Days 1–5; Days 6–7 = 100% review consolidation alongside your Class 1–3 reviews!)
- **Maximum reviews/day:** `9999`
- **FSRS:** Keep **ON** (`Desired Retention: 0.90`).
- **How to study each card:** Listen first → **speak the French sentence OUT LOUD** matching rhythm & liaison → flip to verify meaning & listen to the Slow (0.75×) clip whenever a silent ending or stem shift surprises you.

## Tag Structure (`Class04::...`)

| Tag | Cards | Focus |
|---|---|---|
| `Class04::01_Class3_Recall_Warmup` | 15 | Slides 2–7 recall exercises (incl. Emma's full passage, `aller`, `futur proche`, prepositions & time) |
| `Class04::02_Food_Drinks_Vocab` | 16 | Slides 8–9 all aliments & boissons (incl. `un œuf` vs `des œufs`, `eau plate / gazeuse`, containers) |
| `Class04::03_Meals_Tastes_Hunger` | 14 | Slide 10: 4 meals, `l'entrée / plat / dessert`, `avoir faim / soif`, tastes (`sucré / salé / épicé / amer`) |
| `Class04::04_Shopping_Quantities_Prices` | 16 | Slide 11: 4 shops, quantities + `de / d'` (NEVER `des`!), `beaucoup / peu / pas de`, asking prices |
| `Class04::05_Ordering_Restaurant_Roleplay` | 18 | Slides 12–15: Client & Serveur phrases, Slide 14 full role-play & Slide 15 *bœuf bourguignon* |
| `Class04::06_Partitive_Articles_Negation` | 16 | Slide 16: `du / de la / de l' / des`, negation `pas de / d'` & general-taste `le / la / les` contrast |
| `Class04::07_Verb_Prendre_Family` | 14 | Slide 17: all 6 forms of `prendre` (`il prend` vs `ils prennent`) + `apprendre / comprendre` |
| `Class04::08_Verb_Boire_Politeness` | 15 | Slides 18–19: all 6 forms of `boire` (`nous buvons / ils boivent`) + `je voudrais` politeness |
| `Class04::09_Il_Y_A_Existence_Fridge` | 13 | Slide 20: invariable `Il y a` (sing. & plural!), negative `Il n'y a pas de / d'` & fridge/market checks |
| `Class04::10_French_Food_Culture` | 13 | Slide 21: baguette at every meal, free `carafe d'eau`, course order, `service compris`, markets & feasts |
