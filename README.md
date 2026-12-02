# TransitVoice

TransitVoice adalah prototipe kiosk suara desktop untuk hub Dukuh Atas dan BNI City. Kiosk memperagakan panduan rute KRL, MRT, dan LRT serta pemesanan tiket KA Bandara dengan QR simulasi. Frontend memakai HTML, CSS, JavaScript, dan Vite.

## Jalankan di laptop

Gunakan Node.js 20.19+ pada seri 20 atau Node.js 22.12 ke atas. Jalankan dari folder proyek.

```sh
npm ci
npm run dev
```

Buka [kiosk di localhost](http://localhost:5173/) atau gunakan alamat yang ditampilkan Vite. Di menu **Contoh simulasi**, pilih skenario rute, tiket, atau keduanya. Klik **Mulai bicara**, lalu **Selesai bicara** untuk melihat hasil. Jika akses mikrofon gagal, pilih **Coba tanpa mikrofon**.

Untuk membuat dan memeriksa build produksi kiosk, jalankan:

```sh
npm run build
npm run preview
```

## Status demo

Mikrofon browser dan indikator level suara bekerja di demo. Transkrip dan jawaban masih berasal dari data contoh. Jadwal, tarif, dan QR checkout juga berlabel simulasi. Latency dan RTF aktual tersedia setelah aplikasi terintegrasi dengan ASR lokal. Tim merekam dataset dari HP masing-masing.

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

Uji integrasi dengan ucapan panjang. Transkrip parsial harus tampil dan berubah ketika pengguna masih bicara.
