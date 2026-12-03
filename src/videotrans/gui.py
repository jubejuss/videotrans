"""Graafiline liides (PySide6): lohista video aknasse, vali keel ja valikud, vaata edenemist, ava tulemused.

Töö ise käib käsureatööriistaga eraldi protsessis (`videotrans --progress …`), nii et liides ei hangu ja
„Katkesta“ peatab ka whisper.cpp ja ffmpegi.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from . import __version__, llm, models, osutil, runtime
from .cli import VIDEO_EXT
from .config import load

LANGUAGES = [("auto", "Automaatne (soovitatav)"), ("et", "eesti"), ("en", "inglise"), ("ru", "vene"),
             ("fi", "soome"), ("de", "saksa"), ("sv", "rootsi"), ("lv", "läti"), ("lt", "leedu"),
             ("fr", "prantsuse"), ("es", "hispaania")]

VIDEO_KINDS = [("camera", "Kaameravideo, koosolek, loeng"), ("screen", "Ekraanisalvestus, slaidid, demo")]

STAGES = {  # etapp → (algus %, lõpp %, tekst) ühe faili piires
    "audio": (0, 3, "Eraldan videost heli…"),
    "lang": (3, 8, "Tuvastan keelt…"),
    "asr": (8, 85, "Kõnetuvastus"),
    "vision": (85, 92, "Vaatan videopilti ({ai})…"),
    "summary": (92, 98, "Koostan kokkuvõtet ja peatükke ({ai})…"),
    "write": (98, 100, "Salvestan faile…"),
}


def _mb(n: int) -> str:
    return f"{n / 1e6:,.0f}".replace(",", " ") + " MB"


# --- taustatööd ---------------------------------------------------------------------------------

class Call(QThread):
    """Käivita funktsioon taustal, tulemus signaaliga."""
    done = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:  # noqa: BLE001
            self.done.emit(e)


class Job(QThread):
    """Käsureatööriist eraldi protsessina; @-read on sündmused, ülejäänu logi."""
    line = Signal(str)
    event = Signal(str, list)
    finished_with = Signal(int)

    def __init__(self, args: list[str], parent=None):
        super().__init__(parent)
        self.args = args
        self.proc: subprocess.Popen | None = None
        self.cancelled = False

    def run(self):
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        kw = {"start_new_session": True} if not osutil.IS_WIN else {}
        try:
            self.proc = osutil.popen(runtime.cli_command() + self.args, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                                     env=env, **kw)
        except OSError as e:
            self.line.emit(f"✗ ei saanud käivitada: {e}")
            self.finished_with.emit(1)
            return
        for raw in self.proc.stdout:
            raw = raw.rstrip("\n")
            if raw.startswith("@"):
                name, _, rest = raw[1:].partition(" ")
                self.event.emit(name, [rest] if name in ("output", "failed") else rest.split(" ", 2))
            else:
                self.line.emit(raw)
        self.finished_with.emit(-1 if self.cancelled else self.proc.wait())

    def cancel(self):
        self.cancelled = True
        p = self.proc
        if not p or p.poll() is not None:
            return
        try:
            if osutil.IS_WIN:  # kogu protsessipuu (whisper-cli, ffmpeg, claude)
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
            else:
                os.killpg(p.pid, signal.SIGTERM)
        except Exception:  # noqa: BLE001
            p.kill()


class Downloader(QThread):
    progress = Signal(str, int, int)  # pealkiri, saadud, kokku
    finished_with = Signal(str)       # "" = korras, muidu veateade

    def __init__(self, items: list[tuple[str, object]], parent=None):
        super().__init__(parent)
        self.items = items  # [(pealkiri, funktsioon(progress, cancelled))]
        self.stop = False

    def run(self):
        try:
            for title, fn in self.items:
                fn(lambda got, total, t=title: self.progress.emit(t, got, total), lambda: self.stop)
            self.finished_with.emit("")
        except models.Cancelled:
            self.finished_with.emit("Katkestatud")
        except Exception as e:  # noqa: BLE001
            self.finished_with.emit(f"{type(e).__name__}: {e}")


# --- mudelite allalaadimise aken ----------------------------------------------------------------

class SetupDialog(QDialog):
    def __init__(self, parent=None, want_multi: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Videotrans – mudelite allalaadimine")
        self.setMinimumWidth(560)
        self.cfg = load()
        lay = QVBoxLayout(self)
        intro = QLabel("Kõnetuvastus töötab sinu arvutis ja vajab ühekordselt mudelifaile. "
                       "Need laaditakse internetist alla ja salvestatakse kausta\n"
                       f"{models.MODELS[0].path(self.cfg).parent}")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.boxes: list[tuple[QCheckBox, models.Model]] = []
        for m in models.MODELS:
            have = m.present(self.cfg)
            cb = QCheckBox(f"{m.title} – {'olemas' if have else f'~{m.size_mb} MB'}")
            cb.setChecked(not have and (m.required or want_multi))
            cb.setEnabled(not have and not m.required)
            if have:
                cb.setChecked(False)
            lay.addWidget(cb)
            self.boxes.append((cb, m))
        self.cuda_box = None
        if osutil.IS_WIN and runtime.has_nvidia() and not runtime.cuda_installed():
            self.cuda_box = QCheckBox("NVIDIA videokaardi kiirendus (CUDA) – kõnetuvastus mitu korda kiirem, "
                                      "laadib alla ~400 MB")
            self.cuda_box.setChecked(True)
            lay.addWidget(self.cuda_box)
        self.status = QLabel("")
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.status)
        lay.addWidget(self.bar)
        self.buttons = QDialogButtonBox()
        self.start_btn = self.buttons.addButton("Laadi alla", QDialogButtonBox.AcceptRole)
        self.cancel_btn = self.buttons.addButton("Hiljem", QDialogButtonBox.RejectRole)
        if not any(cb.isChecked() for cb, _ in self.boxes) and not self.cuda_box:
            self.start_btn.setText("OK")
        self.buttons.accepted.connect(self.start)
        self.buttons.rejected.connect(self.cancel)
        lay.addWidget(self.buttons)
        self.worker: Downloader | None = None

    def start(self):
        items = []
        for cb, m in self.boxes:
            if cb.isChecked() and not m.present(self.cfg):
                items.append((m.title, lambda p, c, m=m: models.download(m.url, m.path(self.cfg), p, c)))
        if self.cuda_box and self.cuda_box.isChecked():
            items.append(("NVIDIA kiirendus (whisper.cpp CUDA)", runtime.install_cuda_whisper))
        if not items:
            self.accept()
            return
        for cb, _ in self.boxes:
            cb.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.cancel_btn.setText("Katkesta")
        self.bar.setVisible(True)
        self.worker = Downloader(items, self)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_with.connect(self.on_done)
        self.worker.start()

    def on_progress(self, title, got, total):
        self.status.setText(f"{title}: {_mb(got)}" + (f" / {_mb(total)}" if total else ""))
        self.bar.setRange(0, 1000 if total else 0)
        if total:
            self.bar.setValue(int(got * 1000 / total))

    def on_done(self, err):
        self.worker = None
        if err:
            self.status.setText(f"Allalaadimine ebaõnnestus: {err}\nProovi uuesti (pooleli jäänud fail jätkub).")
            self.start_btn.setEnabled(True)
            self.start_btn.setText("Proovi uuesti")
            self.cancel_btn.setText("Sulge")
            for cb, m in self.boxes:
                cb.setEnabled(not m.present(self.cfg) and not m.required)
            return
        self.accept()

    def cancel(self):
        if self.worker:
            self.worker.stop = True
            self.worker.wait(10_000)
        self.reject()


# --- Claude Code / ChatGPT (Codex): paigaldus ja sisselogimine rakenduse sees ----------------------

class Proc(QThread):
    """Alamprotsess, väljund tükkidena (sisselogimise küsimus „Paste code here >“ ei lõpe reavahetusega)."""
    output = Signal(str)
    finished_with = Signal(int)

    def __init__(self, cmd: list[str], parent=None):
        super().__init__(parent)
        self.cmd = cmd
        self.proc: subprocess.Popen | None = None

    def run(self):
        try:
            self.proc = osutil.popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, env=dict(os.environ, NO_COLOR="1"))
        except OSError as e:
            self.output.emit(f"Ei saanud käivitada: {e}\n")
            self.finished_with.emit(1)
            return
        fd = self.proc.stdout.fileno()
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            self.output.emit(chunk.decode("utf-8", errors="replace"))
        self.finished_with.emit(self.proc.wait())

    def send(self, text: str):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write((text + "\n").encode())
                self.proc.stdin.flush()
            except OSError:
                pass

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_URL = re.compile(r"https://\S+")


INTRO = {
    "claude": "Kokkuvõtte, peatükkide ja video-analüüsi koostab Claude. Selleks on vaja Claude Code'i "
              "ja tasulist Claude'i kontot (Pro, Max, Team või Enterprise) või Anthropic Console'i "
              "API-kontot. Kõnetuvastus töötab ka ilma selleta.",
    "chatgpt": "Kokkuvõtte, peatükkide ja video-analüüsi koostab ChatGPT. Selleks on vaja OpenAI Codex CLI-d "
               "ja ChatGPT kontot (Plus, Pro, Business, Edu või Enterprise). Kõnetuvastus töötab ka ilma selleta.",
}
TOOL = {"claude": "Claude Code", "chatgpt": "Codex (ChatGPT)"}


class ProviderDialog(QDialog):
    """Paigalda Claude Code või Codex ja logi sisse ilma terminalita (`claude auth login` / `codex login`
    avab brauseri)."""

    def __init__(self, parent=None, provider: str = "claude"):
        super().__init__(parent)
        self.provider = provider
        self.ai = llm.name(provider)
        self.tool = TOOL[provider]
        self.setWindowTitle(f"{self.ai} – kokkuvõtte ja video-analüüsi jaoks")
        self.setMinimumWidth(600)
        self.proc: Proc | None = None
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO[provider])
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.status = QLabel("Kontrollin…")
        self.status.setWordWrap(True)
        f = self.status.font()
        f.setBold(True)
        self.status.setFont(f)
        lay.addWidget(self.status)

        self.install_box = QGroupBox(f"1. Paigalda {self.tool}")
        il = QHBoxLayout(self.install_box)
        inst_text = QLabel("Laadib alla ja paigaldab sinu kasutajakausta (administraatori õigusi pole vaja).")
        inst_text.setWordWrap(True)
        il.addWidget(inst_text, 1)
        self.install_btn = QPushButton("Paigalda")
        self.install_btn.clicked.connect(self.install)
        il.addWidget(self.install_btn)
        lay.addWidget(self.install_box)

        self.login_box = QGroupBox("2. Logi sisse")
        ll = QVBoxLayout(self.login_box)
        krow = QHBoxLayout()
        krow.addWidget(QLabel("Konto:"))
        self.kind = QComboBox()
        for key, name, _ in runtime.PROVIDER_LOGIN_KINDS[provider]:
            self.kind.addItem(name, key)
        krow.addWidget(self.kind, 1)
        self.login_btn = QPushButton("Logi sisse")
        self.login_btn.clicked.connect(self.login)
        krow.addWidget(self.login_btn)
        ll.addLayout(krow)
        self.link = QLabel("")
        self.link.setWordWrap(True)
        self.link.setOpenExternalLinks(True)
        self.link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        ll.addWidget(self.link)
        crow = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setPlaceholderText("Kui brauser näitab koodi, kleebi see siia")
        self.code.setAccessibleName("Sisselogimise kood")
        self.code_btn = QPushButton("Saada kood")
        self.code_btn.clicked.connect(self.send_code)
        self.code.returnPressed.connect(self.send_code)
        crow.addWidget(self.code, 1)
        crow.addWidget(self.code_btn)
        self.code_row = QWidget()
        self.code_row.setLayout(crow)
        self.code_row.setVisible(False)
        ll.addWidget(self.code_row)
        lay.addWidget(self.login_box)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(140)
        self.log.setVisible(False)
        lay.addWidget(self.log)

        bottom = QHBoxLayout()
        self.logout_btn = QPushButton("Logi välja")
        self.logout_btn.clicked.connect(self.logout)
        bottom.addWidget(self.logout_btn)
        bottom.addStretch()
        self.close_btn = QPushButton("Sulge")
        self.close_btn.clicked.connect(self.close_dialog)
        bottom.addWidget(self.close_btn)
        lay.addLayout(bottom)
        self.state = "unknown"
        self.refresh()

    def refresh(self):
        self.status.setText("Kontrollin…")
        for w in (self.install_btn, self.login_btn, self.logout_btn):
            w.setEnabled(False)
        self._check = Call(lambda: runtime.provider_status(self.provider), self)
        self._check.done.connect(self.on_status)
        self._check.start()

    def on_status(self, res):
        if isinstance(res, Exception):
            res = ("unknown", f"Kontroll ebaõnnestus: {res}")
        self.state, text = res
        mark = {"ok": "✓ ", "missing": "✗ ", "logged_out": "✗ "}.get(self.state, "")
        self.status.setText(mark + text)
        busy = self.proc is not None
        installed = self.state != "missing"
        self.install_box.setEnabled(not installed and not busy)
        self.install_btn.setEnabled(not installed and not busy)
        self.install_btn.setText("Paigaldatud" if installed else "Paigalda")
        self.login_box.setEnabled(installed)
        self.login_btn.setEnabled(installed and not busy)
        self.login_btn.setText("Logi uuesti sisse" if self.state == "ok" else "Logi sisse")
        self.logout_btn.setEnabled(self.state == "ok" and not busy)
        if self.state == "ok":
            self.link.setText("Valmis. Võid akna sulgeda.")
            self.code_row.setVisible(False)

    def _run(self, cmd: list[str], done):
        self.log.clear()
        self.log.setVisible(True)
        self.proc = Proc(cmd, self)
        self.proc.output.connect(self.on_output)
        self.proc.finished_with.connect(done)
        for w in (self.install_btn, self.login_btn, self.logout_btn):
            w.setEnabled(False)
        self.proc.start()

    def on_output(self, text: str):
        text = _ANSI.sub("", text).replace("\r", "")
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(text)
        self.log.ensureCursorVisible()
        m = _URL.search(text)
        if m and ("claude" in m.group(0) or "openai" in m.group(0) or "chatgpt" in m.group(0)):
            url = m.group(0)
            self.link.setText(f"Brauseris avanes {self.ai} sisselogimine. Kui see ei avanenud, "
                              f"<a href=\"{url}\">ava sisselogimise leht siit</a>.")
        if "code" in text.lower() and ">" in text:
            self.code_row.setVisible(True)

    def install(self):
        if self.provider == "claude" and runtime.git_missing_on_windows():
            r = QMessageBox.question(
                self, "Git for Windows puudub",
                "Claude Code vajab Windowsis Git for Windowsit. Avan allalaadimise lehe: paigalda see "
                "vaikeseadetega ja vajuta siis uuesti „Paigalda“.\n\nAvan lehe?",
                QMessageBox.Yes | QMessageBox.Cancel)
            if r == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(runtime.GIT_DOWNLOAD))
            return
        self.status.setText(f"Paigaldan: {self.tool}… (võtab mõne minuti)")
        self._run(runtime.provider_install_command(self.provider), self.on_installed)

    def on_installed(self, code: int):
        self.proc = None
        runtime.prepare_env()  # uus ~/.local/bin PATH-i
        if code != 0:
            QMessageBox.warning(self, "Paigaldus ebaõnnestus",
                                f"{self.tool}: paigaldus ebaõnnestus. Üksikasjad on aknas all.\n"
                                f"Käsitsi paigaldamise juhend: {runtime.provider_docs(self.provider)}")
        self.refresh()

    def login(self):
        self.link.setText(f"Avan brauseris {self.ai} sisselogimise… Logi seal sisse ja kinnita.")
        self.code.clear()
        self._run(runtime.provider_login_command(self.provider, self.kind.currentData()), self.on_logged_in)

    def send_code(self):
        if self.proc and self.code.text().strip():
            self.proc.send(self.code.text().strip())
            self.code.clear()

    def on_logged_in(self, code: int):
        self.proc = None
        self.code_row.setVisible(False)
        if code != 0:
            self.link.setText("Sisselogimine ei õnnestunud või katkestati. Proovi uuesti.")
        self.refresh()

    def logout(self):
        self._run(runtime.provider_logout_command(self.provider), lambda code: (setattr(self, "proc", None), self.refresh()))

    def close_dialog(self):
        if self.proc:
            self.proc.stop()
            self.proc.wait(3000)
            self.proc = None
        self.accept()

    def reject(self):
        self.close_dialog()


# --- pealehe osad ---------------------------------------------------------------------------------

class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(120)
        self.setObjectName("drop")
        self._style(False)
        lay = QVBoxLayout(self)
        t = QLabel("Lohista video- või helifailid siia")
        f = QFont()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        t.setFont(f)
        t.setAlignment(Qt.AlignCenter)
        s = QLabel("või klõpsa, et faile valida  ·  mp4, mov, mkv, webm, mp3, m4a, wav …")
        s.setAlignment(Qt.AlignCenter)
        lay.addStretch()
        lay.addWidget(t)
        lay.addWidget(s)
        lay.addStretch()
        self.setAccessibleName("Failide lisamine: lohista failid siia või vajuta, et valida")
        self.setFocusPolicy(Qt.StrongFocus)

    def _style(self, hover: bool):
        c = "palette(highlight)" if hover else "palette(mid)"
        self.setStyleSheet(f"#drop {{ border: 2px dashed {c}; border-radius: 12px; }}")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._style(True)

    def dragLeaveEvent(self, e):
        self._style(False)

    def dropEvent(self, e):
        self._style(False)
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)

    def mouseReleaseEvent(self, e):
        self.choose()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.choose()
        else:
            super().keyPressEvent(e)

    def choose(self):
        pat = " ".join(f"*{x}" for x in sorted(VIDEO_EXT))
        names, _ = QFileDialog.getOpenFileNames(self, "Vali video(d)", str(Path.home()),
                                                f"Video ja heli ({pat});;Kõik failid (*)")
        if names:
            self.files_dropped.emit([Path(n) for n in names])


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Videotrans")
        self.resize(760, 780)
        self.settings = QSettings("videotrans", "videotrans")
        self.files: list[Path] = []
        self.job: Job | None = None
        self.claude = ("unknown", "Kontrollin…")  # valitud pakkuja olek
        self.outputs: list[Path] = []
        self.file_idx, self.file_total = 0, 0
        self.started = 0.0

        root = QWidget()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)

        self.drop = DropZone()
        self.drop.files_dropped.connect(self.add_files)
        lay.addWidget(self.drop)

        self.list = QListWidget()
        self.list.setMaximumHeight(110)
        self.list.setAccessibleName("Töödeldavad failid")
        lay.addWidget(self.list)
        row = QHBoxLayout()
        self.remove_btn = QPushButton("Eemalda valitud")
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn = QPushButton("Tühjenda")
        self.clear_btn.clicked.connect(self.clear_files)
        row.addWidget(self.remove_btn)
        row.addWidget(self.clear_btn)
        row.addStretch()
        lay.addLayout(row)

        opts = QGroupBox("Valikud")
        form = QFormLayout(opts)
        self.lang = QComboBox()
        for code, name in LANGUAGES:
            self.lang.addItem(name, code)
        form.addRow("Keel:", self.lang)
        self.summary = QCheckBox("Kokkuvõte ja peatükid (vajab Claude'i või ChatGPT-d)")
        form.addRow("", self.summary)
        self.vision = QCheckBox("Loe ka ekraanil olevat teksti: parandab nimed ja terminid")
        form.addRow("", self.vision)
        self.provider = QComboBox()
        self.provider.addItem("Claude (Claude Code)", "claude")
        self.provider.addItem("ChatGPT (OpenAI Codex)", "chatgpt")
        self.provider.setAccessibleName("Kokkuvõtte ja video-analüüsi keelemudel")
        form.addRow("Keelemudel:", self.provider)
        self.kind = QComboBox()
        for code, name in VIDEO_KINDS:
            self.kind.addItem(name, code)
        self.kind_label = QLabel("Video tüüp:")
        form.addRow(self.kind_label, self.kind)
        self.vision.toggled.connect(self.kind.setEnabled)
        self.vision.toggled.connect(self.kind_label.setEnabled)
        outrow = QHBoxLayout()
        self.out_label = QLabel()
        self.out_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.out_label.setWordWrap(True)
        self.out_btn = QPushButton("Muuda…")
        self.out_btn.clicked.connect(self.choose_out)
        self.out_reset = QPushButton("Video kõrvale")
        self.out_reset.clicked.connect(lambda: self.set_out(""))
        outrow.addWidget(self.out_label, 1)
        outrow.addWidget(self.out_btn)
        outrow.addWidget(self.out_reset)
        form.addRow("Tulemused:", outrow)
        lay.addWidget(opts)

        status = QGroupBox("Olek")
        sl = QFormLayout(status)
        crow = QHBoxLayout()
        self.claude_label = QLabel(self.claude[1])
        self.claude_label.setWordWrap(True)
        self.claude_btn = QPushButton("Seaded…")
        self.claude_btn.clicked.connect(self.claude_action)
        crow.addWidget(self.claude_label, 1)
        crow.addWidget(self.claude_btn)
        self.claude_row_label = QLabel("Claude:")
        sl.addRow(self.claude_row_label, crow)
        mrow = QHBoxLayout()
        self.models_label = QLabel()
        self.models_label.setWordWrap(True)
        self.models_btn = QPushButton("Laadi mudelid…")
        self.models_btn.clicked.connect(lambda: self.open_setup())
        mrow.addWidget(self.models_label, 1)
        mrow.addWidget(self.models_btn)
        sl.addRow("Mudelid:", mrow)
        lay.addWidget(status)

        run = QHBoxLayout()
        self.start_btn = QPushButton("Alusta")
        self.start_btn.setDefault(True)
        self.start_btn.setMinimumHeight(36)
        self.start_btn.clicked.connect(self.start)
        self.cancel_btn = QPushButton("Katkesta")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel)
        run.addWidget(self.start_btn, 1)
        run.addWidget(self.cancel_btn)
        lay.addLayout(run)
        self.stage = QLabel("")
        self.stage.setAccessibleName("Töö olek")
        lay.addWidget(self.stage)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

        self.results = QListWidget()
        self.results.setAccessibleName("Valmis failid (topeltklõps avab)")
        self.results.itemActivated.connect(lambda it: self.open_path(Path(it.data(Qt.UserRole))))
        self.results.setVisible(False)
        lay.addWidget(self.results)
        rrow = QHBoxLayout()
        self.open_dir_btn = QPushButton("Ava kaust")
        self.open_dir_btn.clicked.connect(self.open_out_dir)
        self.open_dir_btn.setVisible(False)
        self.log_btn = QPushButton("Näita üksikasju")
        self.log_btn.setCheckable(True)
        rrow.addWidget(self.open_dir_btn)
        rrow.addStretch()
        rrow.addWidget(self.log_btn)
        lay.addLayout(rrow)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setVisible(False)
        self.log.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        mono = QFont("Menlo" if osutil.IS_MAC else "Consolas")
        mono.setStyleHint(QFont.Monospace)
        self.log.setFont(mono)
        self.log_btn.toggled.connect(self.log.setVisible)
        lay.addWidget(self.log, 1)
        lay.addStretch(0)

        self.restore()
        self.provider.currentIndexChanged.connect(lambda _i: self.check_claude())
        self.refresh_models()
        self.update_buttons()
        QTimer.singleShot(0, self.check_claude)
        QTimer.singleShot(300, self.first_run)

    # --- seaded -------------------------------------------------------------------------------
    def restore(self):
        s = self.settings
        i = self.lang.findData(s.value("lang", "auto"))
        self.lang.setCurrentIndex(max(i, 0))
        self.summary.setChecked(s.value("summary", True, type=bool))
        prov = s.value("provider", "", type=str) or load().provider
        self.provider.setCurrentIndex(max(self.provider.findData(prov), 0))
        self.vision.setChecked(s.value("vision", False, type=bool))
        self.kind.setCurrentIndex(max(self.kind.findData(s.value("kind", "camera")), 0))
        self.kind.setEnabled(self.vision.isChecked())
        self.kind_label.setEnabled(self.vision.isChecked())
        self.set_out(s.value("out", "", type=str))

    def save(self):
        s = self.settings
        s.setValue("lang", self.lang.currentData())
        s.setValue("summary", self.summary.isChecked())
        s.setValue("provider", self.provider.currentData())
        s.setValue("vision", self.vision.isChecked())
        s.setValue("kind", self.kind.currentData())
        s.setValue("out", self.out_dir)

    def set_out(self, path: str):
        self.out_dir = path
        self.out_label.setText(path or "samasse kausta, kus video")
        self.out_reset.setEnabled(bool(path))

    def choose_out(self):
        d = QFileDialog.getExistingDirectory(self, "Vali kaust tulemuste jaoks", self.out_dir or str(Path.home()))
        if d:
            self.set_out(d)

    # --- failid -------------------------------------------------------------------------------
    def add_files(self, paths: list[Path]):
        for p in paths:
            cands = sorted(x for x in p.iterdir() if x.suffix.lower() in VIDEO_EXT) if p.is_dir() else [p]
            for c in cands:
                if c not in self.files:
                    self.files.append(c)
                    it = QListWidgetItem(c.name)
                    it.setToolTip(str(c))
                    self.list.addItem(it)
        self.update_buttons()

    def remove_selected(self):
        for it in self.list.selectedItems():
            row = self.list.row(it)
            self.list.takeItem(row)
            del self.files[row]
        self.update_buttons()

    def clear_files(self):
        self.list.clear()
        self.files.clear()
        self.update_buttons()

    def update_buttons(self):
        busy = self.job is not None
        self.start_btn.setEnabled(bool(self.files) and not busy)
        self.cancel_btn.setEnabled(busy)
        for w in (self.drop, self.remove_btn, self.clear_btn, self.lang, self.summary, self.vision,
                  self.provider, self.out_btn, self.models_btn):
            w.setEnabled(not busy)
        self.kind.setEnabled(not busy and self.vision.isChecked())
        self.out_reset.setEnabled(not busy and bool(self.out_dir))

    # --- keelemudel (Claude / ChatGPT) ja mudelid ----------------------------------------------
    @property
    def ai(self) -> str:
        return self.provider.currentData() or "claude"

    def check_claude(self):
        provider = self.ai
        self.claude_row_label.setText(llm.name(provider) + ":")
        self.claude_label.setText(f"Kontrollin: {TOOL[provider]}…")
        self.claude_btn.setEnabled(False)
        self._claude_call = Call(lambda: (provider, runtime.provider_status(provider)), self)
        self._claude_call.done.connect(self.on_claude)
        self._claude_call.start()

    def on_claude(self, res):
        if isinstance(res, Exception):
            res = (self.ai, ("unknown", f"Kontroll ebaõnnestus: {res}"))
        provider, res = res
        if provider != self.ai:
            return  # vahepeal valiti teine pakkuja; selle kontroll on juba teel
        self.claude = res
        state, text = res
        plan = ("tasulist Claude'i plaani (Pro, Max, Team või Enterprise)" if provider == "claude"
                else "ChatGPT kontot (Plus, Pro, Business, Edu või Enterprise)")
        hint = {
            "missing": f"Ilma selleta saad subtiitrid ja transkriptsiooni, aga mitte kokkuvõtet. Vaja on {plan}.",
            "logged_out": f"Logi sisse oma {llm.name(provider)} kontoga (avaneb brauser).",
        }.get(state, "")
        self.claude_label.setText(text + (f"\n{hint}" if hint else ""))
        self.claude_btn.setText({"missing": "Paigalda ja logi sisse…", "logged_out": "Logi sisse…"}.get(state, "Seaded…"))
        self.claude_btn.setEnabled(True)

    def claude_action(self):
        ProviderDialog(self, self.ai).exec()
        self.check_claude()

    def refresh_models(self):
        cfg = load()
        miss = models.missing(cfg)
        if not miss:
            self.models_label.setText("Kõik mudelid olemas")
            self.models_btn.setText("Mudelid…")
        else:
            req = [m for m in miss if m.required]
            if req:
                self.models_label.setText("Puudu: " + ", ".join(m.title for m in req) + " – laadi enne alustamist")
            else:
                self.models_label.setText("Eesti keel valmis. Muude keelte ja automaatse keeletuvastuse mudel "
                                          "puudub (ilma selleta eeldatakse eesti keelt).")
            self.models_btn.setText("Laadi mudelid…")

    def open_setup(self, want_multi: bool = True) -> bool:
        dlg = SetupDialog(self, want_multi=want_multi)
        ok = dlg.exec() == QDialog.Accepted
        runtime.prepare_env()
        self.refresh_models()
        return ok

    def first_run(self):
        if models.missing(load(), include_optional=False):
            self.open_setup()

    # --- töö ----------------------------------------------------------------------------------
    def start(self):
        if not self.files:
            return
        cfg = load()
        if models.missing(cfg, include_optional=False):
            if not self.open_setup() or models.missing(load(), include_optional=False):
                return
            cfg = load()
        lang = self.lang.currentData()
        multi = next(m for m in models.MODELS if m.key == "multi")
        if lang not in ("auto", "et") and not multi.present(cfg):
            QMessageBox.information(self, "Mudel puudub",
                                    "Muude keelte jaoks on vaja üldist Whisperi mudelit (~550 MB). Laadin selle alla.")
            if not self.open_setup() or not multi.present(load()):
                return
        want_claude = self.summary.isChecked() or self.vision.isChecked()
        use_claude = want_claude
        if want_claude and self.claude[0] in ("missing", "logged_out"):
            name = llm.name(self.ai)
            box = QMessageBox(QMessageBox.Question, f"{name} pole valmis",
                              f"Kokkuvõtte ja video-analüüsi jaoks on vaja {TOOL[self.ai]} (paigaldatud ja sisse "
                              "logitud).", QMessageBox.Cancel, self)
            setup = box.addButton(f"Seadista {name}…", QMessageBox.AcceptRole)
            without = box.addButton("Jätka ilma (ainult subtiitrid ja tekst)", QMessageBox.DestructiveRole)
            box.exec()
            if box.clickedButton() is setup:
                ProviderDialog(self, self.ai).exec()
                self.claude = runtime.provider_status(self.ai)
                self.on_claude((self.ai, self.claude))
                if self.claude[0] in ("missing", "logged_out"):
                    return
            elif box.clickedButton() is without:
                use_claude = False
            else:
                return

        args = ["--progress", "-l", lang, "--provider", self.ai]
        if not (use_claude and self.summary.isChecked()):
            args.append("--no-summary")
        if use_claude and self.vision.isChecked():
            args.append("--vision")
            if self.kind.currentData() == "screen":
                args.append("--screen-recording")
        else:
            args.append("--no-vision")
        if self.out_dir:
            args += ["-o", self.out_dir]
        args += [str(f) for f in self.files]
        self.save()

        self.outputs = []
        self.results.clear()
        self.results.setVisible(False)
        self.open_dir_btn.setVisible(False)
        self.log.clear()
        self.bar.setValue(0)
        self.stage.setText("Alustan…")
        self.file_idx, self.file_total = 0, len(self.files)
        self.errors: list[str] = []
        self.started = time.time()
        self.job = Job(args, self)
        self.job.line.connect(self.log.appendPlainText)
        self.job.event.connect(self.on_event)
        self.job.finished_with.connect(self.on_finished)
        self.job.start()
        self.update_buttons()

    def on_event(self, name: str, parts: list):
        if name == "file":
            self.file_idx, self.file_total = int(parts[0]), int(parts[1])
            self.current = parts[2] if len(parts) > 2 else ""
            self.set_progress("audio", None)
        elif name == "progress":
            pct = int(parts[1]) if len(parts) > 1 and parts[1] else None
            self.set_progress(parts[0], pct)
        elif name == "output":
            p = Path(parts[0])
            self.outputs.append(p)
            it = QListWidgetItem(p.name)
            it.setData(Qt.UserRole, str(p))
            it.setToolTip(str(p))
            self.results.addItem(it)
            self.results.setVisible(True)
            self.open_dir_btn.setVisible(True)
        elif name == "failed":
            self.errors.append(parts[0])

    def set_progress(self, stage: str, pct: int | None):
        a, b, text = STAGES.get(stage, (0, 100, stage))
        text = text.replace("{ai}", llm.name(self.ai))
        frac = (a + (b - a) * (pct or 0) / 100) / 100
        n = max(self.file_total, 1)
        self.bar.setValue(int(((max(self.file_idx, 1) - 1) + frac) / n * 1000))
        if stage == "asr" and pct is not None:
            text = f"{text} {pct}%"
        self.stage.setText(f"Fail {self.file_idx}/{self.file_total}: {getattr(self, 'current', '')}\n{text}")

    def on_finished(self, code: int):
        self.job = None
        self.update_buttons()
        mins = (time.time() - self.started) / 60
        if code == -1:
            self.stage.setText("Katkestatud.")
            self.bar.setValue(0)
        elif self.errors:
            self.stage.setText(f"Valmis vigadega ({mins:.0f} min). Vaata „Näita üksikasju“.")
            self.log_btn.setChecked(True)
            QMessageBox.warning(self, "Mõni fail ebaõnnestus", "\n\n".join(self.errors[:5]))
        elif code != 0:
            self.stage.setText("Midagi läks valesti – vaata „Näita üksikasju“.")
            self.log_btn.setChecked(True)
        else:
            self.bar.setValue(1000)
            self.stage.setText(f"Valmis! {len(self.outputs)} faili, {mins:.0f} min. Topeltklõps avab faili.")
            QApplication.alert(self)
            osutil.notify("Videotrans", f"Valmis: {self.file_total} video(t)")

    def cancel(self):
        if self.job:
            self.stage.setText("Katkestan…")
            self.job.cancel()

    def open_path(self, p: Path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def open_out_dir(self):
        if self.outputs:
            osutil.reveal(self.outputs[-1])

    def closeEvent(self, e):
        if self.job:
            r = QMessageBox.question(self, "Töö käib", "Töötlus on pooleli. Katkestan ja sulgen?",
                                     QMessageBox.Yes | QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.job.cancel()
            self.job.wait(5000)
        self.save()
        e.accept()


class App(QApplication):
    """macOS: Docki ikoonile või „Ava rakendusega“ lohistatud failid tulevad FileOpen-sündmusena."""

    def __init__(self, argv):
        super().__init__(argv)
        self.window: MainWindow | None = None
        self.pending: list[Path] = []

    def event(self, e):
        if e.type() == QEvent.FileOpen and e.file():
            p = Path(e.file())
            if self.window:
                self.window.add_files([p])
            else:
                self.pending.append(p)
            return True
        return super().event(e)


def main() -> int:
    runtime.prepare_env()
    app = App(sys.argv)
    app.setApplicationName("Videotrans")
    app.setApplicationDisplayName("Videotrans")
    app.setApplicationVersion(__version__)
    w = MainWindow()
    app.window = w
    # Windows: video lohistatud töölaua ikoonile / „Saada“ menüü → failid käsurea argumentidena
    w.add_files(app.pending + [Path(a) for a in sys.argv[1:] if not a.startswith("-") and Path(a).exists()])
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
