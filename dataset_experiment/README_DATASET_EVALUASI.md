# RailTalk — Modul Dataset & Evaluasi (`dataset_experiment`)

Folder ini berisi seluruh skrip persiapan dataset audio, pencampuran noise (E1), normalisasi teks, eksekusi eksperimen ASR/NLU, hingga pembuatan tabel dan grafik analisis untuk proyek RailTalk.

---

## 1. Prasyarat (*Requirements*)

- **Python 3.10+**
- **FFmpeg** (terpasang di *system PATH*, verifikasi dengan `ffmpeg -version`)
- Library Python:
  - Tahap persiapan data (`00`–`03`): `numpy`
  - Tahap uji & eksperimen (`04`–`05`): `faster-whisper==1.2.1`, `av<19`, `torch`, `transformers`, `rapidfuzz`, `jiwer`
  - Tahap analisis & grafik (`06`): `pandas`, `matplotlib`

Perintah instalasi lengkap:

```powershell
pip install numpy faster-whisper==1.2.1 "av<19" torch transformers rapidfuzz jiwer pandas matplotlib
```

*(Opsional di Windows)* Jika ruang penyimpanan drive `C:` terbatas saat mengunduh bobot model Whisper dan Wav2Vec 2.0 (~1,7 GB), arahkan cache Hugging Face ke drive lain terlebih dahulu:

```powershell
$env:HF_HOME = "D:\hf_cache"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
```

---

## 2. Struktur Folder & File

```text
dataset_experiment/
├── Dataset_Raw/                # [Arsip] 175 rekaman mentah (.mp3, .mp4, .wav, .m4a)
├── Dataset_Clean/              # [Output 01] 175 file .wav standar (16 kHz, mono, 16-bit PCM)
├── Noise_Raw/                  # [Arsip] Audio ambient asli (noise1.mp3 stasiun, noise2.mp3 babble)
├── Noise_Clean/                # [Output 02] noise_station.wav & noise_babble.wav (16 kHz, mono)
├── Dataset_Noise/              # [Output 02] 400 file .wav E1 (station & babble pada SNR 15 dB & 5 dB)
│
├── metadata.csv                # [Output 01] Metadata 175 file bersih (normal + cepat, tuning + uji)
├── metadata_e1.csv             # [Output 02] Metadata 400 file noise E1 (dengan noise_offset_sec)
├── metadata_all.csv            # [Output 02] Gabungan lengkap 575 file dataset
│
├── 00_audit_dataset.py         # Cek kelengkapan 175 file, format nama, duplikat, dan ekstensi
├── 01_prep_audio.py            # Konversi massal FFmpeg ke WAV 16 kHz mono + generate metadata.csv
├── 02_noise_mixer.py           # Pencampuran noise E1 (SNR 15 dB & 5 dB, seed=42) + metadata_all.csv
├── normalizer.py               # Modul normalisasi teks (huruf kecil, tanda baca, angka/jam -> kata)
├── 03_test_normalizer.py       # Unit test normalizer.py & cek konsistensi ground truth metadata.csv
├── 04_tes_jiwer.py             # Uji metrik JiWER, sanity check gold label O3, & smoke test 1 audio
├── 05_run_experiments.py       # Eksekusi 12 skenario eksperimen (auto-save & resume)
├── 06_analysis_and_plots.py    # Pembuatan 6 tabel rekap CSV dan 5 grafik 300 DPI
│
└── results/                    # [Output 05 & 06]
    ├── experiment_results.csv  # Hasil detail per file audio (1.150 baris)
    ├── experiment_summary.csv  # Ringkasan metrik per skenario (12 skenario)
    ├── plots/                  # 5 grafik evaluasi 300 DPI (.png)
    └── tables/                 # 6 tabel siap pakai untuk laporan (.csv)
```

---

## 3. Alur & Cara Menjalankan Skrip

Jalankan skrip secara berurutan sesuai tahapan berikut:

### 1. `00_audit_dataset.py`
- **Fungsi:** Memastikan seluruh rekaman di `Dataset_Raw/` berjumlah tepat 175 file (5 speaker x 25 normal + 10 cepat), mematuhi format nama `spkXX_kYY_kondisi`, bebas file kosong 0 byte, dan bebas duplikat beda ekstensi.
- **Jalankan:** `python 00_audit_dataset.py`

### 2. `01_prep_audio.py`
- **Fungsi:** Mengonversi 175 file di `Dataset_Raw/` menggunakan FFmpeg (`-vn -acodec pcm_s16le -ar 16000 -ac 1`) ke `Dataset_Clean/`, memverifikasi header WAV (16 kHz, mono, 16-bit), menghitung durasi, dan membuat `metadata.csv`.
- **Jalankan:** `python 01_prep_audio.py`

### 3. `02_noise_mixer.py`
- **Fungsi:** Mengonversi `noise1.mp3` (*station*) dan `noise2.mp3` (*babble*) ke WAV 16 kHz mono, lalu mencampurkannya ke 100 file Baseline Uji (`kondisi == "normal"` dan `split == "uji"`) pada SNR 15 dB dan SNR 5 dB (total 400 file baru).
- **Catatan Metodologi:**
  - Menggunakan `SEED = 42` agar *random offset* dapat direproduksi ulang.
  - Pasangan 15 dB dan 5 dB untuk file dan jenis noise yang sama memakai potongan detik (*offset*) yang sama persis.
  - Dilengkapi pengaman anti-*clipping* (peak > 0.99 otomatis di-rescale tanpa mengubah rasio SNR).
- **Jalankan:** `python 02_noise_mixer.py`

### 4. `normalizer.py` & `03_test_normalizer.py`
- **Fungsi:** Menyediakan fungsi `normalize_text(text)` untuk menyamakan format ortografi sebelum evaluasi WER/CER (huruf kecil, hapus tanda baca, konversi jam seperti `16.30` -> `setengah lima`, angka digit -> kata Indonesia, dan penyatuan singkatan domain seperti `B.N.I.` -> `bni`). Normalizer sengaja tidak mengoreksi salah eja fonetik nama stasiun agar perbandingan Baseline terhadap E3a/E3b tetap adil.
- **Jalankan Test:** `python 03_test_normalizer.py`

### 5. `04_tes_jiwer.py`
- **Fungsi:** Melakukan tiga pengecekan sebelum eksperimen penuh: (1) uji perhitungan WER, CER, dan *edit distance* (S/D/I/N) dengan JiWER termasuk kasus teks kosong, (2) *sanity check* 25 kalimat bersih terhadap `logic/04_gold_label.json`, dan (3) *smoke test* 1 file audio nyata (`spk01_k01_normal.wav`) melewati jalur Whisper, Prompt, RapidFuzz, dan Wav2Vec 2.0.
- **Jalankan:** `python 04_tes_jiwer.py`

### 6. `05_run_experiments.py`
- **Fungsi:** Menjalankan seluruh 12 skenario evaluasi pada data uji (`split == "uji"`, total 1.150 baris evaluasi; data `tuning` dilewati untuk mencegah kebocoran data):
  - **Baseline & Adaptasi Domain (E3):** `baseline`, `e3b_fuzzy`, `e3a_prompt`, `e3c_prompt_fuzzy` (masing-masing 100 file).
  - **Bicara Cepat (E2):** `e2_cepat` (50 file, 10 ID kalimat berpasangan).
  - **Uji Kebisingan (E1):** `e1_station_snr15`, `e1_station_snr5`, `e1_babble_snr15`, `e1_babble_snr5` (masing-masing 100 file).
  - **Perbandingan Model:** `wav2vec_baseline`, `wav2vec_station_snr5`, `wav2vec_babble_snr5` (masing-masing 100 file).
- **Konfigurasi:** Menggunakan parameter streaming aplikasi (`beam_size=1`, `end_silence_ms=700`, `partial_every_s=1.0`, `fallback_whole=False`). Dilengkapi fitur *auto-save* per baris dan *auto-resume* (aman dijeda dengan `Ctrl + C` dan dilanjutkan kembali).
- **Output:** `results/experiment_results.csv` dan `results/experiment_summary.csv`.
- **Jalankan:** `python 05_run_experiments.py`

### 7. `06_analysis_and_plots.py`
- **Fungsi:** Membaca `results/experiment_results.csv` secara otomatis (tanpa nilai *hardcoded*) untuk menghasilkan 6 tabel evaluasi di `results/tables/` (ringkasan lengkap, duel model, perbandingan berpasangan E2, breakdown per speaker, breakdown per jenis kalimat, dan contoh kasus *error analysis*) serta 5 grafik 300 DPI di `results/plots/`.
- **Jalankan:** `python 06_analysis_and_plots.py`

---

## 4. Referensi Pustaka Open-Source

- **FFmpeg** — Konversi dan standardisasi audio: https://ffmpeg.org/documentation.html
- **JiWER** — Evaluasi WER, CER, dan *edit distance* (`process_words`, `cer`, `visualize_alignment`): https://github.com/jitsi/jiwer
- **faster-whisper** — Inferensi lokal Whisper (CTranslate2): https://github.com/SYSTRAN/faster-whisper
- **Hugging Face Transformers (Wav2Vec 2.0 CTC)** — Model pembanding Bahasa Indonesia (`indonesian-nlp/wav2vec2-large-xlsr-indonesian`): https://huggingface.co/docs/transformers/model_doc/wav2vec2
- **RapidFuzz** — Pencocokan *fuzzy string* untuk koreksi nama stasiun (modul `logic/`): https://github.com/rapidfuzz/RapidFuzz
- **Pandas & Matplotlib** — Pengolahan tabel rekap dan pembuatan grafik 300 DPI: https://pandas.pydata.org/docs/ dan https://matplotlib.org/stable/