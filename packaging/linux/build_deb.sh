#!/usr/bin/env bash
# Build an installable Ubuntu / Debian .deb package (double-click installable via Ubuntu App Center / GDebi / apt).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ -x "$REPO_ROOT/.venv/bin/python" ]; then
    PY_BIN="$REPO_ROOT/.venv/bin/python"
else
    PY_BIN="$(command -v python3 || command -v python)"
fi
VERSION="${LIBREQUAD_VERSION:-$("$PY_BIN" -c "import tomllib, pathlib; print(tomllib.loads(pathlib.Path('$REPO_ROOT/pyproject.toml').read_text())['project']['version'])")}"
PKG_NAME="librequad"
ARCH="all"
STAGE_DIR="$REPO_ROOT/build/deb_stage/${PKG_NAME}_${VERSION}_${ARCH}"
OUT_DIR="$REPO_ROOT/dist"
DEB_PATH="$OUT_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"

rm -rf "$STAGE_DIR"
mkdir -p \
    "$STAGE_DIR/DEBIAN" \
    "$STAGE_DIR/usr/bin" \
    "$STAGE_DIR/usr/lib/librequad" \
    "$STAGE_DIR/usr/share/applications" \
    "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps" \
    "$STAGE_DIR/usr/share/mime/packages" \
    "$STAGE_DIR/usr/share/doc/librequad" \
    "$OUT_DIR"
chmod 0755 "$STAGE_DIR/DEBIAN"

# 1. Copy clean application source tree (excluding __pycache__)
cp -r "$REPO_ROOT/src/librequad" "$STAGE_DIR/usr/lib/librequad/"
find "$STAGE_DIR/usr/lib/librequad" -name "__pycache__" -type d -exec rm -rf {} +
find "$STAGE_DIR/usr/lib/librequad" -name "*.pyc" -delete

# 2. System executable launcher (/usr/bin/librequad)
cat > "$STAGE_DIR/usr/bin/librequad" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/usr/lib/librequad${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m librequad.main "$@"
EOF
chmod 0755 "$STAGE_DIR/usr/bin/librequad"

# 3. Desktop entry, MIME associations (.cpc / .lquad.json / .lqproj), and icons
cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.desktop" \
   "$STAGE_DIR/usr/share/applications/org.librequad.LibreQuad.desktop"
chmod 0644 "$STAGE_DIR/usr/share/applications/org.librequad.LibreQuad.desktop"

cp "$REPO_ROOT/packaging/linux/org.librequad.LibreQuad.xml" \
   "$STAGE_DIR/usr/share/mime/packages/org.librequad.LibreQuad.xml"
chmod 0644 "$STAGE_DIR/usr/share/mime/packages/org.librequad.LibreQuad.xml"

cp "$REPO_ROOT/packaging/icons/librequad.svg" \
   "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps/librequad.svg"
chmod 0644 "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps/librequad.svg"

# Generate 256x256 PNG fallback icon via Pillow
PYTHONPATH="$REPO_ROOT/src" "$PY_BIN" - "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps/librequad.png" <<'PYEOF'
import sys
from PIL import Image, ImageDraw

out_png = sys.argv[1]
img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((12, 12, 244, 244), radius=42, fill=(15, 52, 96, 255), outline=(0, 229, 255, 255), width=6)
d.rounded_rectangle((40, 40, 216, 216), radius=10, outline=(224, 251, 252, 255), width=7)
for pos in (99, 157):
    d.line((pos, 44, pos, 212), fill=(0, 229, 255, 140), width=2)
    d.line((44, pos, 212, pos), fill=(0, 229, 255, 140), width=2)
d.polygon([(62, 152), (84, 124), (122, 130), (132, 164), (106, 192), (68, 184)], fill=(6, 214, 160, 105), outline=(6, 214, 160, 255))
d.ellipse((140, 64, 188, 112), fill=(255, 51, 102, 55), outline=(255, 51, 102, 255), width=5)
d.line((149, 88, 179, 88), fill=(255, 255, 255, 255), width=4)
d.line((164, 73, 164, 103), fill=(255, 255, 255, 255), width=4)
img.save(out_png, format="PNG")
PYEOF
chmod 0644 "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps/librequad.png"

# 4. Copyright & docs
cp "$REPO_ROOT/LICENSE" "$STAGE_DIR/usr/share/doc/librequad/copyright"
cp "$REPO_ROOT/README.md" "$STAGE_DIR/usr/share/doc/librequad/README.md"
if [ -f "$REPO_ROOT/docs/USER_MANUAL.md" ]; then
    cp "$REPO_ROOT/docs/USER_MANUAL.md" "$STAGE_DIR/usr/share/doc/librequad/USER_MANUAL.md"
fi
if [ -f "$REPO_ROOT/docs/SPREADSHEET_GUIDE.md" ]; then
    cp "$REPO_ROOT/docs/SPREADSHEET_GUIDE.md" "$STAGE_DIR/usr/share/doc/librequad/SPREADSHEET_GUIDE.md"
fi

INSTALLED_KB="$(du -sk "$STAGE_DIR/usr" | awk '{print $1}')"

# 5. DEBIAN control & postinst/postrm hooks
cat > "$STAGE_DIR/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: science
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_KB}
Depends: python3 (>= 3.11), python3-numpy, python3-pil, python3-pyside6.qtwidgets | python3-pyqt6 | python3-pyqt5
Recommends: python3-sklearn, libreoffice-calc
Maintainer: LibreQuad Contributors <opensource@librequad.org>
Homepage: https://github.com/GatoDulc3/LibreQuad
Description: Free/Libre benthic photoquadrat ecological analysis software
 LibreQuad is a modern, 100% offline desktop replacement for CPCe (Coral Point
 Count with Excel extensions) under GNU GPLv3. It provides bidirectional .cpc
 and .txt compatibility, a 3-Domain Ecological Model (Biotic / Substrate / TWS),
 4-corner perspective homography, planar areas, RAW & GoPro lens correction,
 inter-observer Cohen's Kappa, permanent quadrat time-series, and native exports
 to LibreOffice Calc (.ods) and R (vegan / tidyverse).
EOF

cat > "$STAGE_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
    update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 0755 "$STAGE_DIR/DEBIAN/postinst"

cat > "$STAGE_DIR/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
    update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 0755 "$STAGE_DIR/DEBIAN/postrm"

# 6. Build .deb archive with root ownership
dpkg-deb --build --root-owner-group "$STAGE_DIR" "$DEB_PATH"
echo "Built Debian/Ubuntu installer: $DEB_PATH"
