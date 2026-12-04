# Logic dan Data RailTalk (Orang 3)

Modul ini mengubah transkrip ASR menjadi intent, slot, dan jawaban untuk kiosk. Semua jadwal, tarif, durasi, dan kursi di knowledge base adalah **data simulasi**, bukan data resmi KAI, MRT Jakarta, atau LRT Jabodebek.

## Isi folder

| File | Isi |
| --- | --- |
| `01_knowledge_base.json` | Hub Dukuh Atas, 10 jadwal KA Bandara, 21 rute, 10 FAQ (simulasi) |
| `02_jaringan_kereta.json` | 15 jalur dan 184 titik stasiun dari Peta Jaringan KA Perkotaan Jakarta (JakLingko 2023) |
| `03_kalimat.json` | 25 kalimat dataset, split tuning/uji, dan daftar kalimat cepat |
| `04_gold_label.json` | Label intent dan slot untuk 25 kalimat (**draf**, perlu disepakati dengan Orang 4) |
| `05_daftar_stasiun.txt` | Daftar nama stasiun resmi untuk `initial_prompt` Whisper (E3a) |
| `data_kereta.py` | Memuat data, kamus nama stasiun, dan graf jalur |
| `fuzzy_stasiun.py` | Koreksi nama stasiun yang salah dengar dengan RapidFuzz |
| `intent_slot.py` | Fungsi utama `jawab(teks)` |
| `daftar_stasiun.py` | Membuat `05_daftar_stasiun.txt` dari data peta |
| `tuning_fuzzy.py` | Tuning ambang fuzzy dengan 5 kalimat tuning, dan fungsi intent/slot accuracy |
| `tes/test_kalimat.py` | Cek kelengkapan data untuk 25 kalimat dan cek rute terhadap peta |

## Pasang

```sh
pip install -r logic/requirements.txt
```

`normalize_text` diambil dari `normalizer.py` milik Orang 4 (akar repo setelah branch `dataset-evaluasi` digabung). Jika file itu tidak ada, modul memakai normalisasi cadangan yang lebih sederhana.

## Alur satu ucapan

```
transkrip ASR
  -> normalize_text      (Orang 4: huruf kecil, angka dan jam jadi kata)
  -> koreksi_stasiun     (RapidFuzz: "bnict" -> "bni city", "kesukarno hatta" -> "ke soekarno hatta")
  -> pecah klausa        ("dan setelah itu", "lalu", "terus", "dan kalau")
  -> intent + slot       (aturan kata kunci per klausa)
  -> cari di knowledge base
  -> {answer, results, nlu}
```

## Untuk Orang 1 (backend dan ASR)

Panggil setelah transkrip final keluar, lalu kirim hasilnya ke kiosk lewat WebSocket.

```python
from intent_slot import jawab
hasil = jawab(transkrip_final)            # dict, siap di-json-kan
```

Untuk E3a, pakai prompt dari daftar resmi, bukan dari kalimat uji:

```python
from daftar_stasiun import buat_prompt
model.transcribe(audio, language="id", initial_prompt=buat_prompt())
```

Untuk E3b atau E3c, fuzzy matching bisa dimatikan dengan `jawab(teks, ambang=None)`.

## Untuk Orang 2 (kiosk)

`jawab()` mengembalikan bentuk yang sama dengan `findDemoReply()` di `src/services/mock-data.js`:

```json
{
  "answer": "Untuk ke Blok M, naik MRT dari Dukuh Atas BNI arah Lebak Bulus, turun di Blok M. ...",
  "results": [
    {"type": "route", "kind": "Rute MRT", "from": "Dukuh Atas", "to": "Blok M", "detail": "Langsung",
     "stops": [["Dukuh Atas BNI", "Naik MRT arah Lebak Bulus"], ["Blok M", "Turun di tujuan"]], "fare": "Rp7.000"},
    {"type": "ticket", "kind": "Tiket KA Bandara", "from": "BNI City", "to": "Soekarno Hatta",
     "detail": "1 penumpang", "departure": "20.10", "total": "Rp70.000"}
  ],
  "nlu": {"teks_normal": "...", "koreksi": [], "frames": [{"intent": "tanya_rute", "slot": {}}]}
}
```

- Ucapan dengan beberapa permintaan menghasilkan beberapa kartu di `results`, urut sesuai ucapan.
- Pertanyaan jadwal dikirim sebagai kartu `route` berjudul "Jadwal KA Bandara", karena kartu `ticket` langsung membuka QR pembayaran.
- `answer` ditulis dengan angka sebagai kata supaya enak dibacakan Piper.
- Field tambahan (`id`, `kode`, `durasi`, `tiba`, `nlu`) boleh diabaikan.

## Untuk Orang 4 (evaluasi)

```python
from tuning_fuzzy import evaluasi
hasil = evaluasi([("K11", "dari dukuh atas mau ke blok m naik mrt ..."), ...], ambang=80)
hasil["intent_acc"], hasil["slot_acc"]
```

Aturan label dan cara hitung ada di bagian `meta` di `04_gold_label.json`.

## Perintah

```sh
python tes/test_kalimat.py                 # cek 25 kalimat
python tes/test_kalimat.py --cek           # cek jumlah stasiun rute terhadap peta
python fuzzy_stasiun.py "dari bnict ke sukarno hata"
python intent_slot.py "Pesan 2 tiket kereta bandara jam 16.30"
python daftar_stasiun.py --simpan
python tuning_fuzzy.py --transkrip transkrip_tuning.csv
```

## Status

- `AMBANG_DEFAULT = 80` di `fuzzy_stasiun.py` masih **sementara**. Angka ini diganti setelah `tuning_fuzzy.py` dijalankan dengan transkrip ASR rekaman K02, K06, K13, K19, dan K23.
- `tes/test_kalimat.py` memakai teks referensi, jadi hasil 100% di sana bukan akurasi sistem.
