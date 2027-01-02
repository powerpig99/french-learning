"""
Shared build pipeline for every tutoring session (scripts/build_class_XX.py).

Each build_class_XX.py declares a ClassBuild with its fixed Anki IDs and the
class-specific audio sections. This module then:
1. validates the source data,
2. plans exact-text TTS jobs (natural + slow) and synthesizes them,
3. writes the offline .apkg/.tsv,
4. writes sessions/class-XX/workbook/data.js and the hub catalog sessions/assets/classes.js,
5. pushes to AnkiConnect + AnkiWeb unless --no-anki-sync is given.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Callable

from class_checks import check_quizzes
from tutoring_common import (
    ANKI_TEMPLATES,
    SLOW_RATE,
    VOICES,
    audio_spec_hash,
    card_audio_specs,
    read_audio_manifest,
    remember_unsynced_audio,
    stale_anki_audio,
    write_audio_manifest,
    build_anki_package,
    generate_all_audio,
    parse_build_args,
    prepare_tts_text,
    sync_to_ankiconnect,
    validate_cards,
)

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "sessions" / "assets" / "classes.js"


def strip_keys(item: dict, *keys: str) -> dict:
    keys = keys or ("tts_text",)
    return {k: v for k, v in item.items() if k not in keys}


def other_voice(voice: str) -> str:
    return "M" if voice == "F" else "F"


class AudioPlan:
    """Collects TTS jobs and resolves exact-text audio for displayed content."""

    def __init__(self, cards: list[dict]):
        self.jobs: list[tuple[str, str, str, str]] = []
        self.specs: dict[str, tuple[str, str, str]] = {}
        self.cards_by_id = {c["id"]: c for c in cards}
        self.card_by_text = {c["french"].strip(): c for c in cards}
        for c in cards:
            self.add_pair(c["id"], c.get("tts_text", c["french"]), c["voice"])

    def add(self, filename: str, text: str, voice: str, rate: str = "+0%") -> str:
        spec = (text, voice, rate)
        if filename in self.specs:
            assert self.specs[filename] == spec, (
                f"Conflicting TTS job for {filename}: {self.specs[filename]} vs {spec}"
            )
        else:
            self.specs[filename] = spec
            self.jobs.append((filename, *spec))
        return filename

    def add_pair(self, stem: str, text: str, voice: str, need_slow: bool = True) -> tuple[str, str]:
        norm_fn, slow_fn = f"{stem}.mp3", f"{stem}_slow.mp3"
        self.add(norm_fn, text, voice)
        if need_slow:
            self.add(slow_fn, text, voice, SLOW_RATE)
        return norm_fn, slow_fn

    def resolve(self, text: str, voice: str, stem: str, tts: str | None = None, need_slow: bool = True):
        """Reuse a card clip only when the French matches verbatim and no TTS override is set."""
        clean = text.strip()
        if not tts:
            exact = self.card_by_text.get(clean)
            if exact is not None:
                return f"{exact['id']}.mp3", f"{exact['id']}_slow.mp3"
        return self.add_pair(stem, (tts or clean).strip(), voice, need_slow)

    # --- Class-specific sections -------------------------------------------------

    def passage(self, passage: dict) -> dict:
        for cid in passage["sentences"]:
            assert cid in self.cards_by_id, f"Missing {passage['id']} sentence ref {cid}"
        norm_fn, slow_fn = self.add_pair(passage["id"], passage.get("tts_text", passage["french"]), passage["voice"])
        return {**strip_keys(passage), "audioNormal": f"audio/{norm_fn}", "audioSlow": f"audio/{slow_fn}"}

    def dialogue(self, dialogue: dict) -> dict:
        for line in dialogue["lines"]:
            assert line["card_id"] in self.cards_by_id, f"Missing dialogue ref {line['card_id']}"
        return dialogue

    def clip(self, item: dict, text_key: str = "text", slow: bool = False) -> dict:
        norm_fn, slow_fn = self.add_pair(item["id"], item.get("tts_text", item[text_key]), item["voice"], slow)
        out = {**strip_keys(item), "audio": f"audio/{norm_fn}"}
        if slow:
            out["audioSlow"] = f"audio/{slow_fn}"
        return out

    def numbers(self, numbers: list[dict]) -> list[dict]:
        return [self.clip(n, "word") for n in numbers]

    def ear_items(self, items: list[dict]) -> list[dict]:
        return [self.clip(i, "french", slow=True) for i in items]

    def clip_pairs(self, pairs: list[dict], keys: tuple[str, str, str], sides: tuple[str, str]) -> list[dict]:
        return [
            {**{k: p[k] for k in keys}, **{s: self.clip(p[s]) for s in sides}}
            for p in pairs
        ]

    def pron_traps(self, traps: list[dict]) -> list[dict]:
        return self.clip_pairs(traps, ("id", "title", "note"), ("a", "b"))

    def ear_pairs(self, pairs: list[dict]) -> list[dict]:
        return self.clip_pairs(pairs, ("pair_id", "label", "cue"), ("sing", "plur"))

    # --- Sections every class has ------------------------------------------------

    def situations(self, drills: list[dict]) -> list[dict]:
        out = []
        for sit in drills:
            prompt_fn = self.add(f"{sit['id']}.mp3", sit.get("prompt_tts", sit["prompt_fr"]), sit["voice"])
            norm_fn, slow_fn = self.resolve(
                sit["ideal_fr"], other_voice(sit["voice"]), f"sit_ideal_{sit['id']}", sit.get("ideal_tts")
            )
            out.append({
                **strip_keys(sit, "prompt_tts", "ideal_tts"),
                "promptAudio": f"audio/{prompt_fn}",
                "idealAudio": f"audio/{norm_fn}",
                "idealAudioSlow": f"audio/{slow_fn}",
            })
        return out

    def roleplays(self, roleplays: list[dict]) -> list[dict]:
        out = []
        for rp in roleplays:
            turns = []
            for t in rp["turns"]:
                p_norm, p_slow = self.add_pair(t["id"], t.get("partner_tts", t["partner_fr"]), rp["voice"])
                s_norm, s_slow = self.resolve(
                    t["sample_fr"], other_voice(rp["voice"]), f"rp_sample_{t['id']}", t.get("sample_tts")
                )
                turns.append({
                    **strip_keys(t, "partner_tts", "sample_tts"),
                    "partnerAudio": f"audio/{p_norm}",
                    "partnerAudioSlow": f"audio/{p_slow}",
                    "sampleAudio": f"audio/{s_norm}",
                    "sampleAudioSlow": f"audio/{s_slow}",
                })
            out.append({**rp, "turns": turns})
        return out

    def exercises(self, exercises: dict) -> dict:
        out = {}
        for ex_key, ex in exercises.items():
            items = []
            for idx, item in enumerate(ex["items"], 1):
                if "direct_audio" in item:
                    direct_fn = Path(item["direct_audio"]).name
                    assert direct_fn in self.specs, f"Missing direct_audio job {direct_fn}"
                    items.append({**item, "audio": item["direct_audio"]})
                    continue
                ref = self.cards_by_id.get(item.get("audio_ref", ""))
                voice = ref["voice"] if ref else ("F" if idx % 2 == 0 else "M")
                norm_fn, slow_fn = self.resolve(item["full"], voice, f"ex_{ex_key}_{idx:02d}", item.get("tts_text"))
                items.append({**strip_keys(item), "audio": f"audio/{norm_fn}", "audioSlow": f"audio/{slow_fn}"})
            out[ex_key] = {**ex, "items": items}
        return out

    def grammar_drills(self, drills: list[dict]) -> list[dict]:
        out = []
        for gd in drills:
            norm_fn, _ = self.resolve(gd["full"], gd["voice"], f"grd_{gd['id']}", gd.get("tts_text"), need_slow=False)
            out.append({**strip_keys(gd), "audio": f"audio/{norm_fn}"})
        return out


@dataclass
class ClassBuild:
    number: int
    data: ModuleType
    date: str
    # Fixed deterministic IDs so re-imports update notes and decks coexist.
    model_id: int
    deck_id: int
    deck_title: str
    # (plan) -> {payload key: resolved section}, placed before "situations".
    sections: Callable[[AudioPlan], dict] = lambda plan: {}
    # Static payload placed after "exercises" (e.g. Class 1 verbDrills).
    extra: dict = field(default_factory=dict)
    # Hub card text; supports `code` and *emphasis*.
    hub_title: str = ""
    hub_summary: str = ""
    hub_badge: str = ""
    hub_notes_label: str = "Original Notes Transcription"

    @property
    def num(self) -> str:
        return f"{self.number:02d}"

    @property
    def label(self) -> str:
        return f"Class {self.number}"

    @property
    def workbook_dir(self) -> Path:
        return ROOT / "sessions" / f"class-{self.num}" / "workbook"

    @property
    def audio_dir(self) -> Path:
        return self.workbook_dir / "audio"

    @property
    def file_stem(self) -> str:
        return f"class-{self.num}-french-mastery"

    @property
    def manifest_path(self) -> Path:
        return ROOT / "scripts" / "audio_manifests" / f"{self.file_stem}.json"

    @property
    def synced_audio_path(self) -> Path:
        return self.manifest_path.with_name(f"{self.file_stem}.anki-synced.json")

    def audio_specs(self, plan: AudioPlan) -> dict[str, str]:
        return {fn: audio_spec_hash(prepare_tts_text(t), VOICES[v], rate) for fn, t, v, rate in plan.jobs}

    def catalog_entry(self, payload: dict) -> dict:
        app = self.workbook_dir / "app.js"
        page = self.workbook_dir / "index.html"
        key = re.search(r'storageKey:\s*"([^"]+)"', app.read_text(encoding="utf-8")) if app.exists() else None
        chapters = len(re.findall(r'data-view="ch\d+"', page.read_text(encoding="utf-8"))) if page.exists() else 0
        base = f"sessions/class-{self.num}"
        docs = [
            ("01-study-guide.md", "Study Guide (MD)"),
            ("02-7-day-prep-plan.md", "7-Day Prep Plan (MD)"),
            ("00-original-notes-transcription.md", self.hub_notes_label),
            ("anki/README-anki.md", "Anki Import & FSRS Guide"),
        ]
        cards = len(payload["cards"])
        return {
            "number": self.number,
            "label": self.label,
            "badge": f"Session {self.num} · {self.hub_badge or self.date}",
            "title": f"{self.label} — {self.hub_title or self.deck_title}",
            "summary": self.hub_summary,
            "href": f"{base}/workbook/index.html",
            "storageKey": key.group(1) if key else f"french_class{self.num}_guided_v1",
            "chapters": chapters or 7,
            "cards": cards,
            "ankiCards": cards * len(ANKI_TEMPLATES),
            "audio": payload["meta"]["totalAudio"],
            "apkg": f"{base}/anki/{self.file_stem}.apkg",
            "tsv": f"{base}/anki/{self.file_stem}.tsv",
            "docs": [{"path": f"{base}/{d}", "label": l} for d, l in docs if (ROOT / base / d).exists()],
        }

    def anki_kwargs(self) -> dict:
        return dict(
            cards=self.data.CARDS,
            categories=self.data.CATEGORIES,
            audio_dir=self.audio_dir,
            model_name=f"French {self.label} — Real Sentence Mastery (Audio Normal + Slow)",
            deck_name=f"French Tutoring::Class {self.num} — {self.deck_title}",
            tag_prefix=f"Class{self.num}",
        )

    def validate(self) -> None:
        validate_cards(self.data.CARDS, self.data.CATEGORIES)
        seen = set()
        for c in self.data.CARDS:
            key = c["french"].strip()
            assert key not in seen, f"Duplicate card sentence on {c['id']}: {key!r}"
            seen.add(key)

    def plan(self) -> tuple[AudioPlan, dict]:
        """Validate data and return (audio plan, workbook payload) without touching disk."""
        self.validate()
        d = self.data
        plan = AudioPlan(d.CARDS)
        sections = self.sections(plan)
        body = {
            **sections,
            "situations": plan.situations(d.SITUATIONAL_DRILLS),
            "roleplays": plan.roleplays(d.ROLEPLAYS),
            "exercises": plan.exercises(d.EXERCISES),
        }
        if hasattr(d, "GRAMMAR_REFLEX_DRILLS"):
            body["grammarDrills"] = plan.grammar_drills(d.GRAMMAR_REFLEX_DRILLS)
        body.update(self.extra)
        body["mockTest"] = d.MOCK_TEST
        for idx, mq in enumerate(d.MOCK_TEST, 1):
            aid = mq.get("audio_id")
            if aid:
                assert f"{aid}.mp3" in plan.specs, f"Mock test Q{idx} references missing audio_id {aid}"
        payload = {
            "meta": {
                "session": self.label,
                "date": self.date,
                "totalCards": len(d.CARDS),
                "totalAudio": len(plan.jobs),
                "voices": {"F": "Denise (fr-FR)", "M": "Henri (fr-FR)"},
            },
            "categories": [{"key": k, "title": t, "frTitle": fr} for k, t, fr in d.CATEGORIES],
            "cards": [
                {**strip_keys(c), "audioNormal": f"audio/{c['id']}.mp3", "audioSlow": f"audio/{c['id']}_slow.mp3"}
                for c in d.CARDS
            ],
            **body,
        }
        errors = check_quizzes(payload)
        assert not errors, f"{self.label} quiz checks failed:\n  " + "\n  ".join(errors)
        return plan, payload

    def render_data_js(self, payload: dict) -> str:
        return f"window.CLASS_{self.num}_DATA = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n"

    def write_data_js(self, payload: dict) -> None:
        self.workbook_dir.mkdir(parents=True, exist_ok=True)
        path = self.workbook_dir / "data.js"
        path.write_text(self.render_data_js(payload), encoding="utf-8")
        print(f"Built workbook data: {path} ({path.stat().st_size / 1024:.1f} KB)")

    def sync(self, args, **kw) -> None:
        result = sync_to_ankiconnect(
            **self.anki_kwargs(),
            sync_ankiweb=not args.no_ankiweb_sync,
            delete_obsolete=args.delete_obsolete,
            **kw,
        )
        if result is not None:
            specs = card_audio_specs(self.data.CARDS, read_audio_manifest(self.manifest_path))
            if specs:
                write_audio_manifest(specs, self.synced_audio_path)

    def main(self) -> None:
        args = parse_build_args(self.label)
        plan, payload = self.plan()
        if args.anki_only:
            self.sync(args, strict=True)
            print(f"{self.label.upper()} ANKICONNECT SYNC SUCCEEDED!")
            return

        specs = self.audio_specs(plan)
        if args.data_only:
            recorded = read_audio_manifest(self.manifest_path)
            stale = [fn for fn, h in specs.items() if recorded.get(fn) != h or not (self.audio_dir / fn).exists()]
            assert not stale, f"{len(stale)} audio clip(s) need a full build, e.g. {stale[:3]}"
            self.write_data_js(payload)
            write_catalog()
            return

        remember_unsynced_audio(self.data.CARDS, specs, self.manifest_path, self.synced_audio_path, self.audio_dir)
        _, generated = asyncio.run(
            generate_all_audio(plan.jobs, self.audio_dir, prepare_tts_fn=prepare_tts_text, manifest_path=self.manifest_path)
        )
        build_anki_package(
            **self.anki_kwargs(),
            anki_dir=self.workbook_dir.parent / "anki",
            model_id=self.model_id,
            deck_id=self.deck_id,
            guid_namespace=f"french-learning-class-{self.num}",
            file_stem=self.file_stem,
        )
        self.write_data_js(payload)
        write_catalog()
        if not args.no_anki_sync:
            changed = set(generated) | stale_anki_audio(self.data.CARDS, self.manifest_path, self.synced_audio_path)
            self.sync(args, strict=False, force_media_upload=False, changed_media=changed)
        print(f"ALL {self.label.upper()} BUILD STEPS SUCCEEDED!")


def all_builds() -> list[ClassBuild]:
    """Every scripts/build_class_XX.py, oldest first."""
    mods = sorted(Path(__file__).resolve().parent.glob("build_class_[0-9]*.py"))
    return sorted((importlib.import_module(m.stem).BUILD for m in mods), key=lambda b: b.number)


def render_catalog() -> str:
    entries = [b.catalog_entry(b.plan()[1]) for b in reversed(all_builds())]
    return (
        "// Auto-generated by scripts/class_build.py — edit hub_* in scripts/build_class_XX.py\n"
        "window.FRENCH_CLASSES = " + json.dumps(entries, ensure_ascii=False, indent=2) + ";\n"
    )


def write_catalog() -> None:
    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CATALOG_PATH.write_text(render_catalog(), encoding="utf-8")
    print(f"Built hub catalog: {CATALOG_PATH}")
