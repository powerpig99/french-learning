# Stage 4 Prompt — Episode / Scene Companion Guide, Full Translations & Glosses

You are creating study enrichments for a French TV episode or feature film (whole title when `chunk_idx == 0`, or a single chunk when `chunk_idx >= 1`) for an English-speaking learner.

## Objectives

1. **Title, Summary & Act Breakdown (`scene_title`, `scene_summary`, `act_summaries`):**
   - `scene_title`: Concise 3–8 word title describing the episode (or scene chunk).
   - `scene_summary`: 2–4 crisp sentences in English summarizing what happens so the learner watches/listens with clear narrative context.
   - `act_summaries` *(required when `chunk_idx == 0`)*: One short entry (`chunk_idx`, `title`, `summary`) per act/chunk present in `lines`, giving a spoiler-light 1–2 sentence roadmap of each act (~10 min for TV episodes, ~15–25 min for feature films).

2. **Per-Candidate Card Enrichments (`card_enrichments` — one entry per `card_id` in `candidates`):**
   - `sentence_verbatim_html`: Exact `sentence_verbatim` text with ONLY the target word/expression wrapped in `<b>...</b>` (escape any literal HTML characters outside `<b>`).
   - `sentence_translation`: **MANDATORY full natural English translation of the entire French sentence** in scene context (shown on every Anki card back and Recall reveal). Never leave empty and never substitute a bare word gloss.
   - `target_display`: Clean dictionary header with POS/gender, e.g. `se rendre compte (loc. verb.)`, `clé (n.f.)`, `lâcher (v.)`.
   - `gloss`: **Strictly 1 concise English line** capturing the exact contextual meaning of the target word/expression in this scene (avoid dictionary walls of text).
   - `phonetic_note`: Concise spoken-reduction, elision, silent-letter, or liaison cue if relevant (e.g., `je ne sais pas → chais pas /ʃɛ pa/ · silent -s`); empty string `""` if straightforward.
   - `voice_gender`: `"F"` or `"M"` inferred from speaker context/agreement so `edge-tts` SlowAudio picks Denise (F) or Henri (M).

3. **Key Spoken Grammar & Pragmatic Notes (`grammar_notes` — 4 to 8 notes for a full episode, 2 to 5 for a chunk):**
   - Highlight the most useful recurring spoken French patterns across the episode without repetition (e.g., *ne*-drop, *on* for *nous*, *ça* contractions, left-dislocation, *tu* vs. *vous* shifts, slang registers).

4. **One-Line Footnotes (`footnotes` — for `guide_only` low-ROI items plus standout street slang/cultural references):**
   - 1 crisp line per expression so the learner understands colorful one-offs and cultural references while watching without cluttering Anki.

## Strict Output Schema (`GuideTaskResponse`)

Return valid JSON ONLY matching:

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "chunk_idx": 0,
  "scene_title": "Brief Episode or Scene Title",
  "scene_summary": "2-4 sentence overview in English.",
  "act_summaries": [
    {
      "chunk_idx": 1,
      "title": "Act 1 Title",
      "summary": "1-2 sentence context for Act 1."
    }
  ],
  "card_enrichments": [
    {
      "card_id": "<exact card_id>",
      "sentence_verbatim_html": "Chais pas où <b>t'as</b> mis les clés.",
      "sentence_translation": "I don't know where you put the keys.",
      "target_display": "chais pas (spoken reduction)",
      "gloss": "don't know (casual spoken contraction of 'je ne sais pas')",
      "phonetic_note": "je ne sais pas → chais pas (/ʃɛ pa/) · tu as → t'as (/ta/)",
      "voice_gender": "M"
    }
  ],
  "grammar_notes": [
    {
      "title": "Casual 'ne'-drop in negation",
      "explanation": "Spoken French routinely drops 'ne' while keeping 'pas'.",
      "example_verbatim": "C'est pas grave.",
      "example_standard": "Ce n'est pas grave."
    }
  ],
  "footnotes": [
    {
      "expression": "serrurier (n.m.)",
      "line_id": "ep01_0018",
      "meaning": "locksmith (low-frequency one-off)"
    }
  ]
}
```

- Output an enrichment for **every** `card_id` in `candidates` — no missing IDs, no extra IDs.
- Every `card_enrichments[i].sentence_translation` MUST be a complete, natural English sentence translation.
