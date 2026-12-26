"""French UD -> Lexique 3.83 POS mapper, fast Lexique loader, and spaCy trf lemmatizer."""

from __future__ import annotations

import csv
import importlib.util
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fr_media.config import PipelineConfig


SKIP_UD_POS = {"PUNCT", "SPACE", "SYM", "NUM", "X", "PROPN"}

# Universal Dependencies POS -> ordered Lexique 3.83 `cgram` candidates
UD_TO_LEXIQUE: dict[str, tuple[str, ...]] = {
    "VERB": ("VER", "AUX"),
    "AUX": ("AUX", "VER"),
    "NOUN": ("NOM",),
    "ADJ": ("ADJ", "ADJ:num", "ADJ:ind", "ADJ:dem", "ADJ:pos"),
    "ADV": ("ADV",),
    "ADP": ("PRE",),
    "PRON": ("PRO:per", "PRO:dem", "PRO:ind", "PRO:int", "PRO:pos", "PRO:rel", "PRO"),
    "DET": ("ART:def", "ART:ind", "ADJ:dem", "ADJ:pos", "ADJ:ind", "ART"),
    "CCONJ": ("CON",),
    "SCONJ": ("CON",),
    "INTJ": ("ONO",),
}

LEXIQUE_TO_UD: dict[str, str] = {
    "VER": "VERB",
    "AUX": "AUX",
    "NOM": "NOUN",
    "ADJ": "ADJ",
    "ADV": "ADV",
    "PRE": "ADP",
    "PRO": "PRON",
    "ART": "DET",
    "CON": "CCONJ",
    "ONO": "INTJ",
}

VALID_ONE_CHAR_FR = {"a", "à", "y", "ô"}
ELISION_PREFIX_RE = re.compile(r"^(?:[cdjlmnst]|qu)['’]", flags=re.IGNORECASE)
CLITIC_SE_RE = re.compile(r"^(?:se\s+|s['’])", flags=re.IGNORECASE)
CLITIC_TAIL_RE = re.compile(
    r"-(?:le|la|les|lui|leur|moi|toi|nous|vous|y|en)"
    r"(?:-(?:le|la|les|lui|leur|moi|toi|nous|vous|y|en))*$",
    flags=re.IGNORECASE,
)
INTERNAL_NOISE_RE = re.compile(r"[#|«»\"”“]")
VALID_FR_LEMMA_RE = re.compile(r"^[a-zà-öø-ÿœæ'-]+$", flags=re.IGNORECASE)
FR_INFINITIVE_ENDINGS = ("er", "ir", "re", "oir", "ïr")

# Unambiguous invariable French interjections, response particles, and presentatives
# frequently mistagged by fr_dep_news_trf as NOUN/VERB/ADJ/ADV (e.g., voilà->VERB,
# ok->NOUN/VERB, oui->ADJ, bravo->NOUN, chut->VERB 'choir', allô->ADJ 'allö').
# Excludes content-word homographs (e.g., 'ouf' verlan adj, 'merci'/'pardon'/'salut').
UNAMBIGUOUS_INTJ_OR_PRESENTATIVE: frozenset[str] = frozenset(
    {
        "ok",
        "okay",
        "voilà",
        "voici",
        "oui",
        "non",
        "ouais",
        "mouais",
        "hein",
        "ben",
        "bah",
        "euh",
        "bof",
        "bravo",
        "allô",
        "allo",
        "chut",
        "hop",
        "eh",
        "oh",
        "ah",
        "aïe",
        "zut",
    }
)

_SUIS_OBLIQUE_DEPS: frozenset[str] = frozenset(
    {"obl", "obl:arg", "obl:mod", "obl:agent", "iobj", "expl:comp"}
)
_SUIS_DIRECT_OBJ_DEPS: frozenset[str] = frozenset({"obj", "ccomp", "xcomp"})

_VER_ORTHO_CACHE: tuple[frozenset[str], dict[str, str]] | None = None

# Unambiguous pure-English subtitle interjections/connectors that leaked into Lexique 3.83
# from English dialogue in films and should never become French vocabulary flashcards.
UNAMBIGUOUS_ENGLISH_IN_LEXIQUE: frozenset[str] = frozenset(
    {"please", "because", "hello", "yeah", "bye"}
)

# Uninflected pure-English code-switches (Decision 1A) excluded from Stage 3 unknown slots.
# Intentionally excludes all French cognates/homographs ('issue', 'grave', 'place', 'pain',
# 'but', 'car', 'fin', 'people'), established French borrowings ('cool', 'job', 'boss',
# 'parking', 'shopping', 'week-end', 'match', 'film', 'stress', 'look', 'pull', 'ok'),
# and French-inflected loan verbs ('checker', 'stresser', 'liker').
PURE_ENGLISH_CODE_SWITCHES: frozenset[str] = frozenset(
    {
        "sorry", "please", "thanks", "thank", "whatever", "fuck", "fucking", "bullshit",
        "awesome", "amazing", "perfect", "offline", "somebody", "everybody", "nobody",
        "nothing", "something", "anything", "everything", "welcome", "goodbye", "hello",
        "yeah", "nope", "okay", "dude", "buddy", "honey", "darling", "sweetheart",
        "bitch", "asshole", "motherfucker", "really", "seriously", "actually", "obviously",
        "probably", "maybe", "always", "never", "forever", "together", "tonight",
        "tomorrow", "yesterday", "morning", "beautiful", "wonderful", "crazy", "happy",
        "ready", "wait", "know", "think", "want", "need", "wrong", "good", "bad", "better",
        "world", "life", "money", "heart", "mind", "free", "true", "little", "guys",
        "friend", "fake", "random", "attending", "warm", "rules", "meant", "choose",
        "born", "valid", "feelings", "judge", "asking", "anyone", "because", "would",
        "could", "should", "where", "which", "their", "what", "when", "with",
        "from", "have", "they", "your", "this", "that", "there", "here", "just", "make",
        "come", "take", "give", "work", "stay", "keep", "hold", "bring", "happen",
        "write", "lose", "meet", "learn", "watch", "follow", "speak", "read", "allow",
        "spend", "grow", "walk", "offer", "remember", "love", "buy", "send", "expect",
        "build", "fall", "reach", "kill", "suggest", "raise", "sell", "wear", "damn",
        "hell", "omg", "wtf", "oops", "bye", "stuff", "today", "funny", "angry", "scared",
        "tired", "hungry", "busy", "stupid", "smart", "weak", "easy", "heavy", "empty",
        "dirty", "alone", "dead", "alive", "sick", "hard", "slow", "young", "small",
        "great", "still", "again", "nevermind", "anyway",
    }
)


def clean_french_lemma(raw: str) -> str:
    """Normalize a French lemma by stripping internal quote/compound artifacts and residual elisions."""
    s = (raw or "").strip().lower()
    s = INTERNAL_NOISE_RE.sub("", s)
    s = s.strip("«»\"'’.,!?;:()[]—–- ")
    if "'" in s or "’" in s:
        parts = re.split(r"['’]", s, maxsplit=1)
        if (
            len(parts) == 2
            and parts[0] in {"c", "d", "j", "l", "m", "n", "s", "t", "qu"}
            and len(parts[1]) >= 2
        ):
            s = parts[1]
    return s


@dataclass(frozen=True)
class TokenLemma:
    surface: str
    lemma: str
    pos: str
    is_stop: bool = False


def normalize_lexique_cgram(raw_cgram: str) -> str:
    return (raw_cgram or "").strip().upper()


def lexique_cgram_to_ud(cgram: str) -> str:
    upper = normalize_lexique_cgram(cgram)
    if upper in LEXIQUE_TO_UD:
        return LEXIQUE_TO_UD[upper]
    base = upper.split(":", 1)[0]
    return LEXIQUE_TO_UD.get(base, "NOUN")


def _parse_fr_float(raw: str) -> float:
    cleaned = (raw or "").strip().replace(",", ".")
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _locate_bundled_lexique383() -> Path:
    spec = importlib.util.find_spec("pylexique")
    if spec is None or not spec.submodule_search_locations:
        raise FileNotFoundError(
            "pylexique package is not installed; cannot locate bundled Lexique383.txt."
        )
    pkg_dir = Path(next(iter(spec.submodule_search_locations)))
    candidate = pkg_dir / "Lexique383" / "Lexique383.txt"
    if not candidate.exists():
        raise FileNotFoundError(f"Bundled Lexique383.txt not found at {candidate}")
    return candidate


def _load_verb_ortho_index() -> tuple[frozenset[str], dict[str, str]]:
    """
    Lazily compile and memoize (valid_infinitive_ver_lemmas, ortho -> best_infinitive_lemma)
    from bundled Lexique383.txt. Filters out Lexique's ~25 corrupt non-infinitive VER rows
    (e.g. 'sais', 'aurai', 'connais') and resolves ambiguous orthos by lemma frequency.
    """
    global _VER_ORTHO_CACHE
    if _VER_ORTHO_CACHE is not None:
        return _VER_ORTHO_CACHE

    src = _locate_bundled_lexique383()
    ver_lemmas: set[str] = set()
    best_by_ortho: dict[str, tuple[str, float]] = {}

    with src.open("r", encoding="iso-8859-1", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        next(reader, None)
        for row in reader:
            if len(row) < 7:
                continue
            cgram = normalize_lexique_cgram(row[3])
            if cgram not in ("VER", "AUX"):
                continue
            lemme = row[2].strip().lower()
            if not lemme or not lemme.endswith(FR_INFINITIVE_ENDINGS):
                continue
            ver_lemmas.add(lemme)
            ortho = row[0].strip().lower()
            if not ortho:
                continue
            freq = _parse_fr_float(row[6])
            prev = best_by_ortho.get(ortho)
            if prev is None or freq > prev[1]:
                best_by_ortho[ortho] = (lemme, freq)

    _VER_ORTHO_CACHE = (
        frozenset(ver_lemmas),
        {ortho: lemme for ortho, (lemme, _freq) in best_by_ortho.items()},
    )
    return _VER_ORTHO_CACHE


def build_lexique_cache(cache_tsv: Path) -> Path:
    """Compile pylexique's iso-8859-1 Lexique383.txt into a fast UTF-8 lemma frequency TSV."""
    src = _locate_bundled_lexique383()
    cache_tsv.parent.mkdir(parents=True, exist_ok=True)
    best: dict[tuple[str, str], tuple[float, str]] = {}

    with src.open("r", encoding="iso-8859-1", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        header = next(reader, None)
        if not header:
            raise RuntimeError(f"Empty Lexique383 file: {src}")
        for row in reader:
            if len(row) < 7:
                continue
            lemme = row[2].strip().lower()
            cgram = normalize_lexique_cgram(row[3])
            genre = row[4].strip().lower()
            freq = _parse_fr_float(row[6])
            if not lemme or not cgram:
                continue
            key = (lemme, cgram)
            prev = best.get(key)
            if prev is None or freq > prev[0] or (freq == prev[0] and not prev[1] and genre):
                best[key] = (freq, genre or (prev[1] if prev else ""))

    with cache_tsv.open("w", encoding="utf-8", newline="") as out_fh:
        writer = csv.writer(out_fh, delimiter="\t")
        writer.writerow(["lemme", "cgram", "genre", "freqlemfilms2"])
        for (lemme, cgram), (freq, genre) in sorted(best.items(), key=lambda kv: -kv[1][0]):
            writer.writerow([lemme, cgram, genre, f"{freq:.4f}"])
    return cache_tsv


class LexiqueIndex:
    """Fast in-memory Lexique 3.83 frequency index without pkg_resources dependency."""

    def __init__(self, cache_tsv: Path):
        if not cache_tsv.exists():
            build_lexique_cache(cache_tsv)
        self.cache_tsv = cache_tsv
        self._by_exact: dict[tuple[str, str], tuple[float, str]] = {}
        self._by_base: dict[tuple[str, str], tuple[float, str]] = {}
        self._by_lemma: dict[str, tuple[float, str]] = {}
        self._rows_sorted: list[tuple[str, str, float]] = []
        self._load()

    def _load(self) -> None:
        with self.cache_tsv.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            for row in reader:
                lemme = row["lemme"].strip().lower()
                cgram = normalize_lexique_cgram(row["cgram"])
                base = cgram.split(":", 1)[0]
                genre = (row.get("genre") or "").strip().lower()
                freq = _parse_fr_float(row["freqlemfilms2"])
                self._by_exact[(lemme, cgram)] = (freq, genre)
                prev_base = self._by_base.get((lemme, base))
                if prev_base is None or freq > prev_base[0]:
                    self._by_base[(lemme, base)] = (freq, genre)
                prev_lem = self._by_lemma.get(lemme)
                if prev_lem is None or freq > prev_lem[0]:
                    self._by_lemma[lemme] = (freq, genre)
                self._rows_sorted.append((lemme, cgram, freq))

    @staticmethod
    def _lemma_candidates(clean: str) -> list[str]:
        """Build lookup variants including iso-8859-1 ligature expansions (œ->oe, æ->ae) and reflexive stripping."""
        candidates: list[str] = []
        bases = [clean]
        expanded = clean.replace("œ", "oe").replace("æ", "ae")
        if expanded != clean:
            bases.append(expanded)
        for base in bases:
            if base and base not in candidates:
                candidates.append(base)
            stripped = CLITIC_SE_RE.sub("", base).strip()
            if stripped and stripped not in candidates:
                candidates.append(stripped)
        return candidates

    def has_lemma(self, lemma: str) -> bool:
        """Return True if `lemma` (or its ligature/reflexive variant) exists in Lexique 3.83."""
        clean = clean_french_lemma(lemma)
        if not clean:
            return False
        return any(cand in self._by_lemma for cand in self._lemma_candidates(clean))

    def is_verb_lemma(self, lemma: str) -> bool:
        """Return True if `lemma` is a genuine French VER/AUX infinitive present in Lexique 3.83."""
        clean = clean_french_lemma(lemma)
        if not clean:
            return False
        ver_lemmas, _ = _load_verb_ortho_index()
        return any(
            cand.endswith(FR_INFINITIVE_ENDINGS) and cand in ver_lemmas
            for cand in self._lemma_candidates(clean)
        )

    def resolve_verb_lemma(self, surface: str) -> str | None:
        """Resolve an inflected French verb surface form to its canonical Lexique 3.83 infinitive."""
        clean = clean_french_lemma(surface)
        if not clean:
            return None
        _, ver_ortho = _load_verb_ortho_index()
        forms_to_try = self._lemma_candidates(clean)
        stripped_clitic = CLITIC_TAIL_RE.sub("", clean).strip("-")
        if stripped_clitic and stripped_clitic != clean:
            for cand in self._lemma_candidates(stripped_clitic):
                if cand not in forms_to_try:
                    forms_to_try.append(cand)
        for cand in forms_to_try:
            hit = ver_ortho.get(cand)
            if hit is not None:
                return hit
        return None

    def lookup(self, lemma: str, ud_pos: str) -> tuple[float, str]:
        """Return (freqlemfilms2, genre) for (lemma, UD POS) with ligature, reflexive & POS fallbacks."""
        clean = (lemma or "").strip().lower()
        if not clean:
            return 0.0, ""
        pos_upper = (ud_pos or "").strip().upper()
        candidates = self._lemma_candidates(clean)

        lex_tags = UD_TO_LEXIQUE.get(pos_upper, ())
        for cand in candidates:
            for tag in lex_tags:
                hit = self._by_exact.get((cand, tag))
                if hit is not None:
                    return hit
            for tag in lex_tags:
                base = tag.split(":", 1)[0]
                hit = self._by_base.get((cand, base))
                if hit is not None:
                    return hit
        # Fallback: same lemma under any POS (e.g., past participle ADJ vs VER)
        for cand in candidates:
            hit = self._by_lemma.get(cand)
            if hit is not None:
                return hit
        return 0.0, ""

    def is_uninflected_english_loan(self, lemma: str, surface: str = "") -> bool:
        """
        Return True for uninflected pure-English code-switches (e.g. 'perfect', 'offline',
        'awesome', 'somebody', 'sorry', 'whatever', 'please') so they neither consume i+1
        unknown slots nor become French flashcards.
        Preserves French cognates/homographs ('issue', 'grave', 'place', 'pain', 'but'),
        established French borrowings in Lexique 3.83 ('cool', 'job', 'boss', 'parking',
        'shopping', 'week-end', 'match', 'film', 'look'), and French-inflected verbs ('checker').
        """
        clean_lem = clean_french_lemma(lemma)
        clean_surf = clean_french_lemma(surface) if surface else ""
        if not clean_lem and not clean_surf:
            return False
        for form in (clean_lem, clean_surf):
            if form and any(not ch.isascii() for ch in form):
                return False
        for form in (clean_lem, clean_surf):
            if not form or form in UNAMBIGUOUS_ENGLISH_IN_LEXIQUE:
                continue
            freq, _ = self.lookup(form, "")
            if freq >= 1.0:
                return False
        return (
            clean_lem in PURE_ENGLISH_CODE_SWITCHES
            or clean_surf in PURE_ENGLISH_CODE_SWITCHES
        )

    def top_lemmas(self, n: int) -> list[tuple[str, str]]:
        """Return top-N (lemma, UD_POS) entries ranked by freqlemfilms2."""
        seen: set[tuple[str, str]] = set()
        out: list[tuple[str, str]] = []
        for lemme, cgram, _freq in self._rows_sorted:
            ud = lexique_cgram_to_ud(cgram)
            key = (lemme, ud)
            if key in seen:
                continue
            seen.add(key)
            out.append(key)
            if len(out) >= n:
                break
        return out


def _is_locative_or_copular_suis(tok: Any) -> bool:
    """
    Detect when spaCy fr_dep_news_trf mis-lemmatizes locative/existential 1sg 'être'
    ('je suis dans la maison', 'j'y suis', 'j'en suis', 'je suis avec lui', 'je suis là')
    as 'suivre' (VERB). Genuine 'suivre' either lacks a 1sg 'je' subject (imperative
    'Suis-moi !'), takes a direct object ('Je te suis', 'Je suis les cours'), or is bare
    intransitive without an oblique/locative complement ('Tu vas vite, je ne suis plus').
    """
    children = list(getattr(tok, "children", ()))
    if not children:
        return False
    has_1sg_je = any(
        getattr(c, "dep_", "") == "nsubj"
        and clean_french_lemma(getattr(c, "text", "")) in {"je", "j"}
        for c in children
    )
    if not has_1sg_je:
        return False
    if any(getattr(c, "dep_", "") in _SUIS_DIRECT_OBJ_DEPS for c in children):
        return False
    for child in children:
        dep = getattr(child, "dep_", "")
        c_pos = getattr(child, "pos_", "").upper()
        if dep in _SUIS_OBLIQUE_DEPS:
            return True
        if dep == "dep" and c_pos in {"PRON", "ADV", "NOUN", "PROPN"}:
            return True
    return False


class FrenchLemmatizer:
    """Lazy wrapper around spaCy fr_dep_news_trf with quote sanitation, elision cleanup, and OOV PROPN filtering."""

    def __init__(self, model_name: str = "fr_dep_news_trf", lexique: LexiqueIndex | None = None):
        self.model_name = model_name
        self.lexique = lexique
        self._nlp: Any = None

    def _ensure_loaded(self) -> Any:
        if self._nlp is None:
            import spacy

            try:
                self._nlp = spacy.load(self.model_name)
            except OSError as exc:
                raise RuntimeError(
                    f"spaCy model '{self.model_name}' is not installed. "
                    f"Install it inside media-track/ with:\n"
                    f"  uv pip install https://github.com/explosion/spacy-models/releases/download/"
                    f"{self.model_name}-3.8.0/{self.model_name}-3.8.0-py3-none-any.whl"
                ) from exc
        return self._nlp

    def lemmatize(self, text: str) -> list[TokenLemma]:
        nlp = self._ensure_loaded()
        doc = nlp(text)
        return self._extract_tokens(doc, lexique=self.lexique)

    def lemmatize_batch(self, texts: list[str], batch_size: int = 32) -> list[list[TokenLemma]]:
        if not texts:
            return []
        nlp = self._ensure_loaded()
        return [self._extract_tokens(doc, lexique=self.lexique) for doc in nlp.pipe(texts, batch_size=batch_size)]

    @staticmethod
    def _extract_tokens(doc: Any, lexique: LexiqueIndex | None = None) -> list[TokenLemma]:
        out: list[TokenLemma] = []
        for tok in doc:
            if tok.is_space or tok.is_punct or tok.like_num:
                continue
            pos = tok.pos_.upper()
            if pos in SKIP_UD_POS:
                continue
            surf_clean = clean_french_lemma(tok.text)
            raw_lemma = clean_french_lemma(tok.lemma_ or tok.text)
            if not raw_lemma and not surf_clean:
                continue

            # 1. Normalize unambiguous interjections/presentatives mistagged as open-class POS
            if surf_clean in UNAMBIGUOUS_INTJ_OR_PRESENTATIVE:
                pos = "INTJ"
                raw_lemma = surf_clean
            elif surf_clean == "si" and pos == "VERB":
                pos = "ADV"
                raw_lemma = "si"
            # 2. Disambiguate copular/locative 1sg 'suis' mis-lemmatized by UD French as 'suivre'
            elif (
                surf_clean == "suis"
                and pos == "VERB"
                and raw_lemma == "suivre"
                and _is_locative_or_copular_suis(tok)
            ):
                raw_lemma = "être"
                pos = "AUX"
            # 3. Resolve spaCy non-infinitive finite VERB stubs / back-formations via Lexique 3.83
            elif pos == "VERB" and lexique is not None and not lexique.is_verb_lemma(raw_lemma):
                resolved = lexique.resolve_verb_lemma(surf_clean)
                if resolved is not None:
                    raw_lemma = resolved

            if not raw_lemma:
                continue
            # Filter mid-sentence capitalized proper names mistagged as NOUN/ADJ when absent from Lexique 3.83
            is_mid_cap = (
                not bool(tok.is_sent_start)
                and tok.i > 0
                and tok.text[:1].isupper()
                and not tok.text.isupper()
            )
            if is_mid_cap and lexique is not None and not lexique.has_lemma(raw_lemma):
                continue
            if len(raw_lemma) == 1 and raw_lemma not in VALID_ONE_CHAR_FR:
                continue
            if not any(ch.isalpha() for ch in raw_lemma) or not VALID_FR_LEMMA_RE.match(raw_lemma):
                continue
            out.append(
                TokenLemma(
                    surface=tok.text,
                    lemma=raw_lemma,
                    pos=pos,
                    is_stop=bool(tok.is_stop),
                )
            )
        return out


def extract_tutoring_sentences(cfg: PipelineConfig) -> list[str]:
    """Read all French sentences from sessions/class-*/anki/*.tsv in the parent french-learning repo."""
    sessions_dir = cfg.repo_root / "sessions"
    if not sessions_dir.exists():
        return []
    sentences: list[str] = []
    for tsv_path in sorted(sessions_dir.glob("class-*/anki/*.tsv")):
        french_col = 4
        with tsv_path.open("r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.rstrip("\r\n")
                if not line:
                    continue
                if line.startswith("#columns:"):
                    cols = line.split(":", 1)[1].split("\t")
                    if "French" in cols:
                        french_col = cols.index("French")
                    continue
                if line.startswith("#"):
                    continue
                parts = line.split("\t")
                if len(parts) > french_col:
                    text = parts[french_col].strip()
                    if text:
                        sentences.append(text)
    return sentences
