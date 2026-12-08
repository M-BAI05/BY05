import struct
import zlib

CHECKSUM_APPEND_OPTIONS = [
    "none",
    "crc16_modbus_le",
    "crc16_modbus_be",
    "crc16_ccitt",
    "crc8_maxim",
    "xor8",
    "sum8",
    "sum16_le",
    "sum16_be",
]


def crc8(data: bytes) -> int:
    crc = 0x00
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if (crc & 0x80) else (crc << 1) & 0xFF
    return crc


def crc8_maxim(data: bytes) -> int:
    crc = 0x00
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if (crc & 0x01) else (crc >> 1)
    return crc


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 0x0001) else (crc >> 1)
    return crc & 0xFFFF


def crc16_ccitt_false(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def crc16_xmodem(data: bytes) -> int:
    crc = 0x0000
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def crc32_ieee(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def xor8(data: bytes) -> int:
    v = 0
    for b in data:
        v ^= b
    return v & 0xFF


def sum8(data: bytes) -> int:
    return sum(data) & 0xFF


def sum16(data: bytes) -> int:
    return sum(data) & 0xFFFF


def lrc(data: bytes) -> int:
    return ((-sum(data)) & 0xFF)


def fletcher16(data: bytes) -> int:
    s1 = 0
    s2 = 0
    for b in data:
        s1 = (s1 + b) % 255
        s2 = (s2 + s1) % 255
    return ((s2 << 8) | s1) & 0xFFFF


def compute_all_checksums(data: bytes) -> list[dict]:
    specs = [
        ("CRC-8", crc8(data), 1),
        ("CRC-8/MAXIM", crc8_maxim(data), 1),
        ("CRC-16/MODBUS", crc16_modbus(data), 2),
        ("CRC-16/CCITT-FALSE", crc16_ccitt_false(data), 2),
        ("CRC-16/XMODEM", crc16_xmodem(data), 2),
        ("CRC-32/IEEE", crc32_ieee(data), 4),
        ("XOR-8", xor8(data), 1),
        ("SUM-8", sum8(data), 1),
        ("SUM-16", sum16(data), 2),
        ("LRC (Modbus ASCII)", lrc(data), 1),
        ("Fletcher-16", fletcher16(data), 2),
    ]
    rows = []
    for name, val, width in specs:
        be_bytes = val.to_bytes(width, "big")
        le_bytes = val.to_bytes(width, "little")
        rows.append(
            {
                "name": name,
                "value": val,
                "hex_be": format_hex(be_bytes),
                "hex_le": format_hex(le_bytes),
                "hex_word": f"0x{val:0{width * 2}X}",
                "dec": str(val),
            }
        )
    return rows


def append_checksum(data: bytes, algo: str) -> bytes:
    if not algo or algo == "none":
        return data
    if algo == "crc16_modbus_le":
        return data + struct.pack("<H", crc16_modbus(data))
    if algo == "crc16_modbus_be":
        return data + struct.pack(">H", crc16_modbus(data))
    if algo == "crc16_ccitt":
        return data + struct.pack(">H", crc16_ccitt_false(data))
    if algo == "crc8_maxim":
        return data + bytes([crc8_maxim(data)])
    if algo == "xor8":
        return data + bytes([xor8(data)])
    if algo == "sum8":
        return data + bytes([sum8(data)])
    if algo == "sum16_le":
        return data + struct.pack("<H", sum16(data))
    if algo == "sum16_be":
        return data + struct.pack(">H", sum16(data))
    return data


def parse_hex_string(text: str) -> bytes:
    cleaned = (
        text.replace("0x", " ")
        .replace("0X", " ")
        .replace(",", " ")
        .replace(";", " ")
        .replace("-", " ")
        .strip()
    )
    if not cleaned:
        return b""
    tokens = cleaned.split()
    if len(tokens) == 1 and len(tokens[0]) > 2:
        raw = tokens[0]
        if len(raw) % 2 != 0:
            raise ValueError("HEX string length must be even")
        return bytes.fromhex(raw)
    out = bytearray()
    for tok in tokens:
        if len(tok) % 2 == 1:
            tok = "0" + tok
        out.extend(bytes.fromhex(tok))
    return bytes(out)


def format_hex(data: bytes) -> str:
    return " ".join(f"{b:02X}" for b in data)


def format_hexdump(data: bytes, width: int = 16) -> str:
    lines = []
    for offset in range(0, len(data), width):
        chunk = data[offset : offset + width]
        hex_part = " ".join(f"{b:02X}" for b in chunk).ljust(width * 3 - 1)
        ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in chunk)
        lines.append(f"{offset:04X}  {hex_part}  |{ascii_part}|")
    return "\n".join(lines)


def unescape_text(text: str) -> str:
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "r":
                out.append("\r")
                i += 2
                continue
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
            if nxt == "x" and i + 3 < n:
                try:
                    out.append(chr(int(text[i + 2 : i + 4], 16)))
                    i += 4
                    continue
                except ValueError:
                    pass
        out.append(ch)
        i += 1
    return "".join(out)
