"""Entry point for LibreQuad (Desktop Qt GUI + CLI info mode)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from librequad import __version__
from librequad.i18n import set_language, tr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="librequad", description="LibreQuad benthic photoquadrat software")
    parser.add_argument("path", nargs="?", default=None, help="Optional photoquadrat image, .cpc, .lquad.json, or folder")
    parser.add_argument("--version", action="version", version=f"LibreQuad {__version__}")
    parser.add_argument(
        "--lang",
        choices=("es", "en"),
        default=None,
        help="UI language override (es / en)",
    )
    parser.add_argument("--no-ai", action="store_true", help="Run strictly without loading the optional AI plugin")
    parser.add_argument("--info", action="store_true", help="Print core initialization status and exit without GUI")
    args = parser.parse_args(argv)

    if args.lang is not None:
        set_language(args.lang)
    if args.info:
        print(tr("cli.info", version=__version__))
        return 0

    from librequad.ui.main_window import LibreQuadMainWindow
    from librequad.ui.qt_compat import QtGui, QtWidgets, exec_qt

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("LibreQuad")
    app.setApplicationVersion(__version__)

    for icon_cand in (
        Path(__file__).resolve().parent / "icons" / "librequad.svg",
        Path(__file__).resolve().parents[2] / "packaging" / "icons" / "librequad.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/librequad.svg"),
    ):
        if icon_cand.is_file():
            app.setWindowIcon(QtGui.QIcon(str(icon_cand)))
            break

    win = LibreQuadMainWindow(
        initial_path=args.path,
        enable_ai_plugin=not args.no_ai,
        persist_settings=True,
        lang_override=args.lang,
    )
    win.show()
    return exec_qt(app)


if __name__ == "__main__":
    sys.exit(main())
