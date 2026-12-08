import re
import time
from collections import deque
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core import (
    CHECKSUM_APPEND_OPTIONS,
    ConfigManager,
    TransportManager,
    append_checksum,
    format_hex,
    format_hexdump,
    parse_hex_string,
    tr,
    unescape_text,
)
from ui.flow_layout import FlowLayout
from ui.icons import make_icon

EOL_MAP = {"NONE": b"", "CRLF": b"\r\n", "LF": b"\n", "CR": b"\r"}


def build_tx_payload(
    text: str,
    tx_mode: str = "ASCII",
    eol: str = "NONE",
    checksum: str = "none",
    encoding: str = "utf-8",
    escape_seq: bool = False,
) -> bytes:
    if tx_mode.upper() == "HEX":
        raw = parse_hex_string(text)
    else:
        body = unescape_text(text) if escape_seq else text
        raw = body.encode(encoding, errors="replace")
    raw += EOL_MAP.get(eol, b"")
    return append_checksum(raw, checksum)


class TerminalPage(QWidget):
    frame_logged = pyqtSignal()

    def __init__(self, transport: TransportManager, config: ConfigManager, target_fn, parent: QWidget | None = None):
        super().__init__(parent)
        self.transport = transport
        self.config = config
        self._target_fn = target_fn
        self._theme: dict[str, str] = {"rx": "#34D399", "tx": "#60A5FA", "sys": "#FBBF24", "err": "#F87171", "text": "#E6EEF8"}
        self._scale = 1.0
        self._paused = False
        self._records: deque[tuple[str, bytes, float, str]] = deque(maxlen=int(config.get("terminal.max_lines", 5000)))
        self._pending: deque[tuple[str, bytes, float, str]] = deque(maxlen=2000)

        self._file_chunks: list[bytes] = []
        self._file_idx = 0

        self._build_ui()
        self._load_config()
        self._bind_signals()
        self.retranslate_ui()
        self._update_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # Toolbar
        bar = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.lbl_rx_mode = QLabel()
        self.cmb_rx_mode = QComboBox()
        self.cmb_rx_mode.addItems(["ASCII", "HEX", "HexDump"])

        self.lbl_enc = QLabel()
        self.cmb_enc = QComboBox()
        self.cmb_enc.addItems(["utf-8", "gbk", "ascii"])

        self.chk_ts = QCheckBox()
        self.chk_dir = QCheckBox()
        self.chk_scroll = QCheckBox()
        self.chk_wrap = QCheckBox()
        self.btn_pause = QPushButton()
        self.btn_pause.setCheckable(True)

        self.ed_filter = QLineEdit()
        self.ed_filter.setMinimumWidth(110)
        self.chk_regex = QCheckBox()
        self.btn_clear = QPushButton()
        self.btn_export = QPushButton()

        for w in (
            self.lbl_rx_mode, self.cmb_rx_mode, self.lbl_enc, self.cmb_enc,
            self.chk_ts, self.chk_dir, self.chk_scroll, self.chk_wrap,
            self.btn_pause, self.ed_filter, self.chk_regex, self.btn_clear, self.btn_export,
        ):
            bar.addWidget(w)
        root.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setProperty("mono", "true")
        self.txt_log.setMaximumBlockCount(int(self.config.get("terminal.max_lines", 5000)))
        splitter.addWidget(self.txt_log)

        # Composer card
        comp = QFrame()
        comp.setProperty("card", "true")
        clay = QVBoxLayout(comp)
        clay.setContentsMargins(8, 8, 8, 8)
        clay.setSpacing(6)

        tx_top = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.lbl_tx_mode = QLabel()
        self.cmb_tx_mode = QComboBox()
        self.cmb_tx_mode.addItems(["ASCII", "HEX"])
        self.chk_escape = QCheckBox()
        self.lbl_eol = QLabel()
        self.cmb_eol = QComboBox()
        for code, lbl in (("NONE", "None"), ("CRLF", "\\r\\n"), ("LF", "\\n"), ("CR", "\\r")):
            self.cmb_eol.addItem(lbl, code)
        self.lbl_chk = QLabel()
        self.cmb_chk = QComboBox()
        for opt in CHECKSUM_APPEND_OPTIONS:
            self.cmb_chk.addItem(opt, opt)

        self.chk_cyclic = QCheckBox()
        self.sp_cyclic = QSpinBox()
        self.sp_cyclic.setRange(20, 60000)
        self.sp_cyclic.setValue(1000)
        self.lbl_ms = QLabel()

        self.lbl_hist = QLabel()
        self.cmb_hist = QComboBox()
        self.cmb_hist.setMinimumWidth(100)

        for w in (
            self.lbl_tx_mode, self.cmb_tx_mode, self.chk_escape,
            self.lbl_eol, self.cmb_eol, self.lbl_chk, self.cmb_chk,
            self.chk_cyclic, self.sp_cyclic, self.lbl_ms,
            self.lbl_hist, self.cmb_hist,
        ):
            tx_top.addWidget(w)
        clay.addLayout(tx_top)

        tx_mid = QHBoxLayout()
        tx_mid.setSpacing(8)
        self.ed_tx = QPlainTextEdit()
        self.ed_tx.setProperty("mono", "true")
        self.ed_tx.setMaximumHeight(95)
        tx_mid.addWidget(self.ed_tx, 1)

        btns_col = QVBoxLayout()
        btns_col.setSpacing(6)
        self.btn_send = QPushButton()
        self.btn_send.setProperty("variant", "primary")
        self.btn_send_file = QPushButton()
        self.lbl_preview = QLabel()
        self.lbl_preview.setProperty("muted", "true")
        self.prog_file = QProgressBar()
        self.prog_file.setVisible(False)
        btns_col.addWidget(self.btn_send)
        btns_col.addWidget(self.btn_send_file)
        btns_col.addWidget(self.lbl_preview)
        btns_col.addWidget(self.prog_file)
        btns_col.addStretch(1)
        tx_mid.addLayout(btns_col)
        clay.addLayout(tx_mid)

        splitter.addWidget(comp)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(33)
        self._flush_timer.timeout.connect(self._flush_pending)
        self._flush_timer.start()

        self._cyclic_timer = QTimer(self)
        self._cyclic_timer.timeout.connect(self.send_current_input)

        self._file_timer = QTimer(self)
        self._file_timer.setInterval(15)
        self._file_timer.timeout.connect(self._send_next_file_chunk)

        QShortcut(QKeySequence("Ctrl+Return"), self.ed_tx, self.send_current_input)
        QShortcut(QKeySequence("Ctrl+Enter"), self.ed_tx, self.send_current_input)

    def _load_config(self) -> None:
        t = self.config.get("terminal", {})
        self.cmb_rx_mode.setCurrentText(t.get("rx_mode", "ASCII"))
        self.cmb_tx_mode.setCurrentText(t.get("tx_mode", "ASCII"))
        self.cmb_enc.setCurrentText(t.get("encoding", "utf-8"))
        self.chk_ts.setChecked(bool(t.get("timestamp", True)))
        self.chk_dir.setChecked(bool(t.get("show_dir", True)))
        self.chk_scroll.setChecked(bool(t.get("auto_scroll", True)))
        self.chk_wrap.setChecked(bool(t.get("word_wrap", True)))
        self.chk_escape.setChecked(bool(t.get("escape_seq", False)))
        self.cmb_eol.setCurrentIndex(max(0, self.cmb_eol.findData(t.get("line_ending", "CRLF"))))
        self.cmb_chk.setCurrentIndex(max(0, self.cmb_chk.findData(t.get("checksum", "none"))))
        self._apply_wrap()
        for item in t.get("tx_history", []):
            self.cmb_hist.addItem(item)

    def _bind_signals(self) -> None:
        self.transport.data_received.connect(self._on_rx)
        self.transport.data_sent.connect(self._on_tx)
        self.transport.log_message.connect(self._on_sys)

        self.cmb_rx_mode.currentTextChanged.connect(self._rerender_all)
        self.cmb_enc.currentTextChanged.connect(self._rerender_all)
        self.chk_ts.toggled.connect(self._rerender_all)
        self.chk_dir.toggled.connect(self._rerender_all)
        self.ed_filter.textChanged.connect(self._rerender_all)
        self.chk_regex.toggled.connect(self._rerender_all)
        self.chk_wrap.toggled.connect(self._apply_wrap)
        self.btn_pause.toggled.connect(self._toggle_pause)
        self.btn_clear.clicked.connect(self.clear_log)
        self.btn_export.clicked.connect(self.export_log)

        self.ed_tx.textChanged.connect(self._update_preview)
        self.cmb_tx_mode.currentTextChanged.connect(self._update_preview)
        self.cmb_eol.currentIndexChanged.connect(self._update_preview)
        self.cmb_chk.currentIndexChanged.connect(self._update_preview)
        self.chk_escape.toggled.connect(self._update_preview)
        self.btn_send.clicked.connect(self.send_current_input)
        self.btn_send_file.clicked.connect(self._send_file_dialog)
        self.chk_cyclic.toggled.connect(self._toggle_cyclic)
        self.sp_cyclic.valueChanged.connect(lambda v: self._cyclic_timer.setInterval(v))
        self.cmb_hist.activated.connect(self._pick_history)

    def _apply_wrap(self) -> None:
        mode = QPlainTextEdit.LineWrapMode.WidgetWidth if self.chk_wrap.isChecked() else QPlainTextEdit.LineWrapMode.NoWrap
        self.txt_log.setLineWrapMode(mode)

    def _toggle_pause(self, paused: bool) -> None:
        self._paused = paused
        self.btn_pause.setText(tr("term.resume") if paused else tr("term.pause"))
        if not paused:
            self._rerender_all()

    def _on_rx(self, data: bytes, meta: dict) -> None:
        rec = ("RX", data, meta.get("ts", time.time()), meta.get("source", ""))
        self._records.append(rec)
        if not self._paused:
            self._pending.append(rec)
        self.frame_logged.emit()

    def _on_tx(self, data: bytes, meta: dict) -> None:
        rec = ("TX", data, meta.get("ts", time.time()), meta.get("source", ""))
        self._records.append(rec)
        if not self._paused:
            self._pending.append(rec)
        self.frame_logged.emit()

    def _on_sys(self, level: str, msg: str) -> None:
        tag = "ERR" if level == "err" else "SYS"
        rec = (tag, msg.encode("utf-8", errors="replace"), time.time(), "")
        self._records.append(rec)
        if not self._paused:
            self._pending.append(rec)

    def _format_record(self, rec: tuple[str, bytes, float, str]) -> str:
        kind, data, ts, source = rec
        parts = []
        if self.chk_ts.isChecked():
            t_str = time.strftime("%H:%M:%S", time.localtime(ts))
            ms = int((ts - int(ts)) * 1000)
            parts.append(f"[{t_str}.{ms:03d}]")
        if self.chk_dir.isChecked():
            src = f"({source})" if source else ""
            parts.append(f"[{kind}{src}]")

        mode = self.cmb_rx_mode.currentText()
        enc = self.cmb_enc.currentText()
        if kind in ("SYS", "ERR"):
            body = data.decode("utf-8", errors="replace")
        elif mode == "HEX":
            body = format_hex(data)
        elif mode == "HexDump":
            body = "\n" + format_hexdump(data)
        else:
            body = data.decode(enc, errors="replace").rstrip("\r\n")
        return (" ".join(parts) + (" " if parts else "") + body)

    def _matches_filter(self, line: str) -> bool:
        flt = self.ed_filter.text().strip()
        if not flt:
            return True
        if self.chk_regex.isChecked():
            try:
                return bool(re.search(flt, line, re.IGNORECASE))
            except re.error:
                return True
        return flt.lower() in line.lower()

    def _append_colored_line(self, kind: str, line: str) -> None:
        color_key = {"RX": "rx", "TX": "tx", "SYS": "sys", "ERR": "err"}.get(kind, "text")
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(self._theme.get(color_key, "#E6EEF8")))
        cursor = self.txt_log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(line + "\n", fmt)

    def _flush_pending(self) -> None:
        if not self._pending or self._paused:
            return
        self.txt_log.setUpdatesEnabled(False)
        for _ in range(min(len(self._pending), 250)):
            rec = self._pending.popleft()
            line = self._format_record(rec)
            if self._matches_filter(line):
                self._append_colored_line(rec[0], line)
        self.txt_log.setUpdatesEnabled(True)
        if self.chk_scroll.isChecked():
            sb = self.txt_log.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _rerender_all(self) -> None:
        self.txt_log.setUpdatesEnabled(False)
        self.txt_log.clear()
        for rec in self._records:
            line = self._format_record(rec)
            if self._matches_filter(line):
                self._append_colored_line(rec[0], line)
        self.txt_log.setUpdatesEnabled(True)
        if self.chk_scroll.isChecked():
            sb = self.txt_log.verticalScrollBar()
            sb.setValue(sb.maximum())

    def clear_log(self) -> None:
        self._records.clear()
        self._pending.clear()
        self.txt_log.clear()

    def export_log(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("term.export"), "terminal_log.txt", "Text (*.txt);;CSV (*.csv);;Binary (*.bin)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() == ".bin":
            p.write_bytes(b"".join(r[1] for r in self._records if r[0] == "RX"))
        elif p.suffix.lower() == ".csv":
            lines = ["timestamp,direction,source,hex,text"]
            for kind, data, ts, src in self._records:
                txt = data.decode("utf-8", errors="replace").replace('"', '""').replace("\n", "\\n").replace("\r", "")
                lines.append(f'{ts:.3f},{kind},"{src}","{format_hex(data)}","{txt}"')
            p.write_text("\n".join(lines), encoding="utf-8-sig")
        else:
            p.write_text(self.txt_log.toPlainText(), encoding="utf-8")

    def _update_preview(self) -> None:
        txt = self.ed_tx.toPlainText()
        try:
            raw = build_tx_payload(
                txt,
                self.cmb_tx_mode.currentText(),
                self.cmb_eol.currentData() or "NONE",
                self.cmb_chk.currentData() or "none",
                self.cmb_enc.currentText(),
                self.chk_escape.isChecked(),
            )
            self.lbl_preview.setText(tr("term.preview", n=len(raw)))
        except ValueError:
            self.lbl_preview.setText(tr("msg.invalid_hex"))

    def send_current_input(self) -> None:
        if not self.transport.is_connected:
            self.chk_cyclic.setChecked(False)
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return
        txt = self.ed_tx.toPlainText()
        if not txt and self.cmb_eol.currentData() == "NONE":
            return
        try:
            raw = build_tx_payload(
                txt,
                self.cmb_tx_mode.currentText(),
                self.cmb_eol.currentData() or "NONE",
                self.cmb_chk.currentData() or "none",
                self.cmb_enc.currentText(),
                self.chk_escape.isChecked(),
            )
        except ValueError:
            self.chk_cyclic.setChecked(False)
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.invalid_hex"))
            return

        if raw and self.transport.send_data(raw, self._target_fn()):
            if txt.strip():
                self._push_history(txt.strip())

    def _push_history(self, txt: str) -> None:
        hist = self.config.get("terminal.tx_history", [])
        if txt in hist:
            hist.remove(txt)
        hist.insert(0, txt)
        hist = hist[:30]
        self.config.set("terminal.tx_history", hist)
        self.cmb_hist.blockSignals(True)
        self.cmb_hist.clear()
        self.cmb_hist.addItems(hist)
        self.cmb_hist.blockSignals(False)

    def _pick_history(self, idx: int) -> None:
        if idx >= 0:
            self.ed_tx.setPlainText(self.cmb_hist.itemText(idx))

    def _toggle_cyclic(self, enabled: bool) -> None:
        if enabled:
            if not self.transport.is_connected:
                self.chk_cyclic.setChecked(False)
                QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
                return
            self._cyclic_timer.setInterval(self.sp_cyclic.value())
            self._cyclic_timer.start()
        else:
            self._cyclic_timer.stop()

    def _send_file_dialog(self) -> None:
        if not self.transport.is_connected:
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("term.send_file"))
        if not path:
            return
        raw = Path(path).read_bytes()
        if not raw:
            return
        chunk = 512
        self._file_chunks = [raw[i : i + chunk] for i in range(0, len(raw), chunk)]
        self._file_idx = 0
        self.prog_file.setMaximum(len(self._file_chunks))
        self.prog_file.setValue(0)
        self.prog_file.setVisible(True)
        self._file_timer.start()

    def _send_next_file_chunk(self) -> None:
        if self._file_idx >= len(self._file_chunks) or not self.transport.is_connected:
            self._file_timer.stop()
            self.prog_file.setVisible(False)
            return
        self.transport.send_data(self._file_chunks[self._file_idx], self._target_fn())
        self._file_idx += 1
        self.prog_file.setValue(self._file_idx)

    def set_max_lines(self, max_lines: int) -> None:
        self.txt_log.setMaximumBlockCount(max_lines)
        self._records = deque(self._records, maxlen=max_lines)

    def save_config(self) -> None:
        self.config.set("terminal.rx_mode", self.cmb_rx_mode.currentText())
        self.config.set("terminal.tx_mode", self.cmb_tx_mode.currentText())
        self.config.set("terminal.encoding", self.cmb_enc.currentText())
        self.config.set("terminal.timestamp", self.chk_ts.isChecked())
        self.config.set("terminal.show_dir", self.chk_dir.isChecked())
        self.config.set("terminal.auto_scroll", self.chk_scroll.isChecked())
        self.config.set("terminal.word_wrap", self.chk_wrap.isChecked())
        self.config.set("terminal.escape_seq", self.chk_escape.isChecked())
        self.config.set("terminal.line_ending", self.cmb_eol.currentData())
        self.config.set("terminal.checksum", self.cmb_chk.currentData())

    def retranslate_ui(self) -> None:
        self.lbl_rx_mode.setText(tr("term.rx_mode"))
        self.lbl_enc.setText(tr("term.encoding"))
        self.chk_ts.setText(tr("term.timestamp"))
        self.chk_dir.setText(tr("term.show_dir"))
        self.chk_scroll.setText(tr("term.autoscroll"))
        self.chk_wrap.setText(tr("term.wrap"))
        self.btn_pause.setText(tr("term.resume") if self._paused else tr("term.pause"))
        self.ed_filter.setPlaceholderText(tr("term.filter"))
        self.chk_regex.setText(tr("term.regex"))
        self.btn_clear.setText(tr("term.clear"))
        self.btn_export.setText(tr("term.export"))
        self.lbl_tx_mode.setText(tr("term.tx_mode"))
        self.chk_escape.setText(tr("term.escape"))
        self.lbl_eol.setText(tr("term.eol"))
        self.lbl_chk.setText(tr("term.checksum"))
        self.chk_cyclic.setText(tr("term.cyclic"))
        self.lbl_ms.setText(tr("term.ms"))
        self.lbl_hist.setText(tr("term.history"))
        self.btn_send_file.setText(tr("term.send_file"))
        self.btn_send.setText(tr("term.send"))
        self.ed_tx.setPlaceholderText(tr("term.placeholder"))
        self._update_preview()

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        self._theme = theme
        self._scale = scale
        self.btn_send.setIcon(make_icon("send", theme["accent_text"], int(16 * scale)))
        self._rerender_all()
