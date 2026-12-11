from rapidfuzz import fuzz, process

from .data_kereta import ALIAS_MAP

DEFAULT_THRESHOLD = 85
MIN_LENGTH = 5
MAX_WINDOW = 4
ATTACHED_PREFIXES = ("dari", "ke", "di")

COMMON_WORDS = set("""
saya mau tolong pesan pesankan beli booking carikan tanya tanyakan jelaskan sekalian juga
dari ke di naik turun transit transitnya transfer jalan kaki kakinya kembali sampai baru
tiket kereta bandara stasiun rute tarif tarifnya harga lama berapa menit perjalanan perjalanannya
jam pagi siang sore malam setengah paling dekat cepat lebih setelah itu sebelum berangkat keberangkatan
dan lalu terus atau kalau yang untuk apa mana harus tidak ada bawa koper besar orang
bayar pakai qris mrt lrt krl jabodebek kawasan arah
nol satu dua tiga empat lima enam tujuh delapan sembilan sepuluh sebelas belas puluh
""".split())

_COMPARE_MAP = {}
for _alias in ALIAS_MAP:
    if _alias.startswith("stasiun "):
        continue
    _compact = _alias.replace(" ", "")
    if len(_compact) >= MIN_LENGTH:
        _COMPARE_MAP.setdefault(_compact, _alias)
_CANDIDATES = list(_COMPARE_MAP)


def _exact_match(words, i):
    for n in range(min(MAX_WINDOW + 1, len(words) - i), 0, -1):
        if " ".join(words[i:i + n]) in ALIAS_MAP:
            return n
    return 0


def _candidate(words, i, threshold):
    best = None
    for n in range(1, min(MAX_WINDOW, len(words) - i) + 1):
        window = words[i:i + n]
        if any(k in COMMON_WORDS for k in window):
            break
        compact = "".join(window)
        variants = [("", compact)]
        for prefix in ATTACHED_PREFIXES:
            if compact.startswith(prefix) and len(compact) - len(prefix) >= MIN_LENGTH:
                variants.append((prefix, compact[len(prefix):]))
        for prefix, chunk in variants:
            result = process.extractOne(chunk, _CANDIDATES, scorer=fuzz.ratio, score_cutoff=threshold)
            if result and (best is None or result[1] > best["skor"]):
                best = {"n": n, "awalan": prefix, "alias": _COMPARE_MAP[result[0]],
                           "skor": round(result[1], 1), "asli": " ".join(window)}
    return best


def correct_stations(text, threshold=DEFAULT_THRESHOLD):
    words = text.split()
    if threshold is None:
        return " ".join(words), []
    output, corrections, i = [], [], 0
    while i < len(words):
        n = _exact_match(words, i)
        if n:
            output.extend(words[i:i + n])
            i += n
            continue
        k = _candidate(words, i, threshold)
        if k is None:
            output.append(words[i])
            i += 1
            continue
        replacement = f"{k['awalan']} {k['alias']}".strip()
        output.extend(replacement.split())
        corrections.append({"asli": k["asli"], "jadi": replacement, "skor": k["skor"]})
        i += k["n"]
    return " ".join(output), corrections


if __name__ == "__main__":
    import sys
    examples = sys.argv[1:] or [
        "pesan dua tiket kereta bandara dari bnict ke sukarno hata jam setengah lima sore",
        "saya mau pesan dua tiket kereta bandara dari bni city kesukarno hatta jam setengah lima sore",
        "mau ke stasiun magarae naik krl tarifnya berapa",
        "dari duku atas mau ke blok m naik mrt",
    ]
    for t in examples:
        result, k = correct_stations(t)
        print(f"{t}\n -> {result}\n    {k}\n")
