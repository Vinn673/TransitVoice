# TransitVoice

TransitVoice adalah prototipe kiosk suara desktop untuk hub Dukuh Atas dan BNI City. Kiosk memperagakan panduan rute KRL, MRT, dan LRT serta pemesanan tiket KA Bandara dengan QR simulasi. Frontend memakai HTML, CSS, JavaScript, dan Vite.

## Jalankan di laptop

Gunakan Node.js 20.19+ pada seri 20 atau Node.js 22.12 ke atas. Jalankan dari folder proyek.

```sh
npm ci
npm run dev
```

Buka [kiosk di localhost](http://localhost:5173/) atau gunakan alamat yang ditampilkan Vite. Di menu **Layanan**, pilih skenario rute, tiket, atau keduanya. Klik **Mulai panggilan** (atau **Mulai bicara** pada skenario tiket), lalu **Selesai bicara**. Periksa transkrip. Kamu bisa mengeditnya atau mengucapkan ulang sebelum memilih **Konfirmasi & lanjut**. Setelah jawaban tampil, pilih **Tanya lagi** untuk melanjutkan. Jika akses mikrofon gagal, pilih **Coba tanpa mikrofon**.

Untuk membuat dan memeriksa build produksi kiosk, jalankan:

```sh
npm run build
npm run preview
```

## Status demo

Pada hasil tiket dengan QR, klik **Saya sudah bayar** untuk mengonfirmasi simulasi pembayaran. Kiosk membuka menu **Tiket saya** dan menyimpan tiket di browser yang dipakai.

Mikrofon browser dan indikator level suara bekerja di demo. Transkrip dan jawaban masih berasal dari data contoh. Untuk mencoba koreksi yang menghasilkan jawaban berbeda, pilih **Edit teks** dan ketik `Dari Dukuh Atas ke Halim`. Balasan suara diputar otomatis saat endpoint Piper sudah terhubung. Jika browser memblokir autoplay, tombol **Dengarkan jawaban** akan muncul. Jadwal, tarif, dan QR checkout juga berlabel simulasi. Latency dan RTF aktual tersedia setelah aplikasi terintegrasi dengan ASR lokal. Tim merekam dataset dari HP masing-masing.

## Lokasi kode

| File | Isi |
| --- | --- |
| [index.html](index.html) dan [src/kiosk/](src/kiosk/) | Tampilan, status mikrofon, transkrip, kartu rute, dan tiket |
| [src/shared/tokens.css](src/shared/tokens.css) dan [src/shared/base.css](src/shared/base.css) | Warna, tipografi, dan gaya bersama |
| [src/services/mock-data.js](src/services/mock-data.js) | Data skenario demo |
| [src/services/websocket.js](src/services/websocket.js) | Modul klien untuk integrasi ASR |
| [PRODUCT.md](PRODUCT.md) | Konteks produk dan batas pekerjaan tim |
| [recorder.html](recorder.html) | Perekam cadangan yang tersedia lewat Vite dev server, di luar build kiosk |

## Integrasi berikutnya

1. **Orang 1** menyediakan alamat WebSocket ASR lokal, format kiriman audio, dan contoh pesan transkrip parsial, transkrip final, serta metrik.
2. **Orang 2** menyambungkan sesi mikrofon ke klien WebSocket dan menampilkan respons ASR. Simpan alamat lokal di `.env.local` dengan nama `VITE_ASR_WS_URL` saat integrasi. Variabel ini hanya memberi alamat ke modul klien. Alur kiosk saat ini masih memakai data demo.
3. **Orang 3** menyediakan keluaran logika rute dan tiket. Frontend memakai keluaran itu untuk menampilkan hasil sesuai permintaan pengguna.
4. Untuk TTS, sepakati URL layanan Piper dengan tim backend. Frontend membaca `VITE_TTS_URL` dari `.env.local` dan mengirim `POST` dengan JSON `{ "text": "isi jawaban" }`. Endpoint mengembalikan audio WAV dengan `Content-Type: audio/wav`. Jika endpoint memakai origin yang berbeda, backend perlu mengizinkan origin kiosk lewat CORS. Restart Vite setelah mengganti variabel.

Uji integrasi dengan ucapan panjang. Transkrip parsial harus tampil dan berubah ketika pengguna masih bicara.
