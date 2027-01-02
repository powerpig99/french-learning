# French Media Immersion Companion Track (`media-track`)

A local-first, resumable Python + Agent-in-the-Loop pipeline that turns authentic French TV episodes and feature films (`.mkv`/`.mp4` + `.srt` or embedded subtitles), as well as subtitle-free podcasts (`.m4a`/`.mp3`/`.wav`/…), into four high-leverage study artifacts for the **entire episode or movie** by default (or per chunk with `--chunk N`):

1. **Episode Companion Guide (Markdown)** — `episodes/<ep>/output/companion_guide_episode.md` (Act-by-Act map, full English translations, concise target glosses, and spoken grammar notes)
2. **Local Interactive HTML Episode Workbook** — `episodes/<ep>/output/episode_workbook.html` & `index.html` (calm single-column sidebar matching [french-learning](../index.html), Act filter pills, click-to-play native dialogue audio, Verbatim/Standard toggle, full English translations, Recall trainer, and embedded `condensed.mp3`)
3. **Atomic Listening-First Anki Deck (`French::MediaImmersion`)** — native audio + midpoint `.webp` still + conditional `edge-tts` SlowAudio + full `SentenceTranslation` on every card back, synced automatically via AnkiConnect + AnkiWeb (with `.apkg` fallback when Anki is unreachable), or an optional 3-mode deck
4. **Condensed Dialogue Audio** — `episodes/<ep>/output/condensed.mp3` for passive review

## Copyright & Privacy Hygiene

- Everything under `media-track/episodes/`, `media-track/data/*.sqlite`, `media-track/data/*.tsv`, `media-track/data/backups/`, and `**/.env` is **gitignored**.
- `.github/workflows/deploy.yml` stages **only** root `index.html`, `sessions/`, and copyright-safe `media-notes/` into `_site/` for GitHub Pages — nothing inside `media-track/` is ever published.

## Setup (Apple Silicon M4 Pro, Python 3.12)

```bash
cd media-track
uv sync --python 3.12 --extra mlx --extra dev
uv run python -m spacy download fr_dep_news_trf
uv tool install --python 3.12 ffsubsync
uv tool install -U google-colab-cli   # Optional: full-season GPU ASR batches

# Initialize SQLite ledger and seed vocabulary from all tutoring class decks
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

*(Atomic subcommands — `ingest`, `asr-batch`, `prepare-diff`/`apply-diff`, `prepare-filter`/`apply-filter`, `prepare-guide`/`apply-guide`, `curate`, `build-media`, `export`, `sync-known`, `status`, `backup`, `capture-corrections`, `apply-corrections` — remain available for targeted re-runs or `--chunk N`.)*

## Learner Modes & Feature-Film Scaling (`config.yaml`)

- **`bridge_a1_a2` (default):** Tailored for A1/A2 learners transitioning from the tutoring classes + Duolingo. Seeds known lemmas from `sessions/class-*/anki/*.tsv` + mature Anki cards, accepts $i+1$ and high-frequency $i+2$ lines plus spoken survival chunks, and selects all content-driven unique targets across the episode or feature film without an arbitrary hard cap (`cards_per_chunk_cap: null`, paced by Anki's daily new-card limit; public `media-notes/` stays a curated highlight set).
- **`strict_i_plus_1`:** Switch once your known ledger reaches ~800+ lemmas for strict single-unknown filtering and 85–90% comprehension discipline.
- **Movie Scaling Topology (90–150m films):** `asr.max_acts: 6` scales long feature films into 5–6 balanced acts (~15–25m each) instead of 12–15 tiny acts, while conditional mitosis (`llm.diff_shard_threshold: 150`, `llm.mwe_shard_threshold: 250`, `llm.guide_card_shard_threshold: 80`) automatically shards oversized Stage 2/3 tasks and axis-splits Stage 4 (>80 cards) into 1 macro overview + balanced 60–80 card enrichment shards.

## Podcasts & Subtitle-Free Audio

Pass an audio file to `--video` like any other source. Audio-only episodes skip screenshots and get a listening-oriented workbook.

```bash
uv run fr-pipe run -e not_a_toe_531_deep_dive --video "/path/to/episode.m4a"
```

- **ASR filters:** known Whisper hallucinations, repetition loops (3+ identical segments) and low-confidence segments (`avg_logprob < -1.0`) are removed. Line numbering stays stable.
- **Proofreading gate:** new episodes without subtitles pause at `work/tasks/stage2_proofread_request.json`. Follow `prompts/transcript_proofreader.md` and write `stage2_proofread_response.json`. Reopen it later with `fr-pipe prepare-diff -e <ep> --reproofread`, or disable it with `nlp.proofread_audio_only: false`.
- **Durable corrections:** fixes live in `curation/transcript_corrections.json` and are reapplied whenever `prepare-diff`/`apply-diff` runs. After editing that file, run `fr-pipe apply-corrections -e <ep>`.
- **Hand edits:** text edits and deletions made directly in `work/aligned_lines.json` are captured automatically before Stage 2 rewrites it. Capture them explicitly with `fr-pipe capture-corrections --all` (or `-e <ep>`, plus `--dry-run` to preview). Edits that cannot be captured, such as changed timestamps, stop the run unless `--force` is given.

## Per-Episode Settings

`--deck`, `--card-mode` and `--slow-tts-mode` are saved in `curation/episode_settings.json`, so later runs and resume commands need no flags. Precedence: CLI flag, stored value, value inferred from an earlier export, `episode_presets` in `config.yaml`, global default. Episodes named `not_a_toe_*` default to deck `French::MediaImmersion::Not a ToE`, `3mode`, and slow audio for `all` cards.

Changing `--card-mode` after an export is refused unless you pass `--allow-mode-change`. A replaced `.apkg` is kept in `work/apkg_backups/`. Live notes of the other mode are never overwritten; remove them in Anki first.

In 3-mode typing cards: typed answers count as correct when they differ only in capitalization (including accented capitals such as `É`/`é`), punctuation, dashes, arrows, guillemets or spacing (including the space before `? ! : ;`). Curly and straight apostrophes are equivalent, a hyphen and a space are interchangeable (`peut être` for `peut-être`), and `oe` is accepted for `œ`. Accents, missing apostrophes, words run together (`peutêtre`) and any missing, extra or wrong letters still count as mistakes.

Two stdlib-only modules are shared with the builders in `../scripts/`: `src/fr_media/anki_typing.py` (accent bar and typing scripts) and `src/fr_media/tts_text.py` (TTS pronunciation patches). Editing a patch used by the class or media-guide builders invalidates their affected MP3s.

## Data Safety & Backups

- Re-filtering or re-running an already curated episode keeps its approved cards unchanged and carries earlier `skip`/`known` decisions forward. To drop a card, set `decision: skip` in the review queue.
- Previous versions of curation files, guides and `aligned_lines.json` are copied to a sibling `backups/` folder before being overwritten.
- Cards that reached Anki (any `anki_note_id`) stay protected in the ledger.
- `fr-pipe backup` writes a timestamped zip of the ledger, every `curation/` folder and `work/` JSON/subtitles, keeping the newest 10. Choose a destination with `--dest`, `FR_PIPE_BACKUP_DIR` (environment or `.env`) or `backup.dir`. The default, `data/backups/`, is on the same disk.
- A local snapshot of the ledger and the episode is taken after curation and export in `data/backups/auto/<ep>/` (newest 5). To restore, unzip into `media-track/` with no `fr-pipe` running and remove any stale `data/known_lemmas.sqlite-wal`/`-shm` files first.
- Export falls back to `.apkg` only when Anki is unreachable. Other Anki errors stop the run. Notes are added in batches, rejected notes are listed, new cards with missing media are held back, and a failed AnkiWeb sync is retried on the next export.

## Local Preview Server

`fr-pipe serve` listens on `127.0.0.1` only, rejects foreign `Host` headers and supports audio seeking. It serves `index.html`, `sessions/`, `media-notes/`, `episodes/*/output/`, common asset folders (`assets/`, `static/`, `shared/`, `public/`) and any folder the Pages workflow copies with `cp -r <dir> _site/`. Add others under `serve.extra_static_dirs`.

## Own-Authored Public Notes

In `scripts/media_<slug>_data.py`, `META["own_authored"] = True` marks material you own. `scripts/build_media_notes.py` then skips the copyright overlap checks against the transcript, and the flag is copied into `media-notes/catalog.js`. Use it only for your own content, such as the `not_a_toe_*` podcasts.
