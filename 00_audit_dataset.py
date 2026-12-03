from collections import Counter, defaultdict
from pathlib import Path
import re

DATASET_DIR = Path("Dataset_Raw")
SPEAKERS = [f"spk{i:02d}" for i in range(1, 6)]
NORMAL_IDS = [f"k{i:02d}" for i in range(1, 26)]
FAST_IDS = ["k01", "k03", "k05", "k07", "k11", "k12", "k14", "k15", "k17", "k21"]
IGNORED_FILES = {".ds_store", "thumbs.db"}
PATTERN = re.compile(r"^(spk0[1-5])_(k(?:0[1-9]|1[0-9]|2[0-5]))_(normal|cepat)$")


def build_expected_stems():
    expected = set()
    for spk in SPEAKERS:
        for sid in NORMAL_IDS:
            expected.add(f"{spk}_{sid}_normal")
        for sid in FAST_IDS:
            expected.add(f"{spk}_{sid}_cepat")
    return expected


def audit_dataset(dataset_dir: Path):
    if not dataset_dir.exists():
        print(f"Folder '{dataset_dir}' tidak ditemukan!")
        return

    files = [
        p for p in dataset_dir.rglob("*")
        if p.is_file() and p.name.lower() not in IGNORED_FILES
    ]

    ext_counter = Counter()
    stem_to_paths = defaultdict(list)
    invalid_names = []
    wrong_fast = []
    empty_files = []
    speaker_stats = {spk: {"normal": set(), "cepat": set()} for spk in SPEAKERS}

    for path in sorted(files):
        ext = path.suffix.lower() or "(tanpa ekstensi)"
        ext_counter[ext] += 1

        if path.stat().st_size == 0:
            empty_files.append(path)

        stem = path.stem
        stem_to_paths[stem].append(path)

        match = PATTERN.match(stem)
        if not match:
            invalid_names.append(path)
            continue

        spk, sid, cond = match.groups()
        if cond == "cepat" and sid not in FAST_IDS:
            wrong_fast.append(path)
            continue

        speaker_stats[spk][cond].add(sid)

    expected_stems = build_expected_stems()
    found_valid_stems = {
        f"{spk}_{sid}_{cond}"
        for spk, data in speaker_stats.items()
        for cond, sids in data.items()
        for sid in sids
    }
    missing_stems = sorted(expected_stems - found_valid_stems)
    duplicates = {s: paths for s, paths in stem_to_paths.items() if len(paths) > 1}

    print("=== RINGKASAN DATASET RAW ===")
    print(f"Folder         : {dataset_dir.resolve()}")
    print(f"Total file     : {len(files)} (Target: {len(expected_stems)})")
    print(f"Valid & unik   : {len(found_valid_stems)}/{len(expected_stems)}")

    print("\n=== EKSTENSI ===")
    for ext, count in ext_counter.most_common():
        print(f"  {ext:<15}: {count} file")

    print("\n=== KETERANGAN PER SPEAKER ===")
    print(f"  {'Speaker':<8} | {'Normal':<8} | {'Cepat':<8} | {'Total':<8} | Status")
    print("  " + "-" * 50)
    for spk in SPEAKERS:
        n_norm = len(speaker_stats[spk]["normal"])
        n_fast = len(speaker_stats[spk]["cepat"])
        total = n_norm + n_fast
        status = "LENGKAP" if total == 35 else f"KURANG {35 - total}"
        print(f"  {spk:<8} | {n_norm:>2}/25    | {n_fast:>2}/10    | {total:>2}/35    | {status}")

    if invalid_names:
        print(f"\n[!] NAMA FILE TIDAK SESUAI FORMAT ({len(invalid_names)} file):")
        for p in invalid_names:
            print(f"  - {p.relative_to(dataset_dir)}")

    if wrong_fast:
        print(f"\n[!] SALAH KALIMAT CEPAT ({len(wrong_fast)} file):")
        for p in wrong_fast:
            print(f"  - {p.relative_to(dataset_dir)}")

    if duplicates:
        print(f"\n[!] FILE DUPLIKAT ({len(duplicates)} kasus):")
        for stem, paths in duplicates.items():
            rel = ", ".join(str(p.relative_to(dataset_dir)) for p in paths)
            print(f"  - {stem}: {rel}")

    if empty_files:
        print(f"\n[!] FILE KOSONG ({len(empty_files)} file):")
        for p in empty_files:
            print(f"  - {p.relative_to(dataset_dir)}")

    if missing_stems:
        print(f"\n[!] FILE YANG BELUM ADA ({len(missing_stems)} file):")
        by_spk = defaultdict(list)
        for stem in missing_stems:
            by_spk[stem.split("_")[0]].append(stem)
        for spk in SPEAKERS:
            if by_spk[spk]:
                print(f"  {spk} ({len(by_spk[spk])}): {', '.join(by_spk[spk])}")

    if not any([invalid_names, wrong_fast, duplicates, empty_files, missing_stems]):
        print("\nSEMUA 175 FILE LENGKAP & VALID!")

audit_dataset(DATASET_DIR)