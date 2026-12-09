import argparse
import asyncio
import io
import json
import re
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from asr import asr_eval
from logic.intent_slot import respond
from asr.vad_stream import SR, StreamingSileroVAD, UtteranceSegmenter, pcm16_to_float32, transcribe_audio

ASR_PROMPT = (
    "RailTalk, BNI City, Soekarno-Hatta, Dukuh Atas, "
    "Sudirman, Tangerang, Bogor, Bekasi, Depok, Halim, "
    "KRL, MRT, LRT, Kereta Bandara, QRIS."
)

CFG = {
    "mock": False,
    "model": "small",
    "beam": 1,
    "prompt": ASR_PROMPT,
    "partial_every_s": None,
    "end_silence_ms": 700,
    "voice": "voices/id_ID-news_tts-medium.onnx"
}

STATE = {"model": None, "voice": None}
ASR_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="asr")
NLU_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nlu")
TTS_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts")

PELAFALAN = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    StreamingSileroVAD()
    if not CFG["mock"]:
        loop = asyncio.get_running_loop()
        print(f"Memuat faster-whisper {CFG['model']} int8...")
        STATE["model"] = await loop.run_in_executor(
            ASR_EXEC, lambda: asr_eval.load_whisper(CFG["model"])
        )
        print("Model siap")
    else:
        print("Mode MOCK: transkrip palsu, bukan hasil ASR sungguhan.")
    yield

app = FastAPI(title="RailTalk ASR", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# Transkripsi
def _do_transcribe(audio: np.ndarray, prompt, beam):
    if CFG["mock"]:
        t0 = time.perf_counter()
        time.sleep(min(0.3 + 0.1 * len(audio) / SR, 1.5))
        return f"[mock] ucapan {len(audio) / SR:.1f} detik", time.perf_counter() - t0
    return transcribe_audio(STATE["model"], audio, prompt, beam)


# Endpoints
@app.get("/")
async def home():
    return {
        "message": "Welcome to RailTalk ASR Server",
        "status": "running",
        "mode": "mock" if CFG["mock"] else "production",
        "endpoints": {
            "health": "/health",
            "websocket": "/ws/asr",
            "tts": "/tts"
        }
    }

@app.get("/health")
async def health():
    return {"status": "ok", "mock": CFG["mock"], "model": CFG["model"],
            "tts_voice_loaded": STATE["voice"] is not None}

@app.websocket("/ws/asr")
async def ws_asr(ws: WebSocket):
    await ws.accept()
    loop = asyncio.get_running_loop()
    session = {"prompt": CFG["prompt"], "beam": CFG["beam"]}
    seg = UtteranceSegmenter(end_silence_ms=CFG["end_silence_ms"],
                             partial_every_s=CFG["partial_every_s"])
    jobs: asyncio.Queue = asyncio.Queue()
    send_lock = asyncio.Lock()
    st = {"utt_id": 0, "busy": False, "wall_start": {}, "fpl": {}, "finished": set()}

    async def send(obj):
        async with send_lock:
            await ws.send_json(obj)

    async def worker():
        while True:
            job = await jobs.get()
            try:
                kind, uid = job["kind"], job["utt_id"]
                if kind == "partial" and (uid in st["finished"] or not jobs.empty()):
                    continue  
                st["busy"] = True
                text, dt = await loop.run_in_executor(
                    ASR_EXEC, _do_transcribe, job["audio"], session["prompt"], session["beam"])
                st["busy"] = False
                now = time.monotonic()
                if kind == "partial":
                    if uid in st["finished"]:
                        continue
                    msg = {"type": "partial", "utterance_id": uid, "text": text,
                           "audio_s": round(len(job["audio"]) / SR, 2), "proc_s": round(dt, 3)}
                    if uid not in st["fpl"]:
                        st["fpl"][uid] = round(now - st["wall_start"][uid], 3)
                        msg["first_partial_latency_s"] = st["fpl"][uid]
                    await send(msg)
                else:
                    dur = job["info"]["duration_s"]
                    fin = now - job["t_end_wall"]

                    # Kirim hasil ASR final
                    await send({
                        "type": "final", "utterance_id": uid, "text": text,
                        "duration_s": round(dur, 2),
                        "endpoint_delay_s": round(job["info"]["endpoint_delay_s"], 2),
                        "finalization_latency_s": round(fin, 3),
                        "proc_s": round(dt, 3),
                        "rtf": round(dt / dur, 3) if dur else None,
                        "first_partial_latency_s": st["fpl"].get(uid),
                        "total_after_speech_s": round(job["info"]["endpoint_delay_s"] + fin, 3),
                        "reason": job["info"]["reason"],
                    })

                    # Proses hasil transkripsi menggunakan NLU
                    try:
                        nlu_result = await loop.run_in_executor(
                            NLU_EXEC, respond, text
                        )

                        await send({
                            "type": "response",
                            "utterance_id": uid,
                            **nlu_result
                        })
                    except Exception as e:
                        await send({
                            "type": "nlu_error",
                            "utterance_id": uid,
                            "message": f"Pemrosesan NLU gagal: {e}"
                        })
            except Exception as e:  
                st["busy"] = False
                try:
                    await send({"type": "error", "message": f"transkripsi gagal: {e}"})
                except Exception:
                    pass
            finally:
                jobs.task_done()

    async def handle_events(events):
        for ev in events:
            if ev.kind == "speech_start":
                st["utt_id"] += 1
                st["wall_start"][st["utt_id"]] = time.monotonic()
                await send({"type": "speech_start", "utterance_id": st["utt_id"],
                            "t": round(ev.t, 2)})
            elif ev.kind == "partial":
                if not st["busy"] and jobs.empty():
                    jobs.put_nowait({"kind": "partial", "utt_id": st["utt_id"], "audio": ev.audio})
            elif ev.kind == "speech_end":
                uid = st["utt_id"]
                st["finished"].add(uid)
                await send({"type": "processing", "utterance_id": uid})
                jobs.put_nowait({"kind": "final", "utt_id": uid, "audio": ev.audio,
                                 "info": ev.info, "t_end_wall": time.monotonic()})
            elif ev.kind == "discarded":
                st["finished"].add(st["utt_id"])
                await send({"type": "discarded", "utterance_id": st["utt_id"],
                            "reason": "terlalu singkat"})

    worker_task = asyncio.create_task(worker())
    await send({"type": "ready", "sample_rate": SR, "format": "pcm_s16le", "channels": 1,
                "mock": CFG["mock"], "model": CFG["model"],
                "partial_every_s": CFG["partial_every_s"],
                "end_silence_ms": CFG["end_silence_ms"]})

    leftover = b""
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                data = leftover + msg["bytes"]
                n = len(data) // 2 * 2
                leftover = data[n:]
                if n:
                    await handle_events(seg.feed(pcm16_to_float32(data[:n])))
            elif msg.get("text") is not None:
                try:
                    cmd = json.loads(msg["text"])
                except json.JSONDecodeError:
                    await send({"type": "error", "message": "pesan teks harus JSON"})
                    continue
                kind = cmd.get("type")
                if kind == "start":
                    if "prompt" in cmd:
                        session["prompt"] = cmd["prompt"] or None
                    if "beam" in cmd:
                        session["beam"] = int(cmd["beam"])
                    if "partial_every_s" in cmd:
                        seg.partial_every_s = cmd["partial_every_s"] or None
                    await send({"type": "started", "prompt": session["prompt"],
                                "beam": session["beam"], "partial_every_s": seg.partial_every_s})
                elif kind == "stop":
                    await handle_events(seg.flush())
                    await jobs.join()
                    await send({"type": "stopped"})
                elif kind == "reset":
                    seg.reset()
                    leftover = b""
                    await send({"type": "reset_done"})
                elif kind == "ping":
                    await send({"type": "pong"})
                elif kind == "query":
                    query_id = cmd.get("query_id")
                    text = str(cmd.get("text", "")).strip()
                    if not text:
                        await send({"type": "error", "query_id": query_id, "message": "teks pertanyaan kosong"})
                        continue
                    try:
                        nlu_result = await loop.run_in_executor(NLU_EXEC, respond, text)
                        await send({"type": "response", "query_id": query_id, "text": text, **nlu_result})
                    except Exception as e:
                        await send({"type": "nlu_error", "query_id": query_id, "message": f"Pemrosesan NLU gagal: {e}"})
                else:
                    await send({"type": "error", "message": f"tipe tidak dikenal: {kind}"})
    except Exception as e:
        if type(e).__name__ not in ("WebSocketDisconnect", "ConnectionClosedOK",
                                    "ConnectionClosedError", "RuntimeError"):
            print("ws error:", repr(e))
    finally:
        worker_task.cancel()


# TTS
class TTSRequest(BaseModel):
    text: str


def _apply_pelafalan(text: str) -> str:
    for k, v in PELAFALAN.items():
        text = re.sub(rf"\b{re.escape(k)}\b", v, text)
    return text


def _synth(text: str) -> bytes:
    if STATE["voice"] is None:
        from piper import PiperVoice
        STATE["voice"] = PiperVoice.load(CFG["voice"])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        STATE["voice"].synthesize_wav(_apply_pelafalan(text), w)
    return buf.getvalue()


@app.post("/tts")
async def tts(req: TTSRequest):
    text = req.text.strip()
    if not text:
        return JSONResponse({"error": "text kosong"}, status_code=400)
    if len(text) > 600:
        return JSONResponse({"error": "text terlalu panjang (maks 600 karakter)"}, status_code=400)

    tts_text = text.replace("BNI City", "B N I Siti")
    tts_text = tts_text.replace("bni city", "B N I Siti")


    loop = asyncio.get_running_loop()
    try:
        wav_bytes = await loop.run_in_executor(TTS_EXEC, _synth, tts_text)
    except FileNotFoundError:
        return JSONResponse(
            {"error": f"voice Piper tidak ditemukan: {CFG['voice']}. Download: "
                      "python -m piper.download_voices id_ID-news_tts-medium --download-dir voices"},
            status_code=503)
    except Exception as e:
        return JSONResponse({"error": f"TTS gagal: {e}"}, status_code=500)
    
    return Response(content=wav_bytes, media_type="audio/wav")


# main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--model", default="small")
    ap.add_argument("--beam", type=int, default=1)
    ap.add_argument("--prompt", default=ASR_PROMPT)
    ap.add_argument("--partial-every", type=float, default=None)
    ap.add_argument("--end-silence-ms", type=int, default=700)
    ap.add_argument("--voice", default=CFG["voice"])
    a = ap.parse_args()
    CFG.update(mock=a.mock, model=a.model, beam=a.beam, prompt=a.prompt,
               partial_every_s=a.partial_every, end_silence_ms=a.end_silence_ms, voice=a.voice)
    import uvicorn
    uvicorn.run(app, host=a.host, port=a.port, log_level="info")


if __name__ == "__main__":
    main()
