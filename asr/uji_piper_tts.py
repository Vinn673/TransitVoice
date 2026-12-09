import argparse
import csv
import os
import time
import wave

KALIMAT_UJI = [
    "Tiket kereta bandara dua orang dari BNI City ke Soekarno Hatta pukul lima sore sudah dipesan.",
    "Dari Dukuh Atas ke Bogor naik KRL, transit di Manggarai, tarif sekitar enam ribu rupiah.",
    "Mohon ulangi, saya tidak mendengar tujuan Anda dengan jelas.",
    "Pembayaran menggunakan QRIS, silahkan pindai kode di layar.",
    "Dari MRT Dukuh Atas ke LRT Jabodetabek berjalan kaki sekitar lima menit.",
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="voices/id_ID-news_tts-medium.onnx")
    ap.add_argument("--teks", nargs="*", help="teks sendiri (default: 5 kalimat contoh kiosk)")
    ap.add_argument("--out", default="tts_out")
    args = ap.parse_args()

    from piper import PiperVoice

    if not os.path.exists(args.voice):
        raise SystemExit(
            f"Voice tidak ditemukan: {args.voice}\n"
            "Download dulu: python -m piper.download_voices id_ID-news_tts-medium --download-dir voices"
        )
    os.makedirs(args.out, exist_ok=True)

    t0 = time.perf_counter()
    voice = PiperVoice.load(args.voice)
    print(f"load voice: {time.perf_counter() - t0:.2f} s")

    teks_list = args.teks or KALIMAT_UJI
    # warm up
    with wave.open(os.path.join(args.out, "_warmup.wav"), "wb") as w:
        voice.synthesize_wav("tes", w)

    rows = []
    for i, teks in enumerate(teks_list, 1):
        path = os.path.join(args.out, f"tts_{i:02d}.wav")
        t0 = time.perf_counter()
        with wave.open(path, "wb") as w:
            voice.synthesize_wav(teks, w)
        proc = time.perf_counter() - t0
        with wave.open(path, "rb") as w:
            dur = w.getnframes() / w.getframerate()
        rows.append({"file": os.path.basename(path), "teks":teks,
                     "durasi_audio_s": round(dur, 2), "sintesis_s": round(proc, 2),
                     "rtf_tts": round(proc / dur, 3)})
        print(f"[{i}] audio {dur:.1f}s | sintesis {proc:.2f}s | RTF {proc/dur:.3f} | {teks}")

    os.remove(os.path.join(args.out, "_warmup.wav"))
    with open(os.path.join(args.out, "tts_hasil.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    print(f"\nSelesai. Dengarkan file di '{args.out}/'.")


if __name__ == "__main__":
    main()