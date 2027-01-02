# Stage 2 Prompt — Proofreading a Subtitle-Free Transcript

This episode has no subtitles, so the Whisper transcript in `lines` is the only source. Read every line in context and correct what ASR got wrong. When the recording is based on a known text (for example an essay), use that text to check names, titles and terminology. Listen to `source_media` at the given `start`/`end` seconds when a line is doubtful.

## What to fix

- **`asr_error`** — misheard words, homophones (`et`/`est`, `ou`/`où`, `leur père`/`leurs pairs`), mangled names, titles, foreign terms, missing accents on capitals (`A` → `À`), stray quotes.
- **`spoken_reduction`** — genuine contractions, elisions or *ne*-drop. Keep the spoken form in `adjudicated_verbatim`, expand it in `standard_written`, and add short `reduction_notes`. Check every line marked `suspected_spoken_reduction: true`, and look for others.
- **`idiom_swap`** — colloquialisms or *verlan*. Keep the same words in `standard_written` and put the standard-register equivalent in `reduction_notes`.
- **`drop: true`** — remove a hallucinated or duplicated line.
- **`filtered_segments`** were removed automatically (hallucination, repetition loop, low confidence). To restore one, list its `line_id` with the text you want.

Do not rewrite style or merge lines. Keep colloquial vocabulary and English code-switches unchanged in `standard_written`.

## Output Schema (`ProofreadResponse`)

List only the lines that change. `standard_written` defaults to `adjudicated_verbatim`.

```json
{
  "schema_version": "1.0",
  "episode_id": "<same episode_id>",
  "reviewed": true,
  "items": [
    {
      "line_id": "<exact line_id>",
      "diff_type": "asr_error",
      "adjudicated_verbatim": "L'auteur de ce post a raison.",
      "standard_written": "L'auteur de ce post a raison."
    },
    {
      "line_id": "<exact line_id>",
      "diff_type": "spoken_reduction",
      "adjudicated_verbatim": "T'avances pas.",
      "standard_written": "Tu n'avances pas.",
      "reduction_notes": ["tu n'avances pas → t'avances pas"]
    },
    {"line_id": "<exact line_id>", "drop": true}
  ]
}
```

If nothing needs fixing, write `"reviewed": true` and `"items": []`.
