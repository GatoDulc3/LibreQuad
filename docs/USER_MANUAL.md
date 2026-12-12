# LibreQuad — Manual Rápido de Usuario / Quick User Manual (ES / EN)

> **Español:** Salta a la [Sección 1 (Guía en Español)](#1-guía-rápida-en-español)  
> **English:** Jump to [Section 2 (English Quick Guide)](#2-english-quick-user-guide)

---

## 1. Guía Rápida en Español

### 1.1 Instalación sin Terminal (Doble Clic)
- **Ubuntu / Debian / Linux Mint (`.deb`):** Haz doble clic sobre `librequad_0.1.0_all.deb` para instalar con el Centro de Aplicaciones / GDebi (o `sudo apt install ./librequad_0.1.0_all.deb`). Crea automáticamente el ícono **LibreQuad** en el menú de aplicaciones y asocia archivos `.cpc`, `.lquad.json` y `.lqproj`.
- **Cualquier distribución Linux (`.AppImage`):** Marca el archivo `LibreQuad-0.1.0-x86_64.AppImage` como ejecutable (*Propiedades → Permisos → Permitir ejecutar*) y haz doble clic. No requiere instalación ni permisos de administrador.
- **Windows 10 / 11 (`LibreQuad-Setup.exe` o `.zip` portable):** Ejecuta `LibreQuad-Setup.exe` para crear el acceso directo en el Escritorio y asociar tus archivos `.cpc` heredados de CPCe 4.1, o descomprime el `.zip` portable en cualquier carpeta o pendrive.
- **macOS (`LibreQuad-0.1.0-macOS.dmg`):** Abre la imagen `.dmg` y arrastra **LibreQuad.app** a `Applications`.

### 1.2 Migración Directa desde CPCe 4.1 (`.cpc` y `.txt`)
1. **Listas de códigos `.txt`:** Ve a **Muestreo y Códigos → Cargar archivo de códigos (`Ctrl+T` para editar)** y selecciona tu archivo `.txt` original de CPCe. LibreQuad detecta automáticamente codificaciones `UTF-8` o `Windows-1252`, preserva `NOTES, NOTES, NOTES` y clasifica cada grupo mayor en los **3 Dominios Ecológicos**.
2. **Archivos `.cpc` de Windows:** Abre cualquier `.cpc` (`Ctrl+O`) o carpeta completa (`Ctrl+Shift+O`). LibreQuad resuelve automáticamente rutas antiguas tipo `C:\Campaña\Foto1.JPG` en Linux/macOS y auto-calibra `twips ↔ píxeles` contra la imagen real (eliminando el desplazamiento clásico entre pantallas a 96 y 120 DPI).
3. **Intercambio con colegas:** Guarda en formato nativo enriquecido **`.lquad.json` (`Ctrl+S`)** o exporta de vuelta a **`.cpc` compatible con CPCe 4.1 (`Ctrl+Shift+S`)**.

### 1.3 El Modelo Ecológico de 3 Dominios
A diferencia de CPCe clásico —donde el sustrato abiótico libre contaminaba Shannon ($H'$) y la riqueza ($S$) o se perdía mezclado con sombras—, LibreQuad separa estrictamente:
- **`BIOTA` (`BIOTIC`):** Organismos vivos (corales, macroalgas, invertebrados sésiles). Suma al **100 % del fondo válido** y es el **único dominio** que entra en $S$, Shannon ($H'$ en $\ln$, $\log_2$, $\log_{10}$), Simpson ($1-D$), Pielou ($J'$) y `community_matrix.csv` para `vegan`.
- **`SUSTRATO` (`SUBSTRATE`):** Espacio libre / hábitat físico (roca/duro, fango/blando, arena, grava, conchilla, mixto, artificial). **Sí suma al 100 % del fondo válido** (`Biota + Sustrato = 100 %`), **no contamina** los índices biológicos y se exporta como matriz ambiental `substrate_env_matrix.csv` para `RDA`/`CCA`/`PERMANOVA`.
- **`TWS` (`EXCLUDED`):** Marco, cinta, varilla, sombra, burbuja o desenfoque. Se **excluye del denominador del fondo válido** y se reporta aparte como control de calidad fotográfico.

### 1.4 Flujo Ultrarrápido de Anotación y Teclado
| Acción | Atajo | Descripción |
| :--- | :---: | :--- |
| Abrir foto / `.cpc` / `.lquad.json` | `Ctrl+O` | Soporta JPG, PNG, TIFF 16-bit y RAW (`.ORF`, `.DNG`, `.CR2`, `.NEF`, `.ARW`) |
| Abrir carpeta / lote de campaña | `Ctrl+Shift+O` | Carga toda la transecta en el panel izquierdo |
| Generar / superponer puntos | `Ctrl+G` | Aleatorio simple, estratificado `F×C × N`, grilla uniforme o matriz fija |
| **Buscador difuso instantáneo** | `Ctrl+K` o `/` | Escribe 2–3 letras + `Enter`: asigna código y salta al siguiente punto libre con la lupa |
| Atajo directo por especie | `1 tecla` | Pulsa la tecla configurada en el editor de códigos (`Ctrl+T`) |
| Punto anterior / siguiente | `RePág` / `AvPág` | Navega puntos centrando la **Lupa Dinámica (2×–12×)** |
| Deshacer última asignación | `Ctrl+Z` | Revierte código y notas del punto anterior |
| Guardar `.lquad.json` / Exportar `.cpc` | `Ctrl+S` / `Ctrl+Shift+S` | Guardado nativo sin pérdida o compatible CPCe 4.1 |

### 1.5 Geometría, Áreas Planares, RAW, Laboratorio e IA Opcional
- **Filtros submarinos y lentes:** En el panel derecho ajusta en tiempo real (sin alterar el archivo original) brillo, contraste, gamma, compensación azul/verde y *dehaze*. Usa **Geometría → Corrección de lente** para cámaras GoPro / Olympus TG / cúpulas.
- **Perspectiva de 4 esquinas y áreas (`cm²`):** Usa **Geometría → Enderezar perspectiva (4 esquinas)** marcando las 4 esquinas internas del cuadrante e ingresando su ancho/alto real en `cm` (calibra `px/cm` automáticamente), o calibra con regla. Luego mide colonias con **Polígono**, **Mano alzada**, **Elipse** o **Longitud**.
- **Salidas sin Excel:**
  - `Ctrl+Alt+E`: Genera un libro nativo **LibreOffice Calc (`.ods`)** de 6 pestañas con estilos y fórmulas `SUM`/`AVERAGE`/`STDEV` y lo abre directo en Calc.
  - `Ctrl+Shift+E`: Exporta las 4 tablas CSV listas para **R (`vegan` y `tidyverse`)**.
  - `Ctrl+I` / `Ctrl+P`: Vista previa estadística con **curva de acumulación Monte Carlo (`specaccum`)** y exportación de láminas científicas a **300 DPI (PNG/TIFF/PDF)** con barra de escala y leyenda.
- **Laboratorio Científico:** Menú **Laboratorio** para **Control de Calidad Inter-Observador ($\kappa$ de Cohen multinivel)** y **Series Temporales de Parcelas Permanentes (`T0 → T1`)** con matrices de transición de Markov (persistencia, reclutamiento y mortalidad).
- **Asistente Local de IA (`Ctrl+Shift+A` / `Ctrl+Alt+A`):** 100 % local y offline. Entrena un clasificador rápido sobre tus propios cuadrantes anotados para pre-clasificar puntos con umbral de confianza, o activa **1-Clic Colonia** para trazar automáticamente el polígono planar de una colonia con un solo clic.

---

## 2. English Quick User Guide

### 2.1 Zero-Terminal Double-Click Installation
- **Ubuntu / Debian (`.deb`):** Double-click `librequad_0.1.0_all.deb` to install via App Center / GDebi (or `sudo apt install ./librequad_0.1.0_all.deb`). Adds the **LibreQuad** menu icon and registers `.cpc`, `.lquad.json`, and `.lqproj` file associations.
- **Portable Linux (`.AppImage`):** Mark `LibreQuad-0.1.0-x86_64.AppImage` as executable and double-click to run on any Linux distribution without root access.
- **Windows 10 / 11 (`LibreQuad-Setup.exe` or portable `.zip`):** Run `LibreQuad-Setup.exe` for a classic graphical wizard (Desktop shortcut + `.cpc` file association), or unzip the portable archive anywhere.
- **macOS (`LibreQuad-0.1.0-macOS.dmg`):** Open the `.dmg` disk image and drag **LibreQuad.app** into `Applications`.

### 2.2 Seamless Migration from CPCe 4.1 (`.cpc` & `.txt`)
- Open legacy CPCe `.txt` code files (`UTF-8` or `Windows-1252`) via **Sampling & Codes → Load code file** or edit visually with `Ctrl+T`.
- Open legacy `.cpc` files (`Ctrl+O`) created on Windows: LibreQuad automatically resolves Windows paths (`C:\Transect1\IMG_01.JPG`) case-insensitively on Linux/macOS and auto-calibrates `twips ↔ pixels` against actual image dimensions so points never shift regardless of Windows 96 vs. 120 DPI scaling.
- Save enriched annotations as **`.lquad.json` (`Ctrl+S`)** or export back to **CPCe 4.1 `.cpc` (`Ctrl+Shift+S`)**.

### 2.3 The 3-Domain Ecological Model
LibreQuad eliminates abiotic contamination of diversity indices by separating every category into three ecological domains:
1. **`BIOTIC`:** Living organisms. Counts toward **100% of valid benthic bottom** and is the **only domain** used for Species Richness ($S$), Shannon-Wiener ($H'$ in $\ln$, $\log_2$, $\log_{10}$), Simpson ($1-D$), Pielou's Evenness ($J'$), and `community_matrix.csv` (`R vegan`).
2. **`SUBSTRATE`:** Abiotic free space / physical habitat (hard rock, mud/silt, sand, gravel, shell hash, mixed, artificial). Counts toward **100% of valid benthic bottom** (`Biotic + Substrate = 100%`), **never contaminates** biological diversity indices, and exports cleanly to `substrate_env_matrix.csv` for `RDA`/`CCA`/`PERMANOVA`.
3. **`EXCLUDED` (`TWS`):** Frame, tape, wand, shadow, bubble, or blur. Excluded from the valid bottom denominator and tracked separately for photographic quality control.

### 2.4 Keyboard Shortcuts, Geometry, Calc/R Exports & Local AI
- **Language Switch:** Toggle **Español (ES) / English (EN)** live at any time from the top toolbar or **Language** menu.
- **Fast Point Annotation:** Press `Ctrl+G` to overlay stratified/random/grid/fixed-matrix points. Press `Ctrl+K` (or `/`), type 2–3 letters of a code or species name, and press `Enter` — LibreQuad assigns the point and auto-advances the **Dynamic Loupe** to the next unassigned point.
- **Geometry & Camera RAW:** Load underwater `.ORF`, `.DNG`, `.CR2/.CR3`, `.NEF`, `.ARW` files directly, undistort GoPro/dome lenses (**Geometry → Lens Correction**), rectify oblique frames (**4 Corners**), and trace planar areas (`cm²`) or lengths (`cm`).
- **LibreOffice Calc & R (`vegan`) Exports:** Press `Ctrl+Alt+E` to generate and open a 6-sheet formatted `.ods` workbook with live OpenFormula (`SUM`, `AVERAGE`, `STDEV`) equations, `Ctrl+Shift+E` for R `vegan`/`tidyverse` matrices, `Ctrl+I` for Monte Carlo species accumulation curves, and `Ctrl+P` for 300 DPI publication figures (PNG/TIFF/PDF).
- **Laboratory & Optional Local AI:** Use **Laboratory** for inter-observer **Cohen's Kappa ($\kappa$)**, permanent-quadrat **Time-Series (`T0 → T1`)** Markov transition matrices, and the **Local AI Assistant (`Ctrl+Shift+A` / `Ctrl+Alt+A`)** to train a local patch classifier on your own quadrats or trace colony polygons with a single click (`Esc` to exit tool mode).
