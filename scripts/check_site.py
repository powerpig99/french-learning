#!/usr/bin/env python3
"""
Read-only checks for the class workbooks and hub (stdlib only).

Validates class data, confirms generated data.js and classes.js are current,
and checks that every referenced audio clip and asset exists.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_search_index  # noqa: E402
from class_build import CATALOG_PATH, ROOT, all_builds, render_catalog  # noqa: E402
from tutoring_common import read_audio_manifest  # noqa: E402


def audio_refs(node, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "audio_id" and v:
                out.add(f"audio/{v}.mp3")
            else:
                audio_refs(v, out)
    elif isinstance(node, list):
        for v in node:
            audio_refs(v, out)
    elif isinstance(node, str) and re.fullmatch(r"audio/[\w.-]+\.mp3", node):
        out.add(node)
    return out


def check_page(page: Path, errors: list[str]) -> None:
    html = page.read_text(encoding="utf-8")
    for ref in re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', html):
        if re.match(r"(https?:|data:)", ref):
            continue
        if not (page.parent / ref).exists():
            errors.append(f"{page.relative_to(ROOT)}: missing asset {ref}")


def main() -> int:
    errors: list[str] = []
    builds = all_builds()
    if not builds:
        errors.append("no scripts/build_class_XX.py found")
    for attr in ("number", "model_id", "deck_id"):
        vals = [getattr(b, attr) for b in builds]
        if len(vals) != len(set(vals)):
            errors.append(f"duplicate {attr} across class builders")

    keys = set()
    ok = True
    for b in builds:
        try:
            plan, payload = b.plan()
        except (AssertionError, KeyError) as exc:
            errors.append(f"{b.label}: {exc}")
            ok = False
            continue
        hint = f"run `python3 scripts/build_class_{b.num}.py --data-only` or a full build"
        data_js = b.workbook_dir / "data.js"
        if not data_js.exists() or data_js.read_text(encoding="utf-8") != b.render_data_js(payload):
            errors.append(f"{b.label}: data.js is out of date; {hint}")

        specs = b.audio_specs(plan)
        recorded = read_audio_manifest(b.manifest_path)
        stale = [fn for fn, h in specs.items() if recorded.get(fn) != h]
        if stale:
            errors.append(f"{b.label}: {len(stale)} audio clip(s) are stale, e.g. {stale[:3]}; run a full build")
        refs = audio_refs(payload, set()) | {f"audio/{fn}" for fn in specs}
        missing = sorted(r for r in refs if not (b.workbook_dir / r).exists() or (b.workbook_dir / r).stat().st_size <= 1000)
        if missing:
            errors.append(f"{b.label}: {len(missing)} missing audio file(s), e.g. {missing[:3]}")

        entry = b.catalog_entry(payload)
        for f in ("href", "apkg", "tsv"):
            if not (ROOT / entry[f]).exists():
                errors.append(f"{b.label}: missing {entry[f]}")
        if entry["storageKey"] in keys:
            errors.append(f"{b.label}: duplicate storage key {entry['storageKey']}")
        keys.add(entry["storageKey"])
        if (ROOT / entry["href"]).exists():
            check_page(ROOT / entry["href"], errors)
        print(f"checked {b.label}: {len(payload['cards'])} cards, {len(refs)} audio clips")

    if ok and (not CATALOG_PATH.exists() or CATALOG_PATH.read_text(encoding="utf-8") != render_catalog()):
        errors.append("sessions/assets/classes.js is out of date; run any class builder with --data-only")
    check_page(ROOT / "index.html", errors)

    index = build_search_index.build(ROOT)
    n_class = sum(1 for s in index["sources"] if s["kind"] == "class")
    if n_class != len(builds):
        errors.append(f"search index covers {n_class} of {len(builds)} classes")

    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    print("FAILED" if errors else "All site checks passed.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
