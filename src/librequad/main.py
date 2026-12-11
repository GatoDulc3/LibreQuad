"""Entry point for LibreQuad."""

from __future__ import annotations

import argparse
import sys

from librequad import __version__
from librequad.i18n import set_language, tr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="librequad", description="LibreQuad benthic photoquadrat software")
    parser.add_argument("--version", action="version", version=f"LibreQuad {__version__}")
    parser.add_argument("--lang", choices=("es", "en"), default="es", help="UI language (es / en)")
    args = parser.parse_args(argv)

    set_language(args.lang)
    print(tr("cli.info", version=__version__))
    return 0


if __name__ == "__main__":
    sys.exit(main())
