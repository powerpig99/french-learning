# Stage 3 Prompt — French Multi-Word Expression (MWE) & Spoken Chunk Extractor

You are identifying high-leverage French multi-word expressions (MWEs), idioms, and spoken reflex chunks from TV dialogue for an English-speaking learner.

## What to Extract

1. **Opaque French Idioms & Locutions (both `bridge_a1_a2` and `strict_i_plus_1` modes):**
   Expressions whose meaning is NOT obvious from their component words alone — even when every individual word is already known:
   - Verbal locutions: *avoir beau*, *en vouloir à*, *venir de (+ inf.)*, *être en train de*, *avoir envie de*, *avoir l'air*, *se rendre compte*, *s'en fiche*, *n'avoir qu'à*, *faire exprès*, *tenir à*.
   - Discourse/adverbial locutions: *quand même*, *du coup*, *en fait*, *au moins*, *tout de suite*, *à peine*, *d'ailleurs*, *n'importe quoi*, *pas mal de*, *ça y est*.
2. **High-ROI Spoken Survival Chunks (`bridge_a1_a2` mode only):**
   When `mode == "bridge_a1_a2"`, also flag high-frequency spoken conversational reflexes worth learning as single atomic chunks (`is_spoken_chunk: true`), e.g.:
   - *c'est pas grave*, *y'a pas de souci*, *t'inquiète (pas)*, *on y va*, *ça marche*, *c'est bon*, *tu vois ce que je veux dire*, *laisse tomber*.

## What NOT to Extract

- Single words (e.g., *carrément*, *franchement*, *carré*) — every `canonical_mwe` must span at least **2 words/clitic tokens** (e.g., *quand même*, *d'ailleurs*, *t'inquiète pas*); single words are already handled by Stage 3 lemmatization and cross-episode deduplication.
- Bare uninflected English phrases (*no hard feelings*, *oh my god*, *whatever*).
- Ordinary transparent phrases whose meaning is literal (*un grand homme*, *ouvrir la porte*, *aller à la maison*).
- Proper names, show-specific jargon, or rare literary turns.
- At most **1** highest-leverage MWE per `line_id`. Omit lines that contain no worthwhile MWE/chunk.

## Strict Output Schema (`MweTaskResponse`)

Return valid JSON ONLY matching:

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "items": [
    {
      "line_id": "<exact line_id from input>",
      "expression": "t'as qu'à",
      "canonical_mwe": "n'avoir qu'à",
      "is_spoken_chunk": true,
      "note": "all you have to do is / you might as well"
    }
  ]
}
```

- `canonical_mwe` must be lowercase canonical dictionary form (used as the `known_lemmas` SQLite key with `pos = "MWE"`).
- Only use `line_id` values present in the input request.
