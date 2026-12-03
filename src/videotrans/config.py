"""Seadistus: ~/.config/videotrans/config.toml (kõik väljad valikulised, vaikeväärtused allpool).

Windowsis sama tee kasutaja kodukaustas: %USERPROFILE%\\.config\\videotrans\\config.toml.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

from . import llm
from .osutil import default_cache_dir

CONFIG_PATH = Path(os.environ.get("VIDEOTRANS_CONFIG", "~/.config/videotrans/config.toml")).expanduser()

CONFIG_TEMPLATE = """# videotrans – seadistus. Kõik väljad on valikulised; kommenteeritud read näitavad vaikeväärtust.

# Kokkuvõtte ja video-analüüsi keelemudel: "claude" (Claude Code) või "chatgpt" (OpenAI Codex CLI,
# sisselogimine ChatGPT kontoga). Ühekordselt: videotrans --provider chatgpt video.mp4
# provider = "claude"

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
# provider = ""             # tühi = ülemine `provider`
# command = []              # tühi = pakkuja vaikekäsk; nt ["claude", "-p", "--output-format", "text"]
# timeout_s = 600

[vision]
# Video-analüüs: Claude vaatab videost võetud kaadreid ja parandab transkriptsioonis valesti kuuldud
# nimed, terminid ja numbrid, mis on ekraanil (nt slaididel) kirjas. Kasutab sama pakkujat (Claude või ChatGPT).
# Sisse ka ühekordselt: videotrans --vision video.mp4
# enabled = false
# provider = ""             # tühi = ülemine `provider`
# command = []              # tühi = pakkuja vaikekäsk
# interval_s = 30.0         # vähemalt üks kaader iga N sekundi järel
# scene_threshold = 0.3     # stseenivahetuse tundlikkus (väiksem = rohkem kaadreid)
# keyframes_only = true     # false = vaata kõiki kaadreid (aeglasem; ekraanisalvestustes vajalik)
# max_frames = 40           # kaadrite ülempiir ühe video kohta
# ui_moments = true         # lisakaadrid hetkedel, kui kõneleja osutab ekraanile („vajutad siia“)
# max_ui_frames = 30        # osutamishetkede kaadrite ülempiir
# width = 768               # kaadri laius pikslites
# timeout_s = 900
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
    provider: str = ""  # tühi = Config.provider
    command: list[str] = field(default_factory=list)  # tühi = pakkuja vaikekäsk (llm.py)
    timeout_s: int = 600


@dataclass
class VisionConfig:
    enabled: bool = False
    provider: str = ""  # tühi = Config.provider
    command: list[str] = field(default_factory=list)  # tühi = pakkuja vaikekäsk (llm.py)
    interval_s: float = 30.0
    scene_threshold: float = 0.3
    min_gap_s: float = 2.0
    keyframes_only: bool = True
    max_frames: int = 40
    ui_moments: bool = True
    max_ui_frames: int = 30
    width: int = 768
    timeout_s: int = 900


@dataclass
class Config:
    provider: str = "claude"
    asr: AsrConfig = field(default_factory=AsrConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    summary: SummaryConfig = field(default_factory=SummaryConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    cache_dir: Path = field(default_factory=default_cache_dir)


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
        _fill(cfg.vision, data.get("vision", {}))
        if data.get("cache_dir"):
            cfg.cache_dir = Path(data["cache_dir"]).expanduser()
        if data.get("provider"):
            cfg.provider = str(data["provider"])
    set_provider(cfg, None)
    return cfg


def set_provider(cfg: Config, provider: str | None) -> Config:
    """`provider` antud (nt --provider) → kehtib kõigele; None → [summary]/[vision] oma või ülemine väärtus."""
    if provider:
        cfg.provider = cfg.summary.provider = cfg.vision.provider = llm.normalize(provider)
        cfg.summary.command, cfg.vision.command = [], []
        return cfg
    cfg.provider = llm.normalize(cfg.provider)
    cfg.summary.provider = llm.normalize(cfg.summary.provider or cfg.provider)
    cfg.vision.provider = llm.normalize(cfg.vision.provider or cfg.provider)
    return cfg
