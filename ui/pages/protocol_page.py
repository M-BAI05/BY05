import csv
import json
import time

import paho.mqtt.client as mqtt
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
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import (
    ConfigManager,
    TelemetryParser,
    TransportManager,
    build_rtu_request,
    format_hex,
    parse_rtu_response,
    tr,
)
from core.modbus import MODBUS_FUNCTIONS
from ui.flow_layout import FlowLayout


class ProtocolPage(QWidget):
    def __init__(self, transport: TransportManager, config: ConfigManager, target_fn, parent: QWidget | None = None):
        super().__init__(parent)
        self.transport = transport
        self.config = config
        self._target_fn = target_fn
        self._theme: dict[str, str] = {"ok": "#4ADE80", "err": "#F87171", "text": "#E6EEF8"}
        self._parser = TelemetryParser(mode="auto")
        self._nodes: dict[str, dict] = {}
        self._total_pkts = 0
        self._last_mb_start = 0
        self._mb_buf = bytearray()

        self._bridge_client: mqtt.Client | None = None
        self._bridge_connected = False

        self._build_ui()
        self._load_config()
        self._bind_signals()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # --- Tab 1: LoRa Multi-Node Dashboard ---
        lora_w = QWidget()
        llay = QVBoxLayout(lora_w)
        llay.setSpacing(8)

        # KPI cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.lbl_kpi_total_t, self.lbl_kpi_total_v, c1 = self._make_kpi_card()
        self.lbl_kpi_on_t, self.lbl_kpi_on_v, c2 = self._make_kpi_card()
        self.lbl_kpi_pkt_t, self.lbl_kpi_pkt_v, c3 = self._make_kpi_card()
        self.lbl_kpi_rssi_t, self.lbl_kpi_rssi_v, c4 = self._make_kpi_card()
        for c in (c1, c2, c3, c4):
            kpi_row.addWidget(c, 1)
        llay.addLayout(kpi_row)

        # Controls bar
        cbar = FlowLayout(margin=0, h_spacing=8, v_spacing=4)
        self.lbl_timeout = QLabel()
        self.sp_timeout = QSpinBox()
        self.sp_timeout.setRange(2, 600)
        self.sp_timeout.setValue(10)
        self.btn_lora_clear = QPushButton()
        self.btn_lora_export = QPushButton()

        self.lbl_bridge = QLabel()
        self.chk_bridge = QCheckBox()
        self.ed_bridge_host = QLineEdit("127.0.0.1")
        self.ed_bridge_host.setMaximumWidth(120)
        self.sp_bridge_port = QSpinBox()
        self.sp_bridge_port.setRange(1, 65535)
        self.sp_bridge_port.setValue(1883)
        self.ed_bridge_topic = QLineEdit("lora/bridge/telemetry")
        self.ed_bridge_topic.setMaximumWidth(150)

        for w in (
            self.lbl_timeout, self.sp_timeout, self.btn_lora_clear, self.btn_lora_export,
            self.lbl_bridge, self.chk_bridge, self.ed_bridge_host, self.sp_bridge_port, self.ed_bridge_topic,
        ):
            cbar.addWidget(w)
        llay.addLayout(cbar)

        self.tbl_nodes = QTableWidget(0, 7)
        self.tbl_nodes.verticalHeader().setVisible(False)
        self.tbl_nodes.setAlternatingRowColors(True)
        self.tbl_nodes.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_nodes.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_nodes.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        llay.addWidget(self.tbl_nodes, 1)

        # Downlink card
        dl_card = QFrame()
        dl_card.setProperty("card", "true")
        dl_lay = FlowLayout(dl_card, margin=8, h_spacing=8, v_spacing=4)
        self.lbl_dl = QLabel()
        self.lbl_dl.setStyleSheet("font-weight: 700;")
        self.lbl_dl_target = QLabel()
        self.cmb_dl_target = QComboBox()
        self.cmb_dl_target.setEditable(True)
        self.cmb_dl_target.setMinimumWidth(100)
        self.lbl_dl_cmd = QLabel()
        self.cmb_dl_cmd = QComboBox()
        self.cmb_dl_cmd.setEditable(True)
        self.cmb_dl_cmd.addItems(["AT+LED=ON", "AT+LED=OFF", "AT+INTERVAL=500", "AT+INTERVAL=1500", "AT+NODE?", "AT+CFG?"])
        self.cmb_dl_cmd.setMinimumWidth(160)
        self.btn_dl_send = QPushButton()
        self.btn_dl_send.setProperty("variant", "primary")
        for w in (self.lbl_dl, self.lbl_dl_target, self.cmb_dl_target, self.lbl_dl_cmd, self.cmb_dl_cmd, self.btn_dl_send):
            dl_lay.addWidget(w)
        llay.addWidget(dl_card)

        self.tabs.addTab(lora_w, "")

        # --- Tab 2: Modbus RTU Master ---
        mb_w = QWidget()
        mlay = QVBoxLayout(mb_w)
        mlay.setSpacing(8)

        mbar = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.lbl_mb_slave = QLabel()
        self.sp_mb_slave = QSpinBox()
        self.sp_mb_slave.setRange(1, 247)
        self.lbl_mb_func = QLabel()
        self.cmb_mb_func = QComboBox()
        self.cmb_mb_func.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_mb_func.setMinimumWidth(150)
        for code, desc in MODBUS_FUNCTIONS.items():
            self.cmb_mb_func.addItem(desc, code)
        self.cmb_mb_func.setCurrentIndex(2)
        self.lbl_mb_addr = QLabel()
        self.sp_mb_addr = QSpinBox()
        self.sp_mb_addr.setRange(0, 65535)
        self.lbl_mb_qty = QLabel()
        self.sp_mb_qty = QSpinBox()
        self.sp_mb_qty.setRange(1, 65535)
        self.sp_mb_qty.setValue(6)
        self.lbl_mb_multi = QLabel()
        self.ed_mb_multi = QLineEdit()
        self.ed_mb_multi.setPlaceholderText("100,200,300")
        self.ed_mb_multi.setMaximumWidth(120)
        self.btn_mb_send = QPushButton()
        self.btn_mb_send.setProperty("variant", "primary")
        self.chk_mb_poll = QCheckBox()
        self.sp_mb_poll = QSpinBox()
        self.sp_mb_poll.setRange(100, 60000)
        self.sp_mb_poll.setValue(1000)
        for w in (
            self.lbl_mb_slave, self.sp_mb_slave, self.lbl_mb_func, self.cmb_mb_func,
            self.lbl_mb_addr, self.sp_mb_addr, self.lbl_mb_qty, self.sp_mb_qty,
            self.lbl_mb_multi, self.ed_mb_multi, self.btn_mb_send, self.chk_mb_poll, self.sp_mb_poll,
        ):
            mbar.addWidget(w)
        mlay.addLayout(mbar)

        mprev = FlowLayout(margin=0, h_spacing=8, v_spacing=4)
        self.lbl_mb_preview_t = QLabel()
        self.ed_mb_preview = QLineEdit()
        self.ed_mb_preview.setReadOnly(True)
        self.ed_mb_preview.setProperty("mono", "true")
        self.ed_mb_preview.setMinimumWidth(180)
        self.lbl_mb_status_t = QLabel()
        self.lbl_mb_status_v = QLabel("-")
        mprev.addWidget(self.lbl_mb_preview_t)
        mprev.addWidget(self.ed_mb_preview)
        mprev.addWidget(self.lbl_mb_status_t)
        mprev.addWidget(self.lbl_mb_status_v)
        mlay.addLayout(mprev)

        self.tbl_mb = QTableWidget(0, 7)
        self.tbl_mb.verticalHeader().setVisible(False)
        self.tbl_mb.setAlternatingRowColors(True)
        self.tbl_mb.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        mlay.addWidget(self.tbl_mb, 1)

        self.tabs.addTab(mb_w, "")

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(1000)
        self._refresh_timer.timeout.connect(self._refresh_node_table)
        self._refresh_timer.start()

        self._mb_poll_timer = QTimer(self)
        self._mb_poll_timer.timeout.connect(self.send_modbus_request)

    def _make_kpi_card(self) -> tuple[QLabel, QLabel, QFrame]:
        card = QFrame()
        card.setProperty("card", "true")
        card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        t = QLabel()
        t.setProperty("muted", "true")
        v = QLabel("0")
        v.setProperty("kpi", "true")
        lay.addWidget(t)
        lay.addWidget(v)
        return t, v, card

    def _load_config(self) -> None:
        ld = self.config.get("lora_dashboard", {})
        self.sp_timeout.setValue(int(ld.get("offline_timeout_s", 10)))
        self.ed_bridge_host.setText(ld.get("bridge_broker", "127.0.0.1"))
        self.sp_bridge_port.setValue(int(ld.get("bridge_port", 1883)))
        self.ed_bridge_topic.setText(ld.get("bridge_topic", "lora/bridge/telemetry"))

        mb = self.config.get("modbus", {})
        self.sp_mb_slave.setValue(int(mb.get("slave", 1)))
        idx = self.cmb_mb_func.findData(int(mb.get("func", 3)))
        if idx >= 0:
            self.cmb_mb_func.setCurrentIndex(idx)
        self.sp_mb_addr.setValue(int(mb.get("start_addr", 0)))
        self.sp_mb_qty.setValue(int(mb.get("count", 6)))
        self.sp_mb_poll.setValue(int(mb.get("poll_ms", 1000)))
        self._update_modbus_preview()

    def _bind_signals(self) -> None:
        self.transport.data_received.connect(self._on_rx)
        self.btn_lora_clear.clicked.connect(self._clear_nodes)
        self.btn_lora_export.clicked.connect(self._export_nodes)
        self.btn_dl_send.clicked.connect(self._send_downlink)
        self.tbl_nodes.itemSelectionChanged.connect(self._sync_selected_node)
        self.chk_bridge.toggled.connect(self._toggle_bridge)

        for w in (self.sp_mb_slave, self.sp_mb_addr, self.sp_mb_qty):
            w.valueChanged.connect(self._update_modbus_preview)
        self.cmb_mb_func.currentIndexChanged.connect(self._update_modbus_preview)
        self.ed_mb_multi.textChanged.connect(self._update_modbus_preview)
        self.btn_mb_send.clicked.connect(self.send_modbus_request)
        self.chk_mb_poll.toggled.connect(self._toggle_mb_poll)
        self.sp_mb_poll.valueChanged.connect(lambda v: self._mb_poll_timer.setInterval(v))

    def _on_rx(self, data: bytes, meta: dict) -> None:
        # LoRa node telemetry extraction
        frames = self._parser.feed(data)
        for nums, node_rec in frames:
            if node_rec:
                nid = node_rec["_node_id"]
                now = time.time()
                entry = self._nodes.setdefault(nid, {"pkts": 0, "fields": {}, "rssi": None, "snr": None, "last_ts": now})
                entry["pkts"] += 1
                entry["last_ts"] = now
                if "rssi" in node_rec:
                    entry["rssi"] = node_rec["rssi"]
                if "snr" in node_rec:
                    entry["snr"] = node_rec["snr"]
                for k, v in node_rec.items():
                    if k not in ("_node_id", "node", "node_id", "id", "dev_id", "device", "rssi", "snr"):
                        entry["fields"][k] = v
                self._total_pkts += 1
                if self.cmb_dl_target.findText(nid) < 0:
                    self.cmb_dl_target.addItem(nid)
                if self._bridge_connected and self._bridge_client:
                    try:
                        payload = json.dumps({"node": nid, **entry["fields"], "rssi": entry["rssi"], "snr": entry["snr"]}, ensure_ascii=False)
                        self._bridge_client.publish(f"{self.ed_bridge_topic.text().strip()}/{nid}", payload)
                    except Exception:
                        pass
                self._refresh_node_table()

        # Modbus RTU inspection
        self._mb_buf.extend(data)
        if len(self._mb_buf) > 512:
            self._mb_buf = self._mb_buf[-256:]
        if len(self._mb_buf) >= 5:
            parsed = parse_rtu_response(bytes(self._mb_buf), self._last_mb_start)
            if parsed.get("crc_ok"):
                self._mb_buf.clear()
                self._render_modbus_response(parsed)

    def _refresh_node_table(self) -> None:
        now = time.time()
        timeout = self.sp_timeout.value()
        online_cnt = 0
        rssi_vals = []

        self.tbl_nodes.setRowCount(len(self._nodes))
        for row, (nid, info) in enumerate(sorted(self._nodes.items())):
            is_on = (now - info["last_ts"]) <= timeout
            if is_on:
                online_cnt += 1
            if isinstance(info["rssi"], (int, float)):
                rssi_vals.append(float(info["rssi"]))

            self.tbl_nodes.setItem(row, 0, QTableWidgetItem(nid))
            st_item = QTableWidgetItem(tr("proto.lora.online_tag") if is_on else tr("proto.lora.offline_tag"))
            st_item.setForeground(QColor(self._theme["ok"] if is_on else self._theme["err"]))
            self.tbl_nodes.setItem(row, 1, st_item)
            self.tbl_nodes.setItem(row, 2, QTableWidgetItem(f"{info['rssi']} dBm" if info["rssi"] is not None else "-"))
            self.tbl_nodes.setItem(row, 3, QTableWidgetItem(f"{info['snr']} dB" if info["snr"] is not None else "-"))
            self.tbl_nodes.setItem(row, 4, QTableWidgetItem(str(info["pkts"])))
            self.tbl_nodes.setItem(row, 5, QTableWidgetItem(time.strftime("%H:%M:%S", time.localtime(info["last_ts"]))))
            fields_str = " | ".join(f"{k}={v}" for k, v in info["fields"].items())
            self.tbl_nodes.setItem(row, 6, QTableWidgetItem(fields_str))

        self.lbl_kpi_total_v.setText(str(len(self._nodes)))
        self.lbl_kpi_on_v.setText(str(online_cnt))
        self.lbl_kpi_pkt_v.setText(str(self._total_pkts))
        self.lbl_kpi_rssi_v.setText(f"{sum(rssi_vals)/len(rssi_vals):.1f} dBm" if rssi_vals else "-")

    def _sync_selected_node(self) -> None:
        row = self.tbl_nodes.currentRow()
        if row >= 0 and self.tbl_nodes.item(row, 0):
            self.cmb_dl_target.setCurrentText(self.tbl_nodes.item(row, 0).text())

    def _send_downlink(self) -> None:
        if not self.transport.is_connected:
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return
        cmd = self.cmb_dl_cmd.currentText().strip()
        if not cmd:
            return
        self.transport.send_data((cmd + "\r\n").encode("utf-8"), self._target_fn())

    def _clear_nodes(self) -> None:
        self._nodes.clear()
        self._total_pkts = 0
        self._refresh_node_table()

    def _export_nodes(self) -> None:
        if not self._nodes:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("proto.lora.export"), "lora_nodes.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["node_id", "rssi", "snr", "packets", "last_seen", "telemetry"])
            for nid, info in sorted(self._nodes.items()):
                w.writerow([
                    nid, info["rssi"], info["snr"], info["pkts"],
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(info["last_ts"])),
                    json.dumps(info["fields"], ensure_ascii=False),
                ])

    def _toggle_bridge(self, enabled: bool) -> None:
        if not enabled:
            self.stop_bridge()
            return
        host = self.ed_bridge_host.text().strip() or "127.0.0.1"
        port = self.sp_bridge_port.value()
        try:
            cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="by05_bridge")
            cli.on_connect = lambda c, u, f, rc, p: setattr(self, "_bridge_connected", rc == 0)
            cli.connect_async(host, port, keepalive=30)
            cli.loop_start()
            self._bridge_client = cli
            self._bridge_connected = True
            self.transport.log_message.emit("sys", f"Cloud MQTT bridge started -> {host}:{port}")
        except Exception as exc:
            self.chk_bridge.setChecked(False)
            self.transport.log_message.emit("err", f"MQTT bridge error: {exc}")

    def stop_bridge(self) -> None:
        self._bridge_connected = False
        if self._bridge_client:
            try:
                self._bridge_client.loop_stop()
                self._bridge_client.disconnect()
            except Exception:
                pass
            self._bridge_client = None

    # --- Modbus ---
    def _build_current_modbus(self) -> bytes:
        func = int(self.cmb_mb_func.currentData() or 3)
        multi = None
        if func == 16 and self.ed_mb_multi.text().strip():
            multi = [int(x.strip(), 0) for x in self.ed_mb_multi.text().split(",") if x.strip()]
        return build_rtu_request(self.sp_mb_slave.value(), func, self.sp_mb_addr.value(), self.sp_mb_qty.value(), multi)

    def _update_modbus_preview(self) -> None:
        try:
            frame = self._build_current_modbus()
            self.ed_mb_preview.setText(format_hex(frame))
        except Exception as exc:
            self.ed_mb_preview.setText(str(exc))

    def send_modbus_request(self) -> None:
        if not self.transport.is_connected:
            self.chk_mb_poll.setChecked(False)
            QMessageBox.warning(self, tr("msg.warn"), tr("msg.not_connected"))
            return
        try:
            frame = self._build_current_modbus()
        except Exception as exc:
            QMessageBox.warning(self, tr("msg.err"), str(exc))
            return
        self._last_mb_start = self.sp_mb_addr.value()
        self._mb_buf.clear()
        self.transport.send_data(frame, self._target_fn())

    def _toggle_mb_poll(self, on: bool) -> None:
        if on:
            if not self.transport.is_connected:
                self.chk_mb_poll.setChecked(False)
                return
            self._mb_poll_timer.setInterval(self.sp_mb_poll.value())
            self._mb_poll_timer.start()
        else:
            self._mb_poll_timer.stop()

    def _render_modbus_response(self, res: dict) -> None:
        if not res.get("ok"):
            self.lbl_mb_status_v.setText(res.get("error", "ERR"))
            return
        self.lbl_mb_status_v.setText(f"CRC OK | Slave {res['slave']} FC 0x{res['func']:02X}")
        rows = res.get("rows", [])
        self.tbl_mb.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.tbl_mb.setItem(i, 0, QTableWidgetItem(str(r["addr"])))
            self.tbl_mb.setItem(i, 1, QTableWidgetItem(str(r["u16"])))
            self.tbl_mb.setItem(i, 2, QTableWidgetItem(str(r["i16"])))
            self.tbl_mb.setItem(i, 3, QTableWidgetItem(r["hex"]))
            self.tbl_mb.setItem(i, 4, QTableWidgetItem(r["bin"]))
            self.tbl_mb.setItem(i, 5, QTableWidgetItem(r["f32_be"]))
            self.tbl_mb.setItem(i, 6, QTableWidgetItem(r["f32_le"]))

    def set_offline_timeout(self, sec: int) -> None:
        self.sp_timeout.setValue(sec)

    def save_config(self) -> None:
        self.config.set("lora_dashboard.offline_timeout_s", self.sp_timeout.value())
        self.config.set("lora_dashboard.bridge_broker", self.ed_bridge_host.text())
        self.config.set("lora_dashboard.bridge_port", self.sp_bridge_port.value())
        self.config.set("lora_dashboard.bridge_topic", self.ed_bridge_topic.text())
        self.config.set("modbus.slave", self.sp_mb_slave.value())
        self.config.set("modbus.func", self.cmb_mb_func.currentData())
        self.config.set("modbus.start_addr", self.sp_mb_addr.value())
        self.config.set("modbus.count", self.sp_mb_qty.value())
        self.config.set("modbus.poll_ms", self.sp_mb_poll.value())

    def retranslate_ui(self) -> None:
        self.tabs.setTabText(0, tr("proto.tab.lora"))
        self.tabs.setTabText(1, tr("proto.tab.modbus"))
        self.lbl_kpi_total_t.setText(tr("proto.lora.total"))
        self.lbl_kpi_on_t.setText(tr("proto.lora.online"))
        self.lbl_kpi_pkt_t.setText(tr("proto.lora.pkts"))
        self.lbl_kpi_rssi_t.setText(tr("proto.lora.avgrssi"))
        self.lbl_timeout.setText(tr("proto.lora.timeout"))
        self.btn_lora_clear.setText(tr("proto.lora.clear"))
        self.btn_lora_export.setText(tr("proto.lora.export"))
        self.lbl_bridge.setText(tr("proto.lora.bridge"))
        self.chk_bridge.setText(tr("proto.lora.bridge_en"))
        self.lbl_dl.setText(tr("proto.lora.downlink"))
        self.lbl_dl_target.setText(tr("proto.lora.target"))
        self.lbl_dl_cmd.setText(tr("proto.lora.cmd"))
        self.btn_dl_send.setText(tr("proto.lora.send_cmd"))
        self.tbl_nodes.setHorizontalHeaderLabels([
            tr("proto.lora.col.node"), tr("proto.lora.col.status"), tr("proto.lora.col.rssi"),
            tr("proto.lora.col.snr"), tr("proto.lora.col.pkts"), tr("proto.lora.col.seen"), tr("proto.lora.col.data"),
        ])

        self.lbl_mb_slave.setText(tr("proto.mb.slave"))
        self.lbl_mb_func.setText(tr("proto.mb.func"))
        self.lbl_mb_addr.setText(tr("proto.mb.addr"))
        self.lbl_mb_qty.setText(tr("proto.mb.qty"))
        self.lbl_mb_multi.setText(tr("proto.mb.multi"))
        self.btn_mb_send.setText(tr("proto.mb.send"))
        self.chk_mb_poll.setText(tr("proto.mb.poll"))
        self.lbl_mb_preview_t.setText(tr("proto.mb.preview"))
        self.lbl_mb_status_t.setText(tr("proto.mb.status"))
        self.tbl_mb.setHorizontalHeaderLabels([
            tr("proto.mb.col.addr"), tr("proto.mb.col.u16"), tr("proto.mb.col.i16"),
            tr("proto.mb.col.hex"), tr("proto.mb.col.bin"), tr("proto.mb.col.f32be"), tr("proto.mb.col.f32le"),
        ])
        self._refresh_node_table()

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        self._theme = theme
        self._refresh_node_table()
