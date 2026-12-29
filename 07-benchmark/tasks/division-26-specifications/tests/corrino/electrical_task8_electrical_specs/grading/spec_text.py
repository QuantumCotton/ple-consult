"""Specification-section text model for grading: DOCX paragraphs -> section / PART / article / paragraph scopes, with
quantity extraction and the assertion primitives used by the constraint families.

Robust-to-wording rules:
  * matching is on normalised text: lower case, unified quotes/dashes/spaces, "per cent"/"percent" -> %, thousands
    separators removed inside numbers;
  * quantities are compared after unit conversion (10,000 amperes == 10 kA);
  * scopes fall back from paragraph -> article -> PART -> whole section, and every assertion states which scope it
    may fall back to, so a solver who moved a sentence within the article is not penalised.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ------------------------------------------------------------------------------------------------ normalisation
_QUOTES = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-",
           " ": " ", " ": " ", "°": " deg "}


def norm(s: str) -> str:
    for a, b in _QUOTES.items():
        s = s.replace(a, b)
    s = s.lower()
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)          # 10,000 -> 10000
    s = re.sub(r"\bper\s*cent\b|\bpercent\b", "%", s)
    s = re.sub(r"\b(one|two|three|four|five|six|seven|eight|nine|ten)(?=[\s-]+(years?|hours?|minutes?|seconds?|feet|foot|inch(es)?|db|dba|%|days?|weeks?)\b)",
               lambda m: str(["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"].index(m.group(1)) + 1), s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# unit -> (dimension, factor to base)
UNITS = [
    (r"kaic|ka\b|kilo-?amperes?", ("A", 1000.0)),
    (r"amperes?|amps?\b|a\b(?!\.?\s*m\b)", ("A", 1.0)),
    (r"kv\b|kilovolts?", ("V", 1000.0)),
    (r"volts?\b|v\b|vac\b", ("V", 1.0)),
    (r"kva\b", ("kVA", 1.0)),
    (r"kw\b|kilowatts?", ("kW", 1.0)),
    (r"%", ("%", 1.0)),
    (r"hours?\b|hrs?\b", ("h", 1.0)),
    (r"minutes?\b|mins?\b", ("min", 1.0)),
    (r"seconds?\b|secs?\b|s\b", ("s", 1.0)),
    (r"years?\b|yrs?\b", ("yr", 1.0)),
    (r"feet\b|foot\b|ft\b|'", ("ft", 1.0)),
    (r"inches\b|inch\b|in\.(?=\s)|in\b|\"", ("in", 1.0)),
    (r"mm\b|millimet(?:er|re)s?", ("in", 1 / 25.4)),
    (r"m\b|met(?:er|re)s?", ("ft", 3.28084)),
    (r"ohms?\b|Ω", ("ohm", 1.0)),
    (r"lumens? per watt|lumens?/watt|lm per w\b|lm/w\b|lpw\b", ("lm/W", 1.0)),
    (r"k\b|kelvin", ("K", 1.0)),
    (r"db(?:a)?\b|decibels?", ("dB", 1.0)),
    (r"cal/cm2|cal/cm\^?2|calories? per square centimet(?:er|re)", ("cal/cm2", 1.0)),
    (r"gallons?\b|gal\b", ("gal", 1.0)),
    (r"mph\b|miles per hour", ("mph", 1.0)),
    (r"awg\b", ("AWG", 1.0)),
    (r"g\b", ("g", 1.0)),
    (r"kcmil\b|mcm\b", ("kcmil", 1.0)),
]
_QUAL = r"(?:(?:rms|symmetrical|sym\.?|asymmetrical|minimum|min\.|interrupting|withstand|short-circuit|nominal|continuous)\s+){0,3}"
_QTY = re.compile(r"(?<![\w./])(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*(?:-\s*)?" + _QUAL + "(" + "|".join(u for u, _ in UNITS) + r")")


def _num(tok: str):
    """'10', '0.72', '3/4' (proper fraction only), '1 1/2'; improper 'a/b' (e.g. 208/120) is not a number."""
    tok = tok.strip()
    m = re.fullmatch(r"(\d+)\s+(\d+)/(\d+)", tok)
    if m:
        n, d = int(m.group(2)), int(m.group(3))
        return int(m.group(1)) + n / d if 0 < n < d else None
    m = re.fullmatch(r"(\d+)/(\d+)", tok)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        return n / d if 0 < n < d else None
    return float(tok)


@dataclass
class Qty:
    value: float
    dim: str
    raw: str
    pos: int


def quantities(text_norm: str) -> list[Qty]:
    out = []
    for m in _QTY.finditer(text_norm):
        num, unit = m.group(1), m.group(2)
        val = _num(num)
        if val is None:
            continue
        for pat, (dim, f) in UNITS:
            if re.fullmatch(pat, unit):
                out.append(Qty(val * f, dim, m.group(0), m.start()))
                break
    return out


# ------------------------------------------------------------------------------------------------ section model
SEC_RE = re.compile(r"\bsection\s+(\d{2})\s*(\d{2})\s*(\d{2})(?:\.(\d{2})\s*(\d{2}))?", re.I)
PART_RE = re.compile(r"^\s*part\s*([123])\b\s*[-:.]?\s*(.*)$", re.I)
ART_RE = re.compile(r"^\s*([123])\.(\d{1,2})\s+(.{2,120})$")
PARA_RE = re.compile(r"^\s*([123])\.(\d{1,2})\.(\d{1,2})(?:\.(\d{1,2}))?\s+(.{1,160})$")


@dataclass
class Article:
    part: int
    number: str
    title: str
    paras: list = field(default_factory=list)       # [(subtitle, text)]

    @property
    def text(self) -> str:
        return " \n".join(t for _, t in self.paras)


@dataclass
class Section:
    number: str                 # "26 20 00" (with ".00 10" suffix if present)
    title: str
    paragraphs: list            # raw texts
    articles: list              # [Article]
    parts_found: list           # [1,2,3] in order seen
    end_marker: bool

    def full_text(self) -> str:
        return norm(" \n".join(self.paragraphs))

    def part_text(self, part: int) -> str:
        return norm(" \n".join(a.text for a in self.articles if a.part == part) +
                    " \n" + " \n".join(a.title for a in self.articles if a.part == part))

    def find_articles(self, keywords: list[str], part: int | None = None) -> list[Article]:
        ks = [norm(k) for k in keywords]
        res = [a for a in self.articles if (part is None or a.part == part) and all(k in norm(a.title) for k in ks)]
        if res:
            return res
        # paragraph-title level match: article containing a sub-paragraph titled with the keywords
        res = []
        for a in self.articles:
            if part is not None and a.part != part:
                continue
            if any(sub and all(k in norm(sub) for k in ks) for sub, _ in a.paras):
                res.append(a)
        return res


def parse_section(paras: list[str]) -> Section:
    texts = [p for p in paras if p.strip()]
    number = title = ""
    for i, t in enumerate(texts[:12]):
        m = SEC_RE.search(t)
        if m:
            number = f"{m.group(1)} {m.group(2)} {m.group(3)}" + (f".{m.group(4)} {m.group(5)}" if m.group(4) else "")
            rest = SEC_RE.sub("", t).strip(" -:")
            title = rest if len(rest) > 3 else (texts[i + 1] if i + 1 < len(texts) else "")
            break
    articles: list[Article] = []
    parts = []
    part = 0
    cur: Article | None = None
    sub = ""
    end = False
    for t in texts:
        if re.search(r"end of section", t, re.I):
            end = True
            continue
        m = PART_RE.match(t)
        if m and len(t) < 60:
            part = int(m.group(1))
            parts.append(part)
            cur = None
            continue
        m = PARA_RE.match(t)
        if m and cur is not None:
            sub = m.group(5).strip()
            # a numbered paragraph line may carry its title and text in one line: "1.2.1 Title.  Text..."
            cur.paras.append((sub.split(".")[0][:80], sub))
            continue
        m = ART_RE.match(t)
        letters = [c for c in (m.group(3) if m else "") if c.isalpha()]
        upper_ratio = sum(c.isupper() for c in letters) / len(letters) if letters else 0.0
        if m and part and int(m.group(1)) == part and upper_ratio >= 0.6:   # UFS 1-300-02 R3.4: ARTICLE titles upper case
            cur = Article(part, f"{m.group(1)}.{m.group(2)}", m.group(3).strip())
            articles.append(cur)
            sub = ""
            continue
        if cur is not None:
            cur.paras.append((sub, t))
    return Section(number, title, texts, articles, parts, end)


# ------------------------------------------------------------------------------------------------ assertions
def scope_text(sec: Section, scope: dict) -> str:
    """scope = {"article": [kw...], "part": n, "para": [kw...], "fallback": "article|part|section"}"""
    part = scope.get("part")
    kws = scope.get("article")
    if kws:
        arts = sec.find_articles(kws, part)
        if arts:
            if scope.get("para"):
                pk = [norm(k) for k in scope["para"]]
                chunks = []
                for a in arts:
                    ps = a.paras
                    for i, (s, t) in enumerate(ps):
                        if all(k in norm(s) or k in norm(t) for k in pk):
                            if s:                    # whole numbered paragraph (all its lines)
                                chunks += [tt for ss, tt in ps if ss == s]
                            else:                    # un-numbered text: neighbouring lines of a line-broken sentence
                                chunks += [tt for _, tt in ps[max(0, i - 2):i + 4]]
                if not chunks:                       # keywords split across printed lines
                    for a in arts:
                        joined = norm(" ".join(t for _, t in a.paras))
                        if all(k in joined for k in pk):
                            chunks.append(joined)
                if chunks:
                    return norm(" \n".join(dict.fromkeys(chunks)))
            return norm(" \n".join(a.title + " \n" + a.text for a in arts))
        fb = scope.get("fallback", "part")
        if fb == "none":
            return ""
        if fb == "part" and part:
            return sec.part_text(part)
    elif part:
        return sec.part_text(part)
    return sec.full_text()


def _phrase_re(p: str) -> re.Pattern:
    if p.startswith("re:"):
        return re.compile(p[3:], re.I)
    n = norm(p)
    q = re.escape(n).replace(r"\ ", r"\s*")
    if n[-1:].isalpha():
        q += r"(?:e?s)?"             # singular phrase also matches the plural ("barrier" ~ "barriers")
    return re.compile(r"(?<![a-z0-9])" + q + r"(?![a-z0-9])")


def require_any(text: str, phrases: list[str]) -> bool:
    return any(_phrase_re(p).search(text) for p in phrases)


def require_all(text: str, phrases: list[str]) -> bool:
    return all(_phrase_re(p).search(text) for p in phrases)


NEG_AFTER = re.compile(r"^\s*(?:\([^)]{0,30}\)\s*)?(?:,\s*)?(?:are|is|must|shall|will)\s+not\s+(?:be\s+)?(?:permitted|allowed|acceptable|used|provided|installed|furnished|authorized|approved)\b"
                       r"|^\s*(?:\([^)]{0,30}\)\s*)?(?:are|is)\s+(?:prohibited|unacceptable|not\s+acceptable)\b")
NEG_BEFORE = re.compile(r"(?:\bdo\s+not\s+(?:use|provide|install|furnish)(?:\s+(?:any|an?|the))?|\bno"
                        r"|\bnot\s+required\s+to\s+(?:prepare|provide|submit|furnish)(?:\s+(?:any|an?|the))?)\s+$")
# A prohibition written as a list ("metal-clad cable, armored cable, ... and surface nonmetallic
# raceway are not permitted") negates every item of the list, not only the last one
# The list may use parentheses or put "and" before the commas ("metal-clad (type mc) and armored (type ac)
# cables are not permitted", "type mc and type ac cable, ent, lfnc and surface nonmetallic raceway are not
# permitted"), so the rule reads to the end of the sentence and accepts the negation when no positive requirement
# verb comes before it
NEG_LIST_VERB = re.compile(r"\b(?:are|is)\s+(?:not\s+(?:be\s+)?(?:permitted|allowed|acceptable|used|provided|installed|"
                           r"furnished|authorized|approved)|prohibited|unacceptable)\b")
POSITIVE_VERB = re.compile(r"\b(?:provide|provided|use|used|install|installed|furnish|furnished|shall|must|may|require|"
                           r"required|permitted|allowed|acceptable)\b")
# a table row or parameter resolved as not applicable ("overload capacity (prime applications only) not applicable")
NEG_NA = re.compile(r"^\s*(?:\([^)]{0,60}\)\s*)*[:,|\-]?\s*(?:not\s+applicable|n/a)\b")


def _negated_list(tail: str) -> bool:
    sentence = re.split(r"[.;:](?=\s|$)", tail, maxsplit=1)[0]
    m = NEG_LIST_VERB.search(sentence)
    return bool(m) and not POSITIVE_VERB.search(sentence[:m.start()])


def forbid_any(text: str, phrases: list[str]) -> bool:
    """True when no phrase occurs as a positive requirement. A hit inside a negated statement ("aluminum conductors are
    not permitted", "do not use biodiesel") states the governing prohibition and is not the forbidden choice."""
    for p in phrases:
        for m in _phrase_re(p).finditer(text):
            if NEG_AFTER.search(text[m.end():m.end() + 60]) or NEG_BEFORE.search(text[max(0, m.start() - 40):m.start()]):
                continue
            tail = text[m.end():m.end() + 240]
            if _negated_list(tail) or NEG_NA.search(tail):
                continue
            return False
    return True


def number_check(text: str, near: list[str], dim: str, cmp: str, value: float, tol: float = 0.0,
                 window: int = 160, mode: str = "any", before: int = 60) -> tuple[bool, list[float]]:
    """Quantities of dimension `dim` within `window` chars after (or `before` chars before) any `near` phrase.
    `before` lets a table-row check read only its own row."""
    found = []
    LEN = {"in": 1.0, "ft": 12.0}       # lengths inter-convert (instruction: values compared after unit conversion)
    for p in near:
        for m in _phrase_re(p).finditer(text):
            lo, hi = max(0, m.start() - before), min(len(text), m.end() + window)
            for q in quantities(text[lo:hi]):
                if q.dim == dim:
                    found.append(q.value)
                elif dim in LEN and q.dim in LEN:
                    found.append(q.value * LEN[q.dim] / LEN[dim])
    if not found:
        return False, []
    def ok(v):
        if cmp == "eq":
            return abs(v - value) <= max(tol, 1e-9) * (abs(value) if tol < 1 else 1)
        if cmp == "ge":
            return v >= value * (1 - tol)
        if cmp == "le":
            return v <= value * (1 + tol)
        if cmp == "between":
            return value[0] <= v <= value[1]
        return False
    good = [v for v in found if ok(v)]
    return (bool(good) if mode == "any" else len(good) == len(found)), found
