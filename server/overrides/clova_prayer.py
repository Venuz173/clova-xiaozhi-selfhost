"""Clova: prayer reminders from the Kemenag schedule, with Ramadan sahur and imsak.

The times come from Bimas Islam Kemenag (bimasislam.kemenag.go.id/api/sihat, the API behind its
"Jadwal Sholat" page; the old /ajax/getShalatbln endpoint is gone). Each speaker has a location,
"PROVINSI|KAB/KOTA" as Kemenag writes them:

    CLOVA_LOCATION=JAWA BARAT|KOTA BANDUNG                         default for every device
    CLOVA_LOCATIONS={"aa:bb:cc:dd:ee:ff": "BALI|KOTA DENPASAR"}    per Device-Id (MAC), optional

Kemenag gives local time (WIB, WITA or WIT by province). The speaker's clock runs on UTC, so the
schedule it fetches (`schedule_lines`) is in UTC, while the reminders themselves are worked out in
the location's own time.

Ramadan: CLOVA_RAMADHAN=auto (tabular Hijri calendar), on, off, or "2027-02-08:2027-03-09" to
follow the government's isbat. During Ramadan there is a sahur call CLOVA_SAHUR_MINUTES (default
45) before imsak, an imsak announcement, and maghrib says it is time to break the fast.
"""

import datetime
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

API = "https://bimasislam.kemenag.go.id/api/sihat/"
DEFAULT_LOCATION = os.environ.get("CLOVA_LOCATION", "").strip()
try:
    LOCATIONS = {k.lower(): v for k, v in json.loads(os.environ.get("CLOVA_LOCATIONS", "") or "{}").items()}
except ValueError:
    LOCATIONS = {}
SAHUR_MINUTES = int(os.environ.get("CLOVA_SAHUR_MINUTES", "45") or 45)
RAMADHAN = os.environ.get("CLOVA_RAMADHAN", "auto").strip().lower()
PRAYER_WINDOW_MIN = 5
CACHE_DIR = os.path.join("tmp", "jadwal")

PRAYERS = [("subuh", "Subuh"), ("dzuhur", "Dzuhur"), ("ashar", "Ashar"), ("maghrib", "Maghrib"), ("isya", "Isya")]
_WITA = re.compile(r"BALI|NUSA TENGGARA|KALIMANTAN (SELATAN|TIMUR|UTARA)|SULAWESI|GORONTALO")
_WIT = re.compile(r"MALUKU|PAPUA")
_month_cache = {}
_lock = threading.Lock()


# --- Location and time zone -----------------------------------------------------------------

def location_for(device_id=None):
    """(provinsi, kabko) for this device, or None when no location is configured."""
    raw = LOCATIONS.get((device_id or "").lower()) or DEFAULT_LOCATION
    if "|" not in raw:
        return None
    prov, kab = (p.strip().upper() for p in raw.split("|", 1))
    return (prov, kab) if prov and kab else None


def utc_offset(prov):
    if _WIT.search(prov):
        return 9
    if _WITA.search(prov):
        return 8
    return 7


def zone_name(prov):
    return {7: "WIB", 8: "WITA", 9: "WIT"}[utc_offset(prov)]


def local_now(prov):
    return datetime.datetime.utcnow() + datetime.timedelta(hours=utc_offset(prov))


# --- Kemenag schedule ------------------------------------------------------------------------

def _get(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("KABUPATEN", "KAB"))


def _find(items, name):
    want = _norm(name)
    for it in items:
        if _norm(it["name"]) == want:
            return it
    for it in items:
        if want in _norm(it["name"]):
            return it
    return None


def _fetch_month(prov, kab, year, month):
    """{"YYYY-MM-DD": {"imsak": "03:52", "subuh": ..., ...}} from Kemenag. Its ids change on every
    call, so the province and city are looked up by name each time."""
    p = _find(_get("provinsi")["data"], prov)
    if not p:
        raise ValueError(f"provinsi tidak dikenal: {prov}")
    k = _find(_get("kabko?prov=" + urllib.parse.quote(p["id"]))["data"], kab)
    if not k:
        raise ValueError(f"kab/kota tidak dikenal di {prov}: {kab}")
    j = _get(f"jadwal?prov={urllib.parse.quote(p['id'])}&kabko={urllib.parse.quote(k['id'])}&thn={year}&bln={month:02d}")
    if j.get("status") != 1 or not j.get("data"):
        raise ValueError(f"jadwal kosong: {j.get('message')}")
    return dict(j["data"])


def month_schedule(prov, kab, year, month):
    """The month's times, cached in memory and on disk: a Kemenag outage must not silence the
    reminders, and a month's times never change once published."""
    key = f"{prov}|{kab}|{year}-{month:02d}"
    with _lock:
        if key in _month_cache:
            return _month_cache[key]
    path = os.path.join(CACHE_DIR, re.sub(r"[^A-Za-z0-9.-]+", "_", key) + ".json")
    try:
        data = _fetch_month(prov, kab, year, month)
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception as e:
        logger.bind(tag=TAG).warning(f"jadwal Kemenag {key}: {e}")
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    with _lock:
        _month_cache[key] = data
    return data


def day_times(prov, kab, date):
    return month_schedule(prov, kab, date.year, date.month).get(date.isoformat())


# --- Ramadan ---------------------------------------------------------------------------------

def hijri(date):
    """(year, month, day) in the tabular Islamic calendar. Within a day of the isbat."""
    jd = date.toordinal() + 1721425
    l = jd - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    m = (24 * l) // 709
    return 30 * n + j - 30, m, l - (709 * m) // 24


def is_ramadhan(date):
    if RAMADHAN in ("on", "1", "true", "ya"):
        return True
    if RAMADHAN in ("off", "0", "false", "tidak"):
        return False
    if ":" in RAMADHAN:
        start, end = (datetime.date.fromisoformat(s.strip()) for s in RAMADHAN.split(":", 1))
        return start <= date <= end
    return hijri(date)[1] == 9


# --- Events ----------------------------------------------------------------------------------

def _spoken_time(hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return f"pukul {h} tepat" if m == 0 else f"pukul {h} lewat {m} menit"


def _at(date, hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.datetime.combine(date, datetime.time(h, m))


def _place(kab):
    kab = kab.title().replace("Kab. ", "Kabupaten ")
    return re.sub(r"\bDki\b", "DKI", kab)


def events_for(date, prov, kab):
    """[{key, at (local), window_min, announce}] of prayer reminders on this local date."""
    t = day_times(prov, kab, date)
    if not t:
        return []
    place = _place(kab)
    puasa = is_ramadhan(date)
    out = []
    if puasa and t.get("imsak"):
        sahur = _at(date, t["imsak"]) - datetime.timedelta(minutes=SAHUR_MINUTES)
        out.append({"key": "sahur", "at": sahur, "window_min": PRAYER_WINDOW_MIN,
                    "announce": f"Sahur, sahur. Waktu imsak hari ini {_spoken_time(t['imsak'])}. "
                                f"Masih ada sekitar {SAHUR_MINUTES} menit untuk makan sahur. "
                                "Jangan lupa niat puasa."})
        out.append({"key": "imsak", "at": _at(date, t["imsak"]), "window_min": PRAYER_WINDOW_MIN,
                    "announce": f"Waktu imsak telah tiba untuk wilayah {place} dan sekitarnya. "
                                f"Waktu Subuh {_spoken_time(t['subuh'])}."})
    for key, name in PRAYERS:
        if not t.get(key):
            continue
        if key == "maghrib" and puasa:
            text = (f"Alhamdulillah, sudah masuk waktu Maghrib untuk wilayah {place} dan sekitarnya. "
                    "Waktunya berbuka puasa. Jangan lupa membaca doa berbuka.")
        elif key == "dzuhur" and date.weekday() == 4:
            text = (f"Sudah masuk waktu Dzuhur untuk wilayah {place} dan sekitarnya. "
                    "Hari ini hari Jumat, mari bersegera ke masjid untuk sholat Jumat.")
        else:
            text = f"Sudah masuk waktu sholat {name} untuk wilayah {place} dan sekitarnya. Mari bersiap sholat."
        out.append({"key": key, "at": _at(date, t[key]), "window_min": PRAYER_WINDOW_MIN, "announce": text})
    return out


def all_events(date, device_id=None, extra=()):
    """Every reminder on this local date: prayer times (with sahur and imsak in Ramadan), the fixed
    daily `extra` slots (dzikir, dicts with "start" "HH:MM") and the family agenda."""
    loc = location_for(device_id)
    evs = list(events_for(date, *loc)) if loc else []
    for slot in extra:
        c = dict(slot)
        c["at"] = _at(date, slot["start"])
        evs.append(c)
    try:
        from plugins_func.functions import clova_agenda
        evs += clova_agenda.events_for(date, device_id)
    except Exception as e:
        logger.bind(tag=TAG).error(f"agenda: {e}")
    return sorted(evs, key=lambda e: e["at"])


def due_events(device_id=None, extra=()):
    """([reminders whose window holds the location's current time], local date)."""
    loc = location_for(device_id)
    now = local_now(loc[0]) if loc else datetime.datetime.now()
    due = [ev for ev in all_events(now.date(), device_id, extra)
           if ev["at"] <= now < ev["at"] + datetime.timedelta(minutes=ev.get("window_min", PRAYER_WINDOW_MIN))]
    return due, now.date()


def schedule_lines(device_id=None, extra=()):
    """The minutes, in UTC "HH:MM", at which the speaker should press its Action button over the
    coming 24 hours (today and tomorrow, never the same reminder twice)."""
    loc = location_for(device_id)
    off = utc_offset(loc[0]) if loc else 7
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=off)
    times = set()
    for day in (now.date(), now.date() + datetime.timedelta(days=1)):
        for ev in all_events(day, device_id, extra):
            if now - datetime.timedelta(minutes=1) <= ev["at"] <= now + datetime.timedelta(hours=23, minutes=58):
                times.add((ev["at"] - datetime.timedelta(hours=off)).strftime("%H:%M"))
    return sorted(times)


def today_summary(device_id=None):
    """A short spoken summary of today's times, for "jadwal sholat hari ini"."""
    loc = location_for(device_id)
    if not loc:
        return None
    now = local_now(loc[0])
    t = day_times(*loc, now.date())
    if not t:
        return None
    parts = [f"{name} {_spoken_time(t[key])}" for key, name in PRAYERS if t.get(key)]
    head = f"Jadwal sholat hari ini untuk wilayah {_place(loc[1])}, waktu {zone_name(loc[0])}: "
    if is_ramadhan(now.date()) and t.get("imsak"):
        head += f"imsak {_spoken_time(t['imsak'])}, "
    return head + ", ".join(parts) + "."


def _warm():
    loc = location_for()
    if loc:
        now = local_now(loc[0])
        month_schedule(*loc, now.year, now.month)
        nxt = (now.replace(day=1) + datetime.timedelta(days=32))
        month_schedule(*loc, nxt.year, nxt.month)


threading.Thread(target=_warm, name="clova-prayer-warm", daemon=True).start()
