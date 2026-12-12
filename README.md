# LibreQuad

**LibreQuad** es una aplicación de escritorio libre (**GNU GPLv3**), bilingüe (**Español / Inglés**), multiplataforma y **100 % offline** para el análisis ecológico de fotocuadrantes bentónicos y marinos (conteo de puntos, áreas planares, longitudes, corrección de perspectiva y lentes submarinos, series temporales, control de calidad entre observadores e IA local opcional).

Está diseñada como reemplazo moderno y libre de **CPCe (Coral Point Count with Excel extensions)**, manteniendo **compatibilidad bidireccional con archivos `.cpc` y listas jerárquicas `.txt`**, y eliminando la dependencia de Microsoft Excel mediante exportación nativa a **LibreOffice Calc (`.ods`)** con fórmulas reales y matrices listas para **R (`vegan` / `tidyverse`)**.

---

## Características Principales

- **Modelo Ecológico de 3 Dominios (`BIOTIC` / `SUBSTRATE` / `EXCLUDED-TWS`):** `Biota + Sustrato = 100 %` del fondo válido observado (excluyendo artefactos `TWS`), calculando Riqueza ($S$), Shannon ($H'$), Simpson ($1-D$) y Pielou ($J'$) exclusivamente sobre organismos vivos mientras exporta el sustrato físico como matriz ambiental paralela.
- **Compatibilidad Bidireccional CPCe 4.1:** Lectura y exportación exacta de `.cpc` (auto-calibración `twips ↔ px` inmune a 96/120 DPI y resolución de rutas Windows en Linux/macOS) y editor visual de listas `.txt` + 4 plantillas listas (Arrecife de Coral, Intermareal Rocoso, Macroalgas/Kelp y Fondos Blandos/Fouling).
- **Anotación Ultrarrápida y Visor Submarino:** Buscador difuso por teclado (`Ctrl+K` / `/`), lupa dinámica `2×–12×`, auto-avance, filtros submarinos no destructivos en tiempo real, revelado RAW (`.ORF`, `.DNG`, `.CR2/.CR3`, `.NEF`, `.ARW`) y corrección radial/tangencial para GoPro y cúpulas.
- **Geometría Métrica y Salidas Científicas:** Homografía de 4 esquinas del marco físico, áreas planares (`cm²`) y longitudes (`cm`), libros `.ods` de 6 pestañas para LibreOffice Calc, suite CSV para `vegan`/`tidyverse`, curvas de acumulación Monte Carlo y láminas a 300 DPI (`PNG`/`TIFF`/`PDF`).
- **Laboratorio e IA Local Desacoplada:** Concordancia inter-observador ($\kappa$ de Cohen multinivel), matrices de transición de Markov `T0 → T1` para parcelas permanentes y plugin opcional de IA local (`[ai]`) para clasificación asistida de puntos y trazado de colonias con 1 clic.

---

## Instalación para Usuarios Finales (Sin Terminal)

| Plataforma | Paquete de Doble Clic | Cómo generarlo localmente |
| :--- | :--- | :--- |
| **Ubuntu / Debian / Mint** | `dist/librequad_0.1.0_all.deb` (menú + asociación `.cpc` / `.lquad.json`) | `bash packaging/linux/build_deb.sh` |
| **Linux Portable** | `dist/LibreQuad-0.1.0-x86_64.AppImage` (ejecutable autónomo) | `bash packaging/linux/build_appimage.sh` |
| **Windows 10 / 11** | `LibreQuad-Setup.exe` (Inno Setup) y `.zip` portable | `pwsh packaging/windows/build_windows.ps1` |
| **macOS** | `LibreQuad-0.1.0-macOS.dmg` (`LibreQuad.app`) | `bash packaging/macos/build_dmg.sh` |

También se compilan automáticamente para los 3 sistemas operativos mediante GitHub Actions en [`.github/workflows/build-installers.yml`](.github/workflows/build-installers.yml).

### Ejecución Rápida desde Código Fuente (Desarrollo)

```bash
./run_librequad.sh
# Instalar lanzador en el menú de escritorio local sin permisos root:
bash packaging/linux/install_desktop_launcher.sh
# Activar aceleración opcional [ai] (scikit-learn / onnxruntime):
.venv/bin/pip install -e ".[ai]"
```

---

## Documentación

- [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md): **Manual Rápido de Usuario Bilingüe (Español / English)**.
- [`docs/MASTER_PLAN.md`](docs/MASTER_PLAN.md): Arquitectura completa y plan de implementación en **10 fases autocontenidas**.
- [`docs/CPC_FORMAT_SPEC.md`](docs/CPC_FORMAT_SPEC.md): Especificación técnica de formatos `.cpc`, `.txt`, `.lquad.json` y `.lqproj`.
- [`docs/PROGRESS.md`](docs/PROGRESS.md): Tablero de seguimiento y registro completo de las 10 fases.

## Licencia

Distribuido bajo la licencia **GNU General Public License v3.0 (GPLv3)**. Ver [`LICENSE`](LICENSE).
