"""Clova: play Quran recitation (mp3quran.net) or a podcast episode (Apple Podcasts search + RSS)
on the speaker, by voice.

Playback reuses play_youtube's streaming queue (`_play_queue`): ffmpeg reads the MP3 URL as it
plays, and one press of the Action button stops it for good (see _stop_on_press). Tracks are passed with
source "mytube" so that queue stays silent (its announcements are Vietnamese) and never tops up
with "related" songs: only what was asked for plays.

YouTube is left out on purpose: YouTube refuses downloads from data-center addresses such as
this VPS ("Sign in to confirm you're not a bot").
"""

import asyncio
import datetime
import difflib
import os
import uuid
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from html import unescape
from typing import TYPE_CHECKING

from config.logger import setup_logging
from plugins_func.register import register_function, ToolType, ActionResponse, Action
from plugins_func.functions.play_youtube import _play_queue, _say
from core.providers.tts.dto.dto import TTSMessageDTO, SentenceType, ContentType

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

TAG = __name__
logger = setup_logging()

UA = {"User-Agent": "Mozilla/5.0 (clova-audio)"}
RECITERS_URL = "https://mp3quran.net/api/v3/reciters?language=eng"
DEFAULT_RECITER = "Mishary Alafasi"
_reciters = {"at": 0.0, "list": []}
_lock = threading.Lock()

SURAH_NAMES = [
    "Al-Fatihah", "Al-Baqarah", "Ali Imran", "An-Nisa", "Al-Maidah", "Al-Anam", "Al-Araf", "Al-Anfal",
    "At-Taubah", "Yunus", "Hud", "Yusuf", "Ar-Rad", "Ibrahim", "Al-Hijr", "An-Nahl", "Al-Isra",
    "Al-Kahfi", "Maryam", "Taha", "Al-Anbiya", "Al-Hajj", "Al-Muminun", "An-Nur", "Al-Furqan",
    "Asy-Syuara", "An-Naml", "Al-Qasas", "Al-Ankabut", "Ar-Rum", "Luqman", "As-Sajdah", "Al-Ahzab",
    "Saba", "Fatir", "Yasin", "As-Saffat", "Sad", "Az-Zumar", "Ghafir", "Fussilat", "Asy-Syura",
    "Az-Zukhruf", "Ad-Dukhan", "Al-Jasiyah", "Al-Ahqaf", "Muhammad", "Al-Fath", "Al-Hujurat", "Qaf",
    "Az-Zariyat", "At-Tur", "An-Najm", "Al-Qamar", "Ar-Rahman", "Al-Waqiah", "Al-Hadid",
    "Al-Mujadilah", "Al-Hasyr", "Al-Mumtahanah", "As-Saff", "Al-Jumuah", "Al-Munafiqun",
    "At-Tagabun", "At-Talaq", "At-Tahrim", "Al-Mulk", "Al-Qalam", "Al-Haqqah", "Al-Maarij", "Nuh",
    "Al-Jinn", "Al-Muzzammil", "Al-Muddassir", "Al-Qiyamah", "Al-Insan", "Al-Mursalat", "An-Naba",
    "An-Naziat", "Abasa", "At-Takwir", "Al-Infitar", "Al-Mutaffifin", "Al-Insyiqaq", "Al-Buruj",
    "At-Tariq", "Al-Ala", "Al-Gasyiyah", "Al-Fajr", "Al-Balad", "Asy-Syams", "Al-Lail", "Ad-Duha",
    "Asy-Syarh", "At-Tin", "Al-Alaq", "Al-Qadr", "Al-Bayyinah", "Az-Zalzalah", "Al-Adiyat",
    "Al-Qariah", "At-Takasur", "Al-Asr", "Al-Humazah", "Al-Fil", "Quraisy", "Al-Maun", "Al-Kausar",
    "Al-Kafirun", "An-Nasr", "Al-Lahab", "Al-Ikhlas", "Al-Falaq", "An-Nas",
]

play_audio_desc = {
    "type": "function",
    "function": {
        "name": "play_audio",
        "description": (
            "Putar audio di speaker ini: murottal Al-Quran per surat, atau episode podcast (termasuk kajian "
            "dan ceramah yang tersedia sebagai podcast). Pakai saat pengguna minta diputarkan murottal, "
            "bacaan surat, ngaji, kajian, ceramah, atau podcast. Contoh: 'putar surat Al-Mulk' "
            "(kind=murottal, surah=67), 'putar Yasin suara Sudais' (murottal, 36, reciter=Sudais), "
            "'putar kajian Ustadz Firanda' (kind=podcast, query='Firanda Andirja'), 'putar kajian Ustadz "
            "Syafiq tentang sabar' (podcast, query='Syafiq Riza Basalamah', episode='sabar'), 'putar Radio "
            "Rodja' (podcast, query='Rodja'), 'putar kajian' tanpa nama (podcast, query kosong). Tidak bisa "
            "memutar YouTube."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["murottal", "podcast"]},
                "surah": {"type": "integer", "description": "Nomor surat 1 sampai 114, untuk murottal."},
                "reciter": {"type": "string", "description": "Nama qari bila disebut, misalnya Alafasi, Sudais, Minshawi, Husary, Ghamdi."},
                "query": {"type": "string", "description": "Nama ustadz atau nama podcast saja (topik masuk ke episode). Kosongkan bila tidak disebut."},
                "episode": {"type": "string", "description": "Judul atau topik episode bila disebut; kosongkan untuk episode terbaru."},
            },
            "required": ["kind"],
        },
    },
}

stop_audio_desc = {
    "type": "function",
    "function": {
        "name": "stop_audio",
        "description": (
            "Hentikan murottal atau podcast yang sedang diputar di speaker ini. Pakai saat pengguna bilang "
            "berhenti, stop, matikan, sudah, cukup, saat audio sedang diputar."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}


def _get(url, timeout=20):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def _reciter_list():
    with _lock:
        if _reciters["list"] and time.time() - _reciters["at"] < 86400:
            return _reciters["list"]
    data = json.loads(_get(RECITERS_URL))["reciters"]
    with _lock:
        _reciters.update(at=time.time(), list=data)
    return data


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _skeleton(s):
    """Consonants only, doubles and h dropped: spoken and catalog spellings of a name differ in their
    vowels (Sudais / Alsudaes, Husary / Al-Hussary, Muaiqly / Al Meaqli)."""
    s = re.sub(r"[aeiouyh]", "", _norm(s))
    return re.sub(r"(.)\1+", r"\1", s)


def _name_score(wanted, name):
    if not wanted:
        return 0.0
    undouble = lambda s: re.sub(r"(.)\1+", r"\1", _norm(s))
    if undouble(wanted) in undouble(name):
        return 1.0
    ratio = difflib.SequenceMatcher(None, _norm(wanted), _norm(name)).ratio()
    words = [w for w in re.findall(r"[a-z]+", wanted.lower()) if len(w) > 2]
    if words and all(len(_skeleton(w)) >= 3 and _skeleton(w) in _skeleton(name) for w in words):
        return 0.9 + 0.09 * ratio  # several names can share a skeleton: the closer spelling wins
    return ratio


def find_recitation(surah, reciter=None):
    """(url, reciter name) of a full-surah MP3, or (None, None)."""
    wanted = (reciter or "").strip() or DEFAULT_RECITER
    candidates = []
    for r in _reciter_list():
        score = _name_score(wanted, r["name"])
        for m in r.get("moshaf", []):
            surahs = {int(x) for x in str(m.get("surah_list", "")).split(",") if x.strip().isdigit()}
            if surah in surahs:
                hafs = 1 if "hafs" in (m.get("name") or "").lower() else 0
                candidates.append((score, hafs, len(surahs), r["name"], m["server"]))
    if not candidates:
        return None, None
    score, _, _, name, server = max(candidates)
    if score < 0.6:  # the named reciter has no such surah: fall back to the default voice
        best = [c for c in candidates if _norm(DEFAULT_RECITER) in _norm(c[3])] or candidates
        _, _, _, name, server = max(best)
    return f"{server}{surah:03d}.mp3", name


# Preferred sources, searched before Apple Podcasts. The listener follows kajian sunnah: Ustadz Firanda
# Andirja, Khalid Basalamah, Syafiq Riza Basalamah and the other teachers heard on Radio Rodja. Most
# episode titles carry the teacher's name; a feed whose titles do not gives it as `author`.
FAVORITE_FEEDS = [
    {"name": "Kumpulan Dakwah Sunnah", "url": "https://anchor.fm/s/dfe55008/podcast/rss"},
    {"name": "Khutbah dan Kajian Pilihan", "url": "https://anchor.fm/s/3c5ec004/podcast/rss"},
    {"name": "Podcast Dakwah Sunnah", "url": "https://anchor.fm/s/dc5438dc/podcast/rss"},
    {"name": "Firanda Andirja Official", "url": "https://anchor.fm/s/2e8effac/podcast/rss", "author": "Firanda Andirja"},
    {"name": "Kajian Ustadz Khalid Basalamah", "url": "https://anchor.fm/s/f01c55c/podcast/rss", "author": "Khalid Basalamah"},
    {"name": "Radio Rodja 756 AM", "url": "https://www.radiorodja.com/feed/podcast/", "author": "Radio Rodja"},
]
# What "putar kajian" with no name plays: the newest episode by one of these.
FAVORITE_TEACHERS = ["Firanda Andirja", "Khalid Basalamah", "Syafiq Riza Basalamah", "Radio Rodja"]
FEED_TTL = 6 * 3600
_pool = {"at": 0.0, "items": []}
_pool_lock = threading.Lock()


def _parse_feed(xml):
    """[(title, url, unix time)] of a podcast RSS document."""
    out = []
    for it in re.findall(r"<item\b.*?</item>", xml, re.S):
        e = re.search(r"<enclosure[^>]*\burl=\"([^\"]+)\"", it)
        if not e:
            continue
        t = re.search(r"<title>(.*?)</title>", it, re.S)
        title = unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1) if t else "")).strip()
        d = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
        try:
            when = parsedate_to_datetime(d.group(1).strip()).timestamp() if d else 0.0
        except (TypeError, ValueError):
            when = 0.0
        out.append((title, unescape(e.group(1)), when))
    return out


def _favorite_items():
    """Every episode of the preferred feeds as dicts, cached for FEED_TTL. A feed that fails keeps
    its previous episodes rather than dropping out of the pool."""
    with _pool_lock:
        if _pool["items"] and time.time() - _pool["at"] < FEED_TTL:
            return _pool["items"]
        old = {}
        for i in _pool["items"]:
            old.setdefault(i["feed"], []).append(i)
        items = []
        for f in FAVORITE_FEEDS:
            try:
                eps = _parse_feed(_get(f["url"], timeout=60).decode("utf-8", "ignore"))
                items += [{"feed": f["name"], "title": t, "url": u, "when": w,
                           "match": f"{t} {f.get('author', '')} {f['name']}"} for t, u, w in eps]
            except Exception as e:
                logger.bind(tag=TAG).warning(f"favorite feed {f['name']}: {e}")
                items += old.get(f["name"], [])
        _pool.update(at=time.time(), items=items)
        logger.bind(tag=TAG).info(f"favorite feeds: {len(items)} episodes")
        return items


def find_favorite(query, episode=None):
    """(url, feed name, episode title) from the preferred feeds, or (None, None, None) when the request
    names someone they do not carry. An empty query means any of FAVORITE_TEACHERS."""
    items = _favorite_items()
    names = [query] if (query or "").strip() else FAVORITE_TEACHERS
    hits = []
    for name in names:
        words = [w for w in _norm_words(name) if w not in STOPWORDS]
        if not words:
            continue
        hits += [i for i in items if all(w in _norm_words(i["match"]) for w in words)]
    if not hits:
        return None, None, None
    pick = max(hits, key=lambda i: i["when"])
    topic = set(_norm_words(episode)) - STOPWORDS if episode else set()
    if topic:
        best = max(hits, key=lambda i: (len(topic & set(_norm_words(i["title"]))), i["when"]))
        if topic & set(_norm_words(best["title"])):
            pick = best
    return pick["url"], pick["feed"], pick["title"]


def _warm_pool():
    try:
        _favorite_items()
    except Exception as e:
        logger.bind(tag=TAG).warning(f"favorite feeds warm-up: {e}")


threading.Thread(target=_warm_pool, name="clova-audio-feeds", daemon=True).start()


def find_episode(query, episode=None):
    """(url, podcast title, episode title) from Apple Podcasts search and the show's RSS feed."""
    q = urllib.parse.quote(query)
    results = json.loads(_get(f"https://itunes.apple.com/search?media=podcast&country=id&limit=8&term={q}"))["results"]
    # Rank shows by how much of the request their name carries ("Adi Hidayat Official" before a
    # show that merely mentions him beside someone else), keeping Apple's order for ties.
    wanted = set(_norm_words(query)) - STOPWORDS
    def rank(item):
        # The show's own name counts first: a one-episode personal podcast whose uploader shares the
        # teacher's name must not win over the teacher's show.
        i, show = item
        title = set(_norm_words(show.get("collectionName", "")))
        artist = set(_norm_words(show.get("artistName", "")))
        return (-len(wanted & title), -len(wanted & artist), len(title - wanted), i)
    for _, show in sorted(enumerate(results), key=rank):
        feed = show.get("feedUrl")
        if not feed:
            continue
        try:
            items = _parse_feed(_get(feed, timeout=25).decode("utf-8", "ignore"))
        except Exception as e:
            logger.bind(tag=TAG).warning(f"feed {feed}: {e}")
            continue
        if not items:
            continue
        pick = max(items, key=lambda i: i[2])  # some feeds list their oldest episode first
        topic = set(_norm_words(episode)) - STOPWORDS if episode else set()
        if topic:
            best = max(items, key=lambda i: (len(topic & set(_norm_words(i[0]))), i[2]))
            if topic & set(_norm_words(best[0])):
                pick = best
        return pick[1], show.get("collectionName", query), pick[0]
    return None, None, None


STOPWORDS = {"ustadz", "ustad", "ust", "ustaz", "kajian", "podcast", "ceramah", "official", "channel", "audio", "dan", "the",
             "tentang", "radio", "syaikh", "syekh"}


def _norm_words(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) > 2]


_DEGREES = re.compile(
    r",?\s*\b(?:Dr|Lc|MA|M\.A|M\.Ag|M\.Pd|M\.Si|ST|S\.T|BA|B\.A|SE|S\.Ag|S\.Pd|Ph\.?D|Hafizhahullah|Hafidzahullah)\b\.?",
    re.IGNORECASE)


def _spoken(text, limit=80):
    """A title safe to read aloud: no episode number, academic degrees or symbols, "Ust." read as
    Ustadz, cut at a word boundary."""
    text = re.sub(r"^\s*(?:eps?\.?\s*)?\d+\s*[-.:)]\s*", "", text or "", flags=re.IGNORECASE)
    text = re.sub(r"\bUst\b\.?", "Ustadz", text)
    text = _DEGREES.sub("", text)
    text = re.sub(r"(Ustadz\s+)+", "Ustadz ", text)
    text = re.sub(r"\s+-\s+", ", ", text)
    text = re.sub(r"[\[\]\(\)\{\}|#*_~\"<>]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,.")
    parts = [p.strip() for p in text.split(", ")]
    text = ", ".join(p for i, p in enumerate(parts) if p and p not in parts[:i])  # name said once
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


async def _start(conn, announce, key, url):
    conn.tts.store_tts_text(conn.sentence_id, announce)
    _say(conn, announce)
    await _play_queue(conn, [{"video_id": key, "title": key, "audio_url": url, "source": "mytube"}])


def _resolve(kind, surah, reciter, query, episode):
    """(announce, key, url) or (error message, None, None). Runs in the plugin's worker thread."""
    if kind == "murottal":
        try:
            n = int(surah or 0)
        except (TypeError, ValueError):
            n = 0
        if not 1 <= n <= 114:
            return "Surat yang mana? Sebutkan nama suratnya.", None, None
        url, name = find_recitation(n, reciter)
        if not url:
            return "Maaf, murottal surat itu belum bisa diputar.", None, None
        return f"Baik, saya putarkan surat {SURAH_NAMES[n - 1]}, dibacakan {name}.", f"quran:{n}", url
    url, show, title = find_favorite(query, episode)
    if not url and (query or "").strip():
        url, show, title = find_episode(query.strip(), episode)
    if not url:
        return f"Maaf, saya tidak menemukan kajian {query}.", None, None
    said = _spoken(title, 110)
    if "rodja" in (show or "").lower() and "rodja" not in said.lower():
        said = f"kajian Radio Rodja, {said}"
    return f"Baik, saya putarkan {said}.", f"podcast:{url[-60:]}", url


@register_function("play_audio", play_audio_desc, ToolType.SYSTEM_CTL)
def play_audio(conn: "ConnectionHandler", kind: str, surah: int = 0, reciter: str = "",
               query: str = "", episode: str = ""):
    try:
        announce, key, url = _resolve(kind, surah, reciter, query, episode)
    except Exception as e:
        logger.bind(tag=TAG).error(f"play_audio lookup: {e}")
        return ActionResponse(action=Action.RESPONSE, response="Maaf, layanan audionya sedang tidak bisa dihubungi.")
    if not url:
        return ActionResponse(action=Action.RESPONSE, response=announce)
    if not conn.loop.is_running():
        return ActionResponse(action=Action.RESPONSE, response="Sistem sedang sibuk, coba lagi sebentar.")
    logger.bind(tag=TAG).info(f"play_audio: {key} -> {url}")
    task = asyncio.run_coroutine_threadsafe(_start(conn, announce, key, url), conn.loop)

    def _done(f):
        try:
            f.result()
        except Exception as e:
            conn.logger.bind(tag=TAG).error(f"play_audio: {e}")

    task.add_done_callback(_done)
    return ActionResponse(action=Action.RECORD, result="sedang diputar", response=announce)


@register_function("stop_audio", stop_audio_desc, ToolType.SYSTEM_CTL)
def stop_audio(conn: "ConnectionHandler"):
    if not getattr(conn, "_yt_session", None):
        return ActionResponse(action=Action.RESPONSE, response="Baik, audionya sudah berhenti.")
    conn._yt_session = None
    return ActionResponse(action=Action.RESPONSE, response="Baik, saya hentikan.")


def _stop_on_press():
    """One press of the Action button ends the recording. The queue's own rule is to resume it after
    12 seconds without speech or once a question is answered, so a listener who pressed only to stop
    heard it start again; and Clova cannot hear "Alexa" while it plays, so the button is the one way
    to stop. The press arrives as an "abort" message. Speech picked up by the microphone interrupts
    by another path (startToChat) and still resumes: background talk must not end a dzikir."""
    from core.handle.textHandler.abortMessageHandler import AbortTextMessageHandler
    if getattr(AbortTextMessageHandler, "_clova_patched", False):
        return
    original = AbortTextMessageHandler.handle

    async def handle(self, conn, msg_json):
        if getattr(conn, "_yt_session", None):
            conn._yt_session = None
            logger.bind(tag=TAG).info("audio stopped by the Action button")
        return await original(self, conn, msg_json)

    AbortTextMessageHandler.handle = handle
    AbortTextMessageHandler._clova_patched = True


_stop_on_press()


# --- Scheduled dzikir -------------------------------------------------------------------------
# The server cannot reach the speaker first: Clova connects only after the wake word or the Action
# button. A cron job on Clova presses the Action button at these times (see clova/clova-sched); a
# connection inside a slot's window plays its recording at once, once a day, instead of waiting
# for speech. Times are WIB (the container runs with TZ=Asia/Jakarta).
SCHEDULE = [
    {"key": "pagi", "start": "06:00", "window_min": 10, "announce": "Assalamu'alaikum. Waktunya dzikir pagi.",
     "url": "https://anchor.fm/s/b44f920/podcast/play/50736897/https%3A%2F%2Fd3ctxlq1ktw2nl.cloudfront.net%2Fstaging%2F2022-3-18%2F2cec0cfb-2893-d31c-bd26-9854cfc59ff6.mp3"},
    {"key": "petang", "start": "17:00", "window_min": 10, "announce": "Assalamu'alaikum. Waktunya dzikir petang.",
     "url": "https://anchor.fm/s/b44f920/podcast/play/50737493/https%3A%2F%2Fd3ctxlq1ktw2nl.cloudfront.net%2Fstaging%2F2022-3-18%2F1096f551-96c1-a554-89a6-114d8e773b75.mp3"},
]
SCHEDULE_STATE = os.path.join("tmp", "clova_schedule_done.json")
_sched_lock = threading.Lock()


def _claim(mark):
    """True the first time `mark` is claimed (one reminder per day and slot), recorded on disk so a
    restart in the middle of a window does not repeat it."""
    with _sched_lock:
        try:
            done = json.load(open(SCHEDULE_STATE, encoding="utf-8"))
        except (OSError, ValueError):
            done = []
        if mark in done:
            return False
        done = (done + [mark])[-60:]
        try:
            with open(SCHEDULE_STATE, "w", encoding="utf-8") as f:
                json.dump(done, f)
        except OSError as e:
            logger.bind(tag=TAG).warning(f"schedule state: {e}")
        return True


def _speak(conn, text):
    """Say one announcement as a complete turn of its own."""
    conn.tts.tts_text_queue.put(TTSMessageDTO(sentence_id=conn.sentence_id, sentence_type=SentenceType.MIDDLE,
                                              content_type=ContentType.TEXT, content_detail=text))
    conn.tts.store_tts_text(conn.sentence_id, text)
    conn.tts.tts_text_queue.put(TTSMessageDTO(sentence_id=conn.sentence_id, sentence_type=SentenceType.LAST,
                                              content_type=ContentType.ACTION))


async def on_hello(conn):
    """Called after the welcome of every connection: a connection inside a reminder's window (prayer
    time, sahur, imsak, dzikir, the family agenda) hears it at once, each once per day. Reminders
    due in the same minute are said together; a recording (dzikir, murottal) plays after them."""
    from plugins_func.functions import clova_prayer, clova_telegram
    device = getattr(conn, "device_id", None) or ""
    try:
        due, day = await asyncio.to_thread(clova_prayer.due_events, device, SCHEDULE)
        due = [ev for ev in due if _claim(f"{device}:{day.isoformat()}:{ev['key']}")]
        texts = []
        for ev in due:
            text = ev["announce"]
            texts.append(await asyncio.to_thread(text) if callable(text) else text)
        url = next((ev["url"] for ev in due if ev.get("url")), None)
        surah = next((ev["surah"] for ev in due if ev.get("surah")), None)
        if not url and surah:
            url, _ = await asyncio.to_thread(find_recitation, surah)
        waiting = await asyncio.to_thread(clova_telegram.pending_count)
    except Exception as e:
        logger.bind(tag=TAG).error(f"schedule lookup: {e}")
        return
    if not due and not waiting:
        return
    for _ in range(50):  # the TTS of a new connection comes up a moment after hello
        if getattr(conn, "tts", None):
            break
        await asyncio.sleep(0.1)
    else:
        logger.bind(tag=TAG).warning("scheduled reminder: no TTS on this connection")
        return
    # Telegram messages are taken only now, on a connection that can say them.
    inbox = await asyncio.to_thread(clova_telegram.take) if waiting else []
    msg_text, voices = clova_telegram.spoken_parts(inbox)
    if msg_text:
        texts.append(msg_text)
    await asyncio.sleep(0.5)
    keys = ",".join([ev["key"] for ev in due] + (["telegram"] if inbox else []))
    songs = [{"video_id": f"local:{p}", "title": "pesan", "audio_url": p, "source": "local",
              "_silent": True} for p in voices]  # no "Mở bài ..." from the player
    if url:
        songs.append({"video_id": f"jadwal:{keys}", "title": f"jadwal:{keys}", "audio_url": url, "source": "mytube"})
    logger.bind(tag=TAG).info(f"scheduled {keys}" + (f" + {len(songs)} audio" if songs else ""))
    conn.client_abort = False
    conn.sentence_id = uuid.uuid4().hex
    conn.tts.tts_text_queue.put(TTSMessageDTO(sentence_id=conn.sentence_id, sentence_type=SentenceType.FIRST,
                                              content_type=ContentType.ACTION))
    try:
        text = " ".join(t for t in texts if t)
        if songs:
            conn.tts.store_tts_text(conn.sentence_id, text)
            _say(conn, text)
            await _play_queue(conn, songs)
        else:
            _speak(conn, text)
    except Exception as e:
        logger.bind(tag=TAG).error(f"scheduled {keys}: {e}")


async def http_inbox(request):
    """GET /clova/inbox: "1" when the speaker should press its Action button now to play a family
    message from Telegram, else "0". Asked by Clova's cron script every minute."""
    from aiohttp import web
    from plugins_func.functions import clova_telegram
    try:
        press = await asyncio.to_thread(clova_telegram.want_press)
    except Exception as e:
        logger.bind(tag=TAG).error(f"http inbox: {e}")
        press = False
    return web.Response(text="1\n" if press else "0\n", content_type="text/plain")


async def http_schedule(request):
    """GET /clova/schedule?mac=..: the UTC minutes ("HH:MM", one per line) at which the speaker
    presses its Action button over the next day and a half. Served to Clova's cron script."""
    from aiohttp import web
    from plugins_func.functions import clova_prayer
    mac = request.query.get("mac") or request.headers.get("Device-Id", "")
    try:
        lines = await asyncio.to_thread(clova_prayer.schedule_lines, mac, SCHEDULE)
    except Exception as e:
        logger.bind(tag=TAG).error(f"http schedule: {e}")
        return web.Response(status=503, text="error\n")
    return web.Response(text="".join(f"{t}\n" for t in lines), content_type="text/plain")


prayer_desc = {
    "type": "function",
    "function": {
        "name": "prayer_times",
        "description": (
            "Bacakan jadwal sholat hari ini (dan imsak saat Ramadhan) untuk lokasi speaker ini, dari "
            "jadwal Kemenag. Pakai saat ditanya jadwal sholat, jam berapa adzan, kapan maghrib, kapan "
            "imsak, kapan berbuka."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}


@register_function("prayer_times", prayer_desc, ToolType.SYSTEM_CTL)
def prayer_times(conn: "ConnectionHandler"):
    from plugins_func.functions import clova_prayer
    try:
        text = clova_prayer.today_summary(getattr(conn, "device_id", None))
    except Exception as e:
        logger.bind(tag=TAG).error(f"prayer_times: {e}")
        text = None
    return ActionResponse(action=Action.RESPONSE,
                          response=text or "Maaf, jadwal sholat belum tersedia. Lokasi speaker belum diatur.")


agenda_desc = {
    "type": "function",
    "function": {
        "name": "family_agenda",
        "description": (
            "Bacakan agenda keluarga (rutinitas harian dan acara Google Calendar) untuk hari ini atau "
            "besok. Pakai saat ditanya agenda hari ini, jadwal hari ini, kegiatan besok, ada acara apa."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "day": {"type": "string", "enum": ["hari ini", "besok"], "description": "Hari yang ditanya"},
            },
        },
    },
}


@register_function("family_agenda", agenda_desc, ToolType.SYSTEM_CTL)
def family_agenda(conn: "ConnectionHandler", day: str = "hari ini"):
    from plugins_func.functions import clova_agenda, clova_prayer
    try:
        loc = clova_prayer.location_for(getattr(conn, "device_id", None))
        today = clova_prayer.local_now(loc[0]).date() if loc else datetime.date.today()
        which = "besok" if "besok" in (day or "") else "hari ini"
        date = today + datetime.timedelta(days=1) if which == "besok" else today
        text = clova_agenda.summary(date, getattr(conn, "device_id", None), which)
    except Exception as e:
        logger.bind(tag=TAG).error(f"family_agenda: {e}")
        text = "Maaf, agenda belum bisa dibacakan."
    return ActionResponse(action=Action.RESPONSE, response=text)
