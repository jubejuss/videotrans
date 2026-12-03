#!/usr/bin/env bash
# videotrans paigaldus macOS-ile.
#   ./install.sh              – tööriist + eesti mudel + VAD + Videotrans.app (lohistamiseks)
#   ./install.sh --multilang  – lisaks üldine Whisperi mudel (muud keeled + keele tuvastus, ~550 MB)
set -euo pipefail
cd "$(dirname "$0")"
MODELS=~/tools/whisper-models
VENV=~/.local/share/videotrans/venv
if [ -w /Applications ]; then APP=/Applications/Videotrans.app; else APP=~/Applications/Videotrans.app; fi

# Homebrew: ffmpeg, whisper.cpp ja Python paigaldatakse selle kaudu, kui neid veel pole
if ! command -v brew >/dev/null; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)" && break; done
fi
need() {
  command -v "$1" >/dev/null && return
  if command -v brew >/dev/null; then
    echo "→ brew install $2"; brew install "$2"
  else
    echo "Puudub $1 ja Homebrew. Paigalda Homebrew (https://brew.sh), seejärel käivita see skript uuesti."; exit 1
  fi
}
need ffmpeg ffmpeg
need whisper-cli whisper-cpp

# Python 3.11+ (macOS-i enda /usr/bin/python3 on liiga vana)
py_ok() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; }
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  p=$(command -v "$c" || true); [ -n "$p" ] && py_ok "$p" && { PY=$p; break; }
done
if [ -z "$PY" ]; then
  need python3.12 python@3.12
  PY=$(command -v python3.12)
fi

echo "→ Python venv ($VENV)"
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -e .
mkdir -p ~/.local/bin
ln -sf "$VENV/bin/videotrans" ~/.local/bin/videotrans

dl() { [ -s "$2" ] && echo "  ✓ $(basename "$2") olemas" || { echo "  ↓ $(basename "$2")"; curl -L --fail -o "$2.part" "$1" && mv "$2.part" "$2"; }; }
mkdir -p "$MODELS"
echo "→ Mudelid ($MODELS)"
dl https://huggingface.co/TalTechNLP/whisper-large-v3-turbo-et-verbatim-2604/resolve/main/ggml/ggml-model.bin "$MODELS/taltech-et-verbatim-ggml.bin"
dl https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin "$MODELS/ggml-silero-v6.2.0.bin"
if [[ "${1:-}" == "--multilang" ]]; then
  dl https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin "$MODELS/ggml-large-v3-turbo-q5_0.bin"
fi

echo "→ Videotrans.app ($APP) – lohista sellele video (või pane Docki)"
mkdir -p "$(dirname "$APP")" ~/Library/Logs
cat > /tmp/videotrans-droplet.applescript <<'APPLESCRIPT'
on open theItems
	set args to ""
	repeat with f in theItems
		set args to args & " " & quoted form of (POSIX path of f)
	end repeat
	-- üks protsess kõigi failidega järjest (kõnetuvastus kasutab kogu GPU-d)
	do shell script "export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH; nohup videotrans --notify --reveal" & args & " >> $HOME/Library/Logs/videotrans.log 2>&1 &"
	display notification "Töötlen " & (count of theItems) & " faili… (logi: ~/Library/Logs/videotrans.log)" with title "videotrans"
end open
on run
	set f to choose file with prompt "Vali video, mida transkribeerida" with multiple selections allowed
	open f
end run
APPLESCRIPT
rm -rf "$APP"
osacompile -o "$APP" /tmp/videotrans-droplet.applescript
echo
"$VENV/bin/videotrans" doctor || true
echo
echo "Valmis. Kasutus: videotrans video.mp4   või lohista video ikoonile $APP"
