from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core import ConfigManager, TransportManager, list_serial_ports, tr
from ui.flow_layout import AdaptiveStackedWidget, FlowLayout
from ui.icons import make_icon


class ConnectionBar(QFrame):
    protocol_changed = pyqtSignal(str)

    def __init__(self, transport: TransportManager, config: ConfigManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("ConnectionBarFrame")
        self.transport = transport
        self.config = config
        self._theme: dict[str, str] = {}
        self._scale = 1.0
        self._protocols = ["serial", "tcp_client", "tcp_server", "udp", "mqtt", "simulator"]

        self._build_ui()
        self._load_from_config()
        self._bind_signals()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 6)
        root.setSpacing(6)

        top = FlowLayout(margin=0, h_spacing=8, v_spacing=4)

        self.lbl_proto = QLabel()
        self.cmb_proto = QComboBox()
        self.cmb_proto.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_proto.setMinimumWidth(135)
        for p in self._protocols:
            self.cmb_proto.addItem(p, p)

        self.lbl_status = QLabel()
        self.lbl_status.setProperty("pill", "off")
        self.btn_connect = QPushButton()
        self.btn_connect.setProperty("variant", "primary")
        self.btn_connect.setMinimumWidth(88)

        for w in (self.lbl_proto, self.cmb_proto, self.lbl_status, self.btn_connect):
            top.addWidget(w)
        root.addLayout(top)

        self.stack = AdaptiveStackedWidget()
        self.stack.addWidget(self._build_serial_page())
        self.stack.addWidget(self._build_tcp_client_page())
        self.stack.addWidget(self._build_tcp_server_page())
        self.stack.addWidget(self._build_udp_page())
        self.stack.addWidget(self._build_mqtt_page())
        self.stack.addWidget(self._build_sim_page())
        root.addWidget(self.stack)

    def _build_serial_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=6, v_spacing=4)

        self.lbl_s_port = QLabel()
        self.cmb_s_port = QComboBox()
        self.cmb_s_port.setEditable(True)
        self.cmb_s_port.setMinimumWidth(95)
        self.btn_s_refresh = QPushButton()

        self.lbl_s_baud = QLabel()
        self.cmb_s_baud = QComboBox()
        self.cmb_s_baud.setEditable(True)
        for b in ("9600", "19200", "38400", "57600", "115200", "230400", "460800", "921600"):
            self.cmb_s_baud.addItem(b)

        self.lbl_s_data = QLabel()
        self.cmb_s_data = QComboBox()
        for d in ("8", "7", "6", "5"):
            self.cmb_s_data.addItem(d, int(d))

        self.lbl_s_parity = QLabel()
        self.cmb_s_parity = QComboBox()
        for code in ("N", "E", "O", "M", "S"):
            self.cmb_s_parity.addItem(code, code)

        self.lbl_s_stop = QLabel()
        self.cmb_s_stop = QComboBox()
        for s in ("1", "1.5", "2"):
            self.cmb_s_stop.addItem(s, float(s))

        self.lbl_s_flow = QLabel()
        self.cmb_s_flow = QComboBox()
        for code, txt in (("none", "None"), ("rtscts", "RTS/CTS"), ("xonxoff", "XON/XOFF"), ("dsrdtr", "DSR/DTR")):
            self.cmb_s_flow.addItem(txt, code)

        self.chk_dtr = QCheckBox("DTR")
        self.chk_rts = QCheckBox("RTS")
        self.btn_break = QPushButton()
        self.lbl_modem = QLabel("CTS:0 DSR:0 RI:0 CD:0")
        self.lbl_modem.setProperty("muted", "true")

        for item in (
            self.lbl_s_port,
            self.cmb_s_port,
            self.btn_s_refresh,
            self.lbl_s_baud,
            self.cmb_s_baud,
            self.lbl_s_data,
            self.cmb_s_data,
            self.lbl_s_parity,
            self.cmb_s_parity,
            self.lbl_s_stop,
            self.cmb_s_stop,
            self.lbl_s_flow,
            self.cmb_s_flow,
            self.chk_dtr,
            self.chk_rts,
            self.btn_break,
            self.lbl_modem,
        ):
            lay.addWidget(item)
        self.refresh_serial_ports()
        return w

    def _build_tcp_client_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=6, v_spacing=4)
        self.lbl_tc_host = QLabel()
        self.ed_tc_host = QLineEdit()
        self.ed_tc_host.setMinimumWidth(100)
        self.lbl_tc_port = QLabel()
        self.sp_tc_port = QSpinBox()
        self.sp_tc_port.setRange(1, 65535)
        self.chk_tc_reconn = QCheckBox()
        for item in (self.lbl_tc_host, self.ed_tc_host, self.lbl_tc_port, self.sp_tc_port, self.chk_tc_reconn):
            lay.addWidget(item)
        return w

    def _build_tcp_server_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=6, v_spacing=4)
        self.lbl_ts_bind = QLabel()
        self.ed_ts_bind = QLineEdit()
        self.ed_ts_bind.setMinimumWidth(90)
        self.lbl_ts_port = QLabel()
        self.sp_ts_port = QSpinBox()
        self.sp_ts_port.setRange(1, 65535)
        self.lbl_ts_clients = QLabel()
        self.cmb_ts_clients = QComboBox()
        self.cmb_ts_clients.setMinimumWidth(110)
        self.btn_ts_kick = QPushButton()
        for item in (self.lbl_ts_bind, self.ed_ts_bind, self.lbl_ts_port, self.sp_ts_port, self.lbl_ts_clients, self.cmb_ts_clients, self.btn_ts_kick):
            lay.addWidget(item)
        return w

    def _build_udp_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=6, v_spacing=4)
        self.lbl_udp_lport = QLabel()
        self.sp_udp_lport = QSpinBox()
        self.sp_udp_lport.setRange(0, 65535)
        self.lbl_udp_rhost = QLabel()
        self.ed_udp_rhost = QLineEdit()
        self.ed_udp_rhost.setMinimumWidth(100)
        self.lbl_udp_rport = QLabel()
        self.sp_udp_rport = QSpinBox()
        self.sp_udp_rport.setRange(1, 65535)
        for item in (self.lbl_udp_lport, self.sp_udp_lport, self.lbl_udp_rhost, self.ed_udp_rhost, self.lbl_udp_rport, self.sp_udp_rport):
            lay.addWidget(item)
        return w

    def _build_mqtt_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=6, v_spacing=4)
        self.lbl_mq_broker = QLabel()
        self.ed_mq_broker = QLineEdit()
        self.ed_mq_broker.setMinimumWidth(95)
        self.lbl_mq_port = QLabel()
        self.sp_mq_port = QSpinBox()
        self.sp_mq_port.setRange(1, 65535)
        self.lbl_mq_cid = QLabel()
        self.ed_mq_cid = QLineEdit()
        self.ed_mq_cid.setMaximumWidth(110)
        self.lbl_mq_user = QLabel()
        self.ed_mq_user = QLineEdit()
        self.ed_mq_user.setMaximumWidth(80)
        self.lbl_mq_pass = QLabel()
        self.ed_mq_pass = QLineEdit()
        self.ed_mq_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_mq_pass.setMaximumWidth(80)
        self.lbl_mq_sub = QLabel()
        self.ed_mq_sub = QLineEdit()
        self.ed_mq_sub.setMaximumWidth(130)
        self.lbl_mq_pub = QLabel()
        self.ed_mq_pub = QLineEdit()
        self.ed_mq_pub.setMaximumWidth(130)
        self.lbl_mq_qos = QLabel()
        self.cmb_mq_qos = QComboBox()
        self.cmb_mq_qos.addItems(["0", "1", "2"])
        for item in (
            self.lbl_mq_broker, self.ed_mq_broker, self.lbl_mq_port, self.sp_mq_port,
            self.lbl_mq_cid, self.ed_mq_cid, self.lbl_mq_user, self.ed_mq_user,
            self.lbl_mq_pass, self.ed_mq_pass, self.lbl_mq_sub, self.ed_mq_sub,
            self.lbl_mq_pub, self.ed_mq_pub, self.lbl_mq_qos, self.cmb_mq_qos,
        ):
            lay.addWidget(item)
        return w

    def _build_sim_page(self) -> QWidget:
        w = QWidget()
        lay = FlowLayout(w, margin=0, h_spacing=8, v_spacing=4)
        self.lbl_sim_mode = QLabel()
        self.cmb_sim_mode = QComboBox()
        for m in ("lora_gateway", "waveform", "loopback"):
            self.cmb_sim_mode.addItem(m, m)
        self.lbl_sim_int = QLabel()
        self.sp_sim_int = QSpinBox()
        self.sp_sim_int.setRange(50, 10000)
        self.sp_sim_int.setSingleStep(100)
        self.lbl_sim_fmt = QLabel()
        self.cmb_sim_fmt = QComboBox()
        for fmt in ("json", "csv", "justfloat"):
            self.cmb_sim_fmt.addItem(fmt.upper(), fmt)
        for item in (self.lbl_sim_mode, self.cmb_sim_mode, self.lbl_sim_int, self.sp_sim_int, self.lbl_sim_fmt, self.cmb_sim_fmt):
            lay.addWidget(item)
        return w

    def _bind_signals(self) -> None:
        self.cmb_proto.currentIndexChanged.connect(self._on_proto_changed)
        self.btn_connect.clicked.connect(self.toggle_connection)
        self.btn_s_refresh.clicked.connect(self.refresh_serial_ports)
        self.chk_dtr.toggled.connect(self.transport.set_dtr)
        self.chk_rts.toggled.connect(self.transport.set_rts)
        self.btn_break.clicked.connect(self.transport.send_break)
        self.btn_ts_kick.clicked.connect(self._kick_selected_client)

        self.transport.connected_changed.connect(self._on_connected_changed)
        self.transport.clients_changed.connect(self._on_clients_changed)
        self.transport.modem_lines_changed.connect(self._on_modem_changed)

    def _load_from_config(self) -> None:
        c = self.config.get("connection", {})
        proto = c.get("protocol", "simulator")
        idx = self.cmb_proto.findData(proto)
        if idx >= 0:
            self.cmb_proto.setCurrentIndex(idx)
        self.stack.setCurrentIndex(max(0, idx))

        s = c.get("serial", {})
        if s.get("port"):
            p_idx = self.cmb_s_port.findData(s["port"])
            if p_idx >= 0:
                self.cmb_s_port.setCurrentIndex(p_idx)
            else:
                self.cmb_s_port.setEditText(s["port"])
        self.cmb_s_baud.setCurrentText(str(s.get("baudrate", 115200)))
        self.cmb_s_data.setCurrentIndex(max(0, self.cmb_s_data.findData(s.get("bytesize", 8))))
        self.cmb_s_parity.setCurrentIndex(max(0, self.cmb_s_parity.findData(s.get("parity", "N"))))
        self.cmb_s_stop.setCurrentIndex(max(0, self.cmb_s_stop.findData(float(s.get("stopbits", 1.0)))))
        self.cmb_s_flow.setCurrentIndex(max(0, self.cmb_s_flow.findData(s.get("flow", "none"))))
        self.chk_dtr.setChecked(bool(s.get("dtr", True)))
        self.chk_rts.setChecked(bool(s.get("rts", False)))

        tc = c.get("tcp_client", {})
        self.ed_tc_host.setText(tc.get("host", "127.0.0.1"))
        self.sp_tc_port.setValue(int(tc.get("port", 8080)))
        self.chk_tc_reconn.setChecked(bool(tc.get("auto_reconnect", False)))

        ts = c.get("tcp_server", {})
        self.ed_ts_bind.setText(ts.get("host", "0.0.0.0"))
        self.sp_ts_port.setValue(int(ts.get("port", 9000)))

        udp = c.get("udp", {})
        self.sp_udp_lport.setValue(int(udp.get("local_port", 9001)))
        self.ed_udp_rhost.setText(udp.get("remote_host", "127.0.0.1"))
        self.sp_udp_rport.setValue(int(udp.get("remote_port", 9002)))

        mq = c.get("mqtt", {})
        self.ed_mq_broker.setText(mq.get("broker", "broker.emqx.io"))
        self.sp_mq_port.setValue(int(mq.get("port", 1883)))
        self.ed_mq_cid.setText(mq.get("client_id", "by05_01"))
        self.ed_mq_user.setText(mq.get("username", ""))
        self.ed_mq_pass.setText(mq.get("password", ""))
        self.ed_mq_sub.setText(mq.get("sub_topic", "lora/gateway/+/up"))
        self.ed_mq_pub.setText(mq.get("pub_topic", "lora/gateway/cmd"))
        self.cmb_mq_qos.setCurrentText(str(mq.get("qos", 0)))

        sim = c.get("simulator", {})
        self.cmb_sim_mode.setCurrentIndex(max(0, self.cmb_sim_mode.findData(sim.get("mode", "lora_gateway"))))
        self.sp_sim_int.setValue(int(sim.get("interval_ms", 800)))
        self.cmb_sim_fmt.setCurrentIndex(max(0, self.cmb_sim_fmt.findData(sim.get("format", "json"))))

    def save_to_config(self) -> dict[str, Any]:
        proto = self.cmb_proto.currentData() or "simulator"
        port_data = self.cmb_s_port.currentData()
        port_text = port_data if port_data else self.cmb_s_port.currentText().split(" - ")[0].strip()
        conn_cfg = {
            "protocol": proto,
            "serial": {
                "port": port_text,
                "baudrate": int(self.cmb_s_baud.currentText() or 115200),
                "bytesize": self.cmb_s_data.currentData() or 8,
                "parity": self.cmb_s_parity.currentData() or "N",
                "stopbits": self.cmb_s_stop.currentData() or 1.0,
                "flow": self.cmb_s_flow.currentData() or "none",
                "dtr": self.chk_dtr.isChecked(),
                "rts": self.chk_rts.isChecked(),
            },
            "tcp_client": {
                "host": self.ed_tc_host.text().strip() or "127.0.0.1",
                "port": self.sp_tc_port.value(),
                "auto_reconnect": self.chk_tc_reconn.isChecked(),
            },
            "tcp_server": {
                "host": self.ed_ts_bind.text().strip() or "0.0.0.0",
                "port": self.sp_ts_port.value(),
            },
            "udp": {
                "local_port": self.sp_udp_lport.value(),
                "remote_host": self.ed_udp_rhost.text().strip() or "127.0.0.1",
                "remote_port": self.sp_udp_rport.value(),
            },
            "mqtt": {
                "broker": self.ed_mq_broker.text().strip() or "127.0.0.1",
                "port": self.sp_mq_port.value(),
                "client_id": self.ed_mq_cid.text().strip() or "by05",
                "username": self.ed_mq_user.text(),
                "password": self.ed_mq_pass.text(),
                "sub_topic": self.ed_mq_sub.text().strip(),
                "pub_topic": self.ed_mq_pub.text().strip(),
                "qos": int(self.cmb_mq_qos.currentText() or 0),
            },
            "simulator": {
                "mode": self.cmb_sim_mode.currentData() or "lora_gateway",
                "interval_ms": self.sp_sim_int.value(),
                "format": self.cmb_sim_fmt.currentData() or "json",
            },
        }
        self.config.set("connection", conn_cfg, autosave=True)
        return conn_cfg

    def refresh_serial_ports(self) -> None:
        current = self.cmb_s_port.currentData() or self.cmb_s_port.currentText()
        self.cmb_s_port.clear()
        for p in list_serial_ports():
            self.cmb_s_port.addItem(f"{p['device']} - {p['description']}", p["device"])
        if current:
            idx = self.cmb_s_port.findData(current)
            if idx >= 0:
                self.cmb_s_port.setCurrentIndex(idx)

    def _on_proto_changed(self, idx: int) -> None:
        self.stack.setCurrentIndex(max(0, idx))
        proto = self.cmb_proto.currentData()
        if proto:
            self.protocol_changed.emit(proto)

    def toggle_connection(self) -> None:
        if self.transport.is_connected:
            self.transport.disconnect_transport()
            return
        cfg = self.save_to_config()
        proto = cfg["protocol"]
        self.transport.connect_transport(proto, cfg[proto])

    def current_target(self) -> str:
        proto = self.cmb_proto.currentData()
        if proto == "tcp_server":
            return self.cmb_ts_clients.currentData() or "ALL"
        if proto == "mqtt":
            return self.ed_mq_pub.text().strip()
        return ""

    def _on_connected_changed(self, connected: bool, label: str) -> None:
        self.cmb_proto.setEnabled(not connected)
        if connected:
            self.btn_connect.setText(tr("conn.disconnect"))
            self.btn_connect.setProperty("variant", "danger")
            self.lbl_status.setText(tr("conn.connected"))
            self.lbl_status.setProperty("pill", "ok")
        else:
            self.btn_connect.setText(tr("conn.connect"))
            self.btn_connect.setProperty("variant", "primary")
            self.lbl_status.setText(tr("conn.disconnected"))
            self.lbl_status.setProperty("pill", "off")
        for w in (self.btn_connect, self.lbl_status):
            w.style().unpolish(w)
            w.style().polish(w)

    def _on_clients_changed(self, clients: list[str]) -> None:
        prev = self.cmb_ts_clients.currentData()
        self.cmb_ts_clients.clear()
        self.cmb_ts_clients.addItem(tr("conn.tcp.all_clients"), "ALL")
        for c in clients:
            self.cmb_ts_clients.addItem(c, c)
        idx = self.cmb_ts_clients.findData(prev)
        if idx >= 0:
            self.cmb_ts_clients.setCurrentIndex(idx)

    def _kick_selected_client(self) -> None:
        key = self.cmb_ts_clients.currentData()
        if key and key != "ALL":
            self.transport.kick_client(key)

    def _on_modem_changed(self, lines: dict) -> None:
        self.lbl_modem.setText(
            f"CTS:{int(lines.get('cts', 0))} DSR:{int(lines.get('dsr', 0))} "
            f"RI:{int(lines.get('ri', 0))} CD:{int(lines.get('cd', 0))}"
        )

    def retranslate_ui(self) -> None:
        self.lbl_proto.setText(tr("conn.protocol"))
        for i, p in enumerate(self._protocols):
            self.cmb_proto.setItemText(i, tr(f"conn.proto.{p}"))
        self.lbl_s_port.setText(tr("conn.serial.port"))
        self.btn_s_refresh.setText(tr("conn.serial.refresh"))
        self.lbl_s_baud.setText(tr("conn.serial.baud"))
        self.lbl_s_data.setText(tr("conn.serial.data"))
        self.lbl_s_parity.setText(tr("conn.serial.parity"))
        self.lbl_s_stop.setText(tr("conn.serial.stop"))
        self.lbl_s_flow.setText(tr("conn.serial.flow"))
        self.btn_break.setText(tr("conn.serial.break"))

        self.lbl_tc_host.setText(tr("conn.tcp.host"))
        self.lbl_tc_port.setText(tr("conn.tcp.port"))
        self.chk_tc_reconn.setText(tr("conn.tcp.autoreconn"))

        self.lbl_ts_bind.setText(tr("conn.tcp.bind"))
        self.lbl_ts_port.setText(tr("conn.tcp.port"))
        self.lbl_ts_clients.setText(tr("conn.tcp.clients"))
        self.btn_ts_kick.setText(tr("conn.tcp.kick"))
        if self.cmb_ts_clients.count() == 0:
            self.cmb_ts_clients.addItem(tr("conn.tcp.all_clients"), "ALL")
        else:
            self.cmb_ts_clients.setItemText(0, tr("conn.tcp.all_clients"))

        self.lbl_udp_lport.setText(tr("conn.udp.local_port"))
        self.lbl_udp_rhost.setText(tr("conn.udp.remote_host"))
        self.lbl_udp_rport.setText(tr("conn.udp.remote_port"))

        self.lbl_mq_broker.setText(tr("conn.mqtt.broker"))
        self.lbl_mq_port.setText(tr("conn.mqtt.port"))
        self.lbl_mq_cid.setText(tr("conn.mqtt.client_id"))
        self.lbl_mq_user.setText(tr("conn.mqtt.user"))
        self.lbl_mq_pass.setText(tr("conn.mqtt.pass"))
        self.lbl_mq_sub.setText(tr("conn.mqtt.sub"))
        self.lbl_mq_pub.setText(tr("conn.mqtt.pub"))
        self.lbl_mq_qos.setText(tr("conn.mqtt.qos"))

        self.lbl_sim_mode.setText(tr("conn.sim.mode"))
        self.cmb_sim_mode.setItemText(0, tr("conn.sim.lora"))
        self.cmb_sim_mode.setItemText(1, tr("conn.sim.wave"))
        self.cmb_sim_mode.setItemText(2, tr("conn.sim.loopback"))
        self.lbl_sim_int.setText(tr("conn.sim.interval"))
        self.lbl_sim_fmt.setText(tr("conn.sim.format"))

        if self.transport.is_connected:
            self.btn_connect.setText(tr("conn.disconnect"))
            self.lbl_status.setText(tr("conn.connected"))
        else:
            self.btn_connect.setText(tr("conn.connect"))
            self.lbl_status.setText(tr("conn.disconnected"))

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        self._theme = theme
        self._scale = scale
        self.btn_s_refresh.setIcon(make_icon("refresh", theme["text"], int(16 * scale)))
        self.btn_connect.setIcon(make_icon("plug", theme["accent_text"], int(16 * scale)))
