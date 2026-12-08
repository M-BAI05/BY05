import math


def calc_lora_toa(
    sf: int = 7,
    bw_khz: float = 125.0,
    cr: int = 1,
    payload_len: int = 10,
    preamble_len: int = 8,
    explicit_header: bool = True,
    crc_on: bool = True,
    ldro: str = "auto",
) -> dict:
    sf = max(5, min(12, int(sf)))
    bw_hz = float(bw_khz) * 1000.0
    cr = max(1, min(4, int(cr)))
    payload_len = max(0, min(255, int(payload_len)))
    preamble_len = max(6, int(preamble_len))

    t_sym_ms = (2 ** sf) / bw_hz * 1000.0
    if ldro == "on":
        de = 1
    elif ldro == "off":
        de = 0
    else:
        de = 1 if t_sym_ms >= 16.0 else 0

    ih = 0 if explicit_header else 1
    crc = 1 if crc_on else 0

    t_preamble_ms = (preamble_len + 4.25) * t_sym_ms

    numerator = 8 * payload_len - 4 * sf + 28 + 16 * crc - 20 * ih
    denominator = 4 * (sf - 2 * de)
    payload_symb_nb = 8 + max(math.ceil(numerator / denominator) * (cr + 4), 0)
    t_payload_ms = payload_symb_nb * t_sym_ms
    toa_ms = t_preamble_ms + t_payload_ms

    bitrate_bps = sf * (4.0 / (4.0 + cr)) * (bw_hz / (2 ** sf))
    max_pkts_1pct = int(36000.0 / toa_ms) if toa_ms > 0 else 0

    return {
        "t_sym_ms": t_sym_ms,
        "t_preamble_ms": t_preamble_ms,
        "payload_symbols": int(payload_symb_nb),
        "t_payload_ms": t_payload_ms,
        "toa_ms": toa_ms,
        "bitrate_bps": bitrate_bps,
        "ldro_active": bool(de),
        "max_packets_per_hour_1pct": max_pkts_1pct,
    }
