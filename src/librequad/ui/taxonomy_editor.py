"""Visual editor for 3-Domain TaxonomyCatalogs and CPCe 4.1 .txt code files."""

from __future__ import annotations

from pathlib import Path

from librequad.core.hotkeys import (
    SEQUENTIAL_HOTKEYS,
    next_available_hotkey,
    normalize_hotkey,
)
from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.core.taxonomy_io import (
    load_taxonomy,
    parse_flexible_taxonomy_text,
    write_cpce_codefile,
    write_native_taxonomy,
)
from librequad.core.templates import create_template_catalog, list_template_ids
from librequad.i18n import get_language, tr
from librequad.ui.hotkey_edit import HotkeyCaptureEdit
from librequad.ui.qt_compat import QtCore, QtWidgets, exec_qt, qenum


class TaxonomyEditorDialog(QtWidgets.QDialog):
    """Visual table editor for Major Groups (with 3-Domain selector), Subcategories (+ Hotkey recorder), and Notes."""

    def __init__(self, catalog: TaxonomyCatalog, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("tax_dlg.title"))
        self.resize(940, 600)
        self._result_catalog: TaxonomyCatalog = catalog
        self._build_ui()
        self.load_catalog_into_tables(catalog)

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)

        # Top template & file IO toolbar
        top_bar = QtWidgets.QHBoxLayout()
        top_bar.addWidget(QtWidgets.QLabel(tr("tax_dlg.template_lbl")))

        self._cmb_templates = QtWidgets.QComboBox()
        for tpl_id in list_template_ids():
            self._cmb_templates.addItem(tr(f"template.{tpl_id}"), tpl_id)
        top_bar.addWidget(self._cmb_templates, 1)

        btn_load_tpl = QtWidgets.QPushButton(tr("tax_dlg.apply_template"))
        btn_load_tpl.clicked.connect(self._on_apply_template)
        top_bar.addWidget(btn_load_tpl)

        btn_open = QtWidgets.QPushButton(tr("tax_dlg.import_txt"))
        btn_open.clicked.connect(self._on_open_file)
        top_bar.addWidget(btn_open)

        btn_paste = QtWidgets.QPushButton(tr("tax_dlg.paste_list"))
        btn_paste.clicked.connect(self._on_paste_list)
        top_bar.addWidget(btn_paste)

        btn_exp_txt = QtWidgets.QPushButton(tr("tax_dlg.export_txt"))
        btn_exp_txt.clicked.connect(self._on_export_txt)
        top_bar.addWidget(btn_exp_txt)

        btn_save_json = QtWidgets.QPushButton(tr("tax_dlg.save_json"))
        btn_save_json.clicked.connect(self._on_save_json)
        top_bar.addWidget(btn_save_json)

        root.addLayout(top_bar)

        # Tabs: Major Groups | Subcategories | Notes
        self._tabs = QtWidgets.QTabWidget()
        self._tabs.setStyleSheet("QTabBar::tab { padding: 6px 16px; }")

        # Tab 1: Major Groups (Code, Name, Domain [BIOTIC/SUBSTRATE/EXCLUDED], ColorHex, Coral?)
        self._tbl_majors = QtWidgets.QTableWidget(0, 5)
        self._tbl_majors.setHorizontalHeaderLabels(
            [
                tr("tax_dlg.col_code"),
                tr("tax_dlg.col_name"),
                tr("tax_dlg.col_domain"),
                tr("tax_dlg.col_color"),
                tr("tax_dlg.col_coral"),
            ]
        )
        self._tabs.addTab(
            self._wrap_table_with_buttons(self._tbl_majors, self._add_major_row, self._remove_selected_major),
            tr("tax_dlg.majors_tab"),
        )

        # Tab 2: Subcategories (Code, Name, Major Code, Scientific Name, Hotkey)
        self._tbl_subs = QtWidgets.QTableWidget(0, 5)
        self._tbl_subs.setHorizontalHeaderLabels(
            [
                tr("tax_dlg.col_code"),
                tr("tax_dlg.col_name"),
                tr("tax_dlg.col_major"),
                tr("tax_dlg.col_sci"),
                tr("tax_dlg.col_hotkey"),
            ]
        )
        self._tbl_subs.setColumnWidth(4, 130)
        subs_extra_btns = [
            (tr("tax_dlg.auto_hotkeys_all"), lambda: self.auto_assign_table_hotkeys(biotic_only=False)),
            (tr("tax_dlg.auto_hotkeys_biotic"), lambda: self.auto_assign_table_hotkeys(biotic_only=True)),
            (tr("tax_dlg.clear_hotkeys"), self.clear_table_hotkeys),
        ]
        self._tabs.addTab(
            self._wrap_table_with_buttons(
                self._tbl_subs,
                self._add_sub_row,
                self._remove_selected_sub,
                extra_buttons=subs_extra_btns,
            ),
            tr("tax_dlg.subs_tab"),
        )

        # Tab 3: Notes (Code, Description)
        self._tbl_notes = QtWidgets.QTableWidget(0, 2)
        self._tbl_notes.setHorizontalHeaderLabels([tr("tax_dlg.col_code"), tr("tax_dlg.col_desc")])
        self._tabs.addTab(
            self._wrap_table_with_buttons(self._tbl_notes, self._add_note_row, self._remove_selected_note),
            tr("tax_dlg.notes_tab"),
        )

        root.addWidget(self._tabs, 1)

        # Error/status feedback + Apply/Cancel
        self._lbl_error = QtWidgets.QLabel("")
        self._lbl_error.setStyleSheet("color: #E05A47; font-weight: bold;")
        root.addWidget(self._lbl_error)

        bottom = QtWidgets.QHBoxLayout()
        bottom.addStretch(1)
        btn_cancel = QtWidgets.QPushButton(tr("tax_dlg.cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_apply = QtWidgets.QPushButton(tr("tax_dlg.apply_close"))
        btn_apply.setDefault(True)
        btn_apply.clicked.connect(self._on_apply_and_accept)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(btn_apply)
        root.addLayout(bottom)

    def _wrap_table_with_buttons(
        self,
        table: QtWidgets.QTableWidget,
        add_cb: object,
        del_cb: object,
        extra_buttons: list[tuple[str, object]] | None = None,
    ) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        stretch = qenum(QtWidgets.QHeaderView, "ResizeMode", "Stretch")
        table.horizontalHeader().setSectionResizeMode(1, stretch)
        lay.addWidget(table, 1)

        row_btns = QtWidgets.QHBoxLayout()
        b_add = QtWidgets.QPushButton(tr("tax_dlg.add_row"))
        b_add.clicked.connect(add_cb)  # type: ignore[arg-type]
        b_del = QtWidgets.QPushButton(tr("tax_dlg.remove_row"))
        b_del.clicked.connect(del_cb)  # type: ignore[arg-type]
        row_btns.addWidget(b_add)
        row_btns.addWidget(b_del)
        row_btns.addStretch(1)
        if extra_buttons:
            for lbl, cb in extra_buttons:
                btn = QtWidgets.QPushButton(lbl)
                btn.clicked.connect(cb)  # type: ignore[arg-type]
                row_btns.addWidget(btn)
        lay.addLayout(row_btns)
        return page

    @property
    def result_catalog(self) -> TaxonomyCatalog:
        return self._result_catalog

    def load_catalog_into_tables(self, catalog: TaxonomyCatalog) -> None:
        self._result_catalog = catalog
        self._lbl_error.setText("")

        self._tbl_majors.setRowCount(0)
        for grp in catalog.major_groups:
            self._append_major_row(grp)

        self._tbl_subs.setRowCount(0)
        for sub in catalog.subcategories:
            self._append_sub_row(sub)

        self._tbl_notes.setRowCount(0)
        for note in catalog.notes:
            self._append_note_row(note)

    def _row_hotkey(self, row: int) -> str:
        w = self._tbl_subs.cellWidget(row, 4)
        if isinstance(w, HotkeyCaptureEdit):
            return w.hotkey()
        return normalize_hotkey(self._cell_text(self._tbl_subs, row, 4))

    def set_row_hotkey(self, row: int, hotkey: str) -> None:
        norm = normalize_hotkey(hotkey)
        item = self._tbl_subs.item(row, 4)
        if item is None:
            item = QtWidgets.QTableWidgetItem(norm)
            self._tbl_subs.setItem(row, 4, item)
        else:
            item.setText(norm)
        w = self._tbl_subs.cellWidget(row, 4)
        if isinstance(w, HotkeyCaptureEdit):
            w.set_hotkey(norm)

    def _current_table_hotkeys(self) -> list[str]:
        return [self._row_hotkey(r) for r in range(self._tbl_subs.rowCount())]

    def auto_assign_table_hotkeys(self, *, biotic_only: bool = False) -> int:
        """Re-assign sequential hotkeys (1..0, Shift+1..0, Alt+1..0) in current subcategory row order."""
        major_domains: dict[str, EcologicalDomain] = {}
        for r in range(self._tbl_majors.rowCount()):
            mcode = self._cell_text(self._tbl_majors, r, 0).upper()
            cmb = self._tbl_majors.cellWidget(r, 2)
            dom_val = cmb.currentData() if isinstance(cmb, QtWidgets.QComboBox) else "biotic"
            if mcode:
                major_domains[mcode] = EcologicalDomain(str(dom_val))

        slot_idx = 0
        assigned = 0
        for r in range(self._tbl_subs.rowCount()):
            mcode = self._cell_text(self._tbl_subs, r, 2).upper()
            dom = major_domains.get(mcode, EcologicalDomain.BIOTIC)
            if biotic_only and dom != EcologicalDomain.BIOTIC:
                self.set_row_hotkey(r, "")
                continue
            if slot_idx < len(SEQUENTIAL_HOTKEYS):
                self.set_row_hotkey(r, SEQUENTIAL_HOTKEYS[slot_idx])
                slot_idx += 1
                assigned += 1
            else:
                self.set_row_hotkey(r, "")
        self._lbl_error.setText("")
        return assigned

    def clear_table_hotkeys(self) -> None:
        for r in range(self._tbl_subs.rowCount()):
            self.set_row_hotkey(r, "")
        self._lbl_error.setText("")

    def build_catalog_from_tables(self) -> TaxonomyCatalog:
        majors: list[MajorGroup] = []
        for r in range(self._tbl_majors.rowCount()):
            code = self._cell_text(self._tbl_majors, r, 0)
            name = self._cell_text(self._tbl_majors, r, 1)
            if not code and not name:
                continue
            cmb = self._tbl_majors.cellWidget(r, 2)
            dom_val = cmb.currentData() if isinstance(cmb, QtWidgets.QComboBox) else "biotic"
            color = self._cell_text(self._tbl_majors, r, 3) or "#2E86AB"
            chk_item = self._tbl_majors.item(r, 4)
            checked_enum = qenum(QtCore.Qt, "CheckState", "Checked")
            is_coral = chk_item.checkState() == checked_enum if chk_item is not None else False
            majors.append(
                MajorGroup(
                    code=code,
                    name=name,
                    domain=EcologicalDomain(str(dom_val)),
                    color_hex=color,
                    is_live_coral=is_coral,
                )
            )

        subs: list[Subcategory] = []
        for r in range(self._tbl_subs.rowCount()):
            code = self._cell_text(self._tbl_subs, r, 0)
            name = self._cell_text(self._tbl_subs, r, 1)
            mcode = self._cell_text(self._tbl_subs, r, 2)
            if not code and not name and not mcode:
                continue
            sci = self._cell_text(self._tbl_subs, r, 3)
            hk = self._row_hotkey(r)
            subs.append(
                Subcategory(code=code, name=name, major_code=mcode, scientific_name=sci, hotkey=hk)
            )

        notes: list[NoteDefinition] = []
        for r in range(self._tbl_notes.rowCount()):
            code = self._cell_text(self._tbl_notes, r, 0)
            desc = self._cell_text(self._tbl_notes, r, 1)
            if not code and not desc:
                continue
            notes.append(NoteDefinition(code=code, description=desc))

        return TaxonomyCatalog(
            name=self._result_catalog.name,
            description=self._result_catalog.description,
            major_groups=majors,
            subcategories=subs,
            notes=notes,
        )

    def _cell_text(self, tbl: QtWidgets.QTableWidget, r: int, c: int) -> str:
        item = tbl.item(r, c)
        return item.text().strip() if item is not None else ""

    def _append_major_row(self, grp: MajorGroup) -> None:
        r = self._tbl_majors.rowCount()
        self._tbl_majors.insertRow(r)
        self._tbl_majors.setItem(r, 0, QtWidgets.QTableWidgetItem(grp.code))
        self._tbl_majors.setItem(r, 1, QtWidgets.QTableWidgetItem(grp.name))

        cmb = QtWidgets.QComboBox()
        cmb.addItem(tr("domain.biotic"), EcologicalDomain.BIOTIC.value)
        cmb.addItem(tr("domain.substrate"), EcologicalDomain.SUBSTRATE.value)
        cmb.addItem(tr("domain.excluded"), EcologicalDomain.EXCLUDED.value)
        idx = cmb.findData(grp.domain.value)
        if idx >= 0:
            cmb.setCurrentIndex(idx)
        self._tbl_majors.setCellWidget(r, 2, cmb)

        self._tbl_majors.setItem(r, 3, QtWidgets.QTableWidgetItem(grp.color_hex))

        chk_item = QtWidgets.QTableWidgetItem("")
        user_chk = qenum(QtCore.Qt, "ItemFlag", "ItemIsUserCheckable")
        enabled_flg = qenum(QtCore.Qt, "ItemFlag", "ItemIsEnabled")
        chk_item.setFlags(user_chk | enabled_flg)
        state = (
            qenum(QtCore.Qt, "CheckState", "Checked")
            if grp.is_live_coral
            else qenum(QtCore.Qt, "CheckState", "Unchecked")
        )
        chk_item.setCheckState(state)
        self._tbl_majors.setItem(r, 4, chk_item)

    def _append_sub_row(self, sub: Subcategory) -> None:
        r = self._tbl_subs.rowCount()
        self._tbl_subs.insertRow(r)
        self._tbl_subs.setItem(r, 0, QtWidgets.QTableWidgetItem(sub.code))
        self._tbl_subs.setItem(r, 1, QtWidgets.QTableWidgetItem(sub.name))
        self._tbl_subs.setItem(r, 2, QtWidgets.QTableWidgetItem(sub.major_code))
        self._tbl_subs.setItem(r, 3, QtWidgets.QTableWidgetItem(sub.scientific_name))

        hk_item = QtWidgets.QTableWidgetItem(sub.hotkey)
        self._tbl_subs.setItem(r, 4, hk_item)
        hk_editor = HotkeyCaptureEdit(sub.hotkey, self._tbl_subs)
        hk_editor.hotkeyChanged.connect(lambda val, item=hk_item: item.setText(val))
        self._tbl_subs.setCellWidget(r, 4, hk_editor)

    def _append_note_row(self, note: NoteDefinition) -> None:
        r = self._tbl_notes.rowCount()
        self._tbl_notes.insertRow(r)
        self._tbl_notes.setItem(r, 0, QtWidgets.QTableWidgetItem(note.code))
        self._tbl_notes.setItem(r, 1, QtWidgets.QTableWidgetItem(note.description))

    def _add_major_row(self) -> None:
        n = self._tbl_majors.rowCount() + 1
        self._append_major_row(MajorGroup(f"GRP{n}", "New Group", EcologicalDomain.BIOTIC, "#2E86AB"))

    def _remove_selected_major(self) -> None:
        r = self._tbl_majors.currentRow()
        if r >= 0:
            self._tbl_majors.removeRow(r)

    def _add_sub_row(self) -> None:
        default_major = self._cell_text(self._tbl_majors, 0, 0) or "SUB"
        existing_codes = {
            self._cell_text(self._tbl_subs, r, 0).upper() for r in range(self._tbl_subs.rowCount())
        }
        seq = self._tbl_subs.rowCount() + 1
        while f"SP{seq:02d}" in existing_codes:
            seq += 1
        auto_hk = next_available_hotkey(self._current_table_hotkeys())
        self._append_sub_row(Subcategory(f"SP{seq:02d}", f"Especie {seq}", default_major, hotkey=auto_hk))
        new_row = self._tbl_subs.rowCount() - 1
        self._tbl_subs.setCurrentCell(new_row, 0)

    def _remove_selected_sub(self) -> None:
        r = self._tbl_subs.currentRow()
        if r >= 0:
            self._tbl_subs.removeRow(r)

    def _add_note_row(self) -> None:
        n = self._tbl_notes.rowCount() + 1
        self._append_note_row(NoteDefinition(f"N{n}", "Description"))

    def _remove_selected_note(self) -> None:
        r = self._tbl_notes.currentRow()
        if r >= 0:
            self._tbl_notes.removeRow(r)

    def _on_apply_template(self) -> None:
        tpl_id = str(self._cmb_templates.currentData())
        cat = create_template_catalog(tpl_id, lang=get_language())
        self.load_catalog_into_tables(cat)

    def _on_open_file(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("tax_dlg.import_txt"),
            str(Path.home()),
            "Taxonomy & Species Lists (*.txt *.csv *.tsv *.lqcodes.json *.json);;All Files (*)",
        )
        if chosen:
            try:
                cat = load_taxonomy(chosen)
                self.load_catalog_into_tables(cat)
            except Exception as exc:
                self._lbl_error.setText(str(exc))

    def paste_species_text(self, raw_text: str) -> TaxonomyCatalog:
        """Parse pasted CPCe `.txt`, CSV/TSV, or plain 1-per-line species list and load into editor tables."""
        cat = parse_flexible_taxonomy_text(raw_text, catalog_name="Pasted Species List")
        self.load_catalog_into_tables(cat)
        return cat

    def _on_paste_list(self) -> None:
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(tr("tax_dlg.paste_title"))
        dlg.resize(560, 400)
        lay = QtWidgets.QVBoxLayout(dlg)
        lbl = QtWidgets.QLabel(tr("tax_dlg.paste_hint"))
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        txt_edit = QtWidgets.QPlainTextEdit(dlg)
        txt_edit.setPlaceholderText('"Gel","Gelidiales","Rho"\nMacrocystis pyrifera (Mac)\nLessonia trabeculata')
        lay.addWidget(txt_edit, 1)

        btns = QtWidgets.QHBoxLayout()
        btns.addStretch(1)
        b_cancel = QtWidgets.QPushButton(tr("tax_dlg.cancel"))
        b_cancel.clicked.connect(dlg.reject)
        b_ok = QtWidgets.QPushButton(tr("tax_dlg.paste_apply"))
        b_ok.setDefault(True)
        b_ok.clicked.connect(dlg.accept)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            raw = txt_edit.toPlainText().strip()
            if raw:
                try:
                    self.paste_species_text(raw)
                except Exception as exc:
                    self._lbl_error.setText(str(exc))

    def _validate_current(self) -> TaxonomyCatalog | None:
        cat = self.build_catalog_from_tables()
        errors = cat.validate()
        if errors:
            self._lbl_error.setText(errors[0])
            return None
        self._lbl_error.setText("")
        return cat

    def _on_export_txt(self) -> None:
        cat = self._validate_current()
        if cat is None:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("tax_dlg.export_txt"),
            str(Path.home() / "codigos_cpce.txt"),
            "CPCe Code Files (*.txt)",
        )
        if chosen:
            write_cpce_codefile(cat, chosen)

    def _on_save_json(self) -> None:
        cat = self._validate_current()
        if cat is None:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("tax_dlg.save_json"),
            str(Path.home() / "catalogo.lqcodes.json"),
            "LibreQuad Taxonomy (*.lqcodes.json *.json)",
        )
        if chosen:
            write_native_taxonomy(cat, chosen)

    def _on_apply_and_accept(self) -> None:
        cat = self._validate_current()
        if cat is None:
            return
        self._result_catalog = cat
        self.accept()
