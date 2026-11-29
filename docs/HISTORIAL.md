# Historial de Cambios

Registro cronológico de hitos y modificaciones del proyecto **Panorama**.

## [0.3.6] - 2026-11-29

### Agregado
- **Ícono oficial de la aplicación** en [assets/panorama.png](../assets/panorama.png) y [assets/panorama.ico](../assets/panorama.ico) (con transparencia), integrado en [gui.py](../src/panorama/gui.py), [build_portable.bat](../build_portable.bat) y [.github/workflows/release.yml](../.github/workflows/release.yml).
- **Selector de tema (`Sistema`, `Claro`, `Oscuro`)** en [gui.py](../src/panorama/gui.py) con persistencia mediante `QSettings`, detección automática del esquema del sistema operativo y adaptación dinámica del visor y tarjetas de galería.

### Mejorado
- Refinamiento visual de botones primarios (bordes redondeados, estados `:hover` y `:disabled`) y márgenes de la interfaz principal.

## [0.3.5] - 2026-11-29

### Agregado
- Flujo de **GitHub Actions** en [.github/workflows/release.yml](../.github/workflows/release.yml) para compilar y publicar ejecutables multiplataforma en **GitHub Releases** al etiquetar versiones `v*`:
  - **Windows:** `Panorama-win64.exe` (ejecutable único `--onefile`).
  - **Linux:** `Panorama-linux-x86_64.tar.gz`.
  - **macOS:** `Panorama-macos.zip` (`Panorama.app`).

### Cambiado
- Exclusión del relevamiento privado `docs/INFORME_INGENIERIA_INVERSA_ICE.md` en [.gitignore](../.gitignore) y limpieza de su enlace en [README.md](../README.md) y en el historial.
- Actualización de [README.md](../README.md) con instrucciones multiplataforma (Windows, Linux y macOS).

## [0.3.4] - 2026-11-29

### Agregado
- **Empaquetado portable para Windows** mediante [build_portable.bat](../build_portable.bat) con **PyInstaller** (`--onedir --windowed`), generando la carpeta distribuible `dist/Panorama/` y el archivo comprimido `release/Panorama-v<version>-win64-portable.zip`.
- Exclusión de `prueba/`, `.agents/` y `release/` en [.gitignore](../.gitignore), y conversión de enlaces internos de historial a rutas relativas para publicación en GitHub.

## [0.3.3] - 2026-11-28

### Mejorado
- **Nombre de exportación `<primera_foto>-Pano.jpg`** en [gui.py](../src/panorama/gui.py): usa el nombre base de la primera foto seleccionada seguido de `-Pano` para mantener las panorámicas ordenadas junto a su secuencia de fotos.
- `is_generated_panorama_file` en [engine.py](../src/panorama/engine.py) ahora reconoce también archivos terminados en `-Pano`.

## [0.3.2] - 2026-11-28

### Corregido
- **Error `cannot convert float NaN to integer`** en [engine.py](../src/panorama/engine.py): conversión explícita a `float` al calcular `blend_width` para evitar desbordamiento `int32` / raíz negativa sobre `dst_roi`, junto con validación de finitud de cámaras tras *Bundle Adjustment* y dimensiones de `dst_roi`.
- **Permanencia en la carpeta de trabajo** en [gui.py](../src/panorama/gui.py): `_working_directory()` mantiene la carpeta seleccionada al abrir/agregar fotos y propone guardar el panorama directamente dentro de ella (`<carpeta_trabajo>/panorama_YYYY-MM-DD_HH-MM-SS.jpg`).

## [0.3.1] - 2026-11-28

### Mejorado
- **Carga instantánea de carpetas y miniaturas en segundo plano** ([gui.py](../src/panorama/gui.py)):
  - Nuevo hilo `ThumbnailWorker` con decodificación rápida (`Image.draft`) que rellena las miniaturas progresivamente sin congelar la interfaz al ingresar a carpetas con muchas fotos (como `Fotos Usadas`).
  - Navegación segura por doble clic (`QTimer.singleShot` + `NoEditTriggers`) y manejo de errores `OSError` al leer subcarpetas.

## [0.3.0] - 2026-11-28

### Agregado
- **Navegación de subcarpetas en la galería** ([gui.py](../src/panorama/gui.py)): al abrir o arrastrar una carpeta, se muestran sus subcarpetas al inicio de la galería con icono de carpeta; hacer doble clic permite ingresar en ellas (ej. `Fotos Usadas`) y el botón **↑ Subir** permite volver a la carpeta superior.

## [0.2.9] - 2026-11-28

### Mejorado
- **Recuadro de selección de alto contraste** ([gui.py](../src/panorama/gui.py)): indicador ampliado a `26×26 px` con fondo claro (`#e6ecf5`) y borde azul brillante de `3 px` (`#5aa9ff`) en estado desmarcado (más resaltado `#ffffff` al pasar el cursor) para que sea inmediatamente visible.

## [0.2.8] - 2026-11-28

### Mejorado
- **Selección inicial desmarcada** en la galería ([gui.py](../src/panorama/gui.py)): al abrir una carpeta o agregar fotos, todas aparecen desmarcadas por defecto (`Unchecked`) para elegir manualmente solo las tomas del panorama deseado.
- **Aviso al crear `'Fotos Usadas'`** ([gui.py](../src/panorama/gui.py)): si la subcarpeta `Fotos Usadas` aún no existe, solicita confirmación al usuario antes de crearla y mover los archivos.

## [0.2.7] - 2026-11-28

### Agregado
- **Organización automática de fotos usadas** ([gui.py](../src/panorama/gui.py)): nueva casilla **Mover fotos usadas a 'Fotos Usadas'** en el paso de exportación (activada por defecto). Al guardar el panorama exitosamente, mueve solo las fotos utilizadas (`used_indices`) a la subcarpeta `Fotos Usadas` (evitando sobrescrituras) y las retira de la galería actual.

## [0.2.6] - 2026-11-28

### Corregido
- **Visibilidad de panorámicas generadas en la galería** ([gui.py](../src/panorama/gui.py)): al abrir una carpeta o arrastrarla, ahora se muestran **todas** las imágenes (incluidas las panorámicas previas `panorama_salida*` y `panorama_YYYY-MM-DD_*`), cargándose estas últimas desmarcadas por defecto para evitar re-procesarlas por error.

## [0.2.5] - 2026-11-28

### Mejorado
- **Visibilidad de selección en galería** ([gui.py](../src/panorama/gui.py)): indicador de casilla ampliado a `24×24 px`, tarjetas resaltadas en azul (`#1e4477`) con texto blanco al estar marcadas (y atenuadas al desmarcar), más alternancia rápida con doble clic sobre cualquier miniatura.

## [0.2.4] - 2026-11-28

### Agregado
- **Barra de zoom para miniaturas** (`80 px` a `320 px`) en la galería del panel derecho de [gui.py](../src/panorama/gui.py), escalando en vivo el tamaño de icono (`setIconSize`) y celda (`setGridSize`), con generación de miniaturas base de hasta `320×320 px`.

## [0.2.3] - 2026-11-28

### Mejorado
- **Galería inicial en el panel derecho** en [gui.py](../src/panorama/gui.py): al abrir una carpeta o arrastrar fotos, se muestran las miniaturas grandes (`160×160 px`) en cuadrícula en la parte derecha (`right_stack`) para marcar las tomas deseadas y pulsar **Realizar Panorámica**; al finalizar cambia automáticamente al visor y permite volver con **← Elegir Fotos**.
- **Nombre de exportación por fecha de creación** (`panorama_YYYY-MM-DD_HH-MM-SS.jpg`) en [gui.py](../src/panorama/gui.py) tomando la fecha EXIF (`DateTimeOriginal`) o del archivo de la primera foto seleccionada, junto con `is_generated_panorama_file` en [engine.py](../src/panorama/engine.py) para no re-importar salidas previas.

## [0.2.2] - 2026-11-28

### Agregado
- **Detección automática de panorámica vertical** en [engine.py](../src/panorama/engine.py) (`_detect_vertical_panorama` antes de `waveCorrect`):
  - Si las tomas alineadas forman un mosaico vertical (`span_y > span_x * 1.25`) y el usuario no fijó manualmente otra proyección (`auto_vertical_projection=True`), cambia automáticamente a `transverse_mercator` e informa con un aviso.
  - [gui.py](../src/panorama/gui.py) sincroniza el selector de proyección (`cmb_projection`) con `transverse_mercator` automáticamente tras el ensamblado y respeta cambios manuales posteriores del usuario.

## [0.2.1] - 2026-11-28

### Agregado
- **Ajustes interactivos estilo ICE** en [engine.py](../src/panorama/engine.py) y [gui.py](../src/panorama/gui.py):
  - **Caché de alineación (`AlignmentState`, `align_images`, `compose_panorama`):** permite re-proyectar y re-fusionar al cambiar proyección, exposición, bandas de fusión, recorte o ángulos sin repetir detección ni *Bundle Adjustment*.
  - **Orientación manual (`Yaw / Pitch / Roll`):** controles numéricos en la GUI y botón `0°` para rotar e inclinar el panorama en vivo.
  - **Recorte manual interactivo:** herramienta **Recorte Manual** en el visor (`PanoramaViewer`) para arrastrar un rectángulo proporcional sobre la vista previa y aplicarlo automáticamente al exportar a resolución completa.
- Requisito de preservación de **metadatos GPS / EXIF** registrado en [PENDIENTES.md](docs/PENDIENTES.md).

## [0.2.0] - 2026-11-28

### Agregado
- **Flujo de exportación inteligente** en [gui.py](../src/panorama/gui.py):
  - Indicador visual tipo *badge* en la barra superior del visor (`SIN PANORAMA`, `VISTA PREVIA (2.5 MP)` en ámbar, `RESOLUCIÓN COMPLETA` en verde).
  - Detección automática al pulsar **Guardar Panorama...** sobre una vista previa: ofrece renderizar a resolución completa y guardar automáticamente al finalizar, guardar la vista previa actual o cancelar.

## [0.1.9] - 2026-11-28

### Corregido
- Auto-escalado seguro en [engine.py](../src/panorama/engine.py) cuando alguna imagen proyectada a resolución completa alcanza el límite `SHRT_MAX` (`32767 px`) de `cv2.remap` en OpenCV, evitando el error de aserción en `imgwarp.cpp`.

## [0.1.8] - 2026-11-28

### Agregado
- Documento [PENDIENTES.md](docs/PENDIENTES.md) con el estado verificado del proyecto y la hoja de ruta priorizada para continuar en próximas sesiones.

## [0.1.7] - 2026-11-28

### Mejorado
- Ajuste por defecto en [engine.py](../src/panorama/engine.py) para escenas con poco solapamiento o cielo (`pano_conf=0.55`, `match_conf=0.30`, `work_megapix=1.2`).
- Nuevo control **Confianza unión** (`0.20` – `1.00`) en [gui.py](../src/panorama/gui.py) para incluir fotos superiores/difíciles sin editar código.

## [0.1.6] - 2026-11-28

### Corregido
- Protección en [engine.py](../src/panorama/engine.py) contra bloqueos al 65% cuando una proyección diverge en ángulo vertical/extremo (`warpRoi` validado antes de warpear, uso automático de `DpSeamFinder` en lienzos grandes y corrección de relación `seam_scales[i] / sel_work_scales[i]` por imagen).

## [0.1.5] - 2026-11-28

### Agregado
- Miniaturas reales (`72×72 px` con orientación EXIF) y casillas de verificación (*checkboxes*) en la lista de fotos de [gui.py](../src/panorama/gui.py), junto con botones **Marcar todas** / **Desmarcar todas** para elegir manualmente qué fotos ensamblar cuando una carpeta mezcla varios panoramas.
- Selector de **Nivelación** (`Horizontal`, `Vertical`, `Sin corrección`) en la GUI y parámetro `wave_mode` en [engine.py](../src/panorama/engine.py) para soportar panorámicas verticales (`WAVE_CORRECT_VERT`).

## [0.1.4] - 2026-11-28

### Agregado
- Interfaz gráfica (GUI) en [src/panorama/gui.py](../src/panorama/gui.py) con **PySide6** (flujo de 4 pasos estilo ICE, drag & drop, visor con zoom/paneo, controles en vivo de proyección, detector, exposición y fusión, más vista previa rápida y exportación a resolución completa).
- Lanzador sin consola [panorama_gui.bat](../panorama_gui.bat).
- Ampliación de bandas máximas en `MultiBandBlender` (hasta 10 bandas) para suavizar transiciones amplias en cielo.

## [0.1.3] - 2026-11-28

### Mejorado
- Compensación de exposición por canales (`channels` por defecto) y fusión multi-banda ampliada (`blend_strength=8.0`, hasta 7 bandas) para suavizar transiciones en cielos uniformes.
- Nuevos flags en CLI: `--exposure` y `--blend-strength`.
- `collect_images` ahora ignora archivos `panorama_salida.*` para evitar re-procesar salidas previas al arrastrar la misma carpeta.

## [0.1.2] - 2026-11-28

### Agregado
- Lanzador [panorama.bat](../panorama.bat) en la raíz para ejecutar con doble clic (modo interactivo), arrastrando una carpeta encima o pasando argumentos desde consola.

## [0.1.1] - 2026-11-28

### Agregado
- Motor de cosido panorámico en `src/panorama/` (`engine.py`, `projections.py`, `cropper.py`, `cli.py`) basado en Python 3.12 + OpenCV (`SIFT`/`AKAZE`/`ORB`, `BundleAdjusterRay`, `GraphCutSeamFinder`, `MultiBandBlender`) + Pillow (soporte EXIF).
- Soporte para 7 proyecciones (`spherical`, `cylindrical`, `perspective`, `mercator`, `stereographic`, `fisheye`, `transverse_mercator`) y 3 modos de borde (`auto`, `complete`, `none`).
- Prueba automatizada en [tests/test_pipeline.py](../tests/test_pipeline.py) validada con éxito (escena sintética de 3 tomas traslapadas, salida `1538x592 px`).
- Documentación de uso en [USO_CLI.md](docs/USO_CLI.md) y actualización de [README.md](../README.md).

## [0.1.0] - 2026-11-28

### Agregado
- Creación de la estructura inicial del proyecto siguiendo el estándar documental en `docs/`.
- [README.md](../README.md) inicial con enlaces a `docs/` y sección de apoyo.
- `.gitignore` configurado para versionar documentación en `docs/*.md` e ignorar artefactos pesados.
