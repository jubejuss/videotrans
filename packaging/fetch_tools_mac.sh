#!/usr/bin/env bash
# macOS (Apple Silicon): ehita whisper.cpp staatiliselt (Metal sees, shaderid binaaris) ja laadi alla
# staatiline ffmpeg/ffprobe → packaging/bin/. Vajab: git, cmake, Xcode'i käsureatööriistad.
set -euo pipefail
cd "$(dirname "$0")"
source versions.env
BIN="$PWD/bin"
WORK="$PWD/build-tools"
mkdir -p "$BIN" "$WORK"

if [ ! -x "$BIN/whisper-cli" ]; then
  echo "→ whisper.cpp $WHISPER_CPP_TAG"
  rm -rf "$WORK/whisper.cpp"
  git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$WHISPER_CPP_TAG" https://github.com/ggml-org/whisper.cpp.git "$WORK/whisper.cpp"
  cmake -S "$WORK/whisper.cpp" -B "$WORK/whisper.cpp/build" -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_SHARED_LIBS=OFF -DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON -DGGML_NATIVE=OFF \
    -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=13.3 >/dev/null
  cmake --build "$WORK/whisper.cpp/build" --config Release -j --target whisper-cli >/dev/null
  cp "$WORK/whisper.cpp/build/bin/whisper-cli" "$BIN/"
  cp "$WORK/whisper.cpp/LICENSE" "$BIN/LICENSE-whisper.cpp.txt"
fi
echo "  ✓ whisper-cli: $(otool -L "$BIN/whisper-cli" | tail -n +2 | grep -v -E '/System/|/usr/lib/' || echo 'ainult süsteemi teegid')"

for t in ffmpeg ffprobe; do
  if [ ! -x "$BIN/$t" ]; then
    echo "→ $t ($FFMPEG_STATIC_TAG)"
    curl -fsSL -o "$BIN/$t" "https://github.com/eugeneware/ffmpeg-static/releases/download/$FFMPEG_STATIC_TAG/$t-darwin-arm64"
    chmod +x "$BIN/$t"
  fi
done
curl -fsSL -o "$BIN/LICENSE-ffmpeg.txt" "https://github.com/eugeneware/ffmpeg-static/releases/download/$FFMPEG_STATIC_TAG/darwin-arm64.LICENSE"
"$BIN/ffmpeg" -hide_banner -version | head -1
ls -la "$BIN"
