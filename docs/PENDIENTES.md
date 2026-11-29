# Hoja de Ruta y Pendientes — Proyecto Panorama

**Versión actual:** `0.3.3`  
**Objetivo:** Continuar el desarrollo de esta alternativa libre (FOSS) a Microsoft ICE 2.0.3.0, manteniendo contexto claro entre sesiones.

---

## Estado Actual Verificado

- **Motor de cosido** (`src/panorama/engine.py`): Detección (`SIFT`, `AKAZE`, `ORB`), emparejamiento, *Bundle Adjustment* (`BundleAdjusterRay`), nivelación horizontal y vertical (`wave_mode`: `horiz`, `vert`, `none`), compensación de exposición (`channels`, `channels_blocks`, `gain`, `gain_blocks`), búsqueda de costuras (`GraphCutSeamFinder` / `DpSeamFinder` con protección `warpRoi`) y fusión multi-banda (hasta 10 bandas).
- **Proyecciones** (`src/panorama/projections.py`): `spherical`, `cylindrical`, `perspective`, `mercator`, `stereographic`, `fisheye`, `transverse_mercator`.
- **Bordes** (`src/panorama/cropper.py`): Recorte automático máximo sin bordes negros (`auto`), relleno por *inpainting* (`complete`) o lienzo completo (`none`).
- **Interfaz Gráfica** (`src/panorama/gui.py` + `panorama_gui.bat`): PySide6 con tema oscuro, miniaturas EXIF con casillas de selección manual, drag & drop, visor con zoom/paneo, vista previa rápida (`2.5 MP`), indicador visual de modo en barra superior y flujo de exportación inteligente a resolución completa.
- **Pruebas reales validadas:**
  - Panorama horizontal de 4 fotos (`prueba/panorama_salida.jpg`, `7228×3971 px`).
  - Panorama vertical de 6 fotos (`prueba/panorama_salida_vertical.jpg`, `1772×3604 px` en modo vista previa).

---

## Pendientes Prioritarios

### 1. Flujo de Exportación Inteligente en GUI *(Completado en v0.2.0)*
- [x] Detectar si el resultado en pantalla proviene de **Vista Previa Rápida (2.5 MP)**.
- [x] Al pulsar **Guardar Panorama...** sobre una vista previa, preguntar si se desea renderizar automáticamente a **Resolución Completa** antes de guardar (evitando exportar por accidente la versión reducida).
- [x] Mostrar un indicador visual claro en la barra superior cuando el visor muestra una vista previa vs. resolución completa.

### 2. Ajustes Interactivos Estilo ICE *(Completado en v0.2.1)*
- [x] **Orientación manual (Yaw / Pitch / Roll):** Controles para rotar e inclinar el panorama proyectado sin repetir la alineación.
- [x] **Recorte manual interactivo:** Permitir arrastrar un rectángulo de recorte directamente sobre el visor (además del recorte automático).
- [x] **Previsualización rápida al cambiar parámetros:** Re-proyectar o re-fusionar sin repetir la detección SIFT cuando ya se alinearon las fotos.

### 3. Mejoras de Calidad en Cielos y Bordes (Prioridad Media)
- Investigar fusión de baja frecuencia o suavizado adicional para diferencias de exposición amplias en cielos uniformes (como el observado en el panorama horizontal de 28.7 MP).
- Mejorar el autocompletado de bordes (`--crop complete`) con un algoritmo tipo *PatchMatch* o modelo local opcional (ej. LaMa vía ONNX).

### 4. Formatos Avanzados y Modos Extra (Prioridad Baja / Futuro)
- **Preservación de metadatos GPS / EXIF:** Si las imágenes de entrada tienen coordenadas GPS, la panorámica exportada debe mantenerlas; si difieren ligeramente entre tomas, conservar las de la primera imagen.
- Soporte nativo para archivos **RAW** (`.dng`, `.cr2`, `.nef`, `.arw`) mediante `rawpy` / `LibRaw` y tubería de 16 bits.
- Modo de **panorama estructurado en cuadrícula** (filas × columnas para tomas con teleobjetivo/zoom extremo).
- Extracción de fotogramas desde **video** (con `ffmpeg` / `OpenCV`), equivalente a `VideoWrapper` de ICE.
- Empaquetado en ejecutable portable para Windows (PyInstaller / Nuitka) sin requerir Python instalado.
