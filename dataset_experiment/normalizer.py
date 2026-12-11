import re

BASE_WORDS = [
    "nol", "satu", "dua", "tiga", "empat", "lima",
    "enam", "tujuh", "delapan", "sembilan", "sepuluh", "sebelas",
]

KNOWN_ACRONYMS = ("bni", "mrt", "lrt", "krl", "qris", "hi")
DOTTED_ACRONYM_RE = re.compile(r"\b([a-z](?:\.[a-z])+\.?)(?!\w)")
TIME_RE = re.compile(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b")
SPACED_ACRONYM_PATTERNS = [
    (re.compile(r"\b" + r"\s+".join(list(acr)) + r"\b"), acr)
    for acr in KNOWN_ACRONYMS
]


def number_to_words(n: int) -> str:
    if n < 0 or n >= 1_000_000:
        return str(n)
    if n < 12:
        return BASE_WORDS[n]
    if n < 20:
        return f"{BASE_WORDS[n - 10]} belas"
    if n < 100:
        tens, rem = divmod(n, 10)
        return f"{BASE_WORDS[tens]} puluh" + (f" {number_to_words(rem)}" if rem else "")
    if n < 200:
        rem = n - 100
        return "seratus" + (f" {number_to_words(rem)}" if rem else "")
    if n < 1000:
        hundreds, rem = divmod(n, 100)
        return f"{BASE_WORDS[hundreds]} ratus" + (f" {number_to_words(rem)}" if rem else "")
    if n < 2000:
        rem = n - 1000
        return "seribu" + (f" {number_to_words(rem)}" if rem else "")
    thousands, rem = divmod(n, 1000)
    return f"{number_to_words(thousands)} ribu" + (f" {number_to_words(rem)}" if rem else "")


def _replace_time(match: re.Match) -> str:
    hour = int(match.group(1))
    minute = int(match.group(2))
    if minute == 0:
        h12 = hour % 12 or 12
        return number_to_words(h12)
    if minute == 30:
        next_hour = (hour % 12) + 1
        return f"setengah {number_to_words(next_hour)}"
    h12 = hour % 12 or 12
    return f"{number_to_words(h12)} {number_to_words(minute)}"


def normalize_text(text: str) -> str:
    if not text:
        return ""

    s = text.lower().strip()
    s = DOTTED_ACRONYM_RE.sub(lambda m: m.group(1).replace(".", ""), s)
    s = TIME_RE.sub(_replace_time, s)
    s = re.sub(r"[-/]", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\b\d+\b", lambda m: number_to_words(int(m.group(0))), s)

    for pattern, acronym in SPACED_ACRONYM_PATTERNS:
        s = pattern.sub(acronym, s)

    return re.sub(r"\s+", " ", s).strip()