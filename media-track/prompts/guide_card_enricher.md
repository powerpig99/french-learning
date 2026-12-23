# Stage 4b Prompt — Per-Card Enrichment Shard (Full Translations, Glosses & Phonetic Cues)

You are enriching one independent shard (`shard_idx` of `total_shards`) of curated French immersion flashcards for an English-speaking learner. Each candidate includes its spoken line, standard written form, target lemma/MWE, and surrounding `prev_context` / `next_context` dialogue lines for accurate scene-context disambiguation.

## Requirements (One Entry per `card_id` in `candidates`)

For **every** item in `candidates`, emit one `CardEnrichment` object:

- `card_id`: Exact `card_id` from the input candidate.
- `sentence_verbatim_html`: Exact `sentence_verbatim` text with ONLY the target word/expression wrapped in `<b>...</b>` (escape any literal HTML characters outside `<b>`).
- `sentence_translation`: **MANDATORY full natural English translation of the entire French sentence** in scene context (using `prev_context` / `next_context` to resolve pronouns, tense, and register). Never leave empty and never substitute a bare word gloss.
- `target_display`: Clean dictionary header with POS/gender, e.g. `se rendre compte (loc. verb.)`, `clé (n.f.)`, `lâcher (v.)`.
- `gloss`: **Strictly 1 concise English line** capturing the exact contextual meaning of the target word/expression in this scene (avoid dictionary walls of text).
- `phonetic_note`: Concise spoken-reduction, elision, silent-letter, or liaison cue if relevant (e.g., `je ne sais pas → chais pas /ʃɛ pa/ · silent -s`); empty string `""` if straightforward.
- `voice_gender`: `"F"` or `"M"` inferred from speaker/agreement/context so `edge-tts` SlowAudio picks Denise (`F`) or Henri (`M`).

## Strict Output Schema (`GuideCardShardResponse`)

Return valid JSON ONLY matching:

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "chunk_idx": 0,
  "shard_idx": 1,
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
  ]
}
```

- Output an enrichment for **every** `card_id` in `candidates` — no missing IDs, no extra IDs.
- Every `card_enrichments[i].sentence_translation` MUST be a complete, natural English sentence translation.
