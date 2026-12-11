import csv
import json
from pathlib import Path
import jiwer

from asr.asr_eval import stream_transcribe, transcribe_wav2vec
from logic.fuzzy_stasiun import correct_stations
from logic.intent_slot import NORMALIZER_SOURCE, process_query
from normalizer import normalize_text

METADATA_PATH = Path("metadata.csv")
GOLD_PATH = Path("logic/04_gold_label.json")
PROMPT_PATH = Path("asr/prompt_stasiun.txt")
SAMPLE_AUDIO = Path("Dataset_Clean/spk01_k01_normal.wav")
SAMPLE_ID = "K01"
PARTIAL_EVERY_S = 1.0
SLOT_KEYS = ("asal", "tujuan", "jumlah", "jam")


def compute_asr_metrics(reference: str, hypothesis: str) -> dict:
    ref_norm = normalize_text(reference)
    hyp_norm = normalize_text(hypothesis)
    word_out = jiwer.process_words(ref_norm, hyp_norm)
    cer_score = jiwer.cer(ref_norm, hyp_norm)
    total_ref_words = word_out.hits + word_out.substitutions + word_out.deletions
    return {
        "ref_norm": ref_norm,
        "hyp_norm": hyp_norm,
        "wer": round(word_out.wer, 4),
        "cer": round(cer_score, 4),
        "substitutions": word_out.substitutions,
        "deletions": word_out.deletions,
        "insertions": word_out.insertions,
        "ref_words": total_ref_words,
        "word_out": word_out,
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


def test_jiwer_examples():
    reference = "pesan dua tiket kereta bandara dari bni city ke soekarno hatta jam setengah lima sore"
    samples = [
        ("Format angka & kapital", "Pesan 2 tiket kereta bandara dari BNI City ke Soekarno-Hatta, jam 16.30 sore!"),
        ("Salah eja stasiun", "pesan dua tiket kereta bandara dari bnict ke sukarno hata jam setengah lima sore"),
        ("Audio kosong / gagal VAD", ""),
    ]

    for label, hypothesis in samples:
        metrics = compute_asr_metrics(reference, hypothesis)
        print(f"\n[{label}]")
        print(f"  WER={metrics['wer']:.4f} | CER={metrics['cer']:.4f} | S={metrics['substitutions']} D={metrics['deletions']} I={metrics['insertions']} N={metrics['ref_words']}")
        if label == "Salah eja stasiun":
            corrected, edits = correct_stations(metrics["hyp_norm"])
            after = compute_asr_metrics(reference, corrected)
            print(f"  Setelah RapidFuzz -> WER={after['wer']:.4f} | CER={after['cer']:.4f} | Koreksi={edits}")
            print(jiwer.visualize_alignment(metrics["word_out"]))


def test_logic_gold():
    print(f"Normalizer: {NORMALIZER_SOURCE}")

    with METADATA_PATH.open("r", encoding="utf-8") as f:
        gt_by_id = {row["sentence_id"]: row["ground_truth"] for row in csv.DictReader(f)}

    gold_data = json.loads(GOLD_PATH.read_text(encoding="utf-8"))["label"]
    total_intent = 0.0
    total_slot = 0.0
    total_f1 = 0.0
    mismatches = []

    for item in gold_data:
        sid = item["id"]
        gt_text = gt_by_id[sid]
        pred = process_query(gt_text, use_fuzzy=True)
        score = evaluate_frames(item["frames"], pred["frames"])
        total_intent += score["intent_acc"]
        total_slot += score["slot_acc"]
        total_f1 += score["non_null_f1"]
        if score["intent_acc"] < 1.0 or score["slot_acc"] < 1.0:
            mismatches.append((sid, item["frames"], pred["frames"]))

    n = len(gold_data)
    print(f"Rata-rata 25 kalimat bersih -> Intent Acc: {total_intent / n:.2%} | Slot Acc: {total_slot / n:.2%} | Non-Null F1: {total_f1 / n:.2%}")
    if mismatches:
        print(f"[!] Ditemukan {len(mismatches)} kalimat belum 100%:")
        for sid, gold_f, pred_f in mismatches:
            print(f"  {sid} | Gold: {gold_f} | Pred: {pred_f}")


def test_one_audio():
    print(f"\nSMOKE TEST ({SAMPLE_AUDIO.name})")
    with METADATA_PATH.open("r", encoding="utf-8") as f:
        gt_by_id = {row["sentence_id"]: row["ground_truth"] for row in csv.DictReader(f)}

    gold_map = {
        item["id"]: item["frames"]
        for item in json.loads(GOLD_PATH.read_text(encoding="utf-8"))["label"]
    }
    reference = gt_by_id[SAMPLE_ID]
    gold_frames = gold_map[SAMPLE_ID]
    prompt_text = PROMPT_PATH.read_text(encoding="utf-8").strip()

    base_res = stream_transcribe(
        SAMPLE_AUDIO,
        prompt=None,
        partial_every_s=PARTIAL_EVERY_S,
        fallback_whole=False,
    )

    e3a_res = stream_transcribe(
        SAMPLE_AUDIO,
        prompt=prompt_text,
        partial_every_s=PARTIAL_EVERY_S,
        fallback_whole=False,
    )

    w2v_res = transcribe_wav2vec(SAMPLE_AUDIO)

    e3b_text, _ = correct_stations(normalize_text(base_res["text"]))
    e3c_text, _ = correct_stations(normalize_text(e3a_res["text"]))

    runs = [
        ("Baseline (Whisper)", base_res["text"], False, base_res),
        ("E3a (Whisper+Prompt)", e3a_res["text"], False, e3a_res),
        ("E3b (Whisper+Fuzzy)", e3b_text, True, base_res),
        ("E3c (Prompt+Fuzzy)", e3c_text, True, e3a_res),
        ("Wav2Vec 2.0 (CTC)", w2v_res["text"], False, w2v_res),
    ]

    for name, text, use_fuzzy, raw_res in runs:
        asr = compute_asr_metrics(reference, text)
        nlu_input = raw_res["text"]
        nlu = evaluate_frames(gold_frames, process_query(nlu_input, use_fuzzy=use_fuzzy)["frames"])
        first_p = raw_res.get("first_partial_latency_s")
        final_l = raw_res.get("finalization_latency_s")
        rtf = raw_res.get("rtf")
        print(f"\n[{name}]")
        print(f"  Teks    : {asr['hyp_norm']}")
        print(f"  ASR     : WER={asr['wer']:.4f} | CER={asr['cer']:.4f} | S={asr['substitutions']} D={asr['deletions']} I={asr['insertions']}")
        print(f"  Logic   : Intent={nlu['intent_acc']:.2%} | Slot={nlu['slot_acc']:.2%} | Non-Null F1={nlu['non_null_f1']:.2%}")
        print(f"  Latency : first_partial={first_p} | final={final_l} | proc_s={raw_res.get('proc_s'):.2f}s | RTF={rtf:.3f}")


test_jiwer_examples()
test_logic_gold()
test_one_audio()