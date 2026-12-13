"""Fast keyboard & hierarchical 3-Domain code assignment panel for LibreQuad."""

from __future__ import annotations

from collections import Counter

from librequad.core.models import (
    EcologicalDomain,
    PointAnnotation,
    TaxonomyCatalog,
)
from librequad.i18n import tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, Signal, qenum
from librequad.ui.theme import DARK_MARINE_PALETTE, ThemePalette


def _domain_short_badge(domain: EcologicalDomain) -> str:
    if domain == EcologicalDomain.SUBSTRATE:
        return tr("domain.substrate.short")
    if domain == EcologicalDomain.EXCLUDED:
        return tr("domain.excluded.short")
    return tr("domain.biotic.short")


class CodeAssignerPanel(QtWidgets.QWidget):
    """Fuzzy search + domain filter pills + recent/frequent chips + 3-domain tree + notes + progress."""

    MAX_QUICK_CHIPS = 5

    codeAssigned = Signal(str)  # subcategory code (or "" when cleared)
    notesChanged = Signal(object)  # list[str] of note codes for active point

    def __init__(self, catalog: TaxonomyCatalog, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._palette: ThemePalette = DARK_MARINE_PALETTE
        self._suppress_note_signals = False
        self._note_checkboxes: dict[str, QtWidgets.QCheckBox] = {}
        self._top_match_code: str = ""
        self._last_points: list[PointAnnotation] = []
        self._domain_filter: EcologicalDomain | None = None
        self._recent_codes: list[str] = []
        self._chip_buttons: list[QtWidgets.QToolButton] = []

        self._build_ui()
        self.set_catalog(catalog)
        self.retranslate_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # 1. Instant fuzzy/prefix search input + compact Clear button
        search_row = QtWidgets.QHBoxLayout()
        search_row.setSpacing(6)
        self._txt_search = QtWidgets.QLineEdit()
        self._txt_search.setClearButtonEnabled(True)
        self._txt_search.textChanged.connect(self._on_search_text_changed)
        self._txt_search.returnPressed.connect(self._on_search_enter_pressed)

        self._btn_clear_pt = QtWidgets.QPushButton()
        self._btn_clear_pt.clicked.connect(lambda: self.codeAssigned.emit(""))

        search_row.addWidget(self._txt_search, 1)
        search_row.addWidget(self._btn_clear_pt)
        layout.addLayout(search_row)

        # 2. Compact workflow checkboxes
        opts_row = QtWidgets.QHBoxLayout()
        opts_row.setSpacing(12)
        self._chk_auto_advance = QtWidgets.QCheckBox()
        self._chk_auto_advance.setChecked(True)
        self._chk_center_view = QtWidgets.QCheckBox()
        self._chk_center_view.setChecked(False)
        opts_row.addWidget(self._chk_auto_advance)
        opts_row.addWidget(self._chk_center_view)
        opts_row.addStretch(1)
        layout.addLayout(opts_row)

        # 2b. Domain filter pills (Todos | Biota | Sustrato | TWS)
        dom_row = QtWidgets.QHBoxLayout()
        dom_row.setSpacing(4)
        self._dom_group = QtWidgets.QButtonGroup(self)
        self._dom_group.setExclusive(True)

        self._btn_dom_all = self._make_domain_pill(None)
        self._btn_dom_biotic = self._make_domain_pill(EcologicalDomain.BIOTIC)
        self._btn_dom_substrate = self._make_domain_pill(EcologicalDomain.SUBSTRATE)
        self._btn_dom_tws = self._make_domain_pill(EcologicalDomain.EXCLUDED)
        self._btn_dom_all.setChecked(True)

        for btn in (self._btn_dom_all, self._btn_dom_biotic, self._btn_dom_substrate, self._btn_dom_tws):
            dom_row.addWidget(btn, 1)
        layout.addLayout(dom_row)

        # 2c. Recent / Frequent quick species chips row
        self._chips_widget = QtWidgets.QWidget()
        chips_lay = QtWidgets.QHBoxLayout(self._chips_widget)
        chips_lay.setContentsMargins(0, 0, 0, 0)
        chips_lay.setSpacing(4)
        self._lbl_recent = QtWidgets.QLabel()
        chips_lay.addWidget(self._lbl_recent)
        self._chips_box = QtWidgets.QHBoxLayout()
        self._chips_box.setContentsMargins(0, 0, 0, 0)
        self._chips_box.setSpacing(3)
        chips_lay.addLayout(self._chips_box, 1)
        self._chips_widget.setVisible(False)
        layout.addWidget(self._chips_widget)

        # 3. Hierarchical 3-domain taxonomy tree
        self._tree = QtWidgets.QTreeWidget()
        self._tree.setColumnCount(3)
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setIndentation(14)
        self._tree.itemClicked.connect(self._on_tree_item_clicked)
        self._tree.itemActivated.connect(self._on_tree_item_clicked)
        header = self._tree.header()
        header.setStretchLastSection(False)
        resize_contents = qenum(QtWidgets.QHeaderView, "ResizeMode", "ResizeToContents")
        stretch_mode = qenum(QtWidgets.QHeaderView, "ResizeMode", "Stretch")
        header.setSectionResizeMode(0, resize_contents)
        header.setSectionResizeMode(1, stretch_mode)
        header.setSectionResizeMode(2, resize_contents)
        layout.addWidget(self._tree, 1)

        # 4. Per-point notes card
        self._notes_card = QtWidgets.QFrame()
        self._notes_card.setObjectName("notesCard")
        notes_lay = QtWidgets.QVBoxLayout(self._notes_card)
        notes_lay.setContentsMargins(8, 6, 8, 6)
        notes_lay.setSpacing(4)

        self._lbl_notes = QtWidgets.QLabel()
        notes_lay.addWidget(self._lbl_notes)

        self._notes_container = QtWidgets.QWidget()
        self._notes_grid = QtWidgets.QGridLayout(self._notes_container)
        self._notes_grid.setContentsMargins(0, 0, 0, 0)
        self._notes_grid.setHorizontalSpacing(10)
        self._notes_grid.setVerticalSpacing(3)
        notes_lay.addWidget(self._notes_container)
        layout.addWidget(self._notes_card)

        # 5. Live 3-domain visual progress card
        self._progress_card = QtWidgets.QFrame()
        self._progress_card.setObjectName("progressCard")
        prog_lay = QtWidgets.QVBoxLayout(self._progress_card)
        prog_lay.setContentsMargins(8, 6, 8, 6)
        prog_lay.setSpacing(5)

        self._progress_bar = QtWidgets.QProgressBar()
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(6)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        prog_lay.addWidget(self._progress_bar)

        self._lbl_progress = QtWidgets.QLabel()
        self._lbl_progress.setWordWrap(True)
        prog_lay.addWidget(self._lbl_progress)
        layout.addWidget(self._progress_card)

        self.apply_palette(self._palette)

    def _make_domain_pill(self, domain: EcologicalDomain | None) -> QtWidgets.QToolButton:
        btn = QtWidgets.QToolButton(self)
        btn.setCheckable(True)
        btn.setSizePolicy(
            qenum(QtWidgets.QSizePolicy, "Policy", "Expanding"),
            qenum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )
        btn.clicked.connect(lambda: self.set_domain_filter(domain))
        self._dom_group.addButton(btn)
        return btn

    @property
    def auto_advance(self) -> bool:
        return self._chk_auto_advance.isChecked()

    def set_auto_advance(self, enabled: bool) -> None:
        self._chk_auto_advance.setChecked(bool(enabled))

    @property
    def center_on_advance(self) -> bool:
        return self._chk_center_view.isChecked()

    def set_center_on_advance(self, enabled: bool) -> None:
        self._chk_center_view.setChecked(bool(enabled))

    @property
    def domain_filter(self) -> EcologicalDomain | None:
        return self._domain_filter

    @property
    def recent_codes(self) -> list[str]:
        return list(self._recent_codes)

    def set_domain_filter(self, domain: EcologicalDomain | None) -> None:
        self._domain_filter = domain
        mapping = {
            None: self._btn_dom_all,
            EcologicalDomain.BIOTIC: self._btn_dom_biotic,
            EcologicalDomain.SUBSTRATE: self._btn_dom_substrate,
            EcologicalDomain.EXCLUDED: self._btn_dom_tws,
        }
        target_btn = mapping.get(domain, self._btn_dom_all)
        if not target_btn.isChecked():
            target_btn.setChecked(True)
        self._populate_tree(self._txt_search.text())

    def record_recent_code(self, code: str) -> None:
        clean = code.strip().upper()
        if not clean or self._catalog.get_subcategory(clean) is None:
            return
        sub = self._catalog.get_subcategory(clean)
        assert sub is not None
        canonical = sub.code
        self._recent_codes = [canonical] + [c for c in self._recent_codes if c.upper() != canonical.upper()]
        self._recent_codes = self._recent_codes[: self.MAX_QUICK_CHIPS * 2]
        self._refresh_quick_chips()

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._notes_card.setStyleSheet(
            f"QFrame#notesCard {{ background-color: {palette.bg_elevated}; "
            f"border: 1px solid {palette.border}; border-radius: 6px; }}"
        )
        self._progress_card.setStyleSheet(
            f"QFrame#progressCard {{ background-color: {palette.bg_elevated}; "
            f"border: 1px solid {palette.border}; border-radius: 6px; }}"
        )
        self._lbl_notes.setStyleSheet(
            f"color: {palette.text_secondary}; font-weight: 600; font-size: 11px;"
        )
        self._lbl_recent.setStyleSheet(
            f"color: {palette.text_secondary}; font-weight: 600; font-size: 11px;"
        )
        self._lbl_progress.setStyleSheet(
            f"color: {palette.text_primary}; font-weight: 600; font-size: 11px;"
        )
        self._populate_tree(self._txt_search.text())
        self.update_progress(self._last_points)
        self._refresh_quick_chips()

    def focus_search(self) -> None:
        self._txt_search.setFocus()
        self._txt_search.selectAll()

    def set_catalog(self, catalog: TaxonomyCatalog) -> None:
        self._catalog = catalog
        self._recent_codes = [c for c in self._recent_codes if catalog.get_subcategory(c) is not None]
        self._rebuild_notes_checkboxes()
        self._populate_tree(self._txt_search.text())
        self._refresh_quick_chips()

    def retranslate_ui(self) -> None:
        self._txt_search.setPlaceholderText(tr("assign.search_placeholder"))
        self._btn_clear_pt.setText(tr("assign.clear_point"))
        self._chk_auto_advance.setText(tr("assign.auto_advance"))
        self._chk_auto_advance.setToolTip(tr("assign.auto_advance_tip"))
        self._chk_center_view.setText(tr("assign.center_on_advance"))
        self._chk_center_view.setToolTip(tr("assign.center_on_advance_tip"))
        self._btn_dom_all.setText(tr("assign.filter_all"))
        self._btn_dom_biotic.setText(tr("assign.filter_biotic"))
        self._btn_dom_substrate.setText(tr("assign.filter_substrate"))
        self._btn_dom_tws.setText(tr("assign.filter_tws"))
        self._lbl_recent.setText(tr("assign.recent_label"))
        self._lbl_notes.setText(tr("assign.notes_label"))
        self._tree.setHeaderLabels(
            [tr("assign.col_code"), tr("assign.col_name"), tr("assign.col_domain")]
        )
        self._populate_tree(self._txt_search.text())
        self.update_progress(self._last_points)
        self._refresh_quick_chips()

    def sync_active_point(self, point: PointAnnotation | None) -> None:
        """Update checked note boxes to reflect the currently active point."""
        self._suppress_note_signals = True
        try:
            active_notes = set(point.notes) if point is not None else set()
            for code, chk in self._note_checkboxes.items():
                chk.setChecked(code in active_notes)
                chk.setEnabled(point is not None)
        finally:
            self._suppress_note_signals = False

    def update_progress(self, points: list[PointAnnotation]) -> None:
        self._last_points = list(points)
        total = len(points)
        done = 0
        biotic = 0
        sub = 0
        tws = 0
        for p in points:
            if not p.code:
                continue
            done += 1
            dom = self._catalog.domain_of(p.code)
            if dom == EcologicalDomain.SUBSTRATE:
                sub += 1
            elif dom == EcologicalDomain.EXCLUDED:
                tws += 1
            else:
                biotic += 1

        pct = int(round((done / total) * 100)) if total > 0 else 0
        self._progress_bar.setValue(pct)
        self._lbl_progress.setText(
            tr("assign.progress", done=done, total=total, biotic=biotic, sub=sub, tws=tws)
        )
        self._refresh_quick_chips()

    def assign_by_query(self, query: str) -> str | None:
        """Programmatically search and emit the top matching code (returns assigned code or None)."""
        matches = self._filtered_search(query, limit=1)
        if not matches:
            return None
        code = matches[0].code
        self.record_recent_code(code)
        self.codeAssigned.emit(code)
        return code

    def _filtered_search(self, query: str, limit: int = 25):
        raw = self._catalog.search_subcategories(query, limit=max(limit * 4, 40))
        if self._domain_filter is None:
            return raw[:limit]
        return [s for s in raw if self._catalog.domain_of(s.code) == self._domain_filter][:limit]

    def _refresh_quick_chips(self) -> None:
        while self._chips_box.count():
            item = self._chips_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._chip_buttons.clear()

        ordered: list[str] = []
        seen: set[str] = set()
        for c in self._recent_codes:
            sub = self._catalog.get_subcategory(c)
            if sub is not None and sub.code.upper() not in seen:
                if self._domain_filter is None or self._catalog.domain_of(sub.code) == self._domain_filter:
                    ordered.append(sub.code)
                    seen.add(sub.code.upper())

        counts = Counter(p.code.strip() for p in self._last_points if p.code.strip())
        for code_key, _cnt in counts.most_common():
            if len(ordered) >= self.MAX_QUICK_CHIPS:
                break
            sub = self._catalog.get_subcategory(code_key)
            if sub is not None and sub.code.upper() not in seen:
                if self._domain_filter is None or self._catalog.domain_of(sub.code) == self._domain_filter:
                    ordered.append(sub.code)
                    seen.add(sub.code.upper())

        ordered = ordered[: self.MAX_QUICK_CHIPS]
        if not ordered:
            self._chips_widget.setVisible(False)
            return

        text_beside = qenum(QtCore.Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon")
        p = self._palette
        for sub_code in ordered:
            sub = self._catalog.get_subcategory(sub_code)
            if sub is None:
                continue
            btn = QtWidgets.QToolButton(self._chips_widget)
            btn.setToolButtonStyle(text_beside)
            btn.setIconSize(QtCore.QSize(10, 10))
            btn.setIcon(self._make_swatch_icon(self._catalog.effective_color(sub.code)))
            hk_compact = (
                sub.hotkey.replace("Shift+Alt+", "⇧⌥")
                .replace("Shift+", "⇧")
                .replace("Alt+", "⌥")
            )
            chip_txt = f"{sub.code}·{hk_compact}" if hk_compact else sub.code
            tip_hk = f"  [{sub.hotkey}]" if sub.hotkey else ""
            btn.setText(chip_txt)
            btn.setToolTip(f"{sub.code} — {sub.name}{tip_hk}")
            btn.setStyleSheet(
                f"QToolButton {{ background-color: {p.bg_elevated}; border: 1px solid {p.border}; "
                f"border-radius: 5px; padding: 2px 5px; font-size: 11px; font-weight: 600; }}"
                f"QToolButton:hover {{ background-color: {p.bg_hover}; border-color: {p.accent}; }}"
            )
            btn.clicked.connect(lambda _chk=False, c=sub.code: self._emit_code_with_recent(c))
            self._chips_box.addWidget(btn)
            self._chip_buttons.append(btn)
        self._chips_box.addStretch(1)
        self._chips_widget.setVisible(True)

    def _emit_code_with_recent(self, code: str) -> None:
        self.record_recent_code(code)
        self.codeAssigned.emit(code)

    def _rebuild_notes_checkboxes(self) -> None:
        while self._notes_grid.count():
            item = self._notes_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._note_checkboxes.clear()

        for idx, note in enumerate(self._catalog.notes):
            chk = QtWidgets.QCheckBox(f"{note.code}: {note.description}")
            chk.setToolTip(f"{note.code} — {note.description}")
            chk.toggled.connect(self._on_note_toggled)
            self._note_checkboxes[note.code] = chk
            self._notes_grid.addWidget(chk, idx // 2, idx % 2)

    def _make_swatch_icon(self, color_hex: str) -> QtGui.QIcon:
        pix = QtGui.QPixmap(24, 24)
        pix.setDevicePixelRatio(2.0)
        pix.fill(QtGui.QColor(0, 0, 0, 0))
        painter = QtGui.QPainter(pix)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 60), 0.8))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(color_hex or "#888888")))
        painter.drawRoundedRect(QtCore.QRectF(1.0, 1.0, 10.0, 10.0), 2.5, 2.5)
        painter.end()
        return QtGui.QIcon(pix)

    def _domain_brush(self, domain: EcologicalDomain) -> QtGui.QBrush:
        if domain == EcologicalDomain.SUBSTRATE:
            return QtGui.QBrush(QtGui.QColor(self._palette.domain_substrate))
        if domain == EcologicalDomain.EXCLUDED:
            return QtGui.QBrush(QtGui.QColor(self._palette.domain_tws))
        return QtGui.QBrush(QtGui.QColor(self._palette.domain_biotic))

    def _populate_tree(self, query: str) -> None:
        self._tree.clear()
        q = query.strip()
        user_role = qenum(QtCore.Qt, "ItemDataRole", "UserRole")
        self._top_match_code = ""

        if q:
            matches = self._filtered_search(q, limit=25)
            for idx, sub in enumerate(matches):
                if idx == 0:
                    self._top_match_code = sub.code
                dom = self._catalog.domain_of(sub.code) or EcologicalDomain.BIOTIC
                label_name = f"{sub.name} [{sub.hotkey}]" if sub.hotkey else sub.name
                item = QtWidgets.QTreeWidgetItem(
                    [sub.code, label_name, _domain_short_badge(dom)]
                )
                item.setData(0, user_role, sub.code)
                item.setIcon(0, self._make_swatch_icon(self._catalog.effective_color(sub.code)))
                item.setForeground(2, self._domain_brush(dom))
                item.setToolTip(1, f"{sub.code} — {label_name}")
                self._tree.addTopLevelItem(item)
                if idx == 0:
                    self._tree.setCurrentItem(item)
            return

        for grp in self._catalog.major_groups:
            if self._domain_filter is not None and grp.domain != self._domain_filter:
                continue
            badge = _domain_short_badge(grp.domain)
            dom_brush = self._domain_brush(grp.domain)
            grp_item = QtWidgets.QTreeWidgetItem([grp.code, grp.name, badge])
            grp_item.setIcon(0, self._make_swatch_icon(grp.color_hex))
            grp_item.setForeground(2, dom_brush)
            grp_item.setToolTip(1, grp.name)
            bold_font = grp_item.font(0)
            bold_font.setBold(True)
            for col in range(3):
                grp_item.setFont(col, bold_font)
            self._tree.addTopLevelItem(grp_item)

            for sub in self._catalog.subcategories_by_major(grp.code):
                label_name = f"{sub.name} [{sub.hotkey}]" if sub.hotkey else sub.name
                sub_item = QtWidgets.QTreeWidgetItem([sub.code, label_name, badge])
                sub_item.setData(0, user_role, sub.code)
                sub_item.setIcon(0, self._make_swatch_icon(self._catalog.effective_color(sub.code)))
                sub_item.setForeground(2, dom_brush)
                sub_item.setToolTip(1, f"{sub.code} — {label_name}")
                grp_item.addChild(sub_item)

            grp_item.setExpanded(True)

    def _on_search_text_changed(self, text: str) -> None:
        self._populate_tree(text)

    def _on_search_enter_pressed(self) -> None:
        if self._top_match_code:
            code = self._top_match_code
            self._txt_search.clear()
            self._emit_code_with_recent(code)

    def _on_tree_item_clicked(self, item: QtWidgets.QTreeWidgetItem, _column: int) -> None:
        user_role = qenum(QtCore.Qt, "ItemDataRole", "UserRole")
        sub_code = item.data(0, user_role)
        if isinstance(sub_code, str) and sub_code:
            if self._txt_search.text():
                self._txt_search.clear()
            self._emit_code_with_recent(sub_code)

    def _on_note_toggled(self) -> None:
        if self._suppress_note_signals:
            return
        selected = [code for code, chk in self._note_checkboxes.items() if chk.isChecked()]
        self.notesChanged.emit(selected)
