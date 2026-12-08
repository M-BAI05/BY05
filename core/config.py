import copy
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_PRESETS = [
    {"name": "AT 查询模块", "group": "LoRa AT", "mode": "ASCII", "payload": "AT", "eol": "CRLF", "checksum": "none", "delay_ms": 200, "expect": "OK"},
    {"name": "AT 版本查询", "group": "LoRa AT", "mode": "ASCII", "payload": "AT+VER", "eol": "CRLF", "checksum": "none", "delay_ms": 200, "expect": "VER"},
    {"name": "AT 参数读取", "group": "LoRa AT", "mode": "ASCII", "payload": "AT+CFG?", "eol": "CRLF", "checksum": "none", "delay_ms": 250, "expect": "SF"},
    {"name": "网关节点列表", "group": "LoRa 网关", "mode": "ASCII", "payload": "AT+NODE?", "eol": "CRLF", "checksum": "none", "delay_ms": 300, "expect": "NODE"},
    {"name": "节点报警灯开", "group": "LoRa 网关", "mode": "ASCII", "payload": "AT+LED=ON", "eol": "CRLF", "checksum": "none", "delay_ms": 200, "expect": "LED"},
    {"name": "节点报警灯关", "group": "LoRa 网关", "mode": "ASCII", "payload": "AT+LED=OFF", "eol": "CRLF", "checksum": "none", "delay_ms": 200, "expect": "LED"},
    {"name": "采集周期 1000ms", "group": "LoRa 网关", "mode": "ASCII", "payload": "AT+INTERVAL=1000", "eol": "CRLF", "checksum": "none", "delay_ms": 250, "expect": "INTERVAL"},
    {"name": "软复位设备", "group": "系统控制", "mode": "ASCII", "payload": "AT+RST", "eol": "CRLF", "checksum": "none", "delay_ms": 500, "expect": "RST"},
    {"name": "Modbus 读保持寄存器", "group": "Modbus", "mode": "HEX", "payload": "01 03 00 00 00 06", "eol": "NONE", "checksum": "crc16_modbus_le", "delay_ms": 300, "expect": ""},
    {"name": "Modbus 读输入寄存器", "group": "Modbus", "mode": "HEX", "payload": "01 04 00 00 00 04", "eol": "NONE", "checksum": "crc16_modbus_le", "delay_ms": 300, "expect": ""},
]

DEFAULT_AUTO_REPLIES = [
    {"enabled": False, "name": "心跳应答", "match_mode": "contains", "pattern": "PING", "reply": "PONG", "is_hex": False, "delay_ms": 20, "hits": 0},
    {"enabled": False, "name": "网关时间同步", "match_mode": "contains", "pattern": "TIME?", "reply": "TIME=OK", "is_hex": False, "delay_ms": 20, "hits": 0},
    {"enabled": False, "name": "HEX握手帧", "match_mode": "hex", "pattern": "AA 55 01", "reply": "AA 55 81 00", "is_hex": True, "delay_ms": 30, "hits": 0},
]

DEFAULT_CONFIG: dict[str, Any] = {
    "theme": "night",
    "language": "zh_CN",
    "ui_scale": 1.0,
    "sidebar_collapsed": False,
    "connection_bar_collapsed": False,
    "window": {"width": 1380, "height": 860, "maximized": False},
    "connection": {
        "protocol": "simulator",
        "serial": {
            "port": "",
            "baudrate": 115200,
            "bytesize": 8,
            "parity": "N",
            "stopbits": 1.0,
            "flow": "none",
            "dtr": True,
            "rts": False,
        },
        "tcp_client": {"host": "127.0.0.1", "port": 8080, "auto_reconnect": False},
        "tcp_server": {"host": "0.0.0.0", "port": 9000},
        "udp": {"local_port": 9001, "remote_host": "127.0.0.1", "remote_port": 9002},
        "mqtt": {
            "broker": "broker.emqx.io",
            "port": 1883,
            "client_id": "by05_01",
            "username": "",
            "password": "",
            "sub_topic": "lora/gateway/+/up",
            "pub_topic": "lora/gateway/cmd",
            "qos": 0,
        },
        "simulator": {"mode": "lora_gateway", "interval_ms": 800, "format": "json"},
    },
    "terminal": {
        "rx_mode": "ASCII",
        "tx_mode": "ASCII",
        "encoding": "utf-8",
        "timestamp": True,
        "show_dir": True,
        "auto_scroll": True,
        "word_wrap": True,
        "escape_seq": False,
        "line_ending": "CRLF",
        "checksum": "none",
        "max_lines": 5000,
        "tx_history": [],
    },
    "plotter": {"parser_mode": "auto", "max_points": 600, "regex": r"([-+]?\d+(?:\.\d+)?)", "auto_y": True},
    "lora_dashboard": {
        "offline_timeout_s": 10,
        "bridge_enabled": False,
        "bridge_broker": "127.0.0.1",
        "bridge_port": 1883,
        "bridge_topic": "lora/bridge/telemetry",
    },
    "modbus": {"slave": 1, "func": 3, "start_addr": 0, "count": 6, "poll_ms": 1000},
    "presets": DEFAULT_PRESETS,
    "auto_replies": DEFAULT_AUTO_REPLIES,
}


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


class ConfigManager:
    def __init__(self, path: Path | str | None = None):
        root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
        self.path = Path(path) if path else root / "config" / "settings.json"
        self.data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data = _deep_merge(DEFAULT_CONFIG, loaded)
            except Exception:
                self.data = copy.deepcopy(DEFAULT_CONFIG)
        else:
            self.data = copy.deepcopy(DEFAULT_CONFIG)
            self.save()
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(self, dotted_key: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted_key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return default
        return cur

    def set(self, dotted_key: str, value: Any, autosave: bool = False) -> None:
        parts = dotted_key.split(".")
        cur = self.data
        for part in parts[:-1]:
            if part not in cur or not isinstance(cur[part], dict):
                cur[part] = {}
            cur = cur[part]
        cur[parts[-1]] = value
        if autosave:
            self.save()

    def export_to(self, target_path: Path | str) -> None:
        Path(target_path).write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_from(self, source_path: Path | str) -> None:
        loaded = json.loads(Path(source_path).read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("Invalid configuration JSON")
        self.data = _deep_merge(DEFAULT_CONFIG, loaded)
        self.save()

    def reset(self) -> None:
        self.data = copy.deepcopy(DEFAULT_CONFIG)
        self.save()
