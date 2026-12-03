# PyInstaller: Videotrans (graafiline rakendus) + videotrans-cli (töö ise) ühes kaustas.
#   pyinstaller --noconfirm packaging/videotrans.spec
# Enne: packaging/fetch_tools_mac.sh või packaging\fetch_tools_win.ps1 (ffmpeg, ffprobe, whisper-cli → packaging/bin)
import sys
import tomllib
from pathlib import Path

ROOT = Path(SPECPATH).parent
BIN = ROOT / "packaging" / "bin"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
IS_MAC = sys.platform == "darwin"

tools = [p for p in BIN.iterdir() if p.is_file() and not p.name.startswith(".")]
if not any(p.stem == "whisper-cli" for p in tools):
    raise SystemExit("packaging/bin/whisper-cli puudub – käivita enne fetch_tools skript")
binaries = [(str(p), "bin") for p in tools if not p.name.startswith("LICENSE")]
datas = [(str(p), "bin") for p in tools if p.name.startswith("LICENSE")]
excludes = ["tkinter", "unittest", "pydoc", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
            "PySide6.QtWebEngineCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.Qt3DCore"]

gui = Analysis([str(ROOT / "packaging" / "gui_entry.py")], pathex=[str(ROOT / "src")],
               binaries=binaries, datas=datas, hiddenimports=["certifi"], excludes=excludes)
cli = Analysis([str(ROOT / "packaging" / "cli_entry.py")], pathex=[str(ROOT / "src")],
               hiddenimports=["certifi"], excludes=excludes + ["PySide6"])

gui_exe = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="Videotrans",
              console=False, upx=False, target_arch="arm64" if IS_MAC else None)
cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="videotrans-cli",
              console=True, upx=False, target_arch="arm64" if IS_MAC else None)

coll = COLLECT(gui_exe, gui.binaries, gui.datas, cli_exe, cli.binaries, cli.datas,
               name="Videotrans", upx=False)

if IS_MAC:
    video_types = ["public.movie", "public.audio", "public.mpeg-4", "com.apple.quicktime-movie"]
    app = BUNDLE(coll, name="Videotrans.app", bundle_identifier="ee.videotrans.app", version=VERSION,
                 info_plist={
                     "CFBundleDisplayName": "Videotrans",
                     # PyInstaller võtab selle viimase EXE (konsooliga videotrans-cli) järgi → aken ei ilmuks
                     "LSBackgroundOnly": False,
                     "CFBundleShortVersionString": VERSION,
                     "LSMinimumSystemVersion": "13.0",
                     "NSHighResolutionCapable": True,
                     "CFBundleDocumentTypes": [{"CFBundleTypeName": "Video või heli", "CFBundleTypeRole": "Viewer",
                                                "LSHandlerRank": "Alternate", "LSItemContentTypes": video_types}],
                 })
