# RailTalk — Modul Dataset & Evaluasi

Dokumentasi ini menjelaskan alur persiapan dataset audio, pencampuran *noise* (E1), normalisasi teks, serta integrasi untuk eksperimen evaluasi ASR (*Word Error Rate*, *Character Error Rate*, *Latency*, *RTF*, dan *Intent/Slot Accuracy*).

---

## 1. Prasyarat (*Requirements*)
* **Python 3.10+**
* **FFmpeg** (terpasang di *system PATH*, cek dengan `ffmpeg -version`)
* Library Python:
  * Tahap persiapan data (`00`–`03`): `numpy`

---

## 2. Struktur Folder & File

```text
RailTalk/
├── Dataset_Raw/            # [Arsip] 175 rekaman mentah (.mp3, .mp4, .wav, .m4a)
├── Dataset_Clean/          # [Output 01] 175 file .wav standar (16 kHz, mono, 16-bit PCM)
├── Noise_Raw/              # [Arsip] Audio ambient asli (noise1.mp3 stasiun, noise2.mp3 bising orang)
├── Noise_Clean/            # [Output 02] noise_station.wav & noise_babble.wav (16 kHz, mono)
├── Dataset_Noise/          # [Output 02] 400 file .wav E1 (station & babble pada SNR 15 dB & 5 dB)
│
├── metadata.csv            # [Output 01] Metadata 175 file bersih (normal + cepat, tuning + uji)
├── metadata_e1.csv         # [Output 02] Metadata 400 file noise E1 (lengkap dengan noise_offset_sec)
├── metadata_all.csv        # [Output 02] Gabungan lengkap 575 file dataset
│
├── 00_audit_dataset.py     # Cek kelengkapan 175 file, format nama, duplikat, dan sebaran ekstensi
├── 01_prep_audio.py        # Konversi massal FFmpeg ke WAV 16 kHz mono + generate metadata.csv
├── 02_noise_mixer.py       # Pencampuran noise E1 (SNR 15 dB & 5 dB, seed=42) + metadata_all.csv
├── normalizer.py           # Modul normalisasi teks (huruf kecil, tanda baca, angka/jam -> kata)
└── 03_test_normalizer.py   # Unit test normalizer.py & cek konsistensi ground truth metadata.csv
```

---

## 3. Penjelasan & Cara Menjalankan Skrip

Jalankan skrip secara berurutan dari folder utama proyek:

### 1. `00_audit_dataset.py`
* **Fungsi:** Memastikan seluruh rekaman di `Dataset_Raw/` berjumlah tepat 175 file (5 speaker × 25 normal + 10 cepat), mematuhi format nama `spkXX_kYY_kondisi`, bebas file kosong 0 byte, dan bebas duplikat.
* **Jalankan:** `python 00_audit_dataset.py`

### 2. `01_prep_audio.py`
* **Fungsi:** Mengonversi seluruh 175 file di `Dataset_Raw/` menggunakan FFmpeg (`-vn -acodec pcm_s16le -ar 16000 -ac 1`) ke folder `Dataset_Clean/`, memverifikasi ulang *header* WAV (16 kHz, mono, 16-bit), menghitung durasi, dan membuat `metadata.csv`.
* **Jalankan:** `python 01_prep_audio.py`

### 3. `02_noise_mixer.py`
* **Fungsi:** Mengonversi `noise1.mp3` (*station*) dan `noise2.mp3` (*babble*) ke WAV 16 kHz mono, lalu mencampurkannya ke **100 file Baseline Uji** (`kondisi == "normal"` dan `split == "uji"`) pada **SNR 15 dB** dan **SNR 5 dB** (total **400 file baru**).
* **Catatan Metodologi:**
  * Menggunakan `SEED = 42` agar *random offset* 100% *reproducible*.
  * Pasangan 15 dB dan 5 dB untuk file & jenis noise yang sama menggunakan potongan detik (*offset*) yang sama persis.
  * Dilengkapi pengaman anti-*clipping* (peak > 0.99 otomatis di-rescale tanpa mengubah rasio SNR).
* **Jalankan:** `python 02_noise_mixer.py`

### 4. `normalizer.py` & `03_test_normalizer.py`
* **Fungsi:** Modul `normalizer.py` menyediakan fungsi `normalize_text(text)` untuk menyamakan format ortografi sebelum evaluasi WER/CER (huruf kecil, hapus tanda baca, konversi jam seperti `16.30` → `setengah lima`, angka digit → kata Indonesia, dan penyatuan singkatan domain seperti `B.N.I.` / `b n i` → `bni`).
* **Catatan:** Modul ini dapat langsung di-*import* oleh tim lain (`from normalizer import normalize_text`).
* **Jalankan Test:** `python 03_test_normalizer.py`

---
