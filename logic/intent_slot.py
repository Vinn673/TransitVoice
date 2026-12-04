"""Modul intent dan slot RailTalk (Orang 3).

Alur satu ucapan:
    transkrip ASR
      -> normalize_text (normalizer.py milik Orang 4)
      -> koreksi_stasiun (fuzzy_stasiun.py, RapidFuzz)
      -> pecah klausa (ucapan panjang bisa berisi beberapa permintaan)
      -> intent + slot per klausa (aturan)
      -> cari jawaban di 01_knowledge_base.json
      -> {answer, results} untuk kiosk

Pemakaian:
    from intent_slot import jawab, analisis
    jawab("Pesan 2 tiket kereta bandara dari BNI City jam 16.30 sore")
    # {"answer": "...", "results": [{"type": "ticket", ...}], "nlu": {...}}

Format results mengikuti src/services/mock-data.js di kiosk Orang 2:
    route : {type, kind, from, to, detail, stops: [[stasiun, instruksi]], fare}
    ticket: {type, kind, from, to, detail, departure, total}
Field tambahan (id, kode, durasi) boleh diabaikan oleh kiosk.

Intent : pesan_tiket, tanya_jadwal, tanya_rute (None jika tidak dikenali)
Slot   : asal, tujuan, jumlah, jam. Slot berisi nilai yang DIUCAPKAN pengguna
         (asal rute boleh diwarisi dari klausa sebelumnya dalam ucapan yang sama).
         Nilai bawaan untuk menjawab (misalnya asal tiket = BNI City) tidak dimasukkan ke slot.
"""
import re
import sys
from datetime import datetime

from data_kereta import ALIAS_URUT, FOLDER, HUB, KAMUS, KB, nama_tampil
from fuzzy_stasiun import AMBANG_DEFAULT, koreksi_stasiun

# ---------- normalizer Orang 4 ----------
ANGKA_KATA = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh",
              "delapan", "sembilan", "sepuluh", "sebelas"]


def terbilang(n):
    """Angka ke kata bahasa Indonesia, untuk teks jawaban yang dibacakan TTS."""
    n = int(n)
    if n < 12:
        return ANGKA_KATA[n]
    if n < 20:
        return f"{ANGKA_KATA[n - 10]} belas"
    if n < 100:
        p, s = divmod(n, 10)
        return f"{ANGKA_KATA[p]} puluh" + (f" {terbilang(s)}" if s else "")
    if n < 200:
        return "seratus" + (f" {terbilang(n - 100)}" if n > 100 else "")
    if n < 1000:
        p, s = divmod(n, 100)
        return f"{ANGKA_KATA[p]} ratus" + (f" {terbilang(s)}" if s else "")
    if n < 2000:
        return "seribu" + (f" {terbilang(n - 1000)}" if n > 1000 else "")
    p, s = divmod(n, 1000)
    return f"{terbilang(p)} ribu" + (f" {terbilang(s)}" if s else "")


def _normalisasi_cadangan(teks):
    """Dipakai hanya jika normalizer.py Orang 4 tidak ditemukan."""
    t = re.sub(r"[^a-z0-9\s]", " ", teks.lower())
    t = re.sub(r"\b\d+\b", lambda m: terbilang(int(m.group())), t)
    return re.sub(r"\s+", " ", t).strip()


def _muat_normalizer():
    # Setelah branch digabung, normalizer.py ada di folder induk (akar repo).
    # Saat pengembangan, ada di worktree TV-dataset-evaluasi di sebelahnya.
    for folder in (FOLDER.parent, FOLDER.parent.parent / "TV-dataset-evaluasi"):
        if (folder / "normalizer.py").exists():
            sys.path.insert(0, str(folder))
            from normalizer import normalize_text
            return normalize_text, str(folder / "normalizer.py")
    return _normalisasi_cadangan, "cadangan internal (normalizer.py Orang 4 tidak ditemukan)"


normalize_text, SUMBER_NORMALIZER = _muat_normalizer()

# ---------- kosakata aturan ----------
ANGKA = {"satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7,
         "delapan": 8, "sembilan": 9, "sepuluh": 10, "sebelas": 11, "dua belas": 12}
MODA = {"mrt", "lrt", "krl", "jabodebek"}
KATA_PESAN = {"pesan", "pesankan", "beli", "booking"}
KATA_RUTE = {"rute", "transit", "transitnya", "tarif", "tarifnya", "naik", "turun", "lama", "transfer"}
PENGHUBUNG = ["dan setelah itu", "lalu", "terus", "dan kalau"]
MODA_TAMPIL = {"mrt": "MRT", "lrt": "LRT", "krl": "KRL", "ka_bandara": "KA Bandara", "jalan kaki": "jalan kaki"}
JADWAL = KB["jadwal_ka_bandara"]


# ---------- ekstraksi ----------
def normalisasi(teks, ambang=AMBANG_DEFAULT):
    """normalize_text -> koreksi fuzzy -> tandai 'kereta bandara' sebagai jenis kereta."""
    t = normalize_text(teks)
    t, koreksi = koreksi_stasiun(t, ambang)
    return t.replace("kereta bandara", "kereta_bandara"), koreksi


def pecah_klausa(t):
    pola = "|".join(re.escape(p) for p in PENGHUBUNG)
    return [b.strip() for b in re.split(rf"\b(?:{pola})\b", t) if b.strip()]


def cari_stasiun(t):
    """[(nama_baku, peran)] urut sesuai posisi; peran = asal / tujuan / lokasi / lain."""
    hasil, tok = [], f" {t} "
    for alias in ALIAS_URUT:
        while f" {alias} " in tok:
            i = tok.index(f" {alias} ")
            sebelum = [w for w in tok[:i].split() if w not in MODA and w != "#"]
            kata = sebelum[-1] if sebelum else ""
            peran = {"dari": "asal", "ke": "tujuan", "di": "lokasi"}.get(kata, "lain")
            hasil.append((i, KAMUS[alias], peran))
            tok = tok[:i] + " #" * len(alias.split()) + " " + tok[i + len(alias) + 2:]
    return [(n, p) for _, n, p in sorted(hasil)]


def cari_jam(t):
    """'HH:MM', 'paling_pagi', 'terakhir', atau None."""
    if "paling pagi" in t or "pertama" in t.split():
        return "paling_pagi"
    if "terakhir" in t.split() or "paling malam" in t:
        return "terakhir"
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
    elif waktu is None and jam < 5:
        jam += 12          # tanpa keterangan waktu: kereta bandara tidak beroperasi jam 1-4 pagi
    return f"{jam:02d}:{menit:02d}"


def cari_jumlah(t):
    for kata, n in sorted(ANGKA.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{kata} (tiket|orang)\b", t):
            return n
    return 1 if re.search(r"\btiket\b", t) else None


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


# ---------- pencarian di knowledge base ----------
def kereta_bandara(jam, setelah=False, sekarang=None):
    daftar = JADWAL["perjalanan"]
    if jam == "paling_pagi":
        return daftar[0]
    if jam == "terakhir":
        return daftar[-1]
    if jam is None:
        jam, setelah = (sekarang or datetime.now()).strftime("%H:%M"), True
    for k in daftar:
        if k["berangkat"] > jam or (k["berangkat"] == jam and not setelah):
            return k
    return None


def di_hub(nama):
    return nama in HUB or nama in {"dukuh atas", "bni city", "sudirman", "dukuh atas bni"}


def cari_rute(asal, tujuan, moda, t):
    if "transfer" in t.split() and {"mrt", "lrt"} <= set(t.split()):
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


# ---------- bentuk keluaran kiosk ----------
def rupiah(n):
    return "Gratis" if n == 0 else "Rp" + f"{n:,}".replace(",", ".")


def rupiah_kata(n):
    return "gratis" if n == 0 else f"{terbilang(n)} rupiah"


def jam_tampil(hhmm):
    return hhmm.replace(":", ".")


def jam_kata(hhmm):
    jam, menit = map(int, hhmm.split(":"))
    waktu = "pagi" if jam < 11 else "siang" if jam < 15 else "sore" if jam < 19 else "malam"
    j12 = jam % 12 or 12
    if menit == 0:
        return f"pukul {terbilang(j12)} {waktu}"
    if menit == 30:
        return f"pukul setengah {terbilang(j12 % 12 + 1)} {waktu}"
    return f"pukul {terbilang(j12)} lewat {terbilang(menit)} {waktu}"


def arah_tampil(arah):
    return " atau ".join(nama_tampil(a) for a in arah.split(" atau "))


def durasi_total(r):
    jalan = r["jalan_kaki_menit"] if r["moda"] != ["jalan kaki"] else 0
    return r["durasi_menit"] + jalan


def item_rute(r):
    """Satu rute knowledge base -> kartu 'route' untuk kiosk."""
    langkah = r["langkah"]
    if r["moda"] == ["jalan kaki"]:
        stops = [[nama_tampil(r["asal"]), f"Jalan kaki sekitar {r['jalan_kaki_menit']} menit"],
                 [nama_tampil(r["tujuan"]), "Sampai di tujuan"]]
        detail = "Jalan kaki"
    else:
        stops = []
        for i, l in enumerate(langkah):
            moda = MODA_TAMPIL[l["moda"]]
            instruksi = (f"Naik {moda} arah {arah_tampil(l['arah'])}" if i == 0
                         else f"Pindah ke {moda} arah {arah_tampil(l['arah'])}")
            if i == 0 and r["jalan_kaki_menit"]:
                instruksi = f"Jalan kaki {r['jalan_kaki_menit']} menit ke sini, lalu {instruksi[0].lower()}{instruksi[1:]}"
            stops.append([nama_tampil(l["naik"]), instruksi])
        stops.append([nama_tampil(langkah[-1]["turun"]), "Turun di tujuan"])
        detail = f"{len(r['transit'])} transit" if r["transit"] else "Langsung"
    return {
        "type": "route",
        "kind": "Rute " + " + ".join(MODA_TAMPIL[m] for m in r["moda"]) if r["moda"] != ["jalan kaki"] else "Jalan kaki",
        "from": nama_tampil(r["asal"]),
        "to": nama_tampil(r["tujuan"]),
        "detail": detail,
        "stops": stops,
        "fare": rupiah(r["tarif"]),
        "id": r["id"],
        "durasi": f"±{durasi_total(r)} menit",
    }


def kalimat_rute(r, tujuan_diucapkan=None):
    """Satu rute -> kalimat jawaban yang enak dibacakan TTS."""
    if r["moda"] == ["jalan kaki"]:
        return r["catatan"]
    bagian = []
    for i, l in enumerate(r["langkah"]):
        moda = MODA_TAMPIL[l["moda"]]
        if i == 0:
            bagian.append(f"naik {moda} dari {nama_tampil(l['naik'])} arah {arah_tampil(l['arah'])}")
        else:
            bagian.append(f"transit di {nama_tampil(l['naik'])} lalu pindah ke {moda} arah {arah_tampil(l['arah'])}")
    bagian.append(f"turun di {nama_tampil(r['langkah'][-1]['turun'])}")
    awal = (f"jalan kaki sekitar {terbilang(r['jalan_kaki_menit'])} menit ke Stasiun "
            f"{nama_tampil(r['langkah'][0]['naik'])}, lalu ") if r["jalan_kaki_menit"] else ""
    teks = (f"Untuk ke {nama_tampil(r['tujuan'])}, {awal}{', '.join(bagian)}. "
            f"Perkiraan waktu {terbilang(durasi_total(r))} menit, tarif simulasi {rupiah_kata(r['tarif'])}.")
    if tujuan_diucapkan and tujuan_diucapkan != r["tujuan"]:
        teks += " " + r["catatan"]
    return teks


def item_tiket(k, asal, jumlah):
    return {
        "type": "ticket",
        "kind": "Tiket KA Bandara",
        "from": nama_tampil(asal),
        "to": nama_tampil(JADWAL["tujuan"]),
        "detail": f"{jumlah} penumpang",
        "departure": jam_tampil(k["berangkat"]),
        "total": rupiah(jumlah * JADWAL["tarif_per_orang"]),
        "kode": k["kode"],
        "tiba": jam_tampil(k["tiba"]),
    }


def item_jadwal(k):
    """Jadwal ditampilkan sebagai kartu 'route' karena kartu 'ticket' di kiosk langsung membuka QR bayar."""
    return {
        "type": "route",
        "kind": "Jadwal KA Bandara",
        "from": nama_tampil(JADWAL["asal"]),
        "to": nama_tampil(JADWAL["tujuan"]),
        "detail": "Langsung",
        "stops": [[nama_tampil(JADWAL["asal"]), f"Berangkat {jam_tampil(k['berangkat'])} ({k['kode']})"],
                  [nama_tampil(JADWAL["tujuan"]), f"Tiba {jam_tampil(k['tiba'])}"]],
        "fare": rupiah(JADWAL["tarif_per_orang"]),
        "kode": k["kode"],
    }


# ---------- proses satu klausa ----------
def proses_klausa(t, konteks, sekarang=None):
    """Kembalikan (frame_nlu, kalimat_jawaban, item_kiosk)."""
    st = cari_stasiun(t)
    intent = tentukan_intent(t, st)
    asal = next((n for n, p in st if p in ("asal", "lokasi")), None)
    tujuan = next((n for n, p in st if p == "tujuan"), None)
    kata = t.split()
    slot = {"asal": asal, "tujuan": tujuan, "jumlah": None, "jam": None}
    kalimat, item = [], []

    if intent in ("pesan_tiket", "tanya_jadwal"):
        jam = cari_jam(t)
        slot["jam"] = jam
        if intent == "pesan_tiket":
            slot["jumlah"] = cari_jumlah(t)
        # Jadwal simulasi hanya dari BNI City; asal lain di kawasan Dukuh Atas tetap naik dari BNI City.
        if asal == JADWAL["tujuan"]:
            kalimat.append("Maaf, jadwal kereta bandara dari Soekarno Hatta belum ada di data simulasi kiosk.")
        else:
            k = kereta_bandara(jam, setelah="setelah" in kata, sekarang=sekarang)
            if k and jam and ":" in jam and k["berangkat"] != jam and "setelah" not in kata:
                kalimat.append(f"Tidak ada keberangkatan tepat {jam_kata(jam)}, "
                               f"jadi saya pilih kereta berikutnya {jam_kata(k['berangkat'])}.")
            if not k:
                akhir = JADWAL["perjalanan"][-1]
                kalimat.append(f"Tidak ada kereta bandara setelah {jam_kata(jam)}. "
                               f"Kereta terakhir berangkat {jam_kata(akhir['berangkat'])}.")
            elif intent == "tanya_jadwal":
                kalimat.append(f"Kereta bandara dari {nama_tampil(JADWAL['asal'])} berangkat {jam_kata(k['berangkat'])} "
                               f"dan tiba di Soekarno Hatta {jam_kata(k['tiba'])}. "
                               f"Tarif simulasi {rupiah_kata(JADWAL['tarif_per_orang'])} per orang.")
                item.append(item_jadwal(k))
            else:
                n = slot["jumlah"] or 1
                if n > JADWAL["maks_tiket_per_transaksi"]:
                    kalimat.append(f"Maaf, satu transaksi paling banyak {terbilang(JADWAL['maks_tiket_per_transaksi'])} tiket.")
                elif n > k["kursi_tersedia"]:
                    kalimat.append(f"Maaf, kursi kereta {jam_kata(k['berangkat'])} tinggal {terbilang(k['kursi_tersedia'])}.")
                else:
                    kalimat.append(f"Ringkasan simulasi {terbilang(n)} tiket KA Bandara dari {nama_tampil(JADWAL['asal'])} "
                                   f"ke Soekarno Hatta, berangkat {jam_kata(k['berangkat'])}. "
                                   f"Total {rupiah_kata(n * JADWAL['tarif_per_orang'])}. Kode QR simulasi ada di layar.")
                    item.append(item_tiket(k, JADWAL["asal"], n))
        if "qris" in kata:
            slot["bayar"] = "qris"

    elif intent == "tanya_rute":
        slot["asal"] = asal or konteks.get("asal")
        moda = set(kata) & {"mrt", "lrt", "krl"}
        rute = cari_rute(slot["asal"] or KB["hub"]["nama"], tujuan, moda, t)
        if rute:
            for r in rute:
                kalimat.append(kalimat_rute(r, tujuan))
                item.append(item_rute(r))
            if len(rute) > 1 and "cepat" in kata:
                cepat = min(rute, key=durasi_total)
                kalimat.append(f"Yang lebih cepat adalah {item_rute(cepat)['kind']}, "
                               f"sekitar {terbilang(durasi_total(cepat))} menit.")
        elif tujuan:
            kalimat.append(f"Maaf, rute ke {nama_tampil(tujuan)} belum ada di data simulasi kiosk.")
        else:
            kalimat.append("Maaf, stasiun tujuannya belum tertangkap. Coba sebutkan nama stasiun tujuan.")

    konteks["asal"] = slot["asal"] or konteks.get("asal")
    frame = {"klausa": t, "intent": intent, "slot": slot, "faq": faq_cocok(t, intent)}
    return frame, kalimat, item


# ---------- API ----------
def analisis(teks, ambang=AMBANG_DEFAULT, sekarang=None):
    """Intent dan slot saja (untuk evaluasi intent/slot accuracy)."""
    return jawab(teks, ambang, sekarang)["nlu"]


def jawab(teks, ambang=AMBANG_DEFAULT, sekarang=None):
    """Transkrip -> {answer, results, nlu}. ambang=None mematikan fuzzy matching."""
    t, koreksi = normalisasi(teks, ambang)
    konteks, frames, kalimat, results = {}, [], [], []
    for klausa in pecah_klausa(t):
        frame, k, item = proses_klausa(klausa, konteks, sekarang)
        frames.append(frame)
        kalimat += k
        results += item
    # FAQ yang isinya sudah dijawab oleh rute tidak diulang (R17 = transfer MRT ke LRT, sama dengan F07).
    sudah = {"F07"} if any(r.get("id") == "R17" for r in results) else set()
    faq_terpakai = []
    for f in frames:
        for fid in f["faq"]:
            if fid not in faq_terpakai and fid not in sudah:
                faq_terpakai.append(fid)
    kalimat += [f["jawaban"] for f in KB["faq"] if f["id"] in faq_terpakai]
    if not kalimat:
        kalimat = ["Maaf, saya belum mengerti permintaannya. Coba sebutkan stasiun tujuan "
                   "atau jam keberangkatan kereta bandara."]
    return {
        "answer": " ".join(kalimat),
        "results": results,
        "nlu": {"teks_normal": t.replace("kereta_bandara", "kereta bandara"),
                "koreksi": koreksi, "frames": frames},
    }


if __name__ == "__main__":
    import json
    teks = " ".join(sys.argv[1:]) or "Dari Dukuh Atas mau ke Bogor naik KRL, transit di mana dan tarifnya berapa?"
    print(json.dumps(jawab(teks), ensure_ascii=False, indent=2))
