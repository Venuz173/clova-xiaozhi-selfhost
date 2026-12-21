"""Clova: the family's daily agenda, read aloud and reminded at its times.

Two sources, both optional:

* A routine per kind of day, in data/clova/agenda.json (see server/clova-agenda.example.json).
  A time is "HH:MM" or relative to a prayer, like "maghrib+15" or "subuh-20", taken from the
  Kemenag schedule of the speaker's location (clova_prayer).
* Google Calendar, through each calendar's "secret address in iCal format", one URL per line in
  data/clova/ical.url. Today's events go into the morning summary; timed events get a reminder
  some minutes before, except work meetings inside the working hours (nobody is home to hear them).

Items with "ingatkan": true become reminders in the same schedule as the prayer times, so the
speaker's cron presses its button for them too.
"""

import datetime
import json
import os
import re
import threading
import time
import urllib.request
from zoneinfo import ZoneInfo

from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

AGENDA_FILE = os.path.join("data", "clova", "agenda.json")
ICAL_FILE = os.path.join("data", "clova", "ical.url")
ICAL_CACHE = os.path.join("tmp", "clova_ical")
ICAL_TTL = 10 * 60
# Google's public calendar of Indonesian holidays; entries described "Hari libur nasional" are days
# off (the rest are observances). On a day off the workday routine gives way to the holiday one.
HOLIDAY_URL = "https://calendar.google.com/calendar/ical/id.indonesian%23holiday%40group.v.calendar.google.com/public/basic.ics"
HOLIDAY_TTL = 24 * 3600
DAY_NAMES = ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu"]
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
          "Oktober", "November", "Desember"]
_REL = re.compile(r"^(imsak|subuh|terbit|dhuha|dzuhur|ashar|maghrib|isya)\s*([+-]\s*\d+)?$")
_agenda = {"mtime": None, "data": {}}
_ical = {"at": 0.0, "events": []}
_holiday = {"at": 0.0, "events": []}
_lock = threading.Lock()


# --- Agenda file -----------------------------------------------------------------------------

def agenda():
    try:
        mtime = os.path.getmtime(AGENDA_FILE)
    except OSError:
        return {}
    with _lock:
        if _agenda["mtime"] != mtime:
            try:
                _agenda["data"] = json.load(open(AGENDA_FILE, encoding="utf-8"))
                _agenda["mtime"] = mtime
            except (OSError, ValueError) as e:
                logger.bind(tag=TAG).error(f"agenda.json: {e}")
        return _agenda["data"]


def _is_workday(date):
    return DAY_NAMES[date.weekday()] in ((agenda().get("jam_kerja") or {}).get("hari") or [])


def day_off(date, utc_offset=7):
    """Names of what makes a workday a day off: national holidays (unless "libur_nasional" is
    false) and all-day events in the family calendar whose title has one of "kata_libur"
    (default "libur", as in "Libur sekolah")."""
    a = agenda()
    names = []
    if a.get("libur_nasional", True):
        names += holidays(date)
    words = [w.lower() for w in a.get("kata_libur", ["libur"])]
    names += [t for at, t in calendar_events(date, utc_offset) if at is None and any(w in t.lower() for w in words)]
    return list(dict.fromkeys(names))


def _routine(date, utc_offset=7):
    a = agenda()
    name = (a.get("hari") or {}).get(DAY_NAMES[date.weekday()])
    if name and _is_workday(date) and a.get("rutinitas_saat_libur") and day_off(date, utc_offset):
        name = a["rutinitas_saat_libur"]
    return name, (a.get("rutinitas") or {}).get(name, []) if name else []


def _work_hours(date, utc_offset=7):
    w = agenda().get("jam_kerja") or {}
    if not _is_workday(date) or day_off(date, utc_offset):
        return None
    try:
        return _hm(w["mulai"]), _hm(w["selesai"])
    except (KeyError, ValueError):
        return None


def _hm(s):
    h, m = (int(x) for x in s.strip().split(":"))
    return datetime.time(h, m)


def _resolve_time(spec, date, device_id):
    """A datetime for "HH:MM" or "maghrib+15" on `date`, or None."""
    spec = (spec or "").strip().lower()
    if re.match(r"^\d{1,2}:\d{2}$", spec):
        return datetime.datetime.combine(date, _hm(spec))
    m = _REL.match(spec)
    if not m:
        return None
    from plugins_func.functions import clova_prayer
    loc = clova_prayer.location_for(device_id)
    t = clova_prayer.day_times(*loc, date) if loc else None
    if not t or not t.get(m.group(1)):
        return None
    base = datetime.datetime.combine(date, _hm(t[m.group(1)]))
    return base + datetime.timedelta(minutes=int((m.group(2) or "0").replace(" ", "")))


# --- Google Calendar (iCal) --------------------------------------------------------------------

def _unfold(text):
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _unescape(s):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), s)


def _parse_dt(params, value, local_tz):
    """(datetime in local_tz, is_all_day) from an iCal date or date-time."""
    value = value.strip()
    if "VALUE=DATE" in params or re.match(r"^\d{8}$", value):
        return datetime.datetime.strptime(value[:8], "%Y%m%d"), True
    dt = datetime.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    else:
        m = re.search(r"TZID=([^;:]+)", params)
        try:
            dt = dt.replace(tzinfo=ZoneInfo(m.group(1))) if m else dt.replace(tzinfo=local_tz)
        except Exception:
            dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(local_tz).replace(tzinfo=None), False


def parse_ical(text, local_tz):
    events, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"exdates": set()}
        elif line == "END:VEVENT" and cur is not None:
            if "start" in cur and cur.get("status") != "CANCELLED":
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            if name == "DTSTART":
                cur["start"], cur["allday"] = _parse_dt(params, value, local_tz)
            elif name == "DTEND":
                cur["end"], _ = _parse_dt(params, value, local_tz)
            elif name == "SUMMARY":
                cur["title"] = _unescape(value).strip()
            elif name == "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
            elif name == "EXDATE":
                for v in value.split(","):
                    cur["exdates"].add(_parse_dt(params, v, local_tz)[0].date())
            elif name == "RECURRENCE-ID":
                cur["recurrence_id"] = _parse_dt(params, value, local_tz)[0].date()
            elif name == "DESCRIPTION":
                cur["desc"] = _unescape(value).strip()
            elif name == "UID":
                cur["uid"] = value.strip()
            elif name == "STATUS":
                cur["status"] = value.strip().upper()
    return events


_WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _matches(rule, start, d):
    """Whether date `d` (on or after the start date) fits the pattern of the RRULE, ignoring
    COUNT, UNTIL and EXDATE."""
    freq = rule.get("FREQ", "")
    interval = int(rule.get("INTERVAL", "1") or 1)
    byday = [x for x in rule.get("BYDAY", "").split(",") if x]
    s = start.date()
    if freq == "DAILY":
        return (d - s).days % interval == 0 and (not byday or any(_WD.get(x[-2:]) == d.weekday() for x in byday))
    if freq == "WEEKLY":
        weeks = ((d - datetime.timedelta(days=d.weekday())) - (s - datetime.timedelta(days=s.weekday()))).days // 7
        days = [_WD[x[-2:]] for x in byday if x[-2:] in _WD] or [s.weekday()]
        return weeks % interval == 0 and d.weekday() in days
    if freq == "MONTHLY":
        months = (d.year - s.year) * 12 + d.month - s.month
        if months % interval:
            return False
        if rule.get("BYMONTHDAY"):
            return d.day in [int(x) for x in rule["BYMONTHDAY"].split(",")]
        if byday:
            for x in byday:
                m = re.match(r"^([+-]?\d+)?([A-Z]{2})$", x)
                if not m or _WD.get(m.group(2)) != d.weekday():
                    continue
                n = int(m.group(1) or 0)
                nth = (d.day - 1) // 7 + 1
                last = (d + datetime.timedelta(days=7)).month != d.month
                if n == 0 or n == nth or (n == -1 and last):
                    return True
            return False
        return d.day == s.day
    if freq == "YEARLY":
        return (d.year - s.year) % interval == 0 and (d.month, d.day) == (s.month, s.day)
    return False


def _occurs_on(ev, d):
    s = ev["start"].date()
    if "rrule" not in ev:
        if ev.get("allday") and ev.get("end"):
            return s <= d < ev["end"].date()
        return s == d
    if d < s or d in ev["exdates"]:
        return False
    rule = ev["rrule"]
    if rule.get("UNTIL"):
        until = datetime.datetime.strptime(rule["UNTIL"][:8], "%Y%m%d").date()
        if d > until:
            return False
    if not _matches(rule, ev["start"], d):
        return False
    if rule.get("COUNT"):
        n, x = 0, s
        while x <= d:
            if _matches(rule, ev["start"], x):
                n += 1
            x += datetime.timedelta(days=1)
        return n <= int(rule["COUNT"])
    return True


def holidays(date):
    """Names of the national holidays on `date`, from Google's public calendar (cached a day)."""
    with _lock:
        fresh = time.time() - _holiday["at"] < HOLIDAY_TTL
    if not fresh:
        path = f"{ICAL_CACHE}-libur.ics"
        try:
            req = urllib.request.Request(HOLIDAY_URL, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except Exception as e:
            logger.bind(tag=TAG).warning(f"kalender libur: {type(e).__name__}")
            try:
                text = open(path, encoding="utf-8").read()
            except OSError:
                text = ""
        events = [e for e in parse_ical(text, datetime.timezone.utc)
                  if e.get("desc", "").lower().startswith("hari libur nasional")]
        with _lock:
            _holiday.update(at=time.time(), events=events)
    with _lock:
        events = list(_holiday["events"])
    return [re.sub(r"\s*\(belum pasti\)", "", e.get("title", "")) for e in events if _occurs_on(e, date)]


def _ical_urls():
    try:
        return [u.strip() for u in open(ICAL_FILE, encoding="utf-8") if u.strip().startswith("http")]
    except OSError:
        return []


def calendar_events(date, utc_offset=7):
    """[(datetime or None, title)] of the Google Calendar events on `date`, sorted, all-day first."""
    urls = _ical_urls()
    if not urls:
        return []
    tz = datetime.timezone(datetime.timedelta(hours=utc_offset))
    with _lock:
        fresh = time.time() - _ical["at"] < ICAL_TTL
    if not fresh:
        texts = []
        for i, url in enumerate(urls):
            path = f"{ICAL_CACHE}-{i}.ics"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                text = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            except Exception as e:
                logger.bind(tag=TAG).warning(f"kalender {i + 1}: {type(e).__name__}")
                try:
                    text = open(path, encoding="utf-8").read()
                except OSError:
                    continue
            texts.append(text)
        events = [ev for t in texts for ev in parse_ical(t, tz)]
        with _lock:
            _ical.update(at=time.time(), events=events)
    with _lock:
        events = list(_ical["events"])
    moved = {(e.get("uid"), e["recurrence_id"]) for e in events if e.get("recurrence_id")}
    out = []
    for ev in events:
        if not ev.get("title"):
            continue
        if ev.get("recurrence_id"):
            if ev["start"].date() == date:
                out.append(ev)
            continue
        if (ev.get("uid"), date) in moved:
            continue
        if _occurs_on(ev, date):
            out.append(ev)
    res = []
    for ev in out:
        at = None if ev.get("allday") else datetime.datetime.combine(date, ev["start"].time())
        res.append((at, ev["title"]))
    return sorted(set(res), key=lambda x: (x[0] is not None, x[0] or datetime.datetime.min, x[1]))


# --- Speech ----------------------------------------------------------------------------------

def _time_words(dt):
    return f"pukul {dt.hour} tepat" if dt.minute == 0 else f"pukul {dt.hour} lewat {dt.minute} menit"


def _day_words(date):
    return f"{DAY_NAMES[date.weekday()].title()}, {date.day} {MONTHS[date.month - 1]}".replace("Jumat", "Jum'at")


def _offset(device_id):
    from plugins_func.functions import clova_prayer
    loc = clova_prayer.location_for(device_id)
    return clova_prayer.utc_offset(loc[0]) if loc else 7


def summary(date, device_id=None, which="hari ini"):
    """A spoken summary of the family's agenda and calendar on `date`."""
    off = _offset(device_id)
    _, items = _routine(date, off)
    parts = []
    for it in items:
        if not it.get("ringkas"):
            continue
        at = _resolve_time(it.get("jam"), date, device_id)
        if at:
            parts.append((at, it.get("kegiatan", "")))
    parts.sort()
    cal = calendar_events(date, off)
    if which == "besok":
        text = f"Agenda besok, {_day_words(date)}. "
    else:
        text = f"Assalamu'alaikum. Hari ini {_day_words(date)}. "
    libur = holidays(date) if agenda().get("libur_nasional", True) else []
    if libur:
        text += "Hari libur nasional: " + ", ".join(libur) + ". "
    note = (agenda().get("catatan_hari") or {}).get(DAY_NAMES[date.weekday()])
    if note:
        text += note.strip() + " "
    if parts:
        text += "Agenda keluarga: " + "; ".join(f"{_time_words(a)}, {k}" for a, k in parts) + ". "
    if cal:
        allday = [t for a, t in cal if a is None]
        timed = [f"{_time_words(a)}, {t}" for a, t in cal if a is not None]
        text += "Dari kalender: " + "; ".join(allday + timed) + ". "
    elif _ical_urls():
        text += "Tidak ada acara di kalender. "
    if not parts and not cal:
        text += "Belum ada agenda yang tercatat. "
    if which != "besok":
        text += "Semoga hari ini penuh berkah."
    return text.strip()


# --- Reminder events -------------------------------------------------------------------------

def events_for(date, device_id=None):
    """[{key, at, window_min, announce, surah?}] of the agenda's reminders on `date`."""
    out = []
    a = agenda()
    off = _offset(device_id)
    _, items = _routine(date, off)
    for i, it in enumerate(items):
        if not (it.get("ingatkan") or it.get("ringkasan")):
            continue
        at = _resolve_time(it.get("jam"), date, device_id)
        if not at:
            continue
        ev = {"key": f"agenda{i}", "at": at, "window_min": 5}
        if it.get("ringkasan"):
            which = it["ringkasan"]
            target = date + datetime.timedelta(days=1) if which == "besok" else date
            ev["announce"] = lambda target=target, which=which: summary(target, device_id, which)
        else:
            ev["announce"] = it.get("ucapan") or f"Waktunya {it.get('kegiatan', '')}."
        if it.get("surat"):
            ev["surah"] = int(it["surat"])
        out.append(ev)
    kal = a.get("kalender") or {}
    lead = int(kal.get("ingatkan_menit", 15) or 0)
    if lead > 0:
        work = _work_hours(date, off) if kal.get("lewati_jam_kerja", True) else None
        for at, title in calendar_events(date, off):
            if at is None or (work and work[0] <= at.time() < work[1]):
                continue
            out.append({"key": f"cal:{at:%H%M}:{title[:20]}", "at": at - datetime.timedelta(minutes=lead),
                        "window_min": 5,
                        "announce": f"Pengingat dari kalender: {title}, {_time_words(at)}, {lead} menit lagi."})
    return out
