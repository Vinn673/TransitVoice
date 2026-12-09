import asyncio
import json
import websockets

async def test():
    uri = "ws://127.0.0.1:8000/ws/asr"

    async with websockets.connect(uri) as ws:
        # terima pesan ready
        ready = await ws.recv()
        print("SERVER:", ready)

        # kirim konfigurasi awal
        await ws.send(json.dumps({
            "type": "start",
            "partial_every_s": 1.0
        }))

        response = await ws.recv()
        print("SERVER:", response)

        # ping untuk mengecek koneksi
        await ws.send(json.dumps({"type": "ping"}))

        response = await ws.recv()
        print("SERVER:", response)

        # stop session
        await ws.send(json.dumps({"type": "stop"}))

        response = await ws.recv()
        print("SERVER:", response)

asyncio.run(test())