from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core import ConfigManager, TransportManager, i18n, tr
from ui.flow_layout import AdaptiveStackedWidget, FlowLayout
from ui.icons import make_icon
from ui.pages import (
    CommandsPage,
    ConnectionBar,
    PlotterPage,
    ProtocolPage,
    SettingsPage,
    TerminalPage,
    ToolsPage,
)
from ui.theme import THEMES, THEME_ORDER, apply_palette, build_stylesheet, get_theme, scaled_px


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


class MainWindow(QMainWindow):
    def __init__(self, config: ConfigManager, transport: TransportManager):
        super().__init__()
        self.config = config
        self.transport = transport
        self._theme_id = config.get("theme", "night")
        self._scale = float(config.get("ui_scale", 1.0))
        self._sidebar_collapsed = bool(config.get("sidebar_collapsed", False))
        self._conn_collapsed = bool(config.get("connection_bar_collapsed", False))
        self._frames = 0

        self._nav_specs = [
            ("terminal", "nav.terminal"),
            ("chart", "nav.plotter"),
            ("commands", "nav.commands"),
            ("protocol", "nav.protocol"),
            ("tools", "nav.tools"),
            ("settings", "nav.settings"),
        ]
        self._nav_buttons: list[QPushButton] = []

        self._build_ui()
        self.setMinimumSize(760, 500)
        self._bind_signals()
        self._setup_shortcuts()
        self.apply_theme_and_scale(self._theme_id, self._scale, save=False)
        self.retranslate_ui()
        self._restore_geometry()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("SidebarFrame")
        slay = QVBoxLayout(self.sidebar)
        slay.setContentsMargins(8, 10, 8, 10)
        slay.setSpacing(6)

        self.lbl_brand = QLabel("BY05")
        self.lbl_brand.setObjectName("PageTitle")
        self.lbl_brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        slay.addWidget(self.lbl_brand)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for idx, (icon_name, key) in enumerate(self._nav_specs):
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setProperty("variant", "nav")
            if idx == 0:
                btn.setChecked(True)
            self.nav_group.addButton(btn, idx)
            self._nav_buttons.append(btn)
            slay.addWidget(btn)

        slay.addStretch(1)
        self.btn_collapse_nav = QPushButton()
        self.btn_collapse_nav.setProperty("variant", "nav")
        slay.addWidget(self.btn_collapse_nav)
        outer.addWidget(self.sidebar)

        # Right column
        right_w = QWidget()
        rlay = QVBoxLayout(right_w)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)

        # Header
        self.header = QFrame()
        self.header.setObjectName("HeaderFrame")
        hlay = FlowLayout(self.header, margin=8, h_spacing=8, v_spacing=4)

        self.lbl_page_title = QLabel()
        self.lbl_page_title.setObjectName("PageTitle")
        self.lbl_page_title.setMinimumWidth(140)
        hlay.addWidget(self.lbl_page_title)

        self.lbl_h_theme = QLabel()
        self.cmb_h_theme = QComboBox()
        for tid in THEME_ORDER:
            self.cmb_h_theme.addItem(tid, tid)

        self.lbl_h_lang = QLabel()
        self.cmb_h_lang = QComboBox()
        self.cmb_h_lang.addItem("简体中文", "zh_CN")
        self.cmb_h_lang.addItem("English", "en_US")
        self.cmb_h_lang.addItem("繁體中文", "zh_TW")

        self.btn_zoom_out = QPushButton()
        self.lbl_zoom = QLabel("100%")
        self.btn_zoom_in = QPushButton()
        self.btn_toggle_conn = QPushButton()

        for w in (
            self.lbl_h_theme, self.cmb_h_theme, self.lbl_h_lang, self.cmb_h_lang,
            self.btn_zoom_out, self.lbl_zoom, self.btn_zoom_in, self.btn_toggle_conn,
        ):
            hlay.addWidget(w)
        rlay.addWidget(self.header)

        # Connection bar
        self.conn_bar = ConnectionBar(self.transport, self.config)
        self.conn_bar.setVisible(not self._conn_collapsed)
        rlay.addWidget(self.conn_bar)

        # Pages stack
        self.stack = AdaptiveStackedWidget()
        self.page_terminal = TerminalPage(self.transport, self.config, self.conn_bar.current_target)
        self.page_plotter = PlotterPage(self.transport, self.config)
        self.page_commands = CommandsPage(self.transport, self.config, self.conn_bar.current_target)
        self.page_protocol = ProtocolPage(self.transport, self.config, self.conn_bar.current_target)
        self.page_tools = ToolsPage()
        self.page_settings = SettingsPage(self.config)

        self._pages = [
            self.page_terminal,
            self.page_plotter,
            self.page_commands,
            self.page_protocol,
            self.page_tools,
            self.page_settings,
        ]
        for p in self._pages:
            self.stack.addWidget(p)
        rlay.addWidget(self.stack, 1)

        # Footer status bar
        self.footer = QFrame()
        self.footer.setObjectName("FooterFrame")
        flay = FlowLayout(self.footer, margin=6, h_spacing=12, v_spacing=3)

        self.lbl_f_conn = QLabel()
        self.lbl_f_rx = QLabel("RX: 0 B (0 B/s)")
        self.lbl_f_tx = QLabel("TX: 0 B (0 B/s)")
        self.lbl_f_frames = QLabel("Frames: 0")
        self.btn_reset_cnt = QPushButton()
        self.lbl_f_scale = QLabel("Scale: 100%")

        for w in (self.lbl_f_conn, self.lbl_f_rx, self.lbl_f_tx, self.lbl_f_frames, self.btn_reset_cnt, self.lbl_f_scale):
            flay.addWidget(w)
        rlay.addWidget(self.footer)

        outer.addWidget(right_w, 1)

    def _bind_signals(self) -> None:
        self.nav_group.idClicked.connect(self._switch_page)
        self.btn_collapse_nav.clicked.connect(self._toggle_sidebar)
        self.btn_toggle_conn.clicked.connect(self._toggle_conn_bar)

        self.cmb_h_theme.currentIndexChanged.connect(lambda: self.apply_theme_and_scale(self.cmb_h_theme.currentData(), self._scale))
        self.cmb_h_lang.currentIndexChanged.connect(lambda: self.change_language(self.cmb_h_lang.currentData()))
        self.btn_zoom_out.clicked.connect(lambda: self.step_zoom(-0.10))
        self.btn_zoom_in.clicked.connect(lambda: self.step_zoom(0.10))

        self.page_settings.theme_selected.connect(lambda tid: self.apply_theme_and_scale(tid, self._scale))
        self.page_settings.language_selected.connect(self.change_language)
        self.page_settings.scale_selected.connect(lambda sc: self.apply_theme_and_scale(self._theme_id, sc))
        self.page_settings.max_lines_changed.connect(self.page_terminal.set_max_lines)
        self.page_settings.plot_points_changed.connect(self.page_plotter.set_window_points)
        self.page_settings.config_reloaded.connect(self._on_config_reloaded)

        self.transport.connected_changed.connect(self._on_conn_changed)
        self.transport.stats_updated.connect(self._on_stats_updated)
        self.page_terminal.frame_logged.connect(self._on_frame_logged)
        self.btn_reset_cnt.clicked.connect(self._reset_counters)
        i18n.language_changed.connect(lambda _: self.retranslate_ui())

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+="), self, lambda: self.step_zoom(0.10))
        QShortcut(QKeySequence("Ctrl++"), self, lambda: self.step_zoom(0.10))
        QShortcut(QKeySequence("Ctrl+-"), self, lambda: self.step_zoom(-0.10))
        QShortcut(QKeySequence("Ctrl+0"), self, lambda: self.apply_theme_and_scale(self._theme_id, 1.0))
        QShortcut(QKeySequence("Ctrl+L"), self, self.page_terminal.clear_log)
        QShortcut(QKeySequence("F5"), self, self.conn_bar.toggle_connection)
        for i in range(len(self._pages)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda idx=i: self._switch_page(idx))

    def _switch_page(self, idx: int) -> None:
        if 0 <= idx < len(self._pages):
            self.stack.setCurrentIndex(idx)
            self._nav_buttons[idx].setChecked(True)
            self.lbl_page_title.setText(tr(self._nav_specs[idx][1]))

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        self.config.set("sidebar_collapsed", self._sidebar_collapsed)
        self._update_sidebar_layout()

    def _update_sidebar_layout(self) -> None:
        if self._sidebar_collapsed:
            w = scaled_px(58, self._scale, 44)
            self.sidebar.setFixedWidth(w)
            self.lbl_brand.setText("BY05")
            for btn in self._nav_buttons:
                btn.setText("")
            self.btn_collapse_nav.setText("»")
        else:
            w = scaled_px(188, self._scale, 145)
            self.sidebar.setFixedWidth(w)
            self.lbl_brand.setText("BY05")
            for btn, (_, key) in zip(self._nav_buttons, self._nav_specs):
                btn.setText("  " + tr(key))
            self.btn_collapse_nav.setText("«  " + tr("nav.collapse"))

    def _toggle_conn_bar(self) -> None:
        self._conn_collapsed = not self._conn_collapsed
        self.conn_bar.setVisible(not self._conn_collapsed)
        self.config.set("connection_bar_collapsed", self._conn_collapsed)

    def step_zoom(self, delta: float) -> None:
        new_scale = round(max(0.80, min(1.50, self._scale + delta)), 2)
        self.apply_theme_and_scale(self._theme_id, new_scale)

    def apply_theme_and_scale(self, theme_id: str, scale: float, save: bool = True) -> None:
        if theme_id not in THEMES:
            theme_id = "night"
        scale = round(max(0.80, min(1.50, float(scale))), 2)
        self._theme_id = theme_id
        self._scale = scale

        app = QApplication.instance()
        if app is not None:
            apply_palette(app, theme_id)
            app.setStyleSheet(build_stylesheet(theme_id, scale))

        t = get_theme(theme_id)
        icon_sz = scaled_px(18, scale, 14)
        for idx, (btn, (icon_name, _)) in enumerate(zip(self._nav_buttons, self._nav_specs)):
            col = t["accent_text"] if btn.isChecked() else t["text"]
            btn.setIcon(make_icon(icon_name, col, icon_sz))
            btn.setIconSize(QSize(icon_sz, icon_sz))

        self.btn_zoom_out.setIcon(make_icon("zoom_out", t["text"], icon_sz))
        self.btn_zoom_in.setIcon(make_icon("zoom_in", t["text"], icon_sz))
        self.lbl_zoom.setText(f"{int(round(scale * 100))}%")
        self.lbl_f_scale.setText(f"{tr('status.scale')}: {int(round(scale * 100))}%")

        idx_t = self.cmb_h_theme.findData(theme_id)
        if idx_t >= 0:
            self.cmb_h_theme.blockSignals(True)
            self.cmb_h_theme.setCurrentIndex(idx_t)
            self.cmb_h_theme.blockSignals(False)

        self._update_sidebar_layout()
        self.conn_bar.apply_theme(t, scale)
        for p in self._pages:
            p.apply_theme(t, scale)
        self.page_settings.sync_state(theme_id, i18n.language, scale)

        self.conn_bar.updateGeometry()
        if self.layout():
            self.layout().activate()
        self._clamp_to_screen()

        if save:
            self.config.set("theme", theme_id)
            self.config.set("ui_scale", scale)
            self.config.save()

    def _clamp_to_screen(self) -> None:
        scr = QApplication.primaryScreen()
        if not scr:
            return
        avail = scr.availableGeometry()
        if self.isMaximized():
            return
        cur_w = min(self.width(), avail.width())
        cur_h = min(self.height(), avail.height())
        if cur_w != self.width() or cur_h != self.height():
            self.resize(cur_w, cur_h)
        nx = max(avail.x(), min(self.x(), avail.right() - self.width() + 1))
        ny = max(avail.y(), min(self.y(), avail.bottom() - self.height() + 1))
        if nx != self.x() or ny != self.y():
            self.move(nx, ny)

    def change_language(self, lang: str) -> None:
        if not lang:
            return
        i18n.set_language(lang)
        self.config.set("language", lang, autosave=True)

    def retranslate_ui(self) -> None:
        self.setWindowTitle(f"{tr('app.title')} - {tr('app.subtitle')}")
        cur_idx = self.stack.currentIndex()
        self.lbl_page_title.setText(tr(self._nav_specs[cur_idx][1]))
        self._update_sidebar_layout()

        self.lbl_h_theme.setText(tr("header.theme"))
        for i, tid in enumerate(THEME_ORDER):
            self.cmb_h_theme.setItemText(i, tr(THEMES[tid]["name_key"]))
        self.lbl_h_lang.setText(tr("header.lang"))
        idx_l = self.cmb_h_lang.findData(i18n.language)
        if idx_l >= 0:
            self.cmb_h_lang.blockSignals(True)
            self.cmb_h_lang.setCurrentIndex(idx_l)
            self.cmb_h_lang.blockSignals(False)

        self.btn_toggle_conn.setText(tr("conn.toggle_bar"))
        self.btn_reset_cnt.setText(tr("status.reset_cnt"))
        self.lbl_f_scale.setText(f"{tr('status.scale')}: {int(round(self._scale * 100))}%")
        self.lbl_f_conn.setText(tr("conn.connected") if self.transport.is_connected else tr("conn.disconnected"))

        self.conn_bar.retranslate_ui()
        for p in self._pages:
            p.retranslate_ui()

    def _on_conn_changed(self, connected: bool, label: str) -> None:
        self.lbl_f_conn.setText(label if connected else tr("conn.disconnected"))

    def _on_stats_updated(self, rx: int, tx: int, rx_bps: float, tx_bps: float) -> None:
        self.lbl_f_rx.setText(f"{tr('status.rx')}: {_fmt_bytes(rx)} ({_fmt_bytes(int(rx_bps))}/s)")
        self.lbl_f_tx.setText(f"{tr('status.tx')}: {_fmt_bytes(tx)} ({_fmt_bytes(int(tx_bps))}/s)")

    def _on_frame_logged(self) -> None:
        self._frames += 1
        self.lbl_f_frames.setText(f"{tr('status.frames')}: {self._frames}")

    def _reset_counters(self) -> None:
        self._frames = 0
        self.lbl_f_frames.setText(f"{tr('status.frames')}: 0")
        self.transport.reset_counters()

    def _on_config_reloaded(self) -> None:
        lang = self.config.get("language", "zh_CN")
        theme_id = self.config.get("theme", "night")
        scale = float(self.config.get("ui_scale", 1.0))
        i18n.set_language(lang)
        self.apply_theme_and_scale(theme_id, scale, save=False)
        self.retranslate_ui()

    def _restore_geometry(self) -> None:
        win = self.config.get("window", {})
        w = int(win.get("width", 1380))
        h = int(win.get("height", 860))
        scr = QApplication.primaryScreen()
        if scr:
            avail = scr.availableGeometry()
            w = min(w, max(900, avail.width() - 40))
            h = min(h, max(620, avail.height() - 40))
            self.resize(w, h)
            self.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)
        else:
            self.resize(w, h)
        if win.get("maximized"):
            self.showMaximized()

    def closeEvent(self, event) -> None:
        self.config.set("window.maximized", self.isMaximized())
        if not self.isMaximized():
            self.config.set("window.width", self.width())
            self.config.set("window.height", self.height())
        self.page_terminal.save_config()
        self.page_plotter.save_config()
        self.page_commands.save_config()
        self.page_protocol.save_config()
        self.page_protocol.stop_bridge()
        self.config.save()
        self.transport.disconnect_transport()
        super().closeEvent(event)
