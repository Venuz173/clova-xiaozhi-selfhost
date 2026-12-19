import io
import os
import re
import uuid
import edge_tts
from datetime import datetime
from pydub import AudioSegment
from pydub.silence import detect_leading_silence
from core.providers.tts.base import TTSProviderBase

# Clova override of the Edge provider (Indonesian only):
# 1. Trim Edge's built-in leading/trailing silence (~0.4-0.6 s each side). Sentences are
#    synthesized one by one, so that padding became ~1 s of dead air between every sentence,
#    which made speech sound halting ("berebet").
# 2. Reject audio far too short for its text (Edge sometimes ends a stream early), so the
#    base class retries instead of playing half a sentence.
# Output is WAV; set `format: wav` for this provider in data-config.yaml.

SILENCE_DBFS = -45
KEEP_HEAD_MS = 40
KEEP_TAIL_MS = 160
MIN_MS_PER_CHAR = 25  # normal Indonesian speech is ~60-70 ms per character

# Indonesian voices read "Allah" as "Alah". When "llah" follows a or u (Allah, Subhanallah,
# shallallahu, radhiyallahu, Abdullah) it is pronounced with a heavy "lloh"; after i
# (Bismillah, Alhamdulillah) it stays light, so those are left alone.
# `allah_spelling` in the TTS config picks the spelling the voice reads, e.g. "Alloh" or "Aulloh".
_AFTER_A = re.compile(r"(?<=[aA])llah", re.IGNORECASE)
_AFTER_U = re.compile(r"(?<=[uU])llah", re.IGNORECASE)


def fix_allah(text, spelling="Alloh"):
    tail = spelling[1:] if spelling[:1].lower() == "a" else spelling
    return _AFTER_U.sub("lloh", _AFTER_A.sub(tail, text))


class TTSProvider(TTSProviderBase):
    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        self.voice = config.get("private_voice") or config.get("voice")
        self.audio_file_type = config.get("format", "wav")
        self.rate = str(config.get("rate") or "+0%")    # e.g. "-10%" speaks 10% slower
        self.pitch = str(config.get("pitch") or "+0Hz")
        self.allah_spelling = str(config.get("allah_spelling") or "Alloh")

    def generate_filename(self, extension=".wav"):
        return os.path.join(
            self.output_file,
            f"tts-{datetime.now().date()}@{uuid.uuid4().hex}{extension}",
        )

    async def _synth_mp3(self, text, voice):
        audio = b""
        communicate = edge_tts.Communicate(text, voice=voice, rate=self.rate, pitch=self.pitch)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio += chunk["data"]
        return audio

    @staticmethod
    def _trim(seg):
        head = detect_leading_silence(seg, silence_threshold=SILENCE_DBFS)
        tail = detect_leading_silence(seg.reverse(), silence_threshold=SILENCE_DBFS)
        start = max(0, head - KEEP_HEAD_MS)
        end = min(len(seg), len(seg) - tail + KEEP_TAIL_MS)
        return seg[start:end] if end > start else seg

    async def text_to_speak(self, text, output_file, voice=None):
        try:
            mp3 = await self._synth_mp3(fix_allah(text, self.allah_spelling), voice or getattr(self, "current_voice", None) or self.voice)
            if not mp3:
                raise Exception("no audio")
            seg = self._trim(AudioSegment.from_file(io.BytesIO(mp3), format="mp3"))
            letters = sum(ch.isalnum() for ch in text)
            if letters >= 20 and len(seg) < letters * MIN_MS_PER_CHAR:
                raise Exception(f"audio too short ({len(seg)} ms for {letters} chars), retrying")
            buf = io.BytesIO()
            seg.export(buf, format="wav")
            data = buf.getvalue()
            if output_file:
                os.makedirs(os.path.dirname(output_file), exist_ok=True)
                with open(output_file, "wb") as f:
                    f.write(data)
            else:
                return data
        except Exception as e:
            raise Exception(f"Edge TTS请求失败: {e}")
