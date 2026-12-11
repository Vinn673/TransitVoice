import argparse

from .data_kereta import ALIAS_MAP, KB, NETWORK, display_name

SPECIAL_SPELLING = {"soekarno hatta": "Soekarno-Hatta"}
TRANSIT = {"manggarai", "tanah abang", "duri", "jatinegara", "kampung bandan", "jakarta kota", "citayam"}
# sama dengan MAX_CHARS di asr/build_prompt.py: di sana nama digabung spasi, 500 karakter kira-kira 190 token Whisper
MAX_CHARS = 500
STATIONS = {s["nama"]: s for j in NETWORK["jalur"]
            for s in j["stasiun"] + [x for c in j.get("cabang", []) for x in c["stasiun"]]}


def _lines(*code):
    return [j for j in NETWORK["jalur"] if j["kode"] in code]


def _name(nama):
    if nama in SPECIAL_SPELLING:
        return SPECIAL_SPELLING[nama]
    s = STATIONS.get(nama)
    if s and any(c.isdigit() for c in s["nama_peta"]):
        return s["nama_peta"]
    return display_name(nama)


def _stations(line, only=None):
    for j in line:
        all_stations = j["stasiun"] + [s for c in j.get("cabang", []) for s in c["stasiun"]]
        for s in all_stations:
            if s["berhenti"] and (only is None or only(j, s)):
                yield _name(s["nama"])


def _route_stations():
    # stasiun yang punya rute di kiosk (01_knowledge_base.json) selalu masuk daftar
    names = [KB["hub"]["nama"]]
    for r in KB["rute"]:
        steps = [l.get(k) for l in r["langkah"] for k in ("naik", "turun")]
        for n in [r["asal"], r["tujuan"], *r["transit"], *steps]:
            n = ALIAS_MAP.get(n, n)
            if n in STATIONS and n not in names:
                names.append(n)
    return [_name(n) for n in names]


def groups():
    krl_lines = _lines("B", "C", "R", "T", "TP")

    def is_end_or_transfer(j, s):
        stopping = [x for x in j["stasiun"] if x["berhenti"]]
        branch = [x for c in j.get("cabang", []) for x in c["stasiun"]]
        return s in (stopping[0], stopping[-1]) or (branch and s is branch[-1]) or s["nama"] in TRANSIT

    return [
        list(_stations(_lines("C"))),
        list(_stations(krl_lines, is_end_or_transfer)),
        list(_stations(_lines("BK", "CB"))) + list(_stations(_lines("M"))),
        _route_stations(),
        list(_stations(_lines("A"))),
    ]


def build_prompt(max_chars=MAX_CHARS):
    ordered, seen = [], set()
    for group in reversed(groups()):
        for n in group:
            if n.lower() not in seen:
                seen.add(n.lower())
                ordered.append(n)
    ordered.reverse()
    # Whisper memotong prompt dari depan, jadi nama paling depan (paling tidak penting) yang dibuang duluan
    while ordered and len(" ".join(ordered)) + 1 > max_chars:
        ordered.pop(0)
    return ", ".join(ordered) + "."


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    p = build_prompt(a.max_chars)
    print(p)
    print(f"\n{len(p.split(', '))} nama; sebagai prompt ASR (dipisah spasi) {len(p.replace(', ', ' '))} karakter, "
          f"batas {a.max_chars} sama dengan asr/build_prompt.py.")
    if a.save:
        from .data_kereta import FOLDER
        (FOLDER / "05_daftar_stasiun.txt").write_text(p + "\n", encoding="utf-8")
        print("Tersimpan di 05_daftar_stasiun.txt")
