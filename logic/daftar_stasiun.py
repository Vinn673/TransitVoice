"""Membuat teks initial_prompt Whisper (eksperimen E3a Orang 1) dari daftar stasiun resmi.

Aturan pemilihan (tidak melihat kalimat uji sama sekali):
  1. Istilah layanan dan semua stasiun KA Bandara (paling penting)
  2. Semua stasiun MRT dan LRT Jabodebek (kedua moda berhenti di hub Dukuh Atas)
  3. Stasiun ujung setiap lin KRL dan stasiun transit antarlin
  4. Semua stasiun KRL Lin Cikarang (lin KRL yang berhenti di Sudirman dan BNI City)

Whisper hanya memakai sekitar 223 token terakhir dari prompt; kelebihan dibuang dari DEPAN.
Karena itu urutan ditulis terbalik: kelompok 4 di depan, kelompok 1 paling belakang,
supaya yang terpotong lebih dulu adalah nama yang paling jauh dari hub.

Pemakaian:
    python daftar_stasiun.py                  # cetak prompt dan perkiraan jumlah token
    python daftar_stasiun.py --simpan         # tulis juga ke 05_daftar_stasiun.txt
    python daftar_stasiun.py --maks-token 150

Di kode Orang 1:
    from daftar_stasiun import buat_prompt
    model.transcribe(audio, language="id", initial_prompt=buat_prompt())
"""
import argparse

from data_kereta import JARINGAN, nama_tampil

ISTILAH = ["Kereta Bandara", "KA Bandara", "KRL", "MRT", "LRT Jabodebek", "QRIS", "Dukuh Atas"]
EJAAN_KHUSUS = {"soekarno hatta": "Soekarno-Hatta"}
TRANSIT = {"manggarai", "tanah abang", "duri", "jatinegara", "kampung bandan", "jakarta kota", "citayam"}


def _jalur(*kode):
    return [j for j in JARINGAN["jalur"] if j["kode"] in kode]


def _nama(s):
    if s["nama"] in EJAAN_KHUSUS:
        return EJAAN_KHUSUS[s["nama"]]
    if any(c.isdigit() for c in s["nama_peta"]):
        return s["nama_peta"]            # "Cikunir 1": Whisper menulis angka, normalizer mengubahnya
    return nama_tampil(s["nama"])


def _stasiun(jalur, hanya=None):
    for j in jalur:
        semua = j["stasiun"] + [s for c in j.get("cabang", []) for s in c["stasiun"]]
        for s in semua:
            if s["berhenti"] and (hanya is None or hanya(j, s)):
                yield _nama(s)


def kelompok():
    """Daftar kelompok dari yang paling tidak penting ke yang paling penting."""
    semua_krl = _jalur("B", "C", "R", "T", "TP")

    def ujung_atau_transit(j, s):
        berhenti = [x for x in j["stasiun"] if x["berhenti"]]
        cabang = [x for c in j.get("cabang", []) for x in c["stasiun"]]
        return s in (berhenti[0], berhenti[-1]) or (cabang and s is cabang[-1]) or s["nama"] in TRANSIT

    return [
        list(_stasiun(_jalur("C"))),
        list(_stasiun(semua_krl, ujung_atau_transit)),
        list(_stasiun(_jalur("BK", "CB"))) + list(_stasiun(_jalur("M"))),
        list(_stasiun(_jalur("A"))) + ISTILAH,
    ]


def perkiraan_token(teks):
    """Perkiraan kasar token Whisper untuk teks bahasa Indonesia (sekitar 3 karakter per token)."""
    return round(len(teks) / 3)


def buat_prompt(maks_token=210):
    """Gabungkan kelompok, buang dari depan sampai perkiraan token <= maks_token."""
    urut, sudah = [], set()
    for grup in reversed(kelompok()):          # yang penting didaftarkan dulu agar tidak dobel
        for n in grup:
            if n.lower() not in sudah:
                sudah.add(n.lower())
                urut.append(n)
    urut.reverse()                              # lalu dibalik: yang penting di belakang
    while urut and perkiraan_token(", ".join(urut)) > maks_token:
        urut.pop(0)
    return ", ".join(urut) + "."


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--maks-token", type=int, default=210)
    ap.add_argument("--simpan", action="store_true")
    a = ap.parse_args()
    p = buat_prompt(a.maks_token)
    print(p)
    print(f"\n{len(p.split(', '))} nama, {len(p)} karakter, perkiraan {perkiraan_token(p)} token "
          f"(batas Whisper sekitar 223; cek angka pasti dengan tokenizer model).")
    if a.simpan:
        from data_kereta import FOLDER
        (FOLDER / "05_daftar_stasiun.txt").write_text(p + "\n", encoding="utf-8")
        print("Tersimpan di 05_daftar_stasiun.txt")
