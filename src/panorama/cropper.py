"""Utilidades de recorte automático y autocompletado de bordes vacíos."""

import cv2
import numpy as np


def find_max_valid_rectangle(mask: np.ndarray) -> tuple[int, int, int, int]:
    """Encuentra el rectángulo inscrito de mayor área donde mask > 0.

    Equivalente al cálculo de AutomaticCropRect en Microsoft ICE.
    Retorna (x, y, width, height).
    """
    if mask.ndim != 2:
        raise ValueError("La máscara debe ser una matriz 2D.")

    binary = (mask > 0).astype(np.uint8)
    rows, cols = binary.shape
    heights = np.zeros(cols, dtype=np.int32)

    best_area = 0
    best_rect = (0, 0, cols, rows)

    for r in range(rows):
        # Acumula altura consecutiva de píxeles válidos por columna.
        row_vals = binary[r]
        heights = np.where(row_vals == 1, heights + 1, 0)

        # Algoritmo de mayor rectángulo en histograma usando pila monotónica.
        stack: list[tuple[int, int]] = []
        for c in range(cols + 1):
            curr_h = int(heights[c]) if c < cols else 0
            start_col = c
            while stack and stack[-1][1] > curr_h:
                prev_col, prev_h = stack.pop()
                area = prev_h * (c - prev_col)
                if area > best_area and prev_h > 0 and (c - prev_col) > 0:
                    best_area = area
                    best_rect = (prev_col, r - prev_h + 1, c - prev_col, prev_h)
                start_col = prev_col
            stack.append((start_col, curr_h))

    return best_rect


def auto_crop(image: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """Recorta el panorama al mayor rectángulo sin bordes negros/vacíos."""
    x, y, w, h = find_max_valid_rectangle(valid_mask)
    return image[y : y + h, x : x + w]


def complete_missing_borders(
    image: np.ndarray, valid_mask: np.ndarray, radius: int = 5
) -> np.ndarray:
    """Rellena los bordes vacíos fuera de valid_mask usando inpainting Telea."""
    missing = cv2.bitwise_not(valid_mask)
    if np.count_nonzero(missing) == 0:
        return image
    return cv2.inpaint(image, missing, float(radius), cv2.INPAINT_TELEA)
