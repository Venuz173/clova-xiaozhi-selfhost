import asyncio, json, time, websockets
async def ask(q):
    hdr = {"Device-Id": "bench:00:00:00:00:01", "Client-Id": "bench", "Protocol-Version": "1"}
    async with websockets.connect("ws://127.0.0.1:8000/xiaozhi/v1/", additional_headers=hdr) as ws:
        await ws.send(json.dumps({"type":"hello","version":1,"transport":"websocket","audio_params":{"format":"opus","sample_rate":16000,"channels":1,"frame_duration":60}}))
        await ws.recv(); await asyncio.sleep(1)
        t0=time.time(); await ws.send(json.dumps({"type":"listen","state":"detect","text":q}))
        first=None; sents=[]
        try:
            while True:
                m = await asyncio.wait_for(ws.recv(), 60)
                if isinstance(m, bytes):
                    first = first or time.time()-t0; continue
                d=json.loads(m)
                if d.get("type")=="tts" and d.get("state")=="sentence_start": sents.append(d.get("text",""))
                if d.get("type")=="tts" and d.get("state")=="stop" and sents: break
                if len(sents) >= 6: break
        except Exception as e: sents.append(f"<{type(e).__name__}>")
        print(f"{q!r}: first audio {first and round(first,2)}s | {' '.join(sents)[:220]}")
async def main():
    for q in ["Halo, apa kabar?", "Jam berapa sekarang?", "Ceritakan kisah Nabi Yunus.", "Sudah dulu ya, dadah."]:
        await ask(q)
asyncio.run(main())
