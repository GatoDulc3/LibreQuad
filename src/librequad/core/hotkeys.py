"""Sequential hotkey auto-assignment (1..9, 0, Shift+1..0, Alt+1..0) and normalization."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from librequad.core.models import TaxonomyCatalog

DIGITS_1_TO_0: tuple[str, ...] = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0")

SEQUENTIAL_HOTKEYS: tuple[str, ...] = (
    *DIGITS_1_TO_0,
    *(f"Shift+{d}" for d in DIGITS_1_TO_0),
    *(f"Alt+{d}" for d in DIGITS_1_TO_0),
    *(f"Shift+Alt+{d}" for d in DIGITS_1_TO_0),
)

_FKEYS: frozenset[str] = frozenset(f"F{i}" for i in range(1, 13))

# Shifted top-row symbol fallbacks across Spanish (ES), Latin-American (LatAm), and US keyboards
# Used when nativeScanCode is unavailable (e.g., synthetic key events or non-evdev platforms).
SHIFTED_SYMBOL_TO_DIGIT: dict[str, str] = {
    "!": "1",
    '"': "2",
    "@": "2",
    "·": "3",
    "#": "3",
    "$": "4",
    "%": "5",
    "&": "6",
    "^": "6",
    "/": "7",
    "(": "8",
    ")": "9",
    "=": "0",
}

# Linux XKB / Wayland / X11 evdev hardware scancodes for physical top-row keys 1..9, 0
LINUX_SCANCODE_TO_DIGIT: dict[int, str] = {
    10: "1",
    11: "2",
    12: "3",
    13: "4",
    14: "5",
    15: "6",
    16: "7",
    17: "8",
    18: "9",
    19: "0",
}


def normalize_hotkey(raw: str) -> str:
    """Normalize a hotkey string (e.g. 'shift + 1', 'Mayús+2', 'alt+0', 'u') into canonical form."""
    txt = raw.strip()
    if not txt:
        return ""

    # Single character shortcut
    if len(txt) == 1:
        if txt in SHIFTED_SYMBOL_TO_DIGIT:
            return f"Shift+{SHIFTED_SYMBOL_TO_DIGIT[txt]}"
        return txt.upper()

    parts = [p.strip() for p in txt.replace("-", "+").split("+") if p.strip()]
    if not parts:
        return ""

    has_shift = False
    has_alt = False
    key_token = ""

    for idx, token in enumerate(parts):
        low = token.lower()
        if idx < len(parts) - 1 and low in ("shift", "mayus", "mayús", "shft", "s"):
            has_shift = True
        elif idx < len(parts) - 1 and low in ("alt", "option", "opt", "a"):
            has_alt = True
        elif idx < len(parts) - 1 and low in ("ctrl", "control", "cmd", "meta"):
            # Reserved for application-level shortcuts (Ctrl+S, Ctrl+Z, Ctrl+K, etc.)
            return ""
        else:
            key_token = token

    if not key_token:
        return ""

    up_key = key_token.upper()
    if len(up_key) == 1 and up_key in SHIFTED_SYMBOL_TO_DIGIT:
        has_shift = True
        up_key = SHIFTED_SYMBOL_TO_DIGIT[up_key]

    if not (
        (len(up_key) == 1 and up_key.isalnum())
        or up_key in _FKEYS
    ):
        return ""

    mods: list[str] = []
    if has_shift:
        mods.append("Shift")
    if has_alt:
        mods.append("Alt")
    mods.append(up_key)
    return "+".join(mods)


def next_available_hotkey(existing_hotkeys: Iterable[str]) -> str:
    """Return the first unused hotkey from the canonical sequence (1..0, Shift+1..0, Alt+1..0, ...)."""
    used = {normalize_hotkey(h).upper() for h in existing_hotkeys if normalize_hotkey(h)}
    for candidate in SEQUENTIAL_HOTKEYS:
        if candidate.upper() not in used:
            return candidate
    return ""


def auto_assign_catalog_hotkeys(
    catalog: TaxonomyCatalog,
    *,
    overwrite: bool = False,
    biotic_only: bool = False,
) -> int:
    """Assign sequential hotkeys (1..9, 0, Shift+1..0, Alt+1..0) in subcategory order.

    Returns the number of subcategories that received a hotkey.
    """
    from librequad.core.models import EcologicalDomain

    if overwrite:
        for sub in catalog.subcategories:
            sub.hotkey = ""

    used: set[str] = {
        normalize_hotkey(s.hotkey).upper()
        for s in catalog.subcategories
        if not overwrite and normalize_hotkey(s.hotkey)
    }

    assigned_count = 0
    slot_iter = (slot for slot in SEQUENTIAL_HOTKEYS if slot.upper() not in used)

    for sub in catalog.subcategories:
        if biotic_only and catalog.domain_of(sub.code) != EcologicalDomain.BIOTIC:
            if overwrite:
                sub.hotkey = ""
            continue
        if not overwrite and normalize_hotkey(sub.hotkey):
            sub.hotkey = normalize_hotkey(sub.hotkey)
            continue
        nxt = next(slot_iter, "")
        if not nxt:
            break
        sub.hotkey = nxt
        used.add(nxt.upper())
        assigned_count += 1

    return assigned_count
