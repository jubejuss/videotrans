"""Platvormi erisused (macOS, Windows, Linux) ühes kohas: kaustad, programmide leidmine, alamprotsessid,
teavitus ja failide näitamine failihalduris."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"


# --- kaustad --------------------------------------------------------------------------------------

def data_dir() -> Path:
    """Paigalduse kaust (venv, Windowsis ka whisper.cpp)."""
    if IS_WIN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "videotrans"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "videotrans"


def default_cache_dir() -> Path:
    if IS_WIN:
        return data_dir() / "cache"
    if IS_MAC:
        return Path.home() / "Library" / "Caches" / "videotrans"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "videotrans"


# --- programmid -----------------------------------------------------------------------------------

def which(name: str) -> str | None:
    """Nagu shutil.which, aga Windowsis vaatab ka install.ps1 paigaldatud whisper.cpp kausta.

    shutil.which arvestab Windowsis PATHEXT-iga, nii et leiab ka `claude.cmd` (npm) ja `whisper-cli.exe`.
    """
    found = shutil.which(name)
    if found or not IS_WIN:
        return found
    local = data_dir() / "whisper" / name
    return shutil.which(name, path=str(local.parent)) if local.parent.is_dir() else None


def resolve(cmd: list[str]) -> list[str]:
    """Asenda käsu nimi täisteega. Windowsis vajalik: CreateProcess ei leia `.cmd`/`.bat` faile ise."""
    if not cmd:
        return cmd
    found = which(cmd[0])
    return [found, *cmd[1:]] if found else list(cmd)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """subprocess.run: programm otsitakse PATH-ist (ka .cmd), tekst alati UTF-8 (Windowsi vaikimisi
    kodeering cp1252 rikuks täpitähed ja Claude'i vastused), Windowsis ilma lisakonsoolita."""
    if kw.get("text"):
        kw.setdefault("encoding", "utf-8")
        kw.setdefault("errors", "replace")
    if IS_WIN:
        kw.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    return subprocess.run(resolve(cmd), **kw)


def popen(cmd: list[str], **kw) -> subprocess.Popen:
    """Nagu `run`, aga ei oota lõppu (väljundi lugemiseks jooksvalt, nt edenemine)."""
    if kw.get("text"):
        kw.setdefault("encoding", "utf-8")
        kw.setdefault("errors", "replace")
    if IS_WIN:
        kw.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    return subprocess.Popen(resolve(cmd), **kw)


def sibling_tool(tool: str, name: str) -> str:
    """Sama kausta teine programm, nt ffmpeg → ffprobe (sh .exe-laiend Windowsis)."""
    found = which(tool)
    if not found:
        return name
    p = Path(found)
    return str(p.with_name(name + p.suffix))


def install_hint(tool: str) -> str:
    hints = {
        "ffmpeg": ("winget install -e --id Gyan.FFmpeg", "brew install ffmpeg", "apt install ffmpeg"),
        "whisper": ("install.ps1 laadib alla (whisper.cpp väljalase GitHubist)", "brew install whisper-cpp",
                    "ehita whisper.cpp: https://github.com/ggml-org/whisper.cpp"),
        "claude": ("irm https://claude.ai/install.ps1 | iex", "curl -fsSL https://claude.ai/install.sh | bash",
                   "curl -fsSL https://claude.ai/install.sh | bash"),
        "codex": ("irm https://chatgpt.com/codex/install.ps1 | iex",
                  "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
                  "curl -fsSL https://chatgpt.com/codex/install.sh | sh"),
        "install": (r".\install.ps1", "./install.sh", "./install.sh"),
    }
    if tool not in hints:
        return f"{tool}: paigalda see või muuda seadetes käsku"
    win, mac, other = hints[tool]
    return win if IS_WIN else mac if IS_MAC else other


# --- teavitus ja failihaldur -------------------------------------------------------------------------

_WIN_TOAST = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$t = $xml.GetElementsByTagName('text')
$t.Item(0).AppendChild($xml.CreateTextNode($env:VT_TITLE)) | Out-Null
$t.Item(1).AppendChild($xml.CreateTextNode($env:VT_TEXT)) | Out-Null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""


def notify(title: str, text: str) -> None:
    """Süsteemi teavitus; vaikselt ei midagi, kui ei õnnestu."""
    text = text[:200]
    try:
        if IS_MAC:
            t, ti = text.replace('"', "'"), title.replace('"', "'")
            subprocess.run(["osascript", "-e", f'display notification "{t}" with title "{ti}"'],
                           capture_output=True, timeout=10)
        elif IS_WIN:
            # tekst keskkonnamuutujates, et jutumärgid vms ei saaks skripti muuta
            env = dict(os.environ, VT_TITLE=title, VT_TEXT=text)
            run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _WIN_TOAST],
                env=env, capture_output=True, timeout=20)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", title, text], capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def reveal(path: Path) -> None:
    """Näita faili Finderis / Exploreris (fail valitud)."""
    try:
        if IS_MAC:
            subprocess.run(["open", "-R", str(path)], timeout=10)
        elif IS_WIN:
            # explorer tahab kuju /select,"C:\tee\fail"; loendina antuna paneks Python jutumärgid valesse kohta
            subprocess.run(f'explorer /select,"{path}"', timeout=10)
        elif shutil.which("xdg-open"):
            subprocess.run(["xdg-open", str(path.parent)], timeout=10)
    except Exception:  # noqa: BLE001
        pass


def choose_files() -> list[Path]:
    """Failivalija (topeltklõps Videotrans otseteel ilma failideta)."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return []
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    names = filedialog.askopenfilenames(
        title="Vali video(d), mida transkribeerida",
        filetypes=[("Video ja heli", "*.mp4 *.mov *.m4v *.mkv *.webm *.avi *.mp3 *.m4a *.wav *.aac *.flac *.ogg"),
                   ("Kõik failid", "*.*")])
    root.destroy()
    return [Path(n) for n in names]


def console_utf8() -> None:
    """Windows: kui väljund suunatakse faili, oleks vaikimisi cp1252 → ✓ ja → tekitaksid vea."""
    if not IS_WIN:
        return
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream and not stream.isatty():
                stream.reconfigure(encoding="utf-8", errors="replace")
            elif stream:
                stream.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001
            pass
