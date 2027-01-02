# Agent-in-the-Loop Workflow (`agent_handoff`)

One resumable loop processes any TV episode, feature film or podcast end-to-end with **zero paid LLM API keys**: Python runs all deterministic media, NLP, SQLite, HTML, and Anki stages via `fr-pipe run`, pausing **only** at the 4 reasoning/curation gates.

## Process Any Episode or Movie (`<ep>`)

1. **Start the episode** by passing `--video` (automatically symlinks into `media-track/episodes/<ep>/raw/` and extracts embedded French text subtitles if present; or drop/symlink the video and optional `.srt`/`.vtt` into `raw/` first):
   ```bash
   cd media-track && uv run fr-pipe run -e <ep> --video "/path/to/video.mkv"
   ```
2. **Repeat `uv run fr-pipe run -e <ep>` until complete:**
   `fr-pipe run` advances deterministically through all ready stages and pauses only when an artifact is missing:
   - **Gate 1 — Stage 2 Diff (`stage2_diff_request.json` or `stage2_diff_manifest.json`):** Read `prompts/diff_adjudicator.md`, write `stage2_diff_response.json` (or each `stage2_diff_shardNN_response.json` when items > `150`), then re-run `fr-pipe run -e <ep>`. Expand spoken contractions/elisions/*ne*-drop in `standard_written` even when subtitles kept them verbatim, but keep authentic spoken French colloquialisms/*verlan* and uninflected pure-English code-switches lexically untranslated in `standard_written` (recording standard-register equivalents in `reduction_notes` / Stage 4 `gloss`).
   - **Gate 1 (no subtitles) — Stage 2 Proofreading (`stage2_proofread_request.json`):** Read `prompts/transcript_proofreader.md`, write `stage2_proofread_response.json` with `"reviewed": true` and only the lines that change, then re-run `fr-pipe run -e <ep>`. Check names and terms against the source text when one exists. Corrections are stored in `curation/transcript_corrections.json` and survive re-runs.
   - **Gate 2 — Stage 3 MWE (`stage3_mwe_request.json` or `stage3_mwe_manifest.json`):** Read `prompts/mwe_extractor.md`, write `stage3_mwe_response.json` (or each `stage3_mwe_shardNN_response.json` when items > `250`), then re-run `fr-pipe run -e <ep>`.
   - **Gate 3 — Stage 4 Guide (`stage4_guide_episode_request.json` or `stage4_guide_episode_manifest.json`):**
     - **Monolithic (≤ 80 cards):** Read `prompts/guide_and_gloss.md`, write `stage4_guide_episode_response.json`.
     - **Axis-split (> 80 cards):** Read `prompts/guide_macro_overview.md` for `stage4_guide_episode_overview_response.json` (title, summary, act map, grammar notes, footnotes) and `prompts/guide_card_enricher.md` for each independent `stage4_guide_episode_cards_shardNN_response.json` (60–80 cards with ±2-line dialogue context; mandatory full English `sentence_translation` on every card). Shards can be solved sequentially or in parallel — re-running `fr-pipe run -e <ep>` preserves finished shards and merges automatically once all shards exist.
   - **Gate 4 — Curation (`curation/review_queue_episode.yaml`):** Review/edit decisions (`approve` / `skip` / `known`), then finish with:
     ```bash
     uv run fr-pipe run -e <ep> --from-yaml --apkg   # slices media, builds Episode Workbook, auto-launches & syncs Anki + AnkiWeb & writes .apkg
     ```
     *(Omit `--apkg` for live AnkiConnect-only sync, pass `--approve-all`, or run interactive `uv run fr-pipe curate -e <ep>`.)*

3. **Optional — Public Copyright-Safe `Media Immersion Notes`:**
   - Author a **curated highlight set** (even for 2-hour movies whose local Anki deck stays uncapped) in `scripts/media_<slug>_data.py` (populate `META["excluded_names"]` with all episode/series character names; zero copyrighted dialogue or transcripts; `prepare_tts_text()`, defined in `media-track/src/fr_media/tts_text.py`, handles `t'as`/`t'es`/`t'auras` automatically).
   - Treat 60 vocab items as a ceiling and review the advisories for rare words and near-duplicates. Write `standard` as the same sentence with spoken reductions restored; the UI shows it only when a reduction is detected (override with `show_standard`). Keep ear-drill options similar in length, put explanations in `explain`, and don't quote the audio in `question`. Levels (A2/B1/B2+) are stored by `python3 scripts/media_notes_quality.py`; set `level` on an item to override. Use `--no-tts` to rebuild pages when audio is unchanged, `--all` for every guide, and `--episodes-dir` (or MEDIA_NOTES_EPISODES_DIR) to run the copyright check from another worktree.
   - For material you own, set `META["own_authored"] = True`. This skips the copyright overlap checks (exact, 4-gram and character names) so transcript wording may be reused; schema checks still run. Podcasts also set `media_type: "podcast"`, `source_url`, `source_label`, `group_key` and `group_label`. Never set it for third-party content.
   - Verify schema, `has_reduction` parity, and full-field copyright safety (0 exact/4-gram/character-name overlap across study sentences and all prose/metadata fields against `work/aligned_lines.json`) with `uv run --directory media-track python ../scripts/build_media_notes.py <slug> --verify-only` (accepts hyphen or underscore `<slug>`), then run `uv run --directory media-track python ../scripts/build_media_notes.py <slug>` — verifies automatically, synthesizes neural MP3s with two-pass Edge TTS burst-throttle recovery (reusing `media-track/.venv`), writes `media-notes/<slug>/{data.js,index.html}` against shared `media-notes/assets/`, and auto-updates `media-notes/catalog.js` (zero edits to root `index.html`).

4. **Preview Locally (One HTTP Origin — Avoids Safari `file://` Restrictions):**
   ```bash
   cd media-track && uv run fr-pipe serve -e <ep> --open
   ```
   Serves the Course Hub, Tutoring Workbooks, Public Notes, shared assets and all local Episode Workbooks on `http://127.0.0.1:8766`. Other files in the repo are not served.

## Podcasts & Per-Episode Settings

- Start a podcast with `uv run fr-pipe run -e <ep> --video "/path/to/audio.m4a"`. Without subtitles, Stage 2 filters ASR hallucinations and opens the proofreading gate.
- Pass `--deck`, `--card-mode 3mode` and `--slow-tts-mode all` once, on the first run. They are stored in `curation/episode_settings.json` and reused by every later `run`, `build-media` and `export`. Ids starting with `not_a_toe_` get these from `episode_presets` in `config.yaml`.
- Do not pass `--allow-mode-change` or `--force` unless the owner asked for it.

## Re-running Curated Episodes

- Fix a subtitle-free transcript with `fr-pipe prepare-diff -e <ep> --reproofread`, or edit `curation/transcript_corrections.json` and run `fr-pipe apply-corrections -e <ep>`. Direct text edits in `aligned_lines.json` are also captured (`fr-pipe capture-corrections -e <ep>`).
- Re-running Stages 3–4 keeps previously approved cards exactly as approved and only requests enrichment for new candidates. If a corrected line belongs to an approved card, the card keeps its old text and a warning lists it.
- Run `uv run fr-pipe backup` before bulk changes. Local snapshots are also taken automatically after curation and export.

## Movie Scaling Topology (90–150m Feature Films)

- **Adaptive Acts (`asr.max_acts: 6`):** TV episodes (≤ 60m) keep ~10-minute acts; 90–150m feature films automatically scale to 5–6 balanced acts (~15–25 min each) cut on the widest silence gaps.
- **Conditional Mitosis (`llm.*_shard_threshold`):** Short scopes stay single-file monolithic; long episodes and feature films shard automatically above threshold (`>150` Stage 2 diff items, `>250` Stage 3 MWE items, `>80` Stage 4 cards → 1 macro overview + 60–80 card shards) while `apply-*` merges and validates every ID into canonical episode artifacts.
- **Uncapped Local Anki vs. Curated Public Notes:** `cards_per_chunk_cap: null` keeps episode and movie Anki decks content-driven and uncapped (paced naturally by Anki's daily new-card limit), while public `media-notes/` stays a tight curated highlight set.

## Validation Invariants & Recovery

- Never fabricate or omit a `line_id` or `card_id` from a task request. The proofreading response is the one exception: it lists only changed lines.
- Preserve genuine spoken French contractions (*chuis*, *t'as*, *y'a*, *ne*-drop) in `adjudicated_verbatim` while supplying orthographic/morphosyntactic expansion in `standard_written`; keep authentic spoken French colloquialisms/*verlan* (*choper*, *ouf*, *thune*, *se casser*, *foutre en l'air*) and uninflected pure-English code-switches lexically untranslated in `standard_written` (with standard-register equivalents in `reduction_notes` / Stage 4 `gloss`, so Stage 3 lemmatization, MWE masking, and `SlowAudio` TTS stay faithful to the audio).
- Stage 3 `prepare-filter` and `apply-filter` enforce identical `config.yaml` word/duration bounds (`min_words=3`, `max_words=18`, `min_duration_sec=1.2`, `max_duration_sec=7.5`), quote-sanitized lemmas, Lexique 3.83 hyphen-compound rejoining (`là-bas`, `peut-être`, `week-end`, etc.), irregular pre-vocalic `ADJ` allomorph normalization (`bel/fol/mol→beau/fou/mou`), Lexique 3.83 finite-verb inflection verification (`tue`/`tues`→`tuer`, `traite`→`traiter`, `alliez`→`aller`, preserving past participles like `elle s'est tue`) & lexicalized participle `ADJ` resolution (`sacré`), locative/copular `suis`→`être` disambiguation, interjection/presentative & closed-class normalization (`-là`/`-ci`→`ADV`, `quoi`→`PRON`), mid-sentence OOV `PROPN` filtering, cross-episode + intra-episode selected-MWE span masking, and single-dash 2-speaker exclusion.
- Always provide a complete, natural English `sentence_translation` alongside a concise 1-line contextual `gloss` for every curated card.
- All atomic stage subcommands (`ingest`, `prepare-diff`/`apply-diff`, `prepare-filter`/`apply-filter`, `prepare-guide`/`apply-guide`, `curate`, `build-media`, `export`, `sync-known`, `asr-batch`, `status`, `backup`, `capture-corrections`, `apply-corrections`) remain available for single-stage re-runs or `--chunk N` debugging.
- If `fr-pipe` stops with "Stopped to protect existing data" or "Anki export failed", report the message. Do not work around it by deleting files or exporting an `.apkg`.
- **Multi-Episode / Batch Invariants:** Keep batch workers on `workspace:"inherit"` (gitignored `episodes/`, `.venv`, and SQLite live in the shared working copy), run Stage 1 MLX Whisper and Stage 5/Edge TTS strictly serialized (never two Whisper or two Edge TTS jobs concurrently), always glob-resolve and double-quote `"$VID"` for filenames with spaces or macOS NFD accents, and run Stage 3 → Stage 4 → `curate --from-yaml` strictly sequentially across episodes (`e01 → e02 → …`) so Gate 4 `curated_approved` ledger upserts + orphan cleanup guarantee monotonic cross-episode lemma deduplication.
