# Agent-in-the-Loop Workflow (`agent_handoff`)

One resumable loop processes any TV episode or feature film end-to-end with **zero paid LLM API keys**: Python runs all deterministic media, NLP, SQLite, HTML, and Anki stages via `fr-pipe run`, pausing **only** at the 4 reasoning/curation gates.

## Process Any Episode or Movie (`<ep>`)

1. **Drop or symlink the video** (and optional `.srt`) into `media-track/episodes/<ep>/raw/`.
2. **Repeat one command until complete:**
   ```bash
   cd media-track && uv run fr-pipe run -e <ep>
   ```
   `fr-pipe run` advances deterministically through all ready stages and pauses only when an artifact is missing:
   - **Gate 1 — Stage 2 Diff (`stage2_diff_request.json` or `stage2_diff_manifest.json`):** Read `prompts/diff_adjudicator.md`, write `stage2_diff_response.json` (or each `stage2_diff_shardNN_response.json` when items > `150`), then re-run `fr-pipe run -e <ep>`.
   - **Gate 2 — Stage 3 MWE (`stage3_mwe_request.json` or `stage3_mwe_manifest.json`):** Read `prompts/mwe_extractor.md`, write `stage3_mwe_response.json` (or each `stage3_mwe_shardNN_response.json` when items > `250`), then re-run `fr-pipe run -e <ep>`.
   - **Gate 3 — Stage 4 Guide (`stage4_guide_episode_request.json` or `stage4_guide_episode_manifest.json`):**
     - **Monolithic (≤ 80 cards):** Read `prompts/guide_and_gloss.md`, write `stage4_guide_episode_response.json`.
     - **Axis-split (> 80 cards):** Read `prompts/guide_macro_overview.md` for `stage4_guide_episode_overview_response.json` (title, summary, act map, grammar notes, footnotes) and `prompts/guide_card_enricher.md` for each independent `stage4_guide_episode_cards_shardNN_response.json` (60–80 cards with ±2-line dialogue context; mandatory full English `sentence_translation` on every card). Shards can be solved sequentially or in parallel — re-running `fr-pipe run -e <ep>` preserves finished shards and merges automatically once all shards exist.
   - **Gate 4 — Curation (`curation/review_queue_episode.yaml`):** Review/edit decisions (`approve` / `skip` / `known`), then finish with:
     ```bash
     uv run fr-pipe run -e <ep> --from-yaml   # slices media, builds Episode Workbook, auto-syncs Anki + AnkiWeb
     ```
     *(Or pass `--approve-all`, or run interactive `uv run fr-pipe curate -e <ep>`.)*

3. **Optional — Public Copyright-Safe `Media Immersion Notes`:**
   - Author a **curated highlight set** (~50–80 high-leverage original expressions, even for 2-hour movies whose local Anki deck stays uncapped) in `scripts/media_<slug>_data.py` (zero copyrighted video/transcripts; `prepare_tts_text()` handles `t'as`/`t'es`/`t'auras` automatically).
   - Run `uv run --with edge-tts python3 scripts/build_media_notes.py <slug>` — synthesizes neural MP3s, writes `media-notes/<slug>/{data.js,index.html}` against shared `media-notes/assets/`, and auto-updates `media-notes/catalog.js` (zero edits to root `index.html`).

4. **Preview Locally (One HTTP Origin — Avoids Safari `file://` Restrictions):**
   ```bash
   cd media-track && uv run fr-pipe serve -e <ep> --open
   ```
   Serves the full repo on `http://127.0.0.1:8766` (Course Hub, Tutoring Workbooks, Public Notes, and all local Episode Workbooks).

## Movie Scaling Topology (90–150m Feature Films)

- **Adaptive Acts (`asr.max_acts: 6`):** TV episodes (≤ 60m) keep ~10-minute acts; 90–150m feature films automatically scale to 5–6 balanced acts (~15–25 min each) cut on the widest silence gaps.
- **Conditional Mitosis (`llm.*_shard_threshold`):** Short scopes stay single-file monolithic; long episodes and feature films shard automatically above threshold (`>150` Stage 2 diff items, `>250` Stage 3 MWE items, `>80` Stage 4 cards → 1 macro overview + 60–80 card shards) while `apply-*` merges and validates every ID into canonical episode artifacts.
- **Uncapped Local Anki vs. Curated Public Notes:** `cards_per_chunk_cap: null` keeps episode and movie Anki decks content-driven and uncapped (paced naturally by Anki's daily new-card limit), while public `media-notes/` stays a tight curated highlight set.

## Validation Invariants & Recovery

- Never fabricate or omit a `line_id` or `card_id` from a task request.
- Preserve genuine spoken French contractions (*chuis*, *t'as*, *y'a*, *ne*-drop) in `adjudicated_verbatim` while supplying canonical French in `standard_written`.
- Always provide a complete, natural English `sentence_translation` alongside a concise 1-line contextual `gloss` for every curated card.
- All atomic stage subcommands (`ingest`, `prepare-diff`/`apply-diff`, `prepare-filter`/`apply-filter`, `prepare-guide`/`apply-guide`, `curate`, `build-media`, `export`, `sync-known`, `asr-batch`, `status`) remain available for single-stage re-runs or `--chunk N` debugging.
