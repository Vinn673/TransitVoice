import argparse

from .data_kereta import NETWORK, display_name

SERVICE_TERMS = ["Kereta Bandara", "KA Bandara", "KRL", "MRT", "LRT Jabodebek", "QRIS", "Dukuh Atas"]
SPECIAL_SPELLING = {"soekarno hatta": "Soekarno-Hatta"}
TRANSIT = {"manggarai", "tanah abang", "duri", "jatinegara", "kampung bandan", "jakarta kota", "citayam"}


def _lines(*code):
    return [j for j in NETWORK["jalur"] if j["kode"] in code]


def _name(s):
    if s["nama"] in SPECIAL_SPELLING:
        return SPECIAL_SPELLING[s["nama"]]
    if any(c.isdigit() for c in s["nama_peta"]):
        return s["nama_peta"]
    return display_name(s["nama"])


def _stations(line, only=None):
    for j in line:
        all_stations = j["stasiun"] + [s for c in j.get("cabang", []) for s in c["stasiun"]]
        for s in all_stations:
            if s["berhenti"] and (only is None or only(j, s)):
                yield _name(s)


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
        list(_stations(_lines("A"))) + SERVICE_TERMS,
    ]


def estimate_tokens(text):
    return round(len(text) / 3)


def build_prompt(max_tokens=210):
    ordered, seen = [], set()
    for group in reversed(groups()):
        for n in group:
            if n.lower() not in seen:
                seen.add(n.lower())
                ordered.append(n)
    ordered.reverse()
    while ordered and estimate_tokens(", ".join(ordered)) > max_tokens:
        ordered.pop(0)
    return ", ".join(ordered) + "."


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-tokens", type=int, default=210)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    p = build_prompt(a.max_tokens)
    print(p)
    print(f"\n{len(p.split(', '))} nama, {len(p)} karakter, perkiraan {estimate_tokens(p)} token "
          f"(batas Whisper sekitar 223; cek angka pasti dengan tokenizer model).")
    if a.save:
        from .data_kereta import FOLDER
        (FOLDER / "05_daftar_stasiun.txt").write_text(p + "\n", encoding="utf-8")
        print("Tersimpan di 05_daftar_stasiun.txt")
