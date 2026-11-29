# Guía de Uso del CLI (`panorama`)

**Versión:** `0.1.1`

## Ejecución básica

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m panorama.cli "C:\Fotos\MiPanorama" -o mi_panorama.jpg
```

## Opciones principales

| Opción | Valores | Por defecto | Descripción |
| :--- | :--- | :---: | :--- |
| `-o`, `--output` | Ruta de imagen | `panorama_salida.jpg` | Archivo de salida (`.jpg`, `.png`, `.tif`, `.webp`). |
| `-p`, `--projection` | `spherical`, `cylindrical`, `perspective`, `mercator`, `stereographic`, `fisheye`, `transverse_mercator` | `spherical` | Proyección cartográfica equivalente a ICE. |
| `-d`, `--detector` | `sift`, `akaze`, `orb` | `sift` | `sift` es el más preciso para fotos con **zoom / teleobjetivo**. |
| `--crop` | `auto`, `complete`, `none` | `auto` | `auto` recorta bordes negros al rectángulo máximo; `complete` rellena bordes con *inpainting*; `none` deja el lienzo completo. |
| `--compose-megapix` | Número (`-1` = completo) | `-1` | Limita la resolución final en megapíxeles para pruebas rápidas. |
| `--pano-conf` | `0.0` – `1.0+` | `0.8` | Umbral de confianza; bájalo a `0.5` si el solapamiento entre fotos es reducido. |

## Recomendación para fotos con zoom (teleobjetivo)
- Usa `-d sift` (por defecto) para capturar detalles finos en escenas con poco campo visual.
- Para barridos horizontales amplios usa `-p cylindrical`; para matrices de varias filas y columnas usa `-p spherical` o `-p perspective`.
- Si quieres probar rápido antes de generar a resolución completa, añade `--compose-megapix 4`.
