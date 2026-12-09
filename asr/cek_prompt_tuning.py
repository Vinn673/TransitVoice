import argparse
import re
import tempfile
import wave
from pathlib import Path

from asr_eval import stream_transcribe
from build_prompt import KALIMAT

TUNING = [2, 6, 13, 19, 23]


def norm(s):
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).split()


def wer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / len(r)


def find(dirp, prefix, k):
    for ext in ("mp4", "wav"):
        p = Path(dirp) / f"{prefix}_k{k:02d}_normal.{ext}"
        if p.exists():
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--prefix", default="spk01")
    ap.add_argument("--prompt-file", default="prompt_stasiun.txt")
    a = ap.parse_args()
    prompt = Path(a.prompt_file).read_text(encoding="utf-8").strip()
    tot = {"tanpa": [], "prompt": []}
    for k in TUNING:
        f = find(a.dir, a.prefix, k)
        if not f:
            print(f"K{k:02d}: file tidak ditemukan"); continue
        ref = KALIMAT[k - 1]
        print(f"\nK{k:02d} REF   : {ref}")
        for nama, p in (("tanpa", None), ("prompt", prompt)):
            r = stream_transcribe(str(f), p)
            w = wer(ref, r["text"]); tot[nama].append(w)
            print(f"     {nama:6s}: {r['text']}   [WER mentah {w:.2f}, RTF {r['rtf']:.2f}]")
    print("\nRata-rata WER mentah (angka/ejaan belum dinormalkan; 'sukarno' vs 'soekarno' terhitung salah):")
    for n, v in tot.items():
        if v:
            print(f"  {n:6s}: {sum(v) / len(v):.3f}  (n={len(v)})")
    # Uji halusinasi: audio hening + prompt -> output harus kosong, bukan nama stasiun
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "hening.wav"
        with wave.open(str(sp), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes(b"\x00\x00" * 16000 * 3)
        out = stream_transcribe(str(sp), prompt)["text"]
    print(f"\nUji hening 3 dtk dengan prompt -> {out!r}  (harus kosong, bukan nama stasiun)")


main()