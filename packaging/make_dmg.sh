#!/usr/bin/env bash
# dist/Videotrans.app → dist/Videotrans-<versioon>-macOS-arm64.dmg (lohista Applications kausta).
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=${1:-$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])')}
APP=dist/Videotrans.app
DMG=dist/Videotrans-$VERSION-macOS-arm64.dmg
[ -d "$APP" ] || { echo "Puudub $APP – käivita enne pyinstaller"; exit 1; }

# Ilma Apple'i arendajakontota: ad-hoc allkiri (Apple Silicon nõuab mingitki allkirja)
codesign --force --deep --sign - "$APP"
codesign --verify --deep "$APP"

STAGE=$(mktemp -d)
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp packaging/README-FIRST-macOS.txt "$STAGE/LOE MIND.txt"
rm -f "$DMG"
hdiutil create -volname "Videotrans $VERSION" -srcfolder "$STAGE" -fs HFS+ -format UDZO -imagekey zlib-level=9 "$DMG" >/dev/null
rm -rf "$STAGE"
ls -lh "$DMG"
