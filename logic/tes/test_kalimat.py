import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_kereta import FOLDER, GRAPH, ALIAS_MAP, KB, count_stations
from intent_slot import NORMALIZER_SOURCE, respond

SENTENCES = json.loads((FOLDER / "03_kalimat.json").read_text(encoding="utf-8"))["kalimat"]
FIXED_NOW = datetime(2026, 12, 4, 12, 0)


def check_map():
    wrong, missing = 0, set()
    for r in KB["rute"]:
        for l in r["langkah"]:
            if l["moda"] not in GRAPH:
                continue
            board, alight = (ALIAS_MAP.get(l[k], l[k]) for k in ("naik", "turun"))
            for n in (board, alight):
                if n not in GRAPH[l["moda"]]:
                    missing.add(f"{l['moda']}:{n}")
            counted = count_stations(l["moda"], board, alight)
            ok = counted == l["jumlah_stasiun"]
            wrong += not ok
            print(f"{r['id']} {l['moda']:10} {board} -> {alight}: KB={l['jumlah_stasiun']} peta={counted} {'OK' if ok else 'BEDA'}")
    print(f"\nStasiun di rute yang tidak ada di peta: {sorted(missing) or 'tidak ada'}")
    print(f"Ringkasan: {wrong} langkah berbeda dengan peta")


def main():
    if "--map" in sys.argv:
        check_map()
        return
    show_json = "--json" in sys.argv
    selected = {a.upper() for a in sys.argv[1:] if not a.startswith("--")}
    print(f"normalizer: {NORMALIZER_SOURCE}")
    problems = []
    for k in SENTENCES:
        if selected and k["id"] not in selected:
            continue
        h = respond(k["teks"], now=FIXED_NOW)
        print(f"\n{k['id']} [{k['jenis']}, {k['split']}] {k['teks']}")
        if show_json:
            print(json.dumps(h, ensure_ascii=False, indent=2))
            continue
        for f in h["nlu"]["frames"]:
            print(f"   intent : {f['intent']}  slot: {f['slot']}  faq: {f['faq'] or '-'}")
        print(f"   jawab  : {h['answer']}")
        for r in h["results"]:
            print(f"   kartu  : {r['type']} | {r['kind']} | {r['from']} -> {r['to']} | "
                  f"{r.get('departure') or r.get('detail')} | {r.get('total') or r.get('fare')}")
        if (any(f["intent"] is None for f in h["nlu"]["frames"]) or not h["results"]
                or "Maaf" in h["answer"]):
            problems.append(k["id"])
    if not show_json:
        print(f"\nRingkasan: {len(problems)} kalimat bermasalah {problems}")


if __name__ == "__main__":
    main()
