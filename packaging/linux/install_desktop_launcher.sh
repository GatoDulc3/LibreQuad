#!/usr/bin/env bash
# Installs a zero-root user desktop launcher, application icon, and .cpc / .lquad.json file associations on Linux.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
MIME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/mime/packages"
BIN_DIR="$HOME/.local/bin"

mkdir -p "$APP_DIR" "$ICON_DIR" "$MIME_DIR" "$BIN_DIR"

ln -sf "$REPO_ROOT/run_librequad.sh" "$BIN_DIR/librequad"
cp "$REPO_ROOT/packaging/icons/librequad.svg" "$ICON_DIR/librequad.svg"
cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.xml" "$MIME_DIR/org.librequad.LibreQuad.xml"

sed "s|^Exec=librequad %F|Exec=\"$REPO_ROOT/run_librequad.sh\" %F|g" \
    "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.desktop" \
    > "$APP_DIR/org.librequad.LibreQuad.desktop"
chmod +x "$APP_DIR/org.librequad.LibreQuad.desktop"

if command -v update-mime-database >/dev/null 2>&1; then
    update-mime-database "${XDG_DATA_HOME:-$HOME/.local/share}/mime" || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APP_DIR" || true
fi

echo "LibreQuad desktop launcher and .cpc/.lquad.json associations installed for $USER."
