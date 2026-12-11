"""Fast keyboard & hierarchical 3-Domain code assignment panel for LibreQuad."""

from __future__ import annotations

from librequad.core.models import (
    EcologicalDomain,
    PointAnnotation,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.i18n import tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, Signal, qenum


def _domain_short_badge(domain: EcologicalDomain) -> str:
    if domain == EcologicalDomain.SUBSTRATE:
        return tr("domain.substrate.short")
    if domain == EcologicalDomain.EXCLUDED:
        return tr("domain.excluded.short")
    return tr("domain.biotic.short")


class CodeAssignerPanel(QtWidgets.QWidget):
    """Fuzzy search bar + hierarchical 3-domain tree + point note checkboxes + progress bar."""

    codeAssigned = Signal(str)  # subcategory code (or "" when cleared)
    notesChanged = Signal(object)  # list[str] of note codes for active point

    def __init__(self, catalog: TaxonomyCatalog, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._suppress_note_signals = False
        self._note_checkboxes: dict[str, QtWidgets.QCheckBox] = {}
        self._top_match_code: str = ""

        self._build_ui()
        self.set_catalog(catalog)
        self.retranslate_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # 1. Instant fuzzy/prefix search input
        search_row = QtWidgets.QHBoxLayout()
        self._txt_search = QtWidgets.QLineEdit()
        self._txt_search.setClearButtonEnabled(True)
        self._txt_search.textChanged.connect(self._on_search_text_changed)
        self._txt_search.returnPressed.connect(self._on_search_enter_pressed)

        self._btn_clear_pt = QtWidgets.QPushButton()
        self._btn_clear_pt.clicked.connect(lambda: self.codeAssigned.emit(""))

        search_row.addWidget(self._txt_search, 1)
        search_row.addWidget(self._btn_clear_pt)
        layout.addLayout(search_row)

        # 2. Auto-advance & center-view checkboxes
        opts_row = QtWidgets.QHBoxLayout()
        self._chk_auto_advance = QtWidgets.QCheckBox()
        self._chk_auto_advance.setChecked(True)
        self._chk_center_view = QtWidgets.QCheckBox()
        self._chk_center_view.setChecked(False)
        opts_row.addWidget(self._chk_auto_advance)
        opts_row.addWidget(self._chk_center_view)
        layout.addLayout(opts_row)

        # 3. Hierarchical 3-domain taxonomy tree (or ranked search results when query is non-empty)
        self._tree = QtWidgets.QTreeWidget()
        self._tree.setColumnCount(3)
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        self._tree.itemClicked.connect(self._on_tree_item_clicked)
        self._tree.itemActivated.connect(self._on_tree_item_clicked)
        header = self._tree.header()
        stretch_mode = qenum(QtWidgets.QHeaderView, "ResizeMode", "ResizeToContents")
        header.setSectionResizeMode(0, stretch_mode)
        header.setSectionResizeMode(2, stretch_mode)
        layout.addWidget(self._tree, 1)

        # 4. Per-point notes checkboxes
        self._lbl_notes = QtWidgets.QLabel()
        layout.addWidget(self._lbl_notes)

        self._notes_container = QtWidgets.QWidget()
        self._notes_grid = QtWidgets.QGridLayout(self._notes_container)
        self._notes_grid.setContentsMargins(0, 0, 0, 0)
        self._notes_grid.setHorizontalSpacing(8)
        self._notes_grid.setVerticalSpacing(2)
        layout.addWidget(self._notes_container)

        # 5. Live 3-domain progress readout
        self._lbl_progress = QtWidgets.QLabel()
        self._lbl_progress.setStyleSheet("font-weight: bold; padding-top: 2px;")
        layout.addWidget(self._lbl_progress)

    @property
    def auto_advance(self) -> bool:
        return self._chk_auto_advance.isChecked()

    @property
    def center_on_advance(self) -> bool:
        return self._chk_center_view.isChecked()

    def focus_search(self) -> None:
        self._txt_search.setFocus()
        self._txt_search.selectAll()

    def set_catalog(self, catalog: TaxonomyCatalog) -> None:
        self._catalog = catalog
        self._rebuild_notes_checkboxes()
        self._populate_tree(self._txt_search.text())

    def retranslate_ui(self) -> None:
        self._txt_search.setPlaceholderText(tr("assign.search_placeholder"))
        self._btn_clear_pt.setText(tr("assign.clear_point"))
        self._chk_auto_advance.setText(tr("assign.auto_advance"))
        self._chk_center_view.setText(tr("assign.center_on_advance"))
        self._lbl_notes.setText(tr("assign.notes_label"))
        self._tree.setHeaderLabels(
            [tr("assign.col_code"), tr("assign.col_name"), tr("assign.col_domain")]
        )
        self._populate_tree(self._txt_search.text())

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
        self._lbl_progress.setText(
            tr("assign.progress", done=done, total=total, biotic=biotic, sub=sub, tws=tws)
        )

    def assign_by_query(self, query: str) -> str | None:
        """Programmatically search and emit the top matching code (returns assigned code or None)."""
        matches = self._catalog.search_subcategories(query, limit=1)
        if not matches:
            return None
        code = matches[0].code
        self.codeAssigned.emit(code)
        return code

    def _rebuild_notes_checkboxes(self) -> None:
        while self._notes_grid.count():
            item = self._notes_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._note_checkboxes.clear()

        for idx, note in enumerate(self._catalog.notes):
            chk = QtWidgets.QCheckBox(f"{note.code}: {note.description}")
            chk.toggled.connect(self._on_note_toggled)
            self._note_checkboxes[note.code] = chk
            self._notes_grid.addWidget(chk, idx // 2, idx % 2)

    def _make_swatch_icon(self, color_hex: str) -> QtGui.QIcon:
        pix = QtGui.QPixmap(12, 12)
        pix.fill(QtGui.QColor(color_hex or "#888888"))
        return QtGui.QIcon(pix)

    def _populate_tree(self, query: str) -> None:
        self._tree.clear()
        q = query.strip()
        user_role = qenum(QtCore.Qt, "ItemDataRole", "UserRole")
        self._top_match_code = ""

        if q:
            matches = self._catalog.search_subcategories(q, limit=25)
            for idx, sub in enumerate(matches):
                if idx == 0:
                    self._top_match_code = sub.code
                dom = self._catalog.domain_of(sub.code) or EcologicalDomain.BIOTIC
                item = QtWidgets.QTreeWidgetItem(
                    [sub.code, sub.name, _domain_short_badge(dom)]
                )
                item.setData(0, user_role, sub.code)
                item.setIcon(0, self._make_swatch_icon(self._catalog.effective_color(sub.code)))
                self._tree.addTopLevelItem(item)
                if idx == 0:
                    self._tree.setCurrentItem(item)
            return

        for grp in self._catalog.major_groups:
            badge = _domain_short_badge(grp.domain)
            grp_item = QtWidgets.QTreeWidgetItem([grp.code, grp.name, badge])
            grp_item.setIcon(0, self._make_swatch_icon(grp.color_hex))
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
                grp_item.addChild(sub_item)

            grp_item.setExpanded(True)

    def _on_search_text_changed(self, text: str) -> None:
        self._populate_tree(text)

    def _on_search_enter_pressed(self) -> None:
        if self._top_match_code:
            code = self._top_match_code
            self._txt_search.clear()
            self.codeAssigned.emit(code)

    def _on_tree_item_clicked(self, item: QtWidgets.QTreeWidgetItem, _column: int) -> None:
        user_role = qenum(QtCore.Qt, "ItemDataRole", "UserRole")
        sub_code = item.data(0, user_role)
        if isinstance(sub_code, str) and sub_code:
            if self._txt_search.text():
                self._txt_search.clear()
            self.codeAssigned.emit(sub_code)

    def _on_note_toggled(self) -> None:
        if self._suppress_note_signals:
            return
        selected = [code for code, chk in self._note_checkboxes.items() if chk.isChecked()]
        self.notesChanged.emit(selected)
