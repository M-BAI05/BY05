import csv
import time
from collections import deque
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import ConfigManager, TelemetryParser, TransportManager, tr
from ui.flow_layout import FlowLayout

PALETTE = [
    "#38BDF8",
    "#34D399",
    "#FBBF24",
    "#F472B6",
    "#A78BFA",
    "#FB923C",
    "#2DD4BF",
    "#F87171",
    "#60A5FA",
    "#A3E635",
]


class PlotterPage(QWidget):
    def __init__(self, transport: TransportManager, config: ConfigManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.transport = transport
        self.config = config
        self.parser = TelemetryParser(
            mode=config.get("plotter.parser_mode", "auto"),
            custom_regex=config.get("plotter.regex", r"([-+]?\d+(?:\.\d+)?)"),
        )
        self._paused = False
        self._sample_seq = 0
        self._max_points = int(config.get("plotter.max_points", 600))
        self._channels: dict[str, dict] = {}
        self._channel_order: list[str] = []
        self._dirty = False

        self._build_ui()
        self._load_config()
        self._bind_signals()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        bar = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.lbl_parser = QLabel()
        self.cmb_parser = QComboBox()
        for m in ("auto", "csv", "kv", "json", "justfloat", "regex"):
            self.cmb_parser.addItem(m, m)

        self.ed_regex = QLineEdit()
        self.ed_regex.setMinimumWidth(110)
        self.ed_regex.setVisible(False)

        self.lbl_win = QLabel()
        self.sp_win = QSpinBox()
        self.sp_win.setRange(50, 20000)
        self.sp_win.setSingleStep(100)

        self.chk_autoy = QCheckBox()
        self.btn_pause = QPushButton()
        self.btn_pause.setCheckable(True)
        self.btn_reset = QPushButton()
        self.btn_clear = QPushButton()
        self.btn_export = QPushButton()

        for w in (
            self.lbl_parser, self.cmb_parser, self.ed_regex,
            self.lbl_win, self.sp_win, self.chk_autoy,
            self.btn_pause, self.btn_reset, self.btn_clear, self.btn_export,
        ):
            bar.addWidget(w)
        root.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left plot card
        plot_card = QFrame()
        plot_card.setProperty("card", "true")
        play = QVBoxLayout(plot_card)
        play.setContentsMargins(6, 6, 6, 6)
        play.setSpacing(4)

        self.lbl_cursor = QLabel("X: - | -")
        self.lbl_cursor.setProperty("muted", "true")
        play.addWidget(self.lbl_cursor)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.showGrid(x=True, y=True, alpha=0.25)
        self.plot_widget.addLegend()
        self.vline = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#94A3B8", style=Qt.PenStyle.DashLine))
        self.hline = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen("#94A3B8", style=Qt.PenStyle.DashLine))
        self.plot_widget.addItem(self.vline, ignoreBounds=True)
        self.plot_widget.addItem(self.hline, ignoreBounds=True)
        play.addWidget(self.plot_widget, 1)
        splitter.addWidget(plot_card)

        # Right channel stats
        side = QFrame()
        side.setProperty("card", "true")
        slay = QVBoxLayout(side)
        slay.setContentsMargins(8, 8, 8, 8)
        slay.setSpacing(6)
        self.lbl_channels = QLabel()
        self.lbl_channels.setStyleSheet("font-weight: 700;")
        slay.addWidget(self.lbl_channels)

        self.tbl = QTableWidget(0, 7)
        self.tbl.setMinimumWidth(180)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        slay.addWidget(self.tbl, 1)
        splitter.addWidget(side)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        self._render_timer = QTimer(self)
        self._render_timer.setInterval(33)
        self._render_timer.timeout.connect(self._render)
        self._render_timer.start()

    def _load_config(self) -> None:
        mode = self.config.get("plotter.parser_mode", "auto")
        idx = self.cmb_parser.findData(mode)
        if idx >= 0:
            self.cmb_parser.setCurrentIndex(idx)
        self.ed_regex.setText(self.config.get("plotter.regex", r"([-+]?\d+(?:\.\d+)?)"))
        self.ed_regex.setVisible(mode == "regex")
        self.sp_win.setValue(self._max_points)
        self.chk_autoy.setChecked(bool(self.config.get("plotter.auto_y", True)))

    def _bind_signals(self) -> None:
        self.transport.data_received.connect(self._on_data)
        self.cmb_parser.currentIndexChanged.connect(self._on_parser_changed)
        self.ed_regex.textChanged.connect(self.parser.set_regex)
        self.sp_win.valueChanged.connect(self._on_window_changed)
        self.chk_autoy.toggled.connect(self._on_autoy_toggled)
        self.btn_pause.toggled.connect(self._toggle_pause)
        self.btn_reset.clicked.connect(self._reset_view)
        self.btn_clear.clicked.connect(self.clear_plot)
        self.btn_export.clicked.connect(self.export_csv)
        self.plot_widget.scene().sigMouseMoved.connect(self._on_mouse_moved)

    def _on_parser_changed(self) -> None:
        mode = self.cmb_parser.currentData() or "auto"
        self.parser.set_mode(mode)
        self.ed_regex.setVisible(mode == "regex")

    def _on_window_changed(self, val: int) -> None:
        self._max_points = val
        for ch in self._channels.values():
            ch["x"] = deque(ch["x"], maxlen=val)
            ch["y"] = deque(ch["y"], maxlen=val)
        self._dirty = True

    def _on_autoy_toggled(self, checked: bool) -> None:
        self.plot_widget.enableAutoRange(axis="y", enable=checked)

    def _toggle_pause(self, paused: bool) -> None:
        self._paused = paused
        self.btn_pause.setText(tr("plot.resume") if paused else tr("plot.pause"))

    def _reset_view(self) -> None:
        self.plot_widget.enableAutoRange(axis="x", enable=True)
        self.plot_widget.enableAutoRange(axis="y", enable=self.chk_autoy.isChecked())
        self.plot_widget.autoRange()

    def _on_data(self, chunk: bytes, meta: dict) -> None:
        if self._paused:
            return
        frames = self.parser.feed(chunk)
        if not frames:
            return
        now = time.monotonic()
        for channels, _ in frames:
            if not channels:
                continue
            self._sample_seq += 1
            for name, val in channels.items():
                if name not in self._channels:
                    self._add_channel(name)
                ch = self._channels[name]
                ch["x"].append(self._sample_seq)
                ch["y"].append(val)
                ch["times"].append(now)
                ch["last"] = val
            self._dirty = True

    def _add_channel(self, name: str) -> None:
        idx = len(self._channel_order)
        color = PALETTE[idx % len(PALETTE)]
        curve = self.plot_widget.plot([], [], name=name, pen=pg.mkPen(color, width=2))
        row = self.tbl.rowCount()
        self.tbl.insertRow(row)

        chk = QCheckBox()
        chk.setChecked(True)
        chk.toggled.connect(lambda vis, n=name: self._channels[n]["curve"].setVisible(vis))
        wrap = QWidget()
        wlay = QHBoxLayout(wrap)
        wlay.setContentsMargins(4, 0, 4, 0)
        wlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wlay.addWidget(chk)
        self.tbl.setCellWidget(row, 0, wrap)

        name_item = QTableWidgetItem(name)
        name_item.setForeground(QColor(color))
        self.tbl.setItem(row, 1, name_item)
        for col in range(2, 7):
            self.tbl.setItem(row, col, QTableWidgetItem("-"))

        self._channels[name] = {
            "x": deque(maxlen=self._max_points),
            "y": deque(maxlen=self._max_points),
            "times": deque(maxlen=40),
            "curve": curve,
            "color": color,
            "row": row,
            "chk": chk,
            "last": 0.0,
        }
        self._channel_order.append(name)

    def _render(self) -> None:
        if not self._dirty or self._paused:
            return
        self._dirty = False
        for name in self._channel_order:
            ch = self._channels[name]
            if not ch["y"]:
                continue
            x_arr = np.fromiter(ch["x"], dtype=float)
            y_arr = np.fromiter(ch["y"], dtype=float)
            ch["curve"].setData(x_arr, y_arr)

            row = ch["row"]
            self.tbl.item(row, 2).setText(f"{ch['last']:.3f}")
            self.tbl.item(row, 3).setText(f"{float(np.min(y_arr)):.3f}")
            self.tbl.item(row, 4).setText(f"{float(np.max(y_arr)):.3f}")
            self.tbl.item(row, 5).setText(f"{float(np.mean(y_arr)):.3f}")
            ts = ch["times"]
            hz = 0.0
            if len(ts) >= 2:
                dt = ts[-1] - ts[0]
                if dt > 0:
                    hz = (len(ts) - 1) / dt
            self.tbl.item(row, 6).setText(f"{hz:.1f}")

    def _on_mouse_moved(self, pos) -> None:
        vb = self.plot_widget.getViewBox()
        if not self.plot_widget.sceneBoundingRect().contains(pos):
            return
        mp = vb.mapSceneToView(pos)
        self.vline.setPos(mp.x())
        self.hline.setPos(mp.y())
        vals = []
        for name in self._channel_order[:5]:
            ch = self._channels[name]
            if ch["y"]:
                vals.append(f"{name}={ch['last']:.2f}")
        self.lbl_cursor.setText(f"X={mp.x():.1f}, Y={mp.y():.2f}  |  " + "  ".join(vals))

    def clear_plot(self) -> None:
        self._sample_seq = 0
        self.parser.clear()
        for ch in self._channels.values():
            self.plot_widget.removeItem(ch["curve"])
        self._channels.clear()
        self._channel_order.clear()
        self.tbl.setRowCount(0)
        self.plot_widget.clear()
        self.plot_widget.addLegend()
        self.plot_widget.addItem(self.vline, ignoreBounds=True)
        self.plot_widget.addItem(self.hline, ignoreBounds=True)

    def export_csv(self) -> None:
        if not self._channel_order:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("plot.export"), "waveform_data.csv", "CSV (*.csv)")
        if not path:
            return
        max_len = max(len(self._channels[n]["y"]) for n in self._channel_order)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["index"] + self._channel_order)
            for i in range(max_len):
                row = [i]
                for n in self._channel_order:
                    ys = self._channels[n]["y"]
                    row.append(ys[i] if i < len(ys) else "")
                writer.writerow(row)

    def set_window_points(self, pts: int) -> None:
        self.sp_win.setValue(pts)

    def save_config(self) -> None:
        self.config.set("plotter.parser_mode", self.cmb_parser.currentData())
        self.config.set("plotter.max_points", self.sp_win.value())
        self.config.set("plotter.regex", self.ed_regex.text())
        self.config.set("plotter.auto_y", self.chk_autoy.isChecked())

    def retranslate_ui(self) -> None:
        self.lbl_parser.setText(tr("plot.parser"))
        for i, m in enumerate(("auto", "csv", "kv", "json", "justfloat", "regex")):
            self.cmb_parser.setItemText(i, tr(f"plot.mode.{m}"))
        self.lbl_win.setText(tr("plot.window"))
        self.chk_autoy.setText(tr("plot.autoy"))
        self.btn_pause.setText(tr("plot.resume") if self._paused else tr("plot.pause"))
        self.btn_reset.setText(tr("plot.reset_view"))
        self.btn_clear.setText(tr("plot.clear"))
        self.btn_export.setText(tr("plot.export"))
        self.lbl_channels.setText(tr("plot.channels"))
        self.tbl.setHorizontalHeaderLabels([
            tr("plot.col.show"), tr("plot.col.name"), tr("plot.col.val"),
            tr("plot.col.min"), tr("plot.col.max"), tr("plot.col.avg"), tr("plot.col.hz"),
        ])

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        self.plot_widget.setBackground(theme["plot_bg"])
        axis_pen = pg.mkPen(theme["text_muted"], width=1)
        for ax in ("left", "bottom"):
            axis = self.plot_widget.getAxis(ax)
            axis.setPen(axis_pen)
            axis.setTextPen(pg.mkPen(theme["text"]))
        self.plot_widget.showGrid(x=True, y=True, alpha=0.25)
