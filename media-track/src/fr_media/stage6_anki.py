"""Stage 6: AnkiConnect two-way sync (MediaImmersion + French Tutoring) and genanki .apkg export."""

from __future__ import annotations

import base64
import html
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Literal

import genanki
import httpx
from rich.console import Console

from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.models import ApprovedCard, ApprovedCardsDocument
from fr_media.pos_map import FrenchLemmatizer, LexiqueIndex
from fr_media.stage4_guide import scope_suffix

console = Console()

CARD_TEMPLATE_NAME = "Listening-First Recognition"
RECOG_3MODE_NAME = "Recognition & Listening (FR → EN)"
DICTATION_3MODE_NAME = "Dictation (Audio → Type FR)"
PRODUCTION_3MODE_NAME = "Production (EN → Type FR)"

NOTE_FIELDS = [
    "CardID",
    "TargetLemma",
    "TargetPOS",
    "Audio",
    "Screenshot",
    "SourceMeta",
    "SentenceVerbatim",
    "SentenceStandard",
    "SentenceTranslation",
    "TargetWord",
    "Gloss",
    "PhoneticNote",
    "SlowAudio",
]

NOTE_FIELDS_3MODE = [
    "CardID",
    "TargetLemma",
    "TargetPOS",
    "Audio",
    "Screenshot",
    "SourceMeta",
    "SentencePlain",
    "SentenceVerbatim",
    "SentenceStandard",
    "SentenceTranslation",
    "TargetWord",
    "Gloss",
    "PhoneticNote",
    "SlowAudio",
]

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
    ("ü", "Ü"),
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

HTML_STRIP_RE = re.compile(r"<[^>]+>")


def normalize_typing_text(text: str) -> str:
    """Normalize French typography into a fair, cleanly typable plain string for Anki {{type:...}}."""
    s = html.unescape(HTML_STRIP_RE.sub("", text or ""))
    replacements = (
        ("’", "'"),
        ("‘", "'"),
        ("\u00a0", " "),
        ("\u202f", " "),
        ("…", "..."),
        ("–", "—"),
        ("“", '"'),
        ("”", '"'),
    )
    for src, dst in replacements:
        s = s.replace(src, dst)
    return re.sub(r"\s+", " ", s).strip()


def validate_3mode_cards(cards: list[ApprovedCard]) -> None:
    """Verify every card has non-empty English translation and 100% typing-bar coverage on SentencePlain."""
    for card in cards:
        if not (card.sentence_translation or "").strip():
            raise ValueError(
                f"3-mode Anki card {card.card_id} has empty sentence_translation "
                "(required by Production EN → Type FR template)."
            )
        plain = normalize_typing_text(card.sentence_verbatim)
        if not plain:
            raise ValueError(f"3-mode Anki card {card.card_id} has empty SentencePlain.")
        uncovered = sorted({ch for ch in plain if ord(ch) > 127 and ch not in TYPING_BAR_CHARS})
        if uncovered:
            raise ValueError(
                f"3-mode Anki card {card.card_id} has uncovered non-ASCII char(s) {uncovered!r} "
                f"in SentencePlain ({plain!r}); normalize or add to TYPING_BAR_LETTERS/TYPING_BAR_SYMBOLS."
            )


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
      var openLbl = hintBtn.getAttribute('data-open-label') || '🙈 Hide Hint';
      var closedLbl = hintBtn.getAttribute('data-closed-label') || '💡 English Hint';
      hintBtn.addEventListener('mousedown', function(e) { e.preventDefault(); });
      hintBtn.addEventListener('click', function() {
        var open = hintBox.style.display !== 'none';
        hintBox.style.display = open ? 'none' : 'block';
        hintBtn.textContent = open ? closedLbl : openLbl;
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

_TYPING_BACK_CLEANUP_SCRIPT = """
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
  })();
</script>
"""

_ANKI_3MODE_EXTRA_CSS = """
.card-shell {
  text-align: left;
}
.meta-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.mode-pill {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
}
.mode-dict {
  background: #e0f2fe;
  color: #0369a1;
}
.nightMode .mode-dict,
.night_mode .mode-dict {
  background: #16324a;
  color: #7dd3fc;
}
.mode-prod {
  background: #d1fae5;
  color: #047857;
}
.nightMode .mode-prod,
.night_mode .mode-prod {
  background: #13382c;
  color: #6ee7b7;
}
.sentence-verbatim.blurred {
  filter: blur(9px);
  user-select: none;
  cursor: pointer;
}
.audio-row {
  justify-content: flex-start;
}
.audio-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 11px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.nightMode .audio-chip,
.night_mode .audio-chip {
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
.nightMode .toggle-btn,
.night_mode .toggle-btn {
  border-color: #475569;
  color: #94a3b8;
}
.prompt-label {
  font-size: 13px;
  font-weight: 600;
  color: #64748b;
  margin: 2px 0 10px 0;
}
.nightMode .prompt-label,
.night_mode .prompt-label {
  color: #94a3b8;
}
.en-prompt {
  font-size: 22px;
  font-weight: 650;
  line-height: 1.4;
  color: #0f766e;
  margin: 6px 0 14px 0;
}
.nightMode .en-prompt,
.night_mode .en-prompt {
  color: #5eead4;
}
.hint-box {
  font-size: 15.5px;
  font-weight: 600;
  color: #0f766e;
  background: #f0fdfa;
  border-left: 3px solid #14b8a6;
  border-radius: 8px;
  padding: 9px 13px;
  margin: 0 0 12px 0;
}
.nightMode .hint-box,
.night_mode .hint-box {
  background: #132d2b;
  color: #5eead4;
  border-left-color: #2dd4bf;
}
.label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 700;
  opacity: 0.75;
  display: block;
  margin-bottom: 4px;
}
.type-area {
  margin: 12px 0 8px 0;
}
input#typeans {
  width: 100% !important;
  box-sizing: border-box !important;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif !important;
  font-size: 19px !important;
  font-weight: 500;
  line-height: 1.4;
  padding: 11px 14px !important;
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
.nightMode input#typeans,
.night_mode input#typeans {
  background: #131926 !important;
  color: #f8fafc !important;
  border-color: #3b4a66 !important;
}
.nightMode input#typeans:focus,
.night_mode input#typeans:focus {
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
.nightMode .accent-bar,
.night_mode .accent-bar {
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
.nightMode .accent-sep,
.night_mode .accent-sep {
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
.nightMode .accent-key,
.night_mode .accent-key {
  background: #1c2331;
  border-color: #475569;
  color: #f8fafc;
}
.nightMode .accent-key:hover,
.night_mode .accent-key:hover {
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
#typeans:not(input) {
  display: block;
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 16.5px;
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
.nightMode #typeans:not(input),
.night_mode #typeans:not(input) {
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
.nightMode #typeans:not(input) .typeGood,
.night_mode #typeans:not(input) .typeGood {
  background: #14532d;
  color: #bbf7d0;
}
.nightMode #typeans:not(input) .typeBad,
.night_mode #typeans:not(input) .typeBad {
  background: #7f1d1d;
  color: #fecaca;
}
.nightMode #typeans:not(input) .typeMissed,
.night_mode #typeans:not(input) .typeMissed {
  background: #334155;
  color: #cbd5e1;
}
#typearrow {
  color: #94a3b8;
  font-weight: 700;
}
.back-card {
  margin-top: 12px;
}
"""

_ANKI_3MODE_RECOG_FRONT = """
<div class="card-shell">
  <div class="meta-bar">
    <span class="meta-pill">{{SourceMeta}}</span>
  </div>

  {{#Screenshot}}
  <div class="frame-wrap">
    {{Screenshot}}
  </div>
  {{/Screenshot}}

  <div id="frText" class="sentence-verbatim blurred" onclick="this.classList.toggle('blurred');">{{SentenceVerbatim}}</div>

  <div class="audio-row">
    <div class="audio-chip">🔊 Native {{Audio}}</div>
    <button type="button" class="toggle-btn" onclick="var el=document.getElementById('frText'); if(el) el.classList.toggle('blurred');">👁 Reveal / Blur Text</button>
  </div>
</div>
"""

_ANKI_3MODE_RECOG_BACK = """
{{FrontSide}}

<div class="card-shell back-card">
  {{#SlowAudio}}
  <div class="audio-row" style="margin-top: 0; margin-bottom: 12px;">
    <div class="audio-chip">🐢 Slow (0.75×) {{SlowAudio}}</div>
  </div>
  {{/SlowAudio}}

  {{#SentenceStandard}}
  <div class="sentence-standard">
    <span class="std-label">Standard written</span>
    {{SentenceStandard}}
  </div>
  {{/SentenceStandard}}

  {{#SentenceTranslation}}
  <div class="sentence-translation">
    <span class="trans-label">English</span>
    {{SentenceTranslation}}
  </div>
  {{/SentenceTranslation}}

  <hr class="divider" />

  <div class="target-block">
    <div class="target-word">{{TargetWord}}</div>
    <div class="target-gloss">{{Gloss}}</div>
  </div>

  {{#PhoneticNote}}
  <div class="phonetic-box">
    <span class="phonetic-tag">Spoken cue</span>
    {{PhoneticNote}}
  </div>
  {{/PhoneticNote}}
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

_ANKI_3MODE_DICTATION_FRONT = (
    """
<div class="card-shell">
  <div class="meta-bar">
    <span class="meta-pill">{{SourceMeta}}</span>
    <span class="mode-pill mode-dict">🎧 Dictation · Type FR</span>
  </div>

  {{#Screenshot}}
  <div class="frame-wrap">
    {{Screenshot}}
  </div>
  {{/Screenshot}}

  <div class="prompt-label">Listen and type the French sentence:</div>

  <div class="audio-row" style="margin-top: 4px; margin-bottom: 12px;">
    <div class="audio-chip">🔊 Native {{Audio}}</div>
    <button type="button" class="toggle-btn" id="hintToggleBtn" data-closed-label="💡 English Hint" data-open-label="🙈 Hide Hint">💡 English Hint</button>
  </div>

  <div id="dictHint" class="hint-box" style="display: none;">{{SentenceTranslation}}</div>

  <div class="type-area">
    <span id="typeDiffLabel" class="label" style="display: none;">Your Typed Check</span>
    {{type:SentencePlain}}
  </div>
"""
    + _ACCENT_BAR_HTML
    + """</div>
"""
    + _TYPING_FRONT_SCRIPT
)

_ANKI_3MODE_DICTATION_BACK = (
    """
{{FrontSide}}
<hr id="answer" style="display: none;">

<div class="card-shell back-card">
  {{#SlowAudio}}
  <div class="audio-row" style="margin-top: 0; margin-bottom: 12px;">
    <div class="audio-chip">🐢 Slow (0.75×) {{SlowAudio}}</div>
  </div>
  {{/SlowAudio}}

  <div class="sentence-verbatim" style="margin-top: 4px;">{{SentenceVerbatim}}</div>

  {{#SentenceStandard}}
  <div class="sentence-standard">
    <span class="std-label">Standard written</span>
    {{SentenceStandard}}
  </div>
  {{/SentenceStandard}}

  {{#SentenceTranslation}}
  <div class="sentence-translation">
    <span class="trans-label">English</span>
    {{SentenceTranslation}}
  </div>
  {{/SentenceTranslation}}

  <hr class="divider" />

  <div class="target-block">
    <div class="target-word">{{TargetWord}}</div>
    <div class="target-gloss">{{Gloss}}</div>
  </div>

  {{#PhoneticNote}}
  <div class="phonetic-box">
    <span class="phonetic-tag">Spoken cue</span>
    {{PhoneticNote}}
  </div>
  {{/PhoneticNote}}
</div>
"""
    + _TYPING_BACK_CLEANUP_SCRIPT
)

_ANKI_3MODE_PRODUCTION_FRONT = (
    """
<div class="card-shell">
  <div class="meta-bar">
    <span class="meta-pill">{{SourceMeta}}</span>
    <span class="mode-pill mode-prod">✍️ Production · EN → FR</span>
  </div>

  <div class="prompt-label">Translate and type in French:</div>

  <div class="en-prompt">{{SentenceTranslation}}</div>

  <div class="audio-row" style="margin-top: 0; margin-bottom: 10px;">
    <button type="button" class="toggle-btn" id="hintToggleBtn" style="margin-left: 0;" data-closed-label="🎯 Target Hint" data-open-label="🙈 Hide Target">🎯 Target Hint</button>
  </div>

  <div id="dictHint" class="hint-box" style="display: none;">{{TargetWord}}</div>

  <div class="type-area">
    <span id="typeDiffLabel" class="label" style="display: none;">Your Typed Check</span>
    {{type:SentencePlain}}
  </div>
"""
    + _ACCENT_BAR_HTML
    + """</div>
"""
    + _TYPING_FRONT_SCRIPT
)

_ANKI_3MODE_PRODUCTION_BACK = (
    """
{{FrontSide}}
<hr id="answer" style="display: none;">

<div class="card-shell back-card">
  <div class="sentence-verbatim" style="margin-top: 4px;">{{SentenceVerbatim}}</div>

  <div class="audio-row" style="margin-top: 6px; margin-bottom: 12px;">
    <div class="audio-chip">🔊 Native {{Audio}}</div>
    {{#SlowAudio}}
    <div class="audio-chip">🐢 Slow (0.75×) {{SlowAudio}}</div>
    {{/SlowAudio}}
  </div>

  {{#SentenceStandard}}
  <div class="sentence-standard">
    <span class="std-label">Standard written</span>
    {{SentenceStandard}}
  </div>
  {{/SentenceStandard}}

  <hr class="divider" />

  <div class="target-block">
    <div class="target-word">{{TargetWord}}</div>
    <div class="target-gloss">{{Gloss}}</div>
  </div>

  {{#PhoneticNote}}
  <div class="phonetic-box">
    <span class="phonetic-tag">Spoken cue</span>
    {{PhoneticNote}}
  </div>
  {{/PhoneticNote}}
</div>
"""
    + _TYPING_BACK_CLEANUP_SCRIPT
)

ANKI_3MODE_TEMPLATES = [
    {
        "Name": RECOG_3MODE_NAME,
        "Front": _ANKI_3MODE_RECOG_FRONT,
        "Back": _ANKI_3MODE_RECOG_BACK,
    },
    {
        "Name": DICTATION_3MODE_NAME,
        "Front": _ANKI_3MODE_DICTATION_FRONT,
        "Back": _ANKI_3MODE_DICTATION_BACK,
    },
    {
        "Name": PRODUCTION_3MODE_NAME,
        "Front": _ANKI_3MODE_PRODUCTION_FRONT,
        "Back": _ANKI_3MODE_PRODUCTION_BACK,
    },
]


class AnkiConnectError(RuntimeError):
    pass


class AnkiConnectClient:
    def __init__(self, url: str = "http://127.0.0.1:8765", timeout: float = 15.0):
        self.url = url
        self.timeout = timeout

    def invoke(self, action: str, *, _timeout: float | None = None, **params: Any) -> Any:
        payload = {"action": action, "version": 6, "params": params}
        try:
            resp = httpx.post(self.url, json=payload, timeout=_timeout or self.timeout)
            resp.raise_for_status()
            body = resp.json()
        except Exception as exc:
            raise AnkiConnectError(
                f"Cannot reach AnkiConnect at {self.url} (is Anki Desktop open?): {exc}"
            ) from exc
        if body.get("error"):
            raise AnkiConnectError(f"AnkiConnect '{action}' error: {body['error']}")
        return body.get("result")

    def is_reachable(self) -> bool:
        try:
            ver = self.invoke("version")
            return bool(ver)
        except AnkiConnectError:
            return False


def ensure_anki_reachable(client: AnkiConnectClient, cfg: PipelineConfig) -> bool:
    """Return True if AnkiConnect responds, auto-launching Anki Desktop quietly on macOS if configured."""
    if client.is_reachable():
        return True
    if not cfg.anki.auto_launch_anki:
        return False
    if sys.platform != "darwin" or not Path("/Applications/Anki.app").exists():
        return False

    console.print("[cyan]Anki Desktop is closed — launching Anki in the background...[/cyan]")
    subprocess.run(["open", "-g", "-a", "Anki"], check=False, capture_output=True)
    deadline = time.monotonic() + max(1, cfg.anki.auto_launch_wait_sec)
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if client.is_reachable():
            return True
    return False


def _load_anki_templates(cfg: PipelineConfig) -> tuple[str, str, str]:
    tpl_dir = cfg.templates_dir / "anki"
    front = (tpl_dir / "front.html").read_text(encoding="utf-8")
    back = (tpl_dir / "back.html").read_text(encoding="utf-8")
    css = (tpl_dir / "style.css").read_text(encoding="utf-8")
    return front, back, css


def _load_anki_3mode_css(cfg: PipelineConfig) -> str:
    _, _, base_css = _load_anki_templates(cfg)
    return base_css.rstrip() + "\n\n" + _ANKI_3MODE_EXTRA_CSS.lstrip()


def _build_note_fields(card: ApprovedCard, *, card_mode: Literal["1mode", "3mode"] = "1mode") -> dict[str, str]:
    show_std = (
        card.sentence_standard.strip()
        if (
            card.sentence_standard
            and card.sentence_standard.strip() != card.sentence_verbatim.strip()
        )
        else ""
    )
    audio_tag = f"[sound:{card.audio_file}]" if card.audio_file else ""
    slow_tag = f"[sound:{card.slow_audio_file}]" if card.slow_audio_file else ""
    shot_tag = f'<img src="{card.screenshot_file}" />' if card.screenshot_file else ""
    verbatim_html = card.sentence_verbatim_html or html.escape(card.sentence_verbatim)
    fields = {
        "CardID": card.card_id,
        "TargetLemma": card.target_lemma,
        "TargetPOS": card.target_pos,
        "Audio": audio_tag,
        "Screenshot": shot_tag,
        "SourceMeta": html.escape(card.source_meta),
        "SentenceVerbatim": verbatim_html,
        "SentenceStandard": html.escape(show_std) if show_std else "",
        "SentenceTranslation": html.escape(card.sentence_translation.strip()) if card.sentence_translation else "",
        "TargetWord": html.escape(card.target_display or f"{card.target_lemma} ({card.target_pos})"),
        "Gloss": html.escape(card.gloss),
        "PhoneticNote": html.escape(card.phonetic_note),
        "SlowAudio": slow_tag,
    }
    if card_mode == "3mode":
        fields["SentencePlain"] = normalize_typing_text(card.sentence_verbatim)
    return fields


def ensure_anki_model_and_deck(
    client: AnkiConnectClient,
    cfg: PipelineConfig,
    *,
    card_mode: Literal["1mode", "3mode"] = "1mode",
    deck_name: str | None = None,
) -> bool:
    """Create deck/model if missing, or non-destructively upgrade existing model with new fields & templates."""
    target_deck = deck_name or cfg.anki.deck_name
    client.invoke("createDeck", deck=target_deck)
    models = set(client.invoke("modelNames") or [])

    if card_mode == "3mode":
        model_name = cfg.anki.note_type_3mode
        css = _load_anki_3mode_css(cfg)
        model_changed = False
        if model_name not in models:
            client.invoke(
                "createModel",
                modelName=model_name,
                inOrderFields=NOTE_FIELDS_3MODE,
                css=css,
                cardTemplates=ANKI_3MODE_TEMPLATES,
            )
            return True

        existing_fields = list(client.invoke("modelFieldNames", modelName=model_name) or [])
        for idx, fname in enumerate(NOTE_FIELDS_3MODE):
            if fname not in existing_fields:
                client.invoke(
                    "modelFieldAdd",
                    modelName=model_name,
                    fieldName=fname,
                    index=min(idx, len(existing_fields)),
                )
                existing_fields.append(fname)
                model_changed = True

        live_templates = client.invoke("modelTemplates", modelName=model_name) or {}
        templates_to_update: dict[str, dict[str, str]] = {}
        for tpl in ANKI_3MODE_TEMPLATES:
            tname = tpl["Name"]
            if tname not in live_templates:
                client.invoke(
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
                    templates_to_update[tname] = {"Front": tpl["Front"], "Back": tpl["Back"]}
        if templates_to_update:
            client.invoke(
                "updateModelTemplates",
                model={"name": model_name, "templates": templates_to_update},
            )
            model_changed = True

        live_css = (client.invoke("modelStyling", modelName=model_name) or {}).get("css", "")
        if live_css != css:
            client.invoke("updateModelStyling", model={"name": model_name, "css": css})
            model_changed = True
        return model_changed

    front, back, css = _load_anki_templates(cfg)
    if cfg.anki.note_type not in models:
        client.invoke(
            "createModel",
            modelName=cfg.anki.note_type,
            inOrderFields=NOTE_FIELDS,
            css=css,
            cardTemplates=[
                {
                    "Name": CARD_TEMPLATE_NAME,
                    "Front": front,
                    "Back": back,
                }
            ],
        )
        return True

    # Existing 1-mode note type: add any missing fields (e.g., SentenceTranslation) and refresh template/CSS
    existing_fields = list(client.invoke("modelFieldNames", modelName=cfg.anki.note_type) or [])
    for idx, fname in enumerate(NOTE_FIELDS):
        if fname not in existing_fields:
            client.invoke(
                "modelFieldAdd",
                modelName=cfg.anki.note_type,
                fieldName=fname,
                index=min(idx, len(existing_fields)),
            )
            existing_fields.append(fname)

    client.invoke(
        "updateModelTemplates",
        model={
            "name": cfg.anki.note_type,
            "templates": {
                CARD_TEMPLATE_NAME: {
                    "Front": front,
                    "Back": back,
                }
            },
        },
    )
    client.invoke(
        "updateModelStyling",
        model={"name": cfg.anki.note_type, "css": css},
    )
    return False


def _batched_anki_info(
    client: AnkiConnectClient, action: str, key: str, ids: list[int], batch_size: int = 500
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(0, len(ids), batch_size):
        chunk = ids[i : i + batch_size]
        res = client.invoke(action, _timeout=60.0, **{key: chunk}) or []
        out.extend(res)
    return out


def sync_known_from_anki(cfg: PipelineConfig) -> dict[str, int]:
    """
    Two-way closed loop: harvest mature cards (interval >= mature_interval_days) from
    BOTH French::MediaImmersion AND French Tutoring::* decks into known_lemmas.sqlite.
    """
    client = AnkiConnectClient(cfg.anki.ankiconnect_url)
    if not ensure_anki_reachable(client, cfg):
        raise AnkiConnectError(
            f"AnkiConnect is not reachable at {cfg.anki.ankiconnect_url}. Open Anki Desktop first."
        )

    db = LedgerDB(cfg.db_path)
    ivl_min = cfg.anki.mature_interval_days
    media_promoted = 0
    tutoring_promoted = 0

    # 1. Harvest from French::MediaImmersion (direct TargetLemma + TargetPOS fields)
    media_query = f'deck:"{cfg.anki.deck_name}" prop:ivl>={ivl_min}'
    media_card_ids = client.invoke("findCards", query=media_query) or []
    if media_card_ids:
        cards_info = _batched_anki_info(client, "cardsInfo", "cards", media_card_ids)
        note_ivl: dict[int, int] = {}
        for ci in cards_info:
            nid = int(ci["note"])
            note_ivl[nid] = max(note_ivl.get(nid, 0), int(ci.get("interval", 0)))
        notes_info = _batched_anki_info(client, "notesInfo", "notes", list(note_ivl.keys()))
        for ni in notes_info:
            fields = ni.get("fields") or {}
            lem = (fields.get("TargetLemma", {}).get("value") or "").strip().lower()
            pos = (fields.get("TargetPOS", {}).get("value") or "NOUN").strip().upper()
            if lem:
                db.upsert_lemma(
                    lem,
                    pos,
                    status="known",
                    source="media_anki",
                    anki_interval_days=note_ivl.get(int(ni["noteId"]), ivl_min),
                )
                media_promoted += 1

    # 2. Harvest from French Tutoring::* (lemmatize mature French sentences via fr_dep_news_trf)
    tut_query = f"{cfg.anki.tutoring_deck_query} prop:ivl>={ivl_min}"
    tut_card_ids = client.invoke("findCards", query=tut_query) or []
    if tut_card_ids:
        cards_info = _batched_anki_info(client, "cardsInfo", "cards", tut_card_ids)
        note_ivl = {}
        for ci in cards_info:
            nid = int(ci["note"])
            note_ivl[nid] = max(note_ivl.get(nid, 0), int(ci.get("interval", 0)))
        notes_info = _batched_anki_info(client, "notesInfo", "notes", list(note_ivl.keys()))
        sentences: list[tuple[str, int]] = []
        for ni in notes_info:
            fields = ni.get("fields") or {}
            raw_fr = (fields.get("French", {}).get("value") or "").strip()
            clean_fr = html.unescape(HTML_STRIP_RE.sub(" ", raw_fr)).strip()
            clean_fr = re.sub(r"\[sound:[^\]]+\]", "", clean_fr).strip()
            if clean_fr:
                sentences.append((clean_fr, note_ivl.get(int(ni["noteId"]), ivl_min)))
        if sentences:
            lexique = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
            lemmatizer = FrenchLemmatizer(cfg.nlp.spacy_model, lexique=lexique)
            tok_lists = lemmatizer.lemmatize_batch([s for s, _ in sentences])
            entries: list[tuple[str, str]] = []
            max_ivl = max(ivl for _, ivl in sentences)
            for toks in tok_lists:
                for t in toks:
                    entries.append((t.lemma, t.pos))
            tutoring_promoted = db.bulk_upsert_lemmas(
                entries, status="known", source="tutoring_class", anki_interval_days=max_ivl
            )

    stats = db.lemma_stats()
    return {
        "media_promoted": media_promoted,
        "tutoring_promoted": tutoring_promoted,
        "total_known": stats["known"],
        "total_learning": stats["learning"],
    }


def export_chunk_ankiconnect(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    deck_name: str | None = None,
    card_mode: Literal["1mode", "3mode"] = "1mode",
) -> dict[str, int]:
    """
    Idempotently upload media, push approved cards (chunk_idx=0 for whole episode) to AnkiConnect,
    backfill missing/changed fields on already-synced notes, and trigger AnkiWeb sync.
    """
    ep_dir = cfg.episode_dir(episode_id)
    media_dir = ep_dir / "output" / "media"
    suf = scope_suffix(chunk_idx)
    approved_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    approved_doc = ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))

    if card_mode == "3mode":
        validate_3mode_cards(approved_doc.cards)

    target_deck = deck_name or cfg.anki.deck_name
    model_name = cfg.anki.note_type_3mode if card_mode == "3mode" else cfg.anki.note_type

    client = AnkiConnectClient(cfg.anki.ankiconnect_url)
    if not ensure_anki_reachable(client, cfg):
        raise AnkiConnectError(
            f"AnkiConnect is not reachable at {cfg.anki.ankiconnect_url} (is Anki Desktop open?)."
        )
    model_changed = ensure_anki_model_and_deck(client, cfg, card_mode=card_mode, deck_name=target_deck)
    db = LedgerDB(cfg.db_path)

    # Check both local SQLite and live Anki deck for already-present CardIDs
    existing_ids = db.get_synced_card_ids(episode_id)
    live_notes_by_cid: dict[str, tuple[int, dict[str, str]]] = {}
    search_deck = target_deck if target_deck != cfg.anki.deck_name else cfg.anki.deck_name
    live_note_ids = client.invoke("findNotes", query=f'deck:"{search_deck}"') or []
    if live_note_ids:
        for ni in _batched_anki_info(client, "notesInfo", "notes", live_note_ids):
            fields = ni.get("fields") or {}
            cid = (fields.get("CardID", {}).get("value") or "").strip()
            if cid:
                existing_ids.add(cid)
                live_notes_by_cid[cid] = (
                    int(ni["noteId"]),
                    {k: (v.get("value") or "") for k, v in fields.items()},
                )

    # Backfill full English SentenceTranslation (1mode) or any changed fields (3mode) without touching scheduling
    updated = 0
    for card in approved_doc.cards:
        if card.card_id not in live_notes_by_cid:
            continue
        nid, live_fields = live_notes_by_cid[card.card_id]
        if card_mode == "3mode":
            desired = _build_note_fields(card, card_mode="3mode")
            changed = {k: v for k, v in desired.items() if live_fields.get(k, "") != v}
            if changed:
                client.invoke("updateNoteFields", note={"id": nid, "fields": changed})
                updated += 1
        elif card.sentence_translation.strip():
            live_tr = live_fields.get("SentenceTranslation", "").strip()
            desired_tr = html.escape(card.sentence_translation.strip())
            if not live_tr or live_tr != desired_tr:
                client.invoke(
                    "updateNoteFields",
                    note={"id": nid, "fields": {"SentenceTranslation": desired_tr}},
                )
                updated += 1

    to_add: list[ApprovedCard] = [c for c in approved_doc.cards if c.card_id not in existing_ids]
    skipped = len(approved_doc.cards) - len(to_add)

    added = 0
    if to_add:
        uploaded_media: set[str] = set()
        for card in to_add:
            for fname in (card.audio_file, card.slow_audio_file, card.screenshot_file):
                if not fname or fname in uploaded_media:
                    continue
                fpath = media_dir / fname
                if fpath.exists():
                    b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
                    client.invoke("storeMediaFile", filename=fname, data=b64)
                    uploaded_media.add(fname)

        notes_payload = []
        for card in to_add:
            tags = [
                "FrenchMedia",
                f"Episode::{episode_id}",
                f"Chunk::{card.chunk_idx:02d}",
            ]
            if card.has_spoken_reduction:
                tags.append("SpokenReduction")
            if card.is_mwe:
                tags.append("MWE")
            if card_mode == "3mode":
                tags.append("CardMode::3Mode")
            notes_payload.append(
                {
                    "deckName": target_deck,
                    "modelName": model_name,
                    "fields": _build_note_fields(card, card_mode=card_mode),
                    "options": {"allowDuplicate": False},
                    "tags": tags,
                }
            )

        note_ids = client.invoke("addNotes", notes=notes_payload) or []
        for card, nid in zip(to_add, note_ids):
            if nid is not None:
                added += 1
                db.log_card(
                    card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "synced", int(nid)
                )
                db.upsert_lemma(
                    card.target_lemma,
                    card.target_pos,
                    status="learning",
                    source="media_anki",
                    first_seen_ep=episode_id,
                )

    if added > 0 or updated > 0:
        db.update_episode_status(episode_id, "exported")

    if card_mode == "3mode":
        ep_notes = client.invoke("findNotes", query=f'deck:"{target_deck}" tag:"Episode::{episode_id}"') or []
        ep_cards = client.invoke("findCards", query=f'deck:"{target_deck}" tag:"Episode::{episode_id}"') or []
        expected_cards = len(ep_notes) * len(ANKI_3MODE_TEMPLATES)
        if len(ep_cards) != expected_cards:
            raise AnkiConnectError(
                f"3-mode card count mismatch for {episode_id} in '{target_deck}': "
                f"found {len(ep_cards)} cards for {len(ep_notes)} notes (expected {expected_cards})."
            )

    synced_ankiweb = False
    should_sync = (added > 0 or updated > 0 or (card_mode == "3mode" and model_changed))
    if should_sync and cfg.anki.auto_sync_ankiweb:
        try:
            client.invoke("sync", _timeout=180.0)
            synced_ankiweb = True
        except AnkiConnectError as exc:
            console.print(f"[yellow]Cards synced locally, but AnkiWeb sync skipped ({exc}).[/yellow]")
    return {
        "added": added,
        "updated": updated,
        "skipped": skipped,
        "ankiweb_synced": int(synced_ankiweb),
    }


def export_chunk_apkg(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    deck_name: str | None = None,
    card_mode: Literal["1mode", "3mode"] = "1mode",
) -> Path:
    """Export approved cards + embedded audio/WebP media to a portable .apkg via genanki."""
    ep_dir = cfg.episode_dir(episode_id)
    output_dir = ep_dir / "output"
    media_dir = output_dir / "media"
    suf = scope_suffix(chunk_idx)
    approved_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    approved_doc = ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))

    target_deck = deck_name or cfg.anki.deck_name
    if card_mode == "3mode":
        validate_3mode_cards(approved_doc.cards)
        field_names = NOTE_FIELDS_3MODE
        model = genanki.Model(
            cfg.anki.genanki_model_id_3mode,
            cfg.anki.note_type_3mode,
            fields=[{"name": name} for name in field_names],
            templates=[
                {
                    "name": tpl["Name"],
                    "qfmt": tpl["Front"],
                    "afmt": tpl["Back"],
                }
                for tpl in ANKI_3MODE_TEMPLATES
            ],
            css=_load_anki_3mode_css(cfg),
        )
        deck = genanki.Deck(cfg.anki.genanki_deck_id_3mode, target_deck)
    else:
        field_names = NOTE_FIELDS
        front, back, css = _load_anki_templates(cfg)
        model = genanki.Model(
            cfg.anki.genanki_model_id,
            cfg.anki.note_type,
            fields=[{"name": name} for name in field_names],
            templates=[
                {
                    "name": CARD_TEMPLATE_NAME,
                    "qfmt": front,
                    "afmt": back,
                }
            ],
            css=css,
        )
        deck = genanki.Deck(cfg.anki.genanki_deck_id, target_deck)

    media_files: list[str] = []
    seen_media: set[str] = set()
    for card in approved_doc.cards:
        fields_dict = _build_note_fields(card, card_mode=card_mode)
        tags = ["FrenchMedia", f"Episode::{episode_id}", f"Chunk::{card.chunk_idx:02d}"]
        if card.has_spoken_reduction:
            tags.append("SpokenReduction")
        if card.is_mwe:
            tags.append("MWE")
        if card_mode == "3mode":
            tags.append("CardMode::3Mode")

        note = genanki.Note(
            model=model,
            fields=[fields_dict[name] for name in field_names],
            tags=tags,
            guid=genanki.guid_for(card.card_id),
        )
        deck.add_note(note)

        for fname in (card.audio_file, card.slow_audio_file, card.screenshot_file):
            if not fname or fname in seen_media:
                continue
            fpath = media_dir / fname
            if fpath.exists():
                media_files.append(str(fpath))
                seen_media.add(fname)

    apkg_path = output_dir / f"{episode_id}_{suf}.apkg"
    pkg = genanki.Package(deck)
    pkg.media_files = media_files
    pkg.write_to_file(str(apkg_path))
    return apkg_path
