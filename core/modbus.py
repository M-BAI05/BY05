import struct
from .checksum import crc16_modbus

MODBUS_FUNCTIONS = {
    1: "0x01 Read Coils",
    2: "0x02 Read Discrete Inputs",
    3: "0x03 Read Holding Registers",
    4: "0x04 Read Input Registers",
    5: "0x05 Write Single Coil",
    6: "0x06 Write Single Register",
    16: "0x10 Write Multiple Registers",
}


def build_rtu_request(
    slave: int,
    func: int,
    start_addr: int,
    count_or_val: int,
    multi_vals: list[int] | None = None,
) -> bytes:
    slave &= 0xFF
    func &= 0xFF
    start_addr &= 0xFFFF

    if func in (1, 2, 3, 4):
        pdu = struct.pack(">BBHH", slave, func, start_addr, count_or_val & 0xFFFF)
    elif func == 5:
        val = 0xFF00 if count_or_val else 0x0000
        pdu = struct.pack(">BBHH", slave, func, start_addr, val)
    elif func == 6:
        pdu = struct.pack(">BBHH", slave, func, start_addr, count_or_val & 0xFFFF)
    elif func == 16:
        vals = multi_vals if multi_vals else [count_or_val & 0xFFFF]
        qty = len(vals)
        byte_count = qty * 2
        pdu = struct.pack(">BBHHB", slave, func, start_addr, qty, byte_count) + b"".join(
            struct.pack(">H", v & 0xFFFF) for v in vals
        )
    else:
        raise ValueError(f"Unsupported Modbus function code: {func}")

    crc = crc16_modbus(pdu)
    return pdu + struct.pack("<H", crc)


def parse_rtu_response(frame: bytes, start_addr: int = 0) -> dict:
    if len(frame) < 5:
        return {"ok": False, "error": "Frame too short (<5 bytes)", "crc_ok": False}

    payload, recv_crc = frame[:-2], struct.unpack("<H", frame[-2:])[0]
    calc_crc = crc16_modbus(payload)
    crc_ok = recv_crc == calc_crc
    if not crc_ok:
        return {
            "ok": False,
            "crc_ok": False,
            "error": f"CRC mismatch: recv 0x{recv_crc:04X} != calc 0x{calc_crc:04X}",
        }

    slave = frame[0]
    func = frame[1]
    if func & 0x80:
        exc_code = frame[2] if len(frame) >= 5 else 0
        return {
            "ok": False,
            "crc_ok": True,
            "slave": slave,
            "func": func & 0x7F,
            "exception": exc_code,
            "error": f"Modbus exception 0x{exc_code:02X}",
        }

    rows = []
    if func in (1, 2):
        byte_cnt = frame[2]
        data_bytes = frame[3 : 3 + byte_cnt]
        bit_idx = 0
        for b in data_bytes:
            for bit in range(8):
                val = (b >> bit) & 1
                rows.append(
                    {
                        "addr": start_addr + bit_idx,
                        "u16": val,
                        "i16": val,
                        "hex": f"0x{val:04X}",
                        "bin": str(val),
                        "f32_be": "-",
                        "f32_le": "-",
                    }
                )
                bit_idx += 1
    elif func in (3, 4):
        byte_cnt = frame[2]
        reg_bytes = frame[3 : 3 + byte_cnt]
        regs = [struct.unpack(">H", reg_bytes[i : i + 2])[0] for i in range(0, len(reg_bytes) - 1, 2)]
        for i, u16 in enumerate(regs):
            i16 = struct.unpack(">h", struct.pack(">H", u16))[0]
            f32_be = "-"
            f32_le = "-"
            if i + 1 < len(regs):
                pair_be = struct.pack(">HH", u16, regs[i + 1])
                pair_le = struct.pack("<HH", u16, regs[i + 1])
                f32_be = f"{struct.unpack('>f', pair_be)[0]:.4g}"
                f32_le = f"{struct.unpack('<f', pair_le)[0]:.4g}"
            rows.append(
                {
                    "addr": start_addr + i,
                    "u16": u16,
                    "i16": i16,
                    "hex": f"0x{u16:04X}",
                    "bin": f"{u16:016b}",
                    "f32_be": f32_be,
                    "f32_le": f32_le,
                }
            )
    elif func in (5, 6, 16) and len(frame) >= 8:
        addr, val = struct.unpack(">HH", frame[2:6])
        rows.append(
            {
                "addr": addr,
                "u16": val,
                "i16": struct.unpack(">h", struct.pack(">H", val))[0],
                "hex": f"0x{val:04X}",
                "bin": f"{val:016b}",
                "f32_be": "-",
                "f32_le": "-",
            }
        )

    return {"ok": True, "crc_ok": True, "slave": slave, "func": func, "rows": rows}
