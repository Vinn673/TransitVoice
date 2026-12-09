# RailTalk

RailTalk adalah prototipe layanan mandiri berbasis suara untuk penumpang di hub Dukuh Atas dan BNI City. Pengguna dapat bertanya tentang rute KRL, MRT, dan LRT atau mencoba pemesanan tiket KA Bandara. Kiosk berjalan di browser desktop. Jadwal, tarif, QR, pembayaran, cetak, dan pengiriman tiket pada alur demo bersifat simulasi.

## Persiapan di Windows

Siapkan Git, Node.js 20.19+ pada seri 20 atau Node.js 22.12 ke atas, dan Python 3.10. Panduan ini memakai **Command Prompt (CMD)** dan sudah diuji dengan Python 3.10. Gunakan browser desktop dengan akses mikrofon, misalnya Chrome.

Clone repo dari folder tempat menyimpan proyek, lalu masuk ke folder hasil clone.

```cmd
git clone https://github.com/Vinn673/TransitVoice.git
cd TransitVoice
```

Jika repo sudah di-clone, buka folder yang sama dan ambil versi terbaru dari branch yang hendak diuji. Untuk menguji PR integrasi sebelum masuk ke `main`, jalankan `git fetch origin` lalu `git switch --track origin/feature/fix-integrasi-asr` jika branch tersebut belum ada secara lokal.

Jalankan langkah selanjutnya dari root repo, yaitu folder yang berisi `package.json`, `asr/`, dan `logic/`.

### Pasang dependensi dan model sekali per laptop

```cmd
node --version
python --version
npm ci
python -m venv asr\.venv
asr\.venv\Scripts\python.exe -m pip install -r asr/requirements.txt -r logic/requirements.txt
asr\.venv\Scripts\python.exe -m piper.download_voices id_ID-news_tts-medium --download-dir asr/voices
```

Jika `python --version` menunjukkan versi lain, gunakan executable Python 3.10 untuk membuat virtual environment. Misalnya, pakai `py -3.10 -m venv asr\.venv` jika Python Launcher tersedia. Perintah berikutnya tetap memakai Python dari `asr\.venv`.

Unduhan Piper menyimpan model suara Indonesia dan file konfigurasinya di `asr/voices/`. Model Whisper `small` diunduh otomatis saat backend pertama kali dijalankan dalam mode live, sekitar **486 MB**. Koneksi internet diperlukan untuk unduhan awal.

### Atur alamat frontend

Buat file **`.env.local`** di root proyek. Di CMD, kamu bisa membukanya dengan `notepad .env.local`. Simpan dengan nama persis `.env.local` dan isi:

```env
VITE_ASR_WS_URL=ws://127.0.0.1:8000/ws/asr
VITE_TTS_URL=http://127.0.0.1:8000/tts
```

Kedua alamat menunjuk ke backend di laptop yang sama. Git mengabaikan `.env.local`, `asr/.venv/`, dan model suara di `asr/voices/`, jadi setiap laptop menyiapkannya sendiri. Restart Vite setelah mengubah `.env.local`.

## Menjalankan RailTalk

Buka dua jendela CMD dari root proyek.

### Terminal 1 — Backend live

```cmd
asr\.venv\Scripts\python.exe -m asr.server --voice asr\voices\id_ID-news_tts-medium.onnx
```

Tunggu sampai terminal menampilkan **Model siap** dan **Uvicorn running on http://127.0.0.1:8000**. Biarkan terminal ini tetap terbuka. Kamu juga bisa membuka [status backend](http://127.0.0.1:8000/health). Nilai `"mock": false` menunjukkan bahwa backend menggunakan Whisper. Piper memuat model suaranya saat pertama kali menerima permintaan balasan suara.

### Terminal 2 — Frontend

```cmd
npm run dev
```

Buka alamat **Local** yang ditampilkan Vite, biasanya [http://localhost:5173/](http://localhost:5173/). Izinkan akses mikrofon saat browser memintanya.

### Uji alur dari suara ke jawaban

1. Pilih **Tanya rute transit** dan tekan **Mulai panggilan**. Setelah frontend tersambung, label kiosk menampilkan **ASR live**.
2. Ucapkan *“Dari Stasiun Dukuh Atas mau ke Bogor, transit di mana?”*, lalu klik **Selesai bicara**. Tunggu sampai transkrip final tampil.
3. Periksa hasilnya. Untuk menguji koreksi, klik **Edit teks** dan ketik `Dari Dukuh Atas ke Halim`.
4. Klik **Konfirmasi & lanjut**. Kartu hasil harus mengikuti teks yang dikonfirmasi. Jika kamu mengeditnya ke Halim, kartu harus menampilkan Halim.
5. Piper membacakan jawaban setelah konfirmasi. Jika browser meminta interaksi untuk memulai audio, gunakan tombol **Dengarkan jawaban**.

Untuk melihat transkrip parsial, ucapkan pertanyaan yang cukup panjang sebelum menekan **Selesai bicara**. Buka kiosk dengan `?debug=1` untuk melihat Latency/RTF yang diterima dari backend.

## Mode pengujian

| Mode | Cara menjalankan | Yang bisa diuji |
| --- | --- | --- |
| **Live** | Jalankan dua terminal seperti di atas. | Pengenalan ucapan Whisper, koreksi transkrip, hasil rute atau tiket, dan balasan Piper. |
| **Backend mock** | Hentikan backend dengan `Ctrl+C`, lalu jalankan perintah di bawah. Frontend tetap memakai `.env.local` yang sama. | Koneksi WebSocket, alur koreksi teks, hasil dari logika backend, dan suara Piper. |
| **Demo UI** | Kosongkan `VITE_ASR_WS_URL` dan `VITE_TTS_URL` di `.env.local`, lalu restart Vite. | Tampilan kiosk dan alur simulasi tanpa server Python. |

Perintah backend mock:

```cmd
asr\.venv\Scripts\python.exe -m asr.server --mock --voice asr\voices\id_ID-news_tts-medium.onnx
```

Di mode mock, transkrip berbentuk `[mock] ucapan … detik`. Klik **Edit teks** dan ganti dengan pertanyaan lengkap seperti `Dari Dukuh Atas ke Halim` sebelum konfirmasi. Metrik mock berguna untuk menguji koneksi dan tampilan, sedangkan evaluasi performa ASR memakai mode live.

Untuk uji tiket, coba pertanyaan *“Pesan dua tiket kereta bandara dari BNI City ke Soekarno Hatta jam setengah lima sore.”* Setelah kartu dan QR simulasi tampil, **Saya sudah bayar** membuka verifikasi simulasi, lalu pengguna bisa memilih cetak atau kirim simulasi. **Selesai** menutup sesi.

| Parameter URL | Fungsi |
| --- | --- |
| `?debug=1` | Membuka **Status sistem**. Metrik yang belum tersedia tampil sebagai `-`. |
| `?pay=fail` | Memulai demo dengan verifikasi pembayaran gagal. Ubah lewat panel untuk mencoba lagi. |
| `?idle=off` | Mematikan reset setelah 60 detik tanpa interaksi. Hitung mundur terima kasih tetap berjalan. |
| `?mode=uji` | Mengakhiri alur tiket di konfirmasi pesanan, sebelum pembayaran, cetak, atau kirim. |

## Jika ada kendala

| Gejala | Yang perlu dicek |
| --- | --- |
| Terminal masih di **Memuat faster-whisper small int8** | Tunggu unduhan pertama selesai. Peringatan Hugging Face soal symlink Windows atau login bisa muncul saat unduhan berjalan. Jika unduhan tampak tertahan, hentikan backend dengan `Ctrl+C`, jalankan `set HF_HUB_DISABLE_XET=1` di CMD yang sama, lalu jalankan ulang perintah backend. [Pengaturan Hugging Face](https://huggingface.co/docs/huggingface_hub/en/package_reference/environment_variables#hfhubdisablexet) |
| Kiosk menampilkan transkrip **Mock** | Hentikan backend mock dan jalankan perintah live tanpa `--mock`. |
| Kiosk tetap memakai demo atau WebSocket gagal tersambung | Cek [status backend](http://127.0.0.1:8000/health), nama file `.env.local`, dan nilai `VITE_ASR_WS_URL`. Restart Vite jika konfigurasi baru saja diubah. |
| Mikrofon tidak terbaca | Izinkan mikrofon pada pengaturan situs, pilih input yang benar, lalu mulai ulang panggilan. |
| Jawaban teks muncul tapi suara belum keluar | Cek `VITE_TTS_URL`, pastikan perintah backend menyertakan `--voice` yang benar, lalu lihat status di kotak jawaban. Gunakan **Dengarkan jawaban** jika autoplay diblokir. |

## Build dan lokasi kode

```cmd
npm run build
npm run preview
```

| Lokasi | Isi |
| --- | --- |
| [index.html](index.html), [src/kiosk/](src/kiosk/) | UI kiosk, transkrip, konfirmasi, kartu hasil, dan checkout simulasi. |
| [src/services/](src/services/) | Klien WebSocket, klien TTS, dan data demo. |
| [asr/server.py](asr/server.py) | Backend FastAPI yang melayani `/health`, `/ws/asr`, dan `/tts`. |
| [logic/](logic/) | Pengenalan maksud, detail permintaan, dan pencarian jawaban rute atau tiket. |
| [recorder.html](recorder.html) | Perekam cadangan melalui Vite dev server. |
| [PRODUCT.md](PRODUCT.md) | Konteks produk dan pembagian lingkup tim. |

## Alur integrasi

Frontend mengirim audio PCM signed 16-bit little-endian, mono, 16 kHz ke `/ws/asr`. Setelah **Selesai bicara**, kiosk menunggu transkrip final dan pesan `stopped`. Saat pengguna mengonfirmasi, frontend mengirim `{"type":"query","query_id":1,"text":"..."}`. Server menjalankan logika rute atau tiket dan mengembalikan ID yang sama sehingga UI memilih jawaban untuk pertanyaan yang dikonfirmasi. Frontend memanggil `POST /tts` dengan teks jawaban dan memutar audio WAV yang dikembalikan Piper.
