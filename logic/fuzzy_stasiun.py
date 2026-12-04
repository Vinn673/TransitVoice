"""Koreksi nama stasiun yang salah dengar dari hasil ASR dengan RapidFuzz.

Daftar pembanding diambil dari 02_jaringan_kereta.json dan hub di 01_knowledge_base.json
(daftar stasiun resmi dari peta), BUKAN dari kalimat uji.

Contoh salah dengar dari PoC Orang 1 (hasil_poc_4des.txt): "bnict", "sukarno hata",
"kesukarno hatta" (kata "ke" menempel), "magarae", "duku atas".

Pemakaian:
    from fuzzy_stasiun import koreksi_stasiun
    teks, koreksi = koreksi_stasiun("dari bnict ke sukarno hata", ambang=85)
    # teks    -> "dari bni city ke soekarno hatta"
    # koreksi -> [{"asli": "bnict", "jadi": "bni city", "skor": 83.3}, ...]

ambang=None mematikan fuzzy matching (dipakai untuk eksperimen tanpa koreksi, E3b dimatikan).
Nilai AMBANG_DEFAULT diisi dari hasil tuning_fuzzy.py dengan 5 kalimat tuning saja.
"""
from rapidfuzz import fuzz, process

from data_kereta import KAMUS

AMBANG_DEFAULT = 80          # SEMENTARA; ganti dengan hasil tuning_fuzzy.py setelah transkrip ASR tuning tersedia
PANJANG_MIN = 5              # alias lebih pendek dari ini (ui, jis, maja) hanya dicocokkan persis
JENDELA_MAKS = 4             # jumlah kata maksimum yang dibandingkan sekaligus
AWALAN_MENEMPEL = ("dari", "ke", "di")   # Whisper sering menulis "kesukarno", "dimanggarai"

# Kata umum yang tidak boleh ikut dikoreksi menjadi nama stasiun.
KATA_UMUM = set("""
saya mau tolong pesan pesankan beli booking carikan tanya tanyakan jelaskan sekalian juga
dari ke di naik turun transit transitnya transfer jalan kaki kakinya kembali sampai baru
tiket kereta bandara stasiun rute tarif tarifnya harga lama berapa menit perjalanan perjalanannya
jam pagi siang sore malam setengah paling dekat cepat lebih setelah itu sebelum berangkat keberangkatan
dan lalu terus atau kalau yang untuk apa mana harus tidak ada bawa koper besar orang
bayar pakai qris mrt lrt krl jabodebek kawasan arah
nol satu dua tiga empat lima enam tujuh delapan sembilan sepuluh sebelas belas puluh
""".split())

# Pembanding: alias tanpa spasi -> alias asli. Tanpa spasi supaya "bnict" dekat dengan "bnicity".
_PEMBANDING = {}
for _alias in KAMUS:
    if _alias.startswith("stasiun "):
        continue
    _rapat = _alias.replace(" ", "")
    if len(_rapat) >= PANJANG_MIN:
        _PEMBANDING.setdefault(_rapat, _alias)
_DAFTAR = list(_PEMBANDING)


def _cocok_persis(kata, i):
    """Panjang alias (dalam kata) yang persis cocok mulai dari posisi i, atau 0."""
    for n in range(min(JENDELA_MAKS + 1, len(kata) - i), 0, -1):
        if " ".join(kata[i:i + n]) in KAMUS:
            return n
    return 0


def _kandidat(kata, i, ambang):
    """Cari koreksi terbaik untuk jendela yang dimulai di posisi i."""
    terbaik = None
    for n in range(1, min(JENDELA_MAKS, len(kata) - i) + 1):
        jendela = kata[i:i + n]
        if any(k in KATA_UMUM for k in jendela):
            break
        rapat = "".join(jendela)
        varian = [("", rapat)]
        for awalan in AWALAN_MENEMPEL:
            if rapat.startswith(awalan) and len(rapat) - len(awalan) >= PANJANG_MIN:
                varian.append((awalan, rapat[len(awalan):]))
        for awalan, isi in varian:
            hasil = process.extractOne(isi, _DAFTAR, scorer=fuzz.ratio, score_cutoff=ambang)
            if hasil and (terbaik is None or hasil[1] > terbaik["skor"]):
                terbaik = {"n": n, "awalan": awalan, "alias": _PEMBANDING[hasil[0]],
                           "skor": round(hasil[1], 1), "asli": " ".join(jendela)}
    return terbaik


def koreksi_stasiun(teks, ambang=AMBANG_DEFAULT):
    """Ganti potongan teks yang mirip nama stasiun dengan ejaan resmi.

    teks harus sudah dinormalisasi (huruf kecil, tanpa tanda baca, angka jadi kata).
    Kembalian: (teks_hasil, daftar_koreksi).
    """
    kata = teks.split()
    if ambang is None:
        return " ".join(kata), []
    keluar, koreksi, i = [], [], 0
    while i < len(kata):
        n = _cocok_persis(kata, i)
        if n:
            keluar.extend(kata[i:i + n])
            i += n
            continue
        k = _kandidat(kata, i, ambang)
        if k is None:
            keluar.append(kata[i])
            i += 1
            continue
        jadi = f"{k['awalan']} {k['alias']}".strip()
        keluar.extend(jadi.split())
        koreksi.append({"asli": k["asli"], "jadi": jadi, "skor": k["skor"]})
        i += k["n"]
    return " ".join(keluar), koreksi


if __name__ == "__main__":
    import sys
    contoh = sys.argv[1:] or [
        "pesan dua tiket kereta bandara dari bnict ke sukarno hata jam setengah lima sore",
        "saya mau pesan dua tiket kereta bandara dari bni city kesukarno hatta jam setengah lima sore",
        "mau ke stasiun magarae naik krl tarifnya berapa",
        "dari duku atas mau ke blok m naik mrt",
    ]
    for t in contoh:
        hasil, k = koreksi_stasiun(t)
        print(f"{t}\n -> {hasil}\n    {k}\n")
