# LibreQuad

**LibreQuad** es una aplicación científica de escritorio libre (**GNU GPLv3**), bilingüe (**Español / Inglés**), multiplataforma y **100 % offline** para el análisis ecológico de fotocuadrantes bentónicos, intermareales, submareales y arrecifales (conteo de puntos, áreas planares, longitudes, corrección de perspectiva y lentes submarinos, series temporales, control de calidad entre observadores e IA local opcional).

Está diseñada como reemplazo moderno y libre de **CPCe (*Coral Point Count with Excel extensions*)**, manteniendo **compatibilidad bidireccional con archivos `.cpc` y listas jerárquicas `.txt`**, y eliminando la dependencia de Microsoft Excel mediante exportación nativa a **LibreOffice Calc (`.ods`)** con fórmulas reales y matrices listas para **R (`vegan` / `tidyverse`)**.

---

## Características Principales

- **Modelo Ecológico de 3 Dominios (`BIOTIC` / `SUBSTRATE` / `EXCLUDED-TWS`):** `Biota + Sustrato = 100 %` del fondo válido observado (excluyendo artefactos `TWS`), calculando Riqueza ($S$), Shannon ($H'$ en $\ln$, $\log_2$, $\log_{10}$), Simpson ($1-D$), Números de Hill ($q_0, q_1, q_2$), Pielou ($J'$), Berger-Parker ($d$) y Margalef ($D_{Mg}$) exclusivamente sobre organismos vivos mientras exporta el sustrato físico como matriz ambiental paralela para `PERMANOVA`/`RDA`/`CCA`.
- **Compatibilidad Bidireccional CPCe 4.1:** Lectura y exportación exacta de `.cpc` (auto-calibración `twips ↔ px` inmune a 96/120 DPI y resolución multiplataforma de rutas Windows) y editor visual de listas `.txt` + 4 plantillas listas (*Arrecife de Coral*, *Intermareal Rocoso*, *Macroalgas/Kelp* y *Fondos Blandos/Fouling*).
- **Anotación Ultrarrápida por Teclado y Visor Submarino:** Buscador difuso instantáneo (`/` o `Ctrl+K`), **atajos auto-asignados secuenciales (`1–9, 0`, `Shift+1–Shift+0`, `Alt+1–Alt+0`)** personalizables con grabador de teclas en 1 clic, filtro por dominio (`Todos | Biota | Sustrato | TWS`), chips `Rápidos:` de especies frecuentes, vista limpia manteniendo `H`, autoguardado en lotes con estado por foto (`✓`, `◐`, `○`), arrastrar y soltar (Drag & Drop), deshacer/rehacer completo (`Ctrl+Z` / `Ctrl+Shift+Z`), temas **Océano Oscuro y Laboratorio Claro**, lupa dinámica `2×–12×`, filtros submarinos no destructivos con presets de 1 clic (*Agua Verde*, *Agua Azul*, *Sombra*), revelado RAW (`.ORF`, `.DNG`, `.CR2/.CR3`, `.NEF`, `.ARW`, TIFF 16-bit) y corrección óptica Brown-Conrady para GoPro y cúpulas.
- **Geometría Métrica y Salidas Científicas:** Homografía proyectiva de 4 esquinas del marco físico, áreas planares (`cm²`) y longitudes (`cm`) con edición interactiva de vértices y pestaña dedicada `Figuras`, libros nativos `.ods` y `.xlsx` autocontenidos con fórmulas vivas (`Data Summary` primero con QA/QC condicional de `TWS`, `FREQ_OCC_%`, `MEAN_BIOTIC_%` y diversidad por cuadrante/global, `Tidy_Data`, `Codefile_Dict`, `Diversity_Calc`, *Freeze Panes*, autofiltros y metadatos EXIF), suite CSV de 4 tablas para `vegan`/`tidyverse`, curvas Monte Carlo de estabilización/acumulación (`specaccum`) y láminas a 300 DPI (`PNG`/`TIFF`/`PDF`) con barra de escala y leyenda.
- **Laboratorio Científico, Análisis Multivariado e IA Local Desacoplada:** Suite multivariada multi-carpeta/multi-archivo (`Ctrl+M`: **PCA Biplot** con transformación Hellinger/Log/Z-score, **PCoA** sobre Bray-Curtis/Jaccard y **Dendrograma UPGMA + Mapa de Calor** con exportación a 300 DPI, `.ods` y CSV), concordancia inter-observador ($\kappa$ de Cohen multinivel + F1/Dice y matriz de confusión), matrices de transición de Markov `T0 → T1` para parcelas permanentes y asistente opcional de IA 100 % local para clasificación de puntos y trazado de colonias con 1 clic.

---

## Descarga e Instalación para Usuarios Finales (Sin Terminal)

Descarga el instalador para tu sistema operativo desde [**GitHub Releases**](https://github.com/GatoDulc3/LibreQuad/releases), o genéralo localmente:

| Plataforma | Paquete de Doble Clic | Comando de compilación local |
| :--- | :--- | :--- |
| **Ubuntu / Debian / Mint** | `librequad_0.3.0_all.deb` (menú + asociación `.cpc` / `.lquad.json`) | `bash packaging/linux/build_deb.sh` |
| **Linux Portable** | `LibreQuad-0.3.0-x86_64.AppImage` (ejecutable autónomo) | `bash packaging/linux/build_appimage.sh` |
| **Windows 10 / 11** | `LibreQuad-Setup.exe` (Inno Setup) y `.zip` portable | `pwsh packaging/windows/build_windows.ps1` |
| **macOS** | `LibreQuad-0.3.0-macOS.dmg` (`LibreQuad.app`) | `bash packaging/macos/build_dmg.sh` |

### Ejecución desde Código Fuente

```bash
./run_librequad.sh
# Instalar lanzador en el menú de escritorio local sin permisos root:
bash packaging/linux/install_desktop_launcher.sh
# Activar aceleración opcional [ai] (scikit-learn / onnxruntime):
.venv/bin/pip install -e ".[ai]"
```

---

## Documentación

- **[`docs/SPREADSHEET_GUIDE.md`](docs/SPREADSHEET_GUIDE.md): Guía Completa para Entender el Libro `.ods` / `.xlsx`** (mapa de las 9 pestañas, ecuaciones y fórmulas vivas de los 9 índices ecológicos, interpretación de `POOLED_%` vs `MEAN`, `FREQ_OCC_%`, `MEAN_BIOTIC_%`, semáforo QA/QC de `TWS` y scripts listos para R `tidyverse`/`vegan`).
- **[`docs/USER_MANUAL.md`](docs/USER_MANUAL.md): Manual Completo de Usuario y Referencia Científica** (instalación, atajos de teclado, ecuaciones de los 3 dominios, óptica RAW/GoPro, homografía, fórmulas `.ods`, scripts de ejemplo en R `vegan`/`ggplot2`, QA/QC Kappa de Cohen, series temporales `T0 → T1` e IA local).
- **[`docs/CPC_FORMAT_SPEC.md`](docs/CPC_FORMAT_SPEC.md): Especificación Técnica de Formatos** (`.cpc`, `.txt`, `.lquad.json` y `.lqproj`).

## Licencia

Distribuido bajo la licencia **GNU General Public License v3.0 (GPLv3)**. Ver [`LICENSE`](LICENSE).
