"""Layout-aware Qt hotkey decoder and interactive HotkeyCaptureEdit widget."""

from __future__ import annotations

import sys

from librequad.core.hotkeys import (
    LINUX_SCANCODE_TO_DIGIT,
    SHIFTED_SYMBOL_TO_DIGIT,
    normalize_hotkey,
)
from librequad.i18n import tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, Signal, qenum

_MODIFIER_ONLY_KEYS: set[str] = {
    "Key_Shift",
    "Key_Control",
    "Key_Alt",
    "Key_AltGr",
    "Key_Meta",
    "Key_CapsLock",
    "Key_NumLock",
}


def _qval(val: object) -> int:
    return int(getattr(val, "value", val))  # type: ignore[arg-type]


def hotkey_from_key_event(event: QtGui.QKeyEvent) -> str:
    """Decode a QKeyEvent into canonical hotkey notation (e.g. '1', 'Shift+1', 'Alt+2', 'U', 'F1').

    Works across Spanish (ES), Latin-American (LatAm), and English (US/UK) layouts by combining
    Qt key codes, Linux XKB hardware top-row scancodes, and shifted symbol fallbacks.
    Returns '' if the event is a reserved Ctrl/Meta shortcut, modifier-only, or non-hotkey key.
    """
    key = _qval(event.key())
    for mod_name in _MODIFIER_ONLY_KEYS:
        try:
            if key == _qval(qenum(QtCore.Qt, "Key", mod_name)):
                return ""
        except AttributeError:
            continue

    mods = event.modifiers()
    ctrl_mod = qenum(QtCore.Qt, "KeyboardModifier", "ControlModifier")
    meta_mod = qenum(QtCore.Qt, "KeyboardModifier", "MetaModifier")
    shift_mod = qenum(QtCore.Qt, "KeyboardModifier", "ShiftModifier")
    alt_mod = qenum(QtCore.Qt, "KeyboardModifier", "AltModifier")

    if bool(mods & ctrl_mod) or bool(mods & meta_mod):
        return ""

    has_shift = bool(mods & shift_mod)
    has_alt = bool(mods & alt_mod)

    key_0 = _qval(qenum(QtCore.Qt, "Key", "Key_0"))
    key_9 = _qval(qenum(QtCore.Qt, "Key", "Key_9"))
    key_a = _qval(qenum(QtCore.Qt, "Key", "Key_A"))
    key_z = _qval(qenum(QtCore.Qt, "Key", "Key_Z"))
    key_f1 = _qval(qenum(QtCore.Qt, "Key", "Key_F1"))
    key_f12 = _qval(qenum(QtCore.Qt, "Key", "Key_F12"))

    base_key = ""
    scancode = int(event.nativeScanCode()) if hasattr(event, "nativeScanCode") else 0

    # 1. Direct digit key code (0..9)
    if key_0 <= key <= key_9:
        base_key = chr(key)
    # 2. Physical top-row 1..9, 0 key via Linux XKB/Wayland/X11 evdev scancode (layout-independent!)
    elif sys.platform.startswith("linux") and scancode in LINUX_SCANCODE_TO_DIGIT:
        base_key = LINUX_SCANCODE_TO_DIGIT[scancode]
    # 3. Direct letter A..Z
    elif key_a <= key <= key_z:
        base_key = chr(key)
    # 4. Direct function key F1..F12
    elif key_f1 <= key <= key_f12:
        base_key = f"F{key - key_f1 + 1}"
    else:
        # 5. Shifted top-row symbol fallback (Windows/macOS or synthetic QKeyEvent)
        txt = event.text().strip()
        if len(txt) == 1 and txt in SHIFTED_SYMBOL_TO_DIGIT:
            # Unmodified '/' is reserved for focusing quick search
            if txt == "/" and not has_shift:
                return ""
            base_key = SHIFTED_SYMBOL_TO_DIGIT[txt]
            has_shift = True

    if not base_key:
        return ""

    parts: list[str] = []
    if has_shift:
        parts.append("Shift")
    if has_alt:
        parts.append("Alt")
    parts.append(base_key)
    return "+".join(parts)


class HotkeyCaptureEdit(QtWidgets.QLineEdit):
    """Interactive table cell widget that captures pressed key combos (e.g. 1..0, Shift+1, Alt+2, U)."""

    hotkeyChanged = Signal(str)

    def __init__(self, initial_hotkey: str = "", parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setClearButtonEnabled(True)
        self.setAlignment(qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
        self.setPlaceholderText(tr("tax_dlg.hotkey_placeholder"))
        self.setToolTip(tr("tax_dlg.hotkey_tip"))
        self.set_hotkey(initial_hotkey)
        self.textChanged.connect(self._on_text_cleared)

    def hotkey(self) -> str:
        return normalize_hotkey(self.text())

    def set_hotkey(self, value: str) -> None:
        norm = normalize_hotkey(value)
        self.blockSignals(True)
        self.setText(norm)
        self.blockSignals(False)

    def _on_text_cleared(self, txt: str) -> None:
        if not txt.strip():
            self.hotkeyChanged.emit("")

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        key_bs = _qval(qenum(QtCore.Qt, "Key", "Key_Backspace"))
        key_del = _qval(qenum(QtCore.Qt, "Key", "Key_Delete"))
        key_esc = _qval(qenum(QtCore.Qt, "Key", "Key_Escape"))
        key_tab = _qval(qenum(QtCore.Qt, "Key", "Key_Tab"))
        key_backtab = _qval(qenum(QtCore.Qt, "Key", "Key_Backtab"))

        k = _qval(event.key())
        if k in (key_tab, key_backtab):
            super().keyPressEvent(event)
            return
        if k == key_esc:
            self.clearFocus()
            event.accept()
            return
        if k in (key_bs, key_del):
            self.set_hotkey("")
            self.hotkeyChanged.emit("")
            event.accept()
            return

        captured = hotkey_from_key_event(event)
        if captured:
            self.set_hotkey(captured)
            self.hotkeyChanged.emit(captured)
            event.accept()
            return
        event.accept()
