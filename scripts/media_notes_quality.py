#!/usr/bin/env python3
"""
Quality helpers for `build_media_notes.py`:

- Ear-drill option length balance (hard validation).
- Detection of genuine spoken reductions behind the additive `show_standard` flag.
- CEFR-style level tags (A2 / B1 / B2+), stored in `media_levels.json` so builds and CI
  never need the local Lexique TSV.
- Advisories for vocab volume, rare words and cross-guide near-duplicates.

Refresh stored levels after adding or editing vocab terms:
  python3 scripts/media_notes_quality.py --lexique media-track/data/lexique383.tsv
"""

from __future__ import annotations

import argparse
import csv
import difflib
import importlib
import json
import os
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
LEVELS_PATH = SCRIPTS_DIR / "media_levels.json"
LEVELS = ("A2", "B1", "B2+")

# ---------------------------------------------------------------- ear drills

MAX_LONGEST_SHARE = 0.6
MAX_MEAN_LENGTH_RATIO = 1.25
MIN_DRILLS_FOR_BALANCE = 4


def option_length_stats(drills: list[dict]) -> dict:
    """How often the correct option is strictly the longest, and its mean length ratio."""
    total = longest = 0
    ratios: list[float] = []
    for d in drills:
        opts, corr = d.get("options"), d.get("correct")
        if not isinstance(opts, list) or len(opts) < 2 or not isinstance(corr, int) or not 0 <= corr < len(opts):
            continue
        lens = [len(str(o).strip()) for o in opts]
        others = [n for i, n in enumerate(lens) if i != corr]
        total += 1
        longest += lens[corr] > max(others)
        ratios.append(lens[corr] / max(1.0, sum(others) / len(others)))
    return {
        "total": total,
        "longest": longest,
        "share": longest / total if total else 0.0,
        "ratio": sum(ratios) / total if total else 1.0,
    }


def check_option_balance(drills: list[dict]) -> list[str]:
    s = option_length_stats(drills)
    if s["total"] < MIN_DRILLS_FOR_BALANCE:
        return []
    errors = []
    hint = "shorten correct answers, move detail into 'explain', and give distractors similar length"
    if s["share"] > MAX_LONGEST_SHARE:
        errors.append(
            f"EAR_DRILLS: correct option is strictly the longest in {s['longest']}/{s['total']} drills "
            f"(max {MAX_LONGEST_SHARE:.0%}); {hint}"
        )
    if s["ratio"] > MAX_MEAN_LENGTH_RATIO:
        errors.append(
            f"EAR_DRILLS: correct options average {s['ratio']:.2f}x the distractor length "
            f"(max {MAX_MEAN_LENGTH_RATIO}); {hint}"
        )
    return errors


# ---------------------------------------------------------- spoken reductions

_W = r"[a-zà-öø-ÿœæ]+"
_TOK_RE = re.compile(_W + r"'?|\d+")
_NEGS = {"pas", "jamais", "rien", "plus", "personne", "aucun", "aucune", "guère", "que", "qu'", "nulle"}
_CLAUSE_SPLIT = re.compile(r"[.!?;:…—–]+")
# Words after which a bare 'pas' is grammatical without 'ne'.
_PAS_OK_BEFORE = {"non", "ou", "pourquoi", "un", "le", "ce", "les", "des", "du", "à", "au", "chaque",
                  "premier", "dernier", "faux", "mauvais", "mon", "ton", "son", "ses", "mes", "tes",
                  "nos", "vos", "leurs", "quelques", "deux", "trois", "quatre", "cinq", "dix", "cent",
                  "petits", "grands", "sinon", "moi", "toi", "lui", "eux", "et", "mais", "prochain", "donc"}
_TU_FORMS = {"as", "es", "avais", "étais", "auras", "aurais", "aurai", "aies", "allais", "iras", "irais", "oses"}
_SPOKEN_FORMS = ("ouais", "ben", "bah", "chuis", "chais", "aprem", "aprèm", "d'hab")

_STD_ELISIONS = {"c'", "d'", "j'", "l'", "m'", "n'", "s'", "t'", "qu'", "jusqu'", "lorsqu'", "puisqu'",
                 "quoiqu'", "presqu'", "quelqu'", "aujourd'", "entr'", "prud'", "o'"}


def _norm(text: str) -> str:
    return (text or "").replace("’", "'").lower().strip()


def _toks(text: str) -> list[str]:
    return _TOK_RE.findall(_norm(text))


def _is_ne(toks: list[str], i: int) -> bool:
    if toks[i] not in ("ne", "n'"):
        return False
    nxt = toks[i + 1] if i + 1 < len(toks) else ""
    return nxt not in ("importe", "empêche", "est-ce") and not (nxt == "est" and toks[i + 2:i + 4] == ["ce", "pas"])


def _ne_count(toks: list[str]) -> int:
    return sum(_is_ne(toks, i) for i in range(len(toks)))


def _neg_after(toks: list[str], i: int) -> str | None:
    for t in toks[max(0, i - 2):i]:
        if t in ("personne", "rien", "aucun", "aucune"):
            return t
    for t in toks[i + 1:i + 7]:
        if t in _NEGS:
            return "que" if t == "qu'" else t
    return None


def _bare_pas(text: str) -> int:
    """Count clause-internal 'pas' / 'jamais' / 'rien' with no 'ne' in the same clause."""
    count = 0
    for clause in _CLAUSE_SPLIT.split(_norm(text)):
        for seg in re.split(r",", clause):
            toks = _toks(seg)
            if _ne_count(toks):
                continue
            for i, t in enumerate(toks):
                if i == 0 or t not in ("pas", "jamais", "rien", "aucun", "aucune"):
                    continue
                prev = toks[i - 1]
                if prev in _PAS_OK_BEFORE or prev.isdigit():
                    continue
                if t == "jamais" and (prev in ("pour", "sans", "si") or toks[max(0, i - 2):i] == ["tout", "à"]):
                    continue
                if t == "rien" and prev in ("pour", "sans", "de", "en", "comme", "un", "trois", "à", "avec", "ou"):
                    continue
                if not any(x in ("je", "j'", "tu", "t'", "il", "elle", "on", "nous", "vous", "ils", "elles",
                                 "c'", "ça", "y", "faut", "fallait") for x in toks[:i]):
                    continue
                count += 1
                break
    return count


def detect_reduction(spoken: str, standard: str) -> str | None:
    """Return the kind of genuine spoken reduction separating the two lines, or None."""
    sp, st = _norm(spoken), _norm(standard)
    if not sp or not st or sp == st:
        return None
    a, b = _toks(sp), _toks(st)

    # tu elision: t'as, t'es, t'avais, t'imagines
    for i, t in enumerate(a[:-1]):
        if t != "t'" or (i and a[i - 1] in ("tu", "je", "j'", "il", "elle", "on", "qui", "ça", "me")):
            continue
        nxt = a[i + 1]
        if nxt == "inquiète" and "t'inquiète" not in st.replace("ne t'inquiète", ""):
            return "t'inquiète"
        if nxt in _TU_FORMS and f"t'{nxt}" not in st.replace(f"tu t'{nxt}", ""):
            return "tu-elision"
        if f"tu {nxt}" in st or (f"tu t'{nxt}" in st and f"t'{nxt}" not in st.replace(f"tu t'{nxt}", "")):
            return "tu-elision"

    # other phonetic elisions: j'suis, p'tit, m'sieur
    for i, t in enumerate(a[:-1]):
        if t.endswith("'") and t not in _STD_ELISIONS and t != "y'" and t + a[i + 1] not in st:
            return "elision"
        if t == "j'" and a[i + 1][0] not in "aeiouyéèêàâîôûh":
            return "elision"

    # ne-drop
    if _ne_count(b) > _ne_count(a):
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            for j in range(j1, j2):
                if not _is_ne(b, j):
                    continue
                neg = _neg_after(b, j)
                if not neg:
                    continue
                window = [("que" if x == "qu'" else x) for x in a[max(0, i1 - 3):i2 + 7]]
                if neg not in window:
                    continue
                # Require the surrounding words to match so paraphrases don't count.
                verb_kept = (j + 1 < len(b) and b[j + 1] in a[max(0, i1 - 2):i2 + 3])
                subj_kept = j > 0 and b[j - 1] in a[max(0, i1 - 3):i2 + 1]
                if verb_kept or (subj_kept and neg != "que") or (neg in ("pas", "jamais", "aucun", "aucune") and i2 > i1):
                    return "ne-drop"
        if re.search(r"\bc'est qu(e |')(un|une|des|de|du)\b", sp) and re.search(r"\bn(e sont|'est) qu(e |')", st):
            return "ne-drop"
    if _bare_pas(sp) > _bare_pas(st):
        return "ne-drop"

    # dropped impersonal il: y a, faut, paraît
    for i, t in enumerate(a):
        prev = a[i - 1] if i else ""
        nxt = a[i + 1] if i + 1 < len(a) else ""
        if t == "y'" and nxt in ("a", "avait", "aura", "aurait", "en"):
            return "il-drop"
        if t == "y" and nxt in ("a", "avait", "aura", "aurait", "en") and prev not in (
                "il", "n'", "s'", "m'", "t'", "l'", "j'", "elle", "on", "qui", "qu'", "nous", "vous"):
            if prev in ("", "et", "mais", "puis", "sinon", "alors", "donc", "que", "qu'", "parce", "comme") or re.search(
                    r"[,:;—–]\s*y " + nxt, sp) or re.search(r"\bil (n')?y\b|\by (a|avait|aura|aurait)-t-il\b", st):
                if not re.search(r"(?<!il )(?<!n')\by " + nxt, st):
                    return "il-drop"
        if t == "va" and nxt == "falloir" and prev not in ("il", "ne", "me", "te", "lui", "nous", "vous", "leur"):
            return "il-drop"
        if t in ("faut", "fallait", "faudra", "faudrait", "paraît") and prev not in (
                "il", "ne", "me", "te", "lui", "nous", "vous", "leur", "s'", "en", "m'", "t'"):
            if t == "paraît" and (nxt not in ("que", "qu'") or prev not in ("", "et", "mais")):
                continue
            return "il-drop"

    # phonetic spoken forms (ouais, ben) and casual clippings (d'hab)
    for short in _SPOKEN_FORMS:
        pat = r"(?<![\w'-])" + re.escape(short) + r"(?![\w-])"
        if re.search(pat, sp) and not re.search(pat, st):
            return "spoken-form"
    return None


def show_standard(item: dict, spoken_key: str = "spoken", standard_key: str = "standard") -> bool:
    """Explicit `show_standard` in the source wins; otherwise detect a reduction.

    Grammar examples whose note explicitly contrasts a formal or standard form keep the line.
    """
    spoken, standard = item.get(spoken_key) or "", item.get(standard_key) or ""
    if spoken.strip() == standard.strip():
        return False
    if "show_standard" in item:
        return bool(item["show_standard"])
    if re.search(r"\bvs\.?\s+(formal|written|standard|literary)\b", item.get("note") or "", re.I):
        return True
    return detect_reduction(spoken, standard) is not None


# ------------------------------------------------------------- term handling

_ARTICLES = {"le", "la", "les", "l'", "un", "une", "des", "du"}
_PLACEHOLDERS = {"qqn", "qqch", "qn", "qch", "qc", "qq", "quelqu'un", "quelque chose", "inf", "subj", "adj"}
_STOP = _ARTICLES | {
    "de", "d'", "au", "aux",
    "à", "a", "en", "et", "ou", "se", "s'", "me", "m'", "te", "t'", "je", "j'", "tu", "il", "elle", "on",
    "nous", "vous", "ils", "elles", "ce", "c'", "ça", "cet", "cette", "ces", "mon", "ma", "mes", "ton",
    "ta", "tes", "son", "sa", "ses", "notre", "nos", "votre", "vos", "leur", "leurs", "que", "qu'", "qui",
    "ne", "n'", "pas", "y", "pour", "par", "sur", "dans", "avec", "sans", "sous", "moi", "toi", "lui",
    "soi", "est", "être", "avoir", "si", "mais", "comme", "plus", "tout", "tous", "toute", "toutes",
    "quelqu", "un", "quelque", "chose", "inf", "qqn", "qqch", "vs", "entre", "chez", "dont", "où",
}


def _strip_parens(term: str) -> str:
    t = _norm(term).replace("(e)", "").replace("(s)", "").replace("(e)s", "s")
    out = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)
    return out if re.search(_W, out) else re.sub(r"[()\[\]]", " ", t)


def term_variants(term: str) -> list[str]:
    parts = re.split(r"\s+/\s+|\s+vs\.?\s+|\s*=\s*|\s*;\s*|\s+→\s+", _strip_parens(term))
    return [p.strip() for p in parts if re.search(_W, p)] or [_norm(term)]


def normalize_term(variant: str) -> str:
    """Key for near-duplicate detection: no articles, placeholders, edge prepositions or punctuation."""
    t = _norm(variant).replace("œ", "oe")
    t = re.sub(r"\b(qqn|qqch|qch|qn|quelqu'un|quelque chose)\b", " ", t)
    toks = _toks(t)
    while toks and toks[0] in _ARTICLES:
        toks = toks[1:]
    while len(toks) > 2 and toks[-1] in ("à", "de", "d'", "que", "qu'", "pour", "en", "sur", "avec", "dans"):
        toks = toks[:-1]
    return " ".join(toks)


def term_keys(term: str) -> set[str]:
    variants = term_variants(term)
    # "être pris / prise": a bare feminine ending is not a separate expression.
    variants = variants[:1] + [v for v in variants[1:] if not (" " in variants[0] and " " not in v)]
    return {k for k in (normalize_term(v) for v in variants) if k}


# ------------------------------------------------------------------- levels

A2_MIN_FREQ = 60.0   # occurrences per million (Lexique freqlemfilms2), roughly the top 1,100 lemmas
B1_MIN_FREQ = 8.0    # roughly the top 4,500 lemmas
RARE_FREQ = 2.0
VOCAB_CEILING = 60
_FORMAL_RE = re.compile(r"cultivated|literary|elevated|formal|soutenu|polished|analytical|essay|academic|legal|admin", re.I)
_IDIOM_RE = re.compile(r"idiom|loc\.|figurative|metaphor|phrase|expr", re.I)

_IRREGULAR = {
    "verra": "voir", "pareille": "pareil", "êtes": "être", "fallait": "falloir", "paraît": "paraître",
    "admettons": "admettre", "dispo": "disponible",
    "va": "aller", "vais": "aller", "vas": "aller", "vont": "aller", "allez": "aller", "allons": "aller",
    "fait": "faire", "fais": "faire", "faites": "faire", "faut": "falloir", "peux": "pouvoir",
    "peut": "pouvoir", "veux": "vouloir", "veut": "vouloir", "vaut": "valoir", "sais": "savoir",
    "sait": "savoir", "dit": "dire", "dis": "dire", "dites": "dire", "pris": "prendre", "prends": "prendre",
    "prend": "prendre", "prenez": "prendre", "mis": "mettre", "mets": "mettre", "met": "mettre",
    "tiens": "tenir", "tient": "tenir", "tenez": "tenir", "tenu": "tenir", "viens": "venir",
    "vient": "venir", "venez": "venir", "vois": "voir", "voit": "voir", "vu": "voir", "voyez": "voir",
    "crois": "croire", "croit": "croire", "dois": "devoir", "doit": "devoir", "suis": "être",
    "sont": "être", "était": "être", "soit": "être", "sera": "être", "ai": "avoir", "as": "avoir",
    "ont": "avoir", "avait": "avoir", "yeux": "oeil", "plaît": "plaire", "reçu": "recevoir",
    "suffit": "suffire", "sers": "servir", "sert": "servir", "sors": "sortir", "sort": "sortir",
    "pars": "partir", "compris": "comprendre", "comprends": "comprendre", "appris": "apprendre",
    "ouvert": "ouvrir", "offert": "offrir", "perdu": "perdre", "connu": "connaître", "connais": "connaître",
    "connaît": "connaître", "écrit": "écrire", "lu": "lire", "bu": "boire", 
    "attends": "attendre", "attend": "attendre", "entends": "entendre", "entend": "entendre",
    "entendu": "entendre", "rendu": "rendre", "rends": "rendre", "rend": "rendre", "vécu": "vivre",
    "vis": "vivre", "vit": "vivre", "suivi": "suivre", "suit": "suivre", "fini": "finir",
    "promis": "promettre", "permis": "permettre", "souviens": "souvenir", "souvient": "souvenir",
    "reviens": "revenir", "revient": "revenir", "devient": "devenir", "devenu": "devenir",
    "crains": "craindre", "plains": "plaindre", "rigoles": "rigoler", "fiches": "ficher",
    "fous": "foutre", "fout": "foutre", "foutu": "foutre", "tais": "taire", "occupe": "occuper",
    "inquiète": "inquiéter", "dépêche": "dépêcher", "arrête": "arrêter", "travaux": "travail",
    "belle": "beau", "bel": "beau", "vieille": "vieux",
    "vieil": "vieux", "nouvelle": "nouveau", "nouvel": "nouveau", "folle": "fou", "fol": "fou",
    "douce": "doux", "fausse": "faux", "longue": "long", "blanche": "blanc", "fraîche": "frais",
    "sèche": "sec", "grosse": "gros", "basse": "bas", "grasse": "gras", "gentille": "gentil",
    "nulle": "nul", "publique": "public", "maligne": "malin", "chère": "cher", "pleine": "plein",
    "prête": "prêt", "sûre": "sûr", "parce": "que", "ben": "bien",
    "bah": "bien", "ouais": "oui", "ceci": "ce", "cela": "ce", "lors": "lorsque",
    "afin": "pour", "fur": "mesure", "delà": "là", "ci": "ici", 
    "mêmes": "même", "importe": "importer",
}


def default_lexique_path() -> Path:
    return Path(os.environ.get("MEDIA_NOTES_LEXIQUE") or ROOT / "media-track" / "data" / "lexique383.tsv")


def load_lexique(path: Path) -> dict[str, float]:
    freq: dict[str, float] = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            lemma = _norm(row["lemme"]).replace("œ", "oe")
            try:
                f = float(row["freqlemfilms2"])
            except (TypeError, ValueError):
                continue
            freq[lemma] = freq.get(lemma, 0.0) + f
    return freq


def _candidates(w: str):
    yield w
    if w in _IRREGULAR:
        yield _IRREGULAR[w]
    bases = [w]
    if w.endswith(("s", "x")) and len(w) > 3:
        bases.append(w[:-1])
        yield w[:-1]
    if w.endswith("aux"):
        yield w[:-3] + "al"
    for b in bases:
        for suf, rep in (("euse", "eux"), ("ive", "if"), ("ère", "er"), ("elle", "el"), ("enne", "en"),
                         ("onne", "on"), ("ette", "et"), ("trice", "teur"), ("ète", "et"), ("e", "")):
            if b.endswith(suf) and len(b) > len(suf) + 2:
                yield b[: -len(suf)] + rep
        for suf, rep in (("ée", "er"), ("é", "er"), ("ées", "er"), ("és", "er"), ("ant", "er"), ("ante", "er"),
                         ("ie", "ir"), ("i", "ir"), ("ue", "re"), ("u", "re"), ("ue", "oir"), ("u", "oir"),
                         ("ite", "ire"), ("it", "ire"), ("e", "er"), ("es", "er"), ("ez", "er"), ("ons", "er"),
                         ("ent", "er"), ("ait", "er"), ("ais", "er"), ("era", "er"), ("erait", "er"),
                         ("t", "re"), ("ds", "dre"), ("d", "dre"), ("is", "ir"), ("it", "ir")):
            if b.endswith(suf) and len(b) > len(suf) + 1:
                stem = b[: -len(suf)]
                yield stem + rep
                if rep == "er":
                    yield re.sub(r"è([^aeiouy]+)$", r"é\1", stem) + "er"
                    yield re.sub(r"è([^aeiouy]+)$", r"e\1", stem) + "er"
                    if stem.endswith("oi"):
                        yield stem[:-2] + "oyer"
                    if stem.endswith(("ll", "tt")):
                        yield stem[:-1] + "er"


def lookup_freq(word: str, lex: dict[str, float]) -> float | None:
    w = word.replace("œ", "oe")
    if w in _IRREGULAR and _IRREGULAR[w] in lex:
        return max(lex[_IRREGULAR[w]], lex.get(w, 0.0))
    found = [lex[c] for c in _candidates(w) if c in lex]
    return max(found) if found else None


def term_frequency(term: str, lex: dict[str, float]) -> tuple[float | None, str, int]:
    """(frequency of the rarest content word, that word, number of content words)."""
    variant = term_variants(term)[0].replace("œ", "oe")
    whole = variant.strip(" !?.…")
    words: list[str] = []
    for chunk in re.findall(r"[a-zà-öø-ÿœæ'-]+", whole):
        chunk = re.sub(r"^(l|d|j|s|m|t|c|n|qu|jusqu)'", "", chunk)
        if chunk in lex or chunk in ("quelqu'un", "aujourd'hui"):
            words.append(chunk)
        else:
            words.extend(p for p in re.split(r"[-']", chunk) if len(p) > 1)
    content = [w for w in words if w not in _STOP and w not in _PLACEHOLDERS]
    if not content:
        content = [w for w in words if w not in _PLACEHOLDERS and w not in _ARTICLES] or words
    scored = [(lookup_freq(w, lex), w) for w in content]
    known = [(f, w) for f, w in scored if f is not None]
    unknown = [w for f, w in scored if f is None]
    if unknown and (not known or len(content) == 1):
        return None, unknown[0], len(content)
    if not known:
        return None, "", 0
    f, w = min(known)
    return f, w, len(content)


def vocab_level(item: dict, lex: dict[str, float]) -> dict:
    f, word, n = term_frequency(item.get("term", ""), lex)
    register, pos = item.get("register", ""), item.get("pos", "")
    if f is None:
        idx = 2 if n == 1 else 1
    else:
        idx = 0 if f >= A2_MIN_FREQ else 1 if f >= B1_MIN_FREQ else 2
    idiom = bool(_IDIOM_RE.search(pos) or _IDIOM_RE.search(register))
    formal = bool(_FORMAL_RE.search(register)) and not re.search(r"everyday|daily", register, re.I)
    if idx == 0 and (formal or (idiom and (f or 0) < 250) or (n >= 2 and (f or 0) < 150)):
        idx = 1
    elif idx == 1 and formal and re.search(r"literary|cultivated|elevated|soutenu", register, re.I) and (f or 0) < 20:
        idx = 2
    rec: dict = {"term": item.get("term", ""), "level": LEVELS[idx]}
    if f is not None:
        rec["freq"] = round(f, 1)
        rec["word"] = word
    return rec


_GRAMMAR_RULES = (
    ("B2+", r"past conditional|third conditional|conditionnel passé|past subjunctive|subjonctif passé|"
            r"plus-que-parfait du subj|lequel|auquel|duquel|nominali|literary|inversion|concessi|"
            r"quoi qu|quel que|si \+ adj|avoir beau|quitte à|faute de|participe|participial|ne explétif|"
            r"expletive|toujours est-il|n'en .* pas moins|pour autant|d'autant|futur antérieur|future perfect|"
            r"passive infinitive"),
    ("A2", r"ne-drop|dropp|t'as|y a\b|y'a|intonation|futur proche|near future|dislocation|"
           r"\bon\b.*(we|nous)|imperative|impératif|in-situ|in situ|contraction|reduction"),
    ("B1", r"subjonctif|subjunctive|conditionn|conditional|gérondif|gerund|plus-que-parfait|pluperfect|"
           r"\bdont\b|relative|passive|double pronoun|combined pronoun|pronoun order|reported|indirect|"
           r"causative|faire \+|faire causative|\by\b.*\ben\b|\ben\b.*\by\b|imparfait.*passé|passé.*imparfait|"
           r"ne .* que|restrictive|cleft|c'est .* qui|hypothetical|si \+|future|futur simple|connector|"
           r"bien que|pour que|avant que|après avoir|superlative|comparat|pronoun"),
)


def grammar_level(grp: dict) -> str:
    """Fallback guess from the title; set `level` on the pattern to override it."""
    text = _norm(grp.get("title", ""))
    for level, pattern in _GRAMMAR_RULES:
        if re.search(pattern, text):
            return level
    return "B1"


_LEVELS_CACHE: dict | None = None


def load_levels() -> dict:
    global _LEVELS_CACHE
    if _LEVELS_CACHE is None:
        _LEVELS_CACHE = json.loads(LEVELS_PATH.read_text(encoding="utf-8")) if LEVELS_PATH.exists() else {}
    return _LEVELS_CACHE


_LEX_CACHE: dict | None = None


def _local_lexique() -> dict[str, float]:
    global _LEX_CACHE
    if _LEX_CACHE is None:
        p = default_lexique_path()
        _LEX_CACHE = load_lexique(p) if p.exists() else {}
    return _LEX_CACHE


def grammar_key(grp: dict, idx: int) -> str:
    return str(grp.get("id") or f"g{idx + 1:02d}")


def resolve_vocab(slug: str, item: dict) -> dict:
    stored = load_levels().get(slug, {}).get("vocab", {}).get(item.get("id", ""))
    if stored and stored.get("term") == item.get("term"):
        rec = dict(stored)
    elif _local_lexique():
        rec = vocab_level(item, _local_lexique())
    else:
        rec = {}
    if item.get("level") in LEVELS:
        rec["level"] = item["level"]
    return rec


def resolve_grammar(slug: str, grp: dict, idx: int) -> str:
    if grp.get("level") in LEVELS:
        return grp["level"]
    stored = load_levels().get(slug, {}).get("grammar", {}).get(grammar_key(grp, idx))
    return stored if stored in LEVELS else grammar_level(grp)


# ---------------------------------------------------------------- advisories


def guide_modules() -> list[str]:
    return sorted(p.stem for p in SCRIPTS_DIR.glob("media_*_data.py"))


_INDEX_CACHE: list | None = None


def _vocab_index() -> list[tuple[int, str, str, str, set[str]]]:
    global _INDEX_CACHE
    if _INDEX_CACHE is None:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        _INDEX_CACHE = []
        for name in guide_modules():
            mod = importlib.import_module(name)
            meta = getattr(mod, "META", {})
            for it in getattr(mod, "VOCAB_ITEMS", []):
                _INDEX_CACHE.append((int(meta.get("order", 0)), meta.get("slug", name), it.get("id", ""),
                                     it.get("term", ""), term_keys(it.get("term", ""))))
    return _INDEX_CACHE


def near_duplicates(mod) -> list[str]:
    meta = getattr(mod, "META", {}) or {}
    order, slug = int(meta.get("order", 0)), meta.get("slug", "")
    earlier: dict[str, str] = {}
    for o, s, i, term, keys in sorted(_vocab_index(), key=lambda r: (r[0], r[1])):
        if s == slug or o > order:
            continue
        for k in keys:
            earlier.setdefault(k, f"{term!r} ({s} {i})")
    out = []
    for it in getattr(mod, "VOCAB_ITEMS", []):
        hits = sorted({earlier[k] for k in term_keys(it.get("term", "")) if k in earlier})
        if hits:
            out.append(f"{it.get('id')}: {it.get('term')!r} ≈ {hits[0]}")
    return out


def advisories(mod, slug: str) -> dict[str, list[str]]:
    vocab = getattr(mod, "VOCAB_ITEMS", [])
    out: dict[str, list[str]] = {}
    if len(vocab) > VOCAB_CEILING:
        out["vocab ceiling"] = [f"{len(vocab)} vocab items; {VOCAB_CEILING} is a ceiling, so trim to the most useful"]
    rare, missing = [], []
    for it in vocab:
        rec = resolve_vocab(slug, it)
        if "level" not in rec:
            missing.append(f"{it.get('id')}: {it.get('term')!r}")
        elif "freq" in rec and rec["freq"] < RARE_FREQ:
            rare.append(f"{it.get('id')}: {it.get('term')!r} ('{rec['word']}' {rec['freq']}/million)")
    if rare:
        out["rare words"] = rare
    if missing:
        out["untagged levels (run scripts/media_notes_quality.py --lexique …)"] = missing
    dups = near_duplicates(mod)
    if dups:
        out["near-duplicates of earlier guides"] = dups
    return out


def write_levels(data: dict) -> None:
    lines = ["{"]
    slugs = sorted(data)
    for n, slug in enumerate(slugs):
        lines.append(f"  {json.dumps(slug)}: {{")
        lines.append(f'    "grammar": {json.dumps(data[slug]["grammar"], ensure_ascii=False, sort_keys=True)},')
        lines.append('    "vocab": {')
        items = sorted(data[slug]["vocab"].items())
        lines.append(",\n".join(f"      {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in items))
        lines.append("    }")
        lines.append("  }" + ("," if n < len(slugs) - 1 else ""))
    lines.append("}")
    LEVELS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh CEFR-style level tags in scripts/media_levels.json.")
    ap.add_argument("--lexique", type=Path, default=default_lexique_path())
    ap.add_argument("--recompute", action="store_true", help="Recompute vocab levels even when already stored.")
    args = ap.parse_args()
    if not args.lexique.exists():
        raise SystemExit(f"Lexique TSV not found: {args.lexique}")
    lex = load_lexique(args.lexique)
    sys.path.insert(0, str(SCRIPTS_DIR))
    old, new = load_levels(), {}
    for name in guide_modules():
        mod = importlib.import_module(name)
        slug = mod.META["slug"]
        prev = old.get(slug, {})
        vocab = {}
        for it in mod.VOCAB_ITEMS:
            rec = prev.get("vocab", {}).get(it["id"])
            keep = rec and rec.get("term") == it["term"] and not args.recompute
            vocab[it["id"]] = rec if keep else vocab_level(it, lex)
        grammar = {grammar_key(g, i): prev.get("grammar", {}).get(grammar_key(g, i)) or grammar_level(g)
                   for i, g in enumerate(mod.GRAMMAR_PATTERNS)}
        new[slug] = {"grammar": grammar, "vocab": vocab}
    write_levels(new)
    print(f"Wrote levels for {len(new)} guides to {LEVELS_PATH}")


if __name__ == "__main__":
    main()
