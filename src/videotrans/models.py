"""Whisperi mudelite allalaadimine (graafiline liides esimesel käivitusel; samad failid ja kohad kui install.sh-l)."""
from __future__ import annotations

import os
import ssl
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import Config


@dataclass
class Model:
    key: str
    title: str
    url: str
    size_mb: int
    required: bool

    def path(self, cfg: Config) -> Path:
        attr = {"et": "model_et", "multi": "model_multi", "vad": "vad_model"}[self.key]
        return Path(getattr(cfg.asr, attr)).expanduser()

    def present(self, cfg: Config) -> bool:
        p = self.path(cfg)
        return p.exists() and p.stat().st_size > 0


MODELS = [
    Model("et", "Eesti keele mudel (TalTech)",
          "https://huggingface.co/TalTechNLP/whisper-large-v3-turbo-et-verbatim-2604/resolve/main/ggml/ggml-model.bin",
          1600, True),
    Model("vad", "Vaikuse tuvastus (Silero VAD)",
          "https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin", 1, True),
    Model("multi", "Muud keeled ja automaatne keeletuvastus (Whisper large-v3-turbo)",
          "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin", 550, False),
]


def missing(cfg: Config, include_optional: bool = True) -> list[Model]:
    return [m for m in MODELS if (m.required or include_optional) and not m.present(cfg)]


class Cancelled(Exception):
    pass


def _ssl_context() -> ssl.SSLContext:
    """Pakendatud rakenduses pole süsteemi sertifikaate alati näha; certifi on kindlam."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def download(url: str, dest: Path, progress=None, cancelled=lambda: False, chunk: int = 1 << 20) -> None:
    """Laadi `url` → `dest`. Katkenud allalaadimine jätkub `.part`-failist. `progress(saadud, kokku)`."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={"User-Agent": "videotrans"})
    if have:
        req.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(req, context=_ssl_context(), timeout=60) as r:
        if have and r.status != 206:  # server ei toeta jätkamist
            have = 0
        total = int(r.headers.get("Content-Length") or 0) + have
        with open(part, "ab" if have else "wb") as f:
            got = have
            while True:
                if cancelled():
                    raise Cancelled()
                buf = r.read(chunk)
                if not buf:
                    break
                f.write(buf)
                got += len(buf)
                if progress:
                    progress(got, total)
    if total and part.stat().st_size < total:
        raise OSError(f"allalaadimine jäi pooleli ({part.stat().st_size} / {total} baiti)")
    os.replace(part, dest)
