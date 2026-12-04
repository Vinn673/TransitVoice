import json
import re
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
KB = json.loads((HERE / "knowledge_base.json").read_text(encoding="utf-8"))
JARINGAN = json.loads((HERE / "jaringan_kereta.json").read_text(encoding="utf-8"))
KALIMAT = json.loads((HERE / "kalimat.json").read_text(encoding="utf-8"))["kalimat"]

ANGKA = {"satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7,
         "delapan": 8, "sembilan": 9, "sepuluh": 10, "sebelas": 11, "dua belas": 12}
MODA = {"mrt", "lrt", "krl", "jabodebek"}
KATA_PESAN = {"pesan", "pesankan", "beli", "booking"}
KATA_RUTE = {"rute", "transit", "transitnya", "tarif", "tarifnya", "naik", "turun", "lama", "transfer"}
PENGHUBUNG = ["dan setelah itu", "lalu", "terus", "dan kalau"]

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

GRAF, BERHENTI = {}, {}
for moda, urutan in daftar_jalur():
    g = GRAF.setdefault(moda, {})
    for s in urutan:
        BERHENTI[(moda, s["nama"])] = s["berhenti"]
    for a, b in zip(urutan, urutan[1:]):
        g.setdefault(a["nama"], set()).add(b["nama"])
        g.setdefault(b["nama"], set()).add(a["nama"])


def jumlah_stasiun(moda, naik, turun):
    """Jumlah stasiun pemberhentian dari naik sampai turun (naik tidak dihitung)."""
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


STASIUN = {}


def tambah(nama, alias=()):
    for n in [nama, *alias]:
        STASIUN.setdefault(n, nama)
        STASIUN.setdefault(f"stasiun {n}", nama)


HUB = set(KB["hub"]["alias"])
for n in HUB:
    tambah(n)
for _, urutan in daftar_jalur():
    for s in urutan:
        ejaan_peta = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", s["nama_peta"].lower())).strip()
        alias = [*s.get("alias", [])]
        if not re.search(r"\d", ejaan_peta):
            alias.append(ejaan_peta)
        tambah(s["nama"], alias)
ALIAS_URUT = sorted(STASIUN, key=len, reverse=True)


def normalisasi(teks):
    t = re.sub(r"[^a-z0-9 ]", " ", teks.lower())
    t = re.sub(r"\s+", " ", t).strip()
    # "kereta bandara" adalah jenis kereta, bukan tujuan
    return t.replace("kereta bandara", "kereta_bandara")


def cari_stasiun(t):
    """Kembalikan [(nama_baku, peran)] dengan peran asal/tujuan/lokasi/lain."""
    hasil, tok = [], f" {t} "
    for alias in ALIAS_URUT:
        while f" {alias} " in tok:
            i = tok.index(f" {alias} ")
            sebelum = [w for w in tok[:i].split() if w not in MODA and w != "#"]
            kata = sebelum[-1] if sebelum else ""
            peran = {"dari": "asal", "ke": "tujuan", "di": "lokasi"}.get(kata, "lain")
            hasil.append((i, STASIUN[alias], peran))
            tok = tok[:i] + " #" * len(alias.split()) + " " + tok[i + len(alias) + 2:]
    return [(n, p) for _, n, p in sorted(hasil)]


def cari_jam(t):
    if "paling pagi" in t:
        return "paling_pagi"
    m = re.search(r"jam (setengah )?(dua belas|\w+)(?: (pagi|siang|sore|malam))?", t)
    if not m or m.group(2) not in ANGKA:
        return None
    jam, menit = ANGKA[m.group(2)], 0
    if m.group(1):
        jam, menit = jam - 1, 30
    waktu = m.group(3)
    if waktu == "pagi" and jam == 12:
        jam = 0
    elif waktu == "siang" and jam < 11:
        jam += 12
    elif waktu in ("sore", "malam") and jam < 12 and not (waktu == "malam" and jam < 6):
        jam += 12
    return f"{jam:02d}:{menit:02d}"


def cari_jumlah(t):
    for kata, n in sorted(ANGKA.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{kata} (tiket|orang)\b", t):
            return n
    return 1 if "tiket" in t else None


def pecah_klausa(t):
    pola = "|".join(re.escape(p) for p in PENGHUBUNG)
    return [b.strip() for b in re.split(rf"\b(?:{pola})\b", t) if b.strip()]


def tentukan_intent(t, stasiun):
    kata = set(t.split())
    if kata & KATA_PESAN and "tiket" in kata:
        return "pesan_tiket"
    if "kereta_bandara" in kata and ("berapa" in kata or "ada" in kata):
        return "tanya_jadwal"
    if kata & KATA_RUTE or kata & MODA or stasiun:
        return "tanya_rute"
    return None


def faq_cocok(t, intent):
    lewati = {"tanya_rute": {"F04"}, "tanya_jadwal": {"F05"}, "pesan_tiket": {"F05"}}.get(intent, set())
    return [f["id"] for f in KB["faq"]
            if f["id"] not in lewati and any(re.search(rf"\b{k}\b", t) for k in f["kata_kunci"])]


def kereta_bandara(jam, setelah=False):
    daftar = KB["jadwal_ka_bandara"]["perjalanan"]
    if jam == "paling_pagi":
        return daftar[0]
    if jam is None:
        jam, setelah = datetime.now().strftime("%H:%M"), True
    for k in daftar:
        if k["berangkat"] > jam or (k["berangkat"] == jam and not setelah):
            return k
    return None


def di_hub(nama):
    return nama in HUB or nama in {"dukuh atas", "bni city", "sudirman", "mrt dukuh atas bni"}


def cari_rute(asal, tujuan, moda, t):
    if "transfer" in t and {"mrt", "lrt"} <= set(t.split()):
        return [r for r in KB["rute"] if r["id"] == "R17"]
    if not tujuan:
        return []
    cocok = [r for r in KB["rute"]
             if (r["tujuan"] == tujuan or tujuan in r.get("alias_tujuan", []))
             and (r["asal"] == asal or (di_hub(asal) and di_hub(r["asal"])))]
    if moda:
        pilih = [r for r in cocok if set(r["moda"]) & moda]
        cocok = pilih or cocok
    return cocok


def jawab(klausa, konteks):
    t = klausa
    st = cari_stasiun(t)
    intent = tentukan_intent(t, st)
    asal = next((n for n, p in st if p in ("asal", "lokasi")), None)
    tujuan = next((n for n, p in st if p == "tujuan"), None)
    slot, jawaban = {}, []

    if intent in ("pesan_tiket", "tanya_jadwal"):
        asal = asal if asal and asal != "soekarno hatta" else "bni city"
        tujuan = "soekarno hatta"
        jam = cari_jam(t)
        slot = {"asal": asal, "tujuan": tujuan, "jam": jam}
        if intent == "pesan_tiket":
            slot["jumlah"] = cari_jumlah(t)
        k = kereta_bandara(jam, setelah="setelah" in t.split())
        if not k:
            jawaban.append("TIDAK ADA kereta setelah jam itu")
        else:
            j = slot.get("jumlah") or 1
            tarif = KB["jadwal_ka_bandara"]["tarif_per_orang"]
            teks = f"{k['kode']} berangkat {k['berangkat']} tiba {k['tiba']}, tarif Rp{tarif:,}/orang"
            if intent == "pesan_tiket":
                teks += f", total {j} tiket = Rp{j * tarif:,}"
                if j > KB["jadwal_ka_bandara"]["maks_tiket_per_transaksi"]:
                    teks += " (MELEBIHI batas per transaksi)"
                if j > k["kursi_tersedia"]:
                    teks += " (KURSI TIDAK CUKUP)"
            jawaban.append(teks)
        if "qris" in t.split():
            slot["bayar"] = "qris"

    elif intent == "tanya_rute":
        asal = asal or konteks.get("asal") or "dukuh atas"
        moda = set(t.split()) & {"mrt", "lrt", "krl"}
        slot = {"asal": asal, "tujuan": tujuan, "moda": sorted(moda) or None}
        for r in cari_rute(asal, tujuan, moda, t):
            transit = ", ".join(r["transit"]) or "tanpa transit"
            total = r["durasi_menit"] + (r["jalan_kaki_menit"] if r["moda"] != ["jalan kaki"] else 0)
            jawaban.append(f"{r['id']} {'/'.join(r['moda'])}: {transit}, ±{total} menit, Rp{r['tarif']:,}")
        if not jawaban:
            jawaban.append("RUTE TIDAK DITEMUKAN")

    konteks["asal"] = asal or konteks.get("asal")
    return {"klausa": t, "intent": intent, "slot": slot, "jawaban": jawaban, "faq": faq_cocok(t, intent)}


def cek_peta():
    """Cocokkan jumlah_stasiun setiap langkah rute di knowledge base dengan jaringan_kereta.json."""
    salah, tidak_ada = 0, set()
    for r in KB["rute"]:
        for l in r["langkah"]:
            if l["moda"] not in GRAF:
                continue
            naik, turun = (STASIUN.get(l[k], l[k]) for k in ("naik", "turun"))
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
    pilih = {a.upper() for a in sys.argv[1:]}
    masalah = []
    for k in KALIMAT:
        if pilih and k["id"] not in pilih:
            continue
        konteks = {}
        hasil = [jawab(c, konteks) for c in pecah_klausa(normalisasi(k["teks"]))]
        print(f"\n{k['id']} [{k['jenis']}, {k['split']}] {k['teks']}")
        for h in hasil:
            print(f"   intent : {h['intent']}")
            print(f"   slot   : {h['slot']}")
            for j in h["jawaban"]:
                print(f"   jawab  : {j}")
            if h["faq"]:
                print(f"   faq    : {', '.join(h['faq'])}")
            if h["intent"] is None or any(w in j for j in h["jawaban"] for w in ("TIDAK", "MELEBIHI", "KURSI")):
                masalah.append(k["id"])
    print(f"\nRingkasan: {len(set(masalah))} kalimat bermasalah {sorted(set(masalah))}")


if __name__ == "__main__":
    main()
