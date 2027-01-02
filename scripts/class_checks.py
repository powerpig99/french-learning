"""Structural and answer-leak checks for class quiz data (stdlib only)."""

from __future__ import annotations

import re
import unicodedata

BLANK_RE = re.compile(r"_{2,}")
PAREN_RE = re.compile(r"\(([^()]*)\)")
GIVEAWAY_RE = re.compile(r"\b(type( full| only)?\s*:|answer\s*:|e\.g\.|ex\s*:|i\.e\.)", re.I)
CHOICE_RE = re.compile(r"\s/\s|\w/\w|\bor\b|\bou\b|\|")
MOCK_TELL_RE = re.compile(r"\([^)]*(!|\bNEVER\b|\bALWAYS\b|\bcorrect\b|\bright\b)[^)]*\)")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower().replace("’", "'").replace("œ", "oe")
    text = re.sub(r"[.,;:!?«»\"…→—–]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contains(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    return re.search(rf"(?<![\w']){re.escape(needle)}(?![\w])", haystack) is not None


def prompt_leaks(item: dict) -> list[str]:
    """Return reasons why a fill-in prompt gives its own answer away."""
    prompt, answers = item["prompt"], item["answer"]
    leaks = []
    primary = norm(answers[0])
    for hint in PAREN_RE.findall(prompt):
        if GIVEAWAY_RE.search(hint):
            leaks.append(f"explicit answer hint '({hint})'")
            continue
        if CHOICE_RE.search(hint):
            continue  # a choice list such as "(du / de la)" is legitimate
        h = norm(hint)
        if h == primary or (len(primary) > 2 and contains(h, primary)):
            leaks.append(f"hint '({hint})' contains the answer '{answers[0]}'")
    if BLANK_RE.search(prompt):
        body = norm(PAREN_RE.sub(" ", prompt))
        if len(primary.split()) > 1 and contains(body, primary):
            leaks.append(f"prompt contains the answer '{answers[0]}'")
        full = norm(item.get("full", ""))
        if len(full.split()) > 2 and contains(norm(prompt), full):
            leaks.append("prompt contains the full solution")
    return leaks


def check_typed(where: str, item: dict, errors: list[str]) -> None:
    answers = item.get("answer")
    if not item.get("prompt") or not isinstance(answers, list) or not answers or not all(answers):
        errors.append(f"{where}: needs a prompt and a non-empty answer list")
        return
    if not item.get("full"):
        errors.append(f"{where}: missing 'full'")
    errors.extend(f"{where}: {why} in {item['prompt']!r}" for why in prompt_leaks(item))


def check_quizzes(payload: dict) -> list[str]:
    errors: list[str] = []
    for key, ex in payload.get("exercises", {}).items():
        if not ex.get("items"):
            errors.append(f"exercise {key}: no items")
        quoted = [norm(q) for q in re.findall(r"['«\"]([^'«»\"]+,[^'«»\"]+)['»\"]", ex.get("instructions", ""))]
        for i, item in enumerate(ex.get("items", []), 1):
            check_typed(f"exercise {key} #{i}", item, errors)
            ans = (item.get("answer") or [""])[0]
            if "," in ans and norm(ans) in quoted:
                errors.append(f"exercise {key} #{i}: instructions contain the answer '{ans}'")
    ids = [d.get("id") for d in payload.get("grammarDrills", [])]
    if len(ids) != len(set(ids)):
        errors.append("grammarDrills: duplicate ids")
    for d in payload.get("grammarDrills", []):
        check_typed(f"drill {d.get('id')}", d, errors)

    mock = payload.get("mockTest") or []
    if not mock:
        errors.append("mockTest is empty")
    for i, q in enumerate(mock, 1):
        opts, c = q.get("options") or [], q.get("correct")
        if len(opts) < 2 or not isinstance(c, int) or not 0 <= c < len(opts):
            errors.append(f"mock Q{i}: invalid options/correct index")
            continue
        if len(set(opts)) != len(opts):
            errors.append(f"mock Q{i}: duplicate options")
        others = [o for j, o in enumerate(opts) if j != c]
        if MOCK_TELL_RE.search(opts[c]) and not any(MOCK_TELL_RE.search(o) for o in others):
            errors.append(f"mock Q{i}: annotation gives away the correct option {opts[c]!r}")

    for name, sec in payload.items():
        if isinstance(sec, dict):
            for i, q in enumerate(sec.get("questions", []), 1):
                if not isinstance(q.get("answer"), bool) or not q.get("stmt"):
                    errors.append(f"{name} true/false #{i}: invalid question")
    for key in ("situations", "roleplays"):
        ids = [x["id"] for x in payload.get(key, [])]
        if len(ids) != len(set(ids)):
            errors.append(f"{key}: duplicate ids")
    return errors
