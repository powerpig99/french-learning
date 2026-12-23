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

    def lookup(self, lemma: str, ud_pos: str) -> tuple[float, str]:
        """Return (freqlemfilms2, genre) for (lemma, UD POS) with reflexive & POS fallbacks."""
        clean = (lemma or "").strip().lower()
        if not clean:
            return 0.0, ""
        pos_upper = (ud_pos or "").strip().upper()
        candidates = [clean]
        stripped_reflexive = CLITIC_SE_RE.sub("", clean).strip()
        if stripped_reflexive and stripped_reflexive != clean:
            candidates.append(stripped_reflexive)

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


class FrenchLemmatizer:
    """Lazy wrapper around spaCy fr_dep_news_trf with French elision/reflexive cleanup."""

    def __init__(self, model_name: str = "fr_dep_news_trf"):
        self.model_name = model_name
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
        return self._extract_tokens(doc)

    def lemmatize_batch(self, texts: list[str], batch_size: int = 32) -> list[list[TokenLemma]]:
        if not texts:
            return []
        nlp = self._ensure_loaded()
        return [self._extract_tokens(doc) for doc in nlp.pipe(texts, batch_size=batch_size)]

    @staticmethod
    def _extract_tokens(doc: Any) -> list[TokenLemma]:
        out: list[TokenLemma] = []
        for tok in doc:
            if tok.is_space or tok.is_punct or tok.like_num:
                continue
            pos = tok.pos_.upper()
            if pos in SKIP_UD_POS:
                continue
            raw_lemma = (tok.lemma_ or tok.text).strip().lower()
            raw_lemma = raw_lemma.strip("«»\"'’.,!?;:()[]—–- ")
            if not raw_lemma:
                continue
            # Clean residual elided prefixes if spaCy kept them attached (e.g. "l'eau" -> "eau")
            if "'" in raw_lemma or "’" in raw_lemma:
                parts = re.split(r"['’]", raw_lemma, maxsplit=1)
                if len(parts) == 2 and parts[0] in {"c", "d", "j", "l", "m", "n", "s", "t", "qu"} and len(parts[1]) >= 2:
                    raw_lemma = parts[1]
            if len(raw_lemma) == 1 and raw_lemma not in VALID_ONE_CHAR_FR:
                continue
            if not any(ch.isalpha() for ch in raw_lemma):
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
