"""Heli eraldamine, keele tuvastus ja kõnetuvastus whisper.cpp-ga (+ VAD, kordusfilter, ajatemplite parandus)."""
from __future__ import annotations

import errno
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import osutil
from .config import AsrConfig


class AsrError(RuntimeError):
    pass


# --- pilvefailid (OneDrive/iCloud „ainult pilves“) --------------------------------------------

def allow_cloud_downloads() -> None:
    """macOS: luba protsessil pilvefaile alla laadida (taustaprotsessides vaikimisi keelatud → EDEADLK)."""
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        libc.setiopolicy_np(3, 0, 2)  # VFS_MATERIALIZE_DATALESS_FILES, PROCESS, ON
    except Exception:  # noqa: BLE001
        pass


def materialize(path: Path, timeout_s: int = 1800) -> None:
    allow_cloud_downloads()
    t0 = time.time()
    while True:
        try:
            with open(path, "rb") as f:
                f.read(1)
                f.seek(-1, 2)
                f.read(1)
            return
        except OSError as e:
            if e.errno != errno.EDEADLK or time.time() - t0 > timeout_s:
                raise AsrError(f"faili ei saanud lugeda/pilvest alla laadida: {e}") from e
            time.sleep(10)


# --- heli ---------------------------------------------------------------------------------------

def extract_audio(cfg: AsrConfig, video: Path, out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if out_wav.exists() and out_wav.stat().st_size > 0:
        return out_wav
    materialize(video)
    tmp = out_wav.with_suffix(".part.wav")
    cmd = [cfg.ffmpeg_bin, "-nostdin", "-y", "-loglevel", "error", "-i", str(video),
           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp)]
    try:
        r = osutil.run(cmd, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise AsrError(f"ffmpeg puudub ({osutil.install_hint('ffmpeg')})") from e
    if r.returncode != 0:
        raise AsrError(f"ffmpeg ebaõnnestus: {r.stderr.strip()[-500:]}")
    tmp.replace(out_wav)
    return out_wav


# --- keele tuvastus ----------------------------------------------------------------------------

_LANG_RE = re.compile(r"auto-detected language:\s*([a-z]{2,3})(?:\s*\(p\s*=\s*([\d.]+)\))?", re.I)
DETECT_CLIP_S = 30
DETECT_POINTS = (0.1, 0.35, 0.6, 0.85)  # proovikohad salvestuse pikkuse suhtes


def wav_duration(wav: Path) -> float:
    """16 kHz mono 16-bit PCM: 32 000 baiti sekundis (44-baidine päis)."""
    return max(wav.stat().st_size - 44, 0) / 32000


def _detect_clip(cfg: AsrConfig, model: Path, wav: Path) -> tuple[str, float] | None:
    cmd = [cfg.whisper_bin, "-m", str(model), "-f", str(wav), "-l", "auto", "-dl", "-t", str(cfg.threads)]
    r = osutil.run(cmd, capture_output=True, text=True, timeout=600)
    m = _LANG_RE.search((r.stderr or "") + (r.stdout or ""))
    if not m:
        return None
    return m.group(1).lower(), float(m.group(2) or 1.0)


def detect_language(cfg: AsrConfig, wav: Path, log=print) -> str:
    """Üldise mudeliga mitmest kohast võetud 30 s lõikude põhjal (kaalutud hääletus).

    Ainult alguse järgi otsustamine eksib koosolekusalvestustes, mis algavad vaikuse, müra või
    paari ingliskeelse sõnaga („Yeah…“), kuigi jutt on eesti keeles. whisper-cli `-dl` ei arvesta
    nihet (`-ot`), seega lõigatakse proovid ffmpegiga eraldi failidesse.
    Kui üldist mudelit pole, eeldame eesti keelt.
    """
    model = Path(cfg.model_multi).expanduser()
    if not model.exists():
        log("  (üldine Whisperi mudel puudub – eeldan eesti keelt; vt `videotrans doctor`)")
        return "et"
    dur = wav_duration(wav)
    if dur <= DETECT_CLIP_S * 3:
        found = _detect_clip(cfg, model, wav)
        return found[0] if found else "et"
    votes: dict[str, float] = {}
    clip = wav.with_name("lang-probe.wav")
    try:
        for frac in DETECT_POINTS:
            start = max(0.0, min(dur * frac, dur - DETECT_CLIP_S))
            r = osutil.run([cfg.ffmpeg_bin, "-nostdin", "-y", "-loglevel", "error", "-ss", f"{start:.1f}",
                            "-t", str(DETECT_CLIP_S), "-i", str(wav), "-c:a", "pcm_s16le", str(clip)],
                           capture_output=True, text=True)
            if r.returncode != 0 or not clip.exists():
                continue
            found = _detect_clip(cfg, model, clip)
            if found:
                votes[found[0]] = votes.get(found[0], 0.0) + found[1]
    finally:
        clip.unlink(missing_ok=True)
    if not votes:
        return "et"
    log("  keele tuvastus: " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(votes.items(), key=lambda x: -x[1])))
    return max(votes.items(), key=lambda x: (x[1], x[0] == "et"))[0]


# --- järeltöötlus (sama, mis loengute töövoos) ---------------------------------------------------

_JUNK = {"i", "h", "hm", "mm", "eh", "uh", "um"}


def _drop_loops(words: list[dict], max_n: int = 8, min_repeats: int = 3) -> list[dict]:
    """Whisperi kordustsüklid: sama 1–8-sõnaline fraas ≥3 korda järjest → jäta üks alles."""
    norm = lambda w: w["text"].lower().strip(".,!?;:…")  # noqa: E731
    out: list[dict] = []
    i, n = 0, len(words)
    while i < n:
        best = None
        for size in range(1, max_n + 1):
            if i + size * min_repeats > n:
                break
            pat = [norm(w) for w in words[i:i + size]]
            reps = 1
            while i + (reps + 1) * size <= n and [norm(w) for w in words[i + reps * size:i + (reps + 1) * size]] == pat:
                reps += 1
            if reps >= min_repeats and (best is None or size * reps > best[0] * best[1]):
                best = (size, reps)
        if best:
            size, reps = best
            keep = words[i:i + size]
            keep[-1] = dict(keep[-1], end=words[i + size * reps - 1]["end"])
            out.extend(keep)
            i += size * reps
        else:
            out.append(words[i])
            i += 1
    return out


def _spread_collapsed(words: list[dict], min_word: float = 0.12) -> None:
    """Sama ajatempliga sõnade rühm → jaota ühtlaselt."""
    i, n = 0, len(words)
    while i < n:
        j = i
        while j + 1 < n and abs(words[j + 1]["start"] - words[i]["start"]) < 1e-3:
            j += 1
        if j > i:
            lo = words[i]["start"]
            hi = max(words[j]["end"], words[j + 1]["start"] if j + 1 < n else words[j]["end"])
            if hi - lo < (j - i + 1) * min_word:
                hi = lo + (j - i + 1) * min_word
            step = (hi - lo) / (j - i + 1)
            for k in range(i, j + 1):
                words[k]["start"] = round(lo + (k - i) * step, 3)
                words[k]["end"] = round(lo + (k - i + 1) * step, 3)
        i = j + 1


def whisper_json_to_words(wj: dict) -> list[dict]:
    """whisper.cpp JSON (-ml 1 -sow: üks sõna segmendi kohta) → [{text, start, end}]."""
    words = []
    for seg in wj.get("transcription", []):
        text = (seg.get("text") or "").strip()
        if not text or text.startswith("[") or text.startswith("("):
            continue
        core = "".join(ch for ch in text if ch.isalnum())
        if not core or core.lower() in _JUNK:
            continue
        off = seg.get("offsets") or {}
        start, end = off.get("from", 0) / 1000.0, off.get("to", 0) / 1000.0
        if end <= start:
            end = start + 0.2
        words.append({"text": text, "start": round(start, 3), "end": round(end, 3)})
    words = _drop_loops(words)
    _spread_collapsed(words)
    return words


def words_to_result(words: list[dict], new_turn_gap: float = 2.0) -> dict:
    """Ühisformaat (est-asr result.json), mida subtitles.load_words loeb."""
    turns, cur = [], []
    for w in words:
        if cur and w["start"] - cur[-1]["end"] > new_turn_gap:
            turns.append(cur)
            cur = []
        cur.append(w)
    if cur:
        turns.append(cur)
    tjs = [{"speaker": "S1", "start": t[0]["start"], "end": t[-1]["end"],
            "words": [{"word_with_punctuation": w["text"], "start": w["start"], "end": w["end"]} for w in t]}
           for t in turns]
    return {"speakers": {"S1": {}}, "sections": [{"type": "speech", "turns": tjs}]}


_PROGRESS_RE = re.compile(r"progress\s*=\s*(\d+)\s*%")


def _run_whisper(cmd: list[str], logf, timeout_s: float, progress=None) -> int:
    """whisper-cli väljund logifaili rida-realt; `-pp` edenemisread → progress(protsent)."""
    p = osutil.popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    timer = threading.Timer(timeout_s, p.kill)
    timer.start()
    try:
        for line in p.stdout:
            logf.write(line)
            m = _PROGRESS_RE.search(line) if progress else None
            if m:
                progress(int(m.group(1)))
        return p.wait()
    finally:
        timer.cancel()


def transcribe(cfg: AsrConfig, wav: Path, lang: str, job_dir: Path, log=print, progress=None) -> Path:
    """→ job_dir/result.json (vahemälu: kui olemas, ei tehta uuesti). `progress(protsent)` valikuline."""
    result_json = job_dir / f"result-{lang}.json"
    if result_json.exists():
        return result_json
    model = Path(cfg.model_et if lang == "et" else cfg.model_multi).expanduser()
    if not model.exists():
        raise AsrError(f"Whisperi mudel puudub: {model} (vt `videotrans doctor`)")
    base = job_dir / f"whisper-{lang}"
    cmd = [cfg.whisper_bin, "-m", str(model), "-f", str(wav), "-l", lang, "-t", str(cfg.threads),
           "-ml", "1", "-sow", "-oj", "-of", str(base), "-pp"]
    if cfg.max_context is not None and cfg.max_context >= 0:
        cmd += ["-mc", str(cfg.max_context)]
    vad = Path(cfg.vad_model).expanduser() if cfg.vad_model else None
    if vad and vad.exists():
        cmd += ["--vad", "-vm", str(vad)]
    elif vad:
        log(f"  HOIATUS: VAD-mudel puudub ({vad}) – jätkan ilma")
    log(f"  kõnetuvastus ({lang}, {model.name})…")
    with open(job_dir / "asr.log", "w", encoding="utf-8") as logf:
        try:
            code = _run_whisper(cmd, logf, cfg.timeout_hours * 3600, progress)
        except FileNotFoundError as e:
            raise AsrError(f"{cfg.whisper_bin} puudub ({osutil.install_hint('whisper')})") from e
    wj_path = base.with_suffix(".json")
    if code != 0 or not wj_path.exists():
        tail = (job_dir / "asr.log").read_text(encoding="utf-8", errors="replace")[-1200:]
        raise AsrError(f"whisper.cpp ebaõnnestus (kood {code}):\n{tail}")
    words = whisper_json_to_words(json.loads(wj_path.read_text(encoding="utf-8", errors="replace")))
    if not words:
        raise AsrError("kõnetuvastus andis tühja tulemuse – kas videol on heli?")
    result_json.write_text(json.dumps(words_to_result(words), ensure_ascii=False), encoding="utf-8")
    return result_json
