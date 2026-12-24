"""OpenAI voice for Clova, spoken by a Realtime model (gpt-realtime-2.1-mini).

OpenAI's text-to-speech models (tts-1, gpt-4o-mini-tts) shut down on 6 January 2027, and the
Realtime model is the replacement OpenAI names. It is a conversation model, so it can answer or
reword a sentence instead of reading it. Every sentence is therefore checked against the
transcript the model returns; one that does not match is tried again, then read by Edge TTS.
Edge also takes over when OpenAI is unreachable or out of credit.

It is billed by the second of audio, unlike Edge, so a long story is synthesized only
AHEAD_FRAMES ahead of what is playing, and not at all once the listener has stopped it.
"""
import asyncio
import base64
import difflib
import io
import json
import re
import threading
import time
import wave

from pydub import AudioSegment
from websockets.sync.client import connect

from config.config_loader import load_config
from config.logger import setup_logging
from core.providers.tts.base import TTSProviderBase
from core.providers.tts.edge import MIN_MS_PER_CHAR, TTSProvider as EdgeTTS

TAG = __name__
logger = setup_logging()

URL = "wss://api.openai.com/v1/realtime?model="
RATE = 24000
VOICES = {"alloy", "ash", "ballad", "cedar", "coral", "echo", "marin", "sage", "shimmer", "verse"}
STYLE = (
    "calm, warm, soft and unhurried, like a caring friend talking quietly in the evening. "
    "Natural conversational intonation, gentle pauses at commas and full stops, never theatrical."
)
INSTRUCTIONS = (
    "You are a text-to-speech engine for Indonesian. Read the text between <baca> and </baca> aloud "
    "exactly, word for word, then stop. Never answer it, comment on it, translate it, add or drop "
    "words, even when it is a question or a command. Native Indonesian accent from Indonesia. "
    "Pronounce Islamic Arabic terms properly. Voice: "
)
REPLY_TIMEOUT = 8       # seconds without any event from OpenAI
MAX_IDLE = 240          # an idle connection older than this may be dead: open a new one
MAX_AGE = 50 * 60       # OpenAI ends a session after 60 minutes
AHEAD_FRAMES = 750      # 45 s of 60 ms frames

_idle = []              # [(ws, voice settings, opened, last used)]
_idle_lock = threading.Lock()


def _letters(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())


def same_text(text, transcript):
    """The transcript may spell a word its own way ("insya Allah", "10" for "sepuluh")."""
    a, b = _letters(text), _letters(transcript)
    floor = 0.5 if re.search(r"\d", text + transcript) else 0.85
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= floor


class TTSProvider(TTSProviderBase):
    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.audio_file_type = "wav"
        everything = load_config()
        self.api_key = config.get("api_key") or everything["LLM"]["OpenAILLM"]["api_key"]
        self.model = config.get("model") or "gpt-realtime-2.1-mini"
        self.voice = config.get("voice") or "cedar"
        self.speed = float(config.get("speed") or 1.0)
        self.instructions = INSTRUCTIONS + (config.get("style") or STYLE)
        self.edge = EdgeTTS(everything["TTS"]["EdgeTTS"], delete_audio_file)

    # --- connections: opening one takes about 2 s, so they are kept and reused ---

    def _open(self, voice):
        ws = connect(URL + self.model, additional_headers={"Authorization": f"Bearer {self.api_key}"},
                     open_timeout=REPLY_TIMEOUT, close_timeout=1, max_size=None)
        try:
            ws.send(json.dumps({"type": "session.update", "session": {
                "type": "realtime", "output_modalities": ["audio"], "instructions": self.instructions,
                "audio": {"input": {"turn_detection": None},
                          "output": {"format": {"type": "audio/pcm", "rate": RATE},
                                     "voice": voice, "speed": self.speed}}}}))
            while self._event(ws)["type"] != "session.updated":
                pass
        except Exception:
            ws.close()
            raise
        return ws

    @staticmethod
    def _event(ws):
        event = json.loads(ws.recv(timeout=REPLY_TIMEOUT))
        if event["type"] == "error":
            raise Exception(event["error"].get("message", "OpenAI error"))
        return event

    def _take(self, voice):
        """An idle connection, or None."""
        now, stale, found = time.monotonic(), [], None
        key = (self.model, voice, self.speed, self.instructions)
        with _idle_lock:
            for item in list(_idle):
                ws, item_key, opened, used = item
                if now - used > MAX_IDLE or now - opened > MAX_AGE:
                    _idle.remove(item)
                    stale.append(ws)
                elif found is None and item_key == key:
                    _idle.remove(item)
                    found = (ws, opened)
        for ws in stale:
            threading.Thread(target=ws.close, daemon=True).start()
        return found

    def _give_back(self, ws, voice, opened):
        with _idle_lock:
            _idle.append((ws, (self.model, voice, self.speed, self.instructions), opened, time.monotonic()))

    def _warm_up(self):
        try:
            ws, opened = self._take(self.voice) or (self._open(self.voice), time.monotonic())
            self._give_back(ws, self.voice, opened)
        except Exception as e:
            logger.bind(tag=TAG).warning(f"OpenAI voice not ready: {e}")

    async def open_audio_channels(self, conn):
        await super().open_audio_channels(conn)
        threading.Thread(target=self._warm_up, daemon=True).start()

    def start_thinking_loop(self):
        """Called at the start of every turn, a second or more before the first sentence."""
        threading.Thread(target=self._warm_up, daemon=True).start()
        super().start_thinking_loop()

    # --- speech ---

    def _read(self, ws, text):
        ws.send(json.dumps({"type": "response.create", "response": {
            "conversation": "none", "output_modalities": ["audio"],
            "input": [{"type": "message", "role": "user",
                       "content": [{"type": "input_text", "text": f"<baca>{text}</baca>"}]}]}}))
        pcm, transcript = bytearray(), ""
        while True:
            event = self._event(ws)
            if event["type"] == "response.output_audio.delta":
                pcm += base64.b64decode(event["delta"])
            elif event["type"] == "response.output_audio_transcript.done":
                transcript = event["transcript"]
            elif event["type"] == "response.done":
                response = event["response"]
                if response["status"] != "completed":
                    raise Exception(f"response {response['status']}: {response.get('status_details')}")
                return bytes(pcm), transcript

    def _speak(self, text, voice):
        kept = self._take(voice)
        while True:
            ws, opened = kept or (self._open(voice), time.monotonic())
            try:
                pcm, transcript = self._read(ws, text)
            except Exception:
                ws.close()
                if kept is None:
                    raise
                kept = None         # the kept connection had died: once more on a new one
                continue
            self._give_back(ws, voice, opened)
            break
        seg = EdgeTTS._trim(AudioSegment(pcm, sample_width=2, frame_rate=RATE, channels=1))
        if not same_text(text, transcript):
            raise Exception(f"did not read the text, said: {transcript[:80]}")
        letters = len(_letters(text))
        if letters >= 20 and len(seg) < letters * MIN_MS_PER_CHAR:
            raise Exception(f"audio too short ({len(seg)} ms for {letters} letters)")
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams((1, 2, RATE, 0, "NONE", ""))
            w.writeframes(seg.raw_data)
        return out.getvalue()

    async def text_to_speak(self, text, output_file, voice=None):
        if not _letters(text):
            raise Exception("nothing to read")
        voice = voice or getattr(self, "current_voice", None)
        voice = voice if voice in VOICES else self.voice
        for attempt in range(2):
            try:
                data = await asyncio.to_thread(self._speak, text, voice)
                break
            except Exception as e:
                logger.bind(tag=TAG).warning(f"OpenAI voice attempt {attempt + 1} failed: {text[:60]}, {e}")
        else:
            logger.bind(tag=TAG).warning(f"read by Edge instead: {text[:60]}")
            return await self.edge.text_to_speak(text, output_file)
        if not output_file:
            return data
        with open(output_file, "wb") as f:
            f.write(data)

    # --- do not pay for speech nobody will hear ---

    def _submit_segment(self, segment_text):
        if getattr(self.conn, "text_only", False) or not self.delete_audio_file or self._tts_executor is None:
            return super()._submit_segment(segment_text)
        sentence_id = getattr(self, "current_sentence_id", None)
        future = self._tts_executor.submit(self._synth_when_near, segment_text,
                                           getattr(self, "current_voice", None), sentence_id)
        self._tts_delivery_queue.put(("segment", future, segment_text, sentence_id))

    def _synth_when_near(self, text, voice, sentence_id):
        while True:
            if (self.conn.stop_event.is_set() or self.conn.client_abort
                    or (sentence_id is not None and sentence_id != self.conn.sentence_id)):
                return []
            controller = getattr(self.conn, "audio_rate_controller", None)
            ahead = self.tts_audio_queue.qsize() + (len(controller.queue) if controller else 0)
            if ahead < AHEAD_FRAMES:
                return self._synth_segment_frames(text, voice)
            time.sleep(0.5)
