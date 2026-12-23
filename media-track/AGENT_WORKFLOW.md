# Agent-in-the-Loop Workflow (`agent_handoff`)

This protocol lets a subscription-based coding agent (Antigravity, Claude Code, Codex) execute all LLM reasoning stages in `media-track` with **zero paid LLM API keys**, while Python handles every deterministic media, NLP, SQLite, and Anki operation.

By default, `fr-pipe` processes the **entire episode** as one unified Episode Workbook (with Act 1..N filter pills inside and no arbitrary card cap). Pass `--chunk <N>` only when you explicitly want a single 10-minute chunk.

## When the User Says: "Process `<episode_id>`"

1. **Sync Known Vocabulary (if Anki Desktop is running):**
   ```bash
   cd media-track && uv run fr-pipe sync-known
   ```
   *(If AnkiConnect is closed, continue cleanly — `export` also auto-launches Anki Desktop on macOS and syncs before pushing.)*

2. **Stage 1 — Local ASR (or verify existing `work/whisperx.json`):**
   If `episodes/<episode_id>/work/whisperx.json` does not exist yet:
   ```bash
   uv run fr-pipe ingest --episode <episode_id> --video <path_to_video> [--srt <path_to_srt>]
   ```

3. **Stage 2 — Subtitle Diff Adjudication:**
   - Run `uv run fr-pipe prepare-diff --episode <episode_id>`.
   - If `work/tasks/stage2_diff_request.json` has non-empty `items`:
     - Read `prompts/diff_adjudicator.md` and `work/tasks/stage2_diff_request.json`.
     - Write the adjudicated JSON strictly matching `DiffTaskResponse` to `work/tasks/stage2_diff_response.json`.
   - Run `uv run fr-pipe apply-diff --episode <episode_id>` (Pydantic-validates every `line_id` and merges `work/aligned_lines.json`).

4. **Stage 3 — Full-Episode Lemmatization, MWE Extraction & Uncapped Dual-Mode Filtering:**
   - Run `uv run fr-pipe prepare-filter --episode <episode_id> [--mode bridge_a1_a2|strict_i_plus_1]`.
   - If `work/tasks/stage3_mwe_request.json` has non-empty `items`:
     - Read `prompts/mwe_extractor.md` and `work/tasks/stage3_mwe_request.json`.
     - Write the extracted expressions strictly matching `MweTaskResponse` to `work/tasks/stage3_mwe_response.json`.
   - Run `uv run fr-pipe apply-filter --episode <episode_id>` (scores content-driven unique targets across the whole episode without an artificial cap, excluding lines already turned into approved cards).

5. **Stage 4 — Unified Episode Guide, Full English Translations, 1-Line Glosses & Curation Gate:**
   - Run `uv run fr-pipe prepare-guide --episode <episode_id>`.
   - Read `prompts/guide_and_gloss.md` and `work/tasks/stage4_guide_episode_request.json`.
   - Write the response strictly matching `GuideTaskResponse` (including `act_summaries` and mandatory full `sentence_translation` on every card) to `work/tasks/stage4_guide_episode_response.json`.
   - Run `uv run fr-pipe apply-guide --episode <episode_id>`.
   - Curate via `uv run fr-pipe curate --episode <episode_id>` (interactive, `--from-yaml`, or `--approve-all`).

6. **Stage 5 & 6 — Local Media Slicing, SlowAudio, Unified Episode Workbook & Automatic Anki Export:**
   ```bash
   uv run fr-pipe build-media --episode <episode_id> --condensed
   uv run fr-pipe export --episode <episode_id>
   ```
   *(On macOS with `anki.auto_launch_anki: true`, `export` automatically launches Anki Desktop in the background if closed, upgrades the `FrenchMedia_iPlus1` note type if new fields/templates were added, harvests mature cards via `sync-known`, backfills missing `SentenceTranslation` fields on existing notes, pushes new cards idempotently, and triggers AnkiWeb sync; falls back to `.apkg` if Anki is unavailable.)*

## Validation Invariants

- Never fabricate or omit a `line_id` or `card_id` from a task request.
- Always preserve genuine spoken French contractions (*chuis*, *t'as*, *y'a*, *ne*-drop) in `adjudicated_verbatim` while supplying canonical French in `standard_written`.
- Always provide a complete, natural English `sentence_translation` alongside a concise 1-line contextual `gloss` for every curated card.
