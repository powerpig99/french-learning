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
│       └── deploy.yml                         # GitHub Pages static deployment workflow
├── scripts/
│   ├── class_01_data.py                       # Class 1 structured phrase, drill & quiz source data
│   └── build_class_01.py                      # Reproducible audio + Anki + workbook data builder
└── sessions/
    └── class-01/                              # 17/12 — Class 1 (First Session)
        ├── 00-original-notes-transcription.md # Exact transcription of all 6 handwritten pages
        ├── 01-study-guide.md                  # Full study guide with IPA, liaison cues & micro-gaps filled
        ├── 02-7-day-prep-plan.md              # 7-day prep roadmap (~2 hrs/day + Duolingo)
        ├── workbook/
        │   ├── index.html                     # Interactive Guided Web Workbook
        │   ├── styles.css
        │   ├── data.js
        │   ├── app.js
        │   └── audio/                         # Native France French neural MP3s (normal + slow)
        └── anki/
            ├── class-01-french-mastery.apkg   # Ready-to-import Anki deck (150 notes + 300 audio clips)
            ├── class-01-french-mastery.tsv    # Tab-separated backup of all cards
            └── README-anki.md                 # Import instructions & 7-day Anki settings
```

## Quick Start (Class 1)

1. **Open the Interactive Web Workbook:**
   Visit **[powerpig99.github.io/french-learning](https://powerpig99.github.io/french-learning/)** online, or open `index.html` / `sessions/class-01/workbook/index.html` locally in your browser.
   - Every phrase, dialogue, number, verb, and role-play line has clickable **Natural** and **Slow (0.75×)** native France French neural audio (`fr-FR-DeniseNeural` & `fr-FR-HenriNeural`).
   - Includes a **Today's Plan (Day 1–7)** launcher, **7 linear guided chapters**, **Speaking & Listening Reflex Trainer**, **Situational Tutor Simulator**, **Number Listening Trainer (0–99)**, **Self-Grading Quizzes** (original Part IV + expanded drills), and a **Personal Bio & France–China Discussion Builder**.
   - Drill scores and mastery progress save automatically in browser `localStorage`.

2. **Import the Anki Deck:**
   - Download [`sessions/class-01/anki/class-01-french-mastery.apkg`](https://powerpig99.github.io/french-learning/sessions/class-01/anki/class-01-french-mastery.apkg) and double-click (or in Anki Desktop: `File → Import...`).
   - See [`sessions/class-01/anki/README-anki.md`](sessions/class-01/anki/README-anki.md) for recommended 7-day daily card limits (30 new cards/day, FSRS at 0.90 retention) and tag structure.

3. **Follow the 7-Day Prep Plan:**
   - Open [`sessions/class-01/02-7-day-prep-plan.md`](sessions/class-01/02-7-day-prep-plan.md) for the day-by-day speaking, listening, Anki, and Duolingo routine before Class 2.

## Adding Future Sessions

When finishing Class 2, add the new session under `sessions/class-02/` using the same layout (`00-original-notes-transcription.md`, `01-study-guide.md`, `02-7-day-prep-plan.md`, `workbook/`, `anki/`), add a card to root `index.html`, and push to `main` — GitHub Actions publishes automatically.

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
