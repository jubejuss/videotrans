"""Seadistus: ~/.config/videotrans/config.toml (kõik väljad valikulised, vaikeväärtused allpool)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("VIDEOTRANS_CONFIG", "~/.config/videotrans/config.toml")).expanduser()

CONFIG_TEMPLATE = """# videotrans – seadistus. Kõik väljad on valikulised; kommenteeritud read näitavad vaikeväärtust.

[asr]
# whisper_bin = "whisper-cli"
# Eesti keel: TalTechi peenhäälestatud mudel (parim eesti keelele)
# model_et = "~/tools/whisper-models/taltech-et-verbatim-ggml.bin"
# Muud keeled + keele tuvastus: üldine Whisper large-v3-turbo (q5_0 ~550 MB)
# model_multi = "~/tools/whisper-models/ggml-large-v3-turbo-q5_0.bin"
# vad_model = "~/tools/whisper-models/ggml-silero-v6.2.0.bin"
# threads = 6
# max_context = 64          # väiksem = vähem kordustsükleid pikkades salvestustes

[output]
# formats = ["srt", "vtt", "md", "txt"]
# dir = ""                  # tühi = video kõrvale
# max_line = 42             # subtiitri rea pikkus
# max_duration = 7.0        # subtiitri max kestus (s)

[summary]
# enabled = true
# command = ["claude", "-p", "--output-format", "text"]
# timeout_s = 600
"""


@dataclass
class AsrConfig:
    whisper_bin: str = "whisper-cli"
    ffmpeg_bin: str = "ffmpeg"
    model_et: str = "~/tools/whisper-models/taltech-et-verbatim-ggml.bin"
    model_multi: str = "~/tools/whisper-models/ggml-large-v3-turbo-q5_0.bin"
    vad_model: str = "~/tools/whisper-models/ggml-silero-v6.2.0.bin"
    threads: int = 6
    max_context: int = 64
    timeout_hours: float = 6.0


@dataclass
class OutputConfig:
    formats: list[str] = field(default_factory=lambda: ["srt", "vtt", "md", "txt"])
    dir: str = ""
    max_line: int = 42
    max_duration: float = 7.0


@dataclass
class SummaryConfig:
    enabled: bool = True
    command: list[str] = field(default_factory=lambda: ["claude", "-p", "--output-format", "text"])
    timeout_s: int = 600


@dataclass
class Config:
    asr: AsrConfig = field(default_factory=AsrConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    summary: SummaryConfig = field(default_factory=SummaryConfig)
    cache_dir: Path = field(default_factory=lambda: Path("~/Library/Caches/videotrans").expanduser())


def _fill(dc, data: dict):
    names = {f.name for f in fields(dc)}
    for k, v in (data or {}).items():
        if k in names:
            setattr(dc, k, v)
    return dc


def load(path: Path | None = None) -> Config:
    path = path or CONFIG_PATH
    cfg = Config()
    if path.exists():
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        _fill(cfg.asr, data.get("asr", {}))
        _fill(cfg.output, data.get("output", {}))
        _fill(cfg.summary, data.get("summary", {}))
        if data.get("cache_dir"):
            cfg.cache_dir = Path(data["cache_dir"]).expanduser()
    return cfg
