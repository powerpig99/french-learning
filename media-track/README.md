# French Media Immersion Companion Track (`media-track`)

A local-first, resumable Python + Agent-in-the-Loop pipeline that turns authentic French TV episodes and films (`.mkv`/`.mp4` + `.srt` or embedded subtitles) into four high-leverage study artifacts for the **entire episode** by default (or per 10-minute chunk with `--chunk N`):

1. **Episode Companion Guide (Markdown)** — `episodes/<ep>/output/companion_guide_episode.md` (with Act-by-Act map, full English translations, concise target glosses, and spoken grammar notes)
2. **Local Interactive HTML Episode Workbook** — `episodes/<ep>/output/episode_workbook.html` & `index.html` (calm single-column sidebar layout matching [french-learning](../index.html), Act 1..N filter pills, click-to-play native dialogue audio, Verbatim/Standard toggle, full English translations, Recall trainer, and embedded `condensed.mp3` player)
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

## Quick Workflow (Zero API Keys — Subscription Agent-in-the-Loop)

Drop your video (and optional `.srt`) into `media-track/episodes/<episode_id>/raw/` and ask your agent right here in chat to run [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md), or run step-by-step:

```bash
cd media-track

# 1. Sync mature cards (21+ days) from BOTH French::MediaImmersion & French Tutoring::*
uv run fr-pipe sync-known

# 2. Local M4 Pro ASR (or `asr-batch --backend colab_cli --gpu L4` for a full season)
uv run fr-pipe ingest --episode lupin_s01e01 --video episodes/lupin_s01e01/raw/ep01.mkv

# 3. Stage 2: Subtitle sync, pairing & spoken-vs-written adjudication
uv run fr-pipe prepare-diff --episode lupin_s01e01
# (Agent completes work/tasks/stage2_diff_response.json; or pass --llm-backend mlx_local)
uv run fr-pipe apply-diff --episode lupin_s01e01

# 4. Stage 3: spaCy trf lemmatization, Lexique 3.83 lookup, MWE extraction & uncapped episode scoring
uv run fr-pipe prepare-filter --episode lupin_s01e01 --mode bridge_a1_a2
# (Agent completes work/tasks/stage3_mwe_response.json)
uv run fr-pipe apply-filter --episode lupin_s01e01

# 5. Stage 4: Unified Episode Guide, full English translations, 1-line glosses & curation gate
uv run fr-pipe prepare-guide --episode lupin_s01e01
# (Agent completes work/tasks/stage4_guide_episode_response.json)
uv run fr-pipe apply-guide --episode lupin_s01e01
uv run fr-pipe curate --episode lupin_s01e01

# 6. Stage 5 & 6: Slice clips/frames, synthesize SlowAudio, build Episode Workbook, sync Anki + AnkiWeb
uv run fr-pipe build-media --episode lupin_s01e01 --condensed
uv run fr-pipe export --episode lupin_s01e01                  # Auto-launches Anki, upgrades model, pushes & syncs AnkiWeb (+ .apkg fallback)
uv run fr-pipe serve --episode lupin_s01e01                   # Local Interactive HTML Episode Workbook
```

*(Pass `--chunk <N>` on Stages 3–6 only if you want a single 10-minute chunk instead of the whole episode.)*

## Learner Modes (`config.yaml` → `nlp.mode`)

- **`bridge_a1_a2` (default):** Tailored for A1/A2 learners transitioning from Class 1–2 tutoring + Duolingo. Seeds known lemmas from `sessions/class-*/anki/*.tsv` + mature Anki cards, accepts $i+1$ and high-frequency $i+2$ lines plus spoken survival chunks, and selects all content-driven unique targets across the episode without an arbitrary hard cap (`cards_per_chunk_cap: null`).
- **`strict_i_plus_1`:** Switch once your known ledger reaches ~800+ lemmas for strict single-unknown filtering and 85–90% comprehension discipline.
