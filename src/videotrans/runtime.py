"""Graafilise rakenduse keskkond: kaasapandud programmid (ffmpeg, whisper.cpp), Claude Code'i leidmine ja
sisselogimise kontroll, terminali avamine ning Windowsis NVIDIA (CUDA) whisper.cpp allalaadimine.

Finderist või Start-menüüst käivitatud rakendus ei näe terminali PATH-i, seega lisatakse siin tuntud
paigalduskohad ise.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import osutil

FROZEN = bool(getattr(sys, "frozen", False))
EXE = ".exe" if osutil.IS_WIN else ""


def bundled_bin() -> Path | None:
    """Rakendusega kaasa pandud ffmpeg/ffprobe/whisper-cli kaust (PyInstalleri pakett)."""
    if not FROZEN:
        return None
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    for cand in (base / "bin", Path(sys.executable).parent / "bin",
                 Path(sys.executable).parent.parent / "Resources" / "bin"):
        if (cand / f"whisper-cli{EXE}").exists():
            return cand
    return None


def cuda_whisper_dir() -> Path:
    """Windows: NVIDIA (CUDA) whisper.cpp, sama koht mis install.ps1-l."""
    return osutil.data_dir() / "whisper"


def _claude_dirs() -> list[Path]:
    """Claude Code'i ja Codexi (ChatGPT) tavalised paigalduskohad."""
    home = Path.home()
    dirs = [home / ".local" / "bin", home / ".claude" / "local",
            home / ".codex" / "packages" / "standalone" / "current" / "bin"]
    if osutil.IS_WIN:
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        dirs += [Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "npm",
                 local / "Programs" / "OpenAI" / "Codex" / "bin"]
    else:
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), home / ".npm-global" / "bin"]
    return dirs


def prepare_env() -> None:
    """PATH: (CUDA whisper) → kaasapandud programmid → olemasolev PATH → Claude Code'i tavalised kohad."""
    front: list[str] = []
    if osutil.IS_WIN and (cuda_whisper_dir() / "whisper-cli.exe").exists():
        front.append(str(cuda_whisper_dir()))
    b = bundled_bin()
    if b:
        front.append(str(b))
    current = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    back = [str(d) for d in _claude_dirs() if d.is_dir() and str(d) not in current]
    os.environ["PATH"] = os.pathsep.join(front + [p for p in current if p not in front] + back)
    if not osutil.IS_WIN and not os.environ.get("USER"):
        # ilma selleta ei leia `claude` macOS-i võtmehoidjast sisselogimist
        import getpass
        os.environ["USER"] = os.environ["LOGNAME"] = getpass.getuser()


def cli_command() -> list[str]:
    """Käsureatööriista käivitamise käsk (graafiline liides käivitab töö eraldi protsessina)."""
    if FROZEN:
        return [str(Path(sys.executable).with_name(f"videotrans-cli{EXE}"))]
    return [sys.executable, "-m", "videotrans.cli"]


# --- Claude Code ----------------------------------------------------------------------------------

CLAUDE_DOCS = "https://code.claude.com/docs/en/setup"


def claude_status() -> tuple[str, str]:
    """→ ("missing" | "logged_out" | "ok" | "unknown", selgitus)."""
    exe = osutil.which("claude")
    if not exe:
        return "missing", "Claude Code pole paigaldatud"
    try:
        r = osutil.run([exe, "auth", "status", "--json"], capture_output=True, text=True, timeout=30)
    except Exception as e:  # noqa: BLE001
        return "unknown", f"Claude Code leitud, kuid kontroll ebaõnnestus ({e})"
    try:
        data = json.loads(r.stdout or "{}")
    except ValueError:
        data = None
    if isinstance(data, dict) and "loggedIn" in data:
        if not data["loggedIn"]:
            return "logged_out", "Claude Code on paigaldatud, aga sisse logimata"
        plan = data.get("subscriptionType") or data.get("authMethod") or ""
        return "ok", "Claude Code valmis" + (f" ({plan})" if plan else "")
    return "unknown", "Claude Code leitud (sisselogimist ei saanud kontrollida – vana versioon?)"


LOGIN_KINDS = [  # (võti, nimi, lisalipp `claude auth login` jaoks)
    ("claudeai", "Claude'i tellimus (Pro, Max)", []),
    ("sso", "Claude Team või Enterprise (ettevõtte SSO)", ["--sso"]),
    ("console", "Anthropic Console (API arveldus)", ["--console"]),
]


def claude_install_command() -> list[str]:
    """Claude Code'i ametlik paigaldaja (kasutaja kausta, administraatori õigusi pole vaja)."""
    if osutil.IS_WIN:
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                "irm https://claude.ai/install.ps1 | iex"]
    return ["/bin/bash", "-c", "curl -fsSL https://claude.ai/install.sh | bash"]


def claude_login_command(kind: str = "claudeai") -> list[str]:
    """`claude auth login` töötab ka ilma terminalita: avab brauseri, prindib lingi ja ootab (või koodi stdin-ist)."""
    flags = next((f for k, _, f in LOGIN_KINDS if k == kind), [])
    return [osutil.which("claude") or "claude", "auth", "login", *flags]


def claude_logout_command() -> list[str]:
    return [osutil.which("claude") or "claude", "auth", "logout"]


def git_missing_on_windows() -> bool:
    """Claude Code vajab Windowsis Git for Windowsit (Git Bash)."""
    if not osutil.IS_WIN or shutil.which("git"):
        return False
    pf = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")]
    return not any((Path(d) / sub / "bin" / "bash.exe").exists() for d in pf if d
                   for sub in ("Git", "Programs/Git"))


GIT_DOWNLOAD = "https://git-scm.com/download/win"


# --- ChatGPT (OpenAI Codex CLI) ------------------------------------------------------------------

CODEX_DOCS = "https://developers.openai.com/codex/cli"


def codex_status() -> tuple[str, str]:
    """→ ("missing" | "logged_out" | "ok" | "unknown", selgitus). `codex login status` → „Logged in using …“."""
    exe = osutil.which("codex")
    if not exe:
        return "missing", "Codex (ChatGPT) pole paigaldatud"
    try:
        r = osutil.run([exe, "login", "status"], capture_output=True, text=True, timeout=30)
    except Exception as e:  # noqa: BLE001
        return "unknown", f"Codex leitud, kuid kontroll ebaõnnestus ({e})"
    out = ((r.stdout or "") + (r.stderr or "")).lower()
    if r.returncode == 0 and "logged in" in out and "not logged in" not in out:
        how = " (ChatGPT konto)" if "chatgpt" in out else " (API võti)" if "api key" in out else ""
        return "ok", "ChatGPT valmis" + how
    if "not logged in" in out or r.returncode != 0:
        return "logged_out", "Codex on paigaldatud, aga sisse logimata"
    return "unknown", "Codex leitud (sisselogimist ei saanud kontrollida)"


def codex_install_command() -> list[str]:
    """Codexi ametlik paigaldaja (kasutaja kausta, administraatori õigusi ega Node.js-i pole vaja)."""
    if osutil.IS_WIN:
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                "irm https://chatgpt.com/codex/install.ps1 | iex"]
    return ["/bin/bash", "-c", "curl -fsSL https://chatgpt.com/codex/install.sh | sh"]


# --- pakkujad (kokkuvõte ja video-analüüs) ---------------------------------------------------------

PROVIDERS = {"claude": "Claude", "chatgpt": "ChatGPT"}

PROVIDER_LOGIN_KINDS = {
    "claude": LOGIN_KINDS,
    "chatgpt": [("chatgpt", "ChatGPT konto (Plus, Pro, Business, Edu, Enterprise)", []),
                ("device", "ChatGPT konto, seadmekoodiga (kui brauseri tagasisuunamine ei tööta)",
                 ["--device-auth"])],
}


def provider_status(provider: str) -> tuple[str, str]:
    return codex_status() if provider == "chatgpt" else claude_status()


def provider_install_command(provider: str) -> list[str]:
    return codex_install_command() if provider == "chatgpt" else claude_install_command()


def provider_login_command(provider: str, kind: str) -> list[str]:
    if provider == "chatgpt":
        flags = next((f for k, _, f in PROVIDER_LOGIN_KINDS["chatgpt"] if k == kind), [])
        return [osutil.which("codex") or "codex", "login", *flags]
    return claude_login_command(kind)


def provider_logout_command(provider: str) -> list[str]:
    if provider == "chatgpt":
        return [osutil.which("codex") or "codex", "logout"]
    return claude_logout_command()


def provider_docs(provider: str) -> str:
    return CODEX_DOCS if provider == "chatgpt" else CLAUDE_DOCS


# --- Windows: NVIDIA ------------------------------------------------------------------------------

def has_nvidia() -> bool:
    if not osutil.IS_WIN:
        return False
    try:
        r = osutil.run(["powershell", "-NoProfile", "-Command",
                        "(Get-CimInstance Win32_VideoController).Name -join ';'"],
                       capture_output=True, text=True, timeout=30)
        return "nvidia" in (r.stdout or "").lower()
    except Exception:  # noqa: BLE001
        return False


def cuda_installed() -> bool:
    return (cuda_whisper_dir() / "whisper-cli.exe").exists()


# Nimekuju on muutunud (whisper-cublas-12.4.0-bin-x64.zip → whisper-bin-win-cuda-12.4.0-x64.zip) ja
# binaarid on ainult osades väljalasetes (bNNNN), mitte vX.Y.Z siltidel – seega otsime viimastest.
_CUDA_ASSET = re.compile(r"^whisper-(cublas-12[\d.]*-bin|bin-win-cuda-12[\d.]*)-x64\.zip$")


def cuda_asset() -> tuple[str, int]:
    """Uusima whisper.cpp väljalaske CUDA 12 arhiiv → (url, suurus baitides)."""
    import urllib.request

    from .models import _ssl_context
    req = urllib.request.Request("https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=20",
                                 headers={"User-Agent": "videotrans"})
    with urllib.request.urlopen(req, context=_ssl_context(), timeout=30) as r:
        releases = json.load(r)
    for rel in releases:
        for a in rel.get("assets", []):
            if _CUDA_ASSET.match(a.get("name", "")):
                return a["browser_download_url"], int(a.get("size") or 0)
    raise RuntimeError("whisper.cpp väljalasetes pole CUDA 12 versiooni")


def install_cuda_whisper(progress=None, cancelled=lambda: False) -> None:
    from .models import download
    url, _ = cuda_asset()
    tmp = Path(tempfile.gettempdir()) / "videotrans-whisper-cuda.zip"
    download(url, tmp, progress=progress, cancelled=cancelled)
    dest = cuda_whisper_dir()
    staging = dest.with_name("whisper.new")
    shutil.rmtree(staging, ignore_errors=True)
    with zipfile.ZipFile(tmp) as z:
        z.extractall(staging)
    cli = next(staging.rglob("whisper-cli.exe"), None)
    if not cli:
        raise RuntimeError("whisper-cli.exe puudub CUDA arhiivis")
    shutil.rmtree(dest, ignore_errors=True)
    shutil.move(str(cli.parent), str(dest))
    shutil.rmtree(staging, ignore_errors=True)
    tmp.unlink(missing_ok=True)
    prepare_env()
