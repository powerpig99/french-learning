"""
Shared Edge-TTS synthesis, Anki .apkg/.tsv packaging, and default-on AnkiConnect + AnkiWeb sync
for all French Tutoring session builders (scripts/build_class_01.py, 02, 03, ...).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable

HTML_TAG_RE = re.compile(r"<[^>]+>")

# Shared TTS normalization applied ONLY to Edge-TTS input strings so displayed French stays standard
# while ensuring natural liaisons, clean arrow pauses, and ordinal readings across all sessions.
DEFAULT_TTS_LIAISON_PATCHES = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
    (" → ", " ... "),
    ("1er ", "premier "),
]


def prepare_tts_text(text: str, extra_patches: list[tuple[str, str]] | None = None) -> str:
    out = text
    for src, dst in DEFAULT_TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    if extra_patches:
        for src, dst in extra_patches:
            out = out.replace(src, dst)
    return out


# Single source of truth for the clickable French accent & symbol bar in typing cards.
# validate_cards() checks that every non-ASCII character in every card's French text is covered here.
TYPING_BAR_LETTERS: list[tuple[str, str]] = [
    ("é", "É"),
    ("è", "È"),
    ("ê", "Ê"),
    ("ë", "Ë"),
    ("à", "À"),
    ("â", "Â"),
    ("ç", "Ç"),
    ("î", "Î"),
    ("ï", "Ï"),
    ("ô", "Ô"),
    ("ù", "Ù"),
    ("û", "Û"),
    ("œ", "Œ"),
    ("'", "'"),
]
TYPING_BAR_SYMBOLS: list[tuple[str, str]] = [
    ("«", "French opening quote «"),
    ("»", "French closing quote »"),
    ("—", "Em dash —"),
    ("→", "Arrow →"),
]
TYPING_BAR_CHARS: set[str] = {ch for pair in TYPING_BAR_LETTERS for ch in pair} | {
    sym for sym, _ in TYPING_BAR_SYMBOLS
}


def strip_html_tags(html_text: str) -> str:
    return html.unescape(HTML_TAG_RE.sub("", html_text)).strip()


def validate_cards(
    cards: list[dict],
    categories: list[tuple[str, str, str]],
    expected_count: int | None = None,
) -> None:
    """
    Enforce structural, typing-bar, and displayed-vs-spoken invariants across all session cards.
    Supports dynamic session sizing (as many cards as genuinely needed; pass expected_count
    only when asserting a specific count) and single-source authoring (`french` auto-derived
    from `french_html` when omitted, strict parity enforced when both are present).
    """
    assert len(cards) > 0, "Session CARDS list cannot be empty"
    card_ids = {c["id"] for c in cards}
    assert len(card_ids) == len(cards), (
        f"Duplicate card IDs: unique={len(card_ids)}, total={len(cards)}"
    )
    if expected_count is not None:
        assert len(cards) == expected_count, (
            f"Wrong card count: total={len(cards)}, expected={expected_count}"
        )
    cat_keys = {k for k, _, _ in categories}
    for c in cards:
        assert c["cat_key"] in cat_keys, f"Unknown category {c['cat_key']} on {c['id']}"
        raw_html = (c.get("french_html") or "").strip()
        assert raw_html, f"Missing french_html on {c['id']}"
        plain_html = strip_html_tags(raw_html)
        assert plain_html, f"Empty text after stripping HTML on {c['id']}"
        raw_fr = (c.get("french") or "").strip()
        if not raw_fr:
            c["french"] = plain_html
        else:
            assert plain_html == raw_fr, (
                f"Displayed FrenchHTML != spoken French on {c['id']}: "
                f"french_html={plain_html!r} vs french={raw_fr!r}"
            )
        assert (c.get("english") or "").strip(), (
            f"Missing English prompt on {c['id']} (required by Production EN → Type FR card)"
        )
        uncovered = sorted({ch for ch in c["french"] if ord(ch) > 127 and ch not in TYPING_BAR_CHARS})
        assert not uncovered, (
            f"Uncovered non-ASCII char(s) {uncovered!r} on {c['id']} ({c['french']!r}): "
            "normalize to ASCII (e.g. curly apostrophe → ') or add to TYPING_BAR_LETTERS/TYPING_BAR_SYMBOLS in tutoring_common.py"
        )


def audio_spec_hash(tts_input: str, voice: str, rate: str) -> str:
    """Return a compact 16-hex digest for an audio clip's synthesis spec."""
    return hashlib.sha256(f"{voice}|{rate}|{tts_input}".encode("utf-8")).hexdigest()[:16]


def _normalize_manifest_entry(val: str | dict[str, str]) -> str:
    if isinstance(val, str):
        return val
    return audio_spec_hash(val["tts_input"], val["voice"], val["rate"])


def reconcile_audio_manifest(
    jobs_specs: dict[str, str],
    audio_dir: Path,
    manifest_path: Path | None,
) -> tuple[int, int]:
    """
    Compare planned filename -> spec_hash against an existing compact manifest.
    When manifest_path exists, unlinks stale MP3s whose spec changed (or became untracked)
    and prunes orphaned MP3s dropped from the build plan.
    Seamlessly reads legacy dict-valued manifests during format migration.
    """
    if not manifest_path or not manifest_path.exists():
        return 0, 0
    raw_prev = json.loads(manifest_path.read_text(encoding="utf-8"))
    prev_hashes = {fn: _normalize_manifest_entry(v) for fn, v in raw_prev.items()}

    invalidated = 0
    for fn, spec_hash in jobs_specs.items():
        out_path = audio_dir / fn
        if out_path.exists() and prev_hashes.get(fn) != spec_hash:
            out_path.unlink()
            invalidated += 1

    pruned = 0
    for orphan_fn in sorted(set(prev_hashes) - set(jobs_specs)):
        orphan_path = audio_dir / orphan_fn
        if orphan_path.exists():
            orphan_path.unlink()
            pruned += 1

    if invalidated or pruned:
        print(
            f"  [audio] Invalidated {invalidated} stale MP3(s), pruned {pruned} orphan MP3(s).",
            flush=True,
        )
    return invalidated, pruned


def write_audio_manifest(jobs_specs: dict[str, str], manifest_path: Path) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(jobs_specs, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

VOICES = {
    "F": "fr-FR-DeniseNeural",
    "M": "fr-FR-HenriNeural",
}

SLOW_RATE = "-25%"
ANKICONNECT_URL = "http://127.0.0.1:8765"
CARD_TEMPLATE_NAME = "Recognition & Listening (FR → EN)"
DICTATION_TEMPLATE_NAME = "Dictation (Audio → Type FR)"
PRODUCTION_TEMPLATE_NAME = "Production (EN → Type FR)"

NOTE_FIELD_NAMES = [
    "NoteID",
    "Category",
    "Register",
    "VoiceLabel",
    "French",
    "FrenchHTML",
    "English",
    "IPA",
    "SoundCue",
    "GrammarNote",
    "SpeakingCue",
    "AudioNormal",
    "AudioSlow",
]

ANKI_CSS = """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 18px;
  line-height: 1.5;
  color: #1c2434;
  background-color: #f6f7fb;
  margin: 0;
  padding: 18px 14px;
  text-align: left;
}
.nightMode .card {
  color: #e8edf7;
  background-color: #131822;
}
.wrap {
  max-width: 640px;
  margin: 0 auto;
  background: #ffffff;
  border-radius: 16px;
  padding: 22px 24px;
  box-shadow: 0 6px 24px rgba(15, 23, 42, 0.08);
  border: 1px solid #e5e9f2;
}
.nightMode .wrap {
  background: #1c2331;
  border-color: #2d374c;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 16px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.pill {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  background: #eef2ff;
  color: #3730a3;
}
.nightMode .pill {
  background: #273056;
  color: #c7d2fe;
}
.reg {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
}
.nightMode .reg {
  background: #283244;
  color: #cbd5e1;
}
.voice {
  margin-left: auto;
  color: #64748b;
  font-weight: 500;
}
.nightMode .voice {
  color: #94a3b8;
}
.fr-sentence {
  font-size: 27px;
  font-weight: 650;
  line-height: 1.38;
  color: #0f172a;
  margin: 10px 0 16px 0;
  letter-spacing: -0.01em;
}
.nightMode .fr-sentence {
  color: #f8fafc;
}
.fr-sentence.blurred {
  filter: blur(9px);
  user-select: none;
  cursor: pointer;
}
.hl {
  color: #1d4ed8;
  background: rgba(59, 130, 246, 0.11);
  padding: 1px 5px;
  border-radius: 6px;
}
.nightMode .hl {
  color: #93c5fd;
  background: rgba(96, 165, 250, 0.18);
}
.audio-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.audio-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.nightMode .audio-chip {
  background: #232c3d;
  border-color: #354158;
  color: #cbd5e1;
}
.toggle-btn {
  margin-left: auto;
  background: transparent;
  border: 1px dashed #cbd5e1;
  color: #64748b;
  border-radius: 8px;
  padding: 5px 10px;
  font-size: 12px;
  cursor: pointer;
}
.nightMode .toggle-btn {
  border-color: #475569;
  color: #94a3b8;
}
.english {
  font-size: 21px;
  font-weight: 600;
  color: #0f766e;
  margin-bottom: 14px;
}
.nightMode .english {
  color: #5eead4;
}
.pron-box {
  background: #f8fafc;
  border-left: 3px solid #3b82f6;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 12px;
}
.nightMode .pron-box {
  background: #232c3e;
  border-left-color: #60a5fa;
}
.ipa {
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 15px;
  color: #1e40af;
  font-weight: 600;
}
.nightMode .ipa {
  color: #93c5fd;
}
.sound-cue {
  font-size: 14px;
  color: #475569;
  margin-top: 3px;
}
.nightMode .sound-cue {
  color: #cbd5e1;
}
.note-box {
  font-size: 15px;
  color: #334155;
  background: #fffbeb;
  border-left: 3px solid #f59e0b;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 12px;
}
.nightMode .note-box {
  background: #2b2619;
  color: #fde68a;
  border-left-color: #fbbf24;
}
.speak-box {
  font-size: 14px;
  color: #3730a3;
  background: #eef2ff;
  border-radius: 8px;
  padding: 9px 13px;
  margin-top: 10px;
}
.nightMode .speak-box {
  background: #222947;
  color: #c7d2fe;
}
.label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 700;
  opacity: 0.75;
  display: block;
  margin-bottom: 2px;
}
.mode-pill {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
}
.mode-dict {
  background: #e0f2fe;
  color: #0369a1;
}
.nightMode .mode-dict {
  background: #16324a;
  color: #7dd3fc;
}
.mode-prod {
  background: #d1fae5;
  color: #047857;
}
.nightMode .mode-prod {
  background: #13382c;
  color: #6ee7b7;
}
.prompt-label {
  font-size: 13px;
  font-weight: 600;
  color: #64748b;
  margin: 2px 0 10px 0;
}
.nightMode .prompt-label {
  color: #94a3b8;
}
.en-prompt {
  font-size: 24px;
  font-weight: 650;
  line-height: 1.38;
  color: #0f766e;
  margin: 6px 0 16px 0;
  letter-spacing: -0.01em;
}
.nightMode .en-prompt {
  color: #5eead4;
}
.hint-box {
  font-size: 16px;
  font-weight: 600;
  color: #0f766e;
  background: #f0fdfa;
  border-left: 3px solid #14b8a6;
  border-radius: 8px;
  padding: 9px 13px;
  margin: 0 0 14px 0;
}
.nightMode .hint-box {
  background: #132d2b;
  color: #5eead4;
  border-left-color: #2dd4bf;
}
.type-area {
  margin: 12px 0 8px 0;
}
input#typeans {
  width: 100% !important;
  box-sizing: border-box !important;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif !important;
  font-size: 20px !important;
  font-weight: 500;
  line-height: 1.4;
  padding: 12px 14px !important;
  border-radius: 12px !important;
  border: 1.5px solid #cbd5e1 !important;
  background: #f8fafc !important;
  color: #0f172a !important;
  outline: none;
  transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
}
input#typeans:focus {
  border-color: #2563eb !important;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15);
  background: #ffffff !important;
}
.nightMode input#typeans {
  background: #131926 !important;
  color: #f8fafc !important;
  border-color: #3b4a66 !important;
}
.nightMode input#typeans:focus {
  border-color: #60a5fa !important;
  box-shadow: 0 0 0 3px rgba(96, 165, 250, 0.2);
  background: #182032 !important;
}
.accent-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  margin-top: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  font-size: 12px;
  color: #64748b;
}
.nightMode .accent-bar {
  background: #232c3d;
  border-color: #354158;
  color: #94a3b8;
}
.accent-label {
  font-weight: 600;
  margin-right: 2px;
}
.accent-sep {
  width: 1px;
  height: 18px;
  background: #cbd5e1;
  margin: 0 2px;
}
.nightMode .accent-sep {
  background: #475569;
}
.accent-key {
  min-width: 31px;
  height: 30px;
  padding: 0 7px;
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #0f172a;
  border-radius: 7px;
  font-family: inherit;
  font-size: 15px;
  font-weight: 650;
  line-height: 1;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: border-color 0.12s, color 0.12s, background 0.12s;
}
.accent-key:hover {
  border-color: #2563eb;
  color: #1d4ed8;
  background: #eff6ff;
}
.nightMode .accent-key {
  background: #1c2331;
  border-color: #475569;
  color: #f8fafc;
}
.nightMode .accent-key:hover {
  border-color: #60a5fa;
  color: #93c5fd;
  background: #26334d;
}
.accent-shift.active,
.accent-shift.active:hover {
  background: #2563eb;
  border-color: #2563eb;
  color: #ffffff;
}
.nightMode .accent-shift.active,
.nightMode .accent-shift.active:hover {
  background: #3b82f6;
  border-color: #3b82f6;
  color: #ffffff;
}
.type-diff-box {
  margin-bottom: 14px;
}
#typeans:not(input) {
  display: block;
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 17px;
  line-height: 1.6;
  padding: 12px 14px;
  margin-top: 4px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  white-space: pre-wrap;
  word-break: break-word;
  text-align: left;
}
.nightMode #typeans:not(input) {
  background: #131926;
  border-color: #2d374c;
  color: #e2e8f0;
}
#typeans:not(input) .typeGood {
  background: #dcfce7;
  color: #14532d;
  border-radius: 3px;
  padding: 0 1px;
}
#typeans:not(input) .typeBad {
  background: #fee2e2;
  color: #991b1b;
  border-radius: 3px;
  padding: 0 1px;
}
#typeans:not(input) .typeMissed {
  background: #e2e8f0;
  color: #334155;
  border-radius: 3px;
  padding: 0 1px;
}
.nightMode #typeans:not(input) .typeGood {
  background: #14532d;
  color: #bbf7d0;
}
.nightMode #typeans:not(input) .typeBad {
  background: #7f1d1d;
  color: #fecaca;
}
.nightMode #typeans:not(input) .typeMissed {
  background: #334155;
  color: #cbd5e1;
}
#typearrow {
  color: #94a3b8;
  font-weight: 700;
}
"""

ANKI_FRONT = """
<div class="wrap">
  <div class="meta">
    <span class="pill">{{Category}}</span>
    <span class="reg">{{Register}}</span>
    <span class="voice">{{VoiceLabel}}</span>
  </div>

  <div id="frText" class="fr-sentence">{{FrenchHTML}}</div>

  <div class="audio-row">
    <div class="audio-chip">🔊 Natural {{AudioNormal}}</div>
    <button type="button" class="toggle-btn" onclick="var el=document.getElementById('frText'); el.classList.toggle('blurred');">👁 Blur / Reveal Text</button>
  </div>
</div>
"""

ANKI_BACK = """
{{FrontSide}}

<div class="wrap back-card" style="margin-top: 12px;">
  <div class="audio-row" style="margin-top: 0; margin-bottom: 14px;">
    <div class="audio-chip">🐢 Slow (0.75×) {{AudioSlow}}</div>
  </div>

  <div class="english">{{English}}</div>

  <div class="pron-box">
    <span class="label">Pronunciation &amp; Liaison</span>
    <div class="ipa">{{IPA}}</div>
    <div class="sound-cue">{{SoundCue}}</div>
  </div>

  <div class="note-box">
    <span class="label">Grammar &amp; Usage Note</span>
    {{GrammarNote}}
  </div>

  <div class="speak-box">
    <span class="label">Live Speaking Reflex</span>
    {{SpeakingCue}}
  </div>
</div>
<script>
  (function() {
    var fr = document.getElementById('frText');
    if (fr) fr.classList.remove('blurred');
    var btn = document.querySelector('.toggle-btn');
    if (btn) btn.style.display = 'none';
  })();
</script>
"""

_ACCENT_BAR_HTML = (
    '\n  <div class="accent-bar" id="frAccentBar">\n'
    '    <span class="accent-label">Accents:</span>\n'
    '    <button type="button" class="accent-key accent-shift" data-shift="1" title="Toggle uppercase (or Shift+click any letter)">⇧</button>\n'
    + "".join(
        f'    <button type="button" class="accent-key" data-lower="{lo}" data-upper="{up}">{lo}</button>\n'
        for lo, up in TYPING_BAR_LETTERS
    )
    + '    <span class="accent-sep" aria-hidden="true"></span>\n'
    + "".join(
        f'    <button type="button" class="accent-key" data-lower="{sym}" data-upper="{sym}" title="{title}">{sym}</button>\n'
        for sym, title in TYPING_BAR_SYMBOLS
    )
    + "  </div>\n"
)

_TYPING_FRONT_SCRIPT = """
<script>
  (function() {
    var bar = document.getElementById('frAccentBar');
    var inp = document.querySelector('input#typeans');
    if (bar && !inp) {
      bar.style.display = 'none';
    }
    var hintBtn = document.getElementById('hintToggleBtn');
    var hintBox = document.getElementById('dictHint');
    if (hintBtn && hintBox) {
      hintBtn.addEventListener('mousedown', function(e) { e.preventDefault(); });
      hintBtn.addEventListener('click', function() {
        var open = hintBox.style.display !== 'none';
        hintBox.style.display = open ? 'none' : 'block';
        hintBtn.textContent = open ? '💡 English Hint' : '🙈 Hide Hint';
        if (inp) inp.focus();
      });
    }
    if (!bar || !inp) return;
    inp.setAttribute('autocomplete', 'off');
    inp.setAttribute('autocorrect', 'off');
    inp.setAttribute('autocapitalize', 'off');
    inp.setAttribute('spellcheck', 'false');
    if (!inp.getAttribute('placeholder')) {
      inp.setAttribute('placeholder', 'Type the French sentence…');
    }
    var shifted = false;
    var shiftBtn = bar.querySelector('[data-shift="1"]');
    var charBtns = bar.querySelectorAll('.accent-key[data-lower]');
    function syncCase() {
      if (shiftBtn) shiftBtn.classList.toggle('active', shifted);
      for (var i = 0; i < charBtns.length; i++) {
        var b = charBtns[i];
        b.textContent = shifted ? b.getAttribute('data-upper') : b.getAttribute('data-lower');
      }
    }
    if (shiftBtn) {
      shiftBtn.addEventListener('mousedown', function(e) { e.preventDefault(); });
      shiftBtn.addEventListener('click', function() {
        shifted = !shifted;
        syncCase();
        inp.focus();
      });
    }
    for (var i = 0; i < charBtns.length; i++) {
      (function(btn) {
        btn.addEventListener('mousedown', function(e) { e.preventDefault(); });
        btn.addEventListener('click', function(e) {
          var useUpper = shifted || e.shiftKey;
          var ch = useUpper ? btn.getAttribute('data-upper') : btn.getAttribute('data-lower');
          var s = (typeof inp.selectionStart === 'number') ? inp.selectionStart : inp.value.length;
          var end = (typeof inp.selectionEnd === 'number') ? inp.selectionEnd : inp.value.length;
          inp.value = inp.value.slice(0, s) + ch + inp.value.slice(end);
          inp.focus();
          var pos = s + ch.length;
          if (typeof inp.setSelectionRange === 'function') {
            inp.setSelectionRange(pos, pos);
          }
          inp.dispatchEvent(new Event('input', { bubbles: true }));
          if (shifted) {
            shifted = false;
            syncCase();
          }
        });
      })(charBtns[i]);
    }
  })();
</script>
"""

_TYPING_BACK_CLEANUP_SCRIPT = r"""
<script>
  (function() {
    var selectors = ['.prompt-label', '#frAccentBar', '#hintToggleBtn', '#dictHint'];
    for (var i = 0; i < selectors.length; i++) {
      var el = document.querySelector(selectors[i]);
      if (el) el.style.display = 'none';
    }
    var ta = document.getElementById('typeans');
    var dl = document.getElementById('typeDiffLabel');
    if (dl && ta && ta.tagName !== 'INPUT' && ta.textContent.trim()) {
      dl.style.display = 'block';
    }
    // Lenient check: when the typed answer differs only in punctuation, arrows,
    // dashes, guillemets, case or spacing, show it as correct. Any other
    // difference keeps Anki's own diff untouched.
    try {
      var arrow = document.getElementById('typearrow');
      var expectedEl = document.querySelector('.back-card .fr-sentence');
      if (!ta || !arrow || !expectedEl || ta.tagName === 'INPUT') return;
      var lenient = function(s) {
        s = String(s || '');
        if (s.normalize) s = s.normalize('NFC');
        return s.toLowerCase()
          .replace(/[\u2018\u2019\u02bc`]/g, "'")
          .replace(/->|=>/g, ' ')
          .replace(/[.,;:!?\u2026\u00ab\u00bb"\u201c\u201d()\[\]\/\u2010-\u2015\u2190-\u21ff\u2794\u27a1-]/g, ' ')
          .replace(/\s+/g, ' ')
          .replace(/^ | $/g, '');
      };
      var typed = '';
      var node = ta.firstChild;
      while (node && node !== arrow) {
        if (node.nodeType === 3) {
          typed += node.nodeValue;
        } else if (node.nodeType === 1 && !/(^|\s)typeMissed(\s|$)/.test(node.className || '')) {
          typed += node.textContent;
        }
        node = node.nextSibling;
      }
      if (node !== arrow) return;
      var expected = expectedEl.textContent;
      var a = lenient(typed);
      if (!a || a !== lenient(expected)) return;
      while (ta.firstChild) ta.removeChild(ta.firstChild);
      var good = document.createElement('span');
      good.className = 'typeGood';
      good.textContent = expected;
      ta.appendChild(good);
      if (dl) dl.textContent = 'Correct (punctuation ignored)';
    } catch (err) {}
  })();
</script>
"""

ANKI_DICTATION_FRONT = (
    """
<div class="wrap">
  <div class="meta">
    <span class="pill">{{Category}}</span>
    <span class="reg">{{Register}}</span>
    <span class="mode-pill mode-dict">🎧 Dictation · Type FR</span>
    <span class="voice">{{VoiceLabel}}</span>
  </div>

  <div class="prompt-label">Listen and type the French sentence:</div>

  <div class="audio-row" style="margin-top: 4px; margin-bottom: 12px;">
    <div class="audio-chip">🔊 Natural {{AudioNormal}}</div>
    <button type="button" class="toggle-btn" id="hintToggleBtn">💡 English Hint</button>
  </div>

  <div id="dictHint" class="hint-box" style="display: none;">{{English}}</div>

  <div class="type-area">
    <span id="typeDiffLabel" class="label" style="display: none;">Your Typed Check</span>
    {{type:French}}
  </div>
"""
    + _ACCENT_BAR_HTML
    + """</div>
"""
    + _TYPING_FRONT_SCRIPT
)

ANKI_DICTATION_BACK = (
    """
{{FrontSide}}
<hr id="answer" style="display: none;">

<div class="wrap back-card" style="margin-top: 12px;">
  <div class="audio-row" style="margin-top: 0; margin-bottom: 14px;">
    <div class="audio-chip">🐢 Slow (0.75×) {{AudioSlow}}</div>
  </div>

  <div class="fr-sentence" style="margin-top: 4px;">{{FrenchHTML}}</div>

  <div class="english">{{English}}</div>

  <div class="pron-box">
    <span class="label">Pronunciation &amp; Liaison</span>
    <div class="ipa">{{IPA}}</div>
    <div class="sound-cue">{{SoundCue}}</div>
  </div>

  <div class="note-box">
    <span class="label">Grammar &amp; Usage Note</span>
    {{GrammarNote}}
  </div>

  <div class="speak-box">
    <span class="label">Live Speaking Reflex</span>
    {{SpeakingCue}}
  </div>
</div>
"""
    + _TYPING_BACK_CLEANUP_SCRIPT
)

ANKI_PRODUCTION_FRONT = (
    """
<div class="wrap">
  <div class="meta">
    <span class="pill">{{Category}}</span>
    <span class="reg">{{Register}}</span>
    <span class="mode-pill mode-prod">✍️ Production · EN → FR</span>
    <span class="voice">{{VoiceLabel}}</span>
  </div>

  <div class="prompt-label">Translate and type in French:</div>

  <div class="en-prompt">{{English}}</div>

  <div class="type-area">
    <span id="typeDiffLabel" class="label" style="display: none;">Your Typed Check</span>
    {{type:French}}
  </div>
"""
    + _ACCENT_BAR_HTML
    + """</div>
"""
    + _TYPING_FRONT_SCRIPT
)

ANKI_PRODUCTION_BACK = (
    """
{{FrontSide}}
<hr id="answer" style="display: none;">

<div class="wrap back-card" style="margin-top: 12px;">
  <div class="fr-sentence" style="margin-top: 4px;">{{FrenchHTML}}</div>

  <div class="audio-row" style="margin-top: 0; margin-bottom: 14px;">
    <div class="audio-chip">🔊 Natural {{AudioNormal}}</div>
    <div class="audio-chip">🐢 Slow (0.75×) {{AudioSlow}}</div>
  </div>

  <div class="pron-box">
    <span class="label">Pronunciation &amp; Liaison</span>
    <div class="ipa">{{IPA}}</div>
    <div class="sound-cue">{{SoundCue}}</div>
  </div>

  <div class="note-box">
    <span class="label">Grammar &amp; Usage Note</span>
    {{GrammarNote}}
  </div>

  <div class="speak-box">
    <span class="label">Live Speaking Reflex</span>
    {{SpeakingCue}}
  </div>
</div>
"""
    + _TYPING_BACK_CLEANUP_SCRIPT
)

ANKI_TEMPLATES = [
    {
        "Name": CARD_TEMPLATE_NAME,
        "Front": ANKI_FRONT,
        "Back": ANKI_BACK,
    },
    {
        "Name": DICTATION_TEMPLATE_NAME,
        "Front": ANKI_DICTATION_FRONT,
        "Back": ANKI_DICTATION_BACK,
    },
    {
        "Name": PRODUCTION_TEMPLATE_NAME,
        "Front": ANKI_PRODUCTION_FRONT,
        "Back": ANKI_PRODUCTION_BACK,
    },
]


def parse_build_args(session_label: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            f"Build {session_label} neural audio, workbook data.js, .apkg/.tsv, "
            "and sync directly to Anki Desktop + AnkiWeb via AnkiConnect (default-on)."
        )
    )
    parser.add_argument(
        "--no-anki-sync",
        action="store_true",
        help="Skip AnkiConnect push (still writes offline .apkg and .tsv).",
    )
    parser.add_argument(
        "--anki-only",
        action="store_true",
        help="Only run AnkiConnect push + AnkiWeb sync (reuses existing MP3s).",
    )
    parser.add_argument(
        "--no-ankiweb-sync",
        action="store_true",
        help="Push to local Anki Desktop via AnkiConnect without triggering AnkiWeb cloud sync.",
    )
    parser.add_argument(
        "--delete-obsolete",
        action="store_true",
        help="Permanently delete Anki notes removed from the source data (default: suspend and tag them).",
    )
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Only rewrite workbook data.js from existing audio (no TTS, no .apkg, no Anki).",
    )
    return parser.parse_args()


async def _synthesize_one(
    sem: asyncio.Semaphore,
    audio_dir: Path,
    prepare_tts_fn: Callable[[str], str],
    filename: str,
    text: str,
    voice_code: str,
    rate: str,
    stats: dict,
) -> None:
    out_path = audio_dir / filename
    if out_path.exists() and out_path.stat().st_size > 1000:
        stats["skipped"] += 1
        return

    import edge_tts

    voice = VOICES[voice_code]
    tts_input = prepare_tts_fn(text)
    tmp_path = audio_dir / f".tmp_{filename}"

    for attempt in range(1, 5):
        async with sem:
            try:
                comm = edge_tts.Communicate(tts_input, voice, rate=rate)
                data = bytearray()
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        data.extend(chunk["data"])
                if len(data) < 500:
                    raise RuntimeError(f"Empty audio ({len(data)} bytes) for {filename}")
                tmp_path.write_bytes(data)
                tmp_path.replace(out_path)
                stats["generated"] += 1
                stats["generated_files"].append(filename)
                done = stats["generated"] + stats["skipped"]
                if done % 50 == 0 or done == stats["total"]:
                    print(
                        f"  [audio] {done}/{stats['total']} ready "
                        f"(generated={stats['generated']}, cached={stats['skipped']})",
                        flush=True,
                    )
                return
            except Exception as exc:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                if attempt == 4:
                    stats["failed"].append((filename, str(exc)))
                    print(f"  [ERROR] Failed {filename}: {exc}", flush=True)
                    return
                await asyncio.sleep(0.8 * attempt)


async def generate_all_audio(
    jobs: list[tuple[str, str, str, str]],
    audio_dir: Path,
    prepare_tts_fn: Callable[[str], str],
    manifest_path: Path | None = None,
) -> tuple[int, list[str]]:
    """
    Synthesize missing or spec-changed MP3s into audio_dir; return (total_count, generated_filenames).
    When manifest_path is given, tracks each clip's compact sha256(voice|rate|tts_input)[:16] so any
    text/voice/patch edit automatically invalidates stale MP3s and prunes orphaned clips.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)
    jobs_specs = {
        fn: audio_spec_hash(prepare_tts_fn(txt), VOICES[vc], rt)
        for fn, txt, vc, rt in jobs
    }
    reconcile_audio_manifest(jobs_specs, audio_dir, manifest_path)

    stats = {"total": len(jobs), "generated": 0, "generated_files": [], "skipped": 0, "failed": []}
    print(f"Generating {len(jobs)} France French neural MP3 files into {audio_dir}...", flush=True)
    t0 = time.time()
    sem = asyncio.Semaphore(6)
    tasks = [
        _synthesize_one(sem, audio_dir, prepare_tts_fn, fn, txt, vc, rt, stats)
        for fn, txt, vc, rt in jobs
    ]
    await asyncio.gather(*tasks)
    elapsed = time.time() - t0
    print(
        f"Audio done in {elapsed:.1f}s — generated={stats['generated']}, "
        f"cached={stats['skipped']}, failed={len(stats['failed'])}",
        flush=True,
    )
    if stats["failed"]:
        raise RuntimeError(f"{len(stats['failed'])} audio files failed: {stats['failed'][:5]}")
    if manifest_path:
        write_audio_manifest(jobs_specs, manifest_path)
    return len(jobs), stats["generated_files"]


def build_note_records(
    cards: list[dict],
    categories: list[tuple[str, str, str]],
    audio_dir: Path,
    tag_prefix: str,
) -> list[dict]:
    """Return structured note dicts shared by both .apkg/.tsv export and AnkiConnect sync."""
    cat_title_map = {k: title for k, title, _ in categories}
    records = []
    for c in cards:
        normal_fn = f"{c['id']}.mp3"
        slow_fn = f"{c['id']}_slow.mp3"
        normal_path = audio_dir / normal_fn
        slow_path = audio_dir / slow_fn
        assert normal_path.exists() and normal_path.stat().st_size > 1000, f"Missing {normal_path}"
        assert slow_path.exists() and slow_path.stat().st_size > 1000, f"Missing {slow_path}"

        cat_label = cat_title_map[c["cat_key"]]
        voice_label = "♀ Denise (FR)" if c["voice"] == "F" else "♂ Henri (FR)"
        tag_full = f"{tag_prefix}::{c['cat_key']}"
        reg_tag = "Register::" + c["register"].split()[0].replace("(", "").replace(")", "")
        tags = [tag_prefix, tag_full, reg_tag]

        field_values = [
            c["id"],
            cat_label,
            c["register"],
            voice_label,
            c["french"],
            c["french_html"],
            c["english"],
            c["ipa"],
            c["sound_cue"],
            c["grammar_note"],
            c["speaking_cue"],
            f"[sound:{normal_fn}]",
            f"[sound:{slow_fn}]",
        ]
        records.append(
            {
                "id": c["id"],
                "fields": dict(zip(NOTE_FIELD_NAMES, field_values)),
                "field_values": field_values,
                "tags": tags,
                "media": [(normal_fn, normal_path), (slow_fn, slow_path)],
            }
        )
    return records


def build_anki_package(
    *,
    cards: list[dict],
    categories: list[tuple[str, str, str]],
    audio_dir: Path,
    anki_dir: Path,
    model_id: int,
    deck_id: int,
    model_name: str,
    deck_name: str,
    tag_prefix: str,
    guid_namespace: str,
    file_stem: str,
) -> list[dict]:
    import genanki

    anki_dir.mkdir(parents=True, exist_ok=True)
    records = build_note_records(cards, categories, audio_dir, tag_prefix)

    model = genanki.Model(
        model_id,
        model_name,
        fields=[{"name": n} for n in NOTE_FIELD_NAMES],
        templates=[
            {
                "name": tpl["Name"],
                "qfmt": tpl["Front"],
                "afmt": tpl["Back"],
            }
            for tpl in ANKI_TEMPLATES
        ],
        css=ANKI_CSS,
    )

    deck = genanki.Deck(deck_id, deck_name)
    media_files = []
    tsv_path = anki_dir / f"{file_stem}.tsv"
    tsv_rows = []

    for rec in records:
        for _, mpath in rec["media"]:
            media_files.append(str(mpath))
        note = genanki.Note(
            model=model,
            fields=rec["field_values"],
            tags=rec["tags"],
            guid=genanki.guid_for(guid_namespace, rec["id"]),
        )
        deck.add_note(note)
        tsv_rows.append(rec["field_values"] + [" ".join(rec["tags"])])

    apkg_path = anki_dir / f"{file_stem}.apkg"
    pkg = genanki.Package(deck)
    pkg.media_files = media_files
    pkg.write_to_file(str(apkg_path))

    with tsv_path.open("w", encoding="utf-8", newline="") as f:
        f.write("#separator:tab\n")
        f.write("#html:true\n")
        f.write("#tags column:14\n")
        f.write("#columns:" + "\t".join(NOTE_FIELD_NAMES) + "\tTags\n")
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        for row in tsv_rows:
            writer.writerow(row)

    print(
        f"Built Anki package: {apkg_path} "
        f"({apkg_path.stat().st_size / (1024*1024):.2f} MB, {len(cards)} notes, {len(media_files)} audio files)"
    )
    print(f"Built TSV backup:   {tsv_path} ({len(tsv_rows)} rows)")
    return records


def ankiconnect_invoke(action: str, timeout: float = 30.0, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        ANKICONNECT_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if body.get("error"):
        raise RuntimeError(f"AnkiConnect '{action}' error: {body['error']}")
    return body.get("result")


def ensure_ankiconnect_reachable(wait_sec: float = 15.0) -> bool:
    try:
        if ankiconnect_invoke("version", timeout=5.0):
            return True
    except Exception:
        pass
    if sys.platform == "darwin" and Path("/Applications/Anki.app").exists():
        print("Anki Desktop is closed — launching quietly in the background...", flush=True)
        subprocess.run(["open", "-g", "-a", "Anki"], check=False, capture_output=True)
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            time.sleep(0.5)
            try:
                if ankiconnect_invoke("version", timeout=5.0):
                    return True
            except Exception:
                pass
    return False


OBSOLETE_TAG = "obsolete::removed_from_source"


def read_audio_manifest(path: Path | None) -> dict[str, str]:
    if not path or not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {fn: _normalize_manifest_entry(v) for fn, v in raw.items()}


def card_audio_specs(cards: list[dict], specs: dict[str, str]) -> dict[str, str]:
    names = [f"{c['id']}{suffix}.mp3" for c in cards for suffix in ("", "_slow")]
    return {fn: specs[fn] for fn in names if fn in specs}


def remember_unsynced_audio(
    cards: list[dict],
    planned: dict[str, str],
    manifest_path: Path,
    synced_path: Path,
    audio_dir: Path,
) -> None:
    """
    Before audio is regenerated, record which clips Anki is assumed to hold.
    The record survives --no-anki-sync and failed builds, so the next sync
    still uploads every clip that changed in the meantime.
    """
    if synced_path.exists():
        return
    previous = card_audio_specs(cards, read_audio_manifest(manifest_path))
    if not previous:
        return
    baseline = {}
    for fn, spec in previous.items():
        mp3 = audio_dir / fn
        baseline[fn] = spec if mp3.exists() and mp3.stat().st_size > 1000 else ""
    upcoming = card_audio_specs(cards, planned)
    if any(fn in baseline and baseline[fn] != spec for fn, spec in upcoming.items()):
        write_audio_manifest(baseline, synced_path)


def stale_anki_audio(cards: list[dict], manifest_path: Path, synced_path: Path) -> set[str]:
    """Clips whose current spec differs from what was last pushed to Anki."""
    synced = read_audio_manifest(synced_path)
    current = card_audio_specs(cards, read_audio_manifest(manifest_path))
    return {fn for fn, spec in current.items() if fn in synced and synced[fn] != spec}


def sync_to_ankiconnect(
    *,
    cards: list[dict],
    categories: list[tuple[str, str, str]],
    audio_dir: Path,
    model_name: str,
    deck_name: str,
    tag_prefix: str,
    sync_ankiweb: bool = True,
    strict: bool = False,
    force_media_upload: bool = True,
    changed_media: set[str] | None = None,
    delete_obsolete: bool = False,
) -> dict | None:
    """
    Idempotently push deck, note type, MP3 media, and notes to Anki Desktop via AnkiConnect,
    then trigger AnkiWeb cloud sync (180s timeout).
    When strict=False (default full-build mode), warns gracefully if AnkiConnect is offline.
    Notes no longer in the source data are suspended and tagged unless delete_obsolete=True.
    """
    if not ensure_ankiconnect_reachable():
        msg = f"Cannot reach AnkiConnect at {ANKICONNECT_URL} (is Anki Desktop installed with add-on 2055492159?)."
        if strict:
            raise RuntimeError(msg)
        print(f"[WARN] {msg} Skipping live Anki push (.apkg & .tsv are still ready).", flush=True)
        return None

    ankiconnect_invoke("createDeck", deck=deck_name)
    models = set(ankiconnect_invoke("modelNames") or [])
    model_changed = False
    if model_name not in models:
        ankiconnect_invoke(
            "createModel",
            modelName=model_name,
            inOrderFields=NOTE_FIELD_NAMES,
            css=ANKI_CSS,
            cardTemplates=ANKI_TEMPLATES,
        )
        model_changed = True
    else:
        live_templates = ankiconnect_invoke("modelTemplates", modelName=model_name) or {}
        live_css = (ankiconnect_invoke("modelStyling", modelName=model_name) or {}).get("css", "")
        templates_to_update = {}
        for tpl in ANKI_TEMPLATES:
            tname = tpl["Name"]
            if tname not in live_templates:
                ankiconnect_invoke(
                    "modelTemplateAdd",
                    modelName=model_name,
                    template={
                        "Name": tname,
                        "Front": tpl["Front"],
                        "Back": tpl["Back"],
                    },
                )
                model_changed = True
            else:
                live_t = live_templates[tname] or {}
                if live_t.get("Front", "") != tpl["Front"] or live_t.get("Back", "") != tpl["Back"]:
                    templates_to_update[tname] = {
                        "Front": tpl["Front"],
                        "Back": tpl["Back"],
                    }
        if templates_to_update:
            ankiconnect_invoke(
                "updateModelTemplates",
                model={
                    "name": model_name,
                    "templates": templates_to_update,
                },
            )
            model_changed = True
        if live_css != ANKI_CSS:
            ankiconnect_invoke("updateModelStyling", model={"name": model_name, "css": ANKI_CSS})
            model_changed = True

    existing_by_id: dict[str, tuple[int, dict[str, str]]] = {}
    cards_by_nid: dict[int, list[int]] = {}
    tagged_obsolete: set[int] = set()
    live_ids = ankiconnect_invoke("findNotes", query=f'deck:"{deck_name}"') or []
    if live_ids:
        for ni in ankiconnect_invoke("notesInfo", timeout=60.0, notes=live_ids) or []:
            nid = int(ni["noteId"])
            cid = (ni.get("fields", {}).get("NoteID", {}).get("value") or "").strip()
            if cid:
                cards_by_nid[nid] = [int(c) for c in ni.get("cards") or []]
                if OBSOLETE_TAG in (ni.get("tags") or []):
                    tagged_obsolete.add(nid)
                existing_by_id[cid] = (
                    nid,
                    {k: v.get("value", "") for k, v in ni.get("fields", {}).items()},
                )

    records = build_note_records(cards, categories, audio_dir, tag_prefix)
    uploaded = 0
    uploaded_names: set[str] = set()
    if force_media_upload:
        for rec in records:
            for fname, mpath in rec["media"]:
                b64 = base64.b64encode(mpath.read_bytes()).decode("ascii")
                ankiconnect_invoke("storeMediaFile", filename=fname, data=b64)
                uploaded += 1
                uploaded_names.add(fname)
    elif changed_media:
        for rec in records:
            for fname, mpath in rec["media"]:
                if fname in changed_media:
                    b64 = base64.b64encode(mpath.read_bytes()).decode("ascii")
                    ankiconnect_invoke("storeMediaFile", filename=fname, data=b64)
                    uploaded += 1
                    uploaded_names.add(fname)

    to_add = []
    updated = 0
    skipped = 0
    for rec in records:
        if rec["id"] in existing_by_id:
            nid, live_fields = existing_by_id[rec["id"]]
            changed = {k: v for k, v in rec["fields"].items() if live_fields.get(k, "") != v}
            if changed:
                ankiconnect_invoke("updateNoteFields", note={"id": nid, "fields": changed})
                updated += 1
            else:
                skipped += 1
        else:
            for fname, mpath in rec["media"]:
                if fname not in uploaded_names:
                    b64 = base64.b64encode(mpath.read_bytes()).decode("ascii")
                    ankiconnect_invoke("storeMediaFile", filename=fname, data=b64)
                    uploaded += 1
                    uploaded_names.add(fname)
            to_add.append(
                {
                    "deckName": deck_name,
                    "modelName": model_name,
                    "fields": rec["fields"],
                    "options": {"allowDuplicate": False},
                    "tags": rec["tags"],
                }
            )

    added = 0
    if to_add:
        results = ankiconnect_invoke("addNotes", timeout=60.0, notes=to_add) or []
        added = sum(1 for r in results if r is not None)
        assert added == len(to_add), f"Expected to add {len(to_add)} notes, got {added}: {results}"

    active_ids = {rec["id"] for rec in records}
    obsolete = {cid: nid for cid, (nid, _) in existing_by_id.items() if cid not in active_ids}
    obsolete_nids = list(obsolete.values())
    deleted = 0
    suspended = 0
    kept_notes = 0
    kept_cards = 0

    # A note that returns to the source data is released again.
    restored = [nid for cid, (nid, _) in existing_by_id.items() if cid in active_ids and nid in tagged_obsolete]
    if restored:
        ankiconnect_invoke("unsuspend", cards=[c for nid in restored for c in cards_by_nid[nid]])
        ankiconnect_invoke("removeTags", notes=restored, tags=OBSOLETE_TAG)
        updated += len(restored)

    if obsolete_nids and delete_obsolete:
        ankiconnect_invoke("deleteNotes", timeout=60.0, notes=obsolete_nids)
        deleted = len(obsolete_nids)
    elif obsolete_nids:
        kept_notes = len(obsolete_nids)
        kept_cards = sum(len(cards_by_nid[nid]) for nid in obsolete_nids)
        fresh = [nid for nid in obsolete_nids if nid not in tagged_obsolete]
        if fresh:
            ankiconnect_invoke("suspend", cards=[c for nid in fresh for c in cards_by_nid[nid]])
            ankiconnect_invoke("addTags", notes=fresh, tags=OBSOLETE_TAG)
            suspended = len(fresh)
        print(
            f"[WARN] {kept_notes} Anki note(s) are no longer in the source data and were suspended "
            f"(tag:{OBSOLETE_TAG}): {', '.join(sorted(obsolete)[:10])}{' ...' if kept_notes > 10 else ''}. "
            "Re-run with --delete-obsolete to delete them permanently.",
            flush=True,
        )

    final_ids = ankiconnect_invoke("findNotes", query=f'deck:"{deck_name}"') or []
    expected_notes = len(cards) + kept_notes
    assert len(final_ids) == expected_notes, (
        f"Expected {expected_notes} notes in '{deck_name}', found {len(final_ids)}"
    )
    final_card_ids = ankiconnect_invoke("findCards", query=f'deck:"{deck_name}"') or []
    expected_cards = len(cards) * len(ANKI_TEMPLATES) + kept_cards
    assert len(final_card_ids) == expected_cards, (
        f"Expected {expected_cards} cards in '{deck_name}', found {len(final_card_ids)}"
    )

    ankiweb_ok = False
    if sync_ankiweb and (model_changed or added > 0 or updated > 0 or deleted > 0 or suspended > 0 or uploaded > 0):
        ankiconnect_invoke("sync", timeout=180.0)
        ankiweb_ok = True

    summary = {
        "added": added,
        "updated": updated,
        "deleted": deleted,
        "suspended": suspended,
        "obsolete_kept": kept_notes,
        "unchanged": skipped,
        "media_stored": uploaded,
        "model_changed": model_changed,
        "live_total": len(final_ids),
        "live_cards": len(final_card_ids),
        "ankiweb_synced": ankiweb_ok,
    }
    print(
        f"AnkiConnect synced '{deck_name}': added={added}, updated={updated}, deleted={deleted}, suspended={suspended}, "
        f"unchanged={skipped}, media_stored={uploaded}, model_changed={model_changed}, "
        f"live_notes={len(final_ids)}, live_cards={len(final_card_ids)}, ankiweb_synced={ankiweb_ok}",
        flush=True,
    )
    return summary
