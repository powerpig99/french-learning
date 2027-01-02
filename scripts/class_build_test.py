"""Run with: python3 -m unittest discover -s scripts -p 'class_*_test.py'"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_search_index
import class_checks
import tutoring_common as tc

CATS = [("01_A", "A", "A")]


def card(cid):
    return {"id": cid, "cat_key": "01_A", "register": "Neutral", "voice": "F", "french": "Salut !",
            "french_html": "Salut !", "english": "Hi!", "ipa": "/sa.ly/", "sound_cue": "x",
            "grammar_note": "x", "speaking_cue": "x"}


class FakeAnki:
    def __init__(self, ids):
        self.notes = {}
        self.calls = []
        self.suspended = set()
        for i, cid in enumerate(ids, 1):
            self.notes[i] = {"fields": {"NoteID": cid}, "tags": [], "cards": [i * 10 + n for n in range(3)]}

    def __call__(self, action, timeout=0, **p):
        self.calls.append(action)
        if action == "modelNames":
            return ["M"]
        if action == "modelTemplates":
            return {t["Name"]: t for t in tc.ANKI_TEMPLATES}
        if action == "modelStyling":
            return {"css": tc.ANKI_CSS}
        if action == "findNotes":
            return list(self.notes)
        if action == "findCards":
            return [c for n in self.notes.values() for c in n["cards"]]
        if action == "notesInfo":
            return [{"noteId": i, "tags": self.notes[i]["tags"], "cards": self.notes[i]["cards"],
                     "fields": {k: {"value": v} for k, v in self.notes[i]["fields"].items()}} for i in p["notes"]]
        if action == "updateNoteFields":
            self.notes[p["note"]["id"]]["fields"].update(p["note"]["fields"])
        elif action == "addNotes":
            out = []
            for n in p["notes"]:
                i = max(self.notes, default=0) + 1
                self.notes[i] = {"fields": dict(n["fields"]), "tags": [], "cards": [i * 10 + k for k in range(3)]}
                out.append(i)
            return out
        elif action == "deleteNotes":
            for i in p["notes"]:
                del self.notes[i]
        elif action == "suspend":
            self.suspended |= set(p["cards"])
        elif action == "unsuspend":
            self.suspended -= set(p["cards"])
        elif action == "addTags":
            for i in p["notes"]:
                self.notes[i]["tags"].append(p["tags"])
        elif action == "removeTags":
            for i in p["notes"]:
                self.notes[i]["tags"].remove(p["tags"])
        return None


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for cid in ("a", "b"):
            for s in ("", "_slow"):
                (self.dir / f"{cid}{s}.mp3").write_bytes(b"x" * 2000)

    def tearDown(self):
        self.tmp.cleanup()

    def sync(self, anki, ids, **kw):
        with mock.patch.object(tc, "ankiconnect_invoke", anki), \
                mock.patch.object(tc, "ensure_ankiconnect_reachable", lambda: True), \
                contextlib.redirect_stdout(io.StringIO()):
            return tc.sync_to_ankiconnect(cards=[card(i) for i in ids], categories=CATS, audio_dir=self.dir,
                                          model_name="M", deck_name="D", tag_prefix="T",
                                          force_media_upload=False, **kw)

    def test_obsolete_notes_are_suspended_by_default(self):
        anki = FakeAnki(["a", "b"])
        r = self.sync(anki, ["a"])
        self.assertNotIn("deleteNotes", anki.calls)
        self.assertEqual((r["suspended"], r["deleted"], r["live_total"]), (1, 0, 2))
        self.assertEqual(anki.suspended, {20, 21, 22})
        r = self.sync(anki, ["a"])
        self.assertEqual((r["suspended"], r["obsolete_kept"], r["ankiweb_synced"]), (0, 1, False))
        self.sync(anki, ["a", "b"])
        self.assertEqual(anki.suspended, set())
        self.assertEqual(anki.notes[2]["tags"], [])

    def test_delete_only_with_flag(self):
        anki = FakeAnki(["a", "b"])
        r = self.sync(anki, ["a"], delete_obsolete=True)
        self.assertEqual((r["deleted"], r["live_total"]), (1, 1))

    def test_audio_changed_without_sync_is_remembered(self):
        man, synced = self.dir / "m.json", self.dir / "s.json"
        old = {"a.mp3": "1", "a_slow.mp3": "1"}
        new = {"a.mp3": "2", "a_slow.mp3": "1"}
        cards = [card("a")]
        tc.write_audio_manifest(old, man)
        tc.remember_unsynced_audio(cards, old, man, synced, self.dir)
        self.assertFalse(synced.exists())
        tc.remember_unsynced_audio(cards, new, man, synced, self.dir)
        tc.write_audio_manifest(new, man)  # --no-anki-sync build
        tc.remember_unsynced_audio(cards, new, man, synced, self.dir)  # later build
        stale = tc.stale_anki_audio(cards, man, synced)
        self.assertEqual(stale, {"a.mp3"})
        self.assertEqual(self.sync(FakeAnki(["a"]), ["a"], changed_media=stale)["media_stored"], 1)


class LeakTests(unittest.TestCase):
    def leaks(self, prompt, ans, full="x"):
        return class_checks.prompt_leaks({"prompt": prompt, "answer": [ans], "full": full})

    def test_leaks(self):
        self.assertTrue(self.leaks("Il ____ de lait. (type: n'y a pas)", "n'y a pas"))
        self.assertTrue(self.leaks("J'habite ____ France, ____ Lyon. (2 blanks: e.g. en, à)", "en, à"))
        self.assertTrue(self.leaks("Je ____ du pain. (mange)", "mange"))

    def test_clean(self):
        self.assertFalse(self.leaks("J'habite ____ France, ____ Lyon. (2 blanks, separated by a comma)", "en, à"))
        self.assertFalse(self.leaks("Je mange ____ pain. (du / de la)", "du"))


class SearchIndexTests(unittest.TestCase):
    def test_defensive(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            for slug, body in {
                "bad": "not json",
                "odd": 'window.X = {"vocab": "nope", "grammar": [1, {"title": 5}], "meta": []};',
                "good": "// c\nwindow.X = " + json.dumps({"meta": {"short_title": "G"}, "vocab": [
                    {"term": "t'inquiète", "meaning": "relax", "spoken": "T'inquiète pas.",
                     "standard": "Ne t'inquiète pas.", "show_standard": True, "level": "A2"},
                    {"term": "b", "meaning": "c", "spoken": "d", "standard": "e", "show_standard": False}]}) + ";",
            }.items():
                d = root / "media-notes" / slug
                d.mkdir(parents=True)
                (d / "data.js").write_text(body, encoding="utf-8")
                (d / "index.html").write_text("")
            with contextlib.redirect_stderr(io.StringIO()):
                idx = build_search_index.build(root)
            self.assertEqual(idx["rows"][0][5:], ["A2", "Ne t'inquiète pas."])
            self.assertEqual(idx["rows"][1][2:], ["b", "c", "d"])


class SharedModuleTests(unittest.TestCase):
    def test_tts_patches_stay_stable(self):
        # Changing these outputs invalidates existing audio.
        t = tc.tts_text
        self.assertEqual(tc.prepare_tts_text(" Comment allez-vous → le 1er mai, t'as -> "),
                         " Comment tallez-vous ... le premier mai, t'as -> ")
        self.assertEqual(tc.prepare_tts_text("a", [("a", "b")]), "b")
        text = " T'as vu ? Tu t'es levé, t’es là, t'auras aperçoit-on -> le 1er "
        self.assertEqual(t.prepare_media_notes_text(text), "Ta vu ? Tu t'es levé, té là, toras aperçoit-on ... le 1er")
        self.assertEqual(t.prepare_pipeline_text(text), "Ta vu ? Tu t'es levé, té là, toras aperçoit ton ... le 1er")

    def test_typing_templates(self):
        self.assertEqual(len(tc.NOTE_FIELD_NAMES), 13)
        self.assertNotIn("frAccentBar", tc.ANKI_TEMPLATES[0]["Front"] + tc.ANKI_TEMPLATES[0]["Back"])
        for tpl in tc.ANKI_TEMPLATES[1:]:
            self.assertIn('id="frAccentBar"', tpl["Front"])
            self.assertIn("frForgivePunctuation", tpl["Back"])


if __name__ == "__main__":
    unittest.main()
