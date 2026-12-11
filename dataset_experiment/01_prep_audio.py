import csv
from pathlib import Path
import re
import shutil
import subprocess
import wave

RAW_DIR = Path("Dataset_Raw")
CLEAN_DIR = Path("Dataset_Clean")
METADATA_PATH = Path("metadata.csv")
IGNORED_FILES = {".ds_store", "thumbs.db"}
PATTERN = re.compile(r"^(spk0[1-5])_(k(?:0[1-9]|1[0-9]|2[0-5]))_(normal|cepat)$")

SPEAKER_META = {
    "spk01": {"mic": "HP", "gender": "P"},
    "spk02": {"mic": "HP", "gender": "L"},
    "spk03": {"mic": "HP", "gender": "L"},
    "spk04": {"mic": "HP", "gender": "P"},
    "spk05": {"mic": "HP", "gender": "L"},
}

SENTENCES = {
    "K01": ("Tiket", "uji", "pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore"),
    "K02": ("Tiket", "tuning", "saya mau beli satu tiket kereta bandara ke bandara soekarno hatta untuk jam delapan pagi"),
    "K03": ("Tiket", "uji", "tolong pesankan tiga tiket kereta bandara dari bni city jam sembilan malam"),
    "K04": ("Tiket", "uji", "ada kereta bandara dari bni city ke soekarno hatta yang berangkat setelah jam dua siang tidak"),
    "K05": ("Tiket", "uji", "beli empat tiket kereta bandara ke soekarno hatta untuk keberangkatan jam tujuh malam"),
    "K06": ("Tiket", "tuning", "saya bawa koper besar mau pesan satu tiket kereta bandara jam enam pagi"),
    "K07": ("Tiket", "uji", "pesan dua tiket kereta bandara dari bni city jam sebelas siang dan bayar pakai qris"),
    "K08": ("Tiket", "uji", "kereta bandara paling pagi dari bni city ke soekarno hatta jam berapa mau pesan satu tiket"),
    "K09": ("Tiket", "uji", "pesan tiga tiket kereta bandara dari bni city ke soekarno hatta jam sembilan pagi"),
    "K10": ("Tiket", "uji", "tolong booking dua tiket kereta bandara dari bni city jam tiga sore"),
    "K11": ("Rute", "uji", "dari dukuh atas mau ke bogor naik krl transit di mana dan tarifnya berapa"),
    "K12": ("Rute", "uji", "kalau mau ke bekasi dari dukuh atas naik lrt atau krl yang lebih cepat"),
    "K13": ("Rute", "tuning", "dari bni city ke serpong naik krl transit di stasiun mana dan berapa lama"),
    "K14": ("Rute", "uji", "saya mau ke stasiun halim dari dukuh atas naik lrt jabodebek tarifnya berapa"),
    "K15": ("Rute", "uji", "dari dukuh atas ke grand indonesia naik mrt turun di stasiun mana"),
    "K16": ("Rute", "uji", "mau ke stasiun sudirman dari bni city jalan kaki atau naik krl"),
    "K17": ("Rute", "uji", "dari dukuh atas ke tangerang naik krl harus transit di stasiun mana"),
    "K18": ("Rute", "uji", "tarif lrt dari dukuh atas ke harjamukti berapa dan berapa lama perjalanannya"),
    "K19": ("Rute", "tuning", "dari dukuh atas ke stasiun lebak bulus naik mrt harus transit tidak"),
    "K20": ("Rute", "uji", "mau transfer dari mrt dukuh atas ke lrt jabodebek jalan kakinya berapa menit"),
    "K21": ("Panjang", "uji", "saya mau pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore dan setelah itu tanya kereta bandara terakhir dari bandara ke bni city jam berapa"),
    "K22": ("Panjang", "uji", "tolong carikan rute dari dukuh atas ke blok m naik mrt dan sekalian tanya tarifnya lalu pesan satu tiket kereta bandara untuk jam delapan malam"),
    "K23": ("Panjang", "tuning", "saya baru sampai di dukuh atas bawa dua koper mau ke bandara soekarno hatta naik kereta bandara jam berapa yang paling dekat dan berapa tarifnya"),
    "K24": ("Panjang", "uji", "kalau dari dukuh atas ke bekasi naik lrt tarifnya berapa dan kalau mau ke depok naik krl transitnya di mana tolong jelaskan sekalian"),
    "K25": ("Panjang", "uji", "saya baru turun dari mrt di dukuh atas mau beli tiket kereta bandara dua orang jam enam sore terus tanya juga kalau mau ke stasiun manggarai naik krl tarifnya berapa"),
}


def convert_to_wav(src: Path, dst: Path) -> tuple[bool, str]:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(dst),
    ]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        return False, result.stderr.strip().splitlines()[-1] if result.stderr else "Unknown FFmpeg error"
    return True, ""


def inspect_wav(wav_path: Path) -> tuple[int, int, int, float]:
    with wave.open(str(wav_path), "rb") as w:
        sample_rate = w.getframerate()
        channels = w.getnchannels()
        bit_depth = w.getsampwidth() * 8
        duration = w.getnframes() / sample_rate
    return sample_rate, channels, bit_depth, round(duration, 2)


def prep_audio(raw_dir: Path, clean_dir: Path, metadata_path: Path):
    if shutil.which("ffmpeg") is None:
        print("FFmpeg tidak terdeteksi!")
        return

    if not raw_dir.exists():
        print(f"Folder '{raw_dir}' tidak ditemukan.")
        return

    clean_dir.mkdir(parents=True, exist_ok=True)

    raw_files = [
        p for p in sorted(raw_dir.rglob("*"))
        if p.is_file() and p.name.lower() not in IGNORED_FILES
    ]

    rows = []
    failed_files = []
    invalid_format = []
    duration_warnings = []

    for src in raw_files:
        match = PATTERN.match(src.stem)
        if not match:
            continue

        spk, sid_lower, kondisi = match.groups()
        sid = sid_lower.upper()
        out_name = f"{spk}_{sid_lower}_{kondisi}.wav"
        dst = clean_dir / out_name

        ok, err = convert_to_wav(src, dst)
        if not ok:
            failed_files.append((src.name, err))
            continue

        sr, ch, bits, dur = inspect_wav(dst)
        if (sr, ch, bits) != (16000, 1, 16):
            invalid_format.append((out_name, sr, ch, bits))

        jenis, split, ground_truth = SENTENCES[sid]
        meta = SPEAKER_META[spk]

        max_dur = 26.0 if jenis == "Panjang" else 15.0
        if dur < 1.5 or dur > max_dur:
            duration_warnings.append((out_name, jenis, dur))

        rows.append({
            "file": out_name,
            "speaker_id": spk,
            "sentence_id": sid,
            "jenis": jenis,
            "kondisi": kondisi,
            "split": split,
            "ground_truth": ground_truth,
            "durasi_detik": dur,
            "perangkat_mic": meta["mic"],
            "gender": meta["gender"],
        })

    rows.sort(key=lambda r: (r["speaker_id"], r["sentence_id"], r["kondisi"]))

    fieldnames = [
        "file",
        "speaker_id",
        "sentence_id",
        "jenis",
        "kondisi",
        "split",
        "ground_truth",
        "durasi_detik",
        "perangkat_mic",
        "gender",
    ]
    with metadata_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    durations = [r["durasi_detik"] for r in rows]
    print(f"Output folder  : {clean_dir.resolve()}")
    print(f"Metadata CSV   : {metadata_path.resolve()}")
    print(f"Berhasil       : {len(rows)}/{len(raw_files)} file")
    if durations:
        print(f"Durasi         : min {min(durations):.2f}s | avg {sum(durations)/len(durations):.2f}s | max {max(durations):.2f}s")
        print(f"Total audio    : {sum(durations)/60:.2f} menit")

    if failed_files:
        print(f"\n[!] GAGAL KONVERSI ({len(failed_files)} file):")
        for name, err in failed_files:
            print(f"  - {name}: {err}")

    if invalid_format:
        print(f"\n[!] FORMAT WAV TIDAK SESUAI ({len(invalid_format)} file):")
        for name, sr, ch, bits in invalid_format:
            print(f"  - {name}: {sr} Hz, {ch} ch, {bits}-bit")

    if duration_warnings:
        print(f"\n[!] CEK DURASI ({len(duration_warnings)} file):")
        for name, jenis, dur in duration_warnings:
            print(f"  - {name} ({jenis}): {dur:.2f}s")

    if not failed_files and not invalid_format:
        print("\nSemua file sudah 16 kHz, mono, 16-bit wav & metadata.csv!")


prep_audio(RAW_DIR, CLEAN_DIR, METADATA_PATH)