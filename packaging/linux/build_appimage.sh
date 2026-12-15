#!/usr/bin/env bash
# Build a portable double-click Linux .AppImage (uses PyInstaller + appimagetool when present,
# with an offline self-contained AppImage fallback when appimagetool is not installed locally).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
    PY_BIN="$REPO_ROOT/.venv/bin/python"
else
    PY_BIN="$(command -v python3 || command -v python)"
fi
VERSION="${LIBREQUAD_VERSION:-$("$PY_BIN" -c "import tomllib, pathlib; print(tomllib.loads(pathlib.Path('$REPO_ROOT/pyproject.toml').read_text())['project']['version'])")}"
ARCH="$(uname -m)"
APPDIR="$REPO_ROOT/build/LibreQuad.AppDir"
OUT_DIR="$REPO_ROOT/dist"
APPIMAGE_PATH="$OUT_DIR/LibreQuad-${VERSION}-${ARCH}.AppImage"

rm -rf "$APPDIR"
mkdir -p \
    "$APPDIR/usr/bin" \
    "$APPDIR/usr/lib/librequad" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
    "$APPDIR/usr/share/mime/packages" \
    "$OUT_DIR"

# 1. If PyInstaller is available, bundle frozen standalone runtime; else bundle portable application package
if "$PY_BIN" -c "import PyInstaller" >/dev/null 2>&1; then
    echo "PyInstaller detected — freezing standalone Linux binary into AppDir..."
    "$PY_BIN" -m PyInstaller \
        --noconfirm --clean \
        --distpath "$REPO_ROOT/build/pyi_dist" \
        --workpath "$REPO_ROOT/build/pyi_work" \
        "$REPO_ROOT/packaging/pyinstaller/librequad.spec"
    cp -r "$REPO_ROOT/build/pyi_dist/LibreQuad/"* "$APPDIR/usr/lib/librequad/"
    ln -sf "../lib/librequad/LibreQuad" "$APPDIR/usr/bin/librequad"
else
    cp -r "$REPO_ROOT/src/librequad" "$APPDIR/usr/lib/librequad/"
    find "$APPDIR/usr/lib/librequad" -name "__pycache__" -type d -exec rm -rf {} +
    cat > "$APPDIR/usr/bin/librequad" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SELF_DIR/../lib/librequad${PYTHONPATH:+:$PYTHONPATH}"
for PY_CAND in python3 /usr/bin/python3; do
    if command -v "$PY_CAND" >/dev/null 2>&1; then
        exec "$PY_CAND" -m librequad.main "$@"
    fi
done
echo "Error: Python 3 runtime not found." >&2
exit 1
EOF
    chmod 0755 "$APPDIR/usr/bin/librequad"
fi

# 2. AppDir root metadata (AppRun, .desktop, .DirIcon, SVG/PNG icons, MIME xml)
cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HERE/usr/bin:$PATH"
export XDG_DATA_DIRS="$HERE/usr/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
exec "$HERE/usr/bin/librequad" "$@"
EOF
chmod 0755 "$APPDIR/AppRun"

cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.desktop" "$APPDIR/org.librequad.LibreQuad.desktop"
cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.desktop" "$APPDIR/usr/share/applications/org.librequad.LibreQuad.desktop"
cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.xml" "$APPDIR/usr/share/mime/packages/org.librequad.LibreQuad.xml"
cp "$REPO_ROOT/packaging/icons/librequad.svg" "$APPDIR/librequad.svg"
cp "$REPO_ROOT/packaging/icons/librequad.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/librequad.svg"
ln -sf "librequad.svg" "$APPDIR/.DirIcon"

# 3. Package into single-file executable .AppImage
if command -v appimagetool >/dev/null 2>&1; then
    ARCH="$ARCH" appimagetool "$APPDIR" "$APPIMAGE_PATH"
else
    # Offline self-mounting/self-extracting single-file AppImage bundle (zero external FUSE/appimagetool needed)
    PAYLOAD_TAR="$REPO_ROOT/build/appdir_payload.tar.gz"
    tar -C "$APPDIR" -czf "$PAYLOAD_TAR" .
    BUILD_HASH="$(sha256sum "$PAYLOAD_TAR" | cut -c1-10)"
    cat > "$APPIMAGE_PATH" <<EOF
#!/usr/bin/env bash
# LibreQuad Portable AppImage Bundle v${VERSION} (${ARCH}) [${BUILD_HASH}]
set -euo pipefail

if [ "\${1:-}" = "--appimage-version" ]; then
    echo "LibreQuad AppImage ${VERSION} (${ARCH})"
    exit 0
fi

extract_payload() {
    local dest="\$1"
    mkdir -p "\$dest"
    local line
    line="\$(awk '/^__APPIMAGE_PAYLOAD_BELOW__\$/ {print NR + 1; exit 0; }' "\$0")"
    tail -n +"\$line" "\$0" | tar -xz -C "\$dest"
}

if [ "\${1:-}" = "--appimage-extract" ]; then
    extract_payload "\$(pwd)/squashfs-root"
    echo "Extracted AppDir to ./squashfs-root"
    exit 0
fi

if [ "\${1:-}" = "--appimage-extract-and-run" ]; then
    shift
fi

CACHE_BASE="\${XDG_CACHE_HOME:-\$HOME/.cache}/librequad-appimage/v${VERSION}-${ARCH}-${BUILD_HASH}"
if [ ! -x "\$CACHE_BASE/AppRun" ]; then
    TMP_EXTRACT="\$(mktemp -d)"
    trap 'rm -rf "\$TMP_EXTRACT"' EXIT
    extract_payload "\$TMP_EXTRACT"
    mkdir -p "\$(dirname "\$CACHE_BASE")"
    rm -rf "\$CACHE_BASE"
    mv "\$TMP_EXTRACT" "\$CACHE_BASE"
    trap - EXIT
fi
exec "\$CACHE_BASE/AppRun" "\$@"
__APPIMAGE_PAYLOAD_BELOW__
EOF
    cat "$PAYLOAD_TAR" >> "$APPIMAGE_PATH"
    rm -f "$PAYLOAD_TAR"
fi

chmod 0755 "$APPIMAGE_PATH"
echo "Built portable Linux AppImage: $APPIMAGE_PATH"
