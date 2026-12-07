import argparse
import glob
import os
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

SR = 16000
FRAME = 512                     
FRAME_S = FRAME / SR
CONTEXT = 64


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    return np.frombuffer(pcm_bytes, dtype="<i2").astype(np.float32) / 32768.0


# VAD
class StreamingSileroVAD:
    def __init__(self):
        from faster_whisper.vad import get_vad_model
        self.session = get_vad_model().session
        self.reset()

    def reset(self):
        self.h = np.zeros((1, 1, 128), dtype=np.float32)
        self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.ctx = np.zeros(CONTEXT, dtype=np.float32)

    def probs(self, audio: np.ndarray) -> np.ndarray:
        n = len(audio) // FRAME
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        frames = np.ascontiguousarray(audio[: n * FRAME], dtype=np.float32).reshape(n, FRAME)
        ctxs = np.empty((n, CONTEXT), dtype=np.float32)
        ctxs[0] = self.ctx
        if n > 1:
            ctxs[1:] = frames[:-1, -CONTEXT:]
        batch = np.concatenate([ctxs, frames], axis=1)
        out, self.h, self.c = self.session.run(
            None, {"input": batch, "h": self.h, "c": self.c}
        )
        self.ctx = frames[-1, -CONTEXT:].copy()
        return np.asarray(out).reshape(-1)


# Segmenter
@dataclass
class Event:
    kind: str                    # speech_start | partial | speech_end | discarded
    t: float                     # detik audio (sejak stream mulai) saat event terdeteksi
    audio: Optional[np.ndarray] = None
    info: Dict = field(default_factory=dict)


class UtteranceSegmenter:
    def __init__(self, vad: Optional[StreamingSileroVAD] = None, threshold=0.5,
                 neg_threshold=0.35, min_speech_ms=250, end_silence_ms=700,
                 pre_roll_ms=300, tail_ms=200, max_utterance_s=20.0,
                 partial_every_s: Optional[float] = None, partial_window_s=15.0):
        self.vad = vad or StreamingSileroVAD()
        self.threshold = threshold
        self.neg_threshold = neg_threshold
        self.min_speech_ms = min_speech_ms
        self.end_silence_frames = max(1, round(end_silence_ms / 1000 / FRAME_S))
        self.pre_roll_frames = max(0, round(pre_roll_ms / 1000 / FRAME_S))
        self.tail_frames = max(0, round(tail_ms / 1000 / FRAME_S))
        self.max_utterance_s = max_utterance_s
        self.partial_every_s = partial_every_s
        self.partial_window_s = partial_window_s
        self.reset()

    # state
    def reset(self):
        self.vad.reset()
        self._pending = np.zeros(0, dtype=np.float32)
        self._frame_idx = 0
        self._pre = deque(maxlen=self.pre_roll_frames or None)
        self._speaking = False
        self._utt: List[np.ndarray] = []
        self._silence_run = 0
        self._speech_frames = 0
        self._t_speech = 0.0
        self._last_partial_t = 0.0

    @property
    def t(self) -> float:
        return self._frame_idx * FRAME_S

    @property
    def speaking(self) -> bool:
        return self._speaking

    # API
    def feed(self, samples: np.ndarray) -> List[Event]:
        samples = np.asarray(samples, dtype=np.float32).reshape(-1)
        buf = np.concatenate([self._pending, samples]) if len(self._pending) else samples
        n = len(buf) // FRAME
        self._pending = buf[n * FRAME:].copy()
        events: List[Event] = []
        if n == 0:
            return events
        frames = buf[: n * FRAME]
        probs = self.vad.probs(frames)
        for i in range(n):
            events.extend(self._step(frames[i * FRAME:(i + 1) * FRAME].copy(), float(probs[i])))
        return events

    def flush(self) -> List[Event]:
        events: List[Event] = []
        if len(self._pending):
            pad = np.zeros(FRAME - len(self._pending), dtype=np.float32)
            events.extend(self.feed(pad))
        if self._speaking:
            events.append(self._finish(self.t, "stream_end"))
        return events

    # internal
    def _step(self, frame: np.ndarray, p: float) -> List[Event]:
        self._frame_idx += 1
        t = self.t
        ev: List[Event] = []

        if not self._speaking:
            if p >= self.threshold:
                self._speaking = True
                self._utt = list(self._pre) + [frame]
                self._pre.clear()
                self._speech_frames = 1
                self._silence_run = 0
                self._t_speech = t - FRAME_S
                self._last_partial_t = t
                ev.append(Event("speech_start", self._t_speech))
            else:
                self._pre.append(frame)
            return ev

        self._utt.append(frame)
        if p >= self.neg_threshold:
            self._silence_run = 0
            if p >= self.threshold:
                self._speech_frames += 1
        else:
            self._silence_run += 1

        ended = self._silence_run >= self.end_silence_frames
        too_long = len(self._utt) * FRAME_S >= self.max_utterance_s

        if (self.partial_every_s and not ended and not too_long
                and (t - self._last_partial_t) >= self.partial_every_s):
            self._last_partial_t = t
            win = int(self.partial_window_s * SR)
            ev.append(Event("partial", t, np.concatenate(self._utt)[-win:],
                            {"t_speech_start": self._t_speech}))

        if ended:
            ev.append(self._finish(t, "silence"))
        elif too_long:
            ev.append(self._finish(t, "max_length"))
        return ev

    def _finish(self, t: float, reason: str) -> Event:
        drop = max(0, self._silence_run - self.tail_frames)
        frames = self._utt[: len(self._utt) - drop] if drop else self._utt
        audio = np.concatenate(frames)
        speech_ms = self._speech_frames * FRAME_S * 1000
        info = {
            "t_speech_start": self._t_speech,
            "t_end": t,
            "reason": reason,
            "duration_s": len(audio) / SR,
            "speech_s": speech_ms / 1000,
            "endpoint_delay_s": self._silence_run * FRAME_S if reason == "silence" else 0.0,
        }
        kind = "discarded" if speech_ms < self.min_speech_ms else "speech_end"
        self._speaking = False
        self._utt = []
        self._silence_run = 0
        self._speech_frames = 0
        self._pre.clear()
        return Event(kind, t, audio, info)


# transkripsi
def transcribe_audio(model, audio: np.ndarray, prompt: Optional[str] = None, beam: int = 1):
    t0 = time.perf_counter()
    segments, _ = model.transcribe(
        audio, language="id", beam_size=beam, initial_prompt=prompt,
        condition_on_previous_text=False, vad_filter=False,
    )
    text = " ".join(s.text.strip() for s in segments).strip()
    return text, time.perf_counter() - t0


# demo file
def run_file(path, seg: UtteranceSegmenter, model=None, prompt=None, beam=1,
             chunk_ms=100, tail_silence_s=1.2, audio=None, quiet=False):
    if audio is None:
        from faster_whisper.audio import decode_audio
        audio = decode_audio(path, sampling_rate=SR)
    audio = np.concatenate([audio, np.zeros(int(tail_silence_s * SR), dtype=np.float32)])
    seg.reset()
    results, partial_lat = [], {}

    def log(msg):
        if not quiet:
            print(msg)

    def handle(ev: Event):
        if ev.kind == "speech_start":
            log(f"  [{ev.t:6.2f}s] speech_start")
        elif ev.kind == "partial":
            line = f"  [{ev.t:6.2f}s] partial ({len(ev.audio) / SR:.1f}s audio)"
            if model is not None:
                text, dt = transcribe_audio(model, ev.audio, prompt, beam)
                key = ev.info["t_speech_start"]
                line += f" proses {dt:.2f}s: {text}"
                if key not in partial_lat:
                    partial_lat[key] = (ev.t - key) + dt
                    line += f"  [first_partial_latency {partial_lat[key]:.2f}s]"
            log(line)
        elif ev.kind in ("speech_end", "discarded"):
            i = ev.info
            line = (f"  [{ev.t:6.2f}s] {ev.kind} alasan={i['reason']} durasi={i['duration_s']:.2f}s "
                    f"suara={i['speech_s']:.2f}s jeda_endpoint={i['endpoint_delay_s']:.2f}s")
            rec = dict(i, kind=ev.kind, first_partial_latency_s=partial_lat.get(i['t_speech_start']))
            if model is not None and ev.kind == "speech_end":
                text, dt = transcribe_audio(model, ev.audio, prompt, beam)
                rec.update(text=text, finalization_latency_s=dt, rtf=dt / i["duration_s"])
                line += f"\n      final ({dt:.2f}s, RTF {dt / i['duration_s']:.2f}): {text}"
            log(line)
            results.append(rec)

    chunk = int(SR * chunk_ms / 1000)
    for i in range(0, len(audio), chunk):
        for ev in seg.feed(audio[i:i + chunk]):
            handle(ev)
    for ev in seg.flush():
        handle(ev)
    return results


DEFAULT_KEYS = ["k01_normal", "k21_normal", "k25_normal", "k01_cepat"]
EXTS = (".wav", ".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".opus", ".aac", ".webm", ".wma")


def pick_default_files(directory):
    allf = sorted(p for p in glob.glob(os.path.join(directory, "*")) if p.lower().endswith(EXTS))
    picked = []
    for k in DEFAULT_KEYS:
        hit = [p for p in allf if k in os.path.basename(p).lower()]
        if hit:
            picked.append(hit[0])
    return picked or allf[:4]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dir", default="dataset_spk01")
    ap.add_argument("--transcribe", action="store_true")
    ap.add_argument("--model", default="small")
    ap.add_argument("--beam", type=int, default=1)
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--partial-every", type=float, default=None)
    ap.add_argument("--chunk-ms", type=int, default=100)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--neg-threshold", type=float, default=0.35)
    ap.add_argument("--end-silence-ms", type=int, default=700)
    ap.add_argument("--max-utterance-s", type=float, default=20.0)
    args = ap.parse_args()

    files = args.files or pick_default_files(args.dir)
    if not files:
        sys.exit(f"Tidak ada file audio. Beri path file, atau pastikan folder '{args.dir}' ada.")

    model = None
    if args.transcribe:
        from faster_whisper import WhisperModel
        t0 = time.perf_counter()
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        print(f"load model: {time.perf_counter() - t0:.2f}s")
        from faster_whisper.audio import decode_audio  # warm-up
        transcribe_audio(model, decode_audio(files[0], sampling_rate=SR)[: SR * 3], args.prompt, args.beam)

    seg = UtteranceSegmenter(threshold=args.threshold, neg_threshold=args.neg_threshold,
                             end_silence_ms=args.end_silence_ms,
                             max_utterance_s=args.max_utterance_s,
                             partial_every_s=args.partial_every)
    for f in files:
        print(f"\n== {os.path.basename(f)}")
        res = run_file(f, seg, model, args.prompt, args.beam, args.chunk_ms)
        n = sum(1 for r in res if r["kind"] == "speech_end")
        print(f"  -> {n} ucapan terdeteksi")


if __name__ == "__main__":
    main()
