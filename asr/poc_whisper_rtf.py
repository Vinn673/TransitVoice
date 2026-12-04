import argparse
import csv
import glob
import json
import os
import platform
import statistics
import subprocess
import sys
import time

SR = 16000

# Default sampel
DEFAULT_KEYS = [
    "k01_normal", "k11_normal", "k21_normal", "k25_normal",
    "k01_cepat", "k21_cepat"
]

# spek laptop
def cpu_name():
    try:
        system = platform.system()
        if system == "Windows":
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        if system == "Linux":
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        if system == "Darwin":
            return subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
    except Exception:
        pass
    return platform.processor() or "unknown"

def collect_specs(args):
    specs = {
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "cpu": cpu_name(),
        "cpu_logical_cores": os.cpu_count(),
        "python": sys.version.split()[0],
        "model": args.model,
        "device": args.device,
        "compute_type": args.compute,
        "cpu_threads_used": args.threads or "default",
        "beam_size": args.beam,
    }
    try:
        import psutil
        specs["cpu_physical_cores"] = psutil.cpu_count(logical=False)
        specs["ram_gb"] = round(psutil.virtual_memory().total / 1024**3, 1)
        batt = psutil.sensors_battery()
        if batt is not None:
            specs["charger_plugged"] = batt.power_plugged
    except Exception:
        specs["ram_gb"] = "install psutil untuk membaca RAM"

    try:
        import faster_whisper
        specs["faster_whisper"] = faster_whisper.__version__
    except Exception:
        pass

    try:
        import ctranslate2
        specs["ctranslate2"] = ctranslate2.__version__
    except Exception:
        pass
    return specs


# Transkripsi
def transcribe_full(model, audio, prompt, beam):
    t0 = time.perf_counter()
    segments, _info = model.transcribe(
        audio, language="id", beam_size = beam, initial_prompt=prompt,
        condition_on_previous_text = False
    )
    text = " ".join(s.text.strip() for s in segments)
    elapsed = time.perf_counter() - t0
    return text, elapsed

def simulate_streaming(model, audio, prompt, beam, step, max_window):
    total = len(audio) / SR
    step_times, first_partial_at, last_partial = [], None, ""
    t = step
    while t < total :
        end = int(t * SR)
        start = max(0, end - int(max_window * SR))
        text, dt = transcribe_full(model, audio[start:end], prompt, beam)
        step_times.append(dt)
        if first_partial_at is None and text.strip():
            first_partial_at = t + dt
        last_partial = text
        t += step

    final_text, final_dt = transcribe_full(model, audio, prompt, beam)
    return {
        "n_steps": len(step_times),
        "mean_step_s": statistics.mean(step_times) if step_times else 0.0,
        "max_step_s": max(step_times) if step_times else 0.0,
        "first_partial_at_s": first_partial_at,
        "finalization_latency_s": final_dt,
        "final_text": final_text,
        "last_partial": last_partial,
    }


# Main
def find_files(directory, names):
    exts = (
        ".wav", ".mp3", ".m4a", ".mp4", ".flac",
        ".ogg", ".opus", ".aac", ".webm", ".wma"
    )
    all_files = sorted(
        p for p in glob.glob(os.path.join(directory, "*"))
        if p.lower().endswith(exts)
    )

    if not all_files:
        seen = sorted({
            os.path.splitext(p)[1].lower() for p in glob.glob(os.path.join(directory, "*"))
        })
        print(f"[!] folder '{directory}' berisi ekstensi: {seen or 'kosong / folder tidak ada'}")

    if names:
        picked = []
        for n in names:
            hit = [p for p in all_files if os.path.splitext(os.path.basename(p))[0] == n]
            if hit:
                picked.append(hit[0])
            else:
                print(f"[!] file tidak ditemukan: {n}")
        return picked

    picked = []
    for key in DEFAULT_KEYS:
        hit = [p for p in all_files if key in os.path.basename(p).lower()]
        if hit:
            picked.append(hit[0])
        else:
            print(f"[!] sampel default tidak ketemu: *{key}*")
    return picked or all_files[:6]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="dataset_spk01")
    ap.add_argument("--files", nargs="*", help="nama file tanpa ekstensi")
    ap.add_argument("--model", default="small")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--compute", default="int8")
    ap.add_argument("--threads", type=int, default=0, help="0 = default library")
    ap.add_argument("--beam", type=int, default=5)
    ap.add_argument("--step", type=float, default=1.0, help="interval partial (detik)")
    ap.add_argument("--max-window", type=float, default=15.0)
    ap.add_argument("--prompt", default=None, help="initial_prompt (nanti dipakai E3a)")
    ap.add_argument("--skip-stream", action="store_true")
    args = ap.parse_args()

    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    specs = collect_specs(args)
    with open("poc_spek_laptop.json", "w", encoding="utf-8") as f:
        json.dump(specs, f, indent=2, ensure_ascii=False)
    print("=== SPEK LAPTOP ===")
    for k, v in specs.items():
        print(f"{k:>20}: {v}")

    files = find_files(args.dir, args.files)
    if not files:
        sys.exit(f"Tidak ada file audio di '{args.dir}'.")

    print("\nLoad Model")
    t0 = time.perf_counter()
    kw = dict(device=args.device, compute_type=args.compute)
    if args.threads:
        kw["cpu_threads"] = args.threads
    model = WhisperModel(args.model, **kw)
    load_s = time.perf_counter() - t0
    print(f"load model: {load_s:.2f} s")

    # warm up
    warm = decode_audio(files[0], sampling_rate=SR)
    transcribe_full(model, warm[: SR * 3], args.prompt, args.beam)

    rows = []
    for path in files:
        name = os.path.splitext(os.path.basename(path))[0]
        audio = decode_audio(path, sampling_rate=SR)
        dur = len(audio) / SR
        text, proc = transcribe_full(model, audio, args.prompt, args.beam)
        row = {
            "file": name, "durasi_s": round(dur, 2), "proses_s": round(proc, 2),
            "rtf_full": round(proc / dur, 3), "transkrip": text,
        }
        if not args.skip_stream:
            s = simulate_streaming(model, audio, args.prompt, args.beam, args.step, args.max_window)
            row.update({
                "stream_mean_step_s": round(s["mean_step_s"], 2),
                "stream_max_step_s": round(s["max_step_s"], 2),
                "first_partial_at_s": (round(s["first_partial_at_s"], 2)
                                       if s["first_partial_at_s"] else None),
                "finalization_s": round(s["finalization_latency_s"], 2),
                "keep_up": s["mean_step_s"] < args.step,
            })
        rows.append(row)
        print(f"\n[{name}] durasi {dur:.1f}s | proses {proc:.2f}s | RTF {proc/dur:.3f}")
        print(f"transkrip: {text}")
        if not args.skip_stream:
            print(f"stream: rata-rata step {row['stream_mean_step_s']}s"
                  f"(interval {args.step}s) | first partial @ {row['first_partial_at_s']}s"
                  f"| finalisasi {row['finalization_s']}s | kuat menyusul real-time: {row['keep_up']}")

    with open("poc_hasil.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    rtfs = [r["rtf_full"] for r in rows]
    print("\nRingkasan")
    print(f"RTF full: rata-rata {statistics.mean(rtfs):.3f} | min {min(rtfs):.3f} | max {max(rtfs):.3f}")
    if not args.skip_stream:
        ok = sum(1 for r in rows if r["keep_up"])
        print(f"Streaming: {ok}/{len(rows)} file kuat nyusul real-time dengan step {args.step}s")
    verdict = "Lolos (<1.0)" if max(rtfs) < 1.0 else "Gagal: ada file dengan RTF >= 1.0"
    print(f"Verdict: {verdict}")
    print("File tersimpan: poc_spek_laptop.json, poc_hasil.csv")


if __name__ == "__main__":
    main()