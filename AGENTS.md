# LibreQuad — Agent & Developer Quick Map

Free/Libre marine & benthic photoquadrat analysis desktop app (Python 3.11+, PySide6, NumPy, Pillow) with bidirectional CPCe 4.1 compatibility and a 3-Domain Ecological Model (`BIOTIC` / `SUBSTRATE` / `EXCLUDED`).

## Commands (Use These Directly)

- **Run full test suite** (`.venv` uses stdlib `unittest`, NOT `pytest`):
  ```bash
  PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
  ```
- **Run a single test file**:
  ```bash
  PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests/test_cpce_parity_and_biotic_shield.py -v
  ```
- **Launch desktop app**: `./run_librequad.sh`

## Module Map (Where to Edit)

### Core (`src/librequad/core/`)
- `models.py`: Dataclasses (`EcologicalDomain`, `TaxonomyCatalog`, `QuadratAnnotation`, `PointAnnotation`, `ShapeAnnotation`, `ProjectManifest`).
- `taxonomy_io.py`: CPCe 3.6/4.1 `.txt` (including 4.1 hex-color headers), flexible CSV/plain species lists, `.lqcodes.json`, and automatic promotion of abiotic substrates (`Are`, `Mix`, `Roc`) out of `TWS`.
- `cpc_io.py`: Bidirectional CPCe 4.1 `.cpc` I/O (DPI-immune twips, `A..Z/a..z/A'..Z'` labels, `"Notes"` sentinel, 28 VB6 archive lines, `cp1252` + `\r\n`, `export_cpc_bundle`).
- `native_io.py`: Lossless `.lquad.json` and `.lqproj` I/O.
- `stats.py`: 3-Domain statistics (`analyze_quadrat`, `analyze_batch`, biodiversity indices strictly on `BIOTIC`, accumulation curves).
- `multivariate.py`: Pure-NumPy PCA, Dissimilarity, PCoA, UPGMA, convex hull, and `build_multivariate_matrix` / `run_multivariate_suite` (re-exports I/O & exporters for compatibility).
- `multivariate_io.py`: 3-Domain multivariate classifier, multi-folder/CSV ingestion, `inspect_sample_variables`, `extract_species_whitelist`.
- `geometry.py`, `sampling.py`, `image_pipeline.py`, `raw_and_lens.py`, `qaqc_timeseries.py`, `hotkeys.py`, `templates.py`.

### Exporters (`src/librequad/core/exporters/`)
- `cpce_workbook.py`: Unified 6-sheet CPCe workbook builder (`_raw`, `_imgsummary`, `_%cover`, summary, `_archive`, `Data Summary`) emitting both `.xlsx` (SpreadsheetML) and `.ods` (OpenFormula `of:=`), with Shannon/Simpson strictly on `BIOTIC` taxa.
- `ods_exporter.py`: `.ods` entry point (`layout="cpce"` default, `"3domains"` optional) + LibreOffice launcher.
- `r_csv_exporter.py`: 4-table R `vegan`/`tidyverse` CSV suite + `.xlsx` entry point.
- `multivariate_exporter.py`: Multivariate `.ods` and CSV exporters.
- `figure_exporter.py`: 300 DPI PNG/TIFF/PDF annotated photoquadrat plates.

### UI (`src/librequad/ui/`)
- `main_window.py`: Main window, menus, toolbar, batch explorer, file/folder/export orchestration.
- `code_assigner.py`: Fast 3-domain search, filter pills, quick chips, notes, progress.
- `taxonomy_editor.py`: 3-domain code editor + Paste List dialog.
- `canvas_view.py`, `loupe_widget.py`, `image_controls.py`, `stats_preview.py`, `theme.py`, `hotkey_edit.py`, `qt_compat.py`.
- `dialogs/multivariate_dialog.py`: Multivariate interactive dialog (Samples & Species/Variables tabs, whitelist, unlisted warning).
- `dialogs/multivariate_plots.py`: Vector plot widgets (`OrdinationBiplotWidget`, `DendrogramHeatmapWidget`, `ScreePlotWidget`).
- `dialogs/sampling_dialog.py`, `dialogs/lab_dialogs.py`, `dialogs/lens_dialog.py`, `dialogs/ai_dialog.py`.

### Localization (`src/librequad/i18n/`)
- `es.json` & `en.json`: **Must maintain exact 1:1 key parity** (enforced by `test_i18n_es_en_exact_key_parity`).

## Non-Negotiable Invariants
1. **3-Domain Rule:** `BIOTIC` + `SUBSTRATE` = 100% valid bottom; `EXCLUDED` (`TWS`) is excluded from denominator; biodiversity indices ($S$, $H'$, Simpson $1-D$, Pielou $J'$) use **`BIOTIC` only**.
2. **CPCe 4.1 VB6 Compatibility:** Export `.cpc` and `.txt` in `cp1252` + `\r\n`, Windows `\` separators, `"Notes"` in field 3, and 28 archive lines (`" "`) after points.
3. **Zero Mandatory Heavy Dependencies:** Core + exporters stay pure stdlib + NumPy/Pillow; Qt imports go through `ui/qt_compat.py`.
4. **Local Test Data:** `CPCe/` is gitignored local reference data; unit tests must stay self-contained when `CPCe/` is absent.
