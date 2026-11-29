# Informe de Ingeniería Inversa: Microsoft Image Composite Editor (ICE) 2.0.3.0

**Versión del documento:** `0.1.0`  
**Objetivo:** Documentar la arquitectura interna, módulos, pipeline de procesamiento y algoritmos de **Microsoft Image Composite Editor (ICE)** mediante inspección estática con **REA (Reverse Engineer Anything)**, con el fin de diseñar una alternativa libre (FOSS), multiplataforma y superior.

---

## 1. Inventario y Ficha Técnica de Binarios Analizados

Directorio inspeccionado: `C:\Program Files\Microsoft Research\Image Composite Editor\`

| Artefacto | Versión | Tamaño | Arquitectura / Tipo | SHA-256 (Verificado con REA) | Rol en la Arquitectura |
| :--- | :---: | :---: | :--- | :--- | :--- |
| `ICE.exe` | 2.0.3.0 | 2,174,464 B | `x86_64` · `.NET Framework 4.5` (`il-only`) | `6504a91c8668612851cca69e18e413bf2eb2b4c811e93b807ac3f0dbd0c23859` | Interfaz gráfica WPF (MVVM), flujo de pasos, gestión de proyectos e interop WIC. |
| `StitchEngine.DLL` | 2.0.3.0 | 7,955,968 B | `x86_64` · Mixto C++/CLI + Nativo (`cpp-cli-mixed`) | `9f9f2ab674d2235ed94430ddad2df001ad912b6827a87b0d13a921f9bd847293` | Núcleo de visión por computadora (`vt::`), alineación, proyecciones, *graph-cut*, *blending*, *completion* y video. |
| `Microsoft.Research.VisionTools.Toolkit.Desktop.DLL` | 1.0.1.0 | 3,635,200 B | `x86_64` · `.NET Framework 4.5` (`il-only`) | `3ea816a9ed257b3e533abd38d9124da3a802922816bdfe76fe39d96d53eb33c4` | Controles WPF reutilizables (`ChevronNavigation`, `VideoTimeline`, `VideoTrimmer`, `Accordion`) y telemetría. |
| `Microsoft.Research.VisionTools.Toolkit.DLL` | 1.0.1.0 | 40,960 B | `x86_64` · `.NET Portable 4.5 (Profile259)` | `2691e08ac6c4a1041c87f0f5ce8ce00bf229f5773188595852e9e3d9da720822` | Utilidades portables compartidas para visión/UI. |
| `WICDiag.exe` | 2.0.3.0 | 416,768 B | `x86_64` · `.NET Framework 4.5` (`il-only`) | `c91cbbdde1c6f0e91dfa0323bca0007e80653cc04693ebc0ae02c156204df93f` | Diagnóstico de códecs WIC (Windows Imaging Component) instalados en el sistema. |
| `ShellExtension.dll` | 2.0.3.0 | 236,544 B | `x86_64` | — | Integración con el menú contextual del Explorador de Windows. |
| `WLPG.dll` | 2.0.3.0 | 287,232 B | `x86_64` | — | Conector heredado para Windows Live Photo Gallery. |

### Dependencias Clave Detectadas
- **UI y Framework:** WPF (`PresentationFramework`, `PresentationCore`, `WindowsBase`, `System.Xaml`), `Microsoft.WindowsAPICodePack.Shell` (diálogos nativos de Windows), `Newtonsoft.Json` 6.0 (serialización/APIs), `ApplicationInsights` (telemetría, descartable en la nueva versión).
- **Decodificación / Codificación de Imágenes:** Windows Imaging Component (`Microsoft.Research.ICE.WICInterop`), con soporte para `IWICDevelopRaw` (archivos RAW vía códecs del sistema) y metadatos EXIF/8BIM.
- **Aceleración GPU:** Direct3D 11 (`D3D11CreateDevice`, `ID3D11Texture2D`, `D3D11BlendState`) dentro de `StitchEngine.DLL`.
- **Video:** Wrapper nativo `Microsoft.Research.ICE.Stitching.VideoWrapper` para extracción y rotación de fotogramas, duración, FPS y recorte temporal/espacial.

---

## 2. Arquitectura General del Sistema

ICE separa limpiamente la capa de presentación (C# / WPF) del motor matemático y gráfico (C++ nativo envuelto en C++/CLI):

```
+-------------------------------------------------------------------+
|  ICE.exe (C# / WPF - Patrón MVVM)                                 |
|  - Páginas: Welcome -> Import -> Stitch -> Crop -> Export         |
|  - ViewModels: MainViewModel, VideoImportViewModel,               |
|    StructuredImportViewModel, ImageExportViewModel,               |
|    TilesetExportViewModel                                         |
|  - WICInterop (Carga/Guardado + Metadatos EXIF/RAW)               |
+---------------------------------+---------------------------------+
                                  | C++/CLI Interop (Punteros PanoRenderInfo)
                                  v
+-------------------------------------------------------------------+
|  StitchEngine.DLL (C++/CLI + C++ Nativo namespace vt::)           |
|  - StitchEngineWrapper / VideoWrapper / ThumbnailAnalyzerWrapper  |
|  - Motor de Alineación: FeatureFinder, FeaturePyramid,            |
|    FeatureMatcher, Bundle Adjustment                              |
|  - Proyecciones: AddressGeneratorChain + InverseAddressGenerator  |
|  - Costuras y Fusión: SeamFinderGraphBuildBase (Graph-Cut)        |
|  - Autocompletado: Image Completion (StartCompleting)             |
|  - GPU: Direct3D 11 + Caché en disco (%TEMP%\...\Cache)           |
+-------------------------------------------------------------------+
```

Un detalle arquitectónico clave observado en `MainViewModel` y `StitchEngineWrapper` es el uso de **punteros nativos de renderizado** (`CompositedPanoRenderInfoPointer`, `ProjectedPanoRenderInfoPointer`, `CroppedPanoRenderInfoPointer`): la UI no copia gigapíxeles a memoria administrada continuamente, sino que el motor C++ mantiene los mosaicos/pirámides en caché y expone un descriptor para renderizado interactivo bajo demanda según el *zoom* y la traslación (`XTranslation`, `YTranslation`, `Zoom`, `FitZoom`).

---

## 3. Pipeline de Procesamiento Panorámico

El análisis de `MainViewModel` y `StitchEngineWrapper` revela una máquina de estados asíncrona con soporte de cancelación (`CancelTasksAndWait`, `ProgressChanged`, `TaskCompleted`):

1. **Importación (`ImportPage`):**
   - **Panorama no estructurado (`UnstructuredImportView`):** Conjunto libre de fotografías.
   - **Panorama estructurado (`StructuredImportView` / `StructuredPanoramaSettings`):** Matrices de fotos en cuadrícula (serpentina o fila por fila, útil para gigapíxeles con cabezales robotizados).
   - **Panorama desde video (`VideoImportView` / `VideoImportViewModel`):**
     - `StartSelectingVideoFrames`: Selección automática o manual de fotogramas clave dentro de un rango temporal (`StartTime`, `EndTime`).
     - Soporte para **rectángulos de exclusión/interés** (`VideoRectangleOverlay`, `VideoRectanglesAtCurrentTime`) para ignorar objetos en movimiento o marcas de agua durante el cosido.
2. **Alineación (`StartAligning`):**
   - Detección de características multi-escala (`FeaturePyramid`, `FeatureFinder`).
   - Emparejamiento con radio de búsqueda (`FeatureMatcher`, `FeatureMatchingSearchRadius`).
   - Estimación de modelo de movimiento de cámara (`PreferredMotionModel` -> `ActualMotionModel`).
   - Optimización global mediante *Bundle Adjustment* (`Bundle`) para minimizar el error de reproyección.
3. **Proyección y Orientación (`StartProjecting` / `StartReprojecting`):**
   - Ajuste interactivo de orientación 3D mediante ángulos de Euler o cuaterniones (`ViewYaw`, `ViewPitch`, `ViewRoll`, `UpdateViewRotationFromQuaternion`).
   - Cálculo de límites esféricos (`PhiMin`, `PhiMax`, `ThetaMin`, `ThetaMax`).
   - Reproyección rápida sin repetir la alineación (`StartReprojecting`).
4. **Composición y Búsqueda de Costuras (`StartCompositing`):**
   - Cálculo de costuras óptimas mediante cortes en grafos (*Graph-Cut*): `SeamFinderGraphBuildBase`, `SeamFinderGraphBuildFaceted`.
   - Fusión (*blending*) y compensación de exposición/viñeteado.
5. **Recorte y Autocompletado (`CropPage` + `StartCompleting`):**
   - Cálculo automático del rectángulo máximo sin bordes negros (`AutomaticCropRect`, `ResetCropRect`).
   - **Image Completion (`ShowCompletion`, `StartCompleting`):** Relleno sintético (*inpainting* basado en parches) para completar las áreas faltantes en los bordes del panorama sin recortar la escena.
6. **Exportación (`ExportPage` -> `StartExporting`):**
   - Imagen única (`ImageExportViewModel`): escalado con vista previa de megapíxeles (`ExportScale`, `ExportWidth`, `ExportHeight`), múltiples formatos WIC.
   - Mosaico web / Pirámide de tiles (`TilesetExportViewModel`): exportación tipo Deep Zoom / HDView (`Templates\Plain\template.html`) con opción de archivo ZIP.
   - Archivo de proyecto `.spj` (`StitchProjectFile`): guarda referencias, orientación, proyección y recorte.

---

## 4. Proyecciones Cartográficas Implementadas

En `StitchEngine.DLL` se identificaron las clases plantilla `ProjectionAddressGenerator<vt::C*AddressGenerator>` y sus inversas `CInverse*AddressGenerator`:

| Proyección | Clase Interna (`vt::`) | Uso Principal |
| :--- | :--- | :--- |
| **Cilíndrica (Horizontal / Vertical)** | `CCylindricalAddressGenerator` | Panoramas de 360° horizontales o verticales. |
| **Esférica (Equirectangular)** | `CSphericalAddressGenerator` | Panoramas 360° × 180° completos (VR). |
| **Mercator** | `CMercatorAddressGenerator` | Panoramas amplios conservando ángulos locales. |
| **Estereográfica** | `CStereographicAddressGenerator` | Efecto "pequeño planeta" (*Little Planet*) y gran angular sin distorsión severa de curvas. |
| **Ojo de Pez (Fisheye)** | `CFisheyeAddressGenerator` | Proyección radial de gran cobertura angular. |
| **Ortográfica** | `COrthographicAddressGenerator` | Vista de globo / proyección paralela. |
| **Perspectiva / Transversa** | Implícita en `AddressGeneratorChain` | Panoramas planos, arquitectura (líneas rectas) y vistas rectilíneas. |

---

## 5. Propuesta: Cómo Hacer Uno Igual Pero Mejor (FOSS)

Para construir una alternativa libre que supere a Microsoft ICE 2.0.3 (abandonado en 2015–2021), debemos conservar sus mayores virtudes (simplicidad de 4 pasos, caché en disco para gigapíxeles, autocompletado y video-to-panorama) y corregir sus limitaciones históricas:

### Stack Tecnológico Recomendado (100% FOSS y Multiplataforma)
- **Motor de Cómputo (C++20 o Rust + C++):**
  - **Características y Emparejamiento:** OpenCV (`AKAZE`, `SIFT`, `ORB`, `SuperPoint`/`LightGlue` opcional vía ONNX Runtime) para superar la precisión de detección en escenas con poca textura o cambios de iluminación.
  - **Optimización Global:** **Ceres Solver** para *Bundle Adjustment* no lineal robusto (soporte de parámetros intrínsecos por lente, distorsión radial/tangencial y modelos híbridos).
  - **Costuras y Blending:** Graph-Cut multi-etiqueta + *Multi-band Blending* (pirámides laplacianas) o *Poisson Blending* en GPU.
  - **Aceleración GPU Moderna:** **Vulkan Compute** o **WebGPU (wgpu)** en lugar de Direct3D 11, logrando portabilidad total entre Windows, Linux y macOS.
  - **Decodificación de Imágenes y RAW:** **OpenImageIO + LibRaw + libheif + libjxl** (soporte nativo para RAW modernos, HEIC, AVIF, JPEG XL y pipeline de **16-bit / 32-bit float HDR** de principio a fin, algo que ICE limitaba a 8-bit en gran parte del flujo).
  - **Video a Panorama:** **FFmpeg (`libavcodec`/`libavformat`)** para soporte universal de H.264, H.265, ProRes, VP9 y AV1.
- **Autocompletado (Image Completion) de Nueva Generación:**
  - Mantener un algoritmo clásico rápido tipo *PatchMatch* en CPU/GPU como base ligera, y ofrecer opcionalmente un modelo de *inpainting* neuronal local (ej. **LaMa** vía ONNX Runtime) para resultados muy superiores en cielos, agua y estructuras arquitectónicas.
- **Interfaz Gráfica y CLI:**
  - **GUI:** **Tauri (Rust + Web/TypeScript)** o **Qt 6 / Slint** con visor WebGL2/WebGPU de mosaicos piramidales en tiempo real.
  - **CLI desacoplada:** Permitir ejecutar todo el pipeline por línea de comandos para automatización y procesamiento por lotes (*headless*), una carencia notable de ICE.
  - **Sin telemetría ni servicios muertos:** Eliminar cualquier dependencia de Photosynth o ApplicationInsights; exportar directamente a **WebXR / Pannellum / Photo Sphere Viewer** (estándares web abiertos en lugar de Silverlight `HDViewSL.xap`).
