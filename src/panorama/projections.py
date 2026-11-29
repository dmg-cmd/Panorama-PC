"""Catálogo de proyecciones cartográficas equivalentes a Microsoft ICE."""

from dataclasses import dataclass
import cv2


@dataclass(frozen=True)
class ProjectionSpec:
    """Describe una proyección soportada por el motor de warpeo."""

    key: str
    opencv_name: str
    description: str


PROJECTIONS: dict[str, ProjectionSpec] = {
    "spherical": ProjectionSpec(
        key="spherical",
        opencv_name="spherical",
        description="Esférica (equirectangular): ideal para panoramas amplios y 360°.",
    ),
    "cylindrical": ProjectionSpec(
        key="cylindrical",
        opencv_name="cylindrical",
        description="Cilíndrica: recomendada para barridos horizontales largos.",
    ),
    "perspective": ProjectionSpec(
        key="perspective",
        opencv_name="plane",
        description="Perspectiva (plana): conserva líneas rectas en arquitectura.",
    ),
    "mercator": ProjectionSpec(
        key="mercator",
        opencv_name="mercator",
        description="Mercator: preserva ángulos locales en panoramas anchos.",
    ),
    "stereographic": ProjectionSpec(
        key="stereographic",
        opencv_name="stereographic",
        description="Estereográfica: gran angular natural y efecto planeta.",
    ),
    "fisheye": ProjectionSpec(
        key="fisheye",
        opencv_name="fisheye",
        description="Ojo de pez: proyección radial de alta cobertura.",
    ),
    "transverse_mercator": ProjectionSpec(
        key="transverse_mercator",
        opencv_name="transverseMercator",
        description="Mercator transversa: ideal para panoramas verticales.",
    ),
}


def create_warper(projection_key: str, scale: float) -> cv2.PyRotationWarper:
    """Crea un warper de OpenCV para la proyección y escala focal indicadas."""
    spec = PROJECTIONS.get(projection_key)
    if spec is None:
        valid = ", ".join(sorted(PROJECTIONS))
        raise ValueError(f"Proyección no soportada '{projection_key}'. Opciones: {valid}")
    return cv2.PyRotationWarper(spec.opencv_name, float(scale))
