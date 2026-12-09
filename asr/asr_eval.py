import time
from pathlib import Path
from typing import Optional, Union

import numpy as np

try:
    from .vad_stream import SR, UtteranceSegmenter, run_file, transcribe_audio
except ImportError:  # Support the standalone evaluation scripts run from asr/.
    from vad_stream import SR, UtteranceSegmenter, run_file, transcribe_audio

WAV2VEC_DEFAULT = "indonesian-nlp/wav2vec2-large-xlsr-indonesian"

_WHISPER = {}
_W2V = {}


# Util
def _to_audio(wav) -> np.ndarray:
    if isinstance(wav, np.ndarray):
        return np.ascontiguousarray(wav, dtype=np.float32).reshape(-1)
    from faster_whisper.audio import decode_audio
    return decode_audio(str(Path(wav)), sampling_rate=SR)


def load_whisper(model_size="small", device="cpu", compute_type="int8", cpu_threads=4):
    key = (model_size, device, compute_type, cpu_threads)

    if key not in _WHISPER:
        from faster_whisper import WhisperModel

        kw = dict(device=device, compute_type=compute_type, cpu_threads=cpu_threads)
        m = WhisperModel(model_size, **kw)
        transcribe_audio(m, np.zeros(SR * 2, dtype=np.float32), None, 1)

        _WHISPER[key] = m

    return _WHISPER[key]


# Faster-whisper + VAD
def stream_transcribe(wav: Union[str, Path, np.ndarray], prompt: Optional[str] = None, *,
                      beam: int = 1, chunk_ms: int = 100, tail_silence_s: float = 1.2,
                      partial_every_s: Optional[float] = None, fallback_whole: bool = False,
                      model=None, segmenter: Optional[UtteranceSegmenter] = None) -> dict:
    model = model or load_whisper()
    audio = _to_audio(wav)
    audio_s = len(audio) / SR
    seg = segmenter or UtteranceSegmenter(partial_every_s=partial_every_s)

    res = run_file(None, seg, model, prompt=prompt, beam=beam, chunk_ms=chunk_ms,
                   tail_silence_s=tail_silence_s, audio=audio, quiet=True)
    utts = [r for r in res if r["kind"] == "speech_end"]
    n_discarded = sum(1 for r in res if r["kind"] == "discarded")

    fallback_used = False
    if not utts and fallback_whole and audio_s > 0:
        text, dt = transcribe_audio(model, audio, prompt, beam)
        utts = [{"text": text, "finalization_latency_s": dt, "duration_s": audio_s,
                 "first_partial_latency_s": None, "reason": "fallback_whole"}]
        fallback_used = True

    text = " ".join(u["text"] for u in utts if u.get("text")).strip()
    proc = sum(u["finalization_latency_s"] for u in utts)
    return {
        "text": text,
        "audio_s": audio_s,
        "proc_s": proc,
        "rtf": proc / audio_s if audio_s else None,
        "n_utterances": len(utts) if not fallback_used else 0,
        "n_discarded": n_discarded,
        "vad_fallback": fallback_used,
        "first_partial_latency_s": utts[0].get("first_partial_latency_s") if utts else None,
        "finalization_latency_s": utts[-1]["finalization_latency_s"] if utts else None,
        "utterances": utts,
    }


# Wav2Vec 2.0
def transcribe_wav2vec(wav: Union[str, Path, np.ndarray], model_id: str = WAV2VEC_DEFAULT,
                       device: str = "cpu") -> dict:
    try:
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    except ImportError as e:
        raise ImportError("transcribe_wav2vec butuh torch dan transformers: "
                          "python -m pip install torch transformers") from e

    key = (model_id, device)
    if key not in _W2V:
        processor = Wav2Vec2Processor.from_pretrained(model_id)
        model = Wav2Vec2ForCTC.from_pretrained(model_id).to(device).eval()
        with torch.no_grad():  # warm-up
            x = processor(np.zeros(SR * 2, dtype=np.float32), sampling_rate=SR, return_tensors="pt")
            model(x.input_values.to(device))
        _W2V[key] = (processor, model)
    processor, model = _W2V[key]

    audio = _to_audio(wav)
    audio_s = len(audio) / SR
    t0 = time.perf_counter()
    inputs = processor(audio, sampling_rate=SR, return_tensors="pt")
    with torch.no_grad():
        logits = model(inputs.input_values.to(device)).logits
    pred_ids = torch.argmax(logits, dim=-1)
    text = processor.batch_decode(pred_ids)[0].strip()
    proc = time.perf_counter() - t0
    return {"text": text, "audio_s": audio_s, "proc_s": proc,
            "rtf": proc / audio_s if audio_s else None, "model_id": model_id}



import re


def normalize_text(text: str) -> str:
    """Normalisasi teks sebelum menghitung WER."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    return " ".join(text.split())


def calculate_wer(reference: str, hypothesis: str) -> dict:
    """Menghitung WER menggunakan edit distance."""
    ref = normalize_text(reference).split()
    hyp = normalize_text(hypothesis).split()

    n = len(ref)
    m = len(hyp)

    # Dynamic programming untuk menghitung edit distance
    dp = [[0] * (m + 1) for _ in range(n + 1)]

    for i in range(n + 1):
        dp[i][0] = i

    for j in range(m + 1):
        dp[0][j] = j

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref[i - 1] == hyp[j - 1]:
                cost = 0
            else:
                cost = 1

            dp[i][j] = min(
                dp[i - 1][j] + 1,       # Deletion
                dp[i][j - 1] + 1,       # Insertion
                dp[i - 1][j - 1] + cost # Substitution
            )

    errors = dp[n][m]

    return {
        "wer": errors / n if n else 0,
        "errors": errors,
        "reference_words": n
    }
