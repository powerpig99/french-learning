"""
French pronunciation patches applied only to Edge-TTS input; displayed text stays unchanged.

Single source for the class builders (scripts/tutoring_common.py), the media guides
(scripts/build_media_notes.py) and the pipeline (fr_media.stage5_media). Keep this
module stdlib-only and free of fr_media imports: scripts/ loads it by file path.

Changing a patch changes audio spec hashes and invalidates the affected MP3s, so each
consumer keeps the exact set its existing audio was built with.
"""

from __future__ import annotations

import re

LIAISON_PATCHES: list[tuple[str, str]] = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
]
ARROW_PAUSE: list[tuple[str, str]] = [(" → ", " ... ")]
ASCII_ARROW_PAUSE: list[tuple[str, str]] = [(" -> ", " ... ")]
ORDINAL_PATCHES: list[tuple[str, str]] = [("1er ", "premier ")]
INVERSION_PATCHES: list[tuple[str, str]] = [("aperçoit-on", "aperçoit ton")]

CLASS_PATCHES = LIAISON_PATCHES + ARROW_PAUSE + ORDINAL_PATCHES
MEDIA_NOTES_PATCHES = LIAISON_PATCHES + ARROW_PAUSE + ASCII_ARROW_PAUSE
PIPELINE_PATCHES = LIAISON_PATCHES + INVERSION_PATCHES + ARROW_PAUSE + ASCII_ARROW_PAUSE

# Spoken tu-elision regex patches so fr-FR-*Neural never spells out 'T';
# negative lookbehind preserves standard reflexive 'tu t'es' (e.g. "Tu t'es surpassé").
CONTRACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bT['’]as\b"), "Ta"),
    (re.compile(r"\bt['’]as\b"), "ta"),
    (re.compile(r"(?<!\b[Tt]u\s)\bT['’]es\b"), "Té"),
    (re.compile(r"(?<!\b[Tt]u\s)\bt['’]es\b"), "té"),
    (re.compile(r"\bT['’]auras\b"), "Toras"),
    (re.compile(r"\bt['’]auras\b"), "toras"),
]


def _replace(text: str, patches: list[tuple[str, str]]) -> str:
    for src, dst in patches:
        text = text.replace(src, dst)
    return text


def _spoken(text: str, patches: list[tuple[str, str]]) -> str:
    out = _replace((text or "").strip(), patches)
    for pat, dst in CONTRACTION_PATTERNS:
        out = pat.sub(dst, out)
    return out


def prepare_class_text(text: str, extra_patches: list[tuple[str, str]] | None = None) -> str:
    return _replace(_replace(text, CLASS_PATCHES), extra_patches or [])


def prepare_media_notes_text(text: str) -> str:
    return _spoken(text, MEDIA_NOTES_PATCHES)


def prepare_pipeline_text(text: str) -> str:
    return _spoken(text, PIPELINE_PATCHES)
