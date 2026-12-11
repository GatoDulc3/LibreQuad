# LibreQuad — Tablero de Progreso por Fases (`PROGRESS.md`)

> **Instrucciones para retomar en cualquier sesión nueva:**
> 1. Lee este archivo (`docs/PROGRESS.md`) para identificar la **Fase Actual**.
> 2. Lee únicamente la fase correspondiente en [`docs/MASTER_PLAN.md`](MASTER_PLAN.md) (y [`docs/CPC_FORMAT_SPEC.md`](CPC_FORMAT_SPEC.md) si toca archivos `.cpc`/`.txt`).
> 3. Implementa la fase, ejecuta `.venv/bin/python -m unittest discover -s tests -v` (compatible también con `pytest`), actualiza la tabla de abajo y haz un commit en Git.

## Estado General

- **Repositorio:** `/home/david_pc/Proyectos/LibreQuad`
- **Fase Actual Siguiente:** **Fase 3 — Visor Gráfico Qt, Lupa Dinámica, Filtros Submarinos y EXIF/GPS**
- **Última actualización:** 2026-12-11 (Fase 2 completada y verificada)

## Checklist de Fases

| Fase | Nombre | Estado | Tests | Commit / Notas |
| :---: | :--- | :---: | :---: | :--- |
| **0** | Diseño de arquitectura, especificación `.cpc` y hoja de ruta | `[x] Completada` | N/A | Línea base de documentación en `docs/` (`6143eb8`) |
| **1** | Cimientos, modelos (3 dominios: Biota/Sustrato/TWS), i18n y códigos `.txt` | `[x] Completada` | `9/9 OK` | `models.py`, `taxonomy_io.py`, `templates.py`, `i18n` (`23d74f8`) |
| **2** | Motor bidireccional `.cpc` + `.lquad.json` y muestreo reproducible | `[x] Completada` | `18/18 OK` | `cpc_io.py` (inmune a DPI + rutas Win), `native_io.py`, `sampling.py` |
| **3** | Visor Qt6, lupa dinámica, filtros submarinos y EXIF/GPS | `[ ] Pendiente` | Pendiente | `QGraphicsView`, brillo/contraste/azul-verde no destructivo |
| **4** | Flujo rápido de anotación por teclado/ratón y editor `.txt` | `[ ] Pendiente` | Pendiente | Buscador difuso, auto-avance con lupa, guardar `.cpc` |
| **5** | Perspectiva 4 esquinas (homografía), escala y áreas/longitudes | `[ ] Pendiente` | Pendiente | Polígonos, elipses, mano alzada, longitudes en `cm`/`cm²` |
| **6** | Estadísticas (3 dominios), LibreOffice (`.ods`) y R (`vegan` biota + sustrato) | `[ ] Pendiente` | Pendiente | Sustrato no contamina Shannon/Riqueza; exporta matriz hábitat |
| **7** | Vista previa estadística, curva de acumulación y figuras PNG/PDF | `[ ] Pendiente` | Pendiente | Fotos anotadas con barra de escala y leyenda para *papers* |
| **8** | QA/QC inter-observador (Kappa de Cohen) y series temporales `T0->T1` | `[ ] Pendiente` | Pendiente | Concordancia entre observadores y parcelas permanentes |
| **9** | Soporte RAW submarino (`.ORF`/`.DNG`/`.CR2`) y lentes GoPro | `[ ] Pendiente` | Pendiente | Revelado RAW no destructivo y corrección ojo de pez |
| **10** | Plugin opcional IA (`[ai]`) e instaladores (`.deb`, `.AppImage`, `Setup.exe`) | `[ ] Pendiente` | Pendiente | Instaladores doble clic sin Python + workflow GitHub Actions |

## Registro de Sesiones

- **2026-12-11 (Sesión 0 — Diseño):** Definición completa de requerimientos mediante entrevista (`/grill-me`). Creación del repositorio `/home/david_pc/Proyectos/LibreQuad` bajo GPLv3 con arquitectura desacoplada (`core` + `ui` + `plugins`) en 10 fases tolerantes a límites de tokens.
- **2026-12-11 (Fase 1):** Configuración de `pyproject.toml` y `.venv` (`--system-site-packages`, con acceso a `numpy 2.3.5`, `Pillow 12.1.1` y `PyQt5` del sistema + `.pth` editable). Implementados `i18n` (`es.json`/`en.json` con observadores), `core/models.py` (3 dominios `BIOTIC`, `SUBSTRATE`, `EXCLUDED` + buscador difuso), `core/taxonomy_io.py` (CPCe 4.1 `.txt` round-trip UTF-8/CP1252 y `.lqcodes.json` nativo) y `core/templates.py` (4 plantillas bilingües con 7 clases de sustrato discriminadas). Suite `unittest` 9/9 en verde.
- **2026-12-11 (Fase 2):** Implementados `core/sampling.py` (aleatorio simple con distancia mínima, aleatorio estratificado `RxC x N`, grilla uniforme centrada/intersección y matriz fija normalizada `.lqmatrix.json`), `core/cpc_io.py` (parser/exportador `.cpc` bidireccional con auto-calibración `twips <-> px` inmune a 96/120 DPI contra cabecera Pillow, resolución insensible a mayúsculas de rutas Windows en Linux y re-escalado offline) y `core/native_io.py` (`.lquad.json` y `.lqproj` con rutas relativas portables). Suite `unittest` acumulada 18/18 en verde.
