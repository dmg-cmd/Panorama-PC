"""Interfaz de línea de comandos (CLI) para ensamblar panoramas."""

import argparse
from pathlib import Path
import sys
import cv2

from panorama import __version__
from panorama.engine import StitchConfig, collect_images, stitch_images
from panorama.projections import PROJECTIONS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="panorama",
        description="Ensamblador de panoramas FOSS inspirado en Microsoft ICE.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "input_dir",
        type=Path,
        help="Carpeta que contiene las fotos a ensamblar.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("panorama_salida.jpg"),
        help="Ruta del archivo de salida (por defecto: panorama_salida.jpg).",
    )
    parser.add_argument(
        "-p",
        "--projection",
        choices=sorted(PROJECTIONS),
        default="spherical",
        help="Proyección cartográfica (por defecto: spherical).",
    )
    parser.add_argument(
        "-d",
        "--detector",
        choices=["sift", "akaze", "orb"],
        default="sift",
        help="Detector de características (sift recomendado para fotos con zoom).",
    )
    parser.add_argument(
        "--crop",
        choices=["auto", "complete", "none"],
        default="auto",
        help="Manejo de bordes negros: auto (recortar), complete (rellenar) o none.",
    )
    parser.add_argument(
        "--compose-megapix",
        type=float,
        default=-1.0,
        help="Resolución máxima de salida en megapíxeles (-1 = resolución completa).",
    )
    parser.add_argument(
        "--pano-conf",
        type=float,
        default=0.8,
        help="Umbral de confianza para aceptar imágenes (por defecto: 0.8).",
    )
    parser.add_argument(
        "--exposure",
        choices=["channels", "channels_blocks", "gain", "gain_blocks"],
        default="channels",
        help="Compensación de exposición/color entre tomas (por defecto: channels).",
    )
    parser.add_argument(
        "--blend-strength",
        type=float,
        default=8.0,
        help="Intensidad de fusión multi-banda para suavizar transiciones (por defecto: 8.0).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        image_paths = collect_images(args.input_dir)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Encontradas {len(image_paths)} imágenes en {args.input_dir}")
    cfg = StitchConfig(
        projection=args.projection,
        detector=args.detector,
        crop_mode=args.crop,
        compose_megapix=args.compose_megapix,
        pano_conf=args.pano_conf,
        exposure_mode=args.exposure,
        blend_strength=args.blend_strength,
    )

    def on_progress(stage: str, pct: float) -> None:
        print(f"[{int(pct * 100):3d}%] {stage}...")

    try:
        result = stitch_images(image_paths, config=cfg, progress_cb=on_progress)
    except Exception as exc:
        print(f"Error durante el cosido: {exc}", file=sys.stderr)
        return 2

    for warn in result.warnings:
        print(f"Aviso: {warn}", file=sys.stderr)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    ext = args.output.suffix.lower()
    params = (
        [cv2.IMWRITE_JPEG_QUALITY, cfg.jpeg_quality]
        if ext in {".jpg", ".jpeg"}
        else []
    )
    if not cv2.imwrite(str(args.output), result.image, params):
        print(f"Error: no se pudo guardar en {args.output}", file=sys.stderr)
        return 3

    h, w = result.image.shape[:2]
    print(
        f"Listo: {args.output} ({w}x{h} px, {len(result.used_indices)}/{result.total_images} imágenes usadas, proyección={result.projection})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
