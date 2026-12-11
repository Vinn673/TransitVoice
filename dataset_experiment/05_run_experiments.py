from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean, stdev
import time
import jiwer

from asr.asr_eval import load_whisper, stream_transcribe, transcribe_wav2vec
from asr.vad_stream import UtteranceSegmenter
from logic.fuzzy_stasiun import correct_stations
from logic.intent_slot import process_query
from normalizer import normalize_text

METADATA_PATH = Path("metadata_all.csv")
GOLD_PATH = Path("logic/04_gold_label.json")
PROMPT_PATH = Path("asr/prompt_stasiun.txt")
RESULTS_DIR = Path("results")
RESULTS_PATH = RESULTS_DIR / "experiment_results.csv"
SUMMARY_PATH = RESULTS_DIR / "experiment_summary.csv"

PARTIAL_EVERY_S = 1.0
SLOT_KEYS = ("asal", "tujuan", "jumlah", "jam")

EXPERIMENT_PLAN = [
    {"name": "baseline", "engine": "whisper", "kondisi": "normal", "use_prompt": False, "fuzzy_pair": "e3b_fuzzy"},
    {"name": "e3a_prompt", "engine": "whisper", "kondisi": "normal", "use_prompt": True, "fuzzy_pair": "e3c_prompt_fuzzy"},
    {"name": "e2_cepat", "engine": "whisper", "kondisi": "cepat", "use_prompt": False, "fuzzy_pair": None},
    {"name": "wav2vec_baseline", "engine": "wav2vec", "kondisi": "normal", "use_prompt": False, "fuzzy_pair": None},
    {"name": "wav2vec_station_snr5", "engine": "wav2vec", "kondisi": "station_snr5", "use_prompt": False, "fuzzy_pair": None},
    {"name": "wav2vec_babble_snr5", "engine": "wav2vec", "kondisi": "babble_snr5", "use_prompt": False, "fuzzy_pair": None},
    {"name": "e1_station_snr15", "engine": "whisper", "kondisi": "station_snr15", "use_prompt": False, "fuzzy_pair": None},
    {"name": "e1_station_snr5", "engine": "whisper", "kondisi": "station_snr5", "use_prompt": False, "fuzzy_pair": None},
    {"name": "e1_babble_snr15", "engine": "whisper", "kondisi": "babble_snr15", "use_prompt": False, "fuzzy_pair": None},
    {"name": "e1_babble_snr5", "engine": "whisper", "kondisi": "babble_snr5", "use_prompt": False, "fuzzy_pair": None},
]

RESULT_FIELDS = [
    "skenario",
    "model",
    "file",
    "speaker_id",
    "sentence_id",
    "jenis",
    "kondisi",
    "noise_type",
    "snr_db",
    "durasi_detik",
    "reference",
    "raw_text",
    "hyp_eval",
    "wer",
    "cer",
    "substitutions",
    "deletions",
    "insertions",
    "ref_words",
    "n_fuzzy_edits",
    "intent_acc",
    "slot_acc",
    "non_null_f1",
    "first_partial_latency_s",
    "finalization_latency_s",
    "endpoint_delay_s",
    "proc_s",
    "rtf",
    "n_utterances",
    "n_discarded",
]

SUMMARY_FIELDS = [
    "skenario",
    "n_files",
    "wer_corpus",
    "wer_mean",
    "wer_std",
    "cer_mean",
    "cer_std",
    "intent_acc_mean",
    "slot_acc_mean",
    "non_null_f1_mean",
    "first_partial_mean_s",
    "final_latency_mean_s",
    "rtf_mean",
    "rtf_std",
    "vad_empty_count",
]


def compute_asr_metrics(reference: str, hypothesis: str) -> dict:
    ref_norm = normalize_text(reference)
    hyp_norm = normalize_text(hypothesis)
    word_out = jiwer.process_words(ref_norm, hyp_norm)
    cer_score = jiwer.cer(ref_norm, hyp_norm)
    ref_words = word_out.hits + word_out.substitutions + word_out.deletions
    return {
        "ref_norm": ref_norm,
        "hyp_norm": hyp_norm,
        "wer": round(word_out.wer, 4),
        "cer": round(cer_score, 4),
        "substitutions": word_out.substitutions,
        "deletions": word_out.deletions,
        "insertions": word_out.insertions,
        "ref_words": ref_words,
    }


def evaluate_frames(gold_frames: list, pred_frames: list) -> dict:
    n_gold = len(gold_frames)
    intent_correct = 0
    slot_correct = 0
    tp = 0
    fp = 0
    fn = 0

    for i in range(n_gold):
        gold = gold_frames[i]
        pred = pred_frames[i] if i < len(pred_frames) else {}
        if pred.get("intent") == gold.get("intent"):
            intent_correct += 1
        for key in SLOT_KEYS:
            if pred.get(key) == gold.get(key):
                slot_correct += 1

    max_len = max(n_gold, len(pred_frames))
    for i in range(max_len):
        gold = gold_frames[i] if i < n_gold else {}
        pred = pred_frames[i] if i < len(pred_frames) else {}
        for key in SLOT_KEYS:
            g_val = gold.get(key)
            p_val = pred.get(key)
            if g_val is not None and p_val is not None and g_val == p_val:
                tp += 1
            else:
                if p_val is not None:
                    fp += 1
                if g_val is not None:
                    fn += 1

    intent_acc = intent_correct / n_gold if n_gold else 0.0
    slot_acc = slot_correct / (len(SLOT_KEYS) * n_gold) if n_gold else 0.0
    non_null_f1 = 1.0 if (tp + fp + fn) == 0 else (2 * tp) / (2 * tp + fp + fn)
    return {
        "intent_acc": round(intent_acc, 4),
        "slot_acc": round(slot_acc, 4),
        "non_null_f1": round(non_null_f1, 4),
    }


def round_or_empty(value, digits: int = 4):
    if value is None or value == "":
        return ""
    return round(float(value), digits)


def build_result_row(
    scenario_name: str,
    model_name: str,
    meta_row: dict,
    asr_out: dict,
    gold_frames: list,
    use_fuzzy: bool,
) -> dict:
    raw_text = asr_out.get("text", "")
    eval_text = raw_text
    n_edits = 0

    if use_fuzzy:
        eval_text, edits = correct_stations(normalize_text(raw_text))
        n_edits = len(edits)

    asr_metrics = compute_asr_metrics(meta_row["ground_truth"], eval_text)
    pred_nlu = process_query(raw_text, use_fuzzy=use_fuzzy)
    nlu_metrics = evaluate_frames(gold_frames, pred_nlu["frames"])

    utts = asr_out.get("utterances") or []
    endpoint_delay = utts[-1].get("endpoint_delay_s") if utts else None
    n_utts = asr_out.get("n_utterances", "")
    n_disc = asr_out.get("n_discarded", "")

    return {
        "skenario": scenario_name,
        "model": model_name,
        "file": meta_row["file"],
        "speaker_id": meta_row["speaker_id"],
        "sentence_id": meta_row["sentence_id"],
        "jenis": meta_row["jenis"],
        "kondisi": meta_row["kondisi"],
        "noise_type": meta_row["noise_type"],
        "snr_db": meta_row["snr_db"],
        "durasi_detik": meta_row["durasi_detik"],
        "reference": asr_metrics["ref_norm"],
        "raw_text": raw_text,
        "hyp_eval": asr_metrics["hyp_norm"],
        "wer": asr_metrics["wer"],
        "cer": asr_metrics["cer"],
        "substitutions": asr_metrics["substitutions"],
        "deletions": asr_metrics["deletions"],
        "insertions": asr_metrics["insertions"],
        "ref_words": asr_metrics["ref_words"],
        "n_fuzzy_edits": n_edits,
        "intent_acc": nlu_metrics["intent_acc"],
        "slot_acc": nlu_metrics["slot_acc"],
        "non_null_f1": nlu_metrics["non_null_f1"],
        "first_partial_latency_s": round_or_empty(asr_out.get("first_partial_latency_s")),
        "finalization_latency_s": round_or_empty(asr_out.get("finalization_latency_s")),
        "endpoint_delay_s": round_or_empty(endpoint_delay),
        "proc_s": round_or_empty(asr_out.get("proc_s")),
        "rtf": round_or_empty(asr_out.get("rtf")),
        "n_utterances": n_utts,
        "n_discarded": n_disc,
    }


def load_done_keys(results_path: Path) -> set:
    if not results_path.exists():
        return set()
    with results_path.open("r", encoding="utf-8") as f:
        return {(row["skenario"], row["file"]) for row in csv.DictReader(f)}


def mean_std(values: list) -> tuple:
    if not values:
        return "", ""
    avg = round(mean(values), 4)
    sd = round(stdev(values), 4) if len(values) > 1 else 0.0
    return avg, sd


def parse_floats(rows: list, column: str) -> list:
    return [float(r[column]) for r in rows if r.get(column) not in ("", None)]


def save_summary(results_path: Path, summary_path: Path):
    if not results_path.exists():
        return

    with results_path.open("r", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))

    grouped = defaultdict(list)
    for row in all_rows:
        grouped[row["skenario"]].append(row)

    ordered_names = []
    for cfg in EXPERIMENT_PLAN:
        ordered_names.append(cfg["name"])
        if cfg["fuzzy_pair"]:
            ordered_names.append(cfg["fuzzy_pair"])

    summary_rows = []
    for name in ordered_names:
        rows = grouped.get(name, [])
        if not rows:
            continue

        total_err = sum(int(r["substitutions"]) + int(r["deletions"]) + int(r["insertions"]) for r in rows)
        total_ref = sum(int(r["ref_words"]) for r in rows)
        wer_corpus = round(total_err / total_ref, 4) if total_ref else 0.0

        wer_avg, wer_sd = mean_std(parse_floats(rows, "wer"))
        cer_avg, cer_sd = mean_std(parse_floats(rows, "cer"))
        intent_avg, _ = mean_std(parse_floats(rows, "intent_acc"))
        slot_avg, _ = mean_std(parse_floats(rows, "slot_acc"))
        f1_avg, _ = mean_std(parse_floats(rows, "non_null_f1"))
        fp_avg, _ = mean_std(parse_floats(rows, "first_partial_latency_s"))
        fin_avg, _ = mean_std(parse_floats(rows, "finalization_latency_s"))
        rtf_avg, rtf_sd = mean_std(parse_floats(rows, "rtf"))
        vad_empty = sum(1 for r in rows if r.get("n_utterances") == "0")

        summary_rows.append({
            "skenario": name,
            "n_files": len(rows),
            "wer_corpus": wer_corpus,
            "wer_mean": wer_avg,
            "wer_std": wer_sd,
            "cer_mean": cer_avg,
            "cer_std": cer_sd,
            "intent_acc_mean": intent_avg,
            "slot_acc_mean": slot_avg,
            "non_null_f1_mean": f1_avg,
            "first_partial_mean_s": fp_avg,
            "final_latency_mean_s": fin_avg,
            "rtf_mean": rtf_avg,
            "rtf_std": rtf_sd,
            "vad_empty_count": vad_empty,
        })

    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(summary_rows)

    print("\n HASIL", flush=True)
    print(f"{'Skenario':<22} | {'N':>3} | {'WER(C)':>6} | {'WER(M)':>6} | {'Intent':>6} | {'Slot':>6} | {'F1':>6} | {'RTF':>5} | VAD0", flush=True)
    print("-" * 86, flush=True)
    for s in summary_rows:
        print(
            f"{s['skenario']:<22} | {s['n_files']:>3} | {s['wer_corpus']:>6.4f} | {s['wer_mean']:>6.4f} | "
            f"{s['intent_acc_mean']:>6.4f} | {s['slot_acc_mean']:>6.4f} | {s['non_null_f1_mean']:>6.4f} | "
            f"{s['rtf_mean']:>5.3f} | {s['vad_empty_count']:>4}",
            flush=True,
        )


def run_experiments():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    with METADATA_PATH.open("r", encoding="utf-8") as f:
        test_rows = [row for row in csv.DictReader(f) if row["split"] == "uji"]

    gold_map = {
        item["id"]: item["frames"]
        for item in json.loads(GOLD_PATH.read_text(encoding="utf-8"))["label"]
    }
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8").strip()
    done_keys = load_done_keys(RESULTS_PATH)

    whisper_model = None
    segmenter = None

    file_exists = RESULTS_PATH.exists() and RESULTS_PATH.stat().st_size > 0
    out_file = RESULTS_PATH.open("a", newline="", encoding="utf-8")
    writer = csv.DictWriter(out_file, fieldnames=RESULT_FIELDS)
    if not file_exists:
        writer.writeheader()
        out_file.flush()

    total_start = time.perf_counter()

    try:
        for cfg in EXPERIMENT_PLAN:
            exp_name = cfg["name"]
            fuzzy_name = cfg["fuzzy_pair"]
            engine = cfg["engine"]
            rows = [r for r in test_rows if r["kondisi"] == cfg["kondisi"]]

            pending = [
                r for r in rows
                if (exp_name, r["file"]) not in done_keys
                or (fuzzy_name is not None and (fuzzy_name, r["file"]) not in done_keys)
            ]

            if not pending:
                continue

            print()
            print(f"{exp_name}", flush=True)

            if engine == "whisper" and whisper_model is None:
                whisper_model = load_whisper()
                segmenter = UtteranceSegmenter(partial_every_s=PARTIAL_EVERY_S)

            for idx, row in enumerate(pending, start=1):
                audio_path = Path(row["folder"]) / row["file"]
                gold_frames = gold_map[row["sentence_id"]]
                t0 = time.perf_counter()

                if engine == "whisper":
                    active_prompt = prompt_text if cfg["use_prompt"] else None
                    asr_out = stream_transcribe(
                        audio_path,
                        prompt=active_prompt,
                        partial_every_s=PARTIAL_EVERY_S,
                        fallback_whole=False,
                        model=whisper_model,
                        segmenter=segmenter,
                    )
                    model_label = "faster-whisper-small-int8"
                else:
                    asr_out = transcribe_wav2vec(audio_path)
                    model_label = "wav2vec2-large-xlsr-id"

                elapsed = time.perf_counter() - t0
                main_row = None

                if (exp_name, row["file"]) not in done_keys:
                    main_row = build_result_row(exp_name, model_label, row, asr_out, gold_frames, use_fuzzy=False)
                    writer.writerow(main_row)
                    done_keys.add((exp_name, row["file"]))

                if fuzzy_name is not None and (fuzzy_name, row["file"]) not in done_keys:
                    fuzzy_row = build_result_row(fuzzy_name, model_label, row, asr_out, gold_frames, use_fuzzy=True)
                    writer.writerow(fuzzy_row)
                    done_keys.add((fuzzy_name, row["file"]))

                out_file.flush()

                wer_disp = main_row["wer"] if main_row else "-"
                rtf_disp = asr_out.get("rtf")
                rtf_text = f"{rtf_disp:.3f}" if rtf_disp is not None else "-"
                print(
                    f"  [{exp_name} {idx:>3}/{len(pending)}] {row['file']} | WER={wer_disp} | RTF={rtf_text} | {elapsed:.1f}s",
                    flush=True,
                )

    except KeyboardInterrupt:
        print("\n[JEDA] Semua progres sudah tersimpan!", flush=True)
    finally:
        out_file.close()
        save_summary(RESULTS_PATH, SUMMARY_PATH)
        print(f"Total waktu: {(time.perf_counter() - total_start) / 60:.1f} menit", flush=True)


run_experiments()