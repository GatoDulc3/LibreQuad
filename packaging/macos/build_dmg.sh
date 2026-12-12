#!/usr/bin/env bash
# Build macOS LibreQuad.app bundle and drag-and-drop LibreQuad-<version>-macOS.dmg disk image.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${LIBREQUAD_VERSION:-$(python3 -c "import tomllib, pathlib; print(tomllib.loads(pathlib.Path('$REPO_ROOT/pyproject.toml').read_text())['project']['version'])")}"
DMG_STAGE="$REPO_ROOT/build/dmg_stage"
DMG_OUT="$REPO_ROOT/dist/LibreQuad-${VERSION}-macOS.dmg"

cd "$REPO_ROOT"
python3 -m PyInstaller --noconfirm --clean packaging/pyinstaller/librequad.spec

rm -rf "$DMG_STAGE" "$DMG_OUT"
mkdir -p "$DMG_STAGE" "$REPO_ROOT/dist"

cp -R "$REPO_ROOT/dist/LibreQuad.app" "$DMG_STAGE/"
ln -s /Applications "$DMG_STAGE/Applications"
if [ -f "$REPO_ROOT/docs/USER_MANUAL.md" ]; then
    cp "$REPO_ROOT/docs/USER_MANUAL.md" "$DMG_STAGE/USER_MANUAL.md"
fi

hdiutil create \
    -volname "LibreQuad ${VERSION}" \
    -srcfolder "$DMG_STAGE" \
    -ov -format UDZO \
    "$DMG_OUT"

echo "Built macOS disk image: $DMG_OUT"
