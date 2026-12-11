# LibreQuad

**LibreQuad** es una aplicación de escritorio libre (GPLv3), multiplataforma y 100% offline para el análisis ecológico de fotocuadrantes bentónicos y marinos (conteo de puntos, áreas planares, longitudes, series temporales y control de calidad entre observadores).

Está diseñada como reemplazo moderno y libre de **CPCe (Coral Point Count with Excel extensions)**, manteniendo **compatibilidad bidireccional con archivos `.cpc` y listas jerárquicas `.txt`**, eliminando la dependencia de Microsoft Excel mediante exportación nativa a **LibreOffice Calc (`.ods`)** y matrices listas para **R (`vegan` / `tidyverse`)**.

## Documentación de Diseño y Seguimiento por Fases

Para permitir un desarrollo modular tolerante a cortes de sesión o límites de contexto/tokens, toda la arquitectura y el estado actual del proyecto viven en `docs/`:

- [`docs/MASTER_PLAN.md`](docs/MASTER_PLAN.md): Arquitectura completa y plan de implementación dividido en **10 fases autocontenidas**.
- [`docs/CPC_FORMAT_SPEC.md`](docs/CPC_FORMAT_SPEC.md): Especificación técnica del formato legado `.cpc` / `.txt` (conversión de *twips*, rutas multiplataforma) y del formato nativo `.lquad.json`.
- [`docs/PROGRESS.md`](docs/PROGRESS.md): Tablero vivo de progreso, criterios de aceptación y guía rápida para retomar el desarrollo en cualquier sesión.

## Licencia

Distribuido bajo la licencia **GNU General Public License v3.0 (GPLv3)**. Ver [`LICENSE`](LICENSE).
