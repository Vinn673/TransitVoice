import re
import sys
from pathlib import Path

KALIMAT = """pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore
saya mau beli satu tiket kereta bandara ke bandara soekarno hatta untuk jam delapan pagi
tolong pesankan tiga tiket kereta bandara dari bni city jam sembilan malam
ada kereta bandara dari bni city ke soekarno hatta yang berangkat setelah jam dua siang tidak
beli empat tiket kereta bandara ke soekarno hatta untuk keberangkatan jam tujuh malam
saya bawa koper besar mau pesan satu tiket kereta bandara jam enam pagi
pesan dua tiket kereta bandara dari bni city jam sebelas siang dan bayar pakai qris
kereta bandara paling pagi dari bni city ke soekarno hatta jam berapa mau pesan satu tiket
pesan tiga tiket kereta bandara dari bni city ke soekarno hatta jam sembilan pagi
tolong booking dua tiket kereta bandara dari bni city jam tiga sore
dari dukuh atas mau ke bogor naik krl transit di mana dan tarifnya berapa
kalau mau ke bekasi dari dukuh atas naik lrt atau krl yang lebih cepat
dari bni city ke serpong naik krl transit di stasiun mana dan berapa lama
saya mau ke stasiun halim dari dukuh atas naik lrt jabodebek tarifnya berapa
dari dukuh atas ke grand indonesia naik mrt turun di stasiun mana
mau ke stasiun sudirman dari bni city jalan kaki atau naik krl
dari dukuh atas ke tangerang naik krl harus transit di stasiun mana
tarif lrt dari dukuh atas ke harjamukti berapa dan berapa lama perjalanannya
dari dukuh atas ke stasiun lebak bulus naik mrt harus transit tidak
mau transfer dari mrt dukuh atas ke lrt jabodebek jalan kakinya berapa menit
saya mau pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore dan setelah itu tanya kereta bandara terakhir dari bandara ke bni city jam berapa
tolong carikan rute dari dukuh atas ke blok m naik mrt dan sekalian tanya tarifnya lalu pesan satu tiket kereta bandara untuk jam delapan malam
saya baru sampai di dukuh atas bawa dua koper mau ke bandara soekarno hatta naik kereta bandara jam berapa yang paling dekat dan berapa tarifnya
kalau dari dukuh atas ke bekasi naik lrt tarifnya berapa dan kalau mau ke depok naik krl transitnya di mana tolong jelaskan sekalian
saya baru turun dari mrt di dukuh atas mau beli tiket kereta bandara dua orang jam enam sore terus tanya juga kalau mau ke stasiun manggarai naik krl tarifnya berapa""".split("\n")

MAX_CHARS = 1000 


def toks(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).split()


# Bukan nama stasiun (istilah layanan/pembayaran). Dibuang agar E3a murni "nama stasiun".
BUKAN_STASIUN = {"qris", "lrt jabodebek", "mrt", "krl", "ka bandara", "kereta bandara"}


def load_names(path):
    """Terima satu nama per baris ATAU dipisah koma (format logic/05_daftar_stasiun.txt)."""
    names, seen = [], set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        for n in line.split(","):
            n = n.strip()
            if n and n.lower() not in BUKAN_STASIUN and n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
    return names


def build(names):
    return ", ".join(names)


def leak_check(prompt, names):
    ok = True
    ptoks = toks(prompt)
    pgrams = {" ".join(ptoks[i:i + 4]) for i in range(len(ptoks) - 3)}
    for i, k in enumerate(KALIMAT, 1):
        t = toks(k)
        hit = {" ".join(t[j:j + 4]) for j in range(len(t) - 3)} & pgrams
        if hit:
            ok = False
            print(f"  BOCOR: K{i:02d} berbagi urutan 4 kata dengan prompt: {sorted(hit)[:2]}")
    corpus = " " + " ".join(" ".join(toks(k)) for k in KALIMAT) + " "
    in_test = 0
    for n in names:
        t = toks(n)
        key = " ".join(t[:2]) if len(t) >= 2 else " ".join(t)
        if f" {' '.join(t)} " in corpus or f" {key} " in corpus:
            in_test += 1
    frac = in_test / len(names)
    print(f"  {in_test}/{len(names)} nama ({frac:.0%}) muncul di 25 kalimat uji (perkiraan kasar)")
    if frac > 0.5:
        ok = False
        print("  CURIGA: daftar tampak disusun dari kalimat uji. Pakai daftar resmi utuh dari O3.")
    if len(prompt) > MAX_CHARS:
        ok = False
        print(f"  Panjang {len(prompt)} karakter (batas kasar ~{MAX_CHARS}; batas asli 224 token dan Whisper memotong dari AWAL prompt).")
    return ok


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "stasiun_resmi.txt"
    names = load_names(src)
    prompt = build(names)
    print(f"{len(names)} nama, {len(prompt)} karakter")
    print("Cek kebocoran:")
    ok = leak_check(prompt, names)
    Path("prompt_stasiun.txt").write_text(prompt + "\n", encoding="utf-8")
    print("Prompt ->", "prompt_stasiun.txt", "| status:", "AMAN" if ok else "PERIKSA")