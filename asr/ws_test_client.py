import argparse
import asyncio
import json
import time

import numpy as np
import websockets
from faster_whisper.audio import decode_audio

SR = 16000


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--url", default="ws://127.0.0.1:8000/ws/asr")
    ap.add_argument("--chunk-ms", type=int, default=100)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--tail-silence-s", type=float, default=1.5)
    ap.add_argument("--partial-every", type=float, default=None)
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--odd-bytes", action="store_true",
                    help="uji: kirim chunk dengan panjang ganjil (server harus tetap benar)")
    args = ap.parse_args()

    audio = decode_audio(args.file, sampling_rate=SR)
    audio = np.concatenate([audio, np.zeros(int(args.tail_silence_s * SR), dtype=np.float32)])
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    step = int(SR * args.chunk_ms / 1000) * 2
    if args.odd_bytes:
        step += 1

    async with websockets.connect(args.url, max_size=None) as ws:
        t0 = time.monotonic()
        stopped = asyncio.Event()

        async def reader():
            async for raw in ws:
                m = json.loads(raw)
                typ = m.pop("type")
                print(f"[{time.monotonic() - t0:6.2f}s] {typ:<13} {json.dumps(m, ensure_ascii=False)}")
                if typ == "stopped":
                    stopped.set()
                    return

        rtask = asyncio.create_task(reader())
        cfg = {"type": "start"}
        if args.prompt:
            cfg["prompt"] = args.prompt
        if args.partial_every:
            cfg["partial_every_s"] = args.partial_every
        if len(cfg) > 1:
            await ws.send(json.dumps(cfg))

        for i in range(0, len(pcm), step):
            await ws.send(pcm[i:i + step])
            if not args.fast:
                await asyncio.sleep(args.chunk_ms / 1000)
        print(f"[{time.monotonic() - t0:6.2f}s] (audio selesai dikirim)")
        await ws.send(json.dumps({"type": "stop"}))
        await asyncio.wait_for(stopped.wait(), timeout=120)
        await rtask


if __name__ == "__main__":
    asyncio.run(main())