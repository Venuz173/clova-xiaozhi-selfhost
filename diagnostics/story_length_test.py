import asyncio, json, time, websockets
async def main():
    hdr = {"Device-Id": "bench:00:00:00:00:01", "Client-Id": "bench", "Protocol-Version": "1"}
    async with websockets.connect("ws://127.0.0.1:8000/xiaozhi/v1/", additional_headers=hdr, max_size=None) as ws:
        await ws.send(json.dumps({"type":"hello","version":1,"transport":"websocket","audio_params":{"format":"opus","sample_rate":16000,"channels":1,"frame_duration":60}}))
        await ws.recv(); await asyncio.sleep(1)
        t0 = time.time()
        await ws.send(json.dumps({"type":"listen","state":"detect","text":"Ceritakan kisah Nabi Nuh."}))
        frames = 0; sents = []; first = None
        while True:
            m = await asyncio.wait_for(ws.recv(), 120)
            if isinstance(m, bytes):
                frames += 1; first = first or time.time() - t0; continue
            d = json.loads(m)
            if d.get("type") == "tts" and d.get("state") == "sentence_start": sents.append(d.get("text", ""))
            if d.get("type") == "tts" and d.get("state") == "stop": break
        text = " ".join(sents)
        print(f"first audio {first:.1f}s, sentences {len(sents)}, words {len(text.split())}, audio {frames*0.06/60:.1f} min")
        print(text)
asyncio.run(main())
