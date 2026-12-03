import csv
from pathlib import Path
from normalizer import normalize_text

METADATA_PATH = Path("metadata.csv")

TEST_CASES = [
    (
        "Pesan 2 tiket kereta bandara dari BNI City ke Soekarno-Hatta, jam 16.30 sore!",
        "pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore",
    ),
    (
        "Tolong pesankan 3 tiket kereta bandara dari B.N.I. City jam 21.00 malam.",
        "tolong pesankan tiga tiket kereta bandara dari bni city jam sembilan malam",
    ),
    (
        "Pesan 2 tiket kereta bandara dari b n i city jam 11:00 siang dan bayar pakai Q.R.I.S.",
        "pesan dua tiket kereta bandara dari bni city jam sebelas siang dan bayar pakai qris",
    ),
    (
        "Dari Dukuh Atas ke Grand Indonesia naik M.R.T. turun di stasiun mana?",
        "dari dukuh atas ke grand indonesia naik mrt turun di stasiun mana",
    ),
    (
        "Mau transfer dari m r t Dukuh Atas ke L.R.T. Jabodebek jalan kakinya berapa menit?",
        "mau transfer dari mrt dukuh atas ke lrt jabodebek jalan kakinya berapa menit",
    ),
]


def run_tests():
    passed = 0
    for idx, (raw, expected) in enumerate(TEST_CASES, start=1):
        actual = normalize_text(raw)
        ok = actual == expected
        passed += int(ok)
        status = "OK" if ok else "FAIL"
        print(f"[{status}] Case {idx}")
        if not ok:
            print(f"  Raw     : {raw}")
            print(f"  Expected: {expected}")
            print(f"  Actual  : {actual}")

    print(f"\nTest lulus: {passed}/{len(TEST_CASES)}")

    if METADATA_PATH.exists():
        with METADATA_PATH.open("r", encoding="utf-8") as f:
            unique_gt = sorted({row["ground_truth"] for row in csv.DictReader(f)})

        changed = [(gt, normalize_text(gt)) for gt in unique_gt if normalize_text(gt) != gt]
        print(f"Cek konsistensi ground truth metadata.csv: {len(unique_gt) - len(changed)}/{len(unique_gt)} identik")
        for gt, norm in changed:
            print(f"  [!] Beda: '{gt}' -> '{norm}'")


run_tests()