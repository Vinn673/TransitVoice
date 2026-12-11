import json
import sys
from datetime import datetime

from ..data_kereta import FOLDER, GRAPH, ALIAS_MAP, KB, count_stations
from ..intent_slot import ANSWER_MAX, NORMALIZER_SOURCE, SLOT_KEYS, process_query, respond

SENTENCES = json.loads((FOLDER / "03_kalimat.json").read_text(encoding="utf-8"))["kalimat"]
GOLD = {x["id"]: x for x in json.loads((FOLDER / "04_gold_label.json").read_text(encoding="utf-8"))["label"]}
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
    intent_hits = intent_total = slot_hits = slot_total = 0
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
        q = process_query(k["teks"])
        for i, g in enumerate(GOLD[k["id"]]["frames"]):
            p = q["frames"][i] if i < len(q["frames"]) else {}
            intent_hits += p.get("intent") == g["intent"]
            slot_hits += sum(p.get(s) == g[s] for s in SLOT_KEYS)
            intent_total, slot_total = intent_total + 1, slot_total + len(SLOT_KEYS)
        beda_gold = [x for x in ("intents", "slots", "frames") if q[x] != GOLD[k["id"]][x]]
        if beda_gold:
            print(f"   beda dengan gold: {beda_gold}")
        if (any(f["intent"] is None for f in h["nlu"]["frames"]) or not h["results"]
                or "Maaf" in h["answer"] or len(h["answer"]) > ANSWER_MAX or beda_gold):
            problems.append(k["id"])
    if not show_json and intent_total:
        print(f"\nAkurasi terhadap gold (teks bersih): intent {intent_hits}/{intent_total} "
              f"({intent_hits / intent_total:.0%}), slot {slot_hits}/{slot_total} ({slot_hits / slot_total:.0%})")
    if not show_json:
        print(f"Ringkasan: {len(problems)} kalimat bermasalah {problems}")


if __name__ == "__main__":
    main()
