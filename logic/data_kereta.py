"""Memuat knowledge base dan jaringan kereta, lalu menyiapkan kamus stasiun dan graf jalur.

Dipakai bersama oleh fuzzy_stasiun.py, intent_slot.py, prompt_stasiun.py, dan tes/test_kalimat.py
supaya data hanya dibaca sekali dan aturan nama stasiun ada di satu tempat.
"""
import json
import re
from collections import deque
from pathlib import Path

FOLDER = Path(__file__).parent
KB = json.loads((FOLDER / "01_knowledge_base.json").read_text(encoding="utf-8"))
JARINGAN = json.loads((FOLDER / "02_jaringan_kereta.json").read_text(encoding="utf-8"))

# Singkatan yang ditulis huruf besar saat nama stasiun ditampilkan.
SINGKATAN = {"bni", "hi", "mrt", "lrt", "krl", "tmii", "jis", "asean", "ui", "bca", "btn", "qris"}


def ejaan_sederhana(teks):
    """Huruf kecil, selain huruf dan angka jadi spasi, spasi dirapikan."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", teks.lower())).strip()


# ---------- jalur dan graf ----------
def daftar_jalur():
    """(moda, daftar stasiun berurutan) per lin, termasuk cabang dan sambungan loop."""
    for j in JARINGAN["jalur"]:
        yield j["moda"], j["stasiun"]
        for c in j.get("cabang", []):
            pangkal = next(s for s in j["stasiun"] if s["nama"] == c["dari"])
            yield j["moda"], [pangkal, *c["stasiun"]]
        for a, b in j.get("sambungan", []):
            sa = next(s for s in j["stasiun"] if s["nama"] == a)
            sb = next(s for s in j["stasiun"] if s["nama"] == b)
            yield j["moda"], [sa, sb]


# GRAF[moda][stasiun] = tetangga. Graf dipisah per moda karena nama yang sama
# di moda berbeda (cawang KRL dan cawang LRT) adalah bangunan berbeda.
GRAF, BERHENTI = {}, {}
for _moda, _urutan in daftar_jalur():
    _g = GRAF.setdefault(_moda, {})
    for _s in _urutan:
        BERHENTI[(_moda, _s["nama"])] = _s["berhenti"]
    for _a, _b in zip(_urutan, _urutan[1:]):
        _g.setdefault(_a["nama"], set()).add(_b["nama"])
        _g.setdefault(_b["nama"], set()).add(_a["nama"])


def jumlah_stasiun(moda, naik, turun):
    """Jumlah stasiun pemberhentian dari naik sampai turun (stasiun naik tidak dihitung)."""
    g = GRAF.get(moda, {})
    asal = {naik: None}
    antre = deque([naik])
    while antre:
        x = antre.popleft()
        if x == turun:
            break
        for y in g.get(x, ()):
            if y not in asal:
                asal[y] = x
                antre.append(y)
    if turun not in asal:
        return None
    n, x = 0, turun
    while x != naik:
        n += BERHENTI[(moda, x)]
        x = asal[x]
    return n


# ---------- kamus stasiun: alias -> nama baku ----------
KAMUS = {}
NAMA_TAMPIL = {}


def _tambah(nama, alias=()):
    for n in [nama, *alias]:
        KAMUS.setdefault(n, nama)
        KAMUS.setdefault(f"stasiun {n}", nama)


# Hub didaftarkan dulu supaya "dukuh atas" tetap berarti kawasan hub.
HUB = set(KB["hub"]["alias"])
for _n in KB["hub"]["alias"]:
    _tambah(_n)
for _moda, _urutan in daftar_jalur():
    for _s in _urutan:
        _peta = ejaan_sederhana(_s["nama_peta"])
        _alias = list(_s.get("alias", []))
        if not re.search(r"\d", _peta):
            _alias.append(_peta)
        _tambah(_s["nama"], _alias)
        if _s["nama"] not in NAMA_TAMPIL and _peta == _s["nama"]:
            NAMA_TAMPIL[_s["nama"]] = _s["nama_peta"]


def nama_tampil(nama):
    """Nama untuk layar kiosk, misalnya 'bni city' -> 'BNI City', 'blok m' -> 'Blok M'."""
    if not nama:
        return nama
    if nama in NAMA_TAMPIL:
        return NAMA_TAMPIL[nama]
    kata = nama.split()
    return " ".join(k.upper() if k in SINGKATAN else k.capitalize() for k in kata)


ALIAS_URUT = sorted(KAMUS, key=len, reverse=True)
