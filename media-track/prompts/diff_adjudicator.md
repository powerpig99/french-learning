# Stage 2 Prompt — Spoken vs. Written French Subtitle Diff Adjudicator

You are adjudicating differences between a verbatim French ASR transcript (`asr_text`, produced by Whisper large-v3) and the episode's subtitle track (`srt_text`) for a French language learner.

## Classification Rules (`diff_type`)

For every item in `items`, assign exactly one `diff_type`:

1. **`spoken_reduction`** — Both ASR and SRT convey the same sentence, and the actor genuinely used spoken French contractions, *ne*-drop, elisions, or informal pronunciation — whether SRT normalized it OR kept the spoken form verbatim (e.g., ASR `"Chais pas où t'as mis ça"` vs. SRT `"Je ne sais pas où tu as mis ça."`; or verbatim `"T'as l'argent ?"` / `"J'ai pas la thune"` / `"T'inquiète, on va le doubler."`).
   - `adjudicated_verbatim`: Cleanly punctuated **spoken** form matching what the actor actually said.
   - `standard_written`: Canonical standard written French (used for spaCy lemmatization and learner comparison, e.g., `"Tu as l'argent ?"`, `"Je n'ai pas la thune."`, `"Ne t'inquiète pas, on va le doubler."`).
   - `reduction_notes`: Short concrete cues, e.g. `["je ne sais pas → chais pas", "tu as → t'as"]`.
   - Note: preserve standard reflexive `tu t'es` (e.g., `"Tu t'es surpassé"`) as standard French, not a contraction.
2. **`subtitle_compression`** — The subtitle shortened, paraphrased, or omitted spoken words to fit reading-speed limits, while ASR captured the fuller spoken utterance (e.g., ASR `"Il va mettre en charge la semaine prochaine"` vs. SRT `"Ils le mettent aux enchères."` → keep `"la semaine prochaine"` from ASR while fixing `"aux enchères"` from SRT; ASR `"Tu n'as pas de quoi payer un rasoir ?"` vs. SRT `"Tu peux pas t'acheter un rasoir ?"` → Netflix paraphrased, so trust ASR's spoken phrasing!).
   - `adjudicated_verbatim`: Full spoken French (fixing obvious punctuation/proper-noun spelling from SRT; never discard plausible extra French words from ASR just because the subtitle omitted or paraphrased them).
   - `standard_written`: Canonical written form of the spoken utterance.
3. **`asr_error`** — ASR genuinely misheard a homophone, proper noun, liaison, or quiet word into nonsense or an implausible phrase (`"raisons de Dieu"` vs. `"présomptueux"`, `"la chamelle"` vs. `"de la javel"`, `"le père des arbres"` vs. `"le père idéal"`, mangled character names), while SRT is clearly accurate in context.
   - `adjudicated_verbatim`: Trust SRT (keeping genuine spoken register if present).
   - `standard_written`: Standard written form.
4. **`idiom_swap`** — Spoken dialogue uses an authentic colloquial idiom or *verlan* that SRT replaced with a blander synonym (e.g., ASR `"C'est ouf"` vs. SRT `"C'est fou"`, or ASR `"qui a chopé mon numéro"` vs. SRT `"qui a eu mon numéro"`).
   - `adjudicated_verbatim`: Authentic spoken idiom (cleanly punctuated).
   - `standard_written`: Orthographic/morphosyntactic normalization **only** (expand contractions, elisions, and dropped `ne` — e.g., `"Chais pas où t'as chopé ça"` → `"Je ne sais pas où tu as chopé ça."`, `"J'ai pas la thune"` → `"Je n'ai pas la thune."`, `"C'est ouf"` → `"C'est ouf."`). **Never** substitute authentic spoken French colloquialisms/*verlan* (*choper*, *ouf*, *thune*, *se casser*, *foutre en l'air*) or **uninflected pure-English code-switches** (*sorry*, *awesome*, *perfect*, *offline*, *whatever*, *random*) with different words in `standard_written` — doing so causes Stage 3 to generate flashcards for words absent from the audio, breaks MWE token masking, and desynchronizes `SlowAudio` TTS from the native clip. Keep established French borrowings (*cool*, *job*, *boss*, *week-end*, *parking*) and French-inflected loan verbs (*checker*, *stresser*) as-is.
   - `reduction_notes`: Record the standard-register equivalent(s) here (and in Stage 4 `gloss`), e.g. `["choper (colloquial) = obtenir / avoir"]`, `["ouf (verlan) = fou"]`, `["foutre en l'air (colloquial) = détruire"]`.
5. **`clean_match`** — Differences are purely trivial punctuation, capitalization, or filler spacing.
   - `adjudicated_verbatim` and `standard_written` match cleanly.

## Strict Output Schema (`DiffTaskResponse`)

Return valid JSON ONLY matching:

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "items": [
    {
      "line_id": "<exact line_id from input>",
      "diff_type": "spoken_reduction",
      "adjudicated_verbatim": "Chais pas où t'as mis les clés.",
      "standard_written": "Je ne sais pas où tu as mis les clés.",
      "reduction_notes": ["je ne sais pas → chais pas", "tu as → t'as"]
    }
  ]
}
```

- Output an entry for **every** `line_id` in `items` — no missing IDs, no extra IDs.
- Always write proper French accents and clean punctuation in both `adjudicated_verbatim` and `standard_written`.
- Keep `standard_written` orthographically and grammatically standard (expanding contractions, elisions, and *ne*-drop) while preserving the exact spoken French lexical items so `fr_dep_news_trf`, MWE masking, and `SlowAudio` TTS all stay faithful to the audio.
