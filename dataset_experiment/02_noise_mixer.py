import csv
from pathlib import Path
import shutil
import subprocess
import wave
import numpy as np

CLEAN_DIR = Path("Dataset_Clean")
NOISE_RAW_DIR = Path("Noise_Raw")
NOISE_CLEAN_DIR = Path("Noise_Clean")
NOISE_OUT_DIR = Path("Dataset_Noise")
METADATA_IN = Path("metadata.csv")
METADATA_E1 = Path("metadata_e1.csv")
METADATA_ALL = Path("metadata_all.csv")

SAMPLE_RATE = 16000
SEED = 42
SNR_LEVELS = [15, 5]
MIN_NOISE_RMS = 1e-4

NOISE_SOURCES = {
    "station": "noise1.mp3",
    "babble": "noise2.mp3",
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
        str(SAMPLE_RATE),
        "-ac",
        "1",
        str(dst),
    ]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        return False, result.stderr.strip().splitlines()[-1] if result.stderr else "Unknown FFmpeg error"
    return True, ""


def read_wav(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as w:
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768.0


def write_wav(wav_path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE):
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())


def compute_rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(samples ** 2)))


def pick_noise_segment(noise: np.ndarray, length: int, rng: np.random.Generator) -> tuple[int, np.ndarray]:
    max_start = len(noise) - length
    if max_start < 0:
        raise ValueError("Durasi file noise lebih pendek dari audio ucapan.")

    start = 0
    segment = noise[:length]
    for _ in range(50):
        start = int(rng.integers(0, max_start + 1))
        segment = noise[start : start + length]
        if compute_rms(segment) >= MIN_NOISE_RMS:
            return start, segment
    return start, segment


def mix_at_snr(signal: np.ndarray, noise_seg: np.ndarray, snr_db: int) -> tuple[np.ndarray, bool]:
    sig_rms = compute_rms(signal)
    noise_rms = compute_rms(noise_seg)
    target_noise_rms = sig_rms / (10 ** (snr_db / 20))
    scaled_noise = noise_seg * (target_noise_rms / noise_rms)
    mixed = signal + scaled_noise

    peak = float(np.max(np.abs(mixed)))
    peak_scaled = False
    if peak > 0.99:
        mixed = mixed * (0.99 / peak)
        peak_scaled = True

    return mixed, peak_scaled


def generate_noisy_dataset():
    if shutil.which("ffmpeg") is None:
        print("FFmpeg belum terdeteksi.")
        return

    if not METADATA_IN.exists():
        print(f"File '{METADATA_IN}' tidak ditemukan.")
        return

    NOISE_CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    NOISE_OUT_DIR.mkdir(parents=True, exist_ok=True)

    noise_arrays = {}
    for noise_type, filename in NOISE_SOURCES.items():
        raw_noise = NOISE_RAW_DIR / filename
        if not raw_noise.exists():
            print(f"File noise '{raw_noise}' tidak ditemukan.")
            return

        clean_noise = NOISE_CLEAN_DIR / f"noise_{noise_type}.wav"
        ok, err = convert_to_wav(raw_noise, clean_noise)
        if not ok:
            print(f"Gagal convert {raw_noise.name}: {err}")
            return
        noise_arrays[noise_type] = read_wav(clean_noise)

    with METADATA_IN.open("r", encoding="utf-8") as f:
        base_rows = list(csv.DictReader(f))

    test_normal_rows = [
        r for r in base_rows
        if r["kondisi"] == "normal" and r["split"] == "uji"
    ]

    rng = np.random.default_rng(SEED)
    e1_rows = []
    peak_scaled_count = 0

    for row in test_normal_rows:
        sig_path = CLEAN_DIR / row["file"]
        signal = read_wav(sig_path)
        spk = row["speaker_id"]
        sid_lower = row["sentence_id"].lower()

        for noise_type, noise_arr in noise_arrays.items():
            start_idx, noise_seg = pick_noise_segment(noise_arr, len(signal), rng)
            offset_sec = round(start_idx / SAMPLE_RATE, 2)

            for snr_db in SNR_LEVELS:
                mixed, was_scaled = mix_at_snr(signal, noise_seg, snr_db)
                if was_scaled:
                    peak_scaled_count += 1

                out_name = f"{spk}_{sid_lower}_{noise_type}_snr{snr_db}.wav"
                write_wav(NOISE_OUT_DIR / out_name, mixed)

                e1_rows.append({
                    "file": out_name,
                    "folder": NOISE_OUT_DIR.name,
                    "speaker_id": spk,
                    "sentence_id": row["sentence_id"],
                    "jenis": row["jenis"],
                    "kondisi": f"{noise_type}_snr{snr_db}",
                    "split": row["split"],
                    "ground_truth": row["ground_truth"],
                    "durasi_detik": row["durasi_detik"],
                    "perangkat_mic": row["perangkat_mic"],
                    "gender": row["gender"],
                    "noise_type": noise_type,
                    "snr_db": snr_db,
                    "noise_offset_sec": offset_sec,
                })

    fieldnames = [
        "file",
        "folder",
        "speaker_id",
        "sentence_id",
        "jenis",
        "kondisi",
        "split",
        "ground_truth",
        "durasi_detik",
        "perangkat_mic",
        "gender",
        "noise_type",
        "snr_db",
        "noise_offset_sec",
    ]

    with METADATA_E1.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(e1_rows)

    all_rows = []
    for row in base_rows:
        all_rows.append({
            "file": row["file"],
            "folder": CLEAN_DIR.name,
            "speaker_id": row["speaker_id"],
            "sentence_id": row["sentence_id"],
            "jenis": row["jenis"],
            "kondisi": row["kondisi"],
            "split": row["split"],
            "ground_truth": row["ground_truth"],
            "durasi_detik": row["durasi_detik"],
            "perangkat_mic": row["perangkat_mic"],
            "gender": row["gender"],
            "noise_type": "none",
            "snr_db": "",
            "noise_offset_sec": "",
        })
    all_rows.extend(e1_rows)

    with METADATA_ALL.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"Noise bersih   : {NOISE_CLEAN_DIR.resolve()}")
    print(f"Output audio   : {NOISE_OUT_DIR.resolve()}")
    print(f"Baseline uji   : {len(test_normal_rows)} file")
    print(f"Total E1 baru  : {len(e1_rows)}")
    print(f"Peak rescaled  : {peak_scaled_count} file")
    print(f"Metadata E1    : {METADATA_E1.resolve()} ({len(e1_rows)} baris)")
    print(f"Metadata All   : {METADATA_ALL.resolve()} ({len(all_rows)} baris)")


generate_noisy_dataset()