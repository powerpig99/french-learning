# Stage 4a Prompt — Macro Episode / Film Overview, Act Map, Grammar & Footnotes

You are producing the **macro-level** study overview for a French TV episode or feature film (whole title when `chunk_idx == 0`, or a single chunk when `chunk_idx >= 1`) for an English-speaking learner. Per-card enrichments are handled separately in parallel card shards — do **not** output `card_enrichments` here.

## Objectives

1. **Title, Summary & Act Breakdown (`scene_title`, `scene_summary`, `act_summaries`):**
   - `scene_title`: Concise 3–8 word title capturing the episode or film.
   - `scene_summary`: 2–4 crisp sentences in English giving narrative context without spoiling twists unnecessarily.
   - `act_summaries` *(required when `chunk_idx == 0`)*: One entry (`chunk_idx`, `title`, `summary`) for **every** act in `act_spans`, providing a spoiler-light 1–2 sentence roadmap of each act (~10 min for TV episodes, ~15–25 min for feature films).

2. **Key Spoken Grammar & Pragmatic Notes (`grammar_notes` — 5 to 8 notes for an episode, 6 to 10 for a feature film):**
   - Synthesize the highest-leverage recurring spoken French patterns seen across the full transcript without repetition (e.g., *ne*-drop, *t'as/t'es* clitic elisions, *on* for *nous*, left-dislocation, *tu* vs. *vous* register shifts, *verlan* / street slang).
   - Anchor each note in a real spoken example from `lines` alongside its standard written form.

3. **One-Line Footnotes (`footnotes` — for `guide_only` items plus standout street slang / cultural references):**
   - 1 crisp English line per expression so the learner catches colorful one-offs and cultural references while watching without cluttering Anki.

## Strict Output Schema (`GuideOverviewResponse`)

Return valid JSON ONLY matching:

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "chunk_idx": 0,
  "scene_title": "Brief Episode or Film Title",
  "scene_summary": "2-4 sentence overview in English.",
  "act_summaries": [
    {
      "chunk_idx": 1,
      "title": "Act 1 Title",
      "summary": "1-2 sentence roadmap for Act 1."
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

- Include an `act_summaries` entry for every `chunk_idx` listed in `act_spans` when `chunk_idx == 0`.
- Only cite `line_id` values present in `lines` / `guide_only`.
