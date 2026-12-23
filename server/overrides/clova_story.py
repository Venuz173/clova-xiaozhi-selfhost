"""Clova: read a prepared fairy tale aloud ("ceritakan dongeng Itik Buruk Rupa").

Each story is one text file in data/dongeng: a few "key: value" lines, a line "---", then the
narration exactly as it should be spoken. Files are read on every request, so a new or edited story
works at once; the titles named to the AI (in the tool's description) refresh at the next restart.
A tale with no file is told by the AI itself, by the story rules in its prompt.
"""

import difflib
import glob
import os
import random
import re

from config.logger import setup_logging
from plugins_func.register import register_function, ToolType, ActionResponse, Action

TAG = __name__
logger = setup_logging()

STORY_DIR = os.path.join("data", "dongeng")
SIMILAR = 0.78  # how close a misheard title must be to count as that story
FILLER = {"dongeng", "cerita", "ceritakan", "kisah", "tentang", "si", "sang", "yang", "dan", "sebuah", "the", "tolong", "ada", "apa", "saja"}
ANY = {"acak", "terserah", "bebas", "mana saja"}


def _words(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in FILLER]


def load_stories(folder=None):
    """[{"title", "names", "sad", "text"}] of every readable story file, sorted by file name."""
    out = []
    for path in sorted(glob.glob(os.path.join(folder or STORY_DIR, "*.txt"))):
        try:
            with open(path, encoding="utf-8") as f:
                head, _, body = f.read().replace("\r\n", "\n").partition("\n---\n")
        except (OSError, UnicodeDecodeError) as e:
            logger.bind(tag=TAG).warning(f"story {path}: {e}")
            continue
        meta = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in head.splitlines())}
        title, text = meta.get("judul", ""), " ".join(body.split())
        if not title or not text:
            logger.bind(tag=TAG).warning(f"story {path}: needs a 'judul:' line, a '---' line and a text")
            continue
        names = [title] + [n.strip() for n in meta.get("nama lain", "").split(",") if n.strip()]
        out.append({"title": title, "names": names, "sad": meta.get("sedih", "").lower() == "ya", "text": text})
    return out


def find_stories(wanted, stories):
    """The stories a spoken title can mean: one when it is clear, several when it fits more than one
    ("putri"), none when no prepared story has that name."""
    want = _words(wanted)
    if not want:
        return []
    exact = [s for s in stories if any(_words(n) == want for n in s["names"])]
    if exact:
        return exact
    part = [s for s in stories if any(set(want) <= set(_words(n)) for n in s["names"])]
    if part:
        return part
    joined = "".join(want)
    score, best = max(((difflib.SequenceMatcher(None, joined, "".join(_words(n))).ratio(), i)
                       for i, s in enumerate(stories) for n in s["names"]), default=(0, None))
    return [stories[best]] if score >= SIMILAR else []


def _listed(titles, last="atau"):
    return titles[0] if len(titles) == 1 else ", ".join(titles[:-1]) + f", {last} " + titles[-1]


_titles = [s["title"] for s in load_stories()]

tell_story_desc = {
    "type": "function",
    "function": {
        "name": "tell_story",
        "description": (
            "Bacakan dongeng dari naskah yang sudah disiapkan. SELALU pakai alat ini lebih dulu saat pengguna "
            "minta dongeng, jangan mendongeng sendiri. Naskah yang ada: " + "; ".join(_titles) + ". Jangan pakai "
            "untuk kisah nabi, kisah sahabat, atau cerita hikmah Islam."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": (
                        "Judul dongeng yang disebut pengguna, WAJIB diisi walaupun tidak ada di daftar naskah, "
                        "misalnya 'Kancil dan Buaya'. Isi 'acak' kalau pengguna bilang terserah, 'daftar' "
                        "kalau bertanya ada dongeng apa saja, dan kosong hanya kalau tidak ada judul."
                    ),
                },
            },
            "required": ["title"],
        },
    },
}


@register_function("tell_story", tell_story_desc, ToolType.SYSTEM_CTL)
def tell_story(conn, title: str = ""):
    title = (title or "").strip()
    stories = load_stories()
    found = find_stories(title, stories)
    if stories and title.lower() in ANY:
        found = [random.choice([s for s in stories if not s["sad"]] or stories)]
    if len(found) == 1:
        logger.bind(tag=TAG).info(f"tell_story: {title!r} -> {found[0]['title']}")
        text = found[0]["text"] + " Mau mendengar dongeng yang lain?"
        return ActionResponse(action=Action.RESPONSE, response=text)
    if found:
        return ActionResponse(action=Action.RESPONSE,
                              response=f"Ada beberapa. Mau {_listed([s['title'] for s in found])}?")
    if stories and title.lower() == "daftar":
        return ActionResponse(action=Action.RESPONSE,
                              response=f"Ada {len(stories)} dongeng. {_listed([s['title'] for s in stories], 'dan')}. Mau yang mana?")
    if stories and not _words(title):
        cheerful = [s["title"] for s in stories if not s["sad"]] or [s["title"] for s in stories]
        return ActionResponse(action=Action.RESPONSE, response=(
            f"Mau dongeng apa? Misalnya {_listed(random.sample(cheerful, min(3, len(cheerful))))}."))
    logger.bind(tag=TAG).info(f"tell_story: no script for {title!r}")
    return ActionResponse(action=Action.REQLLM, result=(
        f"Tidak ada naskah untuk dongeng '{title}'. Ceritakan sendiri sekarang mengikuti aturan MODE CERITA. "
        "Kalau kamu tidak mengenal dongeng itu, katakan terus terang dan tawarkan judul yang ada."))
