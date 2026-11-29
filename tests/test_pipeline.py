"""Prueba automatizada del pipeline de cosido con escena sintética traslapada."""

from pathlib import Path
import tempfile
import cv2
import numpy as np

from panorama.engine import StitchConfig, collect_images, stitch_images


def _generate_textured_scene(width: int = 1600, height: int = 700) -> np.ndarray:
    """Genera una imagen rica en detalles y gradientes para simular textura real."""
    rng = np.random.default_rng(42)
    scene = np.zeros((height, width, 3), dtype=np.uint8)

    # Gradiente de fondo (simula cielo y horizonte).
    y_grad = np.linspace(40, 210, height, dtype=np.uint8)[:, None]
    x_grad = np.linspace(30, 180, width, dtype=np.uint8)[None, :]
    scene[:, :, 0] = y_grad
    scene[:, :, 1] = (x_grad // 2 + 50).astype(np.uint8)
    scene[:, :, 2] = 90

    # Figuras geométricas variadas para generar puntos clave SIFT/AKAZE robustos.
    for _ in range(180):
        cx = int(rng.integers(30, width - 30))
        cy = int(rng.integers(30, height - 30))
        rx = int(rng.integers(10, 45))
        ry = int(rng.integers(10, 45))
        color = tuple(int(c) for c in rng.integers(30, 250, size=3))
        if rng.random() > 0.5:
            cv2.rectangle(scene, (cx - rx, cy - ry), (cx + rx, cy + ry), color, -1)
            cv2.rectangle(scene, (cx - rx, cy - ry), (cx + rx, cy + ry), (255, 255, 255), 1)
        else:
            cv2.circle(scene, (cx, cy), rx, color, -1)
            cv2.circle(scene, (cx, cy), rx, (20, 20, 20), 2)

    return scene


def test_stitch_synthetic_zoom_sequence() -> None:
    scene = _generate_textured_scene()

    # Simula 3 tomas con teleobjetivo (FOV estrecho, 50% de solapamiento).
    slices = [
        scene[50:650, 0:700],
        scene[55:655, 420:1120],
        scene[48:648, 840:1540],
    ]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, tile in enumerate(slices):
            cv2.imwrite(str(tmp_dir / f"foto_{idx:02d}.png"), tile)

        paths = collect_images(tmp_dir)
        assert len(paths) == 3

        cfg = StitchConfig(projection="cylindrical", detector="sift", crop_mode="auto")
        res = stitch_images(paths, config=cfg)

        assert len(res.used_indices) == 3, f"Se esperaban 3 imágenes, usadas: {res.used_indices}"
        h, w = res.image.shape[:2]
        assert w > 1000 and h > 400, f"Dimensiones inesperadas: {w}x{h}"
        print(f"OK: panorama sintético ensamblado ({w}x{h} px, {len(res.used_indices)}/3 imágenes).")


if __name__ == "__main__":
    test_stitch_synthetic_zoom_sequence()
