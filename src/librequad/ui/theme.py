"""Modern studio theme (Marine Dark & Clean Light) and HiDPI vector icon engine for LibreQuad."""

from __future__ import annotations

from dataclasses import dataclass

from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, qenum


@dataclass(frozen=True)
class ThemePalette:
    name: str  # "dark" | "light"
    bg_window: str
    bg_panel: str
    bg_elevated: str
    bg_input: str
    bg_hover: str
    bg_selected: str
    bg_canvas: str
    border: str
    border_subtle: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    icon_fg: str
    domain_biotic: str
    domain_substrate: str
    domain_tws: str
    success: str
    warning: str


DARK_MARINE_PALETTE = ThemePalette(
    name="dark",
    bg_window="#0F172A",
    bg_panel="#141E30",
    bg_elevated="#1E293B",
    bg_input="#0B1324",
    bg_hover="#263449",
    bg_selected="#163A5F",
    bg_canvas="#090E1A",
    border="#293548",
    border_subtle="#1E293B",
    text_primary="#E2E8F0",
    text_secondary="#94A3B8",
    text_muted="#64748B",
    accent="#38BDF8",
    accent_hover="#0EA5E9",
    accent_soft="#132F4C",
    accent_text="#08101D",
    icon_fg="#CBD5E1",
    domain_biotic="#34D399",
    domain_substrate="#FBBF24",
    domain_tws="#F87171",
    success="#10B981",
    warning="#F59E0B",
)

LIGHT_LAB_PALETTE = ThemePalette(
    name="light",
    bg_window="#F1F5F9",
    bg_panel="#FFFFFF",
    bg_elevated="#F8FAFC",
    bg_input="#FFFFFF",
    bg_hover="#E2E8F0",
    bg_selected="#E0F2FE",
    bg_canvas="#111827",
    border="#CBD5E1",
    border_subtle="#E2E8F0",
    text_primary="#0F172A",
    text_secondary="#475569",
    text_muted="#64748B",
    accent="#0284C7",
    accent_hover="#0369A1",
    accent_soft="#E0F2FE",
    accent_text="#FFFFFF",
    icon_fg="#334155",
    domain_biotic="#059669",
    domain_substrate="#D97706",
    domain_tws="#DC2626",
    success="#059669",
    warning="#D97706",
)


def get_palette(theme_name: str) -> ThemePalette:
    return LIGHT_LAB_PALETTE if theme_name == "light" else DARK_MARINE_PALETTE


def build_stylesheet(p: ThemePalette) -> str:
    """Generate a cohesive, zero-clutter Qt stylesheet for MainWindow, Docks, Menus, Tabs, and Dialogs."""
    return f"""
    QMainWindow, QDialog {{
        background-color: {p.bg_window};
        color: {p.text_primary};
    }}
    QWidget {{
        color: {p.text_primary};
        font-size: 12px;
    }}
    QMainWindow::separator {{
        background-color: {p.bg_window};
        width: 4px;
        height: 4px;
    }}
    QMainWindow::separator:hover {{
        background-color: {p.accent};
    }}

    /* Menu Bar & Menus */
    QMenuBar {{
        background-color: {p.bg_window};
        color: {p.text_primary};
        border-bottom: 1px solid {p.border};
        padding: 2px 6px;
        font-weight: 500;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 5px 10px;
        border-radius: 5px;
    }}
    QMenuBar::item:selected {{
        background-color: {p.bg_hover};
    }}
    QMenu {{
        background-color: {p.bg_panel};
        color: {p.text_primary};
        border: 1px solid {p.border};
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 26px 6px 12px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background-color: {p.bg_selected};
        color: {p.accent};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}

    /* Main Toolbar */
    QToolBar {{
        background-color: {p.bg_panel};
        border-bottom: 1px solid {p.border};
        border-top: none;
        padding: 3px 3px;
        spacing: 1px;
    }}
    QToolBar::separator {{
        background-color: {p.border};
        width: 1px;
        margin: 5px 3px;
    }}
    QToolButton {{
        background-color: transparent;
        color: {p.text_primary};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px 3px;
        font-weight: 500;
    }}
    QToolButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.border};
    }}
    QToolButton:pressed {{
        background-color: {p.bg_selected};
    }}
    QToolButton:checked {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border: 1px solid {p.accent};
        font-weight: 600;
    }}

    /* Dock Widgets */
    QDockWidget {{
        background-color: {p.bg_panel};
        color: {p.text_primary};
        font-weight: 600;
        titlebar-close-icon: none;
        titlebar-normal-icon: none;
    }}
    QDockWidget::title {{
        background-color: {p.bg_elevated};
        color: {p.text_primary};
        text-align: left;
        padding: 6px 10px;
        border-top: 1px solid {p.border};
        border-bottom: 1px solid {p.border};
        font-weight: 600;
    }}

    /* Buttons */
    QPushButton {{
        background-color: {p.bg_elevated};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 5px 10px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.accent};
    }}
    QPushButton:pressed {{
        background-color: {p.bg_selected};
    }}
    QPushButton:default {{
        background-color: {p.accent};
        color: {p.accent_text};
        border-color: {p.accent};
        font-weight: 600;
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        border-color: {p.border_subtle};
    }}

    /* Inputs, SpinBoxes, Combos */
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 4px 8px;
        selection-background-color: {p.accent};
        selection-color: {p.accent_text};
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 1px solid {p.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 18px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_panel};
        color: {p.text_primary};
        border: 1px solid {p.border};
        selection-background-color: {p.bg_selected};
        selection-color: {p.accent};
    }}

    /* Tree, List & Table Views */
    QTreeWidget, QListWidget, QTableWidget {{
        background-color: {p.bg_input};
        alternate-background-color: {p.bg_panel};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        outline: none;
    }}
    QTreeWidget::item, QListWidget::item {{
        padding: 3px 4px;
        border-radius: 3px;
    }}
    QTreeWidget::item:hover, QListWidget::item:hover {{
        background-color: {p.bg_hover};
    }}
    QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {{
        background-color: {p.bg_selected};
        color: {p.text_primary};
    }}
    QHeaderView::section, QTableCornerButton::section {{
        background-color: {p.bg_elevated};
        color: {p.text_secondary};
        border: none;
        border-bottom: 1px solid {p.border};
        border-right: 1px solid {p.border_subtle};
        padding: 4px 6px;
        font-weight: 600;
        font-size: 11px;
    }}

    /* Tabs */
    QTabWidget::pane {{
        background-color: {p.bg_panel};
        border: 1px solid {p.border};
        border-radius: 6px;
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {p.bg_elevated};
        color: {p.text_secondary};
        border: 1px solid {p.border};
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 5px 14px;
        margin-right: 2px;
        font-weight: 600;
    }}
    QTabBar::tab:hover {{
        color: {p.text_primary};
        background-color: {p.bg_hover};
    }}
    QTabBar::tab:selected {{
        background-color: {p.bg_panel};
        color: {p.accent};
        border-bottom: 2px solid {p.accent};
    }}

    /* GroupBox */
    QGroupBox {{
        background-color: {p.bg_panel};
        border: 1px solid {p.border};
        border-radius: 6px;
        margin-top: 10px;
        padding-top: 8px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 4px;
        color: {p.text_secondary};
    }}

    /* Sliders */
    QSlider::groove:horizontal {{
        border: none;
        height: 4px;
        background: {p.bg_elevated};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p.accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p.text_primary};
        border: 2px solid {p.accent};
        width: 12px;
        height: 12px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{
        background: {p.accent};
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: {p.bg_elevated};
        border: 1px solid {p.border};
        border-radius: 4px;
        height: 7px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: {p.accent};
        border-radius: 3px;
    }}

    /* Checkboxes */
    QCheckBox {{
        spacing: 6px;
        color: {p.text_primary};
        background: transparent;
    }}
    QCheckBox::indicator {{
        width: 14px;
        height: 14px;
        border-radius: 3px;
        border: 1px solid {p.text_muted};
        background-color: {p.bg_input};
    }}
    QCheckBox::indicator:hover {{
        border-color: {p.accent};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p.accent};
        border-color: {p.accent};
    }}
    QCheckBox::indicator:disabled {{
        background-color: {p.bg_panel};
        border-color: {p.border};
    }}

    /* ScrollArea & ScrollBars */
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border};
        min-height: 24px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.border};
        min-width: 24px;
        border-radius: 4px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}

    /* Status Bar */
    QStatusBar {{
        background-color: {p.bg_window};
        color: {p.text_secondary};
        border-top: 1px solid {p.border};
        padding: 2px 6px;
    }}
    QStatusBar::item {{
        border: none;
    }}
    """


def make_vector_icon(kind: str, color_hex: str = "#CBD5E1", accent_hex: str = "#38BDF8", size: int = 18) -> QtGui.QIcon:
    """Render crisp antialiased vector icons via QPainter with zero external dependencies."""
    pix = QtGui.QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2.0)
    pix.fill(QtGui.QColor(0, 0, 0, 0))

    painter = QtGui.QPainter(pix)
    painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)

    fg = QtGui.QColor(color_hex)
    ac = QtGui.QColor(accent_hex)

    pen = QtGui.QPen(fg, 1.55)
    pen.setCapStyle(qenum(QtCore.Qt, "PenCapStyle", "RoundCap"))
    pen.setJoinStyle(qenum(QtCore.Qt, "PenJoinStyle", "RoundJoin"))
    ac_pen = QtGui.QPen(ac, 1.65)
    ac_pen.setCapStyle(qenum(QtCore.Qt, "PenCapStyle", "RoundCap"))
    ac_pen.setJoinStyle(qenum(QtCore.Qt, "PenJoinStyle", "RoundJoin"))

    painter.setPen(pen)
    no_brush = QtGui.QBrush(QtGui.QColor(0, 0, 0, 0))
    painter.setBrush(no_brush)

    if kind == "open":
        painter.drawRoundedRect(QtCore.QRectF(2.5, 3.5, 13.0, 11.0), 2.0, 2.0)
        painter.setPen(ac_pen)
        painter.drawEllipse(QtCore.QPointF(6.2, 7.2), 1.3, 1.3)
        path = QtGui.QPainterPath(QtCore.QPointF(3.5, 12.8))
        path.lineTo(7.5, 9.5)
        path.lineTo(10.5, 11.8)
        path.lineTo(12.8, 9.8)
        path.lineTo(14.5, 12.8)
        painter.drawPath(path)

    elif kind == "folder":
        path = QtGui.QPainterPath(QtCore.QPointF(2.2, 5.0))
        path.lineTo(7.0, 5.0)
        path.lineTo(8.6, 6.8)
        path.lineTo(15.8, 6.8)
        path.lineTo(15.8, 14.2)
        path.lineTo(2.2, 14.2)
        path.closeSubpath()
        painter.drawPath(path)

    elif kind == "save":
        painter.drawRoundedRect(QtCore.QRectF(3.0, 2.8, 12.0, 12.4), 1.8, 1.8)
        painter.drawRect(QtCore.QRectF(5.5, 2.8, 6.5, 4.0))
        painter.setPen(ac_pen)
        painter.drawRoundedRect(QtCore.QRectF(5.2, 9.5, 7.6, 5.7), 1.0, 1.0)

    elif kind == "export":
        painter.drawRoundedRect(QtCore.QRectF(2.8, 6.5, 10.5, 8.7), 1.8, 1.8)
        painter.setPen(ac_pen)
        painter.drawLine(QtCore.QPointF(8.5, 11.0), QtCore.QPointF(15.2, 3.2))
        painter.drawLine(QtCore.QPointF(11.2, 3.2), QtCore.QPointF(15.2, 3.2))
        painter.drawLine(QtCore.QPointF(15.2, 3.2), QtCore.QPointF(15.2, 7.2))

    elif kind == "sampling":
        painter.drawRoundedRect(QtCore.QRectF(2.5, 2.5, 13.0, 13.0), 2.0, 2.0)
        painter.setPen(ac_pen)
        painter.setBrush(QtGui.QBrush(ac))
        for cx, cy in ((6.0, 6.0), (12.0, 6.5), (8.8, 9.5), (5.8, 12.4), (12.2, 12.0)):
            painter.drawEllipse(QtCore.QPointF(cx, cy), 1.15, 1.15)

    elif kind == "taxonomy":
        painter.drawLine(QtCore.QPointF(4.2, 4.0), QtCore.QPointF(4.2, 13.5))
        painter.drawLine(QtCore.QPointF(4.2, 8.5), QtCore.QPointF(8.2, 8.5))
        painter.drawLine(QtCore.QPointF(4.2, 13.5), QtCore.QPointF(8.2, 13.5))
        painter.setPen(ac_pen)
        painter.setBrush(QtGui.QBrush(ac))
        painter.drawRoundedRect(QtCore.QRectF(8.5, 2.8, 6.5, 2.6), 1.0, 1.0)
        painter.setBrush(no_brush)
        painter.drawRoundedRect(QtCore.QRectF(8.5, 7.2, 6.5, 2.6), 1.0, 1.0)
        painter.drawRoundedRect(QtCore.QRectF(8.5, 12.2, 6.5, 2.6), 1.0, 1.0)

    elif kind == "stats":
        painter.drawLine(QtCore.QPointF(2.5, 14.8), QtCore.QPointF(15.5, 14.8))
        painter.drawRect(QtCore.QRectF(3.8, 10.0, 2.3, 4.8))
        painter.drawRect(QtCore.QRectF(7.8, 7.2, 2.3, 7.6))
        painter.setPen(ac_pen)
        painter.drawRect(QtCore.QRectF(11.8, 4.2, 2.3, 10.6))

    elif kind == "multivariate":
        painter.drawLine(QtCore.QPointF(3.0, 14.8), QtCore.QPointF(15.2, 14.8))
        painter.drawLine(QtCore.QPointF(3.0, 3.0), QtCore.QPointF(3.0, 14.8))
        painter.setPen(ac_pen)
        painter.drawLine(QtCore.QPointF(4.2, 13.5), QtCore.QPointF(14.2, 4.2))
        painter.drawLine(QtCore.QPointF(11.5, 4.2), QtCore.QPointF(14.2, 4.2))
        painter.drawLine(QtCore.QPointF(14.2, 4.2), QtCore.QPointF(14.2, 6.9))
        painter.setBrush(QtGui.QBrush(ac))
        for cx, cy in ((6.2, 6.4), (7.6, 11.4), (11.8, 10.0)):
            painter.drawEllipse(QtCore.QPointF(cx, cy), 1.15, 1.15)

    elif kind == "pan":
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(4.5, 3.0),
                QtCore.QPointF(4.5, 13.5),
                QtCore.QPointF(7.6, 10.8),
                QtCore.QPointF(10.0, 15.0),
                QtCore.QPointF(11.6, 14.2),
                QtCore.QPointF(9.3, 10.0),
                QtCore.QPointF(13.2, 9.8),
            ]
        )
        painter.setPen(ac_pen)
        painter.drawPolygon(poly)

    elif kind == "bounds":
        dash_pen = QtGui.QPen(ac, 1.6)
        dash_pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))
        painter.setPen(dash_pen)
        painter.drawRect(QtCore.QRectF(3.2, 3.2, 11.6, 11.6))

    elif kind == "calibrate":
        painter.drawRoundedRect(QtCore.QRectF(2.2, 6.2, 13.6, 5.6), 1.4, 1.4)
        painter.setPen(ac_pen)
        for x in (5.2, 8.0, 10.8, 13.2):
            h = 3.2 if x in (5.2, 10.8) else 2.1
            painter.drawLine(QtCore.QPointF(x, 6.4), QtCore.QPointF(x, 6.4 + h))

    elif kind == "shapes":
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(4.2, 4.5),
                QtCore.QPointF(13.5, 3.5),
                QtCore.QPointF(14.8, 12.2),
                QtCore.QPointF(6.5, 14.5),
                QtCore.QPointF(2.8, 9.8),
            ]
        )
        painter.setPen(ac_pen)
        painter.drawPolygon(poly)

    elif kind == "ai":
        painter.setPen(ac_pen)
        path = QtGui.QPainterPath(QtCore.QPointF(9.0, 2.2))
        path.lineTo(10.6, 7.2)
        path.lineTo(15.6, 9.0)
        path.lineTo(10.6, 10.8)
        path.lineTo(9.0, 15.8)
        path.lineTo(7.4, 10.8)
        path.lineTo(2.4, 9.0)
        path.lineTo(7.4, 7.2)
        path.closeSubpath()
        painter.drawPath(path)

    elif kind == "fit":
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            cx = 9.0 - sx * 5.8
            cy = 9.0 - sy * 5.8
            painter.drawLine(QtCore.QPointF(cx, cy), QtCore.QPointF(cx + sx * 3.2, cy))
            painter.drawLine(QtCore.QPointF(cx, cy), QtCore.QPointF(cx, cy + sy * 3.2))
        painter.setPen(ac_pen)
        painter.drawRect(QtCore.QRectF(6.0, 6.0, 6.0, 6.0))

    elif kind == "grid":
        painter.drawRoundedRect(QtCore.QRectF(2.8, 2.8, 12.4, 12.4), 1.6, 1.6)
        painter.setPen(ac_pen)
        painter.drawLine(QtCore.QPointF(7.0, 3.0), QtCore.QPointF(7.0, 15.0))
        painter.drawLine(QtCore.QPointF(11.0, 3.0), QtCore.QPointF(11.0, 15.0))
        painter.drawLine(QtCore.QPointF(3.0, 7.0), QtCore.QPointF(15.0, 7.0))
        painter.drawLine(QtCore.QPointF(3.0, 11.0), QtCore.QPointF(15.0, 11.0))

    elif kind == "prev":
        painter.drawLine(QtCore.QPointF(11.5, 4.0), QtCore.QPointF(6.2, 9.0))
        painter.drawLine(QtCore.QPointF(6.2, 9.0), QtCore.QPointF(11.5, 14.0))

    elif kind == "next":
        painter.drawLine(QtCore.QPointF(6.5, 4.0), QtCore.QPointF(11.8, 9.0))
        painter.drawLine(QtCore.QPointF(11.8, 9.0), QtCore.QPointF(6.5, 14.0))

    elif kind == "demo":
        painter.setPen(ac_pen)
        for y0 in (7.0, 11.2):
            path = QtGui.QPainterPath(QtCore.QPointF(2.5, y0))
            path.cubicTo(5.5, y0 - 2.6, 7.5, y0 + 2.6, 10.2, y0)
            path.cubicTo(12.2, y0 - 2.0, 13.8, y0 + 2.0, 15.5, y0)
            painter.drawPath(path)

    elif kind == "theme":
        painter.setPen(ac_pen)
        painter.drawEllipse(QtCore.QPointF(9.0, 9.0), 4.2, 4.2)
        for dx, dy in ((0, -6.5), (0, 6.5), (-6.5, 0), (6.5, 0), (4.6, -4.6), (-4.6, 4.6), (-4.6, -4.6), (4.6, 4.6)):
            painter.drawPoint(QtCore.QPointF(9.0 + dx, 9.0 + dy))

    painter.end()
    return QtGui.QIcon(pix)
