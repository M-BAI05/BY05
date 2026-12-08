import json
import math
import random
import socket
import struct
import threading
import time
from typing import Any

import paho.mqtt.client as mqtt
import serial
import serial.tools.list_ports
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .checksum import crc16_modbus
from .parser import JUSTFLOAT_TAIL


def list_serial_ports() -> list[dict[str, str]]:
    ports = []
    for p in serial.tools.list_ports.comports():
        ports.append({"device": p.device, "description": p.description or p.device, "hwid": p.hwid or ""})
    ports.sort(key=lambda x: x["device"])
    return ports


class TransportManager(QObject):
    connected_changed = pyqtSignal(bool, str)
    data_received = pyqtSignal(bytes, dict)
    data_sent = pyqtSignal(bytes, dict)
    log_message = pyqtSignal(str, str)
    stats_updated = pyqtSignal(int, int, float, float)
    clients_changed = pyqtSignal(list)
    modem_lines_changed = pyqtSignal(dict)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._protocol = ""
        self._params: dict[str, Any] = {}
        self._connected = False
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._worker_threads: list[threading.Thread] = []

        self._serial_port: serial.Serial | None = None
        self._tcp_sock: socket.socket | None = None
        self._server_sock: socket.socket | None = None
        self._server_clients: dict[str, socket.socket] = {}
        self._udp_sock: socket.socket | None = None
        self._mqtt_client: mqtt.Client | None = None

        self._rx_bytes = 0
        self._tx_bytes = 0
        self._last_rx = 0
        self._last_tx = 0
        self._last_stat_t = time.monotonic()

        self._sim_led = False
        self._sim_interval_ms = 800
        self._sim_regs = [253, 582, 1240, 415, 3920, 12, 100, 0]

        self._stat_timer = QTimer(self)
        self._stat_timer.setInterval(500)
        self._stat_timer.timeout.connect(self._emit_stats)
        self._stat_timer.start()

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def protocol(self) -> str:
        return self._protocol

    def reset_counters(self) -> None:
        self._rx_bytes = 0
        self._tx_bytes = 0
        self._last_rx = 0
        self._last_tx = 0
        self.stats_updated.emit(0, 0, 0.0, 0.0)

    def _emit_stats(self) -> None:
        now = time.monotonic()
        dt = max(now - self._last_stat_t, 0.05)
        rx_bps = (self._rx_bytes - self._last_rx) / dt
        tx_bps = (self._tx_bytes - self._last_tx) / dt
        self._last_rx = self._rx_bytes
        self._last_tx = self._tx_bytes
        self._last_stat_t = now
        self.stats_updated.emit(self._rx_bytes, self._tx_bytes, max(0.0, rx_bps), max(0.0, tx_bps))

    def connect_transport(self, protocol: str, params: dict[str, Any]) -> bool:
        self.disconnect_transport()
        self._stop_event.clear()
        self._protocol = protocol
        self._params = dict(params)
        try:
            if protocol == "serial":
                return self._start_serial(params)
            if protocol == "tcp_client":
                return self._start_tcp_client(params)
            if protocol == "tcp_server":
                return self._start_tcp_server(params)
            if protocol == "udp":
                return self._start_udp(params)
            if protocol == "mqtt":
                return self._start_mqtt(params)
            if protocol == "simulator":
                return self._start_simulator(params)
            self.log_message.emit("err", f"Unknown protocol: {protocol}")
            return False
        except Exception as exc:
            self.log_message.emit("err", f"Connect failed: {exc}")
            self.disconnect_transport()
            return False

    def disconnect_transport(self) -> None:
        was_connected = self._connected or bool(self._protocol)
        self._stop_event.set()
        self._connected = False

        if self._serial_port is not None:
            try:
                self._serial_port.close()
            except Exception:
                pass
            self._serial_port = None

        if self._tcp_sock is not None:
            try:
                self._tcp_sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self._tcp_sock.close()
            except Exception:
                pass
            self._tcp_sock = None

        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except Exception:
                pass
            self._server_sock = None

        with self._lock:
            for cli in list(self._server_clients.values()):
                try:
                    cli.close()
                except Exception:
                    pass
            self._server_clients.clear()
        self.clients_changed.emit([])

        if self._udp_sock is not None:
            try:
                self._udp_sock.close()
            except Exception:
                pass
            self._udp_sock = None

        if self._mqtt_client is not None:
            try:
                self._mqtt_client.loop_stop()
                self._mqtt_client.disconnect()
            except Exception:
                pass
            self._mqtt_client = None

        for t in self._worker_threads:
            if t.is_alive() and t is not threading.current_thread():
                t.join(timeout=0.4)
        self._worker_threads.clear()

        if was_connected:
            self.connected_changed.emit(False, "Disconnected")

    def send_data(self, data: bytes, target: str = "") -> bool:
        if not self._connected or not data:
            return False
        try:
            proto = self._protocol
            meta: dict[str, Any] = {"ts": time.time(), "source": proto}
            if proto == "serial" and self._serial_port and self._serial_port.is_open:
                self._serial_port.write(data)
            elif proto == "tcp_client" and self._tcp_sock:
                self._tcp_sock.sendall(data)
            elif proto == "tcp_server":
                with self._lock:
                    targets = (
                        list(self._server_clients.items())
                        if not target or target == "ALL"
                        else [(target, self._server_clients[target])]
                        if target in self._server_clients
                        else []
                    )
                if not targets:
                    self.log_message.emit("err", "No TCP client connected")
                    return False
                for key, sock in targets:
                    try:
                        sock.sendall(data)
                    except Exception:
                        self._remove_server_client(key)
                meta["client"] = target or "ALL"
            elif proto == "udp" and self._udp_sock:
                r_host = self._params.get("remote_host", "127.0.0.1")
                r_port = int(self._params.get("remote_port", 9002))
                self._udp_sock.sendto(data, (r_host, r_port))
                meta["client"] = f"{r_host}:{r_port}"
            elif proto == "mqtt" and self._mqtt_client:
                topic = target or self._params.get("pub_topic", "lora/gateway/cmd")
                qos = int(self._params.get("qos", 0))
                self._mqtt_client.publish(topic, payload=data, qos=qos)
                meta["topic"] = topic
            elif proto == "simulator":
                self._handle_simulator_tx(data)
            else:
                return False

            self._tx_bytes += len(data)
            self.data_sent.emit(data, meta)
            return True
        except Exception as exc:
            self.log_message.emit("err", f"Send error: {exc}")
            return False

    # --- Serial ---
    def _start_serial(self, p: dict[str, Any]) -> bool:
        port_name = p.get("port", "")
        if not port_name:
            raise ValueError("Serial port is empty")
        parity_map = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD, "M": serial.PARITY_MARK, "S": serial.PARITY_SPACE}
        stop_map = {1.0: serial.STOPBITS_ONE, 1.5: serial.STOPBITS_ONE_POINT_FIVE, 2.0: serial.STOPBITS_TWO}
        flow = p.get("flow", "none")
        ser = serial.Serial(
            port=port_name,
            baudrate=int(p.get("baudrate", 115200)),
            bytesize=int(p.get("bytesize", 8)),
            parity=parity_map.get(p.get("parity", "N"), serial.PARITY_NONE),
            stopbits=stop_map.get(float(p.get("stopbits", 1.0)), serial.STOPBITS_ONE),
            timeout=0.05,
            xonxoff=(flow == "xonxoff"),
            rtscts=(flow == "rtscts"),
            dsrdtr=(flow == "dsrdtr"),
        )
        try:
            ser.dtr = bool(p.get("dtr", True))
            ser.rts = bool(p.get("rts", False))
        except Exception:
            pass
        self._serial_port = ser
        self._connected = True
        label = f"Serial {port_name} @ {ser.baudrate}"
        self.connected_changed.emit(True, label)
        self.log_message.emit("sys", f"Opened {label}")

        t = threading.Thread(target=self._serial_rx_loop, daemon=True)
        self._worker_threads.append(t)
        t.start()
        return True

    def _serial_rx_loop(self) -> None:
        last_modem = {}
        last_poll = 0.0
        while not self._stop_event.is_set() and self._serial_port and self._serial_port.is_open:
            try:
                waiting = self._serial_port.in_waiting
                data = self._serial_port.read(waiting if waiting > 0 else 1)
                if data:
                    self._rx_bytes += len(data)
                    self.data_received.emit(data, {"ts": time.time(), "source": self._serial_port.port})
                now = time.monotonic()
                if now - last_poll >= 0.25:
                    last_poll = now
                    try:
                        lines = {
                            "cts": bool(self._serial_port.cts),
                            "dsr": bool(self._serial_port.dsr),
                            "ri": bool(self._serial_port.ri),
                            "cd": bool(self._serial_port.cd),
                        }
                        if lines != last_modem:
                            last_modem = lines
                            self.modem_lines_changed.emit(lines)
                    except Exception:
                        pass
            except Exception as exc:
                if not self._stop_event.is_set():
                    self.log_message.emit("err", f"Serial error: {exc}")
                    self._connected = False
                    self.connected_changed.emit(False, "Serial Error")
                break

    def set_dtr(self, state: bool) -> None:
        if self._serial_port and self._serial_port.is_open:
            try:
                self._serial_port.dtr = state
            except Exception:
                pass

    def set_rts(self, state: bool) -> None:
        if self._serial_port and self._serial_port.is_open:
            try:
                self._serial_port.rts = state
            except Exception:
                pass

    def send_break(self) -> None:
        if self._serial_port and self._serial_port.is_open:
            try:
                self._serial_port.send_break(duration=0.25)
                self.log_message.emit("sys", "Serial BREAK sent (250ms)")
            except Exception as exc:
                self.log_message.emit("err", f"Break failed: {exc}")

    # --- TCP Client ---
    def _start_tcp_client(self, p: dict[str, Any]) -> bool:
        host = p.get("host", "127.0.0.1")
        port = int(p.get("port", 8080))
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3.0)
        sock.connect((host, port))
        sock.settimeout(0.2)
        self._tcp_sock = sock
        self._connected = True
        label = f"TCP {host}:{port}"
        self.connected_changed.emit(True, label)
        self.log_message.emit("sys", f"Connected to {label}")

        t = threading.Thread(target=self._tcp_client_loop, args=(host, port, bool(p.get("auto_reconnect", False))), daemon=True)
        self._worker_threads.append(t)
        t.start()
        return True

    def _tcp_client_loop(self, host: str, port: int, auto_reconn: bool) -> None:
        while not self._stop_event.is_set():
            try:
                if not self._tcp_sock:
                    break
                data = self._tcp_sock.recv(4096)
                if not data:
                    raise ConnectionResetError("Peer closed connection")
                self._rx_bytes += len(data)
                self.data_received.emit(data, {"ts": time.time(), "source": f"{host}:{port}"})
            except socket.timeout:
                continue
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                self.log_message.emit("err", f"TCP disconnected: {exc}")
                if not auto_reconn:
                    self._connected = False
                    self.connected_changed.emit(False, "TCP Closed")
                    break
                self._connected = False
                self.connected_changed.emit(False, "Reconnecting...")
                while not self._stop_event.is_set():
                    time.sleep(1.5)
                    try:
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        s.settimeout(3.0)
                        s.connect((host, port))
                        s.settimeout(0.2)
                        self._tcp_sock = s
                        self._connected = True
                        self.connected_changed.emit(True, f"TCP {host}:{port}")
                        self.log_message.emit("sys", f"Reconnected to {host}:{port}")
                        break
                    except Exception:
                        try:
                            s.close()
                        except Exception:
                            pass

    # --- TCP Server ---
    def _start_tcp_server(self, p: dict[str, Any]) -> bool:
        host = p.get("host", "0.0.0.0")
        port = int(p.get("port", 9000))
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(16)
        srv.settimeout(0.25)
        self._server_sock = srv
        actual_port = srv.getsockname()[1]
        self._connected = True
        label = f"TCP Server {host}:{actual_port}"
        self.connected_changed.emit(True, label)
        self.log_message.emit("sys", f"Listening on {host}:{actual_port}")

        t = threading.Thread(target=self._tcp_accept_loop, daemon=True)
        self._worker_threads.append(t)
        t.start()
        return True

    def _tcp_accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._server_sock:
            try:
                cli, addr = self._server_sock.accept()
                cli.settimeout(0.25)
                key = f"{addr[0]}:{addr[1]}"
                with self._lock:
                    self._server_clients[key] = cli
                    names = list(self._server_clients.keys())
                self.clients_changed.emit(names)
                self.log_message.emit("sys", f"Client connected: {key}")
                t = threading.Thread(target=self._tcp_server_client_loop, args=(key, cli), daemon=True)
                self._worker_threads.append(t)
                t.start()
            except socket.timeout:
                continue
            except Exception:
                break

    def _tcp_server_client_loop(self, key: str, cli: socket.socket) -> None:
        while not self._stop_event.is_set():
            try:
                data = cli.recv(4096)
                if not data:
                    break
                self._rx_bytes += len(data)
                self.data_received.emit(data, {"ts": time.time(), "source": key, "client": key})
            except socket.timeout:
                continue
            except Exception:
                break
        self._remove_server_client(key)

    def _remove_server_client(self, key: str) -> None:
        removed = False
        with self._lock:
            sock = self._server_clients.pop(key, None)
            if sock:
                removed = True
                try:
                    sock.close()
                except Exception:
                    pass
            names = list(self._server_clients.keys())
        if removed:
            self.clients_changed.emit(names)
            self.log_message.emit("sys", f"Client disconnected: {key}")

    def kick_client(self, key: str) -> None:
        if key and key != "ALL":
            self._remove_server_client(key)

    # --- UDP ---
    def _start_udp(self, p: dict[str, Any]) -> bool:
        l_port = int(p.get("local_port", 9001))
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", l_port))
        sock.settimeout(0.25)
        self._udp_sock = sock
        actual_port = sock.getsockname()[1]
        self._connected = True
        label = f"UDP :{actual_port} -> {p.get('remote_host', '127.0.0.1')}:{p.get('remote_port', 9002)}"
        self.connected_changed.emit(True, label)
        self.log_message.emit("sys", f"UDP bound to :{actual_port}")

        t = threading.Thread(target=self._udp_rx_loop, daemon=True)
        self._worker_threads.append(t)
        t.start()
        return True

    def _udp_rx_loop(self) -> None:
        while not self._stop_event.is_set() and self._udp_sock:
            try:
                data, addr = self._udp_sock.recvfrom(65535)
                if data:
                    self._rx_bytes += len(data)
                    self.data_received.emit(data, {"ts": time.time(), "source": f"{addr[0]}:{addr[1]}"})
            except socket.timeout:
                continue
            except Exception:
                break

    # --- MQTT (paho-mqtt v2 API) ---
    def _start_mqtt(self, p: dict[str, Any]) -> bool:
        broker = p.get("broker", "broker.emqx.io")
        port = int(p.get("port", 1883))
        cid = p.get("client_id", "by05")
        sub_topic = p.get("sub_topic", "lora/gateway/+/up")
        qos = int(p.get("qos", 0))

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        user = p.get("username", "")
        pwd = p.get("password", "")
        if user:
            client.username_pw_set(user, pwd)

        def on_connect(cli, userdata, flags, reason_code, properties):
            if reason_code == 0 or not getattr(reason_code, "is_failure", False):
                self._connected = True
                self.connected_changed.emit(True, f"MQTT {broker}:{port}")
                self.log_message.emit("sys", f"MQTT connected to {broker}:{port}")
                if sub_topic:
                    cli.subscribe(sub_topic, qos=qos)
                    self.log_message.emit("sys", f"Subscribed: {sub_topic}")
            else:
                self.log_message.emit("err", f"MQTT connect rejected: {reason_code}")

        def on_disconnect(cli, userdata, disconnect_flags, reason_code, properties):
            if not self._stop_event.is_set():
                self._connected = False
                self.connected_changed.emit(False, "MQTT Disconnected")
                self.log_message.emit("sys", f"MQTT disconnected ({reason_code})")

        def on_message(cli, userdata, msg):
            payload = bytes(msg.payload)
            self._rx_bytes += len(payload)
            self.data_received.emit(payload, {"ts": time.time(), "source": msg.topic, "topic": msg.topic})

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.connect_async(broker, port, keepalive=30)
        client.loop_start()
        self._mqtt_client = client
        self._connected = True
        self.connected_changed.emit(True, f"MQTT {broker}:{port} (Connecting)")
        return True

    # --- Built-in Simulator ---
    def _start_simulator(self, p: dict[str, Any]) -> bool:
        mode = p.get("mode", "lora_gateway")
        self._sim_interval_ms = max(50, int(p.get("interval_ms", 800)))
        self._connected = True
        self.connected_changed.emit(True, f"Simulator ({mode})")
        self.log_message.emit("sys", f"Simulator started in [{mode}] mode")
        if mode != "loopback":
            t = threading.Thread(target=self._sim_loop, args=(mode, p.get("format", "json")), daemon=True)
            self._worker_threads.append(t)
            t.start()
        return True

    def _sim_loop(self, mode: str, fmt: str) -> None:
        step = 0
        nodes = [
            {"node": "NODE-01", "base_t": 24.5, "base_h": 56.0, "rssi": -68},
            {"node": "NODE-02", "base_t": 27.1, "base_h": 49.0, "rssi": -76},
            {"node": "NODE-03", "base_t": 21.8, "base_h": 64.0, "rssi": -83},
        ]
        while not self._stop_event.is_set():
            if mode == "lora_gateway":
                n = nodes[step % len(nodes)]
                phase = step * 0.25
                temp = round(n["base_t"] + 1.8 * math.sin(phase) + random.uniform(-0.2, 0.2), 2)
                humi = round(n["base_h"] + 4.5 * math.cos(phase * 0.7) + random.uniform(-0.4, 0.4), 2)
                lux = round(420 + 180 * math.sin(phase * 0.4) + random.uniform(-10, 10), 1)
                soil = round(38 + 6 * math.sin(phase * 0.3), 1)
                batt = round(3.98 - (step % 40) * 0.004, 2)
                rssi = n["rssi"] + random.randint(-3, 3)
                snr = round(8.5 + random.uniform(-1.5, 1.5), 1)
                self._sim_regs[0] = int(temp * 10)
                self._sim_regs[1] = int(humi * 10)
                self._sim_regs[2] = int(lux)
                self._sim_regs[3] = int(soil * 10)
                self._sim_regs[4] = int(batt * 1000)
                self._sim_regs[5] = 1 if self._sim_led else 0
                pkt = {
                    "node": n["node"],
                    "temp": temp,
                    "humi": humi,
                    "lux": lux,
                    "soil": soil,
                    "batt": batt,
                    "rssi": rssi,
                    "snr": snr,
                    "led": 1 if self._sim_led else 0,
                }
                raw = (json.dumps(pkt, ensure_ascii=False) + "\r\n").encode("utf-8")
                self._emit_sim_rx(raw, f"SIM/{n['node']}")
                interval = max(0.05, self._sim_interval_ms / 1000.0)
            else:
                t = step * 0.05
                c0 = 5.0 * math.sin(2.0 * math.pi * 0.5 * t)
                c1 = 3.5 * math.cos(2.0 * math.pi * 0.8 * t)
                c2 = ((step % 40) / 40.0) * 6.0 - 3.0
                c3 = 2.5 if (step // 25) % 2 == 0 else -2.5
                if fmt == "justfloat":
                    raw = struct.pack("<4f", c0, c1, c2, c3) + JUSTFLOAT_TAIL
                elif fmt == "csv":
                    raw = f"{c0:.3f},{c1:.3f},{c2:.3f},{c3:.3f}\r\n".encode("utf-8")
                else:
                    raw = json.dumps({"sin": round(c0, 3), "cos": round(c1, 3), "saw": round(c2, 3), "sq": round(c3, 3)}).encode("utf-8") + b"\r\n"
                self._emit_sim_rx(raw, "SIM/WAVE")
                interval = 0.05

            step += 1
            self._stop_event.wait(interval)

    def _emit_sim_rx(self, raw: bytes, source: str) -> None:
        if self._stop_event.is_set():
            return
        self._rx_bytes += len(raw)
        self.data_received.emit(raw, {"ts": time.time(), "source": source})

    def _handle_simulator_tx(self, data: bytes) -> None:
        mode = self._params.get("mode", "lora_gateway")
        if mode == "loopback":
            self._emit_sim_rx(data, "SIM/LOOP")
            return

        # Check valid Modbus RTU request
        if len(data) >= 8 and struct.unpack("<H", data[-2:])[0] == crc16_modbus(data[:-2]):
            slave, func = data[0], data[1]
            if func in (3, 4):
                addr, qty = struct.unpack(">HH", data[2:6])
                qty = max(1, min(8, qty))
                vals = [self._sim_regs[(addr + i) % len(self._sim_regs)] for i in range(qty)]
                pdu = struct.pack(">BBB", slave, func, qty * 2) + b"".join(struct.pack(">H", v & 0xFFFF) for v in vals)
                resp = pdu + struct.pack("<H", crc16_modbus(pdu))
                self._emit_sim_rx(resp, "SIM/MODBUS")
                return
            if func == 6:
                addr, val = struct.unpack(">HH", data[2:6])
                self._sim_regs[addr % len(self._sim_regs)] = val
                self._emit_sim_rx(data, "SIM/MODBUS")
                return

        text = data.decode("utf-8", errors="ignore").strip()
        upper = text.upper()
        reply = ""
        if upper == "AT":
            reply = "OK\r\n"
        elif upper == "AT+VER":
            reply = "+VER:BY05-GW v2.4.1 (SX1262)\r\nOK\r\n"
        elif upper == "AT+CFG?":
            reply = "+CFG:FREQ=433.0MHz,SF=7,BW=125kHz,CR=4/5,TXP=22dBm\r\nOK\r\n"
        elif upper == "AT+NODE?":
            reply = "+NODE:NODE-01(ONLINE),NODE-02(ONLINE),NODE-03(ONLINE)\r\nOK\r\n"
        elif upper == "AT+LED=ON":
            self._sim_led = True
            reply = "+LED:ON\r\nOK\r\n"
        elif upper == "AT+LED=OFF":
            self._sim_led = False
            reply = "+LED:OFF\r\nOK\r\n"
        elif upper.startswith("AT+INTERVAL="):
            try:
                val = max(100, min(10000, int(upper.split("=", 1)[1])))
                self._sim_interval_ms = val
                reply = f"+INTERVAL:{val}ms\r\nOK\r\n"
            except ValueError:
                reply = "ERR:INVALID_INTERVAL\r\n"
        elif upper == "AT+RST":
            reply = "+RST:REBOOTING...\r\nREADY\r\n"
        elif upper:
            reply = f"+ECHO:{text}\r\n"

        if reply:
            self._emit_sim_rx(reply.encode("utf-8"), "SIM/AT")
