from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

RESULTS_PATH = Path("results/experiment_results.csv")
PLOTS_DIR = Path("results/plots")
TABLES_DIR = Path("results/tables")

SCENARIO_ORDER = [
    "baseline",
    "e3b_fuzzy",
    "e3a_prompt",
    "e3c_prompt_fuzzy",
    "e2_cepat",
    "e1_station_snr15",
    "e1_station_snr5",
    "e1_babble_snr15",
    "e1_babble_snr5",
    "wav2vec_baseline",
    "wav2vec_station_snr5",
    "wav2vec_babble_snr5",
]


def summarize_group(sub: pd.DataFrame, label: str) -> dict:
    total_s = int(sub["substitutions"].sum())
    total_d = int(sub["deletions"].sum())
    total_i = int(sub["insertions"].sum())
    total_ref = int(sub["ref_words"].sum())
    total_err = total_s + total_d + total_i
    wer_corpus = (total_err / total_ref * 100) if total_ref else 0.0

    fp = sub["first_partial_latency_s"].dropna()
    fin = sub["finalization_latency_s"].dropna()

    return {
        "Skenario": label,
        "N": len(sub),
        "WER_Corpus_%": round(wer_corpus, 2),
        "WER_Mean_%": round(sub["wer"].mean() * 100, 2),
        "CER_Mean_%": round(sub["cer"].mean() * 100, 2),
        "S": total_s,
        "D": total_d,
        "I": total_i,
        "Intent_Acc_%": round(sub["intent_acc"].mean() * 100, 2),
        "Slot_Acc_%": round(sub["slot_acc"].mean() * 100, 2),
        "NonNull_F1_%": round(sub["non_null_f1"].mean() * 100, 2),
        "First_Partial_Med_s": round(fp.median(), 2) if len(fp) else np.nan,
        "First_Partial_Mean_s": round(fp.mean(), 2) if len(fp) else np.nan,
        "Final_Lat_Med_s": round(fin.median(), 2) if len(fin) else np.nan,
        "Final_Lat_Mean_s": round(fin.mean(), 2) if len(fin) else np.nan,
        "RTF_Mean": round(sub["rtf"].mean(), 3),
        "VAD_Kosong": int((sub["n_utterances"] == 0).sum()),
    }


def build_summary_table(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in SCENARIO_ORDER:
        sub = data[data["skenario"] == name]
        if len(sub):
            rows.append(summarize_group(sub, name))
    table = pd.DataFrame(rows)
    table.to_csv(TABLES_DIR / "tabel_01_ringkasan_lengkap.csv", index=False)
    return table


def build_duel_table(data: pd.DataFrame) -> pd.DataFrame:
    pairs = [
        ("Bersih (Normal)", "baseline", "wav2vec_baseline"),
        ("Station Noise 5 dB", "e1_station_snr5", "wav2vec_station_snr5"),
        ("Babble Noise 5 dB", "e1_babble_snr5", "wav2vec_babble_snr5"),
    ]
    rows = []
    for kondisi, wh_key, w2v_key in pairs:
        for model_name, key in [("Faster-Whisper (Small)", wh_key), ("Wav2Vec 2.0 (CTC)", w2v_key)]:
            stats = summarize_group(data[data["skenario"] == key], model_name)
            rows.append({
                "Kondisi": kondisi,
                "Model": model_name,
                "WER_Corpus_%": stats["WER_Corpus_%"],
                "CER_Mean_%": stats["CER_Mean_%"],
                "S": stats["S"],
                "D": stats["D"],
                "I": stats["I"],
                "Intent_Acc_%": stats["Intent_Acc_%"],
                "Slot_Acc_%": stats["Slot_Acc_%"],
                "NonNull_F1_%": stats["NonNull_F1_%"],
                "RTF_Mean": stats["RTF_Mean"],
            })
    table = pd.DataFrame(rows)
    table.to_csv(TABLES_DIR / "tabel_02_duel_model.csv", index=False)
    return table


def build_e2_paired_table(data: pd.DataFrame) -> pd.DataFrame:
    fast_ids = data[data["skenario"] == "e2_cepat"]["sentence_id"].unique()
    base_sub = data[(data["skenario"] == "baseline") & (data["sentence_id"].isin(fast_ids))]
    e2_sub = data[data["skenario"] == "e2_cepat"]

    rows = [
        summarize_group(base_sub, "Baseline Normal"),
        summarize_group(e2_sub, "E2 Bicara Cepat"),
    ]
    rows[0]["Durasi_Mean_s"] = round(base_sub["durasi_detik"].mean(), 2)
    rows[1]["Durasi_Mean_s"] = round(e2_sub["durasi_detik"].mean(), 2)

    table = pd.DataFrame(rows)
    table.to_csv(TABLES_DIR / "tabel_03_e2_paired.csv", index=False)
    return table


def build_error_analysis_tables(data: pd.DataFrame):
    spk_scenarios = ["baseline", "e3c_prompt_fuzzy", "e2_cepat", "e1_babble_snr5", "wav2vec_baseline"]
    spk_table = (
        data[data["skenario"].isin(spk_scenarios)]
        .pivot_table(index="speaker_id", columns="skenario", values="wer", aggfunc="mean")
        .reindex(columns=spk_scenarios) * 100
    ).round(2)
    spk_table.to_csv(TABLES_DIR / "tabel_04a_wer_per_speaker.csv")

    jenis_scenarios = ["baseline", "e3c_prompt_fuzzy", "e1_babble_snr5", "wav2vec_baseline"]
    jenis_rows = []
    for jenis in ["Tiket", "Rute", "Panjang"]:
        for sc in jenis_scenarios:
            sub = data[(data["jenis"] == jenis) & (data["skenario"] == sc)]
            stats = summarize_group(sub, sc)
            jenis_rows.append({
                "Jenis": jenis,
                "Skenario": sc,
                "N": stats["N"],
                "WER_Corpus_%": stats["WER_Corpus_%"],
                "Intent_Acc_%": stats["Intent_Acc_%"],
                "NonNull_F1_%": stats["NonNull_F1_%"],
            })
    jenis_table = pd.DataFrame(jenis_rows)
    jenis_table.to_csv(TABLES_DIR / "tabel_04b_per_jenis.csv", index=False)

    examples = []
    base = data[data["skenario"] == "baseline"].set_index("file")
    e3c = data[data["skenario"] == "e3c_prompt_fuzzy"].set_index("file")
    e3a = data[data["skenario"] == "e3a_prompt"].set_index("file")

    joined = base[["reference", "hyp_eval", "wer"]].join(
        e3c[["hyp_eval", "wer"]], lsuffix="_base", rsuffix="_e3c"
    )
    joined["wer_drop"] = joined["wer_base"] - joined["wer_e3c"]
    best_fix = joined[joined["wer_e3c"] == 0].sort_values("wer_drop", ascending=False).head(3)
    for fname, r in best_fix.iterrows():
        examples.append({
            "Kategori": "Berhasil Diperbaiki E3c (WER->0%)",
            "File": fname,
            "Skenario": "baseline -> e3c",
            "Reference": r["reference"],
            "Prediksi_Model": f"Base: {r['hyp_eval_base']} | E3c: {r['hyp_eval_e3c']}",
            "WER_%": f"{r['wer_base'] * 100:.1f}% -> {r['wer_e3c'] * 100:.1f}%",
            "Intent_Acc": "-",
        })

    intent_diff = base[["reference", "raw_text", "intent_acc"]].join(
        e3a[["raw_text", "intent_acc", "wer"]], lsuffix="_base", rsuffix="_e3a"
    )
    dropped = intent_diff[intent_diff["intent_acc_e3a"] < intent_diff["intent_acc_base"]].head(4)
    for fname, r in dropped.iterrows():
        examples.append({
            "Kategori": "Efek Samping Prompt (Intent Turun)",
            "File": fname,
            "Skenario": "baseline -> e3a",
            "Reference": r["reference"],
            "Prediksi_Model": f"Base: {r['raw_text_base']} | E3a: {r['raw_text_e3a']}",
            "WER_%": f"{r['wer'] * 100:.1f}%",
            "Intent_Acc": f"{r['intent_acc_base']:.0%} -> {r['intent_acc_e3a']:.0%}",
        })

    for kategori, sc in [
        ("Sisa Error Tertinggi E3c", "e3c_prompt_fuzzy"),
        ("Error Fonetik Wav2Vec (Babble 5 dB)", "wav2vec_babble_snr5"),
        ("Error Noise Berat Whisper (Babble 5 dB)", "e1_babble_snr5"),
    ]:
        worst = data[data["skenario"] == sc].sort_values("wer", ascending=False).head(3)
        for _, r in worst.iterrows():
            examples.append({
                "Kategori": kategori,
                "File": r["file"],
                "Skenario": sc,
                "Reference": r["reference"],
                "Prediksi_Model": r["hyp_eval"],
                "WER_%": f"{r['wer'] * 100:.1f}%",
                "Intent_Acc": f"{r['intent_acc']:.0%}",
            })

    err_table = pd.DataFrame(examples)
    err_table.to_csv(TABLES_DIR / "tabel_04c_contoh_error.csv", index=False)
    return spk_table, jenis_table, err_table


def add_bar_labels(bars, fmt="{:.1f}%", gap=0.8):
    for bar in bars:
        height = bar.get_height()
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            height + gap,
            fmt.format(height),
            ha="center",
            va="bottom",
            fontsize=9,
        )


def plot_e3_wer_cer(summary: pd.DataFrame):
    keys = ["baseline", "e3b_fuzzy", "e3a_prompt", "e3c_prompt_fuzzy"]
    labels = ["Baseline", "E3b\n(Fuzzy)", "E3a\n(Prompt)", "E3c\n(Prompt+Fuzzy)"]
    sub = summary.set_index("Skenario").loc[keys]

    x = np.arange(len(labels))
    width = 0.35

    plt.figure(figsize=(8, 5))
    b1 = plt.bar(x - width / 2, sub["WER_Corpus_%"], width, label="WER Corpus (%)", color="#2E86AB")
    b2 = plt.bar(x + width / 2, sub["CER_Mean_%"], width, label="CER Mean (%)", color="#F18F01")

    add_bar_labels(b1, "{:.2f}%", gap=0.8)
    add_bar_labels(b2, "{:.2f}%", gap=0.8)

    plt.title("Pengaruh Adaptasi Domain (E3) terhadap WER dan CER")
    plt.xlabel("Skenario")
    plt.ylabel("Error Rate (%)")
    plt.xticks(x, labels)
    plt.ylim(0, sub["WER_Corpus_%"].max() + 7)
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend()
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "01_e3_wer_cer.png", dpi=300)
    plt.close()


def plot_e3_intent_slot(summary: pd.DataFrame):
    keys = ["baseline", "e3b_fuzzy", "e3a_prompt", "e3c_prompt_fuzzy"]
    labels = ["Baseline", "E3b\n(Fuzzy)", "E3a\n(Prompt)", "E3c\n(Prompt+Fuzzy)"]
    sub = summary.set_index("Skenario").loc[keys]

    x = np.arange(len(labels))
    width = 0.35

    plt.figure(figsize=(8, 5))
    b1 = plt.bar(x - width / 2, sub["Intent_Acc_%"], width, label="Intent Accuracy (%)", color="#3B7A57")
    b2 = plt.bar(x + width / 2, sub["NonNull_F1_%"], width, label="Non-Null Slot F1 (%)", color="#7A5195")

    add_bar_labels(b1, "{:.1f}%", gap=1.5)
    add_bar_labels(b2, "{:.1f}%", gap=1.5)

    plt.title("Pengaruh Adaptasi Domain (E3) terhadap Intent & Slot F1")
    plt.xlabel("Skenario")
    plt.ylabel("Skor (%)")
    plt.xticks(x, labels)
    plt.ylim(0, 122)
    plt.yticks([0, 20, 40, 60, 80, 100])
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "02_e3_intent_slot.png", dpi=300)
    plt.close()


def plot_e1_noise(summary: pd.DataFrame):
    s = summary.set_index("Skenario")
    x_labels = ["Bersih\n(Baseline)", "SNR 15 dB\n(Ramai Wajar)", "SNR 5 dB\n(Suara Bising)"]
    station_wer = [
        s.loc["baseline", "WER_Corpus_%"],
        s.loc["e1_station_snr15", "WER_Corpus_%"],
        s.loc["e1_station_snr5", "WER_Corpus_%"],
    ]
    babble_wer = [
        s.loc["baseline", "WER_Corpus_%"],
        s.loc["e1_babble_snr15", "WER_Corpus_%"],
        s.loc["e1_babble_snr5", "WER_Corpus_%"],
    ]

    plt.figure(figsize=(8, 5))
    plt.plot(x_labels, station_wer, marker="o", linewidth=2, label="Station Noise", color="#2E86AB")
    plt.plot(x_labels, babble_wer, marker="s", linewidth=2, label="Babble Noise (Suara Orang)", color="#D1495B")

    for i, val in enumerate(station_wer):
        offset = -1.6 if i == 1 else 0.8
        plt.text(i, val + offset, f"{val:.2f}%", ha="center", fontsize=9, color="#2E86AB")
    for i, val in enumerate(babble_wer):
        if i > 0:
            plt.text(i, val + 0.9, f"{val:.2f}%", ha="center", fontsize=9, color="#D1495B")

    plt.title("Dampak Kebisingan (E1) terhadap WER Faster-Whisper")
    plt.xlabel("Tingkat Kebisingan")
    plt.ylabel("WER Corpus (%)")
    plt.ylim(min(station_wer + babble_wer) - 5, max(station_wer + babble_wer) + 5)
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "03_e1_noise_wer.png", dpi=300)
    plt.close()


def plot_duel_model(duel: pd.DataFrame):
    conditions = ["Bersih (Normal)", "Station Noise 5 dB", "Babble Noise 5 dB"]
    wh_wer = duel[duel["Model"] == "Faster-Whisper (Small)"]["WER_Corpus_%"].tolist()
    w2v_wer = duel[duel["Model"] == "Wav2Vec 2.0 (CTC)"]["WER_Corpus_%"].tolist()

    x = np.arange(len(conditions))
    width = 0.35

    plt.figure(figsize=(8, 5))
    b1 = plt.bar(x - width / 2, wh_wer, width, label="Faster-Whisper (Encoder-Decoder)", color="#2E86AB")
    b2 = plt.bar(x + width / 2, w2v_wer, width, label="Wav2Vec 2.0 (CTC)", color="#E07A5F")

    add_bar_labels(b1, "{:.2f}%", gap=1.0)
    add_bar_labels(b2, "{:.2f}%", gap=1.0)

    plt.title("Perbandingan WER: Faster-Whisper vs Wav2Vec 2.0")
    plt.xlabel("Kondisi Audio")
    plt.ylabel("WER Corpus (%)")
    plt.xticks(x, conditions)
    plt.ylim(0, max(wh_wer + w2v_wer) + 10)
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "04_duel_whisper_wav2vec.png", dpi=300)
    plt.close()


def plot_rtf_all(summary: pd.DataFrame):
    keep = [
        "baseline", "e3a_prompt", "e2_cepat",
        "e1_station_snr15", "e1_station_snr5",
        "e1_babble_snr15", "e1_babble_snr5",
        "wav2vec_baseline", "wav2vec_station_snr5", "wav2vec_babble_snr5",
    ]
    short_names = [
        "Baseline", "E3a Prompt", "E2 Cepat",
        "Station 15dB", "Station 5dB",
        "Babble 15dB", "Babble 5dB",
        "W2V Bersih", "W2V Stat 5dB", "W2V Bab 5dB",
    ]
    sub = summary.set_index("Skenario").loc[keep]
    rtf_vals = sub["RTF_Mean"].tolist()

    plt.figure(figsize=(10, 5))
    bars = plt.bar(short_names, rtf_vals, color="#4A90E2")
    plt.axhline(1.0, color="#D1495B", linestyle="--", linewidth=1.5, label="Batas Real-Time (RTF = 1.0)")

    add_bar_labels(bars, "{:.3f}", gap=0.025)

    plt.title("Real-Time Factor (RTF) Rata-rata di Semua Skenario")
    plt.xlabel("Skenario")
    plt.ylabel("RTF")
    plt.xticks(rotation=25, ha="right")
    plt.ylim(0, max(1.15, max(rtf_vals) + 0.15))
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    plt.legend()
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "05_rtf_semua_skenario.png", dpi=300)
    plt.close()


def run_analysis():
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(RESULTS_PATH)

    summary_df = build_summary_table(df)
    duel_df = build_duel_table(df)
    e2_df = build_e2_paired_table(df)
    spk_df, jenis_df, err_df = build_error_analysis_tables(df)

    plot_e3_wer_cer(summary_df)
    plot_e3_intent_slot(summary_df)
    plot_e1_noise(summary_df)
    plot_duel_model(duel_df)
    plot_rtf_all(summary_df)

    print("TABEL 1: RINGKASAN LENGKAP")
    print(summary_df[["Skenario", "N", "WER_Corpus_%", "CER_Mean_%", "Intent_Acc_%", "Slot_Acc_%", "NonNull_F1_%", "First_Partial_Med_s", "Final_Lat_Med_s", "RTF_Mean"]].to_string(index=False))

    print("\nTABEL 2: DUEL MODEL (WHISPER VS WAV2VEC 2.0)")
    print(duel_df.to_string(index=False))

    print("\nTABEL 3: E2 PAIRED (10 ID KALIMAT SAMA, N=50)")
    print(e2_df[["Skenario", "N", "Durasi_Mean_s", "WER_Corpus_%", "CER_Mean_%", "Intent_Acc_%", "NonNull_F1_%", "RTF_Mean"]].to_string(index=False))

    print("\nTABEL 4A: WER MEAN (%) PER SPEAKER")
    print(spk_df.to_string())

run_analysis()