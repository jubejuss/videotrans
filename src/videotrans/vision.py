"""Valikuline video-analüüs: kaadrid videost → keelemudel (Claude või ChatGPT) vaatab neid koos transkriptsiooniga.

Tulemus:
- parandused (valesti kuuldud nimed, terminid, numbrid, mis on ekraanil kirjas) → rakenduvad sõnadele,
  seega ka subtiitritele, tekstile ja kokkuvõttele;
- ekraanil nähtu lühikirjeldus ajatemplitega → antakse kokkuvõtte koostajale lisakontekstiks.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import replace
from pathlib import Path

from . import llm, osutil, subtitles
from .config import AsrConfig, VisionConfig
from .summary import LANG_NAMES, compact_transcript, to_seconds


_PUNCT = ".,!?;:…\"'«»„“”()"


class VisionError(RuntimeError):
    pass


# --- kaadrid --------------------------------------------------------------------------------------

_PTS_RE = re.compile(r"pts_time:\s*([0-9.]+)")


def extract_frames(asr_cfg: AsrConfig, cfg: VisionConfig, video: Path, out_dir: Path) -> list[tuple[float, Path]]:
    """Stseenivahetused (uus slaid/kaader) + vähemalt iga `interval_s` järel üks kaader.

    Vaikimisi ainult võtmekaadrid (kiire ka pikkade videote puhul); ekraanisalvestuse režiimis kõik kaadrid. Tagastab [(aeg sekundites, jpg), …],
    kokku kuni `max_frames`. Helifaili puhul tühi loend.
    """
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    if not has_video(asr_cfg, video):
        return []
    sel = (f"gt(scene\\,{cfg.scene_threshold})"
           f"+isnan(prev_selected_t)+gte(t-prev_selected_t\\,{cfg.interval_s})")
    vf = f"select='{sel}',showinfo,scale='min({cfg.width}\\,iw)':-2"
    # Ainult võtmekaadrid on kiire, aga ekraanisalvestustes on neid harva (slaidivahetus jääks nägemata)
    skip = ["-skip_frame", "nokey"] if cfg.keyframes_only else []
    cmd = [asr_cfg.ffmpeg_bin, "-nostdin", "-hide_banner", *skip, "-i", str(video),
           "-an", "-vf", vf, "-fps_mode", "vfr", "-q:v", "4", str(out_dir / "f_%05d.jpg")]
    try:
        r = osutil.run(cmd, capture_output=True, text=True, timeout=cfg.timeout_s)
    except FileNotFoundError as e:
        raise VisionError(f"ffmpeg puudub ({osutil.install_hint('ffmpeg')})") from e
    files = sorted(out_dir.glob("f_*.jpg"))
    if r.returncode != 0:
        raise VisionError(f"kaadrite eraldamine ebaõnnestus: {r.stderr.strip()[-400:]}")
    if not files:
        return []
    times = [float(x) for x in _PTS_RE.findall(r.stderr)]
    if len(times) != len(files):  # ei tohiks juhtuda; ilma aegadeta pole kaadritest kasu
        raise VisionError(f"kaadrite ajad ei klapi ({len(times)} aega, {len(files)} faili)")
    frames = list(zip(times, files))
    return _thin(frames, cfg.max_frames, min_gap=cfg.min_gap_s)


def has_video(asr_cfg: AsrConfig, video: Path) -> bool:
    """Kas failis on päris videopilt (mitte ainult heli või helifaili kaanepilt)?"""
    probe = osutil.sibling_tool(asr_cfg.ffmpeg_bin, "ffprobe")
    try:
        r = osutil.run([probe, "-v", "error", "-select_streams", "v", "-show_entries",
                            "stream_disposition=attached_pic", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, timeout=120)
    except FileNotFoundError as e:
        raise VisionError(f"ffprobe puudub ({osutil.install_hint('ffmpeg')})") from e
    return any(line.strip().startswith("0") for line in r.stdout.splitlines())


# Ekraanile osutavad sõnad („vajutad siia“, „siit avaneb“, „click here“). Tüvede algused, väiketähtedega.
DEICTIC_WORDS = {"siia", "siin", "siit", "sinna", "seal", "sealt", "vali", "valid", "valime", "here", "there",
                 "tap", "type"}
DEICTIC_STEMS = ("vajut", "klõps", "klikk", "kliki", "lohista", "trüki", "sisesta", "click", "press", "select",
                 "drag", "scroll")


def _is_deictic(text: str) -> bool:
    core = text.strip(_PUNCT).lower()
    return core in DEICTIC_WORDS or (core.startswith(DEICTIC_STEMS) and core not in ("selection", "pressure"))


def deictic_moments(words: list, min_gap: float = 6.0, limit: int = 30, context: int = 4) -> list[tuple[float, str]]:
    """Hetked, kus kõneleja osutab ekraanile → [(aeg, „…vajutad siia…“)], vähemalt `min_gap` s vahega."""
    out: list[tuple[float, str]] = []
    for i, w in enumerate(words):
        if not _is_deictic(w.text) or (out and w.start - out[-1][0] < min_gap):
            continue
        quote = " ".join(x.text for x in words[max(0, i - context):i + context + 1])
        out.append((w.start, quote))
    if len(out) > limit > 0:
        step = len(out) / limit
        out = [out[int(k * step)] for k in range(limit)]
    return out


def extract_moment_frames(asr_cfg: AsrConfig, video: Path, moments: list[tuple[float, str]], out_dir: Path,
                          width: int = 768, delay: float = 0.7, timeout_s: int = 900) -> list[tuple[float, Path, str]]:
    """Üks kaader iga osutamishetke kohta (veidi pärast sõna – tegevus järgneb tavaliselt ütlemisele)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for k, (t, quote) in enumerate(moments, 1):
        p = out_dir / f"u_{k:05d}.jpg"
        cmd = [asr_cfg.ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y", "-ss", f"{t + delay:.2f}",
               "-i", str(video), "-frames:v", "1", "-vf", f"scale='min({width}\\,iw)':-2", "-q:v", "4", str(p)]
        osutil.run(cmd, capture_output=True, timeout=timeout_s)
        if p.exists() and p.stat().st_size > 0:
            frames.append((t, p, quote))
    return frames


def _thin(frames: list[tuple[float, Path]], max_frames: int, min_gap: float = 2.0) -> list[tuple[float, Path]]:
    """Eemalda liiga tihedad kaadrid ja vajadusel vähenda ühtlaselt `max_frames`-ini."""
    kept: list[tuple[float, Path]] = []
    for t, p in frames:
        if kept and t - kept[-1][0] < min_gap:
            continue
        kept.append((t, p))
    if len(kept) > max_frames > 0:
        step = len(kept) / max_frames
        kept = [kept[int(i * step)] for i in range(max_frames)]
    return kept


# --- Claude ---------------------------------------------------------------------------------------

PROMPT = """Allpool on video automaatne transkriptsioon (kõnetuvastus, sisaldab vigu). Lisaks on sul videost
võetud kaadrid (JPEG-failid kaustas {frames_dir}). Video: „{title}“. Keel: {lang}.

Vaata läbi KÕIK allpool loetletud kaadrid (loe failid Read-tööriistaga; kui pildid on sõnumile juba lisatud,
on need samas järjekorras nagu loetelus). Seejärel võrdle ekraanil nähtavat transkriptsiooniga.

KAADRID (fail – aeg videos):
{frame_list}

{moments_note}
Tagasta AINULT JSON (ilma markdowni ja selgitusteta):
{{
  "on_screen": [{{"t": "0:12", "text": "mis on ekraanil: slaidi pealkiri, olulised terminid, nimed, numbrid; kuni 40 sõna"}}, ...],
  "corrections": [{{"t": "0:15", "wrong": "täpne sõna või fraas transkriptsioonist",
                   "right": "õige kuju", "scope": "here"}}, ...],
  "ui": [{{"t": "1:23", "quote": "vajutad siia", "target": "nupp „Salvesta“ (akna paremas ülanurgas)"}}, ...]
}}

Reeglid parandustele:
- Paranda AINULT siis, kui kaadril on õige kuju selgelt kirjas (nimi, termin, lühend, number, toote- või
  kohanimi) ja transkriptsioonis on see ilmselgelt valesti kuuldud. Ära paranda grammatikat ega sõnastust.
- "wrong" peab olema transkriptsioonis sõna-sõnalt olemas (1–4 sõna). "t" on selle transkriptsioonilõigu
  ajatempel, kus "wrong" esineb (mitte kaadri aeg).
- "right" on sama koha õige kirjapilt, mitte ümbersõnastus.
- "scope": "all", kui sama viga kordub kogu transkriptsioonis (nt nimi), muidu "here".
- Kui midagi parandada pole, tagasta "corrections": [].
- "on_screen" kirjelda {out_lang} keeles; jäta välja kaadrid, kus pole midagi sisulist (nt ainult esineja nägu),
  ja ühenda järjestikused sama sisuga kaadrid.

Reeglid "ui" jaoks (ekraanile osutamine):
- Täida ainult OSUTAMISHETKEDE kohta (vt eespool). "t" on hetke aeg loetelust, "quote" lühike osa kõneleja
  sõnadest (2–5 sõna), "target" ütleb konkreetselt, mida mõeldi: nupu/menüü/välja/vaate nimi täpselt nii,
  nagu see ekraanil kirjas on, ja vajadusel asukoht. Kuni 15 sõna, {out_lang} keeles.
- Kui kaadrilt ei selgu, millele osutati, jäta see hetk välja. Ära arva.

TRANSKRIPTSIOON:
{transcript}
"""

MOMENTS_NOTE = """OSUTAMISHETKED: kaadrid u_*.jpg on võetud hetkedel, kui kõneleja osutab ekraanile („vajutad siia“,
„siit avaneb see“). Tuvasta iga sellise kaadri põhjal, millist nuppu, menüüd, välja või vaadet mõeldi
(otsi esiletõstu, hiirekursorit, avatud menüüd, uut akent):
{items}
"""


def build_prompt(words: list, frames: list[tuple[float, Path]], frames_dir: Path, title: str, lang: str,
                 moments: list[tuple[float, Path, str]] | None = None) -> str:
    frame_list = "\n".join(f"{p.name} – {subtitles.hms(t)}" for t, p in frames)
    moments_note = ""
    if moments:
        frame_list += "\n" + "\n".join(f"{p.name} – {subtitles.hms(t)} (osutamishetk)" for t, p, _q in moments)
        items = "\n".join(f"{p.name} – {subtitles.hms(t)}: „{q}“" for t, p, q in moments)
        moments_note = MOMENTS_NOTE.format(items=items)
    return PROMPT.format(frames_dir=frames_dir, title=title, lang=LANG_NAMES.get(lang, lang),
                         moments_note=moments_note,
                         out_lang=LANG_NAMES.get(lang, "transkriptsiooni"), frame_list=frame_list,
                         transcript=compact_transcript(words))


def parse_response(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("vastuses pole JSON-it")
    data = json.loads(m.group(0))
    on_screen, corrections = [], []
    for item in data.get("on_screen", []) or []:
        sec = to_seconds(str(item.get("t", "")))
        txt = str(item.get("text", "")).strip()
        if sec is not None and txt:
            on_screen.append({"t": sec, "text": txt[:400]})
    for item in data.get("corrections", []) or []:
        sec = to_seconds(str(item.get("t", "")))
        wrong = str(item.get("wrong", "")).strip()
        right = str(item.get("right", "")).strip()
        if sec is None or not wrong or not right or _norm(wrong) == _norm(right):
            continue
        if len(wrong.split()) > 6 or len(right.split()) > 8:
            continue  # liiga pikk → tõenäoliselt ümbersõnastus, mitte parandus
        corrections.append({"t": sec, "wrong": wrong, "right": right,
                            "scope": "all" if item.get("scope") == "all" else "here"})
    ui = []
    for item in data.get("ui", []) or []:
        sec = to_seconds(str(item.get("t", "")))
        target = str(item.get("target", "")).strip()
        if sec is not None and target:
            ui.append({"t": sec, "quote": str(item.get("quote", "")).strip()[:80], "target": target[:160]})
    return {"on_screen": on_screen, "corrections": corrections, "ui": ui}


def analyze(cfg: VisionConfig, asr_cfg: AsrConfig, video: Path, words: list, title: str, lang: str,
            job_dir: Path, run=None, log=print) -> dict:
    """→ {"on_screen": [...], "corrections": [...], "frames": n}. `run(prompt, frames_dir)` testimiseks."""
    frames_dir = job_dir / "frames"
    log("  video-analüüs: kaadrid…")
    frames = extract_frames(asr_cfg, cfg, video, frames_dir)
    if not frames:
        log("  video-analüüs: videopilti pole (helifail?) – jätan vahele")
        shutil.rmtree(frames_dir, ignore_errors=True)
        return {"on_screen": [], "corrections": [], "ui": [], "frames": 0}
    moments = []
    if cfg.ui_moments and cfg.max_ui_frames > 0:
        found = deictic_moments(words, limit=cfg.max_ui_frames)
        if found:
            log(f"  video-analüüs: {len(found)} osutamishetke („siia“, „see nupp“ …)")
            moments = extract_moment_frames(asr_cfg, video, found, frames_dir, width=cfg.width,
                                            timeout_s=cfg.timeout_s)
    prompt = build_prompt(words, frames, frames_dir, title, lang, moments)
    if run is not None:
        text = run(prompt, frames_dir)
    else:
        provider = cfg.provider or llm.CLAUDE
        images = [p for _t, p in frames] + [p for _t, p, _q in moments]
        cmd = llm.vision_command(provider, cfg.command, frames_dir, images)
        log(f"  video-analüüs: {len(images)} kaadrit → {llm.name(provider)} ({' '.join(cmd[:2])})…")
        try:
            r = osutil.run(cmd, input=prompt, capture_output=True, text=True, timeout=cfg.timeout_s,
                           cwd=frames_dir)
        except FileNotFoundError as e:
            raise VisionError(f"{cmd[0]} puudub ({osutil.install_hint(Path(cmd[0]).stem)})") from e
        if r.returncode != 0:
            raise VisionError((r.stderr or r.stdout).strip()[-300:])
        text = r.stdout
    result = parse_response(text)
    result["frames"] = len(frames) + len(moments)
    shutil.rmtree(frames_dir, ignore_errors=True)
    return result


# --- paranduste rakendamine -------------------------------------------------------------------------

def _norm(s: str) -> str:
    return " ".join(w.strip(_PUNCT).lower() for w in s.split())


def apply_corrections(words: list, corrections: list[dict], window: float = 150.0) -> tuple[list, list[dict]]:
    """Asenda transkriptsioonis valesti kuuldud sõnad. Tagastab (uued sõnad, tegelikult tehtud parandused).

    Kirjavahemärgid sõna lõpus ja suur algustäht lause alguses säilivad.
    """
    words = list(words)
    applied: list[dict] = []
    for c in corrections:
        pat = _norm(c["wrong"]).split()
        right = c["right"].split()
        if not pat or not right:
            continue
        n, hits, i = len(pat), [], 0
        while i + n <= len(words):
            if [w.text.strip(_PUNCT).lower() for w in words[i:i + n]] == pat:
                if c["scope"] == "all" or abs(words[i].start - c["t"]) <= window:
                    hits.append(i)
                    i += n
                    continue
            i += 1
        if c["scope"] != "all" and hits:  # ainult lähim esinemine
            hits = [min(hits, key=lambda k: abs(words[k].start - c["t"]))]
        for i in reversed(hits):
            old = words[i:i + n]
            words[i:i + n] = _replacement(old, right)
        if hits:
            applied.append(dict(c, count=len(hits)))
    return words, applied


def _replacement(old: list, right: list[str]) -> list:
    tail = old[-1].text[len(old[-1].text.rstrip(_PUNCT)):]
    head = old[0].text[:len(old[0].text) - len(old[0].text.lstrip(_PUNCT))]
    toks = list(right)
    if tail and not toks[-1].endswith(tuple(_PUNCT)):
        toks[-1] += tail
    if head and not toks[0].startswith(tuple(_PUNCT)):
        toks[0] = head + toks[0]
    first_core = old[0].text.lstrip(_PUNCT)
    if first_core[:1].isupper() and toks[0][:1].islower():
        toks[0] = toks[0][:1].upper() + toks[0][1:]
    lo, hi = old[0].start, old[-1].end
    step = (hi - lo) / len(toks)
    return [replace(old[min(k, len(old) - 1)], text=t, start=round(lo + k * step, 3),
                    end=round(lo + (k + 1) * step, 3)) for k, t in enumerate(toks)]


def annotate_ui(words: list, ui: list[dict], window: float = 8.0) -> list:
    """Ainult MD jaoks: lisa osutava sõna („siia“) järele märge, millele osutati: siia _[→ nupp „Salvesta“]_."""
    words = list(words)
    for u in ui:
        near = [i for i, w in enumerate(words) if abs(w.start - u["t"]) <= window]
        if not near:
            continue
        quote = {x.strip(_PUNCT).lower() for x in u.get("quote", "").split()}
        hits = [i for i in near if _is_deictic(words[i].text)
                and (not quote or words[i].text.strip(_PUNCT).lower() in quote)]
        i = min(hits or near, key=lambda k: abs(words[k].start - u["t"]))
        # märge fraasi lõppu: „vajutad siia.“ → pärast „siia.“
        while (quote and i + 1 < len(words) and words[i + 1].start - words[i].end < 2.0
               and words[i + 1].text.strip(_PUNCT).lower() in quote and not words[i].text.endswith(".")):
            i += 1
        words[i] = replace(words[i], text=f"{words[i].text} _[→ {u['target']}]_")
    return words


def on_screen_notes(result: dict | None) -> str:
    """Kokkuvõtte prompti lisatav tekst: mis oli ekraanil ja millele kõneleja osutas."""
    if not result:
        return ""
    items = [(x["t"], x["text"]) for x in result.get("on_screen", [])]
    items += [(u["t"], f"kõneleja osutab („{u['quote']}“): {u['target']}") for u in result.get("ui", [])]
    return "\n".join(f"[{subtitles.hms(t)}] {txt}" for t, txt in sorted(items, key=lambda x: x[0]))
