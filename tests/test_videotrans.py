import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from videotrans import asr, cli, subtitles, summary
from videotrans.config import Config

FAKE_WHISPER = r'''#!/usr/bin/env python3
import json, sys
a = sys.argv
if "-dl" in a:
    print("whisper_full_with_state: auto-detected language: en (p = 0.97)", file=sys.stderr); sys.exit(0)
lang = a[a.index("-l") + 1]
base = a[a.index("-of") + 1]
words = ("Tere tulemast. " if lang == "et" else "Welcome everyone. ") * 3 + "See on proov proov proov proov. Lõpp."
segs, t = [], 0
for w in words.split():
    segs.append({"text": " " + w, "offsets": {"from": t, "to": t + 2500}}); t += 3000
json.dump({"transcription": segs}, open(base + ".json", "w"))
'''


@pytest.fixture
def env(tmp_path):
    fw = tmp_path / "whisper-cli"
    fw.write_text(FAKE_WHISPER)
    fw.chmod(0o755)
    models = tmp_path / "m"
    models.mkdir()
    for n in ("et.bin", "multi.bin"):
        (models / n).write_text("x")
    cfg = Config()
    cfg.asr.whisper_bin = str(fw)
    cfg.asr.model_et = str(models / "et.bin")
    cfg.asr.model_multi = str(models / "multi.bin")
    cfg.asr.vad_model = ""
    cfg.cache_dir = tmp_path / "cache"
    video = tmp_path / "Minu video (1).mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=3",
                    "-f", "lavfi", "-i", "color=c=black:s=64x64:d=3", "-shortest", str(video)], check=True)
    return cfg, video


def fake_summary(prompt):
    assert "TRANSKRIPTSIOON" in prompt
    return '{"summary": "Video tervitab.", "chapters": [{"t": "0:00", "title": "Algus", "summary": "Tervitused."}, {"t": "0:12", "title": "Proov", "summary": "Proovitakse."}, {"t": "0:30", "title": "Lõpp"}]}'


def test_end_to_end_estonian(env):
    cfg, video = env
    out = cli.process(cfg, video, lang="et", summarize=fake_summary, log=lambda m: None)
    names = sorted(p.name for p in out)
    assert names == sorted(["Minu video (1).et.srt", "Minu video (1).et.vtt", "Minu video (1).txt",
                            "Minu video (1).md", "Minu video (1).peatukid.txt"])
    srt = (video.parent / "Minu video (1).et.srt").read_text()
    assert srt.count("proov") == 1  # kordustsükkel eemaldatud
    md = (video.parent / "Minu video (1).md").read_text()
    assert "## Kokkuvõte" in md and "### 0:12 Proov\n\nProovitakse." in md and "## Transkriptsioon" in md
    assert (video.parent / "Minu video (1).peatukid.txt").read_text().startswith("Video tervitab.\n\n0:00 Algus")
    assert "Language: et" in (video.parent / "Minu video (1).et.vtt").read_text()


def test_auto_language_uses_general_model(env):
    cfg, video = env
    out = cli.process(cfg, video, do_summary=False, log=lambda m: None, formats=["srt"])
    assert out[0].name == "Minu video (1).en.srt" and "Welcome" in out[0].read_text()


def test_no_multilang_model_defaults_to_estonian(env):
    cfg, video = env
    cfg.asr.model_multi = "/nonexistent.bin"
    out = cli.process(cfg, video, do_summary=False, log=lambda m: None, formats=["srt"])
    assert out[0].name.endswith(".et.srt")


def test_summary_failure_is_not_fatal(env):
    cfg, video = env
    def boom(_):
        raise RuntimeError("claude puudub")
    out = cli.process(cfg, video, lang="et", summarize=boom, log=lambda m: None)
    assert not any(p.name.endswith(".peatukid.txt") for p in out)
    assert "## Kokkuvõte" not in (video.parent / "Minu video (1).md").read_text()


def test_parse_response_rules():
    d = summary.parse_response('xx {"summary": "S", "chapters": [{"t": "0:05", "title": "A"}, {"t": "0:07", "title": "B"}, {"t": "1:00", "title": "C"}, {"t": "2:00", "title": "D"}]}', 600)
    assert d["chapters"][0] == (0, "Algus", "") and all(c[1] != "B" for c in d["chapters"])


# --- video-analüüs ------------------------------------------------------------------------------

from videotrans import vision  # noqa: E402


def slides_video(path: Path, colors=("red", "blue", "green"), seg=4):
    inputs, n = [], len(colors)
    for c in colors:
        inputs += ["-f", "lavfi", "-i", f"color=c={c}:s=160x90:d={seg}:r=10"]
    inputs += ["-f", "lavfi", "-i", f"sine=d={seg * n}"]
    filt = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *inputs, "-filter_complex", filt,
                    "-map", "[v]", "-map", f"{n}:a", "-g", "10", "-shortest", str(path)], check=True)


def test_extract_frames_scene_changes(env, tmp_path):
    cfg, _ = env
    video = tmp_path / "slaidid.mp4"
    slides_video(video)
    frames = vision.extract_frames(cfg.asr, cfg.vision, video, tmp_path / "fr")
    times = [round(t) for t, _ in frames]
    assert times == [0, 4, 8] and all(p.exists() for _, p in frames)


def test_extract_frames_audio_only(env, tmp_path):
    cfg, _ = env
    audio = tmp_path / "heli.m4a"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=2", str(audio)],
                   check=True)
    assert vision.extract_frames(cfg.asr, cfg.vision, audio, tmp_path / "fr") == []


def test_thin_limits_frames():
    fr = [(float(i), Path(f"{i}.jpg")) for i in range(0, 100, 1)]
    out = vision._thin(fr, max_frames=10, min_gap=2.0)
    assert len(out) == 10 and out[0][0] == 0


def W(text, s):
    return subtitles.Word(text, s, s + 0.5, "S1", 0)


def test_apply_corrections_keeps_punctuation_and_case():
    words = [W("Täna", 0), W("räägib", 1), W("tal", 2), W("tehh,", 3), W("ja", 4), W("tal", 200), W("tehh", 201)]
    out, applied = vision.apply_corrections(words, [{"t": 2, "wrong": "tal tehh", "right": "TalTech", "scope": "here"}])
    assert [w.text for w in out] == ["Täna", "räägib", "TalTech,", "ja", "tal", "tehh"]
    assert out[2].start == 2 and out[2].end == 3.5 and applied[0]["count"] == 1
    out, applied = vision.apply_corrections(words, [{"t": 2, "wrong": "tal tehh", "right": "TalTech", "scope": "all"}])
    assert [w.text for w in out][-1] == "TalTech" and applied[0]["count"] == 2


def test_apply_corrections_outside_window_ignored():
    words = [W("kalberg", 500)]
    out, applied = vision.apply_corrections(words, [{"t": 10, "wrong": "kalberg", "right": "Kalberg", "scope": "here"}])
    assert out[0].text == "kalberg" and applied == []


def test_vision_parse_response_filters():
    d = vision.parse_response('x {"on_screen": [{"t": "0:04", "text": "Slaid: TalTech"}], "corrections": ['
                              '{"t": "0:03", "wrong": "tal tehh", "right": "TalTech"},'
                              '{"t": "0:05", "wrong": "sama", "right": "Sama"},'
                              '{"t": "bad", "wrong": "a", "right": "b"}]}')
    assert d["on_screen"] == [{"t": 4, "text": "Slaid: TalTech"}]
    assert d["corrections"] == [{"t": 3, "wrong": "tal tehh", "right": "TalTech", "scope": "here"}]


def test_end_to_end_with_vision(env, tmp_path):
    cfg, _ = env
    video = tmp_path / "loeng.mp4"
    slides_video(video, seg=12)
    seen = {}

    def fake_vision(prompt, frames_dir):
        seen["prompt"] = prompt
        assert all((frames_dir / n).exists() for n in ("f_00001.jpg", "f_00002.jpg"))
        return ('{"on_screen": [{"t": "0:12", "text": "Slaid pealkirjaga PROOVITÖÖ"}],'
                ' "corrections": [{"t": "0:12", "wrong": "proov", "right": "proovitöö", "scope": "all"}]}')

    def fake_sum(prompt):
        seen["summary_prompt"] = prompt
        return fake_summary(prompt)

    out = cli.process(cfg, video, lang="et", summarize=fake_sum, use_vision=True, analyze=fake_vision,
                      log=lambda m: None)
    assert "KAADRID" in seen["prompt"] and "f_00001.jpg – 0:00" in seen["prompt"]
    assert "EKRAANIL NÄHTU" in seen["summary_prompt"] and "PROOVITÖÖ" in seen["summary_prompt"]
    srt = (tmp_path / "loeng.et.srt").read_text()
    assert "proovitöö" in srt
    md = (tmp_path / "loeng.md").read_text()
    assert "video-analüüs: jah" in md and "~~proov~~ → proovitöö" in md
    assert not (cfg.cache_dir / cli.job_id(video) / "frames").exists()
    # teine käivitus: vahemälust, Claude'i ei kutsuta
    cli.process(cfg, video, lang="et", summarize=fake_sum, use_vision=True,
                analyze=lambda *a: (_ for _ in ()).throw(AssertionError("vahemälu")), log=lambda m: None)


def test_vision_off_by_default_and_failure_not_fatal(env, tmp_path):
    cfg, video = env
    assert cfg.vision.enabled is False
    called = []
    cli.process(cfg, video, lang="et", do_summary=False, analyze=lambda *a: called.append(1), log=lambda m: None)
    assert called == []

    def boom(*_):
        raise RuntimeError("claude puudub")
    out = cli.process(cfg, video, lang="et", do_summary=False, use_vision=True, analyze=boom, log=lambda m: None)
    assert any(p.suffix == ".srt" for p in out)


# --- platvormi erisused (Windowsi loogika testitakse IS_WIN-i võltsides) ---------------------------

from videotrans import osutil  # noqa: E402


@pytest.fixture
def fake_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(osutil, "IS_WIN", True)
    monkeypatch.setattr(osutil, "IS_MAC", False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(osutil.subprocess, "run", fake_run)
    return tmp_path, calls


def test_windows_dirs(fake_windows):
    tmp, _ = fake_windows
    assert osutil.default_cache_dir() == tmp / "AppData" / "Local" / "videotrans" / "cache"
    assert Config().cache_dir == osutil.default_cache_dir()


def test_windows_finds_bundled_whisper(fake_windows, monkeypatch):
    tmp, _ = fake_windows
    monkeypatch.setenv("PATH", str(tmp / "empty"))
    wdir = osutil.data_dir() / "whisper"
    wdir.mkdir(parents=True)
    exe = wdir / "whisper-cli"
    exe.write_text("")
    exe.chmod(0o755)
    assert osutil.which("whisper-cli") == str(exe)
    assert osutil.resolve(["whisper-cli", "-m", "x"]) == [str(exe), "-m", "x"]
    assert osutil.resolve(["puudub", "-x"]) == ["puudub", "-x"]


def test_run_forces_utf8_and_no_window(fake_windows):
    _, calls = fake_windows
    osutil.run(["claude", "-p"], input="õäöü", capture_output=True, text=True)
    _, kw = calls[-1]
    assert kw["encoding"] == "utf-8" and kw["errors"] == "replace" and kw["creationflags"] == 0x08000000


def test_windows_reveal_and_notify(fake_windows):
    _, calls = fake_windows
    osutil.reveal(Path(r"C:\Users\x\Minu video (1).md"))
    assert calls[-1][0] == r'explorer /select,"C:\Users\x\Minu video (1).md"'
    osutil.notify("videotrans", 'Valmis: "loeng".mp4')
    cmd, kw = calls[-1]
    assert cmd[0].endswith(("powershell", "powershell.exe")) and kw["env"]["VT_TEXT"] == 'Valmis: "loeng".mp4'
    assert "loeng" not in cmd[-1]  # tekst ei lähe skripti sisse


def test_cli_without_files(monkeypatch):
    with pytest.raises(SystemExit):
        cli.main([])
    monkeypatch.setattr(osutil, "choose_files", lambda: [])
    assert cli.main(["--choose"]) == 0


def test_pause_on_error(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr("builtins.input", lambda msg="": asked.append(msg) or "")
    monkeypatch.setattr(cli, "load", lambda: Config())
    assert cli.main(["--pause-on-error", str(tmp_path / "pole.mp4")]) == 1
    assert asked
def test_deictic_moments_and_annotation():
    words = [W("Nüüd", 0), W("vajutad", 1), W("siia", 1.5), W("ja", 2), W("siit", 3), W("avaneb", 4),
             W("sealjuures", 20), W("menüü.", 30), W("Click", 40), W("here.", 40.5)]
    m = vision.deictic_moments(words, min_gap=6.0)
    assert [t for t, _ in m] == [1, 40] and "vajutad siia" in m[0][1]
    out = vision.annotate_ui(words, [{"t": 1, "quote": "vajutad siia", "target": "nupp „Salvesta“"}])
    assert out[2].text == "siia _[→ nupp „Salvesta“]_" and words[2].text == "siia"


def test_ui_moments_end_to_end(env, tmp_path):
    cfg, _ = env
    video = tmp_path / "demo.mp4"
    slides_video(video, seg=12)
    seen = {}

    def fake_vision(prompt, frames_dir):
        seen["prompt"] = prompt
        assert list(frames_dir.glob("u_*.jpg")), "osutamishetke kaader puudub"
        return ('{"on_screen": [], "corrections": [], '
                '"ui": [{"t": "0:12", "quote": "proov proov", "target": "nupp „Käivita“"}]}')

    def fake_sum(prompt):
        seen["summary"] = prompt
        return fake_summary(prompt)

    # võlts-whisper ütleb „Tere tulemast …“; lisame osutava sõna
    import videotrans.vision as v
    old = v.DEICTIC_WORDS
    v.DEICTIC_WORDS = old | {"tulemast"}
    try:
        cli.process(cfg, video, lang="et", summarize=fake_sum, use_vision=True, analyze=fake_vision,
                    log=lambda m: None)
    finally:
        v.DEICTIC_WORDS = old
    assert "OSUTAMISHETKED" in seen["prompt"] and "(osutamishetk)" in seen["prompt"]
    assert "kõneleja osutab" in seen["summary"] and "Käivita" in seen["summary"]
    md = (tmp_path / "demo.md").read_text()
    assert "_[→ nupp „Käivita“]_" in md
    assert "Käivita" not in (tmp_path / "demo.et.srt").read_text()  # subtiitritesse ei lähe


def test_language_detection_samples_whole_recording(env, tmp_path, monkeypatch):
    """Koosolek algab ingliskeelse „Yeah…“-ga, aga jutt on eesti keeles: ainult algus annaks vale keele."""
    cfg, _ = env
    wav = tmp_path / "long.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                    "-t", "200", "-c:a", "pcm_s16le", str(wav)], check=True)
    answers = iter([("en", 0.38), ("et", 0.99), ("et", 0.99), ("et", 0.98)])
    clips = []

    def fake_clip(_cfg, _model, clip):
        clips.append(clip.stat().st_size)
        return next(answers)

    monkeypatch.setattr(asr, "_detect_clip", fake_clip)
    assert asr.detect_language(cfg.asr, wav, log=lambda m: None) == "et"
    assert len(clips) == 4 and all(abs(s - 30 * 32000) < 32000 for s in clips)  # neli 30 s lõiku
    assert not (tmp_path / "lang-probe.wav").exists()


def test_summary_prompt_follows_transcript_language():
    seen = {}

    def run(prompt):
        seen["p"] = prompt
        return '{"summary": "x", "chapters": []}'

    words = [subtitles.Word("Tere.", 0.0, 1.0, "", 0)]
    summary.generate(summary.SummaryConfig(), words, "t", "en", run=run)
    assert "SAMAS KEELES" in seen["p"] and "inglise keeles" in seen["p"]


def test_progress_events_for_gui(env, monkeypatch, capsys):
    cfg, video = env
    fw = Path(cfg.asr.whisper_bin)
    fw.write_text(FAKE_WHISPER.replace("lang = a[", 'print("whisper_print_progress_callback: progress =  50%", file=sys.stderr)\nlang = a['))
    monkeypatch.setattr(cli, "load", lambda: cfg)
    code = cli.main(["--progress", "-l", "et", "--no-summary", "--screen-recording", str(video)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0
    assert "@file 1 1 Minu video (1).mp4" in out
    assert "@progress asr 50" in out
    assert any(l.startswith("@output ") and l.endswith(".et.srt") for l in out)
    assert cfg.vision.keyframes_only is False and cfg.vision.scene_threshold == cli.SCREEN_SCENE_THRESHOLD


def test_model_download_resumes(tmp_path, monkeypatch):
    from videotrans import models
    data = b"0123456789" * 1000

    class Resp:
        def __init__(self, req):
            rng = req.get_header("Range")
            self.start = int(rng.split("=")[1].rstrip("-")) if rng else 0
            self.status = 206 if rng else 200
            self.headers = {"Content-Length": str(len(data) - self.start)}
            self.pos = self.start

        def read(self, n):
            chunk = data[self.pos:self.pos + n]
            self.pos += len(chunk)
            return chunk

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr(models.urllib.request, "urlopen", lambda req, **kw: Resp(req))
    dest = tmp_path / "m.bin"
    (tmp_path / "m.bin.part").write_bytes(data[:4000])
    seen = []
    models.download("https://example.invalid/m.bin", dest, progress=lambda g, t: seen.append((g, t)), chunk=1000)
    assert dest.read_bytes() == data
    assert seen[-1] == (len(data), len(data))


def test_claude_status(tmp_path, monkeypatch):
    from videotrans import runtime
    fake = tmp_path / "claude"
    fake.write_text(f'#!{sys.executable}\nimport sys, json, os\n'
                    'print(json.dumps({"loggedIn": os.path.exists(sys.argv[0] + ".ok"), "subscriptionType": "pro"}))\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert runtime.claude_status()[0] == "logged_out"
    (tmp_path / "claude.ok").write_text("")
    assert runtime.claude_status() == ("ok", "Claude Code valmis (pro)")
    assert runtime.claude_login_command("console")[1:] == ["auth", "login", "--console"]
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    assert runtime.claude_status()[0] == "missing"


def test_codex_status(tmp_path, monkeypatch):
    from videotrans import runtime
    fake = tmp_path / "codex"
    fake.write_text(f'#!{sys.executable}\nimport sys, os\n'
                    'ok = os.path.exists(sys.argv[0] + ".ok")\n'
                    'print("Logged in using ChatGPT" if ok else "Not logged in", file=sys.stderr)\n'
                    'sys.exit(0 if ok else 1)\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert runtime.provider_status("chatgpt")[0] == "logged_out"
    (tmp_path / "codex.ok").write_text("")
    assert runtime.provider_status("chatgpt") == ("ok", "ChatGPT valmis (ChatGPT konto)")
    assert runtime.provider_login_command("chatgpt", "device")[1:] == ["login", "--device-auth"]
    assert runtime.provider_logout_command("chatgpt")[1:] == ["logout"]
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    assert runtime.provider_status("chatgpt")[0] == "missing"


def test_provider_config(tmp_path):
    from videotrans import config, llm
    p = tmp_path / "c.toml"
    p.write_text('provider = "openai"\n[vision]\nprovider = "claude"\n', encoding="utf-8")
    cfg = config.load(p)
    assert (cfg.provider, cfg.summary.provider, cfg.vision.provider) == ("chatgpt", "chatgpt", "claude")
    assert llm.summary_command(cfg.summary.provider, cfg.summary.command)[:2] == ["codex", "exec"]
    config.set_provider(cfg, "claude")
    assert cfg.summary.provider == cfg.vision.provider == "claude"
    assert config.load(tmp_path / "none.toml").summary.provider == "claude"
    with pytest.raises(ValueError):
        config.set_provider(cfg, "gemini")


def test_vision_command_per_provider(tmp_path):
    from videotrans import llm
    imgs = [tmp_path / "f_0001.jpg", tmp_path / "u_0001.jpg"]
    c = llm.vision_command("claude", [], tmp_path, imgs)
    assert c[0] == "claude" and c[-2:] == ["--add-dir", str(tmp_path)] and "Read" in c
    c = llm.vision_command("chatgpt", [], tmp_path, imgs)
    assert c[:2] == ["codex", "exec"] and "-s" in c and c[c.index("-s") + 1] == "read-only"
    assert c[-2:] == [f"--image={imgs[0]}", f"--image={imgs[1]}"]
    assert "-" not in c  # viip tuleb stdin-ist, mitte positsioonilise argumendina


def test_summary_with_fake_codex(env, tmp_path, monkeypatch):
    cfg, video = env
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "codex"
    reply = fake_summary("TRANSKRIPTSIOON")
    fake.write_text(f'#!{sys.executable}\nimport sys\n'
                    'assert sys.argv[1] == "exec" and "--ephemeral" in sys.argv\n'
                    'assert "TRANSKRIPTSIOON" in sys.stdin.read()\n'
                    'print("codex progress", file=sys.stderr)\n'
                    f'print({reply!r})\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    from videotrans.config import set_provider
    set_provider(cfg, "chatgpt")
    out = cli.process(cfg, video, lang="et", out_dir=tmp_path / "o")
    md = next(p for p in out if p.suffix == ".md").read_text(encoding="utf-8")
    assert "Video tervitab." in md
