# Especificación Técnica de Formatos: CPCe 4.1 (`.cpc` / `.txt`) y Nativo (`.lquad.json`)

Este documento define las reglas exactas de lectura, conversión y escritura para garantizar **compatibilidad bidireccional con CPCe 4.1** y soporte completo de las funciones modernas de **LibreQuad** sin pérdida de datos.

---

## 1. Lista Jerárquica de Códigos de CPCe (`.txt`)

Los archivos de códigos de CPCe son archivos de texto plano delimitados por comas y comillas dobles (soportando codificaciones `UTF-8`, `Windows-1252` / `Latin-1`).

### Estructura línea por línea
1. **Conteo de grupos principales:** primera línea con un entero `M` (cantidad de categorías mayores / grupos funcionales).
2. **Definición de grupos principales (`M` líneas):**
   ```text
   "C","Coral"
   "MA","Macroalgae"
   "SUB","Abiotic Substrate"
   "TWS","Tape, Wand, Shadow"
   ```
3. **Definición de subcategorías / especies (hasta encontrar el separador de notas):**
   ```text
   "ACR","Acropora sp.","C"
   "ULV","Ulva lactuca","MA"
   "RKC","Bare Rock","SUB"
   "SHD","Shadow","TWS"
   ```
   Cada fila mapea `(codigo_especie, nombre_descriptivo, codigo_grupo_padre)`.
4. **Bloque de notas / modificadores:**
   Inicia con la línea literal:
   ```text
   NOTES, NOTES, NOTES
   ```
   Seguida de pares `"CODIGO_NOTA","Descripción"` (ej. `"BL","Bleached"`, `"EPI","Epibionts"`).

### Reglas ecológicas en LibreQuad: Modelo de 3 Dominios (`BIOTIC` / `SUBSTRATE` / `EXCLUDED`)

Para evitar el problema clásico de CPCe (donde el sustrato libre contaminaba los índices de diversidad biológica o se perdía dentro de `TWS`), cada grupo mayor pertenece a uno de **3 dominios ecológicos**:

1. **`BIOTIC` (Biota / Organismos vivos):**
   - Corales, macroalgas, esponjas, ascidias, bivalvos, cirripedios, briozoos, pastos marinos, etc.
   - Suma al **100% del fondo válido observado** (`N_valid = N_biotic + N_substrate`).
   - Es el **único dominio** utilizado para calcular **Riqueza de especies ($S$), Shannon-Wiener ($H'$), Simpson ($1-D$ y $D$), Equitatividad de Pielou ($J'$)**, `% de composición biótica relativa` (`n_i / N_biotic`) y la matriz principal de especies (`community_matrix.csv`) para `vegan` en R.
2. **`SUBSTRATE` (Sustrato abiótico natural / espacio libre):**
   - Categorías discriminadas por defecto (personalizables): **Duro / Roca consolidada** (`HARD`), **Blando / Fango-Limo** (`SOFT`), **Arena** (`SAND`), **Grava / Cascajo / Rodados** (`GRAV`), **Conchilla / Biodetrito** (`SHLL`), **Mixto** (`MIXD`) y **Sustrato artificial** (`ARTF`).
   - **Sí suma al 100% del fondo válido observado** (`n_i / N_valid`), cuantificando espacio libre disponible y composición física del hábitat.
   - **No entra** en los índices de diversidad biológica ($H'$, Simpson, $S$, $J'$).
   - Se exporta como pestaña/bloque dedicado en LibreOffice Calc (`.ods`) y como tabla paralela de **covariables ambientales/hábitat (`substrate_env_matrix.csv`)** lista para análisis multivariados en R (`RDA`, `CCA`, `PERMANOVA` / `adonis2`).
3. **`EXCLUDED` (Artefactos / Área no observable — compatible con `TWS`):**
   - Marco del cuadrante, cinta, varilla, sombra oscura, burbuja, sedimento en suspensión o zona fuera de foco (`TWS`: *Tape, Wand, Shadow, Frame, Blur*).
   - Se **excluye del denominador del fondo válido** (`N_valid = N_total - N_excluded`) porque oculta qué había realmente debajo, reportándose aparte sobre `N_total` como indicador de calidad fotográfica (con alerta configurable si supera ej. 20–30%).

#### Compatibilidad transparente con `.txt` y `.cpc` de CPCe 4.1
- Al **exportar** a `.txt` / `.cpc` estándar de CPCe 4.1, los tres dominios se escriben como grupos mayores válidos de CPCe (por ejemplo `"SUB","Abiotic Substrate"` y `"TWS","Tape, Wand, Shadow"`), manteniendo compatibilidad 100% con colegas en Windows.
- En el catálogo nativo (`.lqcodes.json`) —y al reimportar listas `.txt` mediante reglas por código (`TWS` $\rightarrow$ `EXCLUDED`; `SUB`/`Abiotic` $\rightarrow$ `SUBSTRATE`; resto $\rightarrow$ `BIOTIC`, editable en la UI)— LibreQuad preserva siempre el dominio exacto de cada grupo.
- Incluye plantillas preconfiguradas con los 3 dominios para **Arrecife de Coral**, **Intermareal Rocoso**, **Praderas de Macroalgas** y **Fondos Blandos / Fouling**.

---

## 2. Archivo de Anotación de CPCe (`.cpc`)

### Problema clásico de CPCe y solución robusta en LibreQuad
CPCe fue escrito en Visual Basic 6, por lo que:
1. Guarda rutas absolutas de Windows (`C:\Users\Lab\Transect1\IMG_001.JPG`).
2. Guarda dimensiones y coordenadas en **twips** (donde normalmente `1 píxel = 15 twips` a 96 DPI, pero cambia a `12 twips` si Windows tenía zoom de pantalla al 125% / 120 DPI).

**Regla de oro de conversión (`twips <-> px`):**
- Al **abrir** un `.cpc` junto a su imagen real `(W_px, H_px)`:
  ```text
  factor_x = W_px / header_width_twips
  factor_y = H_px / header_height_twips
  x_px = x_twips * factor_x
  y_px = y_twips * factor_y
  ```
  Esto hace que LibreQuad posicione los puntos con **precisión sub-píxel independientemente del DPI de Windows** donde se creó el archivo. Si la imagen aún no está disponible, se usa el estándar `15.0 twips/px`.
- Al **exportar** a `.cpc`, se normaliza siempre al estándar `15 twips/px` (`W_twips = W_px * 15`, `H_twips = H_px * 15`) para que CPCe 4.1 en Windows lo abra sin desplazamientos.

### Resolución multiplataforma de rutas
Al abrir un `.cpc` con rutas tipo `D:\Campaña2024\Sitio1\DSC0102.JPG`:
1. Normalizar `\` a `/`.
2. Buscar el nombre de archivo (`DSC0102.JPG`, insensible a mayúsculas/minúsculas `.jpg`/`.JPG`) primero en el mismo directorio del `.cpc`, luego en subcarpetas relativas coincidentes, y finalmente ofrecer re-vinculación por lotes si la carpeta de fotos se movió.

### Bloques internos del `.cpc`
1. **Línea 1 (Cabecera):**
   `"RutaCodigos.txt","RutaImagen.jpg",W_twips,H_twips,DisplayW_twips,DisplayH_twips`
2. **Líneas 2 a 5 (Borde activo del cuadrante):**
   Cuatro pares `X_twips,Y_twips` definiendo los límites del área muestreada.
3. **Línea 6 (Cantidad de puntos `P`):** entero `P`.
4. **Siguientes `P` líneas (Coordenadas):** `X_twips,Y_twips` para cada punto `1..P`.
5. **Siguientes `P` líneas (Clasificación):** `"Etiqueta","CodigoSubcategoria","CodigoNota",...` para cada punto `1..P`.
6. **Bloques opcionales de calibración y áreas/longitudes:** escala física (`twips por unidad métrica`) y lista de geometrías (polígonos, óvalos, trazos libres y líneas) con sus vértices en twips y código taxonómico asignado.

---

## 3. Formato Moderno Nativo de LibreQuad (`.lquad.json` y `.lqproj`)

Para no perder funciones modernas que `.cpc` no soporta, LibreQuad trabaja nativamente con JSON estructurado (legible por humanos, amigable con Git y R/Python):

- **Por imagen (`<imagen>.lquad.json`):**
  - `schema_version`: `"1.0"`
  - `image`: ruta relativa, dimensiones en píxeles `(width, height)`, hash SHA-256 opcional y metadatos EXIF (`datetime`, `gps_lat`, `gps_lon`, `camera_model`, `depth_m`).
  - `preprocessing`:
    - `lens_correction`: perfil de cámara/cúpula (`k1, k2, k3, p1, p2`) no destructivo.
    - `perspective_homography`: los 4 vértices fuente marcados sobre el marco físico + dimensiones reales del marco (`frame_width_cm`, `frame_height_cm`) y matriz `3x3`.
    - `visual_filters`: `brightness`, `contrast`, `gamma`, `deblue_degreen`, `clahe_clip`, `sharpen` (aplicados en memoria sobre la vista, nunca sobrescriben la foto original).
  - `sampling`:
    - `active_bounds_px`: polígono/rectángulo activo y configuración de grilla virtual `rows x cols`.
    - `method`: `simple_random` | `stratified_random` | `uniform_grid` | `fixed_matrix` | `imported_cpc`, más `random_seed` para **100% de reproducibilidad científica**.
  - `points`: lista de `{id, label, x_px, y_px, code, notes: [], observer, timestamp, source: "manual"|"ai", confidence}`.
  - `shapes`: lista de mediciones planares y lineales `{id, type: "polygon"|"freehand"|"ellipse"|"polyline", vertices_px: [...], code, notes: [], area_cm2, perimeter_cm, length_cm}`.
  - `quadrat_tracking`: `{permanent_plot_id, campaign_timepoint, transect_id, site_id, replicate}`.
- **Por campaña/lote (`proyecto.lqproj`):**
  - Referencia a la taxonomía activa (`.txt` o `.lqcodes.json`), estructura jerárquica `Sitio -> Transecta -> Cuadrante -> Serie Temporal`, registro de observadores y plantillas de exportación `.ods` / `R-vegan`.
