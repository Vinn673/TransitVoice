"""Tuning ambang fuzzy matching dan penghitung intent/slot accuracy.

ATURAN PROYEK: ambang hanya boleh diatur dengan 5 kalimat tuning (K02, K06, K13, K19, K23).
Skrip ini menolak transkrip dari kalimat lain.

Masukan: CSV transkrip ASR untuk rekaman kalimat tuning. Format poc_hasil.csv Orang 1
bisa langsung dipakai. Kolom yang dikenali:
    id kalimat : sentence_id, atau diambil dari nama file (spk01_k02_normal -> K02)
    transkrip  : transkrip / transcript / hipotesis / hyp / text

Pemakaian:
    python tuning_fuzzy.py --transkrip poc_hasil.csv
    python tuning_fuzzy.py --cek-bersih          # hanya cek: teks benar tidak boleh ikut dikoreksi

Fungsi evaluasi bisa dipakai Orang 4 untuk eksperimen:
    from tuning_fuzzy import evaluasi, muat_gold
    hasil = evaluasi([(id_kalimat, transkrip), ...], ambang=80)
"""
import argparse
import csv
import json
import re
from datetime import datetime

from data_kereta import FOLDER
from fuzzy_stasiun import koreksi_stasiun
from intent_slot import analisis

KALIMAT_TUNING = {"K02", "K06", "K13", "K19", "K23"}
SLOT = ("asal", "tujuan", "jumlah", "jam")
AMBANG_DICOBA = [None, 60, 65, 70, 75, 80, 85, 90, 95]
# Waktu tetap supaya hasil bisa diulang (hanya memengaruhi jawaban, bukan intent/slot).
WAKTU_TETAP = datetime(2026, 12, 4, 12, 0)


def muat_gold():
    data = json.loads((FOLDER / "04_gold_label.json").read_text(encoding="utf-8"))
    return {x["id"]: x["frames"] for x in data["label"]}


def bandingkan(prediksi, gold):
    """Bandingkan frame prediksi dengan frame gold (dipasangkan menurut urutan)."""
    intent_benar = slot_benar = 0
    for i, g in enumerate(gold):
        p = prediksi[i] if i < len(prediksi) else None
        if p is None:
            continue
        intent_benar += p["intent"] == g["intent"]
        slot_benar += sum(p["slot"].get(s) == g[s] for s in SLOT)
    return intent_benar, len(gold), slot_benar, len(gold) * len(SLOT)


def evaluasi(pasangan, ambang, gold=None):
    """pasangan = [(id_kalimat, transkrip)] -> ringkasan intent dan slot accuracy."""
    gold = gold or muat_gold()
    ib = it = sb = stot = n_koreksi = 0
    salah = []
    for kid, teks in pasangan:
        nlu = analisis(teks, ambang=ambang, sekarang=WAKTU_TETAP)
        a, b, c, d = bandingkan(nlu["frames"], gold[kid])
        ib, it, sb, stot = ib + a, it + b, sb + c, stot + d
        n_koreksi += len(nlu["koreksi"])
        if a < b or c < d:
            salah.append((kid, teks, nlu["teks_normal"], [f["slot"] for f in nlu["frames"]]))
    return {"ambang": ambang, "intent_acc": ib / it if it else 0, "slot_acc": sb / stot if stot else 0,
            "n": len(pasangan), "koreksi": n_koreksi, "salah": salah}


def id_kalimat(baris):
    if baris.get("sentence_id"):
        return baris["sentence_id"].upper()
    m = re.search(r"_k(\d\d)_", (baris.get("file") or "").lower() + "_")
    return f"K{m.group(1)}" if m else None


def baca_transkrip(path):
    kolom_teks = ("transkrip", "transcript", "hipotesis", "hyp", "text")
    pasangan, ditolak = [], []
    with open(path, encoding="utf-8") as f:
        for b in csv.DictReader(f):
            kid = id_kalimat(b)
            teks = next((b[k] for k in kolom_teks if b.get(k)), None)
            if not kid or teks is None:
                continue
            (pasangan if kid in KALIMAT_TUNING else ditolak).append((kid, teks))
    return pasangan, ditolak


def cek_bersih():
    """Teks referensi kalimat tuning tidak boleh berubah oleh fuzzy matching di ambang mana pun."""
    kalimat = json.loads((FOLDER / "03_kalimat.json").read_text(encoding="utf-8"))["kalimat"]
    tuning = [k for k in kalimat if k["id"] in KALIMAT_TUNING]
    print("Cek teks bersih (5 kalimat tuning):")
    for a in AMBANG_DICOBA[1:]:
        ubah = [(k["id"], c) for k in tuning for c in koreksi_stasiun(k["teks"], a)[1]]
        print(f"  ambang {a}: {len(ubah)} koreksi yang tidak perlu {ubah if ubah else ''}")
    hasil = evaluasi([(k["id"], k["teks"]) for k in tuning], ambang=None)
    print(f"  Intent/slot pada teks bersih: intent {hasil['intent_acc']:.0%}, slot {hasil['slot_acc']:.0%}")
    for s in hasil["salah"]:
        print("   beda dengan gold:", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transkrip", help="CSV transkrip ASR rekaman kalimat tuning")
    ap.add_argument("--cek-bersih", action="store_true")
    ap.add_argument("--detail", action="store_true", help="tampilkan kalimat yang masih salah")
    a = ap.parse_args()

    if a.cek_bersih or not a.transkrip:
        cek_bersih()
        if not a.transkrip:
            print("\nBelum ada transkrip ASR. Minta CSV transkrip rekaman K02, K06, K13, K19, K23 "
                  "(semua speaker) ke Orang 1 atau Orang 4, lalu jalankan:\n"
                  "  python tuning_fuzzy.py --transkrip <file.csv>")
            return

    pasangan, ditolak = baca_transkrip(a.transkrip)
    if ditolak:
        print(f"[!] {len(ditolak)} baris bukan kalimat tuning DIABAIKAN supaya tidak mencontek data uji.")
    if not pasangan:
        raise SystemExit("Tidak ada transkrip kalimat tuning di file itu.")
    print(f"\n{len(pasangan)} transkrip kalimat tuning\n")
    print(f"{'ambang':>8} {'intent acc':>11} {'slot acc':>9} {'koreksi':>8}")
    hasil = [evaluasi(pasangan, x) for x in AMBANG_DICOBA]
    for h in hasil:
        print(f"{str(h['ambang'] or 'mati'):>8} {h['intent_acc']:>11.1%} {h['slot_acc']:>9.1%} {h['koreksi']:>8}")
    # Pilih slot accuracy tertinggi; jika seri, pilih ambang lebih tinggi (lebih sedikit koreksi keliru).
    terbaik = max((h for h in hasil if h["ambang"]), key=lambda h: (h["slot_acc"], h["ambang"]))
    print(f"\nAmbang terpilih: {terbaik['ambang']} (slot acc {terbaik['slot_acc']:.1%}). "
          f"Tulis angka ini ke AMBANG_DEFAULT di fuzzy_stasiun.py dan laporkan tabel di atas di Bab 4.")
    if a.detail:
        for s in terbaik["salah"]:
            print("  salah:", s)


if __name__ == "__main__":
    main()
