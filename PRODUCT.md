# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Kiosk adalah website desktop landscape untuk layar laptop 1366×768 hingga 1920×1080. Pengguna memakai mouse dan keyboard. Kiosk juga diproyeksikan saat demo.

## Stack

HTML, CSS, dan JavaScript dengan Vite untuk frontend kiosk. Integrasi kiosk direncanakan melalui WebSocket ke backend Python/FastAPI dari Orang 1.

## Users

Pengguna utama TransitVoice adalah calon penumpang KA Bandara dan pengguna transit KRL, MRT, atau LRT di hub Dukuh Atas dan BNI City yang belum terbiasa dengan rute atau perpindahan antarmoda. Mereka perlu mencoba pemesanan tiket KA Bandara atau mencari rute, tarif simulasi, dan titik transit dengan mengucapkan pertanyaan dalam bahasa Indonesia.

Lima anggota tim merekam kalimat dataset dengan HP masing-masing dan menyerahkan rekamannya kepada Orang 4 untuk validasi dan eksperimen.

## Product Purpose

TransitVoice adalah prototipe kiosk suara untuk membantu pengguna mencari informasi perjalanan dan mencoba pemesanan tiket KA Bandara. Pengguna dapat melihat aplikasi menangkap ucapan mereka sebelum kalimat selesai, kemudian membaca ringkasan tiket simulasi atau panduan rute yang sesuai.

Keberhasilan proyek ditunjukkan oleh aplikasi real-time yang bisa dijalankan dan Technical Report yang menggabungkan ketepatan pengenalan ucapan, responsivitas, serta pengalaman pengguna sasaran.

## Positioning

TransitVoice menggabungkan transkripsi suara real-time dengan dua pekerjaan yang spesifik untuk hub Dukuh Atas dan BNI City, yaitu pemesanan tiket KA Bandara dalam simulasi dan pencarian rute transit antarmoda. Inferensi ASR berjalan secara lokal pada mesin demo.

## Operating Context

- **Kiosk.** Pengguna memulai sesi mikrofon, berbicara sambil melihat transkrip parsial diperbarui, lalu membaca transkrip final dan hasil tiket atau rute. Rencana teknis memakai mikrofon browser, WebSocket, Silero VAD, dan `faster-whisper` lokal. Orang 1 menangani ASR dan WebSocket. Orang 3 menangani intent, slot, dan basis pengetahuan JSON lokal. Orang 2 menangani frontend, visual, serta screenshot untuk laporan.
- **Rekaman dataset.** Setiap anggota merekam 25 kalimat normal dan 10 kalimat cepat lewat HP masing-masing. Gunakan satu file per kalimat dan ikuti pola nama `spkXX_kYY_kondisi.wav` untuk file akhir. Orang 4 memvalidasi dan, bila perlu, mengonversi rekaman ke WAV 16 kHz mono.
- **Uji teknis.** Rencana dataset memuat 175 rekaman mentah. Dari 125 rekaman normal, 25 dialokasikan untuk tuning dan 100 untuk baseline. Eksperimen yang direncanakan mencakup noise stasiun dan ucapan cepat. Form Submit meminta baseline, minimal satu kondisi eksperimen, WER, ukuran responsivitas, serta contoh dan analisis kesalahan transkripsi.
- **Uji pengguna.** Setelah uji internal, minimal lima peserta di luar tim yang sesuai profil target mencoba pesan tiket, tanya rute dan tarif, serta mengulang tugas dengan audio latar stasiun. Dokumentasikan observasi, rating, dan feedback. Hubungkan temuan pengguna dengan hasil WER, latency, dan analisis teknis.

## Capabilities and Constraints

- Prototipe frontend dapat memakai data dummy selama pengembangan. Untuk user testing dan penyerahan akhir, kiosk memakai audio mikrofon kontinu, inferensi ASR lokal, dan transkrip parsial yang muncul serta diperbarui saat pengguna masih berbicara.
- Jadwal, tarif, pemesanan, dan QR checkout memakai data simulasi yang diberi label jelas. Informasi rute berasal dari basis pengetahuan JSON lokal.
- Simpan rekaman di penyimpanan tim yang aksesnya terbatas. Minta persetujuan peserta sebelum merekam mereka.
- Deliverable resmi adalah aplikasi real-time yang bisa dijalankan dan Technical Report. Laporan menyertakan screenshot aplikasi, diagram arsitektur, contoh transkripsi, hasil eksperimen dan latency, hasil serta analisis feedback pengguna, AI Usage Log beserta verifikasi, dan AI Usage Declaration. Tenggat resmi mengikuti Exam Apps.
- **Keputusan tim yang masih terbuka.** Tanggal penyerahan WebSocket, code freeze, dan jendela user testing berbeda antar-PDF. Kontrak audio dan pesan WebSocket serta struktur keluaran untuk beberapa permintaan dalam satu ucapan masih perlu disepakati oleh Orang 1, 2, dan 3.

## Evidence on Hand

- **Form Submit Final Project Speech Recog (1).docx** menetapkan persyaratan aplikasi, evaluasi, bukti laporan, dan penggunaan AI.
- **Project Speech Recognition (1).pdf** memuat 25 kalimat rujukan, aturan perekaman, split tuning dan uji, template metadata, serta profil rekrutmen peserta.
- **Project Speech Recognition (2).pdf** memuat rencana arsitektur suara lokal, integrasi kiosk, pembagian peran, dan eksperimen.
- **Project Speech Recognition (3).pdf** memuat jadwal kerja, serah terima modul, serta contoh respons fungsi untuk integrasi. Nilai latency di contoh adalah ilustrasi format. Hasil pengukuran, screenshot aplikasi yang berjalan, dan feedback pengguna akan berasal dari pengujian aktual.

## Product Principles

- Pengguna dapat mengetahui apakah kiosk sedang mendengarkan, apa yang sudah tertangkap, dan kapan hasil siap.
- Jawaban membantu pengguna mengambil langkah perjalanan berikutnya. Rute menyebutkan stasiun, moda, dan titik transit yang relevan. Informasi simulasi diberi label jelas.
- Pengumpulan dataset dapat diulang dengan kalimat, nama file, format, dan pembagian data yang konsisten.
- Klaim akurasi, responsivitas, dan manfaat bagi pengguna didukung oleh pengujian yang dilaporkan.
