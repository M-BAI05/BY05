import json
import re
import struct
from typing import Any

JUSTFLOAT_TAIL = b"\x00\x00\x80\x7f"
KV_PATTERN = re.compile(r"([A-Za-z_\u4e00-\u9fff][\w.\-]*)\s*[:=]\s*([-+]?\d+(?:\.\d+)?)")
KV_STR_PATTERN = re.compile(r"([A-Za-z_][\w.\-]*)\s*[:=]\s*([A-Za-z0-9_\-\.]+)")
NUM_PATTERN = re.compile(r"[-+]?\d+(?:\.\d+)?")
NODE_KEYS = ("node", "node_id", "id", "dev_id", "device", "addr")


def _flatten_json(obj: Any, prefix: str = "") -> tuple[dict[str, float], dict[str, Any]]:
    nums: dict[str, float] = {}
    meta: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, bool):
                meta[key] = v
                nums[key] = 1.0 if v else 0.0
            elif isinstance(v, (int, float)):
                nums[key] = float(v)
                meta[key] = v
            elif isinstance(v, dict):
                sub_nums, sub_meta = _flatten_json(v, key)
                nums.update(sub_nums)
                meta.update(sub_meta)
            elif isinstance(v, list):
                for idx, item in enumerate(v):
                    if isinstance(item, (int, float)):
                        nums[f"{key}[{idx}]"] = float(item)
            else:
                meta[key] = v
    return nums, meta


class TelemetryParser:
    def __init__(self, mode: str = "auto", custom_regex: str = r"([-+]?\d+(?:\.\d+)?)"):
        self.mode = mode
        self.custom_regex = custom_regex
        self._compiled_regex = self._compile(custom_regex)
        self._text_buf = bytearray()
        self._bin_buf = bytearray()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self._text_buf.clear()
        self._bin_buf.clear()

    def set_regex(self, pattern: str) -> None:
        self.custom_regex = pattern
        self._compiled_regex = self._compile(pattern)

    @staticmethod
    def _compile(pattern: str) -> re.Pattern | None:
        try:
            return re.compile(pattern)
        except re.error:
            return None

    def clear(self) -> None:
        self._text_buf.clear()
        self._bin_buf.clear()

    def feed(self, chunk: bytes) -> list[tuple[dict[str, float], dict[str, Any] | None]]:
        if not chunk:
            return []
        if self.mode == "justfloat":
            return self._feed_justfloat(chunk)

        self._text_buf.extend(chunk)
        if len(self._text_buf) > 16384:
            self._text_buf = self._text_buf[-8192:]

        results: list[tuple[dict[str, float], dict[str, Any] | None]] = []
        while True:
            nl_idx = self._text_buf.find(b"\n")
            cr_idx = self._text_buf.find(b"\r")
            if nl_idx == -1 and cr_idx == -1:
                break
            if nl_idx != -1 and cr_idx != -1:
                idx = min(nl_idx, cr_idx)
            else:
                idx = max(nl_idx, cr_idx)
            line_bytes = bytes(self._text_buf[:idx])
            del self._text_buf[: idx + 1]
            line = line_bytes.decode("utf-8", errors="ignore").strip()
            if not line:
                continue
            parsed = self.parse_line(line)
            if parsed[0] or parsed[1]:
                results.append(parsed)
        return results

    def _feed_justfloat(self, chunk: bytes) -> list[tuple[dict[str, float], dict[str, Any] | None]]:
        self._bin_buf.extend(chunk)
        if len(self._bin_buf) > 32768:
            self._bin_buf = self._bin_buf[-8192:]
        results = []
        while True:
            idx = self._bin_buf.find(JUSTFLOAT_TAIL)
            if idx == -1:
                break
            payload = bytes(self._bin_buf[:idx])
            del self._bin_buf[: idx + 4]
            usable = (len(payload) // 4) * 4
            if usable >= 4:
                count = usable // 4
                vals = struct.unpack(f"<{count}f", payload[:usable])
                channels = {f"CH{i}": float(v) for i, v in enumerate(vals)}
                results.append((channels, None))
        return results

    def parse_line(self, line: str) -> tuple[dict[str, float], dict[str, Any] | None]:
        mode = self.mode
        if mode == "auto":
            if line.startswith("{") and "}" in line:
                res = self._parse_json(line)
                if res[0] or res[1]:
                    return res
            if "=" in line or (":" in line and KV_PATTERN.search(line)):
                res = self._parse_kv(line)
                if res[0] or res[1]:
                    return res
            return self._parse_csv(line)
        if mode == "json":
            return self._parse_json(line)
        if mode == "kv":
            return self._parse_kv(line)
        if mode == "csv":
            return self._parse_csv(line)
        if mode == "regex":
            return self._parse_regex(line)
        return {}, None

    def _parse_json(self, line: str) -> tuple[dict[str, float], dict[str, Any] | None]:
        start = line.find("{")
        end = line.rfind("}")
        if start == -1 or end <= start:
            return {}, None
        try:
            obj = json.loads(line[start : end + 1])
        except Exception:
            return {}, None
        if not isinstance(obj, dict):
            return {}, None
        nums, meta = _flatten_json(obj)
        node_rec = self._extract_node_record(meta)
        return nums, node_rec

    def _parse_kv(self, line: str) -> tuple[dict[str, float], dict[str, Any] | None]:
        nums: dict[str, float] = {}
        meta: dict[str, Any] = {}
        for k, v in KV_STR_PATTERN.findall(line):
            meta[k] = v
        for k, v in KV_PATTERN.findall(line):
            try:
                nums[k] = float(v)
                meta[k] = float(v)
            except ValueError:
                pass
        node_rec = self._extract_node_record(meta)
        return nums, node_rec

    def _parse_csv(self, line: str) -> tuple[dict[str, float], dict[str, Any] | None]:
        if ":" in line and "," in line:
            prefix, rest = line.split(":", 1)
            if prefix.strip().isalpha():
                line = rest
        matches = NUM_PATTERN.findall(line)
        if not matches:
            return {}, None
        return {f"CH{i}": float(val) for i, val in enumerate(matches[:32])}, None

    def _parse_regex(self, line: str) -> tuple[dict[str, float], dict[str, Any] | None]:
        if not self._compiled_regex:
            return {}, None
        m = self._compiled_regex.search(line)
        if not m:
            return {}, None
        groups = m.groups() if m.groups() else (m.group(0),)
        channels: dict[str, float] = {}
        for i, g in enumerate(groups):
            try:
                channels[f"R{i}"] = float(g)
            except (TypeError, ValueError):
                pass
        return channels, None

    @staticmethod
    def _extract_node_record(meta: dict[str, Any]) -> dict[str, Any] | None:
        node_id = None
        for nk in NODE_KEYS:
            if nk in meta and str(meta[nk]).strip():
                node_id = str(meta[nk]).strip()
                break
        if node_id is None:
            return None
        rec = dict(meta)
        rec["_node_id"] = node_id
        return rec
