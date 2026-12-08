import json
import re
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import (
    CHECKSUM_APPEND_OPTIONS,
    ConfigManager,
    TransportManager,
    format_hex,
    parse_hex_string,
    tr,
)
from ui.flow_layout import FlowLayout
from ui.pages.terminal_page import build_tx_payload


class PresetDialog(QDialog):
    def __init__(self, item: dict | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumWidth(420)
        d = item or {"name": "", "group": "LoRa AT", "mode": "ASCII", "payload": "", "eol": "CRLF", "checksum": "none", "delay_ms": 200, "expect": ""}
        form = QFormLayout(self)

        self.ed_name = QLineEdit(d.get("name", ""))
        self.ed_group = QLineEdit(d.get("group", "LoRa AT"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["ASCII", "HEX"])
        self.cmb_mode.setCurrentText(d.get("mode", "ASCII"))
        self.ed_payload = QLineEdit(d.get("payload", ""))
        self.ed_payload.setProperty("mono", "true")
        self.cmb_eol = QComboBox()
        for code in ("NONE", "CRLF", "LF", "CR"):
            self.cmb_eol.addItem(code, code)
        self.cmb_eol.setCurrentText(d.get("eol", "CRLF"))
        self.cmb_chk = QComboBox()
        for c in CHECKSUM_APPEND_OPTIONS:
            self.cmb_chk.addItem(c, c)
        self.cmb_chk.setCurrentText(d.get("checksum", "none"))
        self.sp_delay = QSpinBox()
        self.sp_delay.setRange(20, 60000)
        self.sp_delay.setValue(int(d.get("delay_ms", 200)))
        self.ed_expect = QLineEdit(d.get("expect", ""))

        form.addRow(tr("cmd.col.name"), self.ed_name)
        form.addRow(tr("cmd.col.group"), self.ed_group)
        form.addRow(tr("cmd.col.mode"), self.cmb_mode)
        form.addRow(tr("cmd.col.payload"), self.ed_payload)
        form.addRow(tr("cmd.col.eol"), self.cmb_eol)
        form.addRow(tr("cmd.col.chk"), self.cmb_chk)
        form.addRow(tr("cmd.col.delay"), self.sp_delay)
        form.addRow(tr("cmd.col.expect"), self.ed_expect)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

    def get_data(self) -> dict:
        return {
            "name": self.ed_name.text().strip() or "Command",
            "group": self.ed_group.text().strip() or "Default",
            "mode": self.cmb_mode.currentText(),
            "payload": self.ed_payload.text(),
            "eol": self.cmb_eol.currentData() or "NONE",
            "checksum": self.cmb_chk.currentData() or "none",
            "delay_ms": self.sp_delay.value(),
            "expect": self.ed_expect.text().strip(),
        }


class CommandsPage(QWidget):
    def __init__(self, transport: TransportManager, config: ConfigManager, target_fn, parent: QWidget | None = None):
        super().__init__(parent)
        self.transport = transport
        self.config = config
        self._target_fn = target_fn
        self._presets: list[dict] = list(config.get("presets", []))
        self._rules: list[dict] = list(config.get("auto_replies", []))
        self._seq_queue: list[int] = []
        self._seq_pos = 0
        self._seq_loops_left = 0
        self._seq_running = False
        self._waiting_expect = ""
        self._expect_matched = False

        self._build_ui()
        self._reload_presets_table()
        self._reload_rules_table()
        self._bind_signals()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # Tab 1: Presets & Sequence
        p_tab = QWidget()
        play = QVBoxLayout(p_tab)
        play.setSpacing(6)

        top = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.lbl_group = QLabel()
        self.cmb_group = QComboBox()
        self.btn_add = QPushButton()
        self.btn_edit = QPushButton()
        self.btn_dup = QPushButton()
        self.btn_del = QPushButton()
        self.btn_up = QPushButton()
        self.btn_down = QPushButton()
        self.btn_imp = QPushButton()
        self.btn_exp = QPushButton()
        for w in (
            self.lbl_group, self.cmb_group, self.btn_add, self.btn_edit,
            self.btn_dup, self.btn_del, self.btn_up, self.btn_down, self.btn_imp, self.btn_exp,
        ):
            top.addWidget(w)
        play.addLayout(top)

        self.tbl_presets = QTableWidget(0, 10)
        self.tbl_presets.verticalHeader().setVisible(False)
        self.tbl_presets.setAlternatingRowColors(True)
        self.tbl_presets.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_presets.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_presets.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        play.addWidget(self.tbl_presets, 1)

        seq_bar = FlowLayout(margin=0, h_spacing=8, v_spacing=4)
        self.lbl_loop = QLabel()
        self.sp_loop = QSpinBox()
        self.sp_loop.setRange(0, 9999)
        self.sp_loop.setValue(1)
        self.btn_seq_start = QPushButton()
        self.btn_seq_start.setProperty("variant", "primary")
        self.btn_seq_stop = QPushButton()
        self.btn_seq_stop.setProperty("variant", "danger")
        self.btn_seq_stop.setEnabled(False)
        self.prog_seq = QProgressBar()
        self.prog_seq.setMinimumWidth(140)
        self.prog_seq.setValue(0)
        for w in (self.lbl_loop, self.sp_loop, self.btn_seq_start, self.btn_seq_stop, self.prog_seq):
            seq_bar.addWidget(w)
        play.addLayout(seq_bar)
        self.tabs.addTab(p_tab, "")

        # Tab 2: Auto Reply
        r_tab = QWidget()
        rlay = QVBoxLayout(r_tab)
        rlay.setSpacing(6)
        rtop = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.btn_ar_add = QPushButton()
        self.btn_ar_del = QPushButton()
        self.btn_ar_reset = QPushButton()
        for w in (self.btn_ar_add, self.btn_ar_del, self.btn_ar_reset):
            rtop.addWidget(w)
        rlay.addLayout(rtop)

        self.tbl_rules = QTableWidget(0, 8)
        self.tbl_rules.verticalHeader().setVisible(False)
        self.tbl_rules.setAlternatingRowColors(True)
        self.tbl_rules.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_rules.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tbl_rules.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        rlay.addWidget(self.tbl_rules, 1)
        self.tabs.addTab(r_tab, "")

        self._seq_timer = QTimer(self)
        self._seq_timer.setSingleShot(True)
        self._seq_timer.timeout.connect(self._step_sequence)

    def _bind_signals(self) -> None:
        self.cmb_group.currentIndexChanged.connect(self._apply_group_filter)
        self.btn_add.clicked.connect(self._add_preset)
        self.btn_edit.clicked.connect(self._edit_preset)
        self.btn_dup.clicked.connect(self._dup_preset)
        self.btn_del.clicked.connect(self._del_preset)
        self.btn_up.clicked.connect(lambda: self._move_preset(-1))
        self.btn_down.clicked.connect(lambda: self._move_preset(1))
        self.btn_imp.clicked.connect(self._import_presets)
        self.btn_exp.clicked.connect(self._export_presets)
        self.btn_seq_start.clicked.connect(self._start_sequence)
        self.btn_seq_stop.clicked.connect(self._stop_sequence)

        self.btn_ar_add.clicked.connect(self._add_rule)
        self.btn_ar_del.clicked.connect(self._del_rule)
        self.btn_ar_reset.clicked.connect(self._reset_hits)
        self.tbl_rules.cellChanged.connect(self._sync_rules_from_table)

        self.transport.data_received.connect(self._on_rx_data)

    def _refresh_groups(self) -> None:
        cur = self.cmb_group.currentData() or "__ALL__"
        groups = sorted({p.get("group", "Default") for p in self._presets})
        self.cmb_group.blockSignals(True)
        self.cmb_group.clear()
        self.cmb_group.addItem(tr("cmd.all_groups"), "__ALL__")
        for g in groups:
            self.cmb_group.addItem(g, g)
        idx = self.cmb_group.findData(cur)
        self.cmb_group.setCurrentIndex(max(0, idx))
        self.cmb_group.blockSignals(False)

    def _reload_presets_table(self) -> None:
        self._refresh_groups()
        self.tbl_presets.setRowCount(0)
        for idx, p in enumerate(self._presets):
            row = self.tbl_presets.rowCount()
            self.tbl_presets.insertRow(row)

            chk = QCheckBox()
            chk.setChecked(True)
            wrap = QWidget()
            wlay = QHBoxLayout(wrap)
            wlay.setContentsMargins(4, 0, 4, 0)
            wlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            wlay.addWidget(chk)
            self.tbl_presets.setCellWidget(row, 0, wrap)

            self.tbl_presets.setItem(row, 1, QTableWidgetItem(p.get("name", "")))
            self.tbl_presets.setItem(row, 2, QTableWidgetItem(p.get("group", "")))
            self.tbl_presets.setItem(row, 3, QTableWidgetItem(p.get("mode", "ASCII")))
            self.tbl_presets.setItem(row, 4, QTableWidgetItem(p.get("payload", "")))
            self.tbl_presets.setItem(row, 5, QTableWidgetItem(p.get("eol", "NONE")))
            self.tbl_presets.setItem(row, 6, QTableWidgetItem(p.get("checksum", "none")))
            self.tbl_presets.setItem(row, 7, QTableWidgetItem(str(p.get("delay_ms", 200))))
            self.tbl_presets.setItem(row, 8, QTableWidgetItem(p.get("expect", "")))

            btn = QPushButton(tr("cmd.send_btn"))
            btn.clicked.connect(lambda _, r=idx: self._send_preset_row(r))
            self.tbl_presets.setCellWidget(row, 9, btn)

        self._apply_group_filter()

    def _apply_group_filter(self) -> None:
        grp = self.cmb_group.currentData() or "__ALL__"
        for row, p in enumerate(self._presets):
            hide = grp != "__ALL__" and p.get("group", "") != grp
            self.tbl_presets.setRowHidden(row, hide)

    def _send_preset_row(self, idx: int) -> bool:
        if idx < 0 or idx >= len(self._presets):
            return False
        if not self.transport.is_connected:
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return False
        p = self._presets[idx]
        try:
            raw = build_tx_payload(
                p.get("payload", ""),
                p.get("mode", "ASCII"),
                p.get("eol", "NONE"),
                p.get("checksum", "none"),
                "utf-8",
                True,
            )
        except ValueError:
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.invalid_hex"))
            return False
        return self.transport.send_data(raw, self._target_fn())

    def _add_preset(self) -> None:
        dlg = PresetDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._presets.append(dlg.get_data())
            self.save_config()
            self._reload_presets_table()

    def _edit_preset(self) -> None:
        row = self.tbl_presets.currentRow()
        if row < 0:
            return
        dlg = PresetDialog(self._presets[row], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._presets[row] = dlg.get_data()
            self.save_config()
            self._reload_presets_table()

    def _dup_preset(self) -> None:
        row = self.tbl_presets.currentRow()
        if row < 0:
            return
        copy_item = dict(self._presets[row])
        copy_item["name"] = copy_item["name"] + " (Copy)"
        self._presets.insert(row + 1, copy_item)
        self.save_config()
        self._reload_presets_table()

    def _del_preset(self) -> None:
        row = self.tbl_presets.currentRow()
        if row < 0:
            return
        self._presets.pop(row)
        self.save_config()
        self._reload_presets_table()

    def _move_preset(self, delta: int) -> None:
        row = self.tbl_presets.currentRow()
        nxt = row + delta
        if row < 0 or nxt < 0 or nxt >= len(self._presets):
            return
        self._presets[row], self._presets[nxt] = self._presets[nxt], self._presets[row]
        self.save_config()
        self._reload_presets_table()
        self.tbl_presets.selectRow(nxt)

    def _import_presets(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("cmd.import"), "", "JSON (*.json)")
        if not path:
            return
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            self._presets = loaded
            self.save_config()
            self._reload_presets_table()

    def _export_presets(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("cmd.export"), "presets.json", "JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(self._presets, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- Sequence Runner ---
    def _start_sequence(self) -> None:
        if not self.transport.is_connected:
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return
        selected = []
        for row in range(self.tbl_presets.rowCount()):
            if self.tbl_presets.isRowHidden(row):
                continue
            wrap = self.tbl_presets.cellWidget(row, 0)
            chk = wrap.findChild(QCheckBox) if wrap else None
            if chk and chk.isChecked():
                selected.append(row)
        if not selected:
            return
        self._seq_queue = selected
        self._seq_pos = 0
        self._seq_loops_left = self.sp_loop.value()
        self._seq_running = True
        self.btn_seq_start.setEnabled(False)
        self.btn_seq_stop.setEnabled(True)
        self.prog_seq.setMaximum(len(selected))
        self.prog_seq.setValue(0)
        self._run_seq_item()

    def _run_seq_item(self) -> None:
        if not self._seq_running or not self.transport.is_connected:
            self._stop_sequence()
            return
        if self._seq_pos >= len(self._seq_queue):
            if self._seq_loops_left == 0:
                self._seq_pos = 0
            elif self._seq_loops_left > 1:
                self._seq_loops_left -= 1
                self._seq_pos = 0
            else:
                self._stop_sequence()
                return
        idx = self._seq_queue[self._seq_pos]
        p = self._presets[idx]
        self._waiting_expect = p.get("expect", "").strip()
        self._expect_matched = not bool(self._waiting_expect)
        self._send_preset_row(idx)
        self.prog_seq.setValue(self._seq_pos + 1)
        self._seq_timer.start(max(20, int(p.get("delay_ms", 200))))

    def _step_sequence(self) -> None:
        if not self._seq_running:
            return
        idx = self._seq_queue[self._seq_pos]
        if self._waiting_expect and not self._expect_matched:
            self.transport.log_message.emit("err", f"Sequence step [{self._presets[idx]['name']}] timeout waiting '{self._waiting_expect}'")
        self._seq_pos += 1
        self._run_seq_item()

    def _stop_sequence(self) -> None:
        self._seq_running = False
        self._seq_timer.stop()
        self._waiting_expect = ""
        self.btn_seq_start.setEnabled(True)
        self.btn_seq_stop.setEnabled(False)

    # --- Auto-Reply Rules ---
    def _reload_rules_table(self) -> None:
        self.tbl_rules.blockSignals(True)
        self.tbl_rules.setRowCount(0)
        for idx, r in enumerate(self._rules):
            row = self.tbl_rules.rowCount()
            self.tbl_rules.insertRow(row)

            chk_en = QCheckBox()
            chk_en.setChecked(bool(r.get("enabled", False)))
            chk_en.toggled.connect(lambda v, i=idx: self._set_rule_field(i, "enabled", v))
            w_en = QWidget()
            l_en = QHBoxLayout(w_en)
            l_en.setContentsMargins(4, 0, 4, 0)
            l_en.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l_en.addWidget(chk_en)
            self.tbl_rules.setCellWidget(row, 0, w_en)

            self.tbl_rules.setItem(row, 1, QTableWidgetItem(r.get("name", "")))

            cmb_m = QComboBox()
            cmb_m.addItems(["contains", "regex", "hex"])
            cmb_m.setCurrentText(r.get("match_mode", "contains"))
            cmb_m.currentTextChanged.connect(lambda v, i=idx: self._set_rule_field(i, "match_mode", v))
            self.tbl_rules.setCellWidget(row, 2, cmb_m)

            self.tbl_rules.setItem(row, 3, QTableWidgetItem(r.get("pattern", "")))
            self.tbl_rules.setItem(row, 4, QTableWidgetItem(r.get("reply", "")))

            chk_hex = QCheckBox()
            chk_hex.setChecked(bool(r.get("is_hex", False)))
            chk_hex.toggled.connect(lambda v, i=idx: self._set_rule_field(i, "is_hex", v))
            w_hx = QWidget()
            l_hx = QHBoxLayout(w_hx)
            l_hx.setContentsMargins(4, 0, 4, 0)
            l_hx.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l_hx.addWidget(chk_hex)
            self.tbl_rules.setCellWidget(row, 5, w_hx)

            self.tbl_rules.setItem(row, 6, QTableWidgetItem(str(r.get("delay_ms", 20))))
            hit_item = QTableWidgetItem(str(r.get("hits", 0)))
            hit_item.setFlags(hit_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl_rules.setItem(row, 7, hit_item)
        self.tbl_rules.blockSignals(False)

    def _set_rule_field(self, idx: int, key: str, val) -> None:
        if 0 <= idx < len(self._rules):
            self._rules[idx][key] = val
            self.save_config()

    def _sync_rules_from_table(self, row: int, col: int) -> None:
        if row < 0 or row >= len(self._rules):
            return
        item = self.tbl_rules.item(row, col)
        if not item:
            return
        if col == 1:
            self._rules[row]["name"] = item.text()
        elif col == 3:
            self._rules[row]["pattern"] = item.text()
        elif col == 4:
            self._rules[row]["reply"] = item.text()
        elif col == 6:
            try:
                self._rules[row]["delay_ms"] = max(0, int(item.text()))
            except ValueError:
                pass
        self.save_config()

    def _add_rule(self) -> None:
        self._rules.append({"enabled": True, "name": "New Rule", "match_mode": "contains", "pattern": "HELLO", "reply": "ACK", "is_hex": False, "delay_ms": 20, "hits": 0})
        self.save_config()
        self._reload_rules_table()

    def _del_rule(self) -> None:
        row = self.tbl_rules.currentRow()
        if row >= 0:
            self._rules.pop(row)
            self.save_config()
            self._reload_rules_table()

    def _reset_hits(self) -> None:
        for r in self._rules:
            r["hits"] = 0
        self.save_config()
        self._reload_rules_table()

    def _on_rx_data(self, data: bytes, meta: dict) -> None:
        text = data.decode("utf-8", errors="ignore")
        if self._seq_running and self._waiting_expect and self._waiting_expect in text:
            self._expect_matched = True

        hex_str = format_hex(data)
        for idx, r in enumerate(self._rules):
            if not r.get("enabled"):
                continue
            pat = r.get("pattern", "")
            if not pat:
                continue
            mode = r.get("match_mode", "contains")
            matched = False
            if mode == "contains":
                matched = pat in text
            elif mode == "regex":
                try:
                    matched = bool(re.search(pat, text))
                except re.error:
                    matched = False
            elif mode == "hex":
                try:
                    matched = format_hex(parse_hex_string(pat)) in hex_str
                except ValueError:
                    matched = False
            if matched:
                r["hits"] = int(r.get("hits", 0)) + 1
                if idx < self.tbl_rules.rowCount():
                    self.tbl_rules.blockSignals(True)
                    self.tbl_rules.item(idx, 7).setText(str(r["hits"]))
                    self.tbl_rules.blockSignals(False)
                delay = max(0, int(r.get("delay_ms", 20)))
                reply_txt = r.get("reply", "")
                is_hex = bool(r.get("is_hex", False))
                QTimer.singleShot(delay, lambda t=reply_txt, hx=is_hex: self._dispatch_auto_reply(t, hx))

    def _dispatch_auto_reply(self, reply_txt: str, is_hex: bool) -> None:
        if not self.transport.is_connected or not reply_txt:
            return
        try:
            raw = parse_hex_string(reply_txt) if is_hex else (reply_txt + "\r\n").encode("utf-8")
            self.transport.send_data(raw, self._target_fn())
        except ValueError:
            pass

    def save_config(self) -> None:
        self.config.set("presets", self._presets)
        self.config.set("auto_replies", self._rules)

    def retranslate_ui(self) -> None:
        self.tabs.setTabText(0, tr("cmd.tab.presets"))
        self.tabs.setTabText(1, tr("cmd.tab.autoreply"))
        self.lbl_group.setText(tr("cmd.group"))
        self.btn_add.setText(tr("cmd.add"))
        self.btn_edit.setText(tr("cmd.edit"))
        self.btn_dup.setText(tr("cmd.dup"))
        self.btn_del.setText(tr("cmd.del"))
        self.btn_up.setText(tr("cmd.up"))
        self.btn_down.setText(tr("cmd.down"))
        self.btn_imp.setText(tr("cmd.import"))
        self.btn_exp.setText(tr("cmd.export"))
        self.lbl_loop.setText(tr("cmd.seq.loop"))
        self.btn_seq_start.setText(tr("cmd.seq.start"))
        self.btn_seq_stop.setText(tr("cmd.seq.stop"))
        self.tbl_presets.setHorizontalHeaderLabels([
            tr("cmd.col.sel"), tr("cmd.col.name"), tr("cmd.col.group"), tr("cmd.col.mode"),
            tr("cmd.col.payload"), tr("cmd.col.eol"), tr("cmd.col.chk"),
            tr("cmd.col.delay"), tr("cmd.col.expect"), tr("cmd.col.action"),
        ])
        for row in range(self.tbl_presets.rowCount()):
            btn = self.tbl_presets.cellWidget(row, 9)
            if isinstance(btn, QPushButton):
                btn.setText(tr("cmd.send_btn"))
        if self.cmb_group.count() > 0:
            self.cmb_group.setItemText(0, tr("cmd.all_groups"))

        self.btn_ar_add.setText(tr("cmd.ar.add"))
        self.btn_ar_del.setText(tr("cmd.ar.del"))
        self.btn_ar_reset.setText(tr("cmd.ar.reset_hits"))
        self.tbl_rules.setHorizontalHeaderLabels([
            tr("cmd.ar.en"), tr("cmd.col.name"), tr("cmd.ar.match"),
            tr("cmd.ar.pattern"), tr("cmd.ar.reply"), tr("cmd.ar.hex"),
            tr("cmd.col.delay"), tr("cmd.ar.hits"),
        ])

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        pass
