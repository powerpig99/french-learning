# French Learning Companion

> 🌐 **Live Interactive Site:** [powerpig99.github.io/french-learning](https://powerpig99.github.io/french-learning/)

A structured, multi-session workspace for in-person French tutoring sessions, daily speaking/listening drills, and Anki spaced repetition — designed to complement daily Duolingo practice with real spoken reflexes and native Metropolitan France neural audio.

## Repository Structure

```text
french-learning/
├── index.html                                 # Course Hub landing page (GitHub Pages root)
├── README.md
├── .github/
│   └── workflows/
│       ├── checks.yml                         # Class data, generated files & audio checks (gates deploy)
│       ├── media-checks.yml                   # Non-blocking media guide checks; optional media-track pytest
│       └── deploy.yml                         # GitHub Pages static deployment workflow
├── scripts/
│   ├── tutoring_common.py                     # Shared card derivation/HTML validation, Edge-TTS + compact hash manifests, genanki & default-on AnkiConnect sync
│   ├── audio_manifests/                       # Compact sha256[:16] TTS spec manifests for automatic stale-MP3 invalidation across Classes 1–4 & Media Notes
│   ├── class_build.py                         # Shared class build pipeline (audio plan, .apkg, data.js, sync)
│   ├── class_checks.py                        # Quiz validation, including leaked-answer detection
│   ├── check_site.py                          # Read-only site validation used by CI
│   ├── build_search_index.py                  # Cross-site search index generator (run at deploy time)
│   ├── class_01_data.py                       # Class 1 structured phrase, drill & quiz source data
│   ├── build_class_01.py                      # Class 1 build config (IDs + class-specific sections)
│   ├── class_02_data.py                       # Class 2 structured phrase, drill & quiz source data
│   ├── build_class_02.py                      # Class 2 build config (IDs + class-specific sections)
│   ├── class_03_data.py                       # Class 3 structured phrase, drill & quiz source data
│   ├── build_class_03.py                      # Class 3 build config (IDs + class-specific sections)
│   ├── class_04_data.py                       # Class 4 structured phrase, drill & quiz source data
│   ├── build_class_04.py                      # Class 4 build config (IDs + class-specific sections)
│   ├── media_lupin_s01e01_data.py             # Public Media Immersion notes sources (25 Lupin S01–S04 + 6 Not a ToE #528–#530 podcasts)
│   ├── media_notes_quality.py                 # Quiz balance check, level tags, reduction detection & advisories
│   ├── media_levels.json                      # Stored approximate CEFR levels for media vocab & grammar
│   └── build_media_notes.py                   # Media Immersion neural audio + manifest-backed workbook data builder
├── media-notes/
│   ├── assets/                                # Shared Media Immersion Notes stylesheet & app shell
│   ├── catalog.js                             # Auto-generated guide catalog rendered dynamically by index.html
│   ├── lupin-s01e01/ … lupin-s04e08/          # 25 public full-episode Lupin S01–S04 study workbooks + neural MP3s
│   └── not-a-toe-5{28,29,30}-{deep-dive,immersive}/ # 6 public Not a ToE Posts #528–#530 French podcast study workbooks + neural MP3s
├── media-track/                               # Local-first TV/Movie Immersion pipeline (episodes/ gitignored & excluded from Pages)
│   └── src/fr_media/                          # tts_text.py & anki_typing.py are shared with scripts/ (TTS patches, Anki typing bar)
└── sessions/
    ├── assets/                                # Shared workbook engine, stylesheet, hub script & generated class catalog
    ├── class-01/                              # 17/12 — Class 1 (Survival, Intro, Numbers 0–99, Grammar & Culture)
    │   ├── 00-original-notes-transcription.md # Exact transcription of all 6 handwritten pages
    │   ├── 01-study-guide.md                  # Full study guide with IPA, liaison cues & micro-gaps filled
    │   ├── 02-7-day-prep-plan.md              # 7-day prep roadmap (~2 hrs/day + Duolingo)
    │   ├── workbook/                          # Interactive Guided Web Workbook + 420 neural MP3s
    │   └── anki/                              # Ready-to-import .apkg (106 notes + 212 audio) & .tsv
    ├── class-02/                              # Cours 2 — Class 2 (Recall, Family, Descriptions, Tastes, Articles, Plurals, Possessives & pas de)
    │   ├── 00-original-notes-transcription.md # Faithful transcription of all 22 slides
    │   ├── 01-study-guide.md                  # Full study guide with IPA, ear traps & complete answer keys
    │   ├── 02-7-day-prep-plan.md              # 7-day Class 2 → Class 3 prep plan
    │   ├── workbook/                          # Interactive Guided Web Workbook + 396 neural MP3s
    │   └── anki/                              # Ready-to-import .apkg (95 notes + 190 audio) & .tsv
    ├── class-03/                              # Cours 3 — Class 3 (Dates, 12h/24h Time, Daily Routine, Aller & Futur Proche, Places/Countries, Reflexives & Culture)
    │   ├── 00-original-notes-transcription.md # Faithful transcription of all 25 slides
    │   ├── 01-study-guide.md                  # Full study guide with IPA, ear traps & complete answer keys
    │   ├── 02-7-day-prep-plan.md              # 7-day Class 3 → Class 4 prep plan
    │   ├── workbook/                          # Interactive Guided Web Workbook + 460 neural MP3s
    │   └── anki/                              # Ready-to-import .apkg (110 notes + 220 audio) & .tsv
    └── class-04/                              # Cours 4 — Class 4 (Food & Drinks, Quantities + de, Restaurant Ordering, Partitives, Prendre, Boire, Il y a & Culture)
        ├── 00-original-notes-transcription.md # Faithful transcription of all 25 slides
        ├── 01-study-guide.md                  # Full study guide with IPA, ear traps & complete answer keys
        ├── 02-7-day-prep-plan.md              # 7-day Class 4 pre-session & mastery prep plan
        ├── workbook/                          # Interactive Guided Web Workbook + 450 neural MP3s
        └── anki/                              # Ready-to-import .apkg (112 notes + 224 audio) & .tsv
```

## Quick Start (Classes 1–4)

1. **Open the Interactive Web Workbooks:**
   Visit **[powerpig99.github.io/french-learning](https://powerpig99.github.io/french-learning/)** online, or preview locally over HTTP with `uv run --directory media-track fr-pipe serve --open` (`http://127.0.0.1:8766/index.html` — avoids macOS Safari `file://` sandbox restrictions and also exposes private local Episode Workbooks).
   - **Class 1 (`sessions/class-01/workbook/`):** Survival phrases, greetings, self-introduction, numbers 0–99 ear trainer, spoken Q&A, `être`/`avoir`/`-er`/`ne…pas`, French etiquette, and 420 exact-text neural MP3s.
   - **Class 2 (`sessions/class-02/workbook/`):** Class 1 recall exercises (Slides 2–8 + Lucas audio studio), family & relationship status (`femme` / `fils` trap soundboard), Catherine model & 2-person family builder, likes/dislikes & intensity builder, singular-vs-plural audio ear trainer, articles, possessives (`mon amie`), `pas de` vs. `pas le`, rapid-fire grammar reflex drill, 4 immersion role-plays, and 396 exact-text neural MP3s.
   - **Class 3 (`sessions/class-03/workbook/`):** Class 2 recall exercises (Slides 2–9 + Sophie audio studio), days/months/seasons/dates (`le premier`, `mars`, `août`, Birthday Builder), 12h & 24h Clock Ear Trainer, daily routine studio + Routine Builder + Dentist appointment dialogue, `aller` & `futur proche`, places/countries (`au / en / aux / du / des`), reflexive verbs, time prepositions (`au printemps`, `le lundi` vs `lundi`), rapid-fire grammar reflex drill, French culture (`35h`, `l'apéro`, `métro, boulot, dodo`, 11 public holidays), 4 immersion role-plays, and 460 exact-text neural MP3s.
   - **Class 4 (`sessions/class-04/workbook/`):** Class 3 recall exercises (Slides 2–7 + Emma audio studio), food/drinks/meals & tastes (`un œuf` vs `des œufs`, `du bœuf` vs `des bœufs`, Meal & Taste Builder), shopping & quantities (`toujours de / d'`, Quantity & Price Ear Trainer), restaurant Client/Serveur dialogue studio + *bœuf bourguignon* + Bistro Order Builder, partitives (`du / de la / de l' / des` → `pas de`) & invariable `Il y a`, `prendre` & `boire` + polite `je voudrais`, Part IV exercises, rapid-fire grammar reflex drill, French dining culture (`baguette`, free `carafe d'eau`, course order, `service compris`, local markets), 4 immersion role-plays, and 450 exact-text neural MP3s.
   - **Media Immersion Notes (`media-notes/`):** 31 public study guides — 25 copyright-safe *Lupin* Seasons 1–4 (`S01E01`–`S04E08`) guides (1,500 unique expressions, 5,670 MP3s) plus 6 own-authored *Not a ToE* Posts #528–#530 French podcast guides (`not-a-toe-5{28,29,30}-{deep-dive,immersive}`: 240 unique expressions, 36 grammar pillars, 60 conceptual/idiom notes, 976 neural MP3s), paired locally with audio-only `media-track/` Episode Workbooks and 3-mode Anki cards (`French::MediaImmersion::Not a ToE`: Recognition, Dictation & EN → FR Production).
   - Drill scores and mastery progress save automatically in browser `localStorage` and stay in sync across tabs. Use **Export / Import progress** on the hub to back it up or move it.
   - **Review Missed:** answers missed in exercises, drills and mock tests collect in a review queue in each workbook. Only the first attempt at an exercise or true/false item is scored, and mock-test options are shuffled on every attempt.
   - **Shortcuts:** `P` play, `R` reveal, `N` next, `1`–`4` choose, `/` search.

2. **Sync or Import the Anki Decks (3 Card Types per Note):**
   - Each tutoring note generates **3 cards**: (1) **`Recognition & Listening (FR → EN)`** with Natural/Slow audio & Blur/Reveal, (2) **`Dictation (Audio → Type FR)`** with native `{{type:French}}`, clickable French accent & symbol bar (`é è ê ë à â ç î ï ô ù û ü œ ' « » — →` + `⇧` uppercase toggle; auto-hides on iOS), and optional English hint, and (3) **`Production (EN → Type FR)`** with English + Register prompt, `{{type:French}}`, and French accent bar.
   - **Automatic AnkiConnect + AnkiWeb sync (default when building):** Run `uv run --with edge-tts --with genanki python3 scripts/build_class_0X.py` (or `--anki-only` for instant push without rebuilding audio) — powered by `scripts/tutoring_common.py` (auto-launches Anki Desktop quietly on macOS, pushes deck/templates/media/notes idempotently without touching existing Card 1 scheduling, and triggers AnkiWeb sync; pass `--no-anki-sync` to skip).
   - Notes removed from the source data are suspended and tagged `obsolete::removed_from_source`. Pass `--delete-obsolete` to delete them permanently. Audio regenerated during a `--no-anki-sync` build is remembered locally in `scripts/audio_manifests/*.anki-synced.json` (gitignored) and uploaded on the next sync.
   - Typed answers count as correct when they differ only in capitalization (including accented capitals such as `É`/`é`), punctuation, dashes, arrows, guillemets or spacing (including the space before `? ! : ;`). Curly and straight apostrophes are equivalent, a hyphen and a space are interchangeable (`peut être` for `peut-être`), and `oe` is accepted for `œ`. Accents, missing apostrophes, words run together (`peutêtre`) and any missing, extra or wrong letters still count as mistakes. The accent bar and this check live in `media-track/src/fr_media/anki_typing.py`, shared with `fr-pipe`.
   - **Offline `.apkg` Downloads:**
     - Class 1: [`sessions/class-01/anki/class-01-french-mastery.apkg`](https://powerpig99.github.io/french-learning/sessions/class-01/anki/class-01-french-mastery.apkg) (106 notes / 318 cards + 212 audio clips)
     - Class 2: [`sessions/class-02/anki/class-02-french-mastery.apkg`](https://powerpig99.github.io/french-learning/sessions/class-02/anki/class-02-french-mastery.apkg) (95 notes / 285 cards + 190 audio clips; nests cleanly under `French Tutoring::Class 02`)
     - Class 3: [`sessions/class-03/anki/class-03-french-mastery.apkg`](https://powerpig99.github.io/french-learning/sessions/class-03/anki/class-03-french-mastery.apkg) (110 notes / 330 cards + 220 audio clips; nests cleanly under `French Tutoring::Class 03`)
     - Class 4: [`sessions/class-04/anki/class-04-french-mastery.apkg`](https://powerpig99.github.io/french-learning/sessions/class-04/anki/class-04-french-mastery.apkg) (112 notes / 336 cards + 224 audio clips; nests cleanly under `French Tutoring::Class 04`)
   - See `README-anki.md` inside each session's `anki/` folder for recommended FSRS (0.90) and session-sized daily new-card settings.

3. **Follow the 7-Day Prep Plans:**
   - Open `02-7-day-prep-plan.md` (or the built-in `Today's Plan (Day 1–7)` launcher inside each workbook).

## Adding Future Sessions

When finishing Class 5, add the new session under `sessions/class-05/` using the same layout (`00-original-notes-transcription.md`, `01-study-guide.md`, `02-7-day-prep-plan.md`, `workbook/`, `anki/`):

1. **Source data:** write `scripts/class_05_data.py` with `CARDS`, `CATEGORIES`, `SITUATIONAL_DRILLS`, `ROLEPLAYS`, `EXERCISES`, `GRAMMAR_REFLEX_DRILLS`, `MOCK_TEST` and any class-specific passages or ear-trainer clips. Keep answers out of prompts; use neutral hints such as `(2 blanks, separated by a comma)`. `scripts/class_checks.py` fails the build on leaked answers.
2. **Builder:** copy `scripts/build_class_04.py` to `scripts/build_class_05.py`, set `number`, `date`, `deck_title`, fresh `model_id`/`deck_id`, the hub card text (`hub_badge`, `hub_title`, `hub_summary`), and list the class-specific `sections` (`plan.passage`, `plan.dialogue`, `plan.ear_items`, `plan.pron_traps`, …). `scripts/class_build.py` does the rest, and `scripts/tutoring_common.py` automatically builds and syncs all **3 Anki card types per note** (Recognition, Dictation, and Production) and validates non-empty `english` prompts plus 100% French typing-bar coverage via `TYPING_BAR_CHARS`. Copy and adapt `sessions/class-04/anki/README-anki.md`.
3. **Workbook page:** copy `sessions/class-04/workbook/index.html` and update the titles and sidebar chapter labels. It loads the shared `sessions/assets/styles.css`, `common.js` and `engine.js`.
4. **Workbook content:** write `sessions/class-05/workbook/app.js` as a call to `window.FrenchWorkbook.start({ classNumber, storageKey, defaults, setup })`. `setup(engine)` returns `days`, `views` (`ch1`…`chN`) and `plan`, and mounts shared components such as `mountPhraseList`, `mountExercise`, `mountSituationDrill`, `mountTrueFalse`, `mountChoiceEarTrainer`, `mountDialogueStudio`, `mountGrammarReflexDrill` and `mountMockTest`. Fix shared behavior once in `sessions/assets/engine.js`. Create these files before the first build so the hub catalog picks up the storage key and chapter count.
5. **Build & publish:** run the builder. It writes `data.js` and regenerates `sessions/assets/classes.js`, which drives the hub cards, so root `index.html` needs no edit. Run `python3 scripts/check_site.py`, then push to `main` — GitHub Actions checks and publishes automatically. For text-only edits that don't affect audio or Anki, `python3 scripts/build_class_05.py --data-only` is enough.

## Checks & Search Index

```bash
python3 scripts/check_site.py
python3 -m unittest discover -s scripts -p 'class_*_test.py'
python3 scripts/build_media_notes.py --verify-only --all --quiet-advisories
```

Deploys are gated only on the class checks. Media checks run separately and never block a deploy; `media-track` pytest is available as a manual option of the *Media checks* workflow.

The hub's search index (`sessions/assets/search-index.js`) is not committed. The deploy workflow generates it, `fr-pipe serve` builds it on request, and on any other server the hub indexes the content in the browser. Results open the matching view in the class workbook or media guide.

---

## 🧭 Philosophy & Ecosystem

This project is part of a continuous living record and practical application of the first-person philosophy explored in **[Not a ToE](https://powerpig99.github.io/not-a-toe/)** — treating tools as secondary scaffolding while forging real competence through direct, active first-person practice (+1).

- 🌌 **[Not a ToE (Author Blog)](https://powerpig99.github.io/not-a-toe/)** — Living Book & First-Person Philosophy
- 🎹 **[The Adult Piano Companion](https://powerpig99.github.io/adult-piano-guide/)** — Self-directed adult piano mastery and deliberate practice architectures
- 🌲 **[Hunting in Finland](https://powerpig99.github.io/hunting-in-finland/)** — Trilingual resident field guide for wildlife management, exams, permits & clubs
- 🎣 **[Fishing in Finland](https://powerpig99.github.io/fishing-in-finland/)** — Trilingual field manual for angling, Everyman's rights, transit spots & recipes
- 🍄 **[Helsinki Wild Mushroom Guide](https://powerpig99.github.io/helsinki-mushroom-guide/)** — Trilingual foraging guide featuring 22 species, HSL transit spots & recipes
- 🇫🇮 **[YLE Finnish Learner](https://github.com/powerpig99/yle-finnish-learner)** — Open-source Chrome extension for immersive Finnish acquisition via YLE Areena
- 🗣️ **[YKI Exam Prep](https://github.com/powerpig99/yki-exam)** — Neural TTS & dual-subtitle dialogue generator for Finnish YKI speaking prep
