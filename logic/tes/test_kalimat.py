"""Uji 25 kalimat (teks referensi) terhadap modul intent_slot.py dan knowledge base.

Ini cek kelengkapan data dan konsistensi aturan pada teks yang sudah benar, BUKAN evaluasi
akurasi. Evaluasi sebenarnya memakai transkrip ASR (lihat tuning_fuzzy.py dan skrip Orang 4).

Pemakaian:
    python tes/test_kalimat.py            # uji semua kalimat
    python tes/test_kalimat.py K12 K21    # kalimat tertentu
    python tes/test_kalimat.py --json K01 # tampilkan keluaran lengkap untuk kiosk
    python tes/test_kalimat.py --cek      # cocokkan jumlah stasiun semua rute dengan peta
"""
import json
import sys
from datetime import datetime
from pathlib import Path

# File ini ada di logic/tes/, modul logic ada satu folder di atasnya.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_kereta import FOLDER, GRAF, KAMUS, KB, jumlah_stasiun
from intent_slot import SUMBER_NORMALIZER, jawab

KALIMAT = json.loads((FOLDER / "03_kalimat.json").read_text(encoding="utf-8"))["kalimat"]
WAKTU_TETAP = datetime(2026, 12, 4, 12, 0)   # supaya jawaban "kereta terdekat" bisa diulang


def cek_peta():
    """Cocokkan jumlah_stasiun setiap langkah rute di knowledge base dengan 02_jaringan_kereta.json."""
    salah, tidak_ada = 0, set()
    for r in KB["rute"]:
        for l in r["langkah"]:
            if l["moda"] not in GRAF:
                continue
            naik, turun = (KAMUS.get(l[k], l[k]) for k in ("naik", "turun"))
            for n in (naik, turun):
                if n not in GRAF[l["moda"]]:
                    tidak_ada.add(f"{l['moda']}:{n}")
            hitung = jumlah_stasiun(l["moda"], naik, turun)
            ok = hitung == l["jumlah_stasiun"]
            salah += not ok
            print(f"{r['id']} {l['moda']:10} {naik} -> {turun}: KB={l['jumlah_stasiun']} peta={hitung} {'OK' if ok else 'BEDA'}")
    print(f"\nStasiun di rute yang tidak ada di peta: {sorted(tidak_ada) or 'tidak ada'}")
    print(f"Ringkasan: {salah} langkah berbeda dengan peta")


def main():
    if "--cek" in sys.argv:
        cek_peta()
        return
    tampil_json = "--json" in sys.argv
    pilih = {a.upper() for a in sys.argv[1:] if not a.startswith("--")}
    print(f"normalizer: {SUMBER_NORMALIZER}")
    masalah = []
    for k in KALIMAT:
        if pilih and k["id"] not in pilih:
            continue
        h = jawab(k["teks"], sekarang=WAKTU_TETAP)
        print(f"\n{k['id']} [{k['jenis']}, {k['split']}] {k['teks']}")
        if tampil_json:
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
            masalah.append(k["id"])
    if not tampil_json:
        print(f"\nRingkasan: {len(masalah)} kalimat bermasalah {masalah}")


if __name__ == "__main__":
    main()
