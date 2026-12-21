"""Clova: messages from the family's Telegram bot, played on the speaker.

A voice note plays in the sender's own voice; a text is read aloud ("Pesan dari Ayah: ...").
The bot answers only the Telegram accounts listed in data/clova/telegram.json; anyone else is
told their numeric id (so the owner can add it) and nothing reaches the speaker.

The server cannot reach the speaker first. Clova's cron script asks GET /clova/inbox every minute
and presses its Action button when the answer is "1"; the connection that follows plays the
waiting messages (clova_audio.on_hello calls take()). Messages that arrive in the quiet hours wait
until they end.

Files, all optional (the bot stays off without a token):
  data/clova/telegram.token   the bot token from @BotFather, one line
  data/clova/telegram.json    {"izin": {"123456789": "Ayah"}, "jam_tenang": ["21:00", "04:30"]}
"""

import datetime
import fcntl
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import uuid

from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

TOKEN_FILE = os.path.join("data", "clova", "telegram.token")
CONF_FILE = os.path.join("data", "clova", "telegram.json")
INBOX_DIR = os.path.join("tmp", "clova_inbox")
INBOX_FILE = os.path.join(INBOX_DIR, "inbox.json")
OFFSET_FILE = os.path.join(INBOX_DIR, "offset")
LOCK_FILE = os.path.join(INBOX_DIR, "bot.lock")
API = "https://api.telegram.org"
MAX_TEXT = 600            # characters read aloud
MAX_VOICE_S = 300         # longest voice note accepted
MAX_FILE = 15 * 1024 * 1024
PRESS_TRIES = 3           # Action presses per message before the sender hears it did not arrive
PRESS_GAP_S = 90          # between presses for the same message
KEEP_HOURS = 24           # a message nobody heard by then is dropped (and the sender told)

_lock = threading.Lock()
_started = False


# --- Settings ------------------------------------------------------------------------------------

def _token():
    try:
        return open(TOKEN_FILE, encoding="utf-8").read().strip()
    except OSError:
        return ""


def _conf():
    try:
        return json.load(open(CONF_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _allowed():
    """{user id (str): name said aloud}."""
    return {str(k): str(v) for k, v in (_conf().get("izin") or {}).items()}


def _hm(s):
    h, m = s.split(":")
    return datetime.time(int(h), int(m))


def quiet_until(now=None):
    """The datetime the quiet hours end, if `now` (local time) falls inside them, else None."""
    now = now or datetime.datetime.now()
    span = _conf().get("jam_tenang")
    if not span or len(span) != 2:
        return None
    try:
        start, end = _hm(span[0]), _hm(span[1])
    except (ValueError, AttributeError):
        return None
    t = now.time()
    if start <= end:
        inside = start <= t < end
    else:  # over midnight, e.g. 21:00 to 04:30
        inside = t >= start or t < end
    if not inside:
        return None
    until = datetime.datetime.combine(now.date(), end)
    return until if until > now else until + datetime.timedelta(days=1)


# --- Telegram API ---------------------------------------------------------------------------------

def _call(method, http_timeout=20, **params):
    token = _token()
    if not token:
        return None
    data = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}).encode()
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=http_timeout) as r:
        out = json.loads(r.read().decode("utf-8"))
    return out.get("result") if out.get("ok") else None


def send(chat_id, text):
    try:
        _call("sendMessage", chat_id=chat_id, text=text)
    except Exception as e:
        logger.bind(tag=TAG).warning(f"telegram send: {type(e).__name__}")


def _download(file_id, dest):
    info = _call("getFile", file_id=file_id)
    if not info or not info.get("file_path"):
        return False
    if int(info.get("file_size") or 0) > MAX_FILE:
        return False
    url = f"{API}/file/bot{_token()}/{info['file_path']}"
    with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
        f.write(r.read(MAX_FILE + 1))
    return os.path.getsize(dest) <= MAX_FILE


# --- The inbox ------------------------------------------------------------------------------------

def _load():
    try:
        return json.load(open(INBOX_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items):
    tmp = INBOX_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    os.replace(tmp, INBOX_FILE)


def _add(item):
    with _lock:
        items = _load()
        items.append(item)
        _save(items)


def pending_count(now=None):
    """Messages waiting to be heard now (none during the quiet hours)."""
    if quiet_until(now):
        return 0
    return len(_load())


def want_press(now=None):
    """True when the speaker should press its Action button for a waiting message: at most
    PRESS_TRIES times per message, PRESS_GAP_S apart. Called by GET /clova/inbox each minute."""
    if quiet_until(now):
        return False
    t = time.time()
    with _lock:
        items = _load()
        due = [i for i in items if i.get("presses", 0) < PRESS_TRIES and t - i.get("pressed_at", 0) >= PRESS_GAP_S]
        if not due:
            return False
        for i in due:
            i["presses"] = i.get("presses", 0) + 1
            i["pressed_at"] = t
        _save(items)
    return True


def take():
    """The waiting messages, removed from the inbox, oldest first; [] in the quiet hours. Each
    sender is told the message is playing."""
    if quiet_until():
        return []
    with _lock:
        items = _load()
        if not items:
            return []
        _save([])
    now = datetime.datetime.now().strftime("%H.%M")
    for chat in {i["chat"] for i in items}:
        n = sum(1 for i in items if i["chat"] == chat)
        send(chat, f"✅ {'Pesanmu' if n == 1 else f'{n} pesanmu'} sedang diputar di Clova (pukul {now}).")
    return items


def spoken_parts(items):
    """(text to say first, [voice file paths]) for messages taken from the inbox."""
    texts, voices = [], []
    for i in items:
        if i.get("kind") == "voice":
            texts.append(f"Ada pesan suara dari {i['name']}.")
            voices.append(i["file"])
        else:
            body = i["text"].strip()
            if body[-1:] not in ".!?":
                body += "."
            texts.append(f"Pesan dari {i['name']}: {body}")
    return " ".join(texts), voices


def _sweep():
    """Tell senders about messages the speaker did not take: after its presses, once; and drop
    messages older than KEEP_HOURS."""
    t = time.time()
    tell, drop = [], []
    with _lock:
        items = _load()
        keep = []
        for i in items:
            if t - i["at"] > KEEP_HOURS * 3600:
                drop.append(i)
                continue
            if i.get("presses", 0) >= PRESS_TRIES and not i.get("warned") and t - i.get("pressed_at", t) > 120:
                i["warned"] = True
                tell.append(i)
            keep.append(i)
        if tell or drop:
            _save(keep)
    for i in tell:
        send(i["chat"], "⚠️ Clova belum memutar pesanmu. Mungkin Clova mati atau tidak tersambung ke internet. "
                        "Pesan tetap disimpan dan diputar begitu Clova dinyalakan atau tombolnya ditekan.")
    for i in drop:
        send(i["chat"], "❌ Pesanmu tidak sempat diputar dalam 24 jam, jadi dibatalkan.")
        if i.get("file"):
            try:
                os.remove(i["file"])
            except OSError:
                pass


def cleanup_files(max_age_h=48):
    """Remove voice notes played long ago."""
    keep = {i.get("file") for i in _load()}
    cut = time.time() - max_age_h * 3600
    for name in os.listdir(INBOX_DIR):
        path = os.path.abspath(os.path.join(INBOX_DIR, name))
        if name.endswith(".oga") and path not in keep and os.path.getmtime(path) < cut:
            try:
                os.remove(path)
            except OSError:
                pass


# --- The bot --------------------------------------------------------------------------------------

HELP = ("Assalamu'alaikum. Kirim pesan suara atau tulisan ke sini, Clova akan memutarnya di rumah "
        "dalam sekitar satu menit.")


def _received_reply():
    until = quiet_until()
    if until:
        return f"🌙 Diterima. Sekarang jam tenang, jadi pesannya diputar pukul {until:%H.%M}."
    return "📨 Diterima. Clova akan memutarnya dalam sekitar satu menit."


def _handle(msg):
    chat = msg.get("chat", {}).get("id")
    user = msg.get("from", {}) or {}
    uid = str(user.get("id", ""))
    if not chat or msg.get("chat", {}).get("type") != "private":
        return
    names = _allowed()
    if uid not in names:
        logger.bind(tag=TAG).info(f"telegram: not allowed, id {uid}")
        send(chat, f"Maaf, bot ini khusus untuk keluarga. ID Telegram kamu: {uid}")
        return
    name = names[uid]
    text = (msg.get("text") or "").strip()
    if text.startswith("/"):
        send(chat, HELP)
        return
    voice = msg.get("voice") or msg.get("audio")
    if voice:
        if int(voice.get("duration") or 0) > MAX_VOICE_S:
            send(chat, f"Pesan suaranya terlalu panjang. Maksimal {MAX_VOICE_S // 60} menit.")
            return
        path = os.path.abspath(os.path.join(INBOX_DIR, f"{uuid.uuid4().hex}.oga"))
        try:
            ok = _download(voice["file_id"], path)
        except Exception as e:
            logger.bind(tag=TAG).warning(f"telegram download: {type(e).__name__}")
            ok = False
        if not ok:
            send(chat, "Maaf, pesan suaranya gagal diambil. Coba kirim lagi.")
            return
        _add({"kind": "voice", "file": path, "name": name, "chat": chat, "at": time.time()})
        logger.bind(tag=TAG).info(f"telegram: voice note from {name}")
        send(chat, _received_reply())
        return
    if text:
        _add({"kind": "text", "text": text[:MAX_TEXT], "name": name, "chat": chat, "at": time.time()})
        logger.bind(tag=TAG).info(f"telegram: text from {name}")
        send(chat, _received_reply())
        return
    send(chat, "Clova hanya bisa memutar pesan suara atau tulisan.")


def _loop():
    try:
        offset = int(open(OFFSET_FILE).read().strip())
    except (OSError, ValueError):
        offset = 0
    idle_since = time.time()
    while True:
        if not _token():
            time.sleep(60)
            continue
        try:
            updates = _call("getUpdates", http_timeout=70, offset=offset or None, timeout=50,
                            allowed_updates='["message"]') or []
        except Exception as e:
            logger.bind(tag=TAG).warning(f"telegram poll: {type(e).__name__}")
            time.sleep(15)
            updates = []
        for u in updates:
            offset = u["update_id"] + 1
            try:
                _handle(u.get("message") or {})
            except Exception as e:
                logger.bind(tag=TAG).error(f"telegram message: {type(e).__name__}: {e}")
        if updates:
            with open(OFFSET_FILE, "w") as f:
                f.write(str(offset))
        try:
            _sweep()
            if time.time() - idle_since > 3600:
                cleanup_files()
                idle_since = time.time()
        except Exception as e:
            logger.bind(tag=TAG).warning(f"telegram sweep: {e}")


def start():
    """Start the bot once per container (a file lock keeps a second process from polling too)."""
    global _started
    if _started:
        return
    _started = True
    os.makedirs(INBOX_DIR, exist_ok=True)
    try:
        fh = open(LOCK_FILE, "w")
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    threading.Thread(target=_loop, name="clova-telegram", daemon=True).start()
    globals()["_lock_fh"] = fh
    logger.bind(tag=TAG).info("telegram bot thread started" + ("" if _token() else " (no token yet)"))


start()
