# Guía Completa para Entender el Libro `.ods` / `.xlsx` de LibreQuad

Esta guía explica **pestaña por pestaña, columna por columna y fórmula por fórmula** cómo interpretar el libro de cálculo que exporta **LibreQuad** (`.ods` para LibreOffice Calc y `.xlsx` para Microsoft Excel), qué información extraer directamente para tesis, informes o artículos científicos, y cómo trabajan las fórmulas vivas autocontenidas.

---

## 1. Mapa Rápido: ¿Qué pestaña debo abrir?

El libro está ordenado de **resumen → análisis → datos crudos → referencia**. Todas las pestañas están conectadas mediante fórmulas nativas (sin macros ni valores congelados).

| # | Pestaña | ¿Para qué sirve? | ¿Cuándo abrirla? |
|:-:|:---|:---|:---|
| **1** | **`Data Summary`** | **Hoja principal del investigador:** QA/QC, coberturas (`%`), frecuencias de ocurrencia, conteos y los 9 índices de diversidad biótica por cuadrante y global. | **Siempre primero.** De aquí sale el 90 % de las tablas de resultados de un informe o paper. |
| **2** | **`Tidy_Data`** | Tabla larga (`1 fila = 1 Imagen × 1 Código`) con porcentajes calculados con fórmulas vivas. | Para importar directo a **R (`tidyverse` / `ggplot2` / `vegan`)**, Python (`pandas`) o tablas dinámicas. |
| **3** | **`{proyecto}_%cover`** | Matriz ancha (`1 fila = 1 foto`, columnas = categorías y subcategorías en `%`). | Para gráficos rápidos por foto o matrices de cobertura en formato ancho. |
| **4** | **`{proyecto}`** | Cuadro resumen clásico compatible con **CPCe 4.1**. | Si necesitas entregar un reporte con el formato histórico de CPCe. |
| **5** | **`{proyecto}_imgsummary`** | Matriz de puntos clasificados (`s_pt1..s_ptN`, `m_pt1..m_ptN`, `n_pt1..n_ptN`) por foto. | Es la **fuente viva** que alimenta `%cover` y `Data Summary`. |
| **6** | **`{proyecto}_raw`** | Registro crudo punto por punto (34 columnas, incluye metadatos EXIF). | Para auditoría fina punto a punto o compatibilidad con bases de datos CPCe. |
| **7** | **`{proyecto}_archive`** | Metadatos de campaña y cámara por foto (`Photo Date`, `Photo Time`, `Camera`, `Lens`, GPS, profundidad). | Para documentar el esfuerzo fotográfico y equipo utilizado. |
| **8** | **`Codefile_Dict`** | Diccionario taxonómico completo (`Code`, `Full_Name`, `Major_Category`, `Domain`, `Color_Hex`). | Para consultar el significado de cada código sin necesitar el archivo `.txt` original. |
| **9** | **`Diversity_Calc`** | Hoja auxiliar de términos intermedios ($-p_i \ln p_i$ y $p_i^2$) por especie biótica. | **No editar ni borrar:** alimenta en vivo a $H'$, $1-D$ y Hill $q_2$ en `Data Summary`. |
| *(10)* | **`Areas_y_Longitudes`** | *(Opcional, solo aparece si trazaste polígonos o líneas)* Áreas planares ($\text{cm}^2$), perímetros y longitudes ($\text{cm}$). | Para reportar tamaño de colonias, cobertura planar o longitudes de talos. |

---

## 2. Regla de Oro: El Modelo Ecológico de 3 Dominios

Antes de leer cualquier porcentaje o índice, recuerda cómo clasifica LibreQuad cada punto:

1. **`BIOTIC` (Organismos vivos):** algas, corales, invertebrados sésiles/móviles, etc.
2. **`SUBSTRATE` (Sustrato abiótico natural):** roca, arena, fondo mixto, grava, etc.
3. **`EXCLUDED` / `TWS` (Artefactos / no observable):** cinta métrica (`T`), varilla (`W`), sombra (`Sha`), desenfoque, desconocido (`Unk`).

> [!IMPORTANT]
> **Dos invariantes ecológicas en todo el libro:**
> 1. **Fondo válido = 100 %:** `BIOTIC + SUBSTRATE = 100 %` (los puntos `TWS` se excluyen del denominador de cobertura).
> 2. **Diversidad estrictamente biótica:** Todos los índices de biodiversidad ($S$, $H'$, $1-D$, Hill $q_0/q_1/q_2$, $J'$, $d$, $D_{Mg}$) se calculan **únicamente sobre `BIOTIC`**. Un cuadrante con 80 % de arena nunca infla la riqueza ni distorsiona Shannon o Simpson.

---

## 3. Cómo Leer `Data Summary` (Pestaña 1)

`Data Summary` tiene la columna `A` y el encabezado (filas `1–6`) **inmovilizados (*Freeze Panes*)**, y todas sus tablas comparten exactamente la misma alineación vertical de columnas:

- **Columna `A`:** Nombre de la métrica, categoría mayor o especie.
- **Columnas `B .. <ULT_COL>`:** Un cuadrante / fotografía por columna (`C1`, `C2`, ..., `Ck`).
- **Columna siguiente (`POOLED / SUM`):** Resultado agrupado (*pooled*) de todo el transecto.
- **Siguientes 3 columnas (`MEAN`, `STD. DEV.`, `STD. ERROR`):** Promedio, desviación estándar y error estándar **entre cuadrantes**.
- **Últimas 2 columnas:**
  - En bloques de `% Cover`: `FREQ_OCC_%` y `MEAN_BIOTIC_%`.
  - En bloques de `Point Counts`: `WITHIN-GROUP SW (H')` y `WITHIN-GROUP SIMPSON (1-D)`.

---

### 3.1. Bloque de Esfuerzo y QA/QC (Filas 6–10)

| Fila | Etiqueta | Fórmula viva (Excel / Calc) | Qué te dice |
|:---:|:---|:---|:---|
| **6** | `TRANSECT / QUADRAT NAME` | Texto (`C1`, `C2`, ...) | Identificador de cada cuadrante/foto. |
| **7** | `Number of frames` | `1` por foto (`SUM` en `POOLED / SUM`) | Número total de cuadrantes ($k$) del transecto. |
| **8** | `Total points` | Conteo total por foto (`SUM` en `POOLED / SUM`) | Total de puntos clasificados (Biota + Sustrato + TWS). |
| **9** | `Total points (minus tape+wand+shadow)` | Enlace a `{proyecto}_%cover` | Puntos de **fondo válido** (`Biota + Sustrato`). Es el denominador de la cobertura `%`. |
| **10** | **`% Lost/Control (TWS)`** | `=IF(B8=0, 0, (B8-B9)/B8*100)` | **Control de calidad fotográfica:** porcentaje de puntos perdidos por sombra, cinta, varilla o no identificables. |

**Semáforo automático en la Fila 10 (formato condicional):**
- **Sin color ($\le 10\%$):** Calidad óptima.
- **Amarillo ($> 10\%$ y $\le 20\%$):** Aviso QA/QC — pérdida moderada de información.
- **Rojo ($> 20\%$):** Crítico — considerar revisar o descartar la fotografía del análisis.

---

### 3.2. Bloques de Cobertura `%` (Sección A: Categorías Mayores y Sección B: Subcategorías)

Cada fila representa una categoría mayor (ej. `RHODOPHYTA (RHO)`) o una subcategoría/especie (ej. `Gelidiales (GEL)`).

| Columna | Fórmula viva | Significado e interpretación |
|:---|:---|:---|
| **`B .. <ULT_COL>`** | Enlace a `{proyecto}_%cover` | Cobertura `%` en ese cuadrante individual sobre fondo válido (`TWS` se reporta sobre total de puntos). |
| **`POOLED_%`** | `=IF(D9=0, 0, (D<fila_cnt>/D9)*100)` | Cobertura global sumando todos los puntos del transecto como una sola muestra grande. |
| **`MEAN`** | `=AVERAGE(B<r>:<ULT><r>)` | **Cobertura media por cuadrante (%)** — es el valor más estándar para reportar junto a `STD. DEV.` o `STD. ERROR` ($\text{Media} \pm \text{EE}$). |
| **`STD. DEV.`** | `=IF(COUNT(...)>1, STDEV(...), 0)` | Desviación estándar entre cuadrantes (protegida contra `#DIV/0!` cuando $k = 1$). |
| **`STD. ERROR`** | `=IF(COUNT(...)>0, <SD>/SQRT(COUNT(...)), 0)` | Error estándar de la media ($\text{DE} / \sqrt{k}$). Útil para barras de error en gráficos. |
| **`FREQ_OCC_%`** | `=IF(COUNTA($B$6:$<ULT>$6)=0, 0, COUNTIF(B<r>:<ULT><r>, ">0")/COUNTA($B$6:$<ULT>$6)*100)` | **Frecuencia de ocurrencia (%):** en qué porcentaje de los cuadrantes estuvo presente esa especie/categoría. Permite distinguir una especie *abundante pero parcheada* (alta `MEAN`, baja `FREQ_OCC_%`) de una *constante* (`FREQ_OCC_% = 100%`). |
| **`MEAN_BIOTIC_%`** | `=IF(D<bio_tot>=0, 0, (D<fila_cnt>/D<bio_tot>)*100)` | **Composición relativa estrictamente biótica (%):** porcentaje que representa ese taxón **solo dentro de los organismos vivos** (excluyendo arena, roca y TWS). Suma `100.00%` entre todos los grupos bióticos. |

> [!TIP]
> **¿Cuándo usar `MEAN` vs `MEAN_BIOTIC_%`?**
> - Usa **`MEAN ± STD. ERROR`** para responder *"¿Qué porcentaje del fondo marino ocupa el alga X?"* (incluyendo sustrato libre en el 100 %).
> - Usa **`MEAN_BIOTIC_%`** para responder *"Dentro de la comunidad viva presente, ¿qué proporción corresponde al alga X?"* (ideal para comparar estructura comunitaria entre sitios con distinta proporción de roca/arena).

---

### 3.3. Bloques de Conteos (`Point Counts`) y Diversidad Intra-Grupo

Las secciones **C** (`MAJOR CATEGORY (Point Counts)`) y **D** (`SUBCATEGORIES (Point Counts)`) muestran los conteos brutos de puntos (`COUNTIF` desde `_imgsummary`), con `SUMS`, `MEAN`, `STD. DEV.`, `STD. ERROR` y dos columnas exclusivas de grupos bióticos:

- **`WITHIN-GROUP SW (H')`** y **`WITHIN-GROUP SIMPSON (1-D)`:** Miden la diversidad **dentro de un único grupo funcional/taxonómico** (por ejemplo, qué tan diversas son las especies *dentro de Rhodophyta* únicamente). **No confundir** con la diversidad global de toda la comunidad biótica.

Debajo de la Sección C aparecen dos filas clave:
- **`TOTAL TRANSECT POINTS`:** Total de puntos analizados por cuadrante y en el transecto.
- **`TOTAL BIOTIC POINTS (Living Community)`:** Total de puntos estrictamente bióticos ($N_{\text{bio}}$), usado como denominador de todos los índices de diversidad.

---

### 3.4. Bloque de Índices Ecológicos (`BIOTIC DIVERSITY INDICES — Per Quadrat & Pooled`)

Ubicado directamente debajo de `TOTAL BIOTIC POINTS`, calcula **9 índices modernos exclusivamente sobre el dominio `BIOTIC`** para **cada cuadrante**, para el **transecto agrupado (`POOLED`)** y su **promedio entre cuadrantes (`MEAN`, `STD. DEV.`, `STD. ERROR`)**.

| Índice | Ecuación | Fórmula viva en Excel / Calc | Rango | Interpretación ecológica |
|:---|:---|:---|:---|:---|
| **Riqueza específica (`S`)** | $S = \sum \mathbb{I}(n_i > 0)$ | `=COUNTIF(B<r1>:B<r2>, ">0")` | $0, 1, 2, \dots$ | Número total de especies/taxones **bióticos** detectados. |
| **Shannon-Weaver (`H'`)** | $H' = -\sum_{i=1}^{S} p_i \ln(p_i)$ | `=SUM('Diversity_Calc'!B<r1>:B<r2>)` | $[0, \ln S]$ | Combina riqueza y equitatividad (sensible a especies raras). `0` indica dominancia total de 1 sola especie; valores típicos bentónicos van de `0.5` a `2.5+`. |
| **Simpson de diversidad (`1 - D`)** | $1 - D = 1 - \sum_{i=1}^{S} p_i^2$ | `=IF(N_bio<=0, 0, 1-SUM('Diversity_Calc'!B<r1>:B<r2>))` | $[0, 1)$ | Probabilidad de que dos puntos bióticos elegidos al azar pertenezcan a **especies distintas**. Más sensible a especies dominantes. |
| **Hill `q0` (`S`)** | ${}^0D = S$ | `=B<fila_S>` | $[0, S]$ | Número efectivo de especies dando igual peso a raras y comunes (= riqueza $S$). |
| **Hill `q1` (`exp(H')`)** | ${}^1D = e^{H'}$ | `=IF(S=0, 0, EXP(H'))` | $[0, S]$ | **Número efectivo de especies comunes** (equivalente lineal de Shannon). Es mucho más intuitivo que $H'$: una comunidad con $q_1 = 4$ es exactamente **el doble de diversa** que una con $q_1 = 2$. |
| **Hill `q2` (`1/D`)** | ${}^2D = \dfrac{1}{\sum p_i^2}$ | `=IFERROR(1/SUM('Diversity_Calc'!B<r1>:B<r2>), 0)` | $[0, S]$ | **Número efectivo de especies muy abundantes/dominantes** (inverso de Simpson). Siempre cumple $q_0 \ge q_1 \ge q_2$; cuanto más cercanas son $q_0, q_1, q_2$, más equitativa es la comunidad. |
| **Equitatividad de Pielou (`J'`)** | $J' = \dfrac{H'}{\ln(S)}$ | `=IF(S>1, H'/LN(S), 0)` | $[0, 1]$ | Qué tan uniformemente se reparten los puntos entre las especies presentes (`1.0` = todas exactamente igual de abundantes; cercano a `0` = fuerte dominancia de una especie). Devuelve `0` si $S \le 1$. |
| **Dominancia de Berger-Parker (`d`)** | $d = \dfrac{\max(n_i)}{N_{\text{bio}}}$ | `=IF(N_bio=0, 0, MAX(B<r1>:B<r2>)/N_bio)` | $(0, 1]$ | Proporción de la comunidad biótica acaparada por la **especie más abundante**. Valores altos (ej. `0.85`) indican monopolización por una sola especie. |
| **Riqueza de Margalef (`D_Mg`)** | $D_{Mg} = \dfrac{S - 1}{\ln(N_{\text{bio}})}$ | `=IF(OR(S<=1, N_bio<=1), 0, (S-1)/LN(N_bio))` | $[0, \infty)$ | Riqueza estandarizada por el esfuerzo de muestreo biótico ($N_{\text{bio}}$), útil para comparar cuadrantes con distinto número de puntos vivos. |

> [!NOTE]
> **¿Por qué `POOLED` suele ser distinto de `MEAN` en los índices de diversidad?**
> - **`MEAN ± STD. ERROR`** es la **diversidad alfa promedio por cuadrante** (útil para pruebas estadísticas entre sitios como ANOVA / Kruskal-Wallis usando cada foto como réplica).
> - **`POOLED`** es la **diversidad gamma del transecto completo** (todas las fotos sumadas). Como especies distintas aparecen en distintas fotos, es normal que $S_{\text{pooled}} \ge S_{\text{mean}}$ y $H'_{\text{pooled}} \ge H'_{\text{mean}}$.

---

## 4. Cómo Usar `Tidy_Data` (Pestaña 2) en R y Análisis Estadístico

`Tidy_Data` tiene **autofiltro nativo** y fila de encabezado congelada, con 13 columnas pensadas para entrar directo a R sin limpiar nada:

`Project | Transect | Quad | Image | Domain | Major_Category | Subcategory_Code | Subcategory_Name | Points | Total_Valid_Points | Total_Biotic_Points | Cover_Effective_% | Cover_Biotic_%`

- **`Cover_Effective_%`:** `=IF(E2="EXCLUDED", 0, IF(J2=0, 0, (I2/J2)*100))` — cobertura sobre fondo válido (`0` para `TWS`).
- **`Cover_Biotic_%`:** `=IF(E2<>"BIOTIC", 0, IF(K2=0, 0, (I2/K2)*100))` — proporción estrictamente dentro de la comunidad viva (`0` para `SUBSTRATE` y `EXCLUDED`).

### Ejemplo listo para copiar y pegar en R (`tidyverse` + `vegan`)

```r
library(readODS)   # o library(readxl) si usas .xlsx
library(dplyr)
library(tidyr)
library(ggplot2)
library(vegan)

# 1. Leer la pestaña Tidy_Data directamente
tidy <- read_ods("MiTransecto.ods", sheet = "Tidy_Data")
# Con .xlsx: tidy <- readxl::read_excel("MiTransecto.xlsx", sheet = "Tidy_Data")

# 2. Gráfico rápido de cobertura media por categoría mayor (excluyendo TWS)
tidy |>
  filter(Domain != "EXCLUDED") |>
  group_by(Image, Domain, Major_Category) |>
  summarise(Cover = sum(`Cover_Effective_%`), .groups = "drop") |>
  ggplot(aes(x = reorder(Major_Category, -Cover), y = Cover, fill = Domain)) +
  geom_boxplot() +
  labs(x = "Categoría Mayor", y = "Cobertura sobre fondo válido (%)") +
  theme_minimal()

# 3. Matriz comunitaria ancha (solo BIOTIC) lista para vegan::metaMDS / adonis2
comm_mat <- tidy |>
  filter(Domain == "BIOTIC") |>
  select(Image, Subcategory_Code, Points) |>
  pivot_wider(names_from = Subcategory_Code, values_from = Points, values_fill = 0)

row_ids <- comm_mat$Image
mat_num <- as.matrix(comm_mat[, -1])
rownames(mat_num) <- row_ids

# Diversidad de Shannon en vegan (debe coincidir exactamente con Data Summary!)
diversity(mat_num, index = "shannon")
```

---

## 5. Flujo de Fórmulas Vivas y Edición Segura

Todas las hojas están encadenadas de forma acíclica (sin referencias circulares):

```mermaid
flowchart LR
    IMG["{proyecto}_imgsummary\n(Puntos por foto)"]
    COV["{proyecto}_%cover\n(% por foto)"]
    DS["Data Summary\n(Coberturas, Conteos,\nQA/QC y Diversidad)"]
    CALC["Diversity_Calc\n(-p·ln(p) y p²)"]
    TD["Tidy_Data\n(Formato largo R)"]

    IMG --> COV
    IMG --> DS
    COV --> DS
    DS --> CALC
    CALC --> DS
    DS --> TD
```

- **Si corriges un código en `{proyecto}_imgsummary`:** LibreOffice Calc o Excel recalcularán automáticamente `{proyecto}_%cover`, `Data Summary` (incluidos `MEAN`, `SD`, `SE`, `FREQ_OCC_%`, `% Lost/Control (TWS)` y los 9 índices de diversidad), `Diversity_Calc` y `Tidy_Data`.
- **No borres la hoja `Diversity_Calc` ni `_imgsummary`:** si eliminas una de esas hojas, las fórmulas que dependen de ellas mostrarán `#REF!`. Si necesitas enviar una versión solo con valores planos a un colega, copia `Data Summary` y usa *Pegado especial → Valores*.

---

## 6. Preguntas Frecuentes

- **¿Por qué `Pielou J'` o `Margalef D_Mg` aparecen como `0.0000` en un cuadrante?**
  Cuando un cuadrante tiene solo 1 especie biótica ($S = 1$) o ningún punto biótico ($S = 0$), $\ln(S) = 0$ produciría una división por cero (`#DIV/0!`). Las fórmulas de LibreQuad protegen explícitamente estos casos devolviendo `0`.
- **¿Por qué `STD. DEV.` es `0.00` cuando exporto una sola foto?**
  Con $k = 1$ cuadrante no existe varianza muestral ($k - 1 = 0$). La fórmula `IF(COUNT(...)>1, STDEV(...), 0)` evita `#DIV/0!` automáticamente.
- **¿Dónde encuentro los datos de cámara y fecha de cada fotografía?**
  En las pestañas `{proyecto}_raw` y `{proyecto}_archive`, columnas `Photo Date`, `Photo Time`, `Camera` y `Lens` (extraídas automáticamente desde los metadatos EXIF de la imagen si están presentes).
- **¿Por qué `Codefile_Dict` está incluido dentro del libro?**
  Para que puedas archivar o compartir el `.ods`/`.xlsx` años después **sin perder el significado de los códigos cortos** ni su clasificación de 3 dominios (`BIOTIC`, `SUBSTRATE`, `EXCLUDED`), incluso si el archivo `.txt` original se extravió.
