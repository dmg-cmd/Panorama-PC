"""Interfaz gráfica FOSS inspirada en Microsoft ICE (PySide6)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
import shutil
import sys
import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from panorama import __version__
from panorama.engine import (
    SUPPORTED_EXTENSIONS,
    AlignmentState,
    StitchConfig,
    StitchResult,
    is_generated_panorama_file,
    stitch_images,
)
from panorama.projections import PROJECTIONS


class ThumbnailWorker(QThread):
    """Genera miniaturas en segundo plano para no bloquear la UI al abrir carpetas."""

    thumb_ready = Signal(str, QImage)

    def __init__(self, paths: list[Path]) -> None:
        super().__init__()
        self._paths = paths

    def run(self) -> None:
        for p in self._paths:
            if self.isInterruptionRequested():
                return
            try:
                with Image.open(p) as img:
                    img.draft("RGB", (320, 320))
                    img = ImageOps.exif_transpose(img)
                    img.thumbnail((320, 320))
                    rgb = img.convert("RGB")
                    data = rgb.tobytes("raw", "RGB")
                    qimg = QImage(
                        data,
                        rgb.width,
                        rgb.height,
                        rgb.width * 3,
                        QImage.Format.Format_RGB888,
                    ).copy()
                if not self.isInterruptionRequested():
                    self.thumb_ready.emit(str(p), qimg)
            except Exception:
                continue


class StitchWorker(QThread):
    """Ejecuta el pipeline de cosido en segundo plano para no bloquear la UI."""

    progress = Signal(str, int)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        image_paths: list[Path],
        config: StitchConfig,
        alignment_state: AlignmentState | None = None,
    ) -> None:
        super().__init__()
        self._paths = image_paths
        self._config = config
        self._alignment_state = alignment_state

    def run(self) -> None:
        try:
            res = stitch_images(
                self._paths,
                config=self._config,
                progress_cb=lambda msg, pct: self.progress.emit(msg, int(pct * 100)),
                alignment_state=self._alignment_state,
            )
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class PanoramaViewer(QGraphicsView):
    """Visor interactivo con zoom por rueda, paneo y recorte manual."""

    crop_rect_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item = QGraphicsPixmapItem()
        self._scene.addItem(self._pixmap_item)

        self._crop_rect_item = QGraphicsRectItem()
        pen = QPen(QColor("#00d4ff"), 2, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self._crop_rect_item.setPen(pen)
        self._crop_rect_item.setBrush(QBrush(QColor(0, 212, 255, 35)))
        self._crop_rect_item.setZValue(10)
        self._crop_rect_item.hide()
        self._scene.addItem(self._crop_rect_item)

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#181a1f"))
        self._has_image = False
        self._crop_mode = False
        self._drawing_crop = False
        self._crop_origin = QPointF()
        self._crop_norm: tuple[float, float, float, float] | None = None

    def set_crop_mode(self, enabled: bool) -> None:
        self._crop_mode = enabled
        self._drawing_crop = False
        if enabled:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            self.viewport().unsetCursor()

    def clear_crop_rect(self) -> None:
        self._crop_norm = None
        self._crop_rect_item.hide()
        self.crop_rect_changed.emit(None)

    def _sync_crop_item_from_norm(self) -> None:
        if not self._has_image or self._crop_norm is None:
            self._crop_rect_item.hide()
            return
        rect = self._pixmap_item.boundingRect()
        x0, y0, x1, y1 = self._crop_norm
        self._crop_rect_item.setRect(
            QRectF(
                x0 * rect.width(),
                y0 * rect.height(),
                (x1 - x0) * rect.width(),
                (y1 - y0) * rect.height(),
            )
        )
        self._crop_rect_item.show()

    def set_bgr_image(self, image_bgr: np.ndarray) -> None:
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(
            rgb.data, w, h, ch * w, QImage.Format.Format_RGB888
        ).copy()
        self._pixmap_item.setPixmap(QPixmap.fromImage(qimg))
        self._scene.setSceneRect(0, 0, w, h)
        self._has_image = True
        self._sync_crop_item_from_norm()
        self.fit_to_window()

    def fit_to_window(self) -> None:
        if self._has_image:
            self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def _clamp_to_image(self, pt: QPointF) -> QPointF:
        rect = self._pixmap_item.boundingRect()
        x = max(0.0, min(pt.x(), rect.width()))
        y = max(0.0, min(pt.y(), rect.height()))
        return QPointF(x, y)

    def mousePressEvent(self, event) -> None:
        if (
            self._crop_mode
            and self._has_image
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._drawing_crop = True
            self._crop_origin = self._clamp_to_image(self.mapToScene(event.pos()))
            self._crop_rect_item.setRect(QRectF(self._crop_origin, self._crop_origin))
            self._crop_rect_item.show()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._crop_mode and self._drawing_crop:
            cur = self._clamp_to_image(self.mapToScene(event.pos()))
            self._crop_rect_item.setRect(QRectF(self._crop_origin, cur).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if (
            self._crop_mode
            and self._drawing_crop
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._drawing_crop = False
            cur = self._clamp_to_image(self.mapToScene(event.pos()))
            sel = QRectF(self._crop_origin, cur).normalized()
            img_rect = self._pixmap_item.boundingRect()
            if sel.width() >= 8.0 and sel.height() >= 8.0 and img_rect.width() > 0 and img_rect.height() > 0:
                self._crop_norm = (
                    sel.left() / img_rect.width(),
                    sel.top() / img_rect.height(),
                    sel.right() / img_rect.width(),
                    sel.bottom() / img_rect.height(),
                )
                self._crop_rect_item.setRect(sel)
                self._crop_rect_item.show()
                self.crop_rect_changed.emit(self._crop_norm)
            else:
                self._sync_crop_item_from_norm()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if not self._has_image:
            return
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        self.scale(factor, factor)


class MainWindow(QMainWindow):
    """Ventana principal de Panorama."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"Panorama v{__version__} — Ensamblador FOSS")
        self.resize(1280, 780)
        self.setAcceptDrops(True)

        self._image_paths: list[Path] = []
        self._current_folder: Path | None = None
        self._last_result: StitchResult | None = None
        self._last_is_preview: bool = False
        self._last_stitch_paths: list[Path] = []
        self._last_stitch_cfg: StitchConfig | None = None
        self._alignment_state: AlignmentState | None = None
        self._user_locked_projection: bool = False
        self._manual_crop_norm: tuple[float, float, float, float] | None = None
        self._pending_export_path: Path | None = None
        self._worker: StitchWorker | None = None
        self._thumb_worker: ThumbnailWorker | None = None
        self._settings = QSettings("Panorama", "Panorama")
        self._theme_mode: str = str(self._settings.value("theme_mode", "system"))
        if self._theme_mode not in {"system", "light", "dark"}:
            self._theme_mode = "system"

        self._recompose_timer = QTimer(self)
        self._recompose_timer.setSingleShot(True)
        self._recompose_timer.setInterval(350)
        self._recompose_timer.timeout.connect(self._on_recompose_timeout)

        self._build_ui()
        self.apply_theme(self._theme_mode, persist=False)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root_layout.addWidget(splitter)

        # Panel izquierdo: Flujo de 4 pasos estilo ICE.
        left_panel = QWidget()
        left_panel.setMinimumWidth(330)
        left_panel.setMaximumWidth(420)
        left_layout = QVBoxLayout(left_panel)

        # Paso 1: Importar.
        grp_import = QGroupBox("1. Seleccionar Carpeta / Fotos")
        imp_layout = QVBoxLayout(grp_import)
        btn_row = QHBoxLayout()
        self.btn_add_dir = QPushButton("Abrir Carpeta...")
        self.btn_add_files = QPushButton("Agregar Fotos...")
        self.btn_clear = QPushButton("Limpiar")
        self.btn_add_dir.clicked.connect(self._on_add_folder)
        self.btn_add_files.clicked.connect(self._on_add_files)
        self.btn_clear.clicked.connect(self._on_clear_files)
        btn_row.addWidget(self.btn_add_dir)
        btn_row.addWidget(self.btn_add_files)
        btn_row.addWidget(self.btn_clear)
        imp_layout.addLayout(btn_row)

        self.lbl_count = QLabel("Arrastra fotos o abre una carpeta para ver las miniaturas")
        self.lbl_count.setWordWrap(True)
        self.lbl_count.setStyleSheet("color: #9aa0a6; font-size: 11px;")
        imp_layout.addWidget(self.lbl_count)
        left_layout.addWidget(grp_import)

        # Paso 2 y 3: Proyección, Ajuste de Cielo/Fusión y Bordes.
        grp_stitch = QGroupBox("2. Proyección, Exposición y Recorte")
        form = QFormLayout(grp_stitch)

        self.cmb_projection = QComboBox()
        for key, spec in PROJECTIONS.items():
            self.cmb_projection.addItem(f"{key}", key)
            self.cmb_projection.setItemData(
                self.cmb_projection.count() - 1,
                spec.description,
                Qt.ItemDataRole.ToolTipRole,
            )
        self.cmb_projection.setCurrentText("cylindrical")
        form.addRow("Proyección:", self.cmb_projection)

        self.cmb_detector = QComboBox()
        self.cmb_detector.addItems(["sift", "akaze", "orb"])
        self.cmb_detector.setToolTip("SIFT recomendado para fotos tomadas con zoom.")
        form.addRow("Detector:", self.cmb_detector)

        self.cmb_exposure = QComboBox()
        self.cmb_exposure.addItems(["channels", "channels_blocks", "gain", "gain_blocks"])
        self.cmb_exposure.setToolTip("channels / channels_blocks suavizan diferencias de cielo.")
        form.addRow("Exposición:", self.cmb_exposure)

        blend_row = QHBoxLayout()
        self.sld_blend = QSlider(Qt.Orientation.Horizontal)
        self.sld_blend.setRange(1, 20)
        self.sld_blend.setValue(10)
        self.lbl_blend_val = QLabel("10")
        self.sld_blend.valueChanged.connect(
            lambda v: self.lbl_blend_val.setText(str(v))
        )
        blend_row.addWidget(self.sld_blend)
        blend_row.addWidget(self.lbl_blend_val)
        form.addRow("Fusión (bandas):", blend_row)

        self.cmb_crop = QComboBox()
        self.cmb_crop.addItems(["auto", "complete", "none"])
        form.addRow("Bordes negros:", self.cmb_crop)

        self.cmb_wave = QComboBox()
        self.cmb_wave.addItem("Horizontal", "horiz")
        self.cmb_wave.addItem("Vertical", "vert")
        self.cmb_wave.addItem("Sin corrección", "none")
        self.cmb_wave.setToolTip("Elige Vertical para panorámicas tomadas de abajo hacia arriba.")
        form.addRow("Nivelación:", self.cmb_wave)

        self.spn_conf = QDoubleSpinBox()
        self.spn_conf.setRange(0.20, 1.00)
        self.spn_conf.setSingleStep(0.05)
        self.spn_conf.setValue(0.55)
        self.spn_conf.setToolTip("Bájalo (ej. 0.35) si quedan fotos sin unir por tener mucho cielo o poco solapamiento.")
        form.addRow("Confianza unión:", self.spn_conf)

        # Orientación manual (Yaw / Pitch / Roll) sin repetir alineación.
        orient_row = QHBoxLayout()
        self.spn_yaw = QDoubleSpinBox()
        self.spn_yaw.setRange(-180.0, 180.0)
        self.spn_yaw.setSingleStep(2.0)
        self.spn_yaw.setSuffix("°")
        self.spn_yaw.setToolTip("Rotación horizontal (Yaw)")

        self.spn_pitch = QDoubleSpinBox()
        self.spn_pitch.setRange(-60.0, 60.0)
        self.spn_pitch.setSingleStep(1.0)
        self.spn_pitch.setSuffix("°")
        self.spn_pitch.setToolTip("Inclinación vertical (Pitch)")

        self.spn_roll = QDoubleSpinBox()
        self.spn_roll.setRange(-45.0, 45.0)
        self.spn_roll.setSingleStep(0.5)
        self.spn_roll.setSuffix("°")
        self.spn_roll.setToolTip("Nivelación / giro en plano (Roll)")

        self.btn_reset_orient = QPushButton("0°")
        self.btn_reset_orient.setMaximumWidth(34)
        self.btn_reset_orient.setToolTip("Restablecer Yaw, Pitch y Roll a 0°")
        self.btn_reset_orient.clicked.connect(self._reset_orientation)

        orient_row.addWidget(self.spn_yaw)
        orient_row.addWidget(self.spn_pitch)
        orient_row.addWidget(self.spn_roll)
        orient_row.addWidget(self.btn_reset_orient)
        form.addRow("Yaw/Pitch/Roll:", orient_row)

        # Previsualización rápida al cambiar parámetros sin repetir SIFT.
        self.cmb_projection.currentIndexChanged.connect(self._on_projection_changed)
        self.cmb_exposure.currentIndexChanged.connect(self._schedule_fast_recompose)
        self.sld_blend.valueChanged.connect(self._schedule_fast_recompose)
        self.cmb_crop.currentIndexChanged.connect(self._schedule_fast_recompose)
        self.spn_yaw.valueChanged.connect(self._schedule_fast_recompose)
        self.spn_pitch.valueChanged.connect(self._schedule_fast_recompose)
        self.spn_roll.valueChanged.connect(self._schedule_fast_recompose)

        left_layout.addWidget(grp_stitch)

        # Acciones de ejecución.
        grp_run = QGroupBox("3. Ensamblar y Vista Previa")
        run_layout = QVBoxLayout(grp_run)
        self.btn_preview = QPushButton("Vista Previa Rápida (2.5 MP)")
        self.btn_preview.setStyleSheet(
            "QPushButton { background-color: #2d6cdf; color: white; font-weight: bold; "
            "padding: 8px; border-radius: 6px; } "
            "QPushButton:hover { background-color: #3b7bf0; } "
            "QPushButton:disabled { background-color: #6c757d; color: #d0d4d9; }"
        )
        self.btn_full = QPushButton("Ensamblar Resolución Completa")
        self.btn_full.setStyleSheet("QPushButton { padding: 7px; border-radius: 6px; }")
        self.btn_preview.clicked.connect(lambda: self._start_stitch(preview=True))
        self.btn_full.clicked.connect(lambda: self._start_stitch(preview=False))
        run_layout.addWidget(self.btn_preview)
        run_layout.addWidget(self.btn_full)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.lbl_status = QLabel("Listo.")
        self.lbl_status.setWordWrap(True)
        run_layout.addWidget(self.progress_bar)
        run_layout.addWidget(self.lbl_status)
        left_layout.addWidget(grp_run)

        # Paso 4: Exportar.
        grp_export = QGroupBox("4. Exportar")
        exp_layout = QFormLayout(grp_export)
        self.spn_quality = QSpinBox()
        self.spn_quality.setRange(50, 100)
        self.spn_quality.setValue(95)
        exp_layout.addRow("Calidad JPEG:", self.spn_quality)

        self.chk_move_used = QCheckBox("Mover fotos usadas a 'Fotos Usadas'")
        self.chk_move_used.setChecked(True)
        self.chk_move_used.setToolTip(
            "Al guardar el panorama, mueve las fotos utilizadas a la subcarpeta 'Fotos Usadas'."
        )
        exp_layout.addRow(self.chk_move_used)

        self.btn_export = QPushButton("Guardar Panorama...")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._on_export)
        exp_layout.addRow(self.btn_export)
        left_layout.addWidget(grp_export)

        left_layout.addStretch(1)

        # Panel derecho: Galería de selección (inicial) + Visor de panorama.
        self.right_stack = QStackedWidget()

        # Página 0: Galería grande de miniaturas para seleccionar fotos.
        page_gallery = QWidget()
        gal_layout = QVBoxLayout(page_gallery)
        gal_bar = QHBoxLayout()
        self.btn_up_folder = QPushButton("↑ Subir")
        self.btn_up_folder.setEnabled(False)
        self.btn_up_folder.setToolTip("Volver a la carpeta superior")
        self.btn_up_folder.clicked.connect(self._on_up_folder)

        self.lbl_gallery_title = QLabel("Abre una carpeta o arrastra fotos aquí para seleccionarlas")
        self.lbl_gallery_title.setStyleSheet("font-weight: bold;")
        self.btn_check_all = QPushButton("Marcar todas")
        self.btn_uncheck_all = QPushButton("Desmarcar todas")
        self.btn_check_all.clicked.connect(lambda: self._set_all_checked(True))
        self.btn_uncheck_all.clicked.connect(lambda: self._set_all_checked(False))
        self.btn_gallery_stitch = QPushButton("Realizar Panorámica")
        self.btn_gallery_stitch.setStyleSheet(
            "QPushButton { background-color: #2d6cdf; color: white; font-weight: bold; "
            "padding: 6px 12px; border-radius: 6px; } "
            "QPushButton:hover { background-color: #3b7bf0; } "
            "QPushButton:disabled { background-color: #6c757d; color: #d0d4d9; }"
        )
        self.btn_gallery_stitch.clicked.connect(lambda: self._start_stitch(preview=True))

        self.sld_thumb_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_thumb_zoom.setRange(80, 320)
        self.sld_thumb_zoom.setSingleStep(10)
        self.sld_thumb_zoom.setValue(160)
        self.sld_thumb_zoom.setMaximumWidth(120)
        self.sld_thumb_zoom.setToolTip("Ajustar tamaño de las miniaturas")
        self.lbl_thumb_zoom = QLabel("160 px")
        self.sld_thumb_zoom.valueChanged.connect(self._on_thumb_zoom_changed)

        gal_bar.addWidget(self.btn_up_folder)
        gal_bar.addWidget(self.lbl_gallery_title)
        gal_bar.addStretch(1)
        gal_bar.addWidget(QLabel("Zoom:"))
        gal_bar.addWidget(self.sld_thumb_zoom)
        gal_bar.addWidget(self.lbl_thumb_zoom)
        gal_bar.addWidget(self.btn_check_all)
        gal_bar.addWidget(self.btn_uncheck_all)
        gal_bar.addWidget(self.btn_gallery_stitch)
        gal_layout.addLayout(gal_bar)

        self.list_files = QListWidget()
        self.list_files.setViewMode(QListWidget.ViewMode.IconMode)
        self.list_files.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list_files.setMovement(QListWidget.Movement.Static)
        self.list_files.setIconSize(QSize(160, 160))
        self.list_files.setGridSize(QSize(190, 210))
        self.list_files.setSpacing(10)
        self.list_files.setWordWrap(True)
        self.list_files.setEditTriggers(QListWidget.EditTrigger.NoEditTriggers)
        self.list_files.setStyleSheet(
            "QListWidget::indicator { width: 26px; height: 26px; } "
            "QListWidget::indicator:unchecked { "
            "  background-color: #e6ecf5; border: 3px solid #5aa9ff; border-radius: 5px; "
            "} "
            "QListWidget::indicator:unchecked:hover { "
            "  background-color: #ffffff; border: 3px solid #99ccff; "
            "} "
            "QListWidget::item { border-radius: 6px; padding: 4px; }"
        )
        self.list_files.itemChanged.connect(self._update_selected_count)
        self.list_files.itemDoubleClicked.connect(self._on_item_double_clicked)
        gal_layout.addWidget(self.list_files)
        self.right_stack.addWidget(page_gallery)

        # Página 1: Visor interactivo del panorama resultante.
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        toolbar = QHBoxLayout()
        self.btn_back_gallery = QPushButton("← Elegir Fotos")
        self.btn_back_gallery.setToolTip("Volver a la galería de miniaturas para cambiar la selección")
        self.btn_back_gallery.clicked.connect(lambda: self.right_stack.setCurrentIndex(0))

        self.lbl_mode_badge = QLabel("SIN PANORAMA")
        self._update_mode_badge(None)
        self.lbl_info = QLabel("Sin panorama generado aún.")

        self.btn_crop_mode = QPushButton("Recorte Manual")
        self.btn_crop_mode.setCheckable(True)
        self.btn_crop_mode.setToolTip("Activa para arrastrar un rectángulo de recorte sobre el visor")
        self.btn_crop_mode.toggled.connect(self._on_crop_mode_toggled)

        self.btn_clear_crop = QPushButton("Quitar Recorte")
        self.btn_clear_crop.setEnabled(False)
        self.btn_clear_crop.clicked.connect(lambda: self.viewer.clear_crop_rect())

        self.btn_fit = QPushButton("Ajustar a Pantalla")
        self.btn_fit.clicked.connect(lambda: self.viewer.fit_to_window())

        toolbar.addWidget(self.btn_back_gallery)
        toolbar.addWidget(self.lbl_mode_badge)
        toolbar.addWidget(self.lbl_info)
        toolbar.addStretch(1)
        toolbar.addWidget(self.btn_crop_mode)
        toolbar.addWidget(self.btn_clear_crop)
        toolbar.addWidget(self.btn_fit)
        right_layout.addLayout(toolbar)

        self.viewer = PanoramaViewer()
        self.viewer.crop_rect_changed.connect(self._on_crop_rect_changed)
        right_layout.addWidget(self.viewer)
        self.right_stack.addWidget(right_panel)

        splitter.addWidget(left_panel)
        splitter.addWidget(self.right_stack)
        splitter.setStretchFactor(1, 1)

        # Acción rápida y selector de tema en la barra de menú.
        fit_action = QAction("Ajustar vista", self)
        fit_action.triggered.connect(self.viewer.fit_to_window)
        self.menuBar().addAction(fit_action)

        theme_menu = self.menuBar().addMenu("Tema")
        self._theme_actions: dict[str, QAction] = {}
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        for mode, label in (
            ("system", "Seguir al sistema"),
            ("light", "Claro"),
            ("dark", "Oscuro"),
        ):
            act = QAction(label, self, checkable=True)
            act.setChecked(mode == self._theme_mode)
            act.triggered.connect(lambda _checked, m=mode: self.apply_theme(m))
            theme_group.addAction(act)
            theme_menu.addAction(act)
            self._theme_actions[mode] = act

        self._theme_corner = QWidget(self.menuBar())
        theme_corner_layout = QHBoxLayout(self._theme_corner)
        theme_corner_layout.setContentsMargins(0, 2, 8, 2)
        theme_corner_layout.setSpacing(6)
        theme_corner_layout.addWidget(QLabel("Tema:", self._theme_corner))
        self.cmb_theme = QComboBox(self._theme_corner)
        self.cmb_theme.addItem("Sistema", "system")
        self.cmb_theme.addItem("Claro", "light")
        self.cmb_theme.addItem("Oscuro", "dark")
        idx_theme = self.cmb_theme.findData(self._theme_mode)
        if idx_theme >= 0:
            self.cmb_theme.setCurrentIndex(idx_theme)
        self.cmb_theme.currentIndexChanged.connect(
            lambda: self.apply_theme(str(self.cmb_theme.currentData()))
        )
        theme_corner_layout.addWidget(self.cmb_theme)
        self.menuBar().setCornerWidget(self._theme_corner, Qt.Corner.TopRightCorner)

    # --- Drag & Drop ---
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if len(urls) == 1:
            single = Path(urls[0].toLocalFile())
            if single.is_dir():
                self._load_folder(single)
                return

        paths: list[Path] = []
        for url in urls:
            p = Path(url.toLocalFile())
            if p.is_dir():
                for child in sorted(p.iterdir()):
                    if (
                        child.is_file()
                        and child.suffix.lower() in SUPPORTED_EXTENSIONS
                    ):
                        paths.append(child)
            elif p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                paths.append(p)
        if paths:
            self._add_paths(paths)

    @staticmethod
    def _make_thumbnail_icon(path: Path) -> QIcon:
        """Genera una miniatura rápida aplicando orientación EXIF."""
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img)
                img.thumbnail((320, 320))
                rgb = img.convert("RGB")
                data = rgb.tobytes("raw", "RGB")
                qimg = QImage(
                    data, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888
                ).copy()
                return QIcon(QPixmap.fromImage(qimg))
        except Exception:
            return QIcon()

    def _stop_thumb_worker(self) -> None:
        if self._thumb_worker is not None and self._thumb_worker.isRunning():
            self._thumb_worker.requestInterruption()
            self._thumb_worker.wait(1000)
        self._thumb_worker = None

    def _on_thumb_ready(self, path_str: str, qimg: QImage) -> None:
        icon = QIcon(QPixmap.fromImage(qimg))
        for i in range(self.list_files.count()):
            item = self.list_files.item(i)
            p = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(p, Path) and str(p) == path_str:
                item.setIcon(icon)
                break

    def closeEvent(self, event) -> None:
        self._stop_thumb_worker()
        super().closeEvent(event)

    def _add_paths(self, new_paths: list[Path]) -> None:
        self._user_locked_projection = False
        existing = set(self._image_paths)
        placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        added: list[Path] = []
        self.list_files.blockSignals(True)
        for p in new_paths:
            if p not in existing:
                self._image_paths.append(p)
                existing.add(p)
                added.append(p)
                item = QListWidgetItem(placeholder, p.name)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, p)
                self.list_files.addItem(item)
        self.list_files.blockSignals(False)
        self._update_selected_count()
        self.right_stack.setCurrentIndex(0)

        if added:
            self._stop_thumb_worker()
            self._thumb_worker = ThumbnailWorker(list(self._image_paths))
            self._thumb_worker.thumb_ready.connect(self._on_thumb_ready)
            self._thumb_worker.start()

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.list_files.blockSignals(True)
        for i in range(self.list_files.count()):
            item = self.list_files.item(i)
            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                item.setCheckState(state)
        self.list_files.blockSignals(False)
        self._update_selected_count()
        self.right_stack.setCurrentIndex(0)

    def _selected_paths(self) -> list[Path]:
        selected: list[Path] = []
        for i in range(self.list_files.count()):
            item = self.list_files.item(i)
            if (
                (item.flags() & Qt.ItemFlag.ItemIsUserCheckable)
                and item.checkState() == Qt.CheckState.Checked
            ):
                selected.append(item.data(Qt.ItemDataRole.UserRole))
        return selected

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, Path) and path.is_dir():
            QTimer.singleShot(0, lambda p=path: self._load_folder(p))
            return
        self._toggle_item_check(item)

    def _toggle_item_check(self, item: QListWidgetItem) -> None:
        if not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
            return
        new_state = (
            Qt.CheckState.Unchecked
            if item.checkState() == Qt.CheckState.Checked
            else Qt.CheckState.Checked
        )
        item.setCheckState(new_state)

    def _update_selected_count(self) -> None:
        total_photos = 0
        checked = 0
        self.list_files.blockSignals(True)
        for i in range(self.list_files.count()):
            item = self.list_files.item(i)
            if not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                continue
            total_photos += 1
            is_checked = item.checkState() == Qt.CheckState.Checked
            if is_checked:
                checked += 1
                item.setBackground(QColor("#1e4477"))
                item.setForeground(QColor("#ffffff"))
            else:
                item.setBackground(QColor("#1b1d22"))
                item.setForeground(QColor("#7a8088"))
        self.list_files.blockSignals(False)
        self.lbl_count.setText(f"{checked} seleccionadas de {total_photos} fotos")
        if self._current_folder is not None:
            self.lbl_gallery_title.setText(
                f"{self._current_folder.name} — {checked} de {total_photos} fotos marcadas"
            )
        elif total_photos == 0:
            self.lbl_gallery_title.setText(
                "Abre una carpeta o arrastra fotos aquí para seleccionarlas"
            )
        else:
            self.lbl_gallery_title.setText(
                f"Selecciona las fotos para la panorámica ({checked} de {total_photos} marcadas)"
            )

    def _load_folder(self, folder: Path) -> None:
        if not folder.is_dir():
            return
        self._on_clear_files()
        self._current_folder = folder
        self.btn_up_folder.setEnabled(folder.parent != folder)

        try:
            entries = sorted(folder.iterdir())
        except OSError as exc:
            QMessageBox.warning(
                self, "No se pudo abrir la carpeta", f"Error al leer {folder}:\n{exc}"
            )
            return

        subdirs = [p for p in entries if p.is_dir() and not p.name.startswith(".")]
        dir_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        self.list_files.blockSignals(True)
        for sub in subdirs:
            item = QListWidgetItem(dir_icon, f"📁 {sub.name}")
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.UserRole, sub)
            item.setForeground(QColor("#ffd479"))
            item.setBackground(QColor("#232730"))
            item.setToolTip(f"Doble clic para ingresar en {sub.name}")
            self.list_files.addItem(item)
        self.list_files.blockSignals(False)

        imgs = [
            c
            for c in entries
            if c.is_file() and c.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        if imgs:
            self._add_paths(imgs)
        else:
            self._update_selected_count()
            self.right_stack.setCurrentIndex(0)

    def _on_up_folder(self) -> None:
        if self._current_folder is not None and self._current_folder.parent != self._current_folder:
            self._load_folder(self._current_folder.parent)

    def _working_directory(self) -> Path | None:
        if self._current_folder is not None and self._current_folder.is_dir():
            return self._current_folder
        if self._last_stitch_paths:
            return self._last_stitch_paths[0].parent
        if self._image_paths:
            return self._image_paths[0].parent
        return None

    def _on_add_folder(self) -> None:
        start_dir = str(self._working_directory() or "")
        folder = QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta con fotos", start_dir
        )
        if not folder:
            return
        self._load_folder(Path(folder))

    def _on_add_files(self) -> None:
        start_dir = str(self._working_directory() or "")
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar fotos",
            start_dir,
            "Imágenes (*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.webp)",
        )
        if files:
            self._add_paths([Path(f) for f in files])

    def _on_clear_files(self) -> None:
        self._stop_thumb_worker()
        self._image_paths.clear()
        self._current_folder = None
        self.btn_up_folder.setEnabled(False)
        self.list_files.clear()
        self._alignment_state = None
        self._user_locked_projection = False
        self._last_result = None
        self._manual_crop_norm = None
        self.viewer.clear_crop_rect()
        self._update_mode_badge(None)
        self.lbl_info.setText("Sin panorama generado aún.")
        self.btn_export.setEnabled(False)
        self.lbl_count.setText("Arrastra fotos o una carpeta aquí (0 cargadas)")

    def _on_thumb_zoom_changed(self, size: int) -> None:
        self.list_files.setIconSize(QSize(size, size))
        self.list_files.setGridSize(QSize(size + 30, size + 50))
        self.lbl_thumb_zoom.setText(f"{size} px")

    def _on_projection_changed(self) -> None:
        self._user_locked_projection = True
        self._schedule_fast_recompose()

    def _reset_orientation(self) -> None:
        for spn in (self.spn_yaw, self.spn_pitch, self.spn_roll):
            spn.blockSignals(True)
            spn.setValue(0.0)
            spn.blockSignals(False)
        self._schedule_fast_recompose()

    def _schedule_fast_recompose(self) -> None:
        if self._alignment_state is None:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._recompose_timer.start()

    def _on_recompose_timeout(self) -> None:
        if self._alignment_state is None:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._start_stitch(preview=True)

    def _on_crop_mode_toggled(self, checked: bool) -> None:
        self.viewer.set_crop_mode(checked)

    def _on_crop_rect_changed(self, norm_rect) -> None:
        self._manual_crop_norm = norm_rect
        self.btn_clear_crop.setEnabled(norm_rect is not None)
        if self._last_result is not None:
            h, w = self._last_result.image.shape[:2]
            mp = (w * h) / 1e6
            crop_txt = ""
            if norm_rect is not None:
                cw = int(round((norm_rect[2] - norm_rect[0]) * w))
                ch = int(round((norm_rect[3] - norm_rect[1]) * h))
                crop_txt = f" | Recorte: {cw}×{ch} px"
            self.lbl_info.setText(
                f"{w}×{h} px ({mp:.1f} MP) | {len(self._last_result.used_indices)}/{self._last_result.total_images} fotos | {self._last_result.projection}{crop_txt}"
            )

    def _set_busy(self, busy: bool) -> None:
        self.btn_preview.setEnabled(not busy)
        self.btn_full.setEnabled(not busy)
        self.btn_gallery_stitch.setEnabled(not busy)
        self.btn_add_dir.setEnabled(not busy)
        self.btn_add_files.setEnabled(not busy)
        self.btn_clear.setEnabled(not busy)
        self.btn_export.setEnabled((not busy) and (self._last_result is not None))

    def _update_mode_badge(self, preview: bool | None) -> None:
        """Actualiza el indicador visual en la barra superior según el modo mostrado."""
        if preview is None:
            self.lbl_mode_badge.setText("SIN PANORAMA")
            self.lbl_mode_badge.setStyleSheet(
                "QLabel { background-color: #3a3a3a; color: #aaaaaa; "
                "border-radius: 4px; padding: 3px 8px; font-weight: bold; }"
            )
        elif preview:
            self.lbl_mode_badge.setText("VISTA PREVIA (2.5 MP)")
            self.lbl_mode_badge.setStyleSheet(
                "QLabel { background-color: #8a5a00; color: #fff3cd; "
                "border: 1px solid #d39e00; border-radius: 4px; padding: 3px 8px; font-weight: bold; }"
            )
        else:
            self.lbl_mode_badge.setText("RESOLUCIÓN COMPLETA")
            self.lbl_mode_badge.setStyleSheet(
                "QLabel { background-color: #1e6b3a; color: #d4edda; "
                "border: 1px solid #28a745; border-radius: 4px; padding: 3px 8px; font-weight: bold; }"
            )

    def _start_stitch(self, preview: bool, reuse_last: bool = False) -> None:
        if reuse_last and self._last_stitch_paths and self._last_stitch_cfg is not None:
            selected = list(self._last_stitch_paths)
            cfg = replace(
                self._last_stitch_cfg,
                compose_megapix=2.5 if preview else -1.0,
                jpeg_quality=int(self.spn_quality.value()),
            )
        else:
            self._pending_export_path = None
            selected = self._selected_paths()
            if len(selected) < 2:
                QMessageBox.information(
                    self, "Faltan fotos", "Marca al menos 2 fotos en la lista para ensamblar."
                )
                return

            cfg = StitchConfig(
                projection=self.cmb_projection.currentData(),
                detector=self.cmb_detector.currentText(),
                exposure_mode=self.cmb_exposure.currentText(),
                blend_strength=float(self.sld_blend.value()),
                wave_mode=self.cmb_wave.currentData(),
                yaw_deg=float(self.spn_yaw.value()),
                pitch_deg=float(self.spn_pitch.value()),
                roll_deg=float(self.spn_roll.value()),
                crop_mode=self.cmb_crop.currentText(),
                auto_vertical_projection=not self._user_locked_projection,
                pano_conf=float(self.spn_conf.value()),
                compose_megapix=2.5 if preview else -1.0,
                jpeg_quality=int(self.spn_quality.value()),
            )

        self._last_stitch_paths = list(selected)
        self._last_stitch_cfg = cfg

        self._set_busy(True)
        self.progress_bar.setValue(0)
        self._worker = StitchWorker(
            selected, cfg, alignment_state=self._alignment_state
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(lambda res: self._on_finished(res, preview))
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, msg: str, pct: int) -> None:
        self.progress_bar.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_finished(self, res: StitchResult, preview: bool) -> None:
        self._last_result = res
        self._last_is_preview = preview
        if res.alignment_state is not None:
            self._alignment_state = res.alignment_state
        if res.projection != self.cmb_projection.currentData():
            idx = self.cmb_projection.findData(res.projection)
            if idx >= 0:
                self.cmb_projection.blockSignals(True)
                self.cmb_projection.setCurrentIndex(idx)
                self.cmb_projection.blockSignals(False)
        self._set_busy(False)
        self._update_mode_badge(preview)
        self.viewer.set_bgr_image(res.image)
        self.right_stack.setCurrentIndex(1)
        self._on_crop_rect_changed(self._manual_crop_norm)
        mode_txt = "Vista previa" if preview else "Resolución completa"
        self.lbl_status.setText(f"¡Completado ({mode_txt.lower()})!")
        if res.warnings:
            self.lbl_status.setText("Completado con avisos: " + " ".join(res.warnings))

        if self._pending_export_path is not None:
            target = self._pending_export_path
            self._pending_export_path = None
            self._save_image_to_path(res.image, target)

    def _on_failed(self, err: str) -> None:
        self._pending_export_path = None
        self._set_busy(False)
        self.lbl_status.setText("Error durante el cosido.")
        QMessageBox.critical(self, "Error de ensamblado", err)

    def _default_export_filename(self) -> str:
        """Genera el nombre sugerido `<primera_foto>-Pano.jpg` para mantener el orden."""
        candidates = self._last_stitch_paths or self._selected_paths()
        if candidates:
            return f"{candidates[0].stem}-Pano.jpg"
        return f"panorama_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}-Pano.jpg"

    def _ask_export_path(self) -> Path | None:
        work_dir = self._working_directory()
        default_target = (
            str(work_dir / self._default_export_filename())
            if work_dir is not None
            else self._default_export_filename()
        )
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Panorama",
            default_target,
            "JPEG (*.jpg *.jpeg);;PNG (*.png);;TIFF (*.tif *.tiff);;WebP (*.webp)",
        )
        return Path(out_path) if out_path else None

    def _move_used_photos(self) -> int:
        """Mueve las fotos utilizadas en el último panorama a la subcarpeta 'Fotos Usadas'."""
        if self._last_result is None or not self._last_stitch_paths:
            return 0

        used_paths = [
            self._last_stitch_paths[i]
            for i in self._last_result.used_indices
            if 0 <= i < len(self._last_stitch_paths)
        ]
        moved_set: set[Path] = set()
        approved_dirs: dict[Path, bool] = {}
        for src in used_paths:
            if not src.exists():
                continue
            dest_dir = src.parent / "Fotos Usadas"
            if dest_dir not in approved_dirs:
                if dest_dir.exists():
                    approved_dirs[dest_dir] = True
                else:
                    ans = QMessageBox.question(
                        self,
                        "Crear carpeta 'Fotos Usadas'",
                        f"La carpeta 'Fotos Usadas' no existe en:\n{src.parent}\n\n"
                        "¿Deseas crearla para mover ahí las fotos utilizadas?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    approved_dirs[dest_dir] = ans == QMessageBox.StandardButton.Yes
                    if approved_dirs[dest_dir]:
                        dest_dir.mkdir(parents=True, exist_ok=True)
            if not approved_dirs[dest_dir]:
                continue
            dest = dest_dir / src.name
            counter = 1
            while dest.exists():
                dest = dest_dir / f"{src.stem}_{counter}{src.suffix}"
                counter += 1
            shutil.move(str(src), str(dest))
            moved_set.add(src)

        if not moved_set:
            return 0

        self._image_paths = [p for p in self._image_paths if p not in moved_set]
        self.list_files.blockSignals(True)
        for i in range(self.list_files.count() - 1, -1, -1):
            item = self.list_files.item(i)
            if item.data(Qt.ItemDataRole.UserRole) in moved_set:
                self.list_files.takeItem(i)
        self.list_files.blockSignals(False)
        self._update_selected_count()
        self._alignment_state = None
        self._last_stitch_paths = []
        return len(moved_set)

    def _save_image_to_path(self, image_bgr: np.ndarray, path: Path) -> None:
        to_save = image_bgr
        if self._manual_crop_norm is not None:
            h, w = image_bgr.shape[:2]
            x0 = max(0, min(w - 1, int(round(self._manual_crop_norm[0] * w))))
            y0 = max(0, min(h - 1, int(round(self._manual_crop_norm[1] * h))))
            x1 = max(x0 + 1, min(w, int(round(self._manual_crop_norm[2] * w))))
            y1 = max(y0 + 1, min(h, int(round(self._manual_crop_norm[3] * h))))
            to_save = image_bgr[y0:y1, x0:x1]

        ext = path.suffix.lower()
        params = (
            [cv2.IMWRITE_JPEG_QUALITY, int(self.spn_quality.value())]
            if ext in {".jpg", ".jpeg"}
            else []
        )
        if not cv2.imwrite(str(path), to_save, params):
            QMessageBox.critical(self, "Error", f"No se pudo guardar en {path}")
            return

        moved_count = 0
        if self.chk_move_used.isChecked():
            moved_count = self._move_used_photos()

        extra = (
            f"\n\nSe movieron {moved_count} fotos usadas a la subcarpeta 'Fotos Usadas'."
            if moved_count > 0
            else ""
        )
        QMessageBox.information(self, "Guardado", f"Panorama exportado en:\n{path}{extra}")

    def _on_export(self) -> None:
        if self._last_result is None:
            return

        if self._last_is_preview:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Question)
            msg.setWindowTitle("Vista previa activa")
            msg.setText(
                "El panorama actual en pantalla es una Vista Previa Rápida (2.5 MP).\n\n"
                "¿Deseas renderizar primero a Resolución Completa antes de guardar?"
            )
            btn_render_full = msg.addButton(
                "Renderizar y Guardar (Completa)", QMessageBox.ButtonRole.AcceptRole
            )
            btn_save_preview = msg.addButton(
                "Guardar Vista Previa (2.5 MP)", QMessageBox.ButtonRole.ActionRole
            )
            msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
            msg.setDefaultButton(btn_render_full)
            msg.exec()

            clicked = msg.clickedButton()
            if clicked == btn_render_full:
                target = self._ask_export_path()
                if target is None:
                    return
                self._pending_export_path = target
                self._start_stitch(preview=False, reuse_last=True)
                return
            if clicked != btn_save_preview:
                return

        target = self._ask_export_path()
        if target is None:
            return
        self._save_image_to_path(self._last_result.image, target)

    def apply_theme(self, mode: str, persist: bool = True) -> None:
        """Aplica el tema elegido ('system', 'light' o 'dark') a toda la GUI."""
        if mode not in {"system", "light", "dark"}:
            mode = "system"
        self._theme_mode = mode
        if persist:
            self._settings.setValue("theme_mode", mode)

        app = QApplication.instance()
        is_dark = _apply_theme(app, mode) if isinstance(app, QApplication) else (mode == "dark")

        # Sincronizar menú y combo sin disparar señales recursivas.
        if mode in self._theme_actions:
            self._theme_actions[mode].setChecked(True)
        idx = self.cmb_theme.findData(mode)
        if idx >= 0 and self.cmb_theme.currentIndex() != idx:
            self.cmb_theme.blockSignals(True)
            self.cmb_theme.setCurrentIndex(idx)
            self.cmb_theme.blockSignals(False)

        if is_dark:
            self.viewer.setBackgroundBrush(QColor("#14161b"))
            self.lbl_count.setStyleSheet("color: #9aa0a6; font-size: 11px;")
            self.list_files.setStyleSheet(
                "QListWidget::indicator { width: 26px; height: 26px; } "
                "QListWidget::indicator:unchecked { "
                "  background-color: #2b303a; border: 3px solid #5aa9ff; border-radius: 5px; "
                "} "
                "QListWidget::indicator:unchecked:hover { "
                "  background-color: #3a414f; border: 3px solid #99ccff; "
                "} "
                "QListWidget::item { border-radius: 6px; padding: 4px; }"
            )
        else:
            self.viewer.setBackgroundBrush(QColor("#eef1f5"))
            self.lbl_count.setStyleSheet("color: #57606a; font-size: 11px;")
            self.list_files.setStyleSheet(
                "QListWidget::indicator { width: 26px; height: 26px; } "
                "QListWidget::indicator:unchecked { "
                "  background-color: #ffffff; border: 3px solid #2563eb; border-radius: 5px; "
                "} "
                "QListWidget::indicator:unchecked:hover { "
                "  background-color: #e8f0fe; border: 3px solid #1d4ed8; "
                "} "
                "QListWidget::item { border-radius: 6px; padding: 4px; }"
            )


def _resolve_app_icon() -> QIcon:
    """Localiza el ícono de la aplicación en desarrollo o empaquetado PyInstaller."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base = Path(meipass)
        candidates.extend([base / "assets" / "panorama.png", base / "assets" / "panorama.ico"])
    repo_root = Path(__file__).resolve().parents[2]
    candidates.extend([repo_root / "assets" / "panorama.png", repo_root / "assets" / "panorama.ico"])
    for path in candidates:
        if path.is_file():
            return QIcon(str(path))
    return QIcon()


def _detect_system_dark(app: QApplication) -> bool:
    """Detecta si el sistema operativo está usando tema oscuro."""
    try:
        scheme = app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    win_color = app.palette().color(QPalette.ColorRole.Window)
    return win_color.lightness() < 128


def _apply_theme(app: QApplication, mode: str = "system") -> bool:
    """Aplica tema oscuro o claro según 'system', 'light' o 'dark'. Devuelve True si es oscuro."""
    app.setStyle("Fusion")
    is_dark = _detect_system_dark(app) if mode == "system" else (mode == "dark")
    pal = QPalette()
    if is_dark:
        pal.setColor(QPalette.ColorRole.Window, QColor("#1b1e24"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#e8eaed"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#14161b"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#242830"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#e8eaed"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#2a2e37"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#e8eaed"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#2d6cdf"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8b949e"))
    else:
        pal.setColor(QPalette.ColorRole.Window, QColor("#f5f7fa"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#1f2328"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#eef2f6"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#1f2328"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#e9edf3"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#1f2328"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#2563eb"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#6e7781"))
    app.setPalette(pal)
    return is_dark


def main() -> int:
    app = QApplication(sys.argv)
    icon = _resolve_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    win = MainWindow()
    if not icon.isNull():
        win.setWindowIcon(icon)
    try:
        app.styleHints().colorSchemeChanged.connect(
            lambda _scheme: win.apply_theme("system", persist=False)
            if win._theme_mode == "system"
            else None
        )
    except Exception:
        pass
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
