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
    return '{"summary": "Video tervitab.", "chapters": [{"t": "0:00", "title": "Algus"}, {"t": "0:12", "title": "Proov"}, {"t": "0:30", "title": "Lõpp"}]}'


def test_end_to_end_estonian(env):
    cfg, video = env
    out = cli.process(cfg, video, lang="et", summarize=fake_summary, log=lambda m: None)
    names = sorted(p.name for p in out)
    assert names == sorted(["Minu video (1).et.srt", "Minu video (1).et.vtt", "Minu video (1).txt",
                            "Minu video (1).md", "Minu video (1).peatukid.txt"])
    srt = (video.parent / "Minu video (1).et.srt").read_text()
    assert srt.count("proov") == 1  # kordustsükkel eemaldatud
    md = (video.parent / "Minu video (1).md").read_text()
    assert "## Kokkuvõte" in md and "**0:12** Proov" in md and "## Transkriptsioon" in md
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
    assert d["chapters"][0] == (0, "Algus") and (7, "B") not in d["chapters"]
