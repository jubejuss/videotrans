"""videotrans – video → subtiitrid (SRT/VTT), transkriptsioon (MD/TXT), kokkuvõte ja peatükid."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

from . import asr, llm, osutil, subtitles, summary, vision
from .config import CONFIG_PATH, CONFIG_TEMPLATE, Config, load, set_provider

SCREEN_SCENE_THRESHOLD = 0.1  # ekraanisalvestus: slaidivahetus/akna muutus on väiksem kui kaameravideo lõige
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}


def job_id(path: Path) -> str:
    st = path.stat()
    return hashlib.sha1(f"{path.resolve()}:{st.st_size}".encode()).hexdigest()[:12]


notify = osutil.notify


def process(cfg: Config, video: Path, lang: str = "auto", out_dir: Path | None = None, formats=None,
            do_summary: bool = True, force: bool = False, log=print, summarize=None,
            use_vision: bool | None = None, analyze=None, progress=None) -> list[Path]:
    """`use_vision`: None = seadistuse järgi ([vision] enabled), True/False = sundida.

    `progress(etapp, protsent)` (valikuline, nt graafilisele liidesele): etapid audio, lang, asr, vision,
    summary, write; protsent on None peale kõnetuvastuse (asr), kus see on 0–100.
    """
    step = progress or (lambda stage, pct=None: None)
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
    step("audio")
    wav = asr.extract_audio(cfg.asr, video, job / "audio_16k.wav")
    if lang == "auto":
        step("lang")
        lang = asr.detect_language(cfg.asr, wav, log=log)
        log(f"  keel: {lang}")
    step("asr", 0)
    result = asr.transcribe(cfg.asr, wav, lang, job, log=log, progress=lambda pct: step("asr", pct))
    words, _ = subtitles.load_words(result)

    vis = None
    use_vision = cfg.vision.enabled if use_vision is None else use_vision
    if use_vision and words:
        step("vision")
        cache = job / f"vision-v2-{lang}.json"
        if cache.exists():
            vis = json.loads(cache.read_text(encoding="utf-8"))
        else:
            try:
                vis = vision.analyze(cfg.vision, cfg.asr, video, words, video.stem, lang, job, run=analyze, log=log)
                cache.write_text(json.dumps(vis, ensure_ascii=False), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                log(f"  HOIATUS: video-analüüsi ei saanud ({e}) – jätkan ilma")
        if vis:
            words, vis["applied"] = vision.apply_corrections(words, vis.get("corrections", []))
            log(f"  video-analüüs: {len(vis['applied'])} parandust, {len(vis.get('on_screen', []))} ekraanimärget, "
                f"{len(vis.get('ui', []))} osutamist")
    cues = subtitles.segment(words, max_line=cfg.output.max_line, max_duration=cfg.output.max_duration)

    desc = None
    if do_summary and cfg.summary.enabled and ("md" in formats or "chapters" in formats):
        # v2: peatükkide kokkuvõtted; video-analüüsiga eraldi vahemälu (teine sisend)
        cache = job / (f"summary-v2-{lang}-vision.json" if vis else f"summary-v2-{lang}.json")
        if cache.exists():
            d = json.loads(cache.read_text(encoding="utf-8"))
            desc = {"summary": d["summary"], "chapters": [tuple(c) for c in d["chapters"]]}
        else:
            step("summary")
            try:
                desc = summary.generate(cfg.summary, words, video.stem, lang, run=summarize, log=log,
                                        visual_notes=vision.on_screen_notes(vis))
                cache.write_text(json.dumps(desc, ensure_ascii=False), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                log(f"  HOIATUS: kokkuvõtet ei saanud ({e}) – jätkan ilma")

    step("write")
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
        meta = {"keel": lang, "kestus": dur, "video-analüüs": "jah" if vis and vis.get("frames") else ""}
        md_words = vision.annotate_ui(words, vis.get("ui", [])) if vis else words
        write(".md", subtitles.to_markdown(md_words, stem, meta, desc, corrections=(vis or {}).get("applied")))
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

    inst = osutil.install_hint("install")
    multi = inst + (" -MultiLang" if osutil.IS_WIN else " --multilang")
    check("ffmpeg", osutil.which(cfg.asr.ffmpeg_bin), osutil.install_hint("ffmpeg"))
    whisper = osutil.which(cfg.asr.whisper_bin)
    check("whisper.cpp (" + (whisper or cfg.asr.whisper_bin) + ")", whisper, osutil.install_hint("whisper"))
    check(f"eesti mudel {cfg.asr.model_et}", Path(cfg.asr.model_et).expanduser().exists(),
          f"{inst} laadib alla (TalTechNLP/whisper-large-v3-turbo-et-verbatim, GGML)")
    check(f"üldine mudel {cfg.asr.model_multi}", Path(cfg.asr.model_multi).expanduser().exists(),
          f"valikuline – muud keeled ja keele tuvastus: {multi}")
    check(f"VAD-mudel {cfg.asr.vad_model}", Path(cfg.asr.vad_model).expanduser().exists(),
          f"valikuline, kuid soovitatav: {inst} laadib alla")
    cmd = llm.summary_command(cfg.summary.provider, cfg.summary.command)
    tool = Path(cmd[0]).stem
    product = "Codex, logi sisse: codex login" if llm.is_codex(cmd) else "Claude Code"
    check(f"kokkuvõte ({llm.name(cfg.summary.provider)}): {cmd[0]}", osutil.which(cmd[0]),
          f"valikuline – {product} ({osutil.install_hint(tool)}), --provider või --no-summary")
    print(f"• video-analüüs: vaikimisi {'sees' if cfg.vision.enabled else 'väljas'} "
          "(--vision / --no-vision; seadetes [vision] enabled)")
    print(f"seadistus: {CONFIG_PATH}{'' if CONFIG_PATH.exists() else ' (puudub, kasutan vaikeväärtusi)'}")
    print(f"vahemälu:  {cfg.cache_dir}")
    return 0 if ok else 1


def _finish(code: int, pause: bool) -> int:
    """Windowsi otseteelt käivitades sulguks konsooliaken kohe ja veateade jääks nägemata."""
    if pause and code:
        try:
            input("\nVajuta Enter, et aken sulgeda…")
        except EOFError:
            pass
    return code


def main(argv: list[str] | None = None) -> int:
    osutil.console_utf8()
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
    ap.add_argument("files", nargs="*", type=Path, help="video- või helifailid (või kaustad)")
    ap.add_argument("-l", "--lang", default="auto", help="keel: auto (vaikimisi), et, en, ru, …")
    ap.add_argument("-o", "--out", type=Path, help="väljundkaust (vaikimisi video kõrval)")
    ap.add_argument("-f", "--formats", help="nt srt,vtt,md,txt")
    ap.add_argument("--no-summary", action="store_true", help="ära koosta kokkuvõtet ja peatükke")
    ap.add_argument("--provider", choices=sorted(llm.NAMES),
                    help="kokkuvõtte ja video-analüüsi keelemudel: claude (Claude Code) või chatgpt "
                         "(OpenAI Codex CLI, ChatGPT konto); vaikimisi seadistuse järgi (claude)")
    ap.add_argument("--vision", action=argparse.BooleanOptionalAction, default=None,
                    help="vaata ka videopilti: keelemudel parandab kaadritel nähtava teksti järgi valesti kuuldud "
                         "nimed, terminid ja numbrid (vaikimisi seadistuse järgi, algselt väljas)")
    ap.add_argument("--screen-recording", action="store_true",
                    help="video-analüüs ekraanisalvestusele/slaididele: vaatab kõiki kaadreid (mitte ainult "
                         "võtmekaadreid) ja märkab väiksemaid muutusi (aeglasem)")
    ap.add_argument("--scene-threshold", type=float,
                    help="video-analüüsi stseenivahetuse tundlikkus 0–1 (väiksem = rohkem kaadreid; vaikimisi 0.3)")
    ap.add_argument("--force", action="store_true", help="tee kõik uuesti (ignoreeri vahemälu)")
    ap.add_argument("--notify", action="store_true", help="süsteemi teavitus lõpus (macOS, Windows)")
    ap.add_argument("--reveal", action="store_true", help="näita valmis faile Finderis / Exploreris")
    ap.add_argument("--choose", action="store_true", help="kui faile pole antud, ava failivalija")
    ap.add_argument("--progress", action="store_true", help=argparse.SUPPRESS)  # graafilisele liidesele
    ap.add_argument("--pause-on-error", action="store_true",
                    help="vea korral oota lõpus Enterit (Windowsi otsetee, et aken kohe ei sulguks)")
    args = ap.parse_args(argv)
    if not args.files and args.choose:
        args.files = osutil.choose_files()
        if not args.files:
            return 0
    if not args.files:
        ap.error("anna vähemalt üks fail või kaust")

    cfg = load()
    if args.provider:
        set_provider(cfg, args.provider)
    if args.screen_recording:
        cfg.vision.keyframes_only = False
        cfg.vision.scene_threshold = SCREEN_SCENE_THRESHOLD
    if args.scene_threshold is not None:
        cfg.vision.scene_threshold = args.scene_threshold
    emit = None
    if args.progress:
        # masinloetavad read graafilisele liidesele: „@sündmus väärtused“
        sys.stdout.reconfigure(line_buffering=True)

        def emit(*parts):
            print("@" + " ".join(str(x) for x in parts), flush=True)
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
    for i, f in enumerate(files, 1):
        if emit:
            emit("file", i, len(files), f.name)
        try:
            out = process(cfg, f, lang=args.lang, out_dir=args.out, formats=formats,
                          do_summary=not args.no_summary, force=args.force, use_vision=args.vision,
                          progress=(lambda stage, pct=None: emit("progress", stage, "" if pct is None else pct))
                          if emit else None)
            if emit:
                for p in out:
                    emit("output", p)
            if args.notify:
                notify("videotrans", f"Valmis: {f.name}")
            if args.reveal and out:
                osutil.reveal(out[-1])
        except Exception as e:  # noqa: BLE001
            errors += 1
            print(f"  ✗ {type(e).__name__}: {e}")
            if emit:
                emit("failed", f"{f.name}: {e}".replace("\n", " ")[:500])
            if args.notify:
                notify("videotrans – viga", f"{f.name}: {e}")
    if len(files) > 1:
        print(f"Kokku: {len(files) - errors}/{len(files)} faili valmis")
    return _finish(1 if errors or not files else 0, args.pause_on_error)


if __name__ == "__main__":
    sys.exit(main())
