# Manual Completo de Usuario y Referencia Científica — LibreQuad

**Versión:** `0.1.0`  
**Licencia:** GNU General Public License v3.0 (`GPLv3`)  
**Plataformas:** Linux (`.deb`, `.AppImage`), Windows (`Setup.exe`, `.zip` portable) y macOS (`.app`, `.dmg`)  
**Idiomas de interfaz:** Español (`ES`) e Inglés (`EN`) conmutables en tiempo real  

---

## Índice General

1. [Introducción y Propósito Científico](#1-introducción-y-propósito-científico)
2. [Instalación y Ejecución (Sin Terminal y Desde Código Fuente)](#2-instalación-y-ejecución-sin-terminal-y-desde-código-fuente)
3. [Anatomía de la Interfaz Gráfica y Cambio de Idioma en Vivo](#3-anatomía-de-la-interfaz-gráfica-y-cambio-de-idioma-en-vivo)
4. [El Modelo Ecológico de 3 Dominios (`BIOTA` · `SUSTRATO` · `TWS`)](#4-el-modelo-ecológico-de-3-dominios-biota--sustrato--tws)
5. [Gestión Taxonómica, Plantillas y Editor Visual de Códigos (`Ctrl+T`)](#5-gestión-taxonómica-plantillas-y-editor-visual-de-códigos-ctrlt)
6. [Compatibilidad Bidireccional con CPCe 4.1 (`.cpc`) y Formato Nativo (`.lquad.json`)](#6-compatibilidad-bidireccional-con-cpce-41-cpc-y-formato-nativo-lquadjson)
7. [Borde Activo, Grilla Virtual y Diseño de Muestreo de Puntos (`Ctrl+G`)](#7-borde-activo-grilla-virtual-y-diseño-de-muestreo-de-puntos-ctrlg)
8. [Flujo Ultrarrápido de Anotación: Teclado, Ratón, Lupa Dinámica y Notas](#8-flujo-ultrarrápido-de-anotación-teclado-ratón-lupa-dinámica-y-notas)
9. [Fotografía Submarina: Filtros No Destructivos, Archivos RAW y Lentes GoPro/Cúpula](#9-fotografía-submarina-filtros-no-destructivos-archivos-raw-y-lentes-goprocúpula)
10. [Geometría Métrica: Perspectiva de 4 Esquinas, Escala y Áreas/Longitudes (`cm²` y `cm`)](#10-geometría-métrica-perspectiva-de-4-esquinas-escala-y-áreaslongitudes-cm²-y-cm)
11. [Motor Estadístico, Curvas de Acumulación (`Ctrl+I`) y Exportaciones (Calc `.ods`, R `vegan`, `.xlsx` y Láminas 300 DPI)](#11-motor-estadístico-curvas-de-acumulación-ctrli-y-exportaciones-calc-ods-r-vegan-xlsx-y-láminas-300-dpi)
12. [Laboratorio Científico: Control de Calidad Inter-Observador ($\kappa$ de Cohen) y Series Temporales (`T0 → T1`)](#12-laboratorio-científico-control-de-calidad-inter-observador-κ-de-cohen-y-series-temporales-t0--t1)
13. [Asistente Local de Inteligencia Artificial (`Ctrl+Shift+A` y `Ctrl+Alt+A`)](#13-asistente-local-de-inteligencia-artificial-ctrlshifta-y-ctrlalta)
14. [Referencia Maestra de Atajos de Teclado](#14-referencia-maestra-de-atajos-de-teclado)
15. [Solución de Problemas Frecuentes (FAQ)](#15-solución-de-problemas-frecuentes-faq)
16. [English Executive Reference & Quick Guide](#16-english-executive-reference--quick-guide)

---

## 1. Introducción y Propósito Científico

**LibreQuad** es una plataforma científica de escritorio libre, gratuita y **100 % offline** diseñada para el análisis cuantitativo de fotocuadrantes bentónicos, intermareales, submareales y arrecifales.

Nace para resolver las limitaciones históricas de **CPCe (*Coral Point Count with Excel extensions*)**:
- **Compatibilidad total hacia atrás y hacia adelante:** Abre y guarda archivos `.cpc` y listas jerárquicas de códigos `.txt` de CPCe 4.1 sin pérdida de coordenadas ni errores por escalado de pantalla en Windows (96 vs. 120 DPI).
- **Cero dependencia de Microsoft Windows o Microsoft Excel:** Funciona nativamente en Linux, Windows y macOS, exportando libros nativos **LibreOffice Calc (`.ods`)** con fórmulas vivas (`SUM`, `AVERAGE`, `STDEV`), matrices listas para **R (`vegan` y `tidyverse`)**, libros `.xlsx` autónomos y láminas científicas a **300 DPI (`PNG`, `TIFF`, `PDF`)**.
- **Rigor ecológico (Modelo de 3 Dominios):** Separa matemáticamente organismos vivos (`BIOTA`), espacio físico/hábitat libre (`SUSTRATO`) y artefactos fotográficos (`TWS`), evitando que la roca desnuda o la arena inflen artificialmente los índices de riqueza ($S$) o diversidad de Shannon ($H'$).
- **Flujo moderno todo en uno:** Integra revelado de cámaras **RAW submarinas** (`.ORF`, `.DNG`, `.CR2/.CR3`, `.NEF`, `.ARW`), corrección óptica para **GoPro y cúpulas**, rectificación de **perspectiva de 4 esquinas**, medición de áreas planares (`cm²`) y longitudes (`cm`), **Kappa de Cohen inter-observador**, **matrices de transición de Markov (`T0 → T1`)** para parcelas permanentes y un **Asistente Local de IA** opcional que entrena directamente sobre tus propios cuadrantes sin enviar jamás imágenes a la nube.

---

## 2. Instalación y Ejecución (Sin Terminal y Desde Código Fuente)

### 2.1 Instaladores de Doble Clic para Usuarios Finales

| Sistema Operativo | Archivo Instalador | Instrucciones paso a paso |
| :--- | :--- | :--- |
| **Ubuntu / Debian / Linux Mint** | `librequad_0.1.0_all.deb` | Haz doble clic sobre el archivo `.deb` para instalarlo con el Centro de Aplicaciones o GDebi (o ejecuta `sudo apt install ./librequad_0.1.0_all.deb`). Crea el ícono **LibreQuad** en el menú de aplicaciones científicas y asocia doble clic sobre archivos `.cpc`, `.lquad.json` y `.lqproj`. |
| **Cualquier distribución Linux (Portable)** | `LibreQuad-0.1.0-x86_64.AppImage` | Clic derecho → *Propiedades → Permisos → Permitir ejecutar el archivo como un programa*, y luego doble clic. Funciona sin instalación ni permisos de administrador. |
| **Windows 10 / 11 (Instalador)** | `LibreQuad-Setup.exe` | Doble clic en el asistente gráfico (disponible en Español e Inglés). Permite crear ícono en el Escritorio y asociar automáticamente los archivos `.cpc` heredados de CPCe y proyectos `.lqproj`. |
| **Windows 10 / 11 (Portable)** | `LibreQuad-0.1.0-win64-portable.zip` | Descomprime la carpeta en cualquier ubicación o memoria USB de terreno y haz doble clic en `LibreQuad.exe`. |
| **macOS** | `LibreQuad-0.1.0-macOS.dmg` | Abre el archivo `.dmg` y arrastra **LibreQuad.app** hacia la carpeta `Applications`. |

### 2.2 Ejecución desde Código Fuente y Opciones de Línea de Comandos (CLI)

Si trabajas desde el repositorio fuente:

```bash
# Lanzar directamente la interfaz gráfica
./run_librequad.sh

# Instalar el ícono en tu menú de escritorio Linux sin permisos root
bash packaging/linux/install_desktop_launcher.sh
```

También puedes invocar el comando `librequad` con parámetros opcionales:

```bash
# Abrir directamente una foto, un archivo .cpc, un .lquad.json o una carpeta entera de transecta
librequad /ruta/a/Campaña_2026/Transecta_01/

# Iniciar directamente en inglés o español
librequad --lang en
librequad --lang es

# Ejecutar estrictamente el núcleo base desactivando el plugin opcional de IA
librequad --no-ai

# Verificar versión e inicialización en consola (modo sin interfaz gráfica)
librequad --info
librequad --version
```

#### Instalación de extras opcionales (`[raw]` y `[ai]`) en entornos Python
El núcleo de LibreQuad funciona al 100 % solo con `PySide6` (o `PyQt6`/`PyQt5`), `numpy` y `Pillow`. Si deseas activar motores adicionales opcionales:
- **Aceleración IA (`scikit-learn` ExtraTrees y `onnxruntime`):** `.venv/bin/pip install -e ".[ai]"`
- **Decodificador sensor LibRaw completo (`rawpy` / `opencv`):** `.venv/bin/pip install -e ".[raw]"`

---

## 3. Anatomía de la Interfaz Gráfica y Cambio de Idioma en Vivo

Al abrir LibreQuad (si no pasas ningún archivo, se carga automáticamente un **Cuadrante Submarino Demo** interactivo listo para practicar), la ventana se organiza en **5 zonas acoplables**:

1. **Barra Superior de Menús y Barra de Herramientas Agrupada:**
   - **Menú `Archivo` y Grupo `Exportar ▾`:** Abrir imagen/anotación (`Ctrl+O`), Abrir carpeta de cuadrantes (`Ctrl+Shift+O`), submenú **`Abrir recientes ▸`**, Cargar Demo, Guardar `.lquad.json` (`Ctrl+S`), **`Autoguardar al cambiar de cuadrante en lote`**, Exportar CPCe `.cpc` (`Ctrl+Shift+S`), Exportar LibreOffice Calc `.ods` (`Ctrl+E` / `Ctrl+Alt+E`), Exportar matrices R `vegan` (`Ctrl+Shift+E`), Exportar Excel `.xlsx`, Vista previa estadística (`Ctrl+I`), Exportar lámina 300 DPI (`Ctrl+P`) y Salir (`Ctrl+Q`). También puedes **arrastrar y soltar (Drag & Drop)** fotos, carpetas, `.cpc`, `.lquad.json` o catálogos `.txt` directamente sobre la ventana.
   - **Menú `Muestreo y Códigos`:** Generar/superponer puntos (`Ctrl+G`), Guardar puntos actuales como matriz fija (`.lqmatrix.json`), Editor y Plantillas de Códigos (`Ctrl+T`), Cargar archivo `.txt`/`.lqcodes.json`, **Deshacer (`Ctrl+Z`)** y **Rehacer (`Ctrl+Shift+Z` / `Ctrl+Y`)** (hasta 60 pasos para puntos, notas, figuras, vértices, márgenes e IA).
   - **Menú `Geometría y Áreas` (`Calibrar ▾` / `Áreas ▾`):** Calibrar escala con regla (`cm`), Corrección de lente GoPro/cúpula, Enderezar perspectiva (4 esquinas), Restaurar geometría original, Dibujar Polígono, Mano alzada, Elipse/Círculo, Medir Longitud/Diámetro y Eliminar figura seleccionada (`Supr`/`Delete`).
   - **Menú `Laboratorio` (`IA ▾`):** Control de calidad inter-observador (Kappa de Cohen), Seguimiento temporal de parcelas permanentes (`T0 → T1`), Asistente Local de IA (`Ctrl+Shift+A`) y Trazado 1-Clic de colonias (`Ctrl+Alt+A`).
   - **Menú `Vista`, Tema (`☀/🌙`) e `Idioma`:** Acercar (`Ctrl++`), Alejar (`Ctrl+-`), Ajustar a ventana (`Ctrl+0`), Tamaño real 100 % (`Ctrl+1`), Mostrar/Ocultar borde y grilla, **Ocultar marcas temporalmente (mantener presionada la tecla `H`)**, **Alternar tema Océano Oscuro / Laboratorio Claro**, Restaurar paneles laterales y selector instantáneo **ES / EN** en la esquina superior derecha. LibreQuad recuerda tus preferencias automáticamente entre sesiones (`QSettings`).
2. **Panel Superior Izquierdo — `Lote de Cuadrantes`:**
   - En modo de foto individual se compacta en una barra ligera; al abrir una carpeta (`Ctrl+Shift+O`) despliega la lista deduplicada de cuadrantes con navegación `◀ / ▶`, autoguardado automático `.lquad.json` al cambiar de foto e **íconos de estado en vivo** (`✓ [25/25]` completo, `◐ [10/25]` en progreso, `○ [0/25]` pendiente).
3. **Panel Inferior Izquierdo — `Asignación Rápida (3 Dominios)`:**
   - Contiene el buscador difuso instantáneo (`Ctrl+K` / `/`), botón `Limpiar`, opciones `Auto-avanzar` y `Centrar vista`, **píldoras de filtro por dominio (`Todos | Biota | Sustrato | TWS`)**, fila **`Rápidos:`** con chips de 1 clic para las especies recientes/frecuentes, árbol taxonómico auto-expandido con atajos visibles, tarjeta de **Notas del punto activo** y **barra visual de progreso** por dominios.
4. **Lienzo Central Acelerado (`QuadratCanvasView`):**
   - Auto-ajusta el fotocuadrante al iniciar, soporta fotografías de 20 a +50 megapíxeles con zoom suave en la rueda del ratón, cruces coloreadas por dominio, anillo carmesí sobre el punto activo y **nodos de vértices arrastrables** al seleccionar cualquier figura vectorial para refinar su área (`cm²`) o longitud (`cm`) en vivo.
5. **Paneles Derechos — `Lupa Dinámica` e `Inspector de Imagen` (4 Pestañas):**
   - **Arriba:** Lupa de alta precisión (`2×` a `12×`) centrada siempre sobre el punto activo (o siguiendo el ratón con `Seguir cursor`) e insignia coloreada de estado del punto.
   - **Abajo (`Inspector de Imagen`):** Organizado sin cortes ni barras de desplazamiento en 4 pestañas: **`Filtros`** (presets de 1 clic *Agua Verde*, *Agua Azul*, *Sombra* + 6 deslizadores no destructivos), **`Grilla`** (filas, columnas, margen `%` y dibujo manual), **`Figuras`** (listado interactivo de colonias medidas, área total acumulada, limpiar código y eliminar) y **`EXIF`** (dimensiones, cámara, fecha/hora, GPS, profundidad, puntos y escala `px/cm`).

---

## 4. El Modelo Ecológico de 3 Dominios (`BIOTA` · `SUSTRATO` · `TWS`)

### 4.1 ¿Por qué 3 dominios?
En programas clásicos como CPCe, todas las categorías salvo `TWS` suelen tratarse igual al exportar tablas de diversidad. Eso provoca un error metodológico frecuente en ecología bentónica: si un cuadrante tiene `5 puntos de Ulva` y `45 puntos de Roca desnuda (HARD)` o `Arena (SAND)`, tratar el sustrato como un "taxón" más produce artificialmente $S = 2$ y $H' > 0$ cuando en realidad solo había **una única especie viva** ($S = 1, H' = 0$). Por otro lado, si metes la roca dentro de `TWS` para que no entre en Shannon, **pierdes el cálculo real del porcentaje de cobertura sobre el fondo** (tu *Ulva* pasaría falsamente del 10 % al 100 % de cobertura).

LibreQuad resuelve ambos problemas asignando cada Grupo Funcional Mayor a uno de **3 dominios ecológicos mutuamente excluyentes**:

| Dominio | Etiqueta UI | Qué incluye | ¿Suma al 100 % del Fondo Válido? | ¿Entra en $S$, $H'$, Simpson, Pielou y `community_matrix.csv`? |
| :--- | :---: | :--- | :---: | :---: |
| **`BIOTIC`** | `BIOTA` | Todos los organismos vivos sésiles o móviles asociados al fondo (corales, macroalgas, mitílidos, cirripedios, esponjas, briozoos, ascidias, pastos marinos, etc.). | **Sí** | **Sí (exclusivamente)** |
| **`SUBSTRATE`** | `SUSTRATO` | Espacio físico libre / hábitat abiótico natural o artificial (`HARD` roca, `SOFT` fango/limo, `SAND` arena, `GRAV` grava/rodados, `SHLL` conchilla, `MIXD` mixto, `ARTF` artificial). | **Sí** | **No** *(se exporta aparte como covariable de hábitat en `substrate_env_matrix.csv`)* |
| **`EXCLUDED`** | `TWS` | Elementos que impiden observar qué había realmente en el fondo: marco PVC (`TAPE`), varilla/regla (`WAND`), sombra cerrada (`SHAD`), desenfoque/turbidez (`BLUR`), burbuja (`BUBL`). | **No** *(se descuenta del denominador)* | **No** *(se audita en `Calidad_TWS`)* |

### 4.2 Ecuaciones Exactas de Cobertura por Dominio

Sea un fotocuadrante con $N_{\text{total}}$ puntos superpuestos, de los cuales $N_{\text{biota}}$ caen sobre organismos vivos, $N_{\text{sustrato}}$ sobre sustrato abiótico, $N_{\text{TWS}}$ sobre artefactos excluidos y $N_{\text{sin\_asignar}}$ aún no han sido clasificados:

$$N_{\text{válido}} = N_{\text{biota}} + N_{\text{sustrato}}$$

1. **Porcentaje de Cobertura del Fondo Válido** (para cualquier categoría $i \in \text{BIOTA} \cup \text{SUSTRATO}$):
   $$\%\text{Cobertura}_{\text{fondo}}(i) = \frac{n_i}{N_{\text{válido}}} \times 100$$
   Por construcción matemática:
   $$\sum_{i \in \text{BIOTA}} \%\text{Cobertura}_{\text{fondo}}(i) + \sum_{j \in \text{SUSTRATO}} \%\text{Cobertura}_{\text{fondo}}(j) = 100\%$$
2. **Porcentaje de Composición Biótica Relativa** (exclusivamente para especies vivas $i \in \text{BIOTA}$):
   $$\%\text{Composición}_{\text{biótica}}(i) = \frac{n_i}{N_{\text{biota}}} \times 100 = p_i \times 100$$
   Estas proporciones $p_i = n_i / N_{\text{biota}}$ son las únicas que ingresan en los índices de diversidad biológica.
3. **Porcentaje de Artefactos Fotográficos (`TWS`) y Alerta de Calidad:**
   $$\%\text{TWS} = \frac{N_{\text{TWS}}}{N_{\text{total}}} \times 100$$
   Si $\%\text{TWS} > 20\%$, LibreQuad marca automáticamente una **Alerta de Control de Calidad Fotográfico (`ALERTA >20% TWS`)** en los reportes estadísticos y en LibreOffice Calc.

> **Modo Coral Vivo (`Live Coral` compatible con CPCe):** En el Editor de Códigos (`Ctrl+T`), cualquier grupo mayor `BIOTIC` puede marcar la casilla **`Live Coral`** (activada por defecto para Scleractinia `C` en la plantilla *Arrecife de Coral*). LibreQuad reportará adicionalmente `% Coral Vivo` (Media, DE y EE) exactamente igual que CPCe.

---

## 5. Gestión Taxonómica, Plantillas y Editor Visual de Códigos (`Ctrl+T`)

### 5.1 Las 4 Plantillas Ecológicas Bilingües Incluidas

Desde **`Muestreo y Códigos → Editor y Plantillas de Códigos (Ctrl+T)`** puedes cargar con un clic cualquiera de las 4 plantillas base (todas incluyen las 7 clases discriminadas de `SUSTRATO` y las 5 clases `TWS`):

1. **Arrecife de Coral (`coral_reef`):** Coral duro Scleractinia (`ACR`, `POR`, `ORB`, `POC` con indicador *Live Coral*), Octocorales/Gorgonias, Esponjas, Macroalgas (`DIC`, `HAL`, `TURF`), Coralinas incrustantes (`CCAR`), Zoántidos y notas sanitarias específicas de blanqueamiento y enfermedad (`BL` *Blanqueado*, `PBL` *Parcialmente blanqueado*, `DIS` *Enfermedad*, `RDC` *Mortalidad reciente*).
2. **Intermareal Rocoso (`rocky_intertidal` — activa por defecto):** Mitílidos y bivalvos (`MYT`, `PERU`), Cirripedios (`BAL`, `CHTH`), Gasterópodos y quitones (`LIMP`, `CHIT`), Macroalgas foliosas (`ULVA`, `PYRO`, `MAZA`), Algas calcáreas (`CORA`, `LITH`) y Anémonas (`ANEM`).
3. **Praderas de Macroalgas y Bosques de Kelp (`macroalgae_kelp`):** Algas pardas (`LESS` *Lessonia*, `MACR` *Macrocystis*, `DURV` *Durvillaea*, `DIC`), Algas rojas, Algas verdes, Coralinas incrustantes y Fauna bentónica asociada (erizos, estrellas, briozoos).
4. **Fondos Blandos, Invertebrados Sésiles y Fouling (`soft_bottom_fouling`):** Poliquetos tubícolas, Ascidias/Tunicados solitarios y coloniales, Briozoos, Hidrozoo/Esponjas, Bivalvos infaunales/epifaunales y Biopelícula/Microfitobentos (ideal también para placas de reclutamiento, muelles y acuicultura).

### 5.2 Uso del Editor Visual (`Ctrl+T`)

El editor cuenta con **3 pestañas editables** y validación automática en tiempo real:
- **Pestaña 1 — `Grupos Mayores (3 Dominios)`:**
  - Columnas: `Code` (ej. `MAF`), `Name` (ej. `Macroalgas foliosas`), `Domain` (selector desplegable: **Biótico**, **Sustrato Abiótico** o **Excluido / TWS**), `Color (#HEX)` (color con el que se pintarán sus puntos y polígonos en el lienzo y en las láminas de 300 DPI) y casilla `Live Coral`.
- **Pestaña 2 — `Subcategorías / Especies`:**
  - Columnas: `Code` (código corto único, ej. `ULVA`), `Name` (nombre descriptivo), `Major Code` (código del grupo mayor padre), `Scientific Name` (nombre científico binomial/taxón para búsquedas) y **`Hotkey`** (una tecla rápida, ej. `u`, `1`, `2`, para asignar esa especie con una sola pulsación).
- **Pestaña 3 — `Notas / Modificadores`:**
  - Columnas: `Code` (ej. `BL`, `EPI`, `JUV`) y `Description`. Aparecen automáticamente como casillas verificables debajo del árbol de asignación para documentar condición sanitaria, epibiontes o reclutas en cada punto o colonia.

#### Botones de Importación y Exportación del Editor
- **`Abrir .txt / .json...`:** Importa listas jerárquicas `.txt` originales de CPCe 4.1 (detectando automáticamente tildes/ñ en `UTF-8`, `Windows-1252` o `Latin-1`, líneas con comas internas entre comillas y el bloque `NOTES, NOTES, NOTES`). Al importar un `.txt` de CPCe, LibreQuad infiere automáticamente los 3 dominios (`TWS` → `EXCLUDED`, `SUB`/`Abiotic` → `SUBSTRATE`, resto → `BIOTIC`), permitiéndote ajustarlos visualmente si lo necesitas.
- **`Exportar CPCe .txt...`:** Guarda tu catálogo en el formato exacto de CPCe 4.1 (`CRLF` + comillas dobles + `NOTES, NOTES, NOTES`) para compartirlo con colegas que aún usen CPCe en Windows.
- **`Guardar .lqcodes.json...`:** Guarda el catálogo en el formato nativo JSON de LibreQuad, conservando además los 3 dominios explícitos, colores personalizados `#HEX`, nombres científicos y atajos de teclado (`Hotkeys`).
- **`Aplicar al Proyecto`:** Valida que no existan códigos duplicados ni subcategorías huérfanas y actualiza inmediatamente el lienzo y el panel izquierdo.

---

## 6. Compatibilidad Bidireccional con CPCe 4.1 (`.cpc`) y Formato Nativo (`.lquad.json`)

### 6.1 Apertura Inteligente de Archivos y Carpetas de Campaña
- **Archivo individual (`Ctrl+O`):** Puedes seleccionar:
  1. Una **fotografía** (`.jpg`, `.png`, `.tif/.tiff`, `.bmp`, `.webp` o archivos RAW `.orf`, `.dng`, `.cr2`, `.cr3`, `.nef`, `.arw`, `.rw2`, `.pef`). *Nota:* Si junto a `IMG_01.JPG` ya existe `IMG_01.lquad.json` o `IMG_01.cpc` en la misma carpeta, LibreQuad carga automáticamente sus puntos y figuras asociadas.
  2. Un archivo **`.cpc` heredado de CPCe 4.1**.
  3. Un archivo nativo **`.lquad.json`**.
- **Carpeta / Transecta completa (`Ctrl+Shift+O`):** Carga todos los cuadrantes del directorio en el panel `Lote / Carpeta de Cuadrantes`. Al exportar estadísticas (`.ods`, matrices `R`, `.xlsx`) o entrenar la IA por lote, LibreQuad combina automáticamente todos los cuadrantes anotados de la carpeta (incluyendo los cambios en memoria del cuadrante que tienes abierto en pantalla).

### 6.2 Inmunidad al Problema de DPI (Twips) y Rutas de Windows en `.cpc`
CPCe 4.1 (escrito en Visual Basic 6) almacena coordenadas en **twips** y rutas absolutas de Windows (`D:\Campaña_Sur\Sitio2\DSC0045.JPG`):
- En Windows con escala al 100 % (96 DPI), `1 píxel = 15 twips`. Pero en portátiles con zoom de pantalla al 125 % (120 DPI), Visual Basic guardaba `1 píxel = 12 twips`, desplazando todos los puntos un 25 % al abrir el `.cpc` en otro computador.
- **Cómo lo resuelve LibreQuad:** Al abrir un `.cpc` junto a su imagen real de dimensiones $(W_{\text{px}}, H_{\text{px}})$, LibreQuad calcula los factores exactos de cabecera:
  $$f_x = \frac{W_{\text{px}}}{W_{\text{header\_twips}}}, \qquad f_y = \frac{H_{\text{px}}}{H_{\text{header\_twips}}}$$
  recuperando cada punto, borde activo y polígono con **precisión sub-píxel** sin importar en qué DPI de Windows fue creado. Al exportar de vuelta a `.cpc` (`Ctrl+Shift+S`), normaliza siempre al estándar universal de `15.0 twips/px`.
- **Búsqueda multiplataforma de imágenes:** Convierte `\` a `/` y busca el archivo de foto ignorando diferencias de mayúsculas/minúsculas (`.JPG` vs `.jpg`) en la carpeta del `.cpc` y subdirectorios cercanos.

### 6.3 Comparativa: ¿Cuándo usar `.lquad.json` (`Ctrl+S`) vs `.cpc` (`Ctrl+Shift+S`)?

| Característica conservada | Nativo `.lquad.json` (`Ctrl+S`) | Legado CPCe `.cpc` (`Ctrl+Shift+S`) |
| :--- | :---: | :---: |
| Borde activo, coordenadas de puntos, códigos y notas | Sí | Sí |
| Calibración métrica (`px/cm`), polígonos, elipses, trazos libres y líneas | Sí | Sí |
| Semilla aleatoria reproducible (`random_seed`) y método de muestreo | Sí | No |
| Filtros visuales submarinos no destructivos y perfil de lente GoPro | Sí | No |
| Homografía de 4 esquinas, metadatos EXIF/GPS/profundidad | Sí | No |
| Metadatos de sitio/transecta/parcela permanente y confianza IA (`PointSource.AI`) | Sí | No |
| Editable directamente en CPCe 4.1 antiguo sobre Windows | No | **Sí (100 %)** |

**Recomendación de flujo de trabajo:** Guarda siempre tu trabajo diario con **`Ctrl+S` (`.lquad.json`)** y usa **`Ctrl+Shift+S` (`.cpc`)** cuando necesites entregar archivos a colegas o bases de datos históricas que exijan formato `.cpc`.

---

## 7. Borde Activo, Grilla Virtual y Diseño de Muestreo de Puntos (`Ctrl+G`)

### 7.1 Delimitación del Área Muestreable (Borde Activo)
Para evitar que caigan puntos fuera del marco físico de PVC o en las viñetas oscuras de la carcasa submarina, puedes definir el rectángulo activo de dos maneras:
1. **Con el ratón:** Pulsa el botón **`Delimitar borde`** en la barra superior y arrastra un rectángulo sobre el interior útil del cuadrante.
2. **Por margen porcentual exacto:** En el panel derecho (`Borde Activo y Grilla Virtual`), elige un porcentaje en **`Aplicar margen (%)`** (ej. `5.0 %` o `8.0 %`) y pulsa **`Aplicar margen`**.
- Allí mismo puedes ajustar **`Filas`** y **`Columnas`** de la grilla virtual de referencia (visible/ocultable desde **`Vista → Mostrar/Ocultar borde y grilla`**).

### 7.2 Los 4 Métodos Científicos de Superposición de Puntos (`Ctrl+G`)

Abre **`Muestreo y Códigos → Generar / Superponer puntos... (Ctrl+G)`**:

1. **Aleatorio Estratificado (`Filas × Columnas × Puntos por celda` — Recomendado):**
   - Divide el borde activo en $F \times C$ celdas iguales (ej. `5 × 5 = 25 celdas`) y sortea exactamente $N$ puntos independientes dentro de cada celda (ej. `2 puntos/celda = 50 puntos totales`).
   - *Ventaja ecológica:* Garantiza cobertura espacial homogénea en todo el cuadrante sin perder independencia estadística local, evitando racimos azarosos.
2. **Aleatorio Simple (con Distancia Mínima opcional):**
   - Sortea `Cantidad total de puntos` (`1` a `5000`) con distribución uniforme en todo el borde activo.
   - Si configuras **`Distancia mínima (px) > 0`**, aplica muestreo con inhibición espacial (*hard-core Poisson disk*) para impedir que dos puntos caigan pegados sobre el mismo píxel o grano.
3. **Grilla Uniforme (Sistemático):**
   - Coloca una red regular de $F \times C$ puntos.
   - Con **`Centrar puntos en cada celda`** activado, sitúa cada punto en el centro geométrico de cada sub-celda; si lo desmarcas, los coloca sobre las intersecciones hasta los bordes del marco.
4. **Matriz Fija (`.lqmatrix.json`) — Ideal para Parcelas Permanentes:**
   - En tu primer monitoreo (`T0`), genera tus puntos y ve a **`Muestreo y Códigos → Guardar puntos actuales como matriz fija (.lqmatrix.json)...`**. Esto guarda las posiciones **normalizadas $[0..1] \times [0..1]$** respecto al borde activo.
   - En campañas futuras (`T1, T2...`), aunque tomes la foto con otra cámara de distinta resolución en megapíxeles, delimita el marco físico, abre `Ctrl+G`, elige **`Matriz fija`** y carga tu `.lqmatrix.json`: cada punto (`1..P`) se proyectará exactamente sobre la misma posición física del sustrato.

#### Etiquetas y Semilla Reproducible (`Seed`)
- **Estilo de etiquetas:** Numérico (`1, 2, 3...`) o Alfabético compatible con CPCe (`A, B, ..., Z, AA, AB...`).
- **Usar semilla fija reproducible:** Si activas la casilla e ingresas un entero (ej. `2026`), el generador pseudoaleatorio producirá exactamente las mismas coordenadas cada vez, quedando auditado dentro del archivo `.lquad.json`.

---

## 8. Flujo Ultrarrápido de Anotación: Teclado, Ratón, Lupa Dinámica y Notas

LibreQuad está optimizado para clasificar cientos de cuadrantes sin fatiga visual ni lesiones por clic repetitivo.

### 8.1 Tres Formas de Clasificar Puntos (y Figuras)

#### Método A — Buscador Difuso por Teclado (`/` o `Ctrl+K`) *(Máxima velocidad con catálogos grandes)*
1. Pulsa la tecla **`/`** (o **`Ctrl+K`**) para situar el cursor en la barra de búsqueda.
2. Escribe **2 o 3 letras** del código, nombre común o nombre científico (por ejemplo: `ulv` para *Ulva*, `myt` para *Mitílido*, `har` o `roc` para *Roca*, `san` o `are` para *Arena*). El árbol filtra y ordena instantáneamente las mejores coincidencias resaltando la primera fila.
3. Pulsa **`Enter`**:
   - Se asigna el código al punto activo con marca de tiempo UTC.
   - Si **`Auto-avanzar al siguiente punto`** está marcado (por defecto), salta automáticamente al **siguiente punto libre sin asignar**, actualiza la **Lupa Dinámica** sobre el nuevo punto y mantiene el foco en la barra limpia para que sigas tipeando el próximo punto (`san` + `Enter`, `bal` + `Enter`...) a ritmo continuo.

#### Método B — Atajos Automáticos Secuenciales (`1–0`, `Shift+1–0`, `Alt+1–0`) y Grabador Personalizable
1. **Asignación automática por orden de adición:** Tanto en las plantillas integradas como al importar un `.txt` de CPCe o añadir nuevas especies (`+ Añadir fila` en `Ctrl+T`), LibreQuad asigna automáticamente atajos correlativos:
   - **Especies 1 a 10:** `1`, `2`, `3`, `4`, `5`, `6`, `7`, `8`, `9`, `0`
   - **Especies 11 a 20:** `Shift+1`, `Shift+2`, …, `Shift+9`, `Shift+0` (compatible con teclados en Español, Latinoamérica e Inglés)
   - **Especies 21 a 30:** `Alt+1` … `Alt+0` (y **31 a 40:** `Shift+Alt+1` … `Shift+Alt+0`)
2. **Personalización en 1 clic (`Ctrl+T`):** Haz clic en la celda **`Tecla Rápida`** de cualquier categoría y presiona directamente la tecla o combinación que prefieras (ej. `U`, `Shift+2`, `Alt+1`, `F2`, o `Retroceso` para borrarla). También dispones de botones para renumerar todas las filas o **solo `BIOTA`**.
3. Con el foco en el lienzo, presionar el atajo clasifica el punto o figura inmediatamente y avanza al siguiente punto con la lupa.

#### Método C — Clic Directo o Navegación en el Árbol Jerárquico
- Haz **clic izquierdo** sobre cualquier especie/sustrato en el árbol izquierdo (o navega el árbol con las flechas `↑` / `↓` y pulsa `Enter`).
- Para seleccionar cualquier punto específico sobre la foto, haz **clic izquierdo sobre su cruz** en el lienzo central, o recórrelos en orden con **`AvPág` (`PgDown`)** y **`RePág` (`PgUp`)**.

### 8.2 Opciones de Productividad, Notas y Deshacer
- **Centrar vista al avanzar:** Si trabajas con mucho zoom sobre fotos de 40 MP, marca **`Centrar vista al avanzar`** para que el lienzo principal también se desplace suavemente centrando cada nuevo punto.
- **Notas / Modificadores por punto:** Antes o después de clasificar un punto (puedes volver a él con `RePág` o clic), marca cualquiera de las casillas en **`Notas del punto activo`** (ej. `BL: Blanqueado`, `EPI: Con epibiontes`, `JUV: Recluta`). Las notas quedan guardadas tanto en `.lquad.json` como en `.cpc`.
- **Limpiar punto y Deshacer (`Ctrl+Z`):** El botón **`Limpiar punto`** deja el punto activo sin código; **`Ctrl+Z`** deshace paso a paso las asignaciones anteriores restaurando código y notas previas.
- **Uso de la Lupa Dinámica:** En el panel superior derecho puedes ajustar el deslizador **`Aumento` (`2×` a `12×`)**. Por defecto permanece bloqueada en el punto activo para que puedas mover el ratón libremente por los paneles sin perder de vista el organismo bajo la cruz; si marcas **`Seguir cursor`**, actúa como lupa exploratoria en vivo por toda la fotografía.

---

## 9. Fotografía Submarina: Filtros No Destructivos, Archivos RAW y Lentes GoPro/Cúpula

### 9.1 Mejora Visual Submarina en Tiempo Real (100 % No Destructiva)
El agua absorbe selectivamente las longitudes de onda rojas y naranjas a partir de pocos metros de profundidad y dispersa luz en partículas en suspensión. En el panel derecho (**`Mejora Visual Submarina`**) dispones de 6 controles vectorizados en tiempo real:

1. **`Brillo` (`-60 %` a `+60 %`):** Compensa subexposición en cuevas, grietas o sombra de kelp.
2. **`Contraste` (`0.40×` a `2.50×`):** Expande el rango dinámico tonal alrededor del gris medio.
3. **`Gamma` (`0.40` a `2.50`):** Levanta detalle en sombras oscuras sin quemar las luces altas (ej. conchilla blanca o arena).
4. **`Corrección Azul/Verde` (`-100 %` a `+100 %`):** Reequilibra cromáticamente la absorción submarina atenuando el exceso cian/verde-azulado y recuperando el canal rojo para distinguir algas rojas/coralinas, esponjas y tejido coralino vivo.
5. **`Realce / Dehaze` (`0 %` a `100 %`):** Estiramiento adaptativo de percentiles que elimina el "velo" lechoso de turbidez o *backscatter* del flash.
6. **`Nitidez` (`0 %` a `150 %`):** Máscara de enfoque (*unsharp mask*) para resaltar pólipos, septos, tecas de briozoos y bordes de talos.

> **Garantía científica:** Ninguno de estos filtros sobrescribe jamás tu archivo fotográfico original en disco; se aplican en memoria para facilitar la identificación visual y sus parámetros exactos se guardan dentro del `.lquad.json` (pulsa **`Restablecer filtros`** cuando quieras ver la toma cruda).

### 9.2 Carga Directa de Formatos RAW de Cámara y TIFF de 16 Bits
LibreQuad abre directamente archivos crudos de cámaras submarinas sin obligarte a revelarlos previamente en otro software:
- **Extensiones soportadas:** `.ORF` (Olympus / OM System Tough TG-5, TG-6, TG-7), `.DNG` (Adobe / carcasas smartphones / drones), `.CR2` y `.CR3` (Canon), `.NEF` (Nikon), `.ARW` (Sony), `.RW2` (Panasonic), `.PEF` (Pentax), `.SRW` y **TIFF científicos lineales de 16 bits** (normalizados automáticamente por percentiles 0.5–99.5 % a 8 bits con corrección de orientación EXIF).
- **Extracción automática EXIF / GPS / Profundidad:** Lee automáticamente modelo de cámara, fecha/hora de captura, coordenadas GPS en grados decimales (respetando hemisferios Sur y Oeste negativos) y etiqueta EXIF de profundidad submarina en metros (`GPSAltitudeRef` bajo nivel del mar).

### 9.3 Corrección Óptica de Lentes Gran Angular, GoPro y Cúpulas
Las cámaras de acción (GoPro) tras puerto plano submarino y los lentes húmedos gran angular curvan las varillas del cuadrante hacia afuera (*distorsión de barril*), sesgando las áreas cerca de los bordes respecto al centro.

1. Abre **`Geometría y Áreas → Corrección de lente gran angular / GoPro / cúpula...`** (o botón **`Lente/GoPro`**).
2. Selecciona un perfil precalibrado o ajusta manualmente los coeficientes del modelo polinomial **Brown-Conrady** ($k_1, k_2, k_3$ radiales; $p_1, p_2$ tangenciales) observando en vivo cómo las varillas del marco se alinean con la **grilla cian recta de referencia**:
   - *GoPro Gran Angular (Puerto plano submarino)* (`k1 = -0.24, k2 = 0.06`)
   - *GoPro Lineal / Cúpula submarina* (`k1 = -0.07, k2 = 0.01`)
   - *Olympus / OM System TG-6 / TG-7 (25 mm submarino)* (`k1 = -0.09, k2 = 0.015`)
   - *Lente húmedo Ojo de Pez / Gran Angular extremo* (`k1 = -0.34, k2 = 0.11, k3 = -0.015`)
   - *Corrección de cojín (Pincushion +)* (`k1 = +0.10, k2 = -0.01`)
3. Pulsa **`Aplicar`**: la corrección es no destructiva y queda guardada en tu `.lquad.json`.

---

## 10. Geometría Métrica: Perspectiva de 4 Esquinas, Escala y Áreas/Longitudes (`cm²` y `cm`)

Cuando necesitas medir el tamaño real de colonias, parches de blanqueamiento, lesiones, reclutas o diámetros de organismos en unidades físicas (`cm²` y `cm`), LibreQuad ofrece dos métodos de calibración métrica y cuatro herramientas vectoriales.

### 10.1 Método 1 — Rectificación de Perspectiva de 4 Esquinas (Homografía + Auto-Escala)
Si la fotografía fue tomada en ángulo oblicuo (frecuente con fuerte oleaje o corriente), el cuadrante aparece trapezoidal en vez de rectangular:
1. Pulsa **`4 Esquinas`** en la barra superior (o **`Geometría y Áreas → Enderezar perspectiva (4 esquinas del marco)...`**).
2. Haz clic en las **4 esquinas internas del marco físico del cuadrante** (en cualquier orden: LibreQuad las ordena automáticamente en sentido horario `arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda`).
3. En la ventana emergente, ingresa el **Ancho real del marco (cm)** y **Alto real del marco (cm)** (por ejemplo `50.0 cm × 50.0 cm` o `25.0 cm × 25.0 cm`) y pulsa **`OK`**.
4. LibreQuad calcula la matriz de **homografía proyectiva $3 \times 3$**, rectifica ortogonalmente toda la fotografía mediante interpolación bilineal, ajusta el borde activo al marco exacto y **calibra automáticamente la escala exacta en `px/cm`**.
- *¿Te equivocaste al marcar una esquina?* Ve a **`Geometría y Áreas → Restaurar geometría original de la foto`** para recuperar al instante la imagen sin rectificar.

### 10.2 Método 2 — Calibración Lineal con Regla (`Escala (cm)`)
Si la foto ya es cenital (perpendicular al fondo) y contiene una regla graduada o conoces la medida de un lado del cuadrante:
1. Pulsa **`Escala (cm)`** en la barra superior.
2. Haz clic y arrastra una línea de extremo a extremo sobre la distancia conocida.
3. Ingresa la longitud física real en centímetros (ej. `25.0 cm`) y confirma. Todas las figuras presentes y futuras actualizarán inmediatamente sus áreas en `cm²`, perímetros en `cm` y longitudes en `cm`.

### 10.3 Herramientas de Medición de Áreas Planares y Longitudes
Una vez activada cualquiera de estas herramientas en la barra superior o menú **`Geometría y Áreas`** (puedes cancelar el trazo en cualquier momento con **`Esc`**):

| Herramienta | Cómo se dibuja | Cálculo geométrico exacto |
| :--- | :--- | :--- |
| **`Polígono`** | Clic izquierdo para añadir cada vértice alrededor de la colonia; finaliza con **`Enter`**, **doble clic** o **clic derecho**. | Área planar exacta por fórmula de Gauss (**Shoelace**) en `cm²` y perímetro cerrado en `cm`. |
| **`Mano alzada`** | Mantén pulsado el clic izquierdo y bordea libremente el contorno del parche; suelta para cerrar. | Decimación automática de vértices redundantes (`≥ 3.5 px`) + área planar Shoelace en `cm²`. |
| **`Elipse`** | Clic izquierdo y arrastra la caja envolvente sobre organismos circulares/ovales (erizos, anémonas, corales domo). | Área exacta $\pi a b$ en `cm²` y perímetro elíptico de alta precisión (**aproximación de Ramanujan II**). |
| **`Longitud`** | Clic izquierdo para trazar segmentos de diámetro máximo, fisuras o transectas internas; finaliza con **`Enter`**, **doble clic** o **clic derecho**. | Suma euclidiana polilineal en `cm`. |

- **Clasificar una figura:** Al terminar de dibujar una figura (o al hacer clic sobre ella en el lienzo, resaltándose en carmesí), usa el buscador (`Ctrl+K` / `/`), un atajo de tecla o haz clic en el árbol izquierdo para asignarle su **especie/categoría y notas**. El lienzo mostrará sobre la figura su etiqueta en vivo, ej. `ULVA (42.85 cm²)` o `ACR (14.20 cm)`.
- **Borrar una figura:** Selecciónala con un clic sobre el lienzo y pulsa la tecla **`Supr` (`Delete`)**.

---

## 11. Motor Estadístico, Curvas de Acumulación (`Ctrl+I`) y Exportaciones (Calc `.ods`, R `vegan`, `.xlsx` y Láminas 300 DPI)

### 11.1 Índices Ecológicos Calculados (Exclusivamente sobre `BIOTA`)
Sea $S$ el número de subcategorías del dominio `BIOTIC` con $n_i > 0$ puntos en la muestra (o en el acumulado *pooled* del lote), $N_{\text{biota}} = \sum_{i \in \text{BIOTIC}} n_i$ y $p_i = n_i / N_{\text{biota}}$:

- **Riqueza de especies vivas ($S$):** Cantidad de taxones `BIOTIC` presentes ($S \ge 0$).
- **Diversidad de Shannon-Wiener ($H'$)** en las tres bases logarítmicas estándar de la literatura:
  $$H'_{\ln} = -\sum_{i=1}^{S} p_i \ln(p_i), \qquad H'_{\log_2} = -\sum_{i=1}^{S} p_i \log_2(p_i), \qquad H'_{\log_{10}} = -\sum_{i=1}^{S} p_i \log_{10}(p_i)$$
- **Diversidad de Gini-Simpson ($1 - D$) y Dominancia ($D$):**
  $$D = \sum_{i=1}^{S} p_i^2, \qquad 1 - D = 1 - \sum_{i=1}^{S} p_i^2$$
- **Equitatividad de Pielou ($J'$):**
  $$J' = \frac{H'_{\ln}}{\ln(S)} \quad (\text{definido para } S \ge 2;\; \text{reportado como } \text{N/A si } S \le 1)$$
- **Estadísticos de dispersión por lote/transecta ($K$ cuadrantes):** Media muestral ($\bar{x}$), Desviación Estándar muestral insesgada con corrección de Bessel ($DE$, denominador $K-1$) y Error Estándar de la media ($EE = DE / \sqrt{K}$).

### 11.2 Vista Previa Estadística en Vivo y Curvas Monte Carlo (`Ctrl+I`)
Pulsa **`Ctrl+I`** (o botón **`Estadísticas / Curva`**):
- **Banner superior KPI:** Muestra al instante $K$ cuadrantes, `% Biota Media`, `% Sustrato Libre`, `% TWS`, $S$, $H'_{\ln}$, $1-D$ y $J'$.
- **Pestaña 1 — `Tabla de 3 Dominios`:** Desglose completo por categoría con conteo de puntos, `Media % Fondo`, `DE (SD)` y `Media % Biótico`.
- **Pestaña 2 — `Curva de Acumulación / Estabilización`:** Gráfico vectorial interactivo con banda sombreada de dispersión ($\text{Media} \pm DE$) obtenida por permutaciones Monte Carlo sin reemplazo:
  1. **Estabilización por Puntos (Cuadrante actual):** Responde si el número de puntos por foto (ej. 25, 50 o 100) fue suficiente para alcanzar la asíntota tanto en **Riqueza ($S$)** como en **Shannon ($H'_{\ln}$)**.
  2. **Acumulación por Cuadrantes (`specaccum` del lote $N \ge 2$):** Responde cuántos fotocuadrantes por sitio/transecta se requieren para representar adecuadamente la comunidad bentónica.

### 11.3 Exportación Nativa a LibreOffice Calc (`.ods` — `Ctrl+E` y `Ctrl+Alt+E`)
LibreQuad genera archivos estándar OASIS OpenDocument (`.ods`) con encabezados coloreados por dominio y **fórmulas reales OpenFormula** verificadas en LibreOffice Calc (`Ctrl+Alt+E` exporta y abre Calc automáticamente). El libro contiene **6 pestañas organizadas**:

1. **`Resumen_Fondo`:** Indicadores globales (`% Biota`, `% Sustrato Libre`, `% Coral Vivo`, `% TWS`, celda con fórmula viva `=SUM(C4:C5)` comprobando el `100 %` del fondo válido), tabla resumen de biodiversidad ($S, H', 1-D, J'$ media por cuadrante vs acumulado del lote) y resumen por Grupo Funcional Mayor.
2. **`Cobertura_Por_Cuadrante`:** Matriz completa de especies y sustratos $\times$ cada fotocuadrante del lote, con columnas finales calculadas mediante fórmulas dinámicas `=AVERAGE(...)` y `=STDEV(...)` y fila inferior `=SUM(...)` verificando el `100 %` en cada cuadrante.
3. **`Comunidad_Biotica`:** Índices ecológicos individuales por cuadrante (`Sitio`, `Transecta`, `Puntos Bióticos`, `% Cobertura Biótica`, $S$, $H'_{\ln}$, $H'_{\log_2}$, $H'_{\log_{10}}$, $1-D$, $D$ y $J'$).
4. **`Sustratos_Habitat`:** Caracterización física y geolocalizada de cada cuadrante (`Latitud GPS`, `Longitud GPS`, `Profundidad m`, `% Biota Total`, `% Sustrato Libre Total` y `%` desglosado de cada tipo de sustrato: roca, arena, fango, grava, conchilla, mixto, artificial).
5. **`Areas_y_Longitudes`:** Resumen métrico de todas las figuras vectoriales por categoría (`N polígonos`, `Área total cm²`, `Área media cm²`, `Perímetro total cm`, `N líneas`, `Longitud total cm`, `Longitud media cm`) con totales `=SUM(...)`.
6. **`Calidad_TWS`:** Auditoría fotográfica por cuadrante (`Puntos Totales`, `Fondo Válido`, `Puntos TWS`, `% TWS`, `Sin Asignar` y bandera automática `OK` vs `ALERTA >20% TWS`).

*(También dispones de **`Archivo → Exportar libro Excel compatible (.xlsx)...`** generado sin requerir Excel instalado).*

### 11.4 Exportación de Matrices para R (`vegan` y `tidyverse` — `Ctrl+Shift+E`)
Al elegir una carpeta de salida con **`Ctrl+Shift+E`**, LibreQuad escribe **4 tablas CSV en UTF-8** diseñadas específicamente para análisis multivariado directo en R:

1. **`librequad_community_matrix.csv`:** Matriz ancha (`cuadrante × especies BIOTIC` únicamente, sin sustratos ni TWS).
2. **`librequad_substrate_env_matrix.csv`:** Matriz ambiental paralela con las mismas filas (`quadrat_id`, `site_id`, `transect_id`, `gps_lat`, `gps_lon`, `depth_m`, `SUB_HARD_pct`, `SUB_SAND_pct`, ..., e índices univariados).
3. **`librequad_tidy_points.csv`:** Tabla larga (*tidy data*) con todas las observaciones por categoría y dominio lista para `dplyr` y `ggplot2`.
4. **`librequad_tidy_shapes.csv`:** Tabla larga de áreas planares (`cm²`) y longitudes (`cm`).

#### Script de ejemplo en R listo para usar con las salidas de LibreQuad:
```r
library(vegan)
library(readr)
library(ggplot2)

# 1. Cargar matriz de comunidad biótica y matriz ambiental/sustrato
comm_df <- read_csv("librequad_community_matrix.csv")
env_df  <- read_csv("librequad_substrate_env_matrix.csv")

comm_mat <- as.data.frame(comm_df[, -1])
rownames(comm_mat) <- comm_df$quadrat_id

# 2. Índices de diversidad y ordenación nMDS (Bray-Curtis) exclusivamente sobre BIOTA
H_shannon <- diversity(comm_mat, index = "shannon")
nmds      <- metaMDS(comm_mat, distance = "bray", k = 2, trymax = 100)

# 3. Evaluar efecto de la composición física del sustrato sobre la comunidad (PERMANOVA / RDA)
adonis2(comm_mat ~ SUB_HARD_pct + SUB_SAND_pct + depth_m, data = env_df, method = "bray")
modelo_rda <- rda(decostand(comm_mat, "hellinger") ~ SUB_HARD_pct + SUB_SAND_pct, data = env_df)
plot(modelo_rda)

# 4. Gráficos directos con ggplot2 usando la tabla tidy
tidy_pts <- read_csv("librequad_tidy_points.csv")
ggplot(subset(tidy_pts, domain != "excluded"),
       aes(x = quadrat_id, y = pct_valid_bottom, fill = code)) +
  geom_col() +
  labs(y = "% Cobertura del Fondo Válido (Biota + Sustrato = 100%)", x = "Fotocuadrante") +
  theme_minimal()
```

### 11.5 Exportación de Láminas Fotográficas de Publicación a 300 DPI (`Ctrl+P`)
Pulsa **`Ctrl+P`** (o botón **`Lámina PNG/PDF`**) para renderizar el fotocuadrante actual a calidad de revista científica (**300 DPI**) en formato **`PNG`**, **`TIFF`** sin pérdida o **`PDF`**:
- Dibuja la fotografía con su corrección de lente/perspectiva y filtros submarinos activos, borde, grilla opcional, cruces numeradas y polígonos coloreados.
- Si el cuadrante tiene escala calibrada (`px/cm`), sobreimprime automáticamente una **barra de escala métrica redondeada** (ej. `5 cm`, `10 cm` o `20 cm`) con contraste de lectura.
- Añade un **panel lateral de leyenda taxonómica** agrupado en los 3 dominios con porcentajes de cobertura e índices $S$ y $H'$.

---

## 12. Laboratorio Científico: Control de Calidad Inter-Observador ($\kappa$ de Cohen) y Series Temporales (`T0 → T1`)

### 12.1 Control de Calidad entre Observadores (`Laboratorio → Kappa de Cohen`)
Permite auditar la precisión y consistencia taxonómica entre dos investigadores (o entre un estudiante en entrenamiento y un taxónomo experto) que anotaron los mismos puntos sobre una foto o una carpeta entera de fotos:

1. Abre **`Laboratorio → Control de calidad entre observadores (Kappa de Cohen)...`**.
2. Escribe los nombres (ej. `Experto` y `Observador B`) y selecciona el archivo `.cpc`/`.lquad.json` —o la **carpeta completa**— de cada observador.
3. Pulsa **`Calcular Concordancia y Kappa (κ)`**:
   - Empareja automáticamente los puntos homólogos entre ambos observadores (excluyendo puntos dejados en blanco).
   - Calcula el `% de acuerdo bruto` ($P_o$) y el coeficiente **Kappa de Cohen corregido por azar**:
     $$\kappa = \frac{P_o - P_e}{1 - P_e}$$
     en **3 niveles jerárquicos simultáneos**:
     1. **$\kappa$ Nivel Especie / Subcategoría** (con interpretación automática según la escala de Landis & Koch: *Pobre, Leve, Aceptable, Moderado, Sustancial, Casi perfecto*).
     2. **$\kappa$ Nivel Grupo Funcional Mayor** (detecta si dos observadores confunden dos especies del mismo género/grupo pero aciertan el grupo funcional).
     3. **$\kappa$ Nivel 3 Dominios (`Biota` vs `Sustrato` vs `TWS`)**.
   - Muestra **3 pestañas detalladas**:
     - *Matriz de Confusión* cruzada `Observador 1 × Observador 2`.
     - *Acuerdo por Taxón (`Dice / F1`)*: identifica exactamente qué especie presenta menor reproducibilidad ($F_1 = \frac{2 \cdot \text{Acuerdos}}{n_{\text{obs1}} + n_{\text{obs2}}}$).
     - *Puntos Discrepantes*: lista exacta de `Cuadrante`, `Etiqueta de Punto`, coordenadas `(X, Y)` y qué código puso cada observador para revisarlos juntos en pantalla.
   - Exportable con un clic a **LibreOffice Calc (`.ods`)** y **CSV para R**.

### 12.2 Seguimiento Temporal de Parcelas Permanentes (`Laboratorio → Series Temporales T0 → T1`)
Diseñado para monitoreos ecológicos longitudinales (antes/después de eventos de blanqueamiento, olas de calor marinas, derrames, restauración o sucesión estacional):

1. Abre **`Laboratorio → Seguimiento temporal de parcelas permanentes (T0 → T1)...`**.
2. Ingresa las etiquetas de campaña (ej. `Verano_2025` y `Verano_2026`) y selecciona el archivo o carpeta de cuadrantes en `T0` y en `T1`.
3. Pulsa **`Analizar Transiciones T0 → T1`**:
   - Empareja automáticamente cada punto en coordenadas normalizadas relativas al borde activo (funcionando incluso si en `T0` usaste una cámara de 12 MP y en `T1` una de 20 MP).
   - Descarta pares donde alguno de los dos tiempos fue `TWS` (sombra/burbuja) para no confundir artefactos fotográficos con mortalidad o reclutamiento real.
   - Calcula las **3 tasas dinámicas fundamentales del ecosistema**:
     - **Persistencia exacta (%):** proporción de puntos que conservaron exactamente el mismo código entre `T0` y `T1`.
     - **Reclutamiento / Colonización (`Sustrato → Biota` %):** puntos de espacio físico libre en `T0` colonizados por organismos vivos en `T1`.
     - **Mortalidad / Pérdida (`Biota → Sustrato` %):** puntos ocupados por organismos vivos en `T0` que pasaron a sustrato desnudo en `T1`.
   - **Pestaña 1 — `Cambio Neto (Δ Cobertura y Δ Área)`:** Muestra `% T0`, `% T1`, $\Delta\text{Cobertura} = \%T_1 - \%T_0$ y $\Delta\text{Área planar (cm²)}$ para cada categoría.
   - **Pestaña 2 — `Matriz de Transición (%)`:** Matriz estocástica de transición de Markov fila-normalizada ($P_{i \to j} = \text{probabilidad de que un punto ocupado por } i \text{ en } T_0 \text{ pase a } j \text{ en } T_1$, junto con el conteo entero entre paréntesis).
   - Exportable directamente a **LibreOffice Calc (`.ods`)** y **CSV para R**.

---

## 13. Asistente Local de Inteligencia Artificial (`Ctrl+Shift+A` y `Ctrl+Alt+A`)

El módulo de IA de LibreQuad fue diseñado bajo tres principios científicos estrictos: **100 % local y offline** (tus fotos nunca salen de tu computador), **trazabilidad auditable** (todo punto sugerido por IA queda etiquetado con `source: "ai"` y su puntaje de confianza $[0..1]$ en `.lquad.json`) y **arquitectura desacoplada** (el programa funciona al 100 % con o sin extras `[ai]`).

### 13.1 Clasificador Multiescala de Puntos (`Ctrl+Shift+A`)
En lugar de depender de modelos genéricos de Internet que desconocen las especies locales de tu costa, LibreQuad aprende **directamente de tus propios archivos `.cpc` y `.lquad.json`**:

1. Anota manualmente unos primeros puntos o abre una carpeta con algunos cuadrantes ya clasificados de tu campaña.
2. Pulsa **`Ctrl+Shift+A`** (o botón **`IA Local`**).
3. En la sección 1, pulsa **`Entrenar con cuadrante actual`** o **`Entrenar con lote/carpeta abierta`**:
   - Para cada punto anotado, extrae un **vector multiescala de 24 características** combinando micro-textura fina ($15 \times 15\text{ px}$) y contexto local ($37 \times 37\text{ px}$) en canales RGB, cromaticidad oponente ($R-G$, $B-\frac{R+G}{2}$, luminancia) y energía de gradientes espaciales.
   - Si instalaste el extra `[ai]` (`scikit-learn`), entrena un ensamble **`ExtraTreesClassifier` (64 árboles)**; si no tienes dependencias externas, utiliza automáticamente el motor integrado **`NumPy Inverse-Gaussian kNN`**.
   - Reporta al instante la precisión estimada por **Validación Cruzada Leave-One-Out (`LOO %`)** sobre tus datos.
4. **Guardar / Reutilizar modelos:** Pulsa **`Guardar modelo (.lqai.json)...`** para guardar el clasificador entrenado de tu ecosistema y cargarlo en futuras sesiones con **`Cargar modelo...`**.
5. **Previsualización y Auto-Clasificación:**
   - La tabla central previsualiza para cada punto del cuadrante actual: `Código actual`, `Sugerencia IA`, `% Confianza` y `2ª Opción`.
   - Ajusta el umbral **`Confianza mínima`** (por defecto `0.65`, es decir, solo rellena puntos donde la IA tiene $\ge 65\%$ de certeza; deja los puntos dudosos en blanco para que tú los decidas con la lupa) y pulsa **`Aplicar IA a puntos del cuadrante`**.

### 13.2 Trazador Asistido de Colonias / Parches con 1 Clic (`Ctrl+Alt+A`)
Permite medir el área planar (`cm²`) de colonias coralinas, parches de algas o mejillones en milisegundos sin tener que dibujar docenas de vértices a mano:

1. Pulsa **`Ctrl+Alt+A`** (o botón **`1-Clic Colonia`**, o actívalo desde el diálogo `Ctrl+Shift+A` ajustando **`Tolerancia espectral`** —por defecto `30.0`— y **`Radio máx. (px)`** —por defecto `260 px`—).
2. Haz **un solo clic izquierdo** sobre el interior de cualquier colonia o parche bentónico en el lienzo:
   - LibreQuad calcula la mediana espectral vecina $5 \times 5$ para resistir ruido, segmenta la componente conexa mediante búsqueda rápida en anchura (BFS) con distancia cromática perceptual ponderada y traza un polígono cerrado suave de 48 rayos radiales saltando micro-poros internos.
   - Calcula automáticamente su **área planar en `cm²`** y perímetro en `cm`.
   - Si además el clasificador IA ya está entrenado, **pre-asigna automáticamente el código taxonómico** de la colonia.
3. Puedes seguir haciendo clic sobre otras colonias consecutivamente; pulsa **`Esc`** para volver al modo normal de selección y paneo.

---

## 14. Referencia Maestra de Atajos de Teclado

| Atajo | Acción |
| :---: | :--- |
| `Ctrl+O` | Abrir fotografía (JPG/PNG/TIFF/RAW), `.cpc` o `.lquad.json` |
| `Ctrl+Shift+O` | Abrir carpeta / lote completo de fotocuadrantes |
| `Ctrl+S` | Guardar anotación nativa completa (`.lquad.json`) |
| `Ctrl+Shift+S` | Exportar archivo compatible con CPCe 4.1 (`.cpc`) |
| `Ctrl+E` | Exportar reporte de 6 pestañas a LibreOffice Calc (`.ods`) |
| `Ctrl+Alt+E` | Exportar `.ods` y **abrirlo inmediatamente en LibreOffice Calc** |
| `Ctrl+Shift+E` | Exportar las 4 matrices CSV para **R (`vegan` / `tidyverse`)** |
| `Ctrl+I` | Abrir Vista Previa Estadística (3 Dominios) y Curva de Acumulación |
| `Ctrl+P` | Exportar lámina científica anotada a 300 DPI (`PNG` / `TIFF` / `PDF`) |
| `Ctrl+G` | Abrir generador reproducible de puntos (Estratificado, Aleatorio, Grilla, Matriz Fija) |
| `Ctrl+T` | Abrir Editor Visual de Códigos, Plantillas y 3 Dominios (`.txt` / `.lqcodes.json`) |
| `/` o `Ctrl+K` | Enfocar barra de búsqueda difusa instantánea (`2-3 letras + Enter` asigna y avanza) |
| `1–0` / `Shift+1–0` / `Alt+1–0` | Asignar instantáneamente las especies `1–10`, `11–20`, `21–30` (o el atajo personalizado en `Ctrl+T`) |
| `Mantener H` | Vista limpia momentánea: oculta cruces, etiquetas, figuras y retícula de la lupa mientras mantienes `H` |
| `AvPág` (`PgDown`) | Seleccionar punto siguiente y actualizar Lupa Dinámica |
| `RePág` (`PgUp`) | Seleccionar punto anterior y actualizar Lupa Dinámica |
| `Ctrl+Z` | Deshacer última acción (puntos, notas, figuras, edición de vértices, márgenes o IA) |
| `Ctrl+Shift+Z` / `Ctrl+Y` | Rehacer acción deshecha |
| `Ctrl+Shift+A` | Abrir Asistente Local de IA (entrenamiento, `.lqai.json` y auto-clasificación) |
| `Ctrl+Alt+A` | Activar herramienta de segmentación de colonias con 1 clic |
| `Enter` / `Doble clic` | Finalizar polígono o polilínea en construcción |
| `Esc` | Cancelar trazo actual o salir de cualquier herramienta hacia modo Paneo/Selección |
| `Supr` (`Delete`) | Eliminar la figura vectorial (polígono/elipse/línea) seleccionada |
| `Ctrl++` / `Ctrl+-` | Acercar / Alejar zoom sobre el lienzo (también con rueda del ratón) |
| `Ctrl+0` | Ajustar fotocuadrante completo a la ventana |
| `Ctrl+1` | Zoom a tamaño real píxel a píxel (`100 %`) |
| `Ctrl+Q` | Cerrar LibreQuad |

---

## 15. Solución de Problemas Frecuentes (FAQ)

- **Abro un archivo `.cpc` antiguo traído desde otro PC con Windows y no aparece la foto de fondo:**
  Coloca el archivo `.cpc` en la misma carpeta donde están las fotos `.jpg`/`.JPG` (o en la carpeta inmediatamente superior). LibreQuad ignora la letra `C:\...` antigua de Windows y vincula automáticamente el nombre de la imagen sin importar mayúsculas o minúsculas.
- **Mis áreas aparecen en `px²` en vez de `cm²`:**
  Aún no has indicado la escala física de esa foto. Usa **`Escala (cm)`** arrastrando sobre una regla/lado conocido del cuadrante, o usa **`4 Esquinas`** ingresando el ancho y alto reales en `cm` del marco: todas las figuras pasarán automáticamente de `px²` a `cm²`.
- **Al pulsar un atajo de 1 sola tecla (ej. `u`), la letra se escribe en el buscador en lugar de asignar directo:**
  Eso ocurre cuando el cursor de texto está dentro de la barra de búsqueda. En la barra de búsqueda basta con pulsar **`Enter`** para asignar; si prefieres usar atajos de 1 sola tecla sin `Enter`, haz un clic sobre el fondo del lienzo de la foto para sacar el cursor del cuadro de búsqueda.
- **En Linux, el archivo `.AppImage` no abre al hacer doble clic:**
  Asegúrate de darle permiso de ejecución una única vez: clic derecho sobre el `.AppImage` → *Propiedades → Permisos → Ejecutar como programa* (o `chmod +x LibreQuad-*.AppImage`).

---

## 16. English Executive Reference & Quick Guide

LibreQuad features a **100% bilingual interface**: switch live between **Español (`ES`)** and **English (`EN`)** from the top-right toolbar dropdown or **Language** menu (`librequad --lang en`).

### Core Workflow Summary
1. **Load Data (`Ctrl+O` / `Ctrl+Shift+O`):** Open standard images, 16-bit scientific TIFFs, underwater Camera RAWs (`.ORF`, `.DNG`, `.CR2/.CR3`, `.NEF`, `.ARW`), legacy CPCe 4.1 `.cpc` files (with automatic DPI-immune `twips ↔ px` calibration and Windows path resolution), native `.lquad.json` files, or entire transect folders.
2. **Configure 3-Domain Taxonomy (`Ctrl+T`):** Choose from 4 built-in templates (*Coral Reef*, *Rocky Intertidal*, *Macroalgae & Kelp*, *Soft Bottoms & Fouling*) or import/export CPCe `.txt` code files. Every major group maps to **`BIOTIC`** (living taxa; enters $S, H', 1-D, J'$ and `community_matrix.csv`), **`SUBSTRATE`** (abiotic free space; sums to 100% valid bottom without contaminating diversity indices, exported to `substrate_env_matrix.csv`), or **`EXCLUDED / TWS`** (artifacts excluded from valid bottom denominator and audited in `Photo_QC_TWS`).
3. **Overlay Reproducible Points (`Ctrl+G`):** Generate *Stratified Random*, *Simple Random* (with optional minimum spacing), *Uniform Grid*, or normalized *Fixed Matrix* (`.lqmatrix.json`) overlays with optional fixed random seeds.
4. **Fast Keyboard Annotation (`/` or `Ctrl+K` & Single-Key Hotkeys):** Press `/`, type 2–3 characters of a species/code, and press `Enter` to assign and auto-advance the **Dynamic Loupe (`2×–12×`)** to the next unassigned point—or assign single-key hotkeys in `Ctrl+T` for instant 1-keystroke classification.
5. **Optics & Metric Geometry:** Enhance underwater visibility non-destructively (Brightness, Contrast, Gamma, Blue/Green Cast Fix, Dehaze, Sharpen), undistort GoPro/dome lenses via Brown-Conrady presets, rectify oblique frames via **4-Corner Perspective Homography**, and measure planar areas (`cm²`) and lengths (`cm`).
6. **Scientific Outputs & Lab Tools:**
   - `Ctrl+I`: Live 3-Domain KPI summary & Monte Carlo species/Shannon accumulation curves (`specaccum`).
   - `Ctrl+Alt+E`: Native 6-sheet **LibreOffice Calc (`.ods`)** workbook with live OpenFormula equations.
   - `Ctrl+Shift+E`: 4-table **R (`vegan` / `tidyverse`)** CSV suite (+ optional `.xlsx`).
   - `Ctrl+P`: **300 DPI (`PNG`/`TIFF`/`PDF`)** annotated publication figures with metric scale bar and 3-domain legend.
   - **Laboratory Menu:** Multi-level **Inter-Observer Cohen's Kappa ($\kappa$)** (Species, Major Group, 3-Domain + F1/Dice & confusion matrix), **Permanent Quadrat Time-Series (`T0 → T1`)** Markov transition matrices (Persistence, Recruitment, Mortality), and **100% Offline Local AI Assistant (`Ctrl+Shift+A` / `Ctrl+Alt+A`)** for user-trained patch classification and 1-click colony polygon segmentation.
