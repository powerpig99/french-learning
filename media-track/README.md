# French Media Immersion Companion Track (`media-track`)

A local-first, resumable Python + Agent-in-the-Loop pipeline that turns authentic French TV episodes and feature films (`.mkv`/`.mp4` + `.srt` or embedded subtitles) into four high-leverage study artifacts for the **entire episode or movie** by default (or per chunk with `--chunk N`):

1. **Episode Companion Guide (Markdown)** — `episodes/<ep>/output/companion_guide_episode.md` (Act-by-Act map, full English translations, concise target glosses, and spoken grammar notes)
2. **Local Interactive HTML Episode Workbook** — `episodes/<ep>/output/episode_workbook.html` & `index.html` (calm single-column sidebar matching [french-learning](../index.html), Act filter pills, click-to-play native dialogue audio, Verbatim/Standard toggle, full English translations, Recall trainer, and embedded `condensed.mp3`)
3. **Atomic Listening-First Anki Deck (`French::MediaImmersion`)** — native audio + midpoint `.webp` still + conditional `edge-tts` SlowAudio + full `SentenceTranslation` on every card back, synced automatically via AnkiConnect + AnkiWeb (with `.apkg` offline fallback)
4. **Condensed Dialogue Audio** — `episodes/<ep>/output/condensed.mp3` for passive review

## Copyright & Privacy Hygiene

- Everything under `media-track/episodes/`, `media-track/data/*.sqlite`, `media-track/data/*.tsv`, and `**/.env` is **gitignored**.
- `.github/workflows/deploy.yml` stages **only** root `index.html`, `sessions/`, and copyright-safe `media-notes/` into `_site/` for GitHub Pages — nothing inside `media-track/` is ever published.

## Setup (Apple Silicon M4 Pro, Python 3.12)

```bash
cd media-track
uv sync --python 3.12 --extra mlx --extra dev
uv run python -m spacy download fr_dep_news_trf
uv tool install --python 3.12 ffsubsync
uv tool install -U google-colab-cli   # Optional: full-season GPU ASR batches

# Initialize SQLite ledger and seed vocabulary from Class 1 + Class 2 tutoring decks
uv run fr-pipe init --from-tutoring
```

## Quick Workflow (One Resumable Command — Zero API Keys)

Drop or symlink your video into `media-track/episodes/<episode_id>/raw/` and run the single resumable orchestrator ([AGENT_WORKFLOW.md](AGENT_WORKFLOW.md)):

```bash
cd media-track

# Repeat after completing each prompted JSON gate (Stage 2 diff -> Stage 3 MWE -> Stage 4 guide):
uv run fr-pipe run -e lupin_s01e02

# After reviewing curation/review_queue_episode.yaml:
uv run fr-pipe run -e lupin_s01e02 --from-yaml

# Preview Hub, Public Notes & Local Episode Workbook on one local HTTP origin:
uv run fr-pipe serve -e lupin_s01e02 --open
```

*(Atomic subcommands — `ingest`, `asr-batch`, `prepare-diff`/`apply-diff`, `prepare-filter`/`apply-filter`, `prepare-guide`/`apply-guide`, `curate`, `build-media`, `export`, `sync-known`, `status` — remain available for targeted re-runs or `--chunk N`.)*

## Learner Modes & Feature-Film Scaling (`config.yaml`)

- **`bridge_a1_a2` (default):** Tailored for A1/A2 learners transitioning from Class 1–2 tutoring + Duolingo. Seeds known lemmas from `sessions/class-*/anki/*.tsv` + mature Anki cards, accepts $i+1$ and high-frequency $i+2$ lines plus spoken survival chunks, and selects all content-driven unique targets across the episode or feature film without an arbitrary hard cap (`cards_per_chunk_cap: null`, paced by Anki's daily new-card limit; public `media-notes/` stays a curated highlight set).
- **`strict_i_plus_1`:** Switch once your known ledger reaches ~800+ lemmas for strict single-unknown filtering and 85–90% comprehension discipline.
- **Movie Scaling Topology (90–150m films):** `asr.max_acts: 6` scales long feature films into 5–6 balanced acts (~15–25m each) instead of 12–15 tiny acts, while conditional mitosis (`llm.diff_shard_threshold: 150`, `llm.mwe_shard_threshold: 250`, `llm.guide_card_shard_threshold: 80`) automatically shards oversized Stage 2/3 tasks and axis-splits Stage 4 (>80 cards) into 1 macro overview + balanced 60–80 card enrichment shards.
