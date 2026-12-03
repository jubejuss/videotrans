"""Kokkuvõte + peatükid transkriptsioonist keelemudeliga (Claude Code `claude -p` või ChatGPT `codex exec`)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from . import llm, osutil, subtitles
from .config import SummaryConfig

LANG_NAMES = {"et": "eesti", "en": "inglise", "ru": "vene", "fi": "soome", "de": "saksa", "sv": "rootsi",
              "fr": "prantsuse", "es": "hispaania", "lv": "läti", "lt": "leedu"}

PROMPT = """Allpool on video automaatne transkriptsioon (kõnetuvastus, võib sisaldada vigu ja kordusi).
Iga lõigu ees on ajatempel [m:ss] või [h:mm:ss]. Video: „{title}“. Transkriptsiooni keel: {lang}.

Tagasta AINULT JSON (ilma markdowni ja selgitusteta). Kirjuta kokkuvõte ja peatükid SAMAS KEELES, milles
transkriptsioon valdavalt on (eeldatavalt {out_lang} keeles). Kui transkriptsioon on tegelikult mõnes muus
keeles (keeletuvastus võib eksida), kasuta seda keelt, mitte ülaltoodut:
{{
  "summary": "2–5 lauset: millest video räägib ja mis on peamised mõtted; loomulik, selge keel",
  "chapters": [{{"t": "0:00", "title": "lühike peatüki nimi",
                "summary": "1–3 lauset: mida selles osas räägitakse – põhimõtted, näited, järeldused"}}, ...]
}}

Reeglid:
- Peatükke video pikkuse järgi (lühike video 3–5, pikk kuni 16); esimene ALATI "0:00", ajad kasvavas
  järjekorras ja võetud transkriptsiooni ajatemplitest, vahe vähemalt 30 sekundit.
- Peatüki nimi kuni 50 märki, sisuline (mis teema).
- Peatüki kokkuvõte on sisuline (mida öeldi), mitte „selles osas räägitakse X-ist“; kuni ~60 sõna.
- Ära leiuta midagi, mida transkriptsioonis pole. Ära nimeta kõrvalisi isikuid, kelle nimi on ebaselge.

TRANSKRIPTSIOON:
{transcript}
"""

TS_RE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})$")


def to_seconds(ts: str) -> int | None:
    m = TS_RE.match(ts.strip())
    if not m:
        return None
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))


def compact_transcript(words: list, max_chars: int = 150_000) -> str:
    lines = [f"[{subtitles.hms(s)}] {t}" for s, _spk, t in subtitles.paragraphs(words, max_seconds=60)]
    out = "\n".join(lines)
    return out if len(out) <= max_chars else out[:max_chars] + "\n[…lühendatud…]"


def parse_response(text: str, duration: float) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("vastuses pole JSON-it")
    data = json.loads(m.group(0))
    summary = str(data.get("summary", "")).strip()
    if not summary:
        raise ValueError("kokkuvõte puudub")
    chapters, last = [], -1
    for ch in data.get("chapters", []):
        sec = to_seconds(str(ch.get("t", "")))
        title = str(ch.get("title", "")).strip()[:60]
        text = str(ch.get("summary", "")).strip()
        if sec is None or not title or sec >= max(duration, 1):
            continue
        if chapters and sec - last < 10:
            continue
        chapters.append((sec, title, text))
        last = sec
    if chapters and chapters[0][0] != 0:
        chapters.insert(0, (0, "Algus", ""))
    if len(chapters) < 3:  # YouTube näitab peatükke alates kolmest
        chapters = []
    return {"summary": summary, "chapters": chapters}


VISUAL_NOTE = """
EKRAANIL NÄHTU (videokaadrite põhjal; kasuta nimede, terminite ja teemade täpsustamiseks). Kui kõneleja
osutab ekraanile („vajuta siia“, „siit avaneb see“), kirjuta kokkuvõtetesse konkreetselt, mida mõeldi
(nt „Salvesta-nupp“, „menüü Fail → Ekspordi“):
{notes}
"""


def generate(cfg: SummaryConfig, words: list, title: str, lang: str, run=None, log=print,
             visual_notes: str = "") -> dict:
    prompt = PROMPT.format(title=title, lang=LANG_NAMES.get(lang, lang),
                           out_lang=LANG_NAMES.get(lang, "transkriptsiooni"), transcript=compact_transcript(words))
    if visual_notes:
        prompt += VISUAL_NOTE.format(notes=visual_notes)
    if run is not None:
        text = run(prompt)
    else:
        provider = cfg.provider or llm.CLAUDE
        cmd = llm.summary_command(provider, cfg.command)
        log(f"  kokkuvõte ja peatükid ({llm.name(provider)}: {' '.join(cmd[:2])})…")
        try:
            r = osutil.run(cmd, input=prompt, capture_output=True, text=True, timeout=cfg.timeout_s)
        except FileNotFoundError as e:
            raise RuntimeError(f"{cmd[0]} puudub ({osutil.install_hint(Path(cmd[0]).stem)})") from e
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
        text = r.stdout
    return parse_response(text, words[-1].end if words else 0)


def youtube_description(desc: dict) -> str:
    """Valmis tekst YouTube'i kirjeldusse kopeerimiseks."""
    parts = [desc["summary"]]
    if desc["chapters"]:
        parts += [""] + [f"{subtitles.hms(c[0])} {c[1]}" for c in desc["chapters"]]
    return "\n".join(parts) + "\n"
