# -*- mode: python ; coding: utf-8 -*-
"""Cross-platform PyInstaller specification for LibreQuad (Linux, Windows .exe, and macOS .app)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parent.parent
SRC_DIR = REPO_ROOT / "src"

datas = [
    (str(SRC_DIR / "librequad" / "i18n" / "es.json"), "librequad/i18n"),
    (str(SRC_DIR / "librequad" / "i18n" / "en.json"), "librequad/i18n"),
    (str(REPO_ROOT / "packaging" / "icons" / "librequad.svg"), "librequad/icons"),
]

hiddenimports = [
    "librequad.core.hotkeys",
    "librequad.core.multivariate",
    "librequad.plugins",
    "librequad.plugins.base",
    "librequad.plugins.ai_assistant",
    "librequad.ui.theme",
    "librequad.ui.hotkey_edit",
    "librequad.ui.dialogs.ai_dialog",
    "librequad.ui.dialogs.multivariate_dialog",
]

# Optionally bundle [ai] extras when LIBREQUAD_BUNDLE_AI=1
if os.environ.get("LIBREQUAD_BUNDLE_AI") == "1":
    hiddenimports.extend(["sklearn", "sklearn.ensemble", "sklearn.tree"])

excludes = ["tkinter", "matplotlib", "scipy.spatial.cKDTree"]
if os.environ.get("LIBREQUAD_BUNDLE_AI") != "1":
    excludes.extend(["torch", "tensorflow"])

a = Analysis(
    [str(SRC_DIR / "librequad" / "main.py")],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LibreQuad",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LibreQuad",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="LibreQuad.app",
        bundle_identifier="org.librequad.LibreQuad",
        info_plist={
            "CFBundleName": "LibreQuad",
            "CFBundleDisplayName": "LibreQuad",
            "CFBundleShortVersionString": "0.2.0",
            "CFBundleVersion": "0.2.0",
            "NSHighResolutionCapable": True,
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "CPCe Photoquadrat Annotation",
                    "CFBundleTypeExtensions": ["cpc", "CPC"],
                    "CFBundleTypeRole": "Editor",
                },
                {
                    "CFBundleTypeName": "LibreQuad Native Photoquadrat",
                    "CFBundleTypeExtensions": ["json", "lqproj"],
                    "CFBundleTypeRole": "Editor",
                },
            ],
        },
    )
