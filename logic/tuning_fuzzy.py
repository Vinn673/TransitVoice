import argparse
import csv
import json
import re
from datetime import datetime

from .data_kereta import FOLDER
from .fuzzy_stasiun import correct_stations
from .intent_slot import analyze

# belum pasti

TUNING_SENTENCES = {"K02", "K06", "K13", "K19", "K23"}
SLOT = ("asal", "tujuan", "jumlah", "jam")
THRESHOLDS_TO_TRY = [None, 60, 65, 70, 75, 80, 85, 90, 95]
FIXED_NOW = datetime(2026, 12, 4, 12, 0)

def load_gold():
    data = json.loads((FOLDER / "04_gold_label.json").read_text(encoding="utf-8"))
    return {x["id"]: x["frames"] for x in data["label"]}


def compare(predicted, gold):
    intent_correct = slot_correct = 0
    for i, g in enumerate(gold):
        p = predicted[i] if i < len(predicted) else None
        if p is None:
            continue
        intent_correct += p["intent"] == g["intent"]
        slot_correct += sum(p["slot"].get(s) == g[s] for s in SLOT)
    return intent_correct, len(gold), slot_correct, len(gold) * len(SLOT)


def evaluate(pairs, threshold, gold=None):
    gold = gold or load_gold()
    intent_hits = intent_total = slot_hits = slot_total = n_corrections = 0
    wrong = []
    for sid, text in pairs:
        nlu = analyze(text, threshold=threshold, now=FIXED_NOW)
        a, b, c, d = compare(nlu["frames"], gold[sid])
        intent_hits, intent_total, slot_hits, slot_total = intent_hits + a, intent_total + b, slot_hits + c, slot_total + d
        n_corrections += len(nlu["koreksi"])
        if a < b or c < d:
            wrong.append((sid, text, nlu["teks_normal"], [f["slot"] for f in nlu["frames"]]))
    return {"ambang": threshold, "intent_acc": intent_hits / intent_total if intent_total else 0, "slot_acc": slot_hits / slot_total if slot_total else 0,
            "n": len(pairs), "koreksi": n_corrections, "salah": wrong}


def sentence_id(row):
    if row.get("sentence_id"):
        return row["sentence_id"].upper()
    m = re.search(r"_k(\d\d)_", (row.get("file") or "").lower() + "_")
    return f"K{m.group(1)}" if m else None


def read_transcripts(path):
    text_columns = ("transkrip", "transcript", "hipotesis", "hyp", "text")
    pairs, rejected = [], []
    with open(path, encoding="utf-8") as f:
        for b in csv.DictReader(f):
            sid = sentence_id(b)
            text = next((b[k] for k in text_columns if b.get(k)), None)
            if not sid or text is None:
                continue
            (pairs if sid in TUNING_SENTENCES else rejected).append((sid, text))
    return pairs, rejected


def check_clean():
    sentences = json.loads((FOLDER / "03_kalimat.json").read_text(encoding="utf-8"))["kalimat"]
    tuning = [k for k in sentences if k["id"] in TUNING_SENTENCES]
    print("Cek teks bersih (5 kalimat tuning):")
    for a in THRESHOLDS_TO_TRY[1:]:
        changes = [(k["id"], c) for k in tuning for c in correct_stations(k["teks"], a)[1]]
        print(f"  ambang {a}: {len(changes)} koreksi yang tidak perlu {changes if changes else ''}")
    result = evaluate([(k["id"], k["teks"]) for k in tuning], threshold=None)
    print(f"  Intent/slot pada teks bersih: intent {result['intent_acc']:.0%}, slot {result['slot_acc']:.0%}")
    for s in result["salah"]:
        print("   beda dengan gold:", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcripts", help="CSV transkrip ASR rekaman kalimat tuning")
    ap.add_argument("--check-clean", action="store_true")
    ap.add_argument("--detail", action="store_true", help="tampilkan kalimat yang masih salah")
    a = ap.parse_args()

    if a.check_clean or not a.transcripts:
        check_clean()
        if not a.transcripts:
            print("\nBelum ada transkrip ASR. Minta CSV transkrip rekaman K02, K06, K13, K19, K23 "
                  "(semua speaker) ke Orang 1 atau Orang 4, lalu jalankan:\n"
                  "  python -m logic.tuning_fuzzy --transcripts <file.csv>")
            return

    pairs, rejected = read_transcripts(a.transcripts)
    if rejected:
        print(f"[!] {len(rejected)} baris bukan kalimat tuning DIABAIKAN supaya tidak mencontek data uji.")
    if not pairs:
        raise SystemExit("Tidak ada transkrip kalimat tuning di file itu.")
    print(f"\n{len(pairs)} transkrip kalimat tuning\n")
    print(f"{'ambang':>8} {'intent acc':>11} {'slot acc':>9} {'koreksi':>8}")
    result = [evaluate(pairs, x) for x in THRESHOLDS_TO_TRY]
    for h in result:
        print(f"{str(h['ambang'] or 'mati'):>8} {h['intent_acc']:>11.1%} {h['slot_acc']:>9.1%} {h['koreksi']:>8}")
    best = max((h for h in result if h["ambang"]), key=lambda h: (h["slot_acc"], h["ambang"]))
    print(f"\nAmbang terpilih: {best['ambang']} (slot acc {best['slot_acc']:.1%}). "
          f"Tulis angka ini ke DEFAULT_THRESHOLD di fuzzy_stasiun.py dan laporkan tabel di atas di Bab 4.")
    if a.detail:
        for s in best["salah"]:
            print("  salah:", s)


if __name__ == "__main__":
    main()
