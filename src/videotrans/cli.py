"""videotrans – video → subtiitrid (SRT/VTT), transkriptsioon (MD/TXT), kokkuvõte ja peatükid."""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import asr, subtitles, summary
from .config import CONFIG_PATH, CONFIG_TEMPLATE, Config, load

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}


def job_id(path: Path) -> str:
    st = path.stat()
    return hashlib.sha1(f"{path.resolve()}:{st.st_size}".encode()).hexdigest()[:12]


def notify(title: str, text: str) -> None:
    if sys.platform == "darwin":
        t = text.replace('"', "'")[:200]
        subprocess.run(["osascript", "-e", f'display notification "{t}" with title "{title}"'],
                       capture_output=True)


def process(cfg: Config, video: Path, lang: str = "auto", out_dir: Path | None = None, formats=None,
            do_summary: bool = True, force: bool = False, log=print, summarize=None) -> list[Path]:
    video = video.expanduser().resolve()
    formats = formats or cfg.output.formats
    out_dir = (out_dir or (Path(cfg.output.dir).expanduser() if cfg.output.dir else video.parent))
    out_dir.mkdir(parents=True, exist_ok=True)
    job = cfg.cache_dir / job_id(video)
    if force and job.exists():
        shutil.rmtree(job)
    job.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log(f"▶ {video.name}")
    wav = asr.extract_audio(cfg.asr, video, job / "audio_16k.wav")
    if lang == "auto":
        lang = asr.detect_language(cfg.asr, wav, log=log)
        log(f"  keel: {lang}")
    result = asr.transcribe(cfg.asr, wav, lang, job, log=log)
    words, _ = subtitles.load_words(result)
    cues = subtitles.segment(words, max_line=cfg.output.max_line, max_duration=cfg.output.max_duration)

    desc = None
    if do_summary and cfg.summary.enabled and ("md" in formats or "chapters" in formats):
        cache = job / f"summary-{lang}.json"
        if cache.exists():
            import json
            d = json.loads(cache.read_text(encoding="utf-8"))
            desc = {"summary": d["summary"], "chapters": [tuple(c) for c in d["chapters"]]}
        else:
            try:
                desc = summary.generate(cfg.summary, words, video.stem, lang, run=summarize, log=log)
                import json
                cache.write_text(json.dumps(desc, ensure_ascii=False), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                log(f"  HOIATUS: kokkuvõtet ei saanud ({e}) – jätkan ilma")

    stem = video.stem
    written: list[Path] = []

    def write(suffix: str, text: str):
        p = out_dir / f"{stem}{suffix}"
        p.write_text(text, encoding="utf-8")
        written.append(p)

    if "srt" in formats:
        write(f".{lang}.srt", subtitles.to_srt(cues))
    if "vtt" in formats:
        write(f".{lang}.vtt", subtitles.to_vtt(cues, lang))
    if "txt" in formats:
        write(".txt", subtitles.to_text(words))
    if "md" in formats:
        dur = subtitles.hms(words[-1].end) if words else ""
        write(".md", subtitles.to_markdown(words, stem, {"keel": lang, "kestus": dur}, desc))
    if desc and desc["chapters"]:
        write(".peatukid.txt", summary.youtube_description(desc))
    if (job / "audio_16k.wav").exists():
        (job / "audio_16k.wav").unlink()  # suur fail; tulemus jääb vahemällu
    log(f"  ✓ valmis {time.time() - t0:.0f} s: " + ", ".join(p.name for p in written))
    return written


def cmd_doctor(cfg: Config) -> int:
    ok = True

    def check(name, good, hint=""):
        nonlocal ok
        print(f"{'✓' if good else '✗'} {name}" + ("" if good else f"  → {hint}"))
        ok &= bool(good) or "valikuline" in hint

    check("ffmpeg", shutil.which(cfg.asr.ffmpeg_bin), "brew install ffmpeg")
    check("whisper.cpp (" + cfg.asr.whisper_bin + ")", shutil.which(cfg.asr.whisper_bin), "brew install whisper-cpp")
    check(f"eesti mudel {cfg.asr.model_et}", Path(cfg.asr.model_et).expanduser().exists(),
          "./install.sh laadib alla (TalTechNLP/whisper-large-v3-turbo-et-verbatim, GGML)")
    check(f"üldine mudel {cfg.asr.model_multi}", Path(cfg.asr.model_multi).expanduser().exists(),
          "valikuline – muud keeled ja keele tuvastus: ./install.sh --multilang")
    check(f"VAD-mudel {cfg.asr.vad_model}", Path(cfg.asr.vad_model).expanduser().exists(),
          "valikuline, kuid soovitatav: ./install.sh laadib alla")
    check("kokkuvõte: " + cfg.summary.command[0], shutil.which(cfg.summary.command[0]),
          "valikuline – Claude Code (claude) või --no-summary")
    print(f"seadistus: {CONFIG_PATH}{'' if CONFIG_PATH.exists() else ' (puudub, kasutan vaikeväärtusi)'}")
    print(f"vahemälu:  {cfg.cache_dir}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    asr.allow_cloud_downloads()
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["doctor"]:
        return cmd_doctor(load())
    if argv[:1] == ["init"]:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        if CONFIG_PATH.exists():
            print(f"Juba olemas: {CONFIG_PATH}")
        else:
            CONFIG_PATH.write_text(CONFIG_TEMPLATE, encoding="utf-8")
            print(f"Loodud: {CONFIG_PATH}")
        return 0

    ap = argparse.ArgumentParser(prog="videotrans",
                                 description="Video → subtiitrid (SRT/VTT), transkriptsioon (MD/TXT), kokkuvõte ja peatükid. "
                                             "Lisakäsud: `videotrans doctor`, `videotrans init`.")
    ap.add_argument("files", nargs="+", type=Path, help="video- või helifailid (või kaustad)")
    ap.add_argument("-l", "--lang", default="auto", help="keel: auto (vaikimisi), et, en, ru, …")
    ap.add_argument("-o", "--out", type=Path, help="väljundkaust (vaikimisi video kõrval)")
    ap.add_argument("-f", "--formats", help="nt srt,vtt,md,txt")
    ap.add_argument("--no-summary", action="store_true", help="ära koosta kokkuvõtet ja peatükke")
    ap.add_argument("--force", action="store_true", help="tee kõik uuesti (ignoreeri vahemälu)")
    ap.add_argument("--notify", action="store_true", help="macOS-i teavitus lõpus")
    ap.add_argument("--reveal", action="store_true", help="näita valmis faile Finderis")
    args = ap.parse_args(argv)

    cfg = load()
    files: list[Path] = []
    for f in args.files:
        f = f.expanduser()
        if f.is_dir():
            files += sorted(p for p in f.iterdir() if p.suffix.lower() in VIDEO_EXT)
        elif f.exists():
            files.append(f)
        else:
            print(f"✗ faili pole: {f}")
    formats = [x.strip() for x in args.formats.split(",")] if args.formats else None
    errors = 0
    for f in files:
        try:
            out = process(cfg, f, lang=args.lang, out_dir=args.out, formats=formats,
                          do_summary=not args.no_summary, force=args.force)
            if args.notify:
                notify("videotrans", f"Valmis: {f.name}")
            if args.reveal and out and sys.platform == "darwin":
                subprocess.run(["open", "-R", str(out[-1])])
        except Exception as e:  # noqa: BLE001
            errors += 1
            print(f"  ✗ {type(e).__name__}: {e}")
            if args.notify:
                notify("videotrans – viga", f"{f.name}: {e}")
    return 1 if errors or not files else 0


if __name__ == "__main__":
    sys.exit(main())
