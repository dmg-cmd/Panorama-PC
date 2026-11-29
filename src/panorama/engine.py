"""Motor de cosido panorámico inspirado en StitchEngine.DLL de Microsoft ICE."""

from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from typing import Callable
import cv2
import numpy as np
from PIL import Image, ImageOps

from panorama.cropper import auto_crop, complete_missing_borders
from panorama.projections import create_warper

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass
class StitchConfig:
    """Parámetros configurables del pipeline de cosido."""

    projection: str = "spherical"
    detector: str = "sift"  # sift | akaze | orb
    match_conf: float = 0.30
    pano_conf: float = 0.55
    work_megapix: float = 1.2
    seam_megapix: float = 0.1
    compose_megapix: float = -1.0  # -1 usa resolución completa
    blend_strength: float = 8.0
    exposure_mode: str = "channels"  # channels | channels_blocks | gain | gain_blocks
    wave_correct: bool = True
    wave_mode: str = "horiz"  # horiz | vert | none
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    roll_deg: float = 0.0
    crop_mode: str = "auto"  # auto | complete | none
    auto_vertical_projection: bool = True
    jpeg_quality: int = 95


@dataclass
class AlignmentState:
    """Estado intermedio tras la alineación para re-proyectar sin repetir SIFT."""

    image_paths: tuple[Path, ...]
    detector: str
    match_conf: float
    pano_conf: float
    work_megapix: float
    wave_correct: bool
    wave_mode: str
    sel_full: list[np.ndarray]
    sel_work_scales: list[float]
    cameras: list[cv2.detail.CameraParams]
    warped_scale: float
    used_indices: list[int]
    total_images: int
    is_vertical: bool = False
    warnings: list[str] = field(default_factory=list)


@dataclass
class StitchResult:
    """Resultado del ensamblado panorámico."""

    image: np.ndarray
    valid_mask: np.ndarray
    used_indices: list[int]
    total_images: int
    projection: str
    warnings: list[str] = field(default_factory=list)
    alignment_state: AlignmentState | None = None


def _load_image_bgr(path: Path) -> np.ndarray:
    """Carga una imagen aplicando orientación EXIF y retorna BGR uint8."""
    with Image.open(path) as pil_img:
        transposed = ImageOps.exif_transpose(pil_img)
        rgb = transposed.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _create_feature_finder(name: str) -> cv2.Feature2D:
    """Instancia el detector de características seleccionado."""
    key = name.lower()
    if key == "sift":
        return cv2.SIFT_create()
    if key == "akaze":
        return cv2.AKAZE_create()
    if key == "orb":
        return cv2.ORB_create(nfeatures=2500)
    raise ValueError(f"Detector no soportado '{name}'. Usa: sift, akaze u orb.")


def _compute_scale(image_shape: tuple[int, ...], target_megapix: float) -> float:
    """Calcula factor de escala para alcanzar los megapíxeles objetivo."""
    if target_megapix < 0:
        return 1.0
    h, w = image_shape[:2]
    return min(1.0, float(np.sqrt(target_megapix * 1e6 / (w * h))))


def _resize_to_scale(img: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1.0) < 1e-4:
        return img
    return cv2.resize(
        img,
        dsize=None,
        fx=scale,
        fy=scale,
        interpolation=cv2.INTER_LINEAR_EXACT,
    )


_GENERATED_PANO_RE = re.compile(
    r"^panorama_(salida|\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})"
)


def is_generated_panorama_file(path: Path) -> bool:
    """Indica si un archivo corresponde a una salida previa generada por Panorama."""
    stem_low = path.stem.lower()
    return stem_low.endswith("-pano") or bool(_GENERATED_PANO_RE.match(stem_low))


def collect_images(input_dir: Path) -> list[Path]:
    """Recopila rutas de imágenes soportadas ordenadas alfabéticamente."""
    if not input_dir.is_dir():
        raise FileNotFoundError(f"No existe el directorio: {input_dir}")
    files = [
        p
        for p in sorted(input_dir.iterdir())
        if p.is_file()
        and p.suffix.lower() in SUPPORTED_EXTENSIONS
        and not is_generated_panorama_file(p)
    ]
    if len(files) < 2:
        raise ValueError(f"Se requieren al menos 2 imágenes en {input_dir}.")
    return files


def _build_rotation_matrix(
    yaw_deg: float, pitch_deg: float, roll_deg: float
) -> np.ndarray:
    """Construye una matriz de rotación 3x3 (float32) a partir de Yaw, Pitch y Roll en grados."""
    yaw = np.deg2rad(yaw_deg)
    pitch = np.deg2rad(pitch_deg)
    roll = np.deg2rad(roll_deg)

    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cr, sr = np.cos(roll), np.sin(roll)

    ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float32)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]], dtype=np.float32)
    rz = np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)
    return (rz @ rx @ ry).astype(np.float32)


def _alignment_matches(
    state: AlignmentState, image_paths: list[Path], cfg: StitchConfig
) -> bool:
    """Comprueba si un estado de alineación previo es reutilizable para la configuración actual."""
    return (
        state.image_paths == tuple(image_paths)
        and state.detector == cfg.detector
        and abs(state.match_conf - cfg.match_conf) < 1e-6
        and abs(state.pano_conf - cfg.pano_conf) < 1e-6
        and abs(state.work_megapix - cfg.work_megapix) < 1e-6
        and state.wave_correct == cfg.wave_correct
        and state.wave_mode == cfg.wave_mode
    )


def align_images(
    image_paths: list[Path],
    config: StitchConfig | None = None,
    progress_cb: Callable[[str, float], None] | None = None,
) -> AlignmentState:
    """Ejecuta carga, detección, emparejamiento, Bundle Adjustment y nivelación."""
    cfg = config or StitchConfig()
    warnings: list[str] = []

    def report(stage: str, pct: float) -> None:
        if progress_cb is not None:
            progress_cb(stage, pct)

    report("Cargando imágenes", 0.05)
    full_images = [_load_image_bgr(p) for p in image_paths]
    if len(full_images) < 2:
        raise ValueError("Se necesitan al menos 2 imágenes para ensamblar.")

    # 1. Detección de características en resolución de trabajo (WorkScale).
    report("Detectando características", 0.15)
    finder = _create_feature_finder(cfg.detector)
    work_scales = [_compute_scale(img.shape, cfg.work_megapix) for img in full_images]
    work_images = [
        _resize_to_scale(img, sc) for img, sc in zip(full_images, work_scales)
    ]
    features = [cv2.detail.computeImageFeatures2(finder, img) for img in work_images]

    # 2. Emparejamiento y selección del componente conexo principal.
    report("Emparejando imágenes", 0.30)
    matcher = cv2.detail_BestOf2NearestMatcher(False, cfg.match_conf)
    pairwise_matches = matcher.apply2(features)
    matcher.collectGarbage()

    indices = cv2.detail.leaveBiggestComponent(
        features, pairwise_matches, cfg.pano_conf
    ).flatten().tolist()

    if len(indices) < 2:
        raise RuntimeError(
            "No se encontraron suficientes coincidencias entre las fotos. "
            "Prueba con mayor solapamiento o menor umbral --pano-conf."
        )
    if len(indices) < len(full_images):
        warnings.append(
            f"Se descartaron {len(full_images) - len(indices)} imágenes sin suficiente solapamiento."
        )

    sel_full = [full_images[i] for i in indices]
    sel_work_scales = [work_scales[i] for i in indices]
    sel_features = [features[i] for i in indices]

    # Re-emparejar solo sobre el componente seleccionado para índices consistentes.
    sub_matches = matcher.apply2(sel_features)
    matcher.collectGarbage()

    # 3. Estimación de cámara y Bundle Adjustment global.
    report("Alineando y optimizando (Bundle Adjustment)", 0.45)
    estimator = cv2.detail_HomographyBasedEstimator()
    ok, cameras = estimator.apply(sel_features, sub_matches, None)
    if not ok:
        raise RuntimeError("Falló la estimación inicial de homografías.")

    for cam in cameras:
        cam.R = cam.R.astype(np.float32)

    adjuster = cv2.detail_BundleAdjusterRay()
    adjuster.setConfThresh(cfg.pano_conf)
    refine_mask = np.array([[1, 1, 1], [0, 1, 1], [0, 0, 0]], dtype=np.uint8)
    adjuster.setRefinementMask(refine_mask)
    ok, cameras = adjuster.apply(sel_features, sub_matches, cameras)
    if not ok:
        raise RuntimeError("Falló la optimización global (Bundle Adjustment).")

    focals = sorted(cam.focal for cam in cameras)
    warped_scale = float(focals[len(focals) // 2])
    if not np.isfinite(warped_scale) or warped_scale <= 0 or any(
        (not np.isfinite(cam.focal) or cam.focal <= 0 or not np.all(np.isfinite(cam.R)))
        for cam in cameras
    ):
        raise RuntimeError(
            "La alineación de cámaras produjo valores inválidos (NaN). "
            "Prueba desmarcando fotos muy diferentes o usando otro detector."
        )

    is_vertical = _detect_vertical_panorama(
        sel_full, sel_work_scales, cameras, warped_scale
    )

    if cfg.wave_correct and cfg.wave_mode != "none":
        wave_kind = (
            cv2.detail.WAVE_CORRECT_VERT
            if cfg.wave_mode == "vert"
            else cv2.detail.WAVE_CORRECT_HORIZ
        )
        rmats = [np.copy(cam.R) for cam in cameras]
        rmats = cv2.detail.waveCorrect(rmats, wave_kind)
        for cam, r_corr in zip(cameras, rmats):
            cam.R = r_corr

    return AlignmentState(
        image_paths=tuple(image_paths),
        detector=cfg.detector,
        match_conf=cfg.match_conf,
        pano_conf=cfg.pano_conf,
        work_megapix=cfg.work_megapix,
        wave_correct=cfg.wave_correct,
        wave_mode=cfg.wave_mode,
        sel_full=sel_full,
        sel_work_scales=sel_work_scales,
        cameras=cameras,
        warped_scale=warped_scale,
        used_indices=indices,
        total_images=len(full_images),
        is_vertical=is_vertical,
        warnings=warnings,
    )


def _detect_vertical_panorama(
    sel_full: list[np.ndarray],
    sel_work_scales: list[float],
    cameras: list[cv2.detail.CameraParams],
    warped_scale: float,
) -> bool:
    """Determina si las cámaras alineadas forman una panorámica predominantemente vertical."""
    try:
        probe_warper = create_warper("spherical", warped_scale)
        centers_x: list[float] = []
        centers_y: list[float] = []
        for img, cam, w_sc in zip(sel_full, cameras, sel_work_scales):
            k = cam.K().astype(np.float32)
            h, w = img.shape[:2]
            roi = probe_warper.warpRoi(
                (int(round(w * w_sc)), int(round(h * w_sc))), k, cam.R
            )
            centers_x.append(roi[0] + roi[2] * 0.5)
            centers_y.append(roi[1] + roi[3] * 0.5)
        span_x = max(centers_x) - min(centers_x)
        span_y = max(centers_y) - min(centers_y)
        return span_y > max(1.0, span_x) * 1.25
    except Exception:
        return False


def compose_panorama(
    state: AlignmentState,
    config: StitchConfig | None = None,
    progress_cb: Callable[[str, float], None] | None = None,
) -> StitchResult:
    """Proyecta, compensa exposición, calcula costuras y fusiona usando un AlignmentState."""
    cfg = config or StitchConfig()
    warnings = list(state.warnings)

    if (
        state.is_vertical
        and cfg.auto_vertical_projection
        and cfg.projection != "transverse_mercator"
    ):
        cfg = replace(cfg, projection="transverse_mercator")
        warnings.append(
            "Panorámica vertical detectada: proyección ajustada automáticamente a 'transverse_mercator'."
        )

    def report(stage: str, pct: float) -> None:
        if progress_cb is not None:
            progress_cb(stage, pct)

    sel_full = state.sel_full
    sel_work_scales = state.sel_work_scales
    cameras = state.cameras
    warped_scale = state.warped_scale

    has_manual_rot = (
        abs(cfg.yaw_deg) > 1e-4
        or abs(cfg.pitch_deg) > 1e-4
        or abs(cfg.roll_deg) > 1e-4
    )
    if has_manual_rot:
        r_user = _build_rotation_matrix(cfg.yaw_deg, cfg.pitch_deg, cfg.roll_deg)
        eff_rmats = [(r_user @ cam.R).astype(np.float32) for cam in cameras]
    else:
        eff_rmats = [cam.R for cam in cameras]

    # 4. Proyección en escala de costuras (SeamScale) + Compensación + Graph-Cut.
    report("Calculando costuras óptimas (Graph-Cut)", 0.65)
    seam_scales = [_compute_scale(img.shape, cfg.seam_megapix) for img in sel_full]
    seam_work_aspect = [s / w for s, w in zip(seam_scales, sel_work_scales)]
    seam_images = [
        _resize_to_scale(img, sc) for img, sc in zip(sel_full, seam_scales)
    ]

    seam_warper = create_warper(
        cfg.projection, warped_scale * seam_work_aspect[0]
    )
    seam_corners: list[tuple[int, int]] = []
    seam_masks: list[np.ndarray] = []
    seam_warped: list[np.ndarray] = []
    total_seam_pixels = 0

    for img, cam, r_eff, s_sc, w_sc in zip(
        seam_images, cameras, eff_rmats, seam_scales, sel_work_scales
    ):
        k = cam.K().astype(np.float32)
        ratio = s_sc / w_sc
        k[0, 0] *= ratio
        k[0, 2] *= ratio
        k[1, 1] *= ratio
        k[1, 2] *= ratio

        roi = seam_warper.warpRoi((img.shape[1], img.shape[0]), k, r_eff)
        if roi[2] <= 0 or roi[3] <= 0 or roi[2] * roi[3] > 4_000_000:
            raise RuntimeError(
                f"La proyección '{cfg.projection}' diverge para la orientación de estas fotos "
                f"(lienzo de costuras {roi[2]}x{roi[3]} px). Prueba con 'spherical' o 'stereographic'."
            )
        total_seam_pixels += int(roi[2] * roi[3])

        mask = np.full(img.shape[:2], 255, dtype=np.uint8)
        corner, warped_img = seam_warper.warp(
            img, k, r_eff, cv2.INTER_LINEAR, cv2.BORDER_REFLECT
        )
        _, warped_mask = seam_warper.warp(
            mask, k, r_eff, cv2.INTER_NEAREST, cv2.BORDER_CONSTANT
        )
        seam_corners.append(corner)
        seam_warped.append(warped_img)
        seam_masks.append(warped_mask)

    report("Compensando exposición entre tomas", 0.70)
    exposure_map = {
        "channels": cv2.detail.ExposureCompensator_CHANNELS,
        "channels_blocks": cv2.detail.ExposureCompensator_CHANNELS_BLOCKS,
        "gain": cv2.detail.ExposureCompensator_GAIN,
        "gain_blocks": cv2.detail.ExposureCompensator_GAIN_BLOCKS,
    }
    comp_type = exposure_map.get(
        cfg.exposure_mode, cv2.detail.ExposureCompensator_CHANNELS
    )
    compensator = cv2.detail.ExposureCompensator_createDefault(comp_type)
    compensator.feed(corners=seam_corners, images=seam_warped, masks=seam_masks)

    report("Buscando costuras óptimas", 0.75)
    seam_warped_f = [img.astype(np.float32) for img in seam_warped]
    if total_seam_pixels > 1_200_000:
        seam_finder = cv2.detail_DpSeamFinder("COLOR_GRAD")
    else:
        seam_finder = cv2.detail_GraphCutSeamFinder("COST_COLOR")
    seam_masks = seam_finder.find(seam_warped_f, seam_corners, seam_masks)

    # 5. Proyección final y fusión multi-banda (MultiBandBlender).
    report("Proyectando y fusionando panorama final", 0.80)
    compose_scales = [
        _compute_scale(img.shape, cfg.compose_megapix) for img in sel_full
    ]

    def _compute_compose_rois(scales: list[float]):
        warper = create_warper(
            cfg.projection, warped_scale * (scales[0] / sel_work_scales[0])
        )
        corners: list[tuple[int, int]] = []
        sizes: list[tuple[int, int]] = []
        for img, cam, r_eff, comp_sc, work_sc in zip(
            sel_full, cameras, eff_rmats, scales, sel_work_scales
        ):
            k = cam.K().astype(np.float32)
            ratio = comp_sc / work_sc
            k[0, 0] *= ratio
            k[0, 2] *= ratio
            k[1, 1] *= ratio
            k[1, 2] *= ratio

            h, w = img.shape[:2]
            roi = warper.warpRoi(
                (int(round(w * comp_sc)), int(round(h * comp_sc))), k, r_eff
            )
            corners.append((roi[0], roi[1]))
            sizes.append((roi[2], roi[3]))
        return warper, corners, sizes

    compose_warper, compose_corners, compose_sizes = _compute_compose_rois(
        compose_scales
    )

    # OpenCV cv2.remap falla con AssertionError si alguna dimensión alcanza SHRT_MAX (32767).
    max_tile_dim = max(max(w, h) for w, h in compose_sizes)
    if max_tile_dim >= 32700:
        safe_factor = 32000.0 / float(max_tile_dim)
        compose_scales = [sc * safe_factor for sc in compose_scales]
        compose_warper, compose_corners, compose_sizes = _compute_compose_rois(
            compose_scales
        )
        warnings.append(
            f"Resolución final ajustada al {int(safe_factor * 100)}% para respetar el límite de OpenCV (32767 px)."
        )

    dst_roi = cv2.detail.resultRoi(corners=compose_corners, sizes=compose_sizes)
    if dst_roi[2] <= 0 or dst_roi[3] <= 0:
        raise RuntimeError(
            f"El lienzo resultante de la proyección '{cfg.projection}' es inválido ({dst_roi[2]}x{dst_roi[3]} px). "
            "Prueba con otra proyección o ajusta la orientación."
        )
    area = float(dst_roi[2]) * float(dst_roi[3])
    blend_width = float(np.sqrt(max(0.0, area))) * float(cfg.blend_strength) / 100.0
    if not np.isfinite(blend_width) or blend_width < 1.0:
        blender = cv2.detail.Blender_createDefault(cv2.detail.Blender_NO)
    else:
        blender = cv2.detail_MultiBandBlender()
        num_bands = int(np.ceil(np.log2(blend_width)) - 1.0)
        blender.setNumBands(max(1, min(num_bands, 10)))
    blender.prepare(dst_roi)

    for idx, (img, cam, r_eff, comp_sc, work_sc) in enumerate(
        zip(sel_full, cameras, eff_rmats, compose_scales, sel_work_scales)
    ):
        comp_img = _resize_to_scale(img, comp_sc)
        k = cam.K().astype(np.float32)
        ratio = comp_sc / work_sc
        k[0, 0] *= ratio
        k[0, 2] *= ratio
        k[1, 1] *= ratio
        k[1, 2] *= ratio

        mask = np.full(comp_img.shape[:2], 255, dtype=np.uint8)
        corner, warped_img = compose_warper.warp(
            comp_img, k, r_eff, cv2.INTER_LINEAR, cv2.BORDER_REFLECT
        )
        _, warped_mask = compose_warper.warp(
            mask, k, r_eff, cv2.INTER_NEAREST, cv2.BORDER_CONSTANT
        )

        compensator.apply(idx, corner, warped_img, warped_mask)

        dilated_seam = cv2.dilate(seam_masks[idx], None)
        resized_seam = cv2.resize(
            dilated_seam,
            (warped_mask.shape[1], warped_mask.shape[0]),
            interpolation=cv2.INTER_LINEAR_EXACT,
        )
        blend_mask = cv2.bitwise_and(resized_seam, warped_mask)

        blender.feed(warped_img.astype(np.int16), blend_mask, corner)

    result_img, result_mask = blender.blend(None, None)
    result_img = np.clip(result_img, 0, 255).astype(np.uint8)

    # 6. Recorte o autocompletado de bordes.
    report("Aplicando post-proceso de bordes", 0.95)
    if cfg.crop_mode == "auto":
        result_img = auto_crop(result_img, result_mask)
        result_mask = np.full(result_img.shape[:2], 255, dtype=np.uint8)
    elif cfg.crop_mode == "complete":
        result_img = complete_missing_borders(result_img, result_mask)
        result_mask = np.full(result_img.shape[:2], 255, dtype=np.uint8)

    report("Finalizado", 1.0)
    return StitchResult(
        image=result_img,
        valid_mask=result_mask,
        used_indices=list(state.used_indices),
        total_images=state.total_images,
        projection=cfg.projection,
        warnings=warnings,
        alignment_state=state,
    )


def stitch_images(
    image_paths: list[Path],
    config: StitchConfig | None = None,
    progress_cb: Callable[[str, float], None] | None = None,
    alignment_state: AlignmentState | None = None,
) -> StitchResult:
    """Ejecuta el pipeline completo o reutiliza una alineación previa si es compatible."""
    cfg = config or StitchConfig()
    if alignment_state is not None and _alignment_matches(
        alignment_state, image_paths, cfg
    ):
        state = alignment_state
    else:
        state = align_images(image_paths, cfg, progress_cb=progress_cb)
    return compose_panorama(state, cfg, progress_cb=progress_cb)
