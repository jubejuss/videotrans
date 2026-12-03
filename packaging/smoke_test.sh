#!/usr/bin/env bash
# Pakendatud käsureatööriista kiirtest: kaasapandud ffmpeg ja whisper-cli töötavad (väike mudel, jfk.wav).
#   bash packaging/smoke_test.sh <tee/videotrans-cli>
set -euo pipefail
CLI=$1
WORK=$(mktemp -d)
source "$(dirname "$0")/versions.env"
curl -fsSL -o "$WORK/tiny.bin" https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin
curl -fsSL -o "$WORK/jfk.wav" "https://raw.githubusercontent.com/ggml-org/whisper.cpp/$WHISPER_CPP_TAG/samples/jfk.wav"
W=$WORK
if command -v cygpath >/dev/null; then W=$(cygpath -m "$WORK"); fi
cat > "$WORK/config.toml" <<TOML
cache_dir = "$W/cache"
[asr]
model_et = "$W/tiny.bin"
model_multi = "$W/tiny.bin"
vad_model = ""
[summary]
enabled = false
TOML
export VIDEOTRANS_CONFIG="$W/config.toml"
"$CLI" doctor | tee "$WORK/doctor.txt" || true
grep -q "✓ ffmpeg" "$WORK/doctor.txt"
grep -q "✓ whisper.cpp" "$WORK/doctor.txt"
"$CLI" --progress -l en --no-summary --no-vision -o "$W/out" "$W/jfk.wav" | tee "$WORK/run.txt"
grep -qi "country" "$WORK/out/jfk.txt"
echo "OK: $(cat "$WORK/out/jfk.txt")"
