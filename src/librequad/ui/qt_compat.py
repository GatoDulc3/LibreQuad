"""Unified Qt6/Qt5 compatibility layer supporting PySide6, PyQt6, and PyQt5 seamlessly."""

from __future__ import annotations

from typing import Any

import numpy as np

QT_BACKEND = ""

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Signal, Slot
    from PySide6.QtGui import QAction

    QT_BACKEND = "PySide6"
except ImportError:
    try:
        from PyQt6 import QtCore, QtGui, QtWidgets  # type: ignore[no-redef]
        from PyQt6.QtCore import pyqtSignal as Signal  # type: ignore[assignment]
        from PyQt6.QtCore import pyqtSlot as Slot  # type: ignore[assignment]
        from PyQt6.QtGui import QAction  # type: ignore[assignment]

        QT_BACKEND = "PyQt6"
    except ImportError:
        from PyQt5 import QtCore, QtGui, QtWidgets  # type: ignore[no-redef]
        from PyQt5.QtCore import pyqtSignal as Signal  # type: ignore[assignment]
        from PyQt5.QtCore import pyqtSlot as Slot  # type: ignore[assignment]
        from PyQt5.QtWidgets import QAction  # type: ignore[assignment]

        QT_BACKEND = "PyQt5"


def qenum(cls: Any, group: str, name: str) -> Any:
    """Resolve Qt enums identically across PySide6, PyQt6 (scoped), and PyQt5 (unscoped)."""
    scope = getattr(cls, group, cls)
    if hasattr(scope, name):
        return getattr(scope, name)
    return getattr(cls, name)


def rgb_array_to_qimage(rgb: np.ndarray) -> QtGui.QImage:
    """Convert an (H, W, 3) uint8 RGB NumPy array into a detached QImage safely."""
    arr = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = arr.shape
    bytes_per_line = 3 * w
    fmt = qenum(QtGui.QImage, "Format", "Format_RGB888")
    qimg = QtGui.QImage(arr.data, w, h, bytes_per_line, fmt)
    return qimg.copy()


def rgb_array_to_qpixmap(rgb: np.ndarray) -> QtGui.QPixmap:
    """Convert an (H, W, 3) uint8 RGB NumPy array into a QPixmap."""
    return QtGui.QPixmap.fromImage(rgb_array_to_qimage(rgb))


def exec_qt(obj: Any) -> int:
    """Call .exec() on Qt6/PySide6 or .exec_() fallback on older Qt5 bindings."""
    fn = getattr(obj, "exec", None) or getattr(obj, "exec_")
    return int(fn())


__all__ = [
    "QT_BACKEND",
    "QAction",
    "QtCore",
    "QtGui",
    "QtWidgets",
    "Signal",
    "Slot",
    "exec_qt",
    "qenum",
    "rgb_array_to_qimage",
    "rgb_array_to_qpixmap",
]
