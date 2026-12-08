from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core import ConfigManager, tr
from ui.theme import THEMES, THEME_ORDER


class SettingsPage(QWidget):
    theme_selected = pyqtSignal(str)
    language_selected = pyqtSignal(str)
    scale_selected = pyqtSignal(float)
    max_lines_changed = pyqtSignal(int)
    plot_points_changed = pyqtSignal(int)
    config_reloaded = pyqtSignal()

    def __init__(self, config: ConfigManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.config = config
        self._theme_btns: dict[str, QPushButton] = {}
        self._build_ui()
        self._load_values()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)

        # Theme Group
        self.grp_theme = QGroupBox()
        tlay = QHBoxLayout(self.grp_theme)
        tlay.setSpacing(10)
        for tid in THEME_ORDER:
            t = THEMES[tid]
            card = QFrame()
            card.setProperty("card", "true")
            clay = QVBoxLayout(card)
            clay.setContentsMargins(10, 8, 10, 8)
            clay.setSpacing(6)

            swatches = QHBoxLayout()
            for c_key in ("bg", "surface", "accent", "rx"):
                chip = QLabel()
                chip.setFixedSize(18, 18)
                chip.setStyleSheet(f"background:{t[c_key]}; border:1px solid {t['border']}; border-radius:4px;")
                swatches.addWidget(chip)
            swatches.addStretch(1)
            clay.addLayout(swatches)

            btn = QPushButton()
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, k=tid: self.theme_selected.emit(k))
            clay.addWidget(btn)
            self._theme_btns[tid] = btn
            tlay.addWidget(card, 1)
        lay.addWidget(self.grp_theme)

        # Language & Scaling
        self.grp_lang = QGroupBox()
        llay = QHBoxLayout(self.grp_lang)
        self.cmb_lang = QComboBox()
        self.cmb_lang.addItem("简体中文 (zh_CN)", "zh_CN")
        self.cmb_lang.addItem("English (en_US)", "en_US")
        self.cmb_lang.addItem("繁體中文 (zh_TW)", "zh_TW")
        self.cmb_lang.currentIndexChanged.connect(lambda: self.language_selected.emit(self.cmb_lang.currentData()))
        llay.addWidget(self.cmb_lang)
        llay.addStretch(1)
        lay.addWidget(self.grp_lang)

        self.grp_scale = QGroupBox()
        slay = QVBoxLayout(self.grp_scale)
        srow = QHBoxLayout()
        self.slider_scale = QSlider(Qt.Orientation.Horizontal)
        self.slider_scale.setRange(80, 150)
        self.slider_scale.setSingleStep(5)
        self.lbl_scale_val = QLabel("100%")
        self.btn_scale_reset = QPushButton()
        srow.addWidget(self.slider_scale, 1)
        srow.addWidget(self.lbl_scale_val)
        srow.addWidget(self.btn_scale_reset)
        slay.addLayout(srow)

        presets_row = QHBoxLayout()
        for pct in (80, 90, 100, 110, 125, 140, 150):
            b = QPushButton(f"{pct}%")
            b.clicked.connect(lambda _, p=pct: self._apply_scale_pct(p))
            presets_row.addWidget(b)
        presets_row.addStretch(1)
        slay.addLayout(presets_row)

        self.lbl_scale_info = QLabel()
        self.lbl_scale_info.setProperty("muted", "true")
        slay.addWidget(self.lbl_scale_info)
        lay.addWidget(self.grp_scale)

        self.slider_scale.valueChanged.connect(lambda v: self.lbl_scale_val.setText(f"{v}%"))
        self.slider_scale.sliderReleased.connect(lambda: self._apply_scale_pct(self.slider_scale.value()))
        self.btn_scale_reset.clicked.connect(lambda: self._apply_scale_pct(100))

        # Buffers
        self.grp_buf = QGroupBox()
        blay = QHBoxLayout(self.grp_buf)
        self.lbl_term_lines = QLabel()
        self.sp_term_lines = QSpinBox()
        self.sp_term_lines.setRange(500, 50000)
        self.sp_term_lines.setSingleStep(500)
        self.lbl_plot_pts = QLabel()
        self.sp_plot_pts = QSpinBox()
        self.sp_plot_pts.setRange(50, 20000)
        self.sp_plot_pts.setSingleStep(100)
        for w in (self.lbl_term_lines, self.sp_term_lines, self.lbl_plot_pts, self.sp_plot_pts):
            blay.addWidget(w)
        blay.addStretch(1)
        lay.addWidget(self.grp_buf)

        self.sp_term_lines.valueChanged.connect(self.max_lines_changed.emit)
        self.sp_plot_pts.valueChanged.connect(self.plot_points_changed.emit)

        # Config File Ops
        self.grp_cfg = QGroupBox()
        clay = QVBoxLayout(self.grp_cfg)
        crow = QHBoxLayout()
        self.btn_export = QPushButton()
        self.btn_import = QPushButton()
        self.btn_reset = QPushButton()
        self.btn_reset.setProperty("variant", "danger")
        crow.addWidget(self.btn_export)
        crow.addWidget(self.btn_import)
        crow.addWidget(self.btn_reset)
        crow.addStretch(1)
        clay.addLayout(crow)
        self.lbl_cfg_path = QLabel()
        self.lbl_cfg_path.setProperty("muted", "true")
        clay.addWidget(self.lbl_cfg_path)
        lay.addWidget(self.grp_cfg)
        lay.addStretch(1)

        self.btn_export.clicked.connect(self._export_cfg)
        self.btn_import.clicked.connect(self._import_cfg)
        self.btn_reset.clicked.connect(self._reset_cfg)

        scroll.setWidget(body)

    def _load_values(self) -> None:
        self.sync_state(
            self.config.get("theme", "night"),
            self.config.get("language", "zh_CN"),
            float(self.config.get("ui_scale", 1.0)),
        )
        self.sp_term_lines.setValue(int(self.config.get("terminal.max_lines", 5000)))
        self.sp_plot_pts.setValue(int(self.config.get("plotter.max_points", 600)))

    def sync_state(self, theme_id: str, lang: str, scale: float) -> None:
        for tid, btn in self._theme_btns.items():
            btn.setChecked(tid == theme_id)
        idx = self.cmb_lang.findData(lang)
        if idx >= 0:
            self.cmb_lang.blockSignals(True)
            self.cmb_lang.setCurrentIndex(idx)
            self.cmb_lang.blockSignals(False)
        pct = int(round(scale * 100))
        self.slider_scale.blockSignals(True)
        self.slider_scale.setValue(pct)
        self.slider_scale.blockSignals(False)
        self.lbl_scale_val.setText(f"{pct}%")
        scr = QApplication.primaryScreen()
        dpi = int(round(scr.logicalDotsPerInch())) if scr else 96
        self.lbl_scale_info.setText(tr("set.scale.info", dpi=dpi, scale=scale))

    def _apply_scale_pct(self, pct: int) -> None:
        self.slider_scale.blockSignals(True)
        self.slider_scale.setValue(pct)
        self.slider_scale.blockSignals(False)
        self.lbl_scale_val.setText(f"{pct}%")
        self.scale_selected.emit(pct / 100.0)

    def _export_cfg(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("set.export"), "by05_settings.json", "JSON (*.json)")
        if path:
            self.config.save()
            self.config.export_to(path)
            QMessageBox.information(self, tr("msg.warn"), tr("msg.saved"))

    def _import_cfg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("set.import"), "", "JSON (*.json)")
        if path:
            try:
                self.config.import_from(path)
                self.config_reloaded.emit()
            except Exception as exc:
                QMessageBox.warning(self, tr("msg.err"), str(exc))

    def _reset_cfg(self) -> None:
        self.config.reset()
        self.config_reloaded.emit()

    def retranslate_ui(self) -> None:
        self.grp_theme.setTitle(tr("set.appearance"))
        for tid, btn in self._theme_btns.items():
            btn.setText(tr(THEMES[tid]["name_key"]))
        self.grp_lang.setTitle(tr("set.language"))
        self.grp_scale.setTitle(tr("set.scaling"))
        self.btn_scale_reset.setText(tr("set.scale.reset"))
        self.grp_buf.setTitle(tr("set.buffers"))
        self.lbl_term_lines.setText(tr("set.term_lines"))
        self.lbl_plot_pts.setText(tr("set.plot_pts"))
        self.grp_cfg.setTitle(tr("set.config_ops"))
        self.btn_export.setText(tr("set.export"))
        self.btn_import.setText(tr("set.import"))
        self.btn_reset.setText(tr("set.reset"))
        self.lbl_cfg_path.setText(tr("set.path", path=str(self.config.path)))
        self.sync_state(
            self.config.get("theme", "night"),
            self.config.get("language", "zh_CN"),
            float(self.config.get("ui_scale", 1.0)),
        )

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        pass
