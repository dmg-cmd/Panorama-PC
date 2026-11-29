# Proyecto Panorama (Alternativa Libre a Microsoft ICE)

**Versión:** `0.3.6`

Ensamblador de panoramas moderno, multiplataforma y de código abierto (FOSS) inspirado en **Microsoft Image Composite Editor (ICE) 2.0.3.0**, optimizado para fotografías tomadas con **zoom (teleobjetivo)** y mosaicos de alta resolución.

---

## Inicio Rápido

- **Ejecutables portables (Windows, Linux y macOS):** Descarga la última versión desde [GitHub Releases](https://github.com/dmg-cmd/Panorama-PC/releases).
- **Windows (desde código fuente):**
  - **Interfaz Gráfica (GUI):** Haz doble clic en [panorama_gui.bat](panorama_gui.bat) (arrastra fotos, ajusta proyección/exposición/fusión con vista previa en vivo y exporta).
  - **Modo Consola / Drag & Drop:** Haz doble clic en [panorama.bat](panorama.bat) o arrastra una carpeta de fotos encima.
- **Linux / macOS / Terminal:**

```bash
pip install .
panorama-gui
# o por línea de comandos:
panorama "ruta/a/tus/fotos" -o salida.jpg -p cylindrical -d sift --crop auto
```

Consulta la guía completa de parámetros y proyecciones en [docs/USO_CLI.md](docs/USO_CLI.md).

---

## Documentación del Proyecto

- [Guía de Uso del CLI](docs/USO_CLI.md): Comandos, proyecciones disponibles, detectores para fotos con zoom y opciones de recorte.
- [Hoja de Ruta y Pendientes](docs/PENDIENTES.md): Lista de mejoras planificadas y estado actual para continuar en nuevas sesiones.
- [Historial de Cambios](docs/HISTORIAL.md): Registro cronológico de modificaciones y versiones.

---

## Apoyo al Proyecto

- Apoyar en Ko-fi: https://ko-fi.com/dmg1552
