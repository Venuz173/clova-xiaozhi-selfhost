"""Clova: play Quran recitation (mp3quran.net) or a podcast episode (Apple Podcasts search + RSS)
on the speaker, by voice.

Playback reuses play_youtube's streaming queue (`_play_queue`): ffmpeg reads the MP3 URL as it
plays, the wake word pauses it for a question and it resumes afterwards. Tracks are passed with
source "mytube" so that queue stays silent (its announcements are Vietnamese) and never tops up
with "related" songs: only what was asked for plays.

YouTube is left out on purpose: YouTube refuses downloads from data-center addresses such as
this VPS ("Sign in to confirm you're not a bot").
"""

import asyncio
import difflib
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from html import unescape
from typing import TYPE_CHECKING

from config.logger import setup_logging
from plugins_func.register import register_function, ToolType, ActionResponse, Action
from plugins_func.functions.play_youtube import _play_queue, _say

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
            "'putar kajian Ustadz Adi Hidayat' (kind=podcast, query='Adi Hidayat'), 'putar podcast Rodja "
            "tentang sabar' (podcast, query='Rodja', episode='sabar'). Tidak bisa memutar YouTube."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["murottal", "podcast"]},
                "surah": {"type": "integer", "description": "Nomor surat 1 sampai 114, untuk murottal."},
                "reciter": {"type": "string", "description": "Nama qari bila disebut, misalnya Alafasi, Sudais, Minshawi, Husary, Ghamdi."},
                "query": {"type": "string", "description": "Nama podcast, ustadz, atau topik untuk mencari podcast."},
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


def find_episode(query, episode=None):
    """(url, podcast title, episode title) from Apple Podcasts search and the show's RSS feed."""
    q = urllib.parse.quote(query)
    results = json.loads(_get(f"https://itunes.apple.com/search?media=podcast&country=id&limit=8&term={q}"))["results"]
    # Rank shows by how much of the request their name carries ("Adi Hidayat Official" before a
    # show that merely mentions him beside someone else), keeping Apple's order for ties.
    wanted = set(_norm_words(query)) - STOPWORDS
    def rank(item):
        i, show = item
        name = f"{show.get('collectionName', '')} {show.get('artistName', '')}"
        words = set(_norm_words(name))
        return (-len(wanted & words), len(words - wanted), i)
    for _, show in sorted(enumerate(results), key=rank):
        feed = show.get("feedUrl")
        if not feed:
            continue
        try:
            xml = _get(feed, timeout=25).decode("utf-8", "ignore")
        except Exception as e:
            logger.bind(tag=TAG).warning(f"feed {feed}: {e}")
            continue
        items = []
        for it in re.findall(r"<item\b.*?</item>", xml, re.S)[:200]:
            t = re.search(r"<title>(.*?)</title>", it, re.S)
            e = re.search(r"<enclosure[^>]*\burl=\"([^\"]+)\"", it)
            if e:
                title = unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1) if t else "")).strip()
                items.append((title, unescape(e.group(1))))
        if not items:
            continue
        pick = items[0]
        if episode:
            words = set(_norm_words(episode))
            scored = [(len(words & set(_norm_words(t))), -i, (t, u)) for i, (t, u) in enumerate(items)]
            best = max(scored)
            if best[0] > 0:
                pick = best[2]
        return pick[1], show.get("collectionName", query), pick[0]
    return None, None, None


STOPWORDS = {"ustadz", "ustad", "ust", "kajian", "podcast", "ceramah", "official", "channel", "audio", "dan", "the"}


def _norm_words(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) > 2]


def _spoken(text, limit=80):
    """A title safe to read aloud: no symbols or brackets, cut at a word boundary."""
    text = re.sub(r"[\[\]\(\)\{\}|#*_~\"<>]", " ", text or "")
    text = re.sub(r"\s+", " ", text).strip()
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
    if not (query or "").strip():
        return "Podcast atau kajian siapa yang mau diputar?", None, None
    url, show, title = find_episode(query.strip(), episode)
    if not url:
        return f"Maaf, saya tidak menemukan podcast {query}.", None, None
    return f"Baik, saya putarkan {_spoken(show, 50)}, episode {_spoken(title)}.", f"podcast:{url[-60:]}", url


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
        return ActionResponse(action=Action.RESPONSE, response="Tidak ada audio yang sedang diputar.")
    conn._yt_session = None
    return ActionResponse(action=Action.RESPONSE, response="Baik, saya hentikan.")
