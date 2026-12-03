"""Finding private details in text, all on this computer (prompt masking, spec section 6).

Layer A, patterns and validators: numbers that carry their own check (IBAN mod-97, card Luhn) are
only reported when the check passes, so an order number is not hidden. Layer C, the always-hide
list: exact, case-insensitive words the organisation always hides. Layer B, names, companies and
places from context, comes from an entity model passed as ``entities`` (see ``entities.py``).
Health details come from a term list here; the meaning-based local-model check (layer D) passes
its finds in as extra health words.
"""

import math
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

# Earlier tiers win where two finds overlap (spec section 6): secrets and passwords > card, IBAN,
# ID > email, phone, URL > always-hide list > entity model. Inside a tier the longer span wins,
# and on a tie the finder listed first.
TIER = {
    "SECRET": 0,
    "PASSWORD": 0,
    "CARD": 1,
    "IBAN": 1,
    "BANK_ACCOUNT": 1,
    "ID_NUMBER": 1,
    "EMAIL": 2,
    "PHONE": 2,
    "URL": 2,
    "IP_ADDRESS": 2,
    "DATE_OF_BIRTH": 2,
    "ADDRESS": 2,
    "TERM": 3,
    "PERSON": 4,
    "COMPANY": 4,
    "PLACE": 4,
    "HEALTH": 4,
    "AGE": 5,
}
# Every placeholder category, in the order Settings lists them. AGE is generalised, not replaced.
CATEGORIES = tuple(c for c in TIER if c != "AGE")
# Found by the entity model (layer B).
ENTITY_CATEGORIES = ("PERSON", "COMPANY", "PLACE")

# An entity model: text -> (start, end, category) with category in ENTITY_CATEGORIES.
EntityFinder = Callable[[str], Iterable[tuple[int, int, str]]]


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    category: str
    order: int


# --------------------------------------------------------------------------- secrets
_SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"\bsk-(?:proj-|ant-(?:api\d\d-)?)?[A-Za-z0-9_-]{20,}"),  # OpenAI, Anthropic
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),  # GitHub
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),  # AWS access key
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),  # Google API key
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),  # Slack
    re.compile(r"\bpplx-[A-Za-z0-9]{20,}\b"),  # Perplexity
]
_RANDOM_WORD = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9_\-])")


def _entropy(word: str) -> float:
    counts = {c: word.count(c) for c in set(word)}
    return -sum(n / len(word) * math.log2(n / len(word)) for n in counts.values())


def _looks_random(word: str) -> bool:
    """A long string of mixed case and digits with high entropy: an unknown key or token. Code
    names (send_email, UPPER_CASE_NAMES) and hex hashes are not this."""
    has = (
        any(c.islower() for c in word),
        any(c.isupper() for c in word),
        any(c.isdigit() for c in word),
    )
    return all(has) and _entropy(word) > 4.0


def _secrets(text: str) -> Iterator[tuple[int, int, str]]:
    for pattern in _SECRET_PATTERNS:
        for m in pattern.finditer(text):
            yield m.start(), m.end(), "SECRET"
    for m in _RANDOM_WORD.finditer(text):
        if _looks_random(m.group()):
            yield m.start(), m.end(), "SECRET"


_PASSWORD = re.compile(
    r"(?i)\b(?:password|passwd|pwd|passcode|passphrase|pin)\b\s*(?:is|=|:)\s*([\"']?)(?P<v>[^\s\"']{3,})\1"
)


def _passwords(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _PASSWORD.finditer(text):
        yield m.start("v"), m.end("v"), "PASSWORD"


# --------------------------------------------------------------------- numbers with checks
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")


def _iban_ok(value: str) -> bool:
    s = value.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(c, 36)) for c in moved)
    return int(digits) % 97 == 1


_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")


def _luhn_ok(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


_IDS = [
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # US social security number
    re.compile(r"\b[A-Z]{6}\d{2}[A-EHLMPR-T]\d{2}[A-Z]\d{3}[A-Z]\b"),  # Italian codice fiscale
    re.compile(r"\b\d{5}-\d{7}-\d\b"),  # Pakistani CNIC
    re.compile(
        r"(?i)\b(?:passport|licen[cs]e)(?:\s+(?:no\.?|number))?\s*[:#]?\s*(?P<v>[A-Z0-9]{6,12})\b"
    ),
]


# Account numbers and SWIFT/BIC codes only next to the words that name them (spec section 5).
_BANK = [
    re.compile(
        r"(?i)\b(?:account|acct|a/c|conto|c/c)(?:\s+(?:no\.?|number|num|n\.?|#))?\s*[:#]?\s*"
        r"(?P<v>\d[\d -]{4,20}\d)\b"
    ),
    re.compile(
        r"\b(?:SWIFT|BIC)(?:\s+code)?\s*[:#]?\s*(?P<v>[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)\b"
    ),
]


def _checked(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _IBAN.finditer(text):
        if _iban_ok(m.group()):
            yield m.start(), m.end(), "IBAN"
    for pattern in _BANK:
        for m in pattern.finditer(text):
            yield m.start("v"), m.end("v"), "BANK_ACCOUNT"
    for pattern in _IDS:
        for m in pattern.finditer(text):
            if "v" in pattern.groupindex:
                if any(c.isdigit() for c in m.group("v")):
                    yield m.start("v"), m.end("v"), "ID_NUMBER"
            else:
                yield m.start(), m.end(), "ID_NUMBER"
    for m in _CARD.finditer(text):
        if _luhn_ok(m.group()):
            yield m.start(), m.end(), "CARD"


# ------------------------------------------------------------------------ contact details
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CRED_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@[^\s]+", re.I)
_PHONES = [
    re.compile(r"(?<![\w+])\+\d{1,3}(?:[ .-]?\(?\d{1,4}\)?){2,5}(?!\w)"),
    re.compile(r"(?<![\w+])\(?0\d{2,4}\)?[ .-]\d{3,4}[ .-]?\d{3,4}(?!\w)"),
]
_IPV4 = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
)
_DOB = re.compile(
    r"(?i)\b(?:born(?:\s+on)?|dob|date\s+of\s+birth|birthday)\b[:\s]*"
    r"(?P<v>\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})"
)


def _contacts(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _CRED_URL.finditer(text):
        yield m.start(), m.end(), "URL"
    for m in _EMAIL.finditer(text):
        yield m.start(), m.end(), "EMAIL"
    for pattern in _PHONES:
        for m in pattern.finditer(text):
            if 8 <= sum(c.isdigit() for c in m.group()) <= 15:
                yield m.start(), m.end(), "PHONE"
    for m in _IPV4.finditer(text):
        yield m.start(), m.end(), "IP_ADDRESS"
    for m in _DOB.finditer(text):
        yield m.start("v"), m.end("v"), "DATE_OF_BIRTH"
    for pattern in _ADDRESSES:
        for m in pattern.finditer(text):
            yield m.start(), m.end(), "ADDRESS"


# Street addresses: a house number with a street word, English or Italian. Cities need the
# entity model; countries are kept (spec section 10).
_WORD = r"[A-Z][A-Za-zÀ-ÿ'’.-]+"
_STREET_EN = r"(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Lane|Ln\.?|Boulevard|Blvd\.?|Drive|Dr\.?|Way|Square|Court|Ct\.?|Terrace|Close|Crescent)"
_STREET_IT = r"(?:Via|Viale|Piazza|Piazzale|Corso|Largo|Vicolo|Strada|Contrada|Lungomare)"
_ADDRESSES = [
    re.compile(rf"\b\d{{1,5}}[A-Za-z]?\s+(?:{_WORD}\s+){{1,3}}{_STREET_EN}(?!\w)"),
    re.compile(rf"\b{_STREET_IT}\s+(?:{_WORD}\s*){{1,4}},?\s*\d{{1,4}}[A-Za-z]?\b"),
    re.compile(rf"\b\d{{1,4}}[A-Za-z]?,?\s+{_STREET_IT}\s+{_WORD}(?:\s+{_WORD}){{0,3}}"),
]

# Health details from a term list (English and Italian). Meaning-based finds ("my treatment
# ends next month") need the optional local-model check.
_HEALTH_TERMS = (
    # English
    "diabetes", "diabetic", "cancer", "tumour", "tumor", "leukaemia", "leukemia", "chemotherapy",
    "radiotherapy", "hiv", "depression", "depressive disorder", "anxiety disorder",
    "panic disorder", "bipolar", "schizophrenia", "ptsd", "adhd", "autism", "dementia",
    "alzheimer's", "alzheimers", "parkinson's", "parkinsons", "epilepsy", "asthma",
    "hypertension", "heart attack", "heart failure", "hepatitis", "tuberculosis", "multiple sclerosis",
    "pregnant", "pregnancy", "miscarriage", "insulin", "metformin", "antidepressant",
    "antidepressants", "methadone", "dialysis", "chronic kidney disease", "eating disorder",
    "anorexia", "bulimia", "obsessive compulsive disorder", "ocd",
    # Italian
    "diabete", "diabetico", "diabetica", "cancro", "tumore", "leucemia", "chemioterapia",
    "radioterapia", "depressione", "disturbo d'ansia", "attacchi di panico", "bipolare",
    "schizofrenia", "demenza", "epilessia", "asma", "ipertensione", "infarto", "epatite",
    "tubercolosi", "sclerosi multipla", "incinta", "gravidanza", "aborto spontaneo", "insulina",
    "antidepressivo", "antidepressivi", "dialisi", "anoressia", "bulimia",
)  # fmt: skip
_HEALTH = re.compile(
    r"(?i)(?<![\w])(?:"
    + "|".join(sorted((re.escape(t) for t in _HEALTH_TERMS), key=len, reverse=True))
    + r")(?![\w])"
)


def _health(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _HEALTH.finditer(text):
        yield m.start(), m.end(), "HEALTH"


_AGE = re.compile(r"(?i)\b(?P<n>\d{1,3})\s*(?:-\s*)?(?:years?|yrs?)(?:\s*-\s*|\s+)old\b")


def _ages(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _AGE.finditer(text):
        yield m.start(), m.end(), "AGE"


def generalised_age(phrase: str) -> str:
    """ "34 years old" -> "in their 30s": the model keeps the meaning, not the number."""
    m = _AGE.search(phrase)
    n = int(m.group("n")) if m else 0
    return "under 10" if n < 10 else f"in their {n // 10 * 10}s"


FINDERS: list[Callable[[str], Iterator[tuple[int, int, str]]]] = [
    _secrets,
    _passwords,
    _checked,
    _contacts,
    _health,
    _ages,
]


def _word_list(terms: Iterable[str]) -> re.Pattern[str] | None:
    """Exact, case-insensitive, whole-word matches of the terms (longest first)."""
    clean = sorted({t.strip() for t in terms if t.strip()}, key=len, reverse=True)
    if not clean:
        return None
    return re.compile(r"(?i)(?<![\w])(?:" + "|".join(re.escape(t) for t in clean) + r")(?![\w])")


def _known_finder(
    pattern: re.Pattern[str], category: str
) -> Callable[[str], Iterator[tuple[int, int, str]]]:
    return lambda t: ((m.start(), m.end(), category) for m in pattern.finditer(t))


def find(
    text: str,
    *,
    hide: Iterable[str] = (),
    allow: Iterable[str] = (),
    off: Iterable[str] = (),
    entities: EntityFinder | None = None,
    health: Iterable[str] = (),
    known: dict[str, str] | None = None,
    keep: Iterable[str] = (),
) -> list[Span]:
    """Non-overlapping spans in text order. Overlaps resolve by tier, then length, then finder.

    ``hide``: words always hidden (the always-hide list, category TERM). ``allow``: words never
    hidden (a find whose text is one of them is dropped, e.g. a public company the question is
    about). ``off``: categories switched off in Settings. ``entities``: an entity model (layer B).
    ``health``: health details the local model found in this request (layer D).
    ``known``: values already found (value -> category); every copy of each is found too, so a
    value seen once is hidden wherever it appears. ``keep``: categories the never-hide list cannot
    drop (passwords and secrets, and what the organisation locked).
    """
    finders = list(FINDERS)
    if (hidden := _word_list(hide)) is not None:
        finders.append(lambda t: ((m.start(), m.end(), "TERM") for m in hidden.finditer(t)))
    if (healthy := _word_list(health)) is not None:
        finders.append(lambda t: ((m.start(), m.end(), "HEALTH") for m in healthy.finditer(t)))
    if entities is not None:
        finders.append(lambda t: ((s, e, c) for s, e, c in entities(t) if c in ENTITY_CATEGORIES))
    by_category: dict[str, list[str]] = {}
    for value, category in (known or {}).items():
        if category in TIER:
            by_category.setdefault(category, []).append(value)
    for category, values in by_category.items():
        if (pattern := _word_list(values)) is not None:
            finders.append(_known_finder(pattern, category))
    skip = set(off)
    kept_categories = set(keep)
    allowed = {a.strip().casefold() for a in allow if a.strip()}
    found = [
        Span(start, end, category, order)
        for order, finder in enumerate(finders)
        for start, end, category in finder(text)
        if end > start
        and category not in skip
        and (category in kept_categories or text[start:end].strip().casefold() not in allowed)
    ]
    found.sort(key=lambda s: (TIER[s.category], -(s.end - s.start), s.order, s.start))
    kept: list[Span] = []
    for span in found:
        if all(span.end <= k.start or span.start >= k.end for k in kept):
            kept.append(span)
    return sorted(kept, key=lambda s: s.start)
