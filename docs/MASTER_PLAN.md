# LibreQuad — Plan Maestro de Arquitectura y Ejecución por Fases

## 1. Visión y Decisiones de Diseño Consensuadas

- **Nombre y Licencia:** **LibreQuad** — Software Libre bajo **GNU GPLv3**.
- **Plataforma:** Aplicación de escritorio nativa **100% offline** en **Python 3.12+/3.14 + PySide6 (Qt6)**, multiplataforma (Linux, Windows, macOS).
- **Idioma:** Interfaz **bilingüe Español / Inglés** conmutable en caliente (`i18n` basado en catálogos JSON ligeros).
- **Compatibilidad CPCe:** **Bidireccional completa con CPCe 4.1** (lectura y escritura de `.cpc` con conversión exacta `twips <-> píxeles` inmune a DPI y resolución multiplataforma de rutas Windows, más lectura/edición/escritura de listas jerárquicas `.txt`).
- **Formato Moderno Nativo:** `.lquad.json` por fotocuadrante y `.lqproj` por proyecto/campaña para preservar geometría de perspectiva, filtros submarinos no destructivos, EXIF/GPS, series temporales y QA/QC.
- **Enfoque Ecológico:** Bentos general (intermareal rocoso, macroalgas, invertebrados sésiles, sustrato, fondos blandos) + modo de compatibilidad exacta con **Arrecifes de Coral** (lógica `TWS` excluida del total válido).
- **Salidas sin Excel:** Generación nativa de libros **LibreOffice Calc (`.ods`)** con múltiples pestañas, formato y fórmulas editables + botón *"Abrir en LibreOffice Calc"*, matrices listas para **R (`vegan` / `tidyverse`)**, CSV/XLSX y gráficos integrados (incluyendo curva de acumulación/estabilización).
- **Productividad e IA:** Núcleo ultraliviano sin dependencias pesadas de GPU, optimizado para teclado y lupa dinámica, con una arquitectura de **plugin opcional en la Fase 10** para clasificación asistida de puntos y segmentación de áreas tipo *Segment Anything (SAM)*.

---

## 2. Arquitectura Modular del Código (`src/librequad/`)

Separación estricta entre **núcleo científico (`core`, 100% testeable sin interfaz gráfica)** e **interfaz Qt6 (`ui`)**, lo que permite desarrollar, probar y verificar cada fase en pocos segundos y con mínimo consumo de tokens:

```text
LibreQuad/
├── pyproject.toml
├── README.md
├── LICENSE                         # GNU GPLv3
├── docs/
│   ├── MASTER_PLAN.md              # Este documento maestro
│   ├── CPC_FORMAT_SPEC.md          # Especificación .cpc / .txt / .lquad.json
│   └── PROGRESS.md                 # Estado vivo por fase y protocolo anti-corte de tokens
├── src/librequad/
│   ├── __init__.py
│   ├── main.py                     # Punto de entrada Qt6 + CLI opcional por lotes
│   ├── i18n/                       # Diccionarios es.json / en.json y gestor de idioma
│   ├── core/                       # Lógica pura (sin dependencia de Qt)
│   │   ├── models.py               # Dataclasses: Taxonomy, QuadratAnnotation, Point, Shape, Project
│   │   ├── taxonomy_io.py          # Lectura/escritura .txt CPCe + plantillas bentónicas/coral
│   │   ├── cpc_io.py               # Parser y exportador bidireccional .cpc (twips, rutas Windows)
│   │   ├── native_io.py            # Lectura/escritura .lquad.json y .lqproj
│   │   ├── sampling.py             # Generadores reproducibles (aleatorio, estratificado, grilla, matriz fija)
│   │   ├── geometry.py             # Calibración métrica, áreas planares, longitudes y homografía 4 esquinas
│   │   ├── image_pipeline.py       # Filtros submarinos no destructivos, EXIF/GPS, RAW y corrección de lente
│   │   ├── stats.py                # Cobertura %, Shannon (ln/log2/log10), Simpson, Pielou, rarefacción
│   │   ├── qaqc_timeseries.py      # Kappa de Cohen inter-observador y matrices de transición T0 -> T1
│   │   └── exporters/
│   │       ├── ods_exporter.py     # Generador nativo LibreOffice Calc (.ods con fórmulas y estilos)
│   │       ├── r_csv_exporter.py   # Matrices anchas (vegan) y tablas tidy (tidyverse) + .xlsx opcional
│   │       └── figure_exporter.py  # Renderizado de fotos anotadas con barra de escala y leyenda (PNG/TIFF/PDF)
│   ├── plugins/
│   │   ├── base.py                 # Contrato limpio para plugins opcionales
│   │   └── ai_assistant.py         # (Fase 10, opcional) Clasificador local + segmentación asistida
│   └── ui/                         # Interfaz gráfica PySide6 (Qt6)
│       ├── main_window.py          # Ventana principal, menús bilingües, árbol de proyecto/lote
│       ├── canvas_view.py          # QGraphicsView acelerado: zoom, paneo, puntos, polígonos, grilla, 4 esquinas
│       ├── loupe_widget.py         # Lupa dinámica centrada en el punto activo
│       ├── image_controls.py       # Panel no destructivo: brillo, contraste, balance azul/verde, CLAHE
│       ├── code_assigner.py        # Árbol taxonómico + buscador difuso instantáneo + atajos de teclado
│       ├── taxonomy_editor.py      # Editor visual de listas de códigos .txt y grupos funcionales
│       ├── stats_preview.py        # Vista previa de tablas + curva de estabilización/acumulación
│       └── dialogs/                # Diálogos de muestreo, calibración, QA/QC, series temporales y exportación
└── tests/                          # Suite pytest automatizada por cada fase
```

---

## 3. Hoja de Ruta en 10 Fases Autocontenidas (Diseño Anti-Corte de Tokens)

Cada fase está dimensionada para completarse cómodamente en **una sola sesión**, dejando código funcional, tests en verde (`pytest`) y un commit limpio en Git antes de pasar a la siguiente.

### Fase 1 — Cimientos, Modelos de Datos, i18n y Compatibilidad Taxonómica (`.txt`)
- **Alcance:** Configuración de `pyproject.toml`, entorno virtual `.venv`, sistema bilingüe `es`/`en`, modelos centrales (`models.py`), parser/escritor 100% compatible de archivos de códigos CPCe `.txt` (`taxonomy_io.py`) y 4 plantillas listas (Coral, Intermareal Rocoso, Macroalgas, Sustrato/Invertebrados).
- **Criterio de cierre:** `pytest tests/test_taxonomy.py` pasando al 100% (lectura/escritura round-trip de `.txt` de CPCe, manejo de `NOTES, NOTES, NOTES` y banderas de exclusión `TWS`).

### Fase 2 — Motor Bidireccional `.cpc` + Formato Nativo `.lquad.json` y Muestreo de Puntos
- **Alcance:** Parser y exportador `.cpc` (`cpc_io.py`) con conversión exacta `twips <-> px` y buscador inteligente de rutas Windows en Linux; serializador `.lquad.json` (`native_io.py`); motor de muestreo reproducible con semilla (`sampling.py`: aleatorio simple, aleatorio estratificado `RxC x N`, grilla uniforme y matriz fija de puntos).
- **Criterio de cierre:** `pytest tests/test_cpc_io.py tests/test_sampling.py` verificando round-trip `.cpc -> LibreQuad -> .cpc` sin deriva de coordenadas y distribución exacta por estratos.

### Fase 3 — Visor Gráfico Qt6, Lupa Dinámica, Filtros Submarinos y EXIF/GPS
- **Alcance:** Ventana principal PySide6 bilingüe, árbol lateral de carpeta/lote, lienzo `QGraphicsView` de alto rendimiento para fotos de 20–50 MP, **lupa dinámica** sobre el punto seleccionado, extracción EXIF/GPS/fecha y panel de filtros submarinos en tiempo real no destructivos (brillo, contraste, gamma, corrección azul/verde, nitidez).
- **Criterio de cierre:** Apertura fluida de imágenes de prueba, ajuste de borde activo y grilla virtual, filtros instantáneos y cambio de idioma ES/EN en vivo.

### Fase 4 — Flujo Ultrarrápido de Anotación de Puntos y Editor Visual de Códigos
- **Alcance:** Creación/superposición de puntos desde la GUI, asignación por clic, **atajos de teclado y buscador rápido difuso** (escribir 2-3 letras y `Enter` para asignar y saltar automáticamente al siguiente punto con la lupa), notas por punto, abrir/guardar `.cpc` y `.lquad.json` desde interfaz, y editor visual de listas `.txt`.
- **Criterio de cierre:** Flujo completo de punta a punta para abrir fotos o archivos `.cpc`, anotar un cuadrante completo solo con teclado o ratón, y guardarlo tanto en `.lquad.json` como en `.cpc`.

### Fase 5 — Geometría del Cuadrante: Perspectiva de 4 Esquinas, Escala y Áreas/Longitudes
- **Alcance:** Herramienta interactiva de **corrección de perspectiva de 4 esquinas (homografía)** con dimensiones reales del marco (`cm`), calibración lineal con regla/escala, y herramientas vectoriales de **áreas planares** (polígono, mano alzada, elipse/círculo) y **longitudes/diámetros** (polilínea), incluyendo su lectura/exportación hacia `.cpc` y `.lquad.json`.
- **Criterio de cierre:** Tests geométricos exactos (`cm` y `cm²`) sobre figuras sintéticas de tamaño conocido y trazado fluido en el lienzo Qt6.

### Fase 6 — Motor Estadístico, Exportación Nativa a LibreOffice Calc (`.ods`) y Matrices para R
- **Alcance:** Cálculo por foto y por sitio/transecta/lote de conteos, `% Cobertura válida` (excluyendo `TWS`), `% Total`, Media, DE, EE, Riqueza ($S$), Shannon-Wiener ($H'$ en $\ln$, $\log_2$, $\log_{10}$), Simpson ($1-D$ y $D$), Equitatividad de Pielou ($J'$) y resúmenes de áreas/longitudes. Generador `.ods` (`odfpy`) con pestañas formateadas, fórmulas reales de Calc y botón **"Abrir en LibreOffice Calc"**, más exportador **CSV Tidy** y **Matriz Comunidad $\times$ Sitio para `vegan` en R** (y `.xlsx` opcional).
- **Criterio de cierre:** Validación numérica contra resultados conocidos de CPCe/`vegan` y apertura directa sin errores del `.ods` generado en LibreOffice Calc 26.2.

### Fase 7 — Vista Previa Estadística en Vivo y Exportación de Figuras para Publicación
- **Alcance:** Panel estadístico integrado en la app con tabla resumen y **curva de acumulación / estabilización de especies vs. puntos/cuadrantes**, más exportador gráfico de alta resolución (PNG/TIFF/PDF) de fotocuadrantes anotados con puntos/polígonos coloreados, **barra de escala métrica** y leyenda taxonómica lista para informes y *papers*.
- **Criterio de cierre:** Generación verificada de gráficos de estabilización y láminas PNG/PDF con escala y leyenda.

### Fase 8 — Laboratorio Científico: QA/QC Inter-Observador y Series Temporales (`T0 -> T1`)
- **Alcance:** Módulo de **Control de Calidad entre Observadores** (comparación de dos `.cpc`/`.lquad.json` sobre las mismas fotos: % de concordancia global y por taxón, matriz de confusión y **Kappa de Cohen $\kappa$**) y módulo de **Cuadrantes Permanentes / Series Temporales** (comparación `T0 -> T1 -> Tn` con matriz de transición punto a punto y cambio neto de cobertura/área), exportables también a `.ods` y R.
- **Criterio de cierre:** Tests matemáticos de $\kappa$ de Cohen y matrices de transición temporal + diálogo comparativo en la UI.

### Fase 9 — Etapa Avanzada de Imagen: Formatos RAW Submarinos y Lentes Gran Angular / GoPro
- **Alcance:** Carga directa y revelado no destructivo de archivos **RAW de cámara** (`.ORF` de Olympus/OM System TG, `.CR2/.CR3`, `.NEF`, `.ARW`, `.DNG` mediante `rawpy`/`imageio`) y módulo de **corrección de distorsión radial/ojo de pez** con perfiles configurables para GoPro y cúpulas submarinas.
- **Criterio de cierre:** Procesamiento de imágenes RAW/gran angular manteniendo coordenadas trazables y exportación limpia.

### Fase 10 — Plugin Opcional de IA Local y Empaquetado Multiplataforma
- **Alcance:** Implementación del plugin desacoplado (`plugins/ai_assistant.py`, activable solo si el usuario instala las dependencias opcionales `[ai]`) para: (a) entrenar un clasificador rápido sobre parches de tus propios archivos `.cpc`/`.lquad.json` y pre-sugerir códigos, y (b) trazado asistido de colonias/parches con un clic (MobileSAM/ONNX ligero en CPU o GPU). Además, scripts de empaquetado (`AppImage`/`.deb` en Linux, ejecutable Windows/macOS) y guía de usuario.
- **Criterio de cierre:** App base funcionando al 100% sin el plugin, plugin funcionando al instalar extras `[ai]`, y ejecutable empaquetado probado en Ubuntu.

---

## 4. Protocolo de Trabajo para No Perder Contexto entre Sesiones

1. **Una fase a la vez:** Al iniciar o continuar una sesión, basta con pedir *"Ejecutemos la siguiente fase pendiente de LibreQuad"*.
2. **Lectura mínima de arranque:** El asistente solo necesita leer `docs/PROGRESS.md` y la sección correspondiente de `docs/MASTER_PLAN.md` (menos de 2.000 tokens).
3. **Cierre atómico por fase:** Al terminar cada fase:
   - Se corren todos los tests automatizados (`pytest`).
   - Se actualiza `docs/PROGRESS.md` marcando la fase como completada, anotando decisiones técnicas y archivos creados.
   - Se crea un commit de Git (`git commit -m "feat(phase-X): ..."`) para tener un punto de restauración seguro.
