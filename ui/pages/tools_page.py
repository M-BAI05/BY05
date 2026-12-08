import struct

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import calc_lora_toa, compute_all_checksums, format_hex, parse_hex_string, tr
from ui.flow_layout import FlowLayout


class ToolsPage(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._syncing_radix = False
        self._syncing_bits = False
        self._reg_val = 0x1234ABCD
        self._bit_btns: list[QPushButton] = []

        self._build_ui()
        self.retranslate_ui()
        self._recalc_crc()
        self._recalc_from_hex_bytes(b"\x00\x00\x48\x42")
        self._sync_bit_ui()
        self._recalc_lora()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_crc_tab(), "")
        self.tabs.addTab(self._build_radix_tab(), "")
        self.tabs.addTab(self._build_bitfield_tab(), "")
        self.tabs.addTab(self._build_lora_tab(), "")

    # --- 1. Checksum Calculator ---
    def _build_crc_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)
        top = QHBoxLayout()
        self.lbl_crc_in = QLabel()
        self.chk_crc_hex = QCheckBox()
        self.chk_crc_hex.setChecked(True)
        top.addWidget(self.lbl_crc_in)
        top.addWidget(self.chk_crc_hex)
        top.addStretch(1)
        lay.addLayout(top)

        self.ed_crc_in = QPlainTextEdit("01 03 00 00 00 06")
        self.ed_crc_in.setProperty("mono", "true")
        self.ed_crc_in.setMaximumHeight(85)
        lay.addWidget(self.ed_crc_in)

        self.tbl_crc = QTableWidget(0, 5)
        self.tbl_crc.verticalHeader().setVisible(False)
        self.tbl_crc.setAlternatingRowColors(True)
        self.tbl_crc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tbl_crc, 1)

        self.ed_crc_in.textChanged.connect(self._recalc_crc)
        self.chk_crc_hex.toggled.connect(self._recalc_crc)
        return w

    def _recalc_crc(self) -> None:
        txt = self.ed_crc_in.toPlainText()
        try:
            data = parse_hex_string(txt) if self.chk_crc_hex.isChecked() else txt.encode("utf-8")
        except ValueError:
            self.tbl_crc.setRowCount(0)
            return
        rows = compute_all_checksums(data)
        self.tbl_crc.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.tbl_crc.setItem(i, 0, QTableWidgetItem(r["name"]))
            self.tbl_crc.setItem(i, 1, QTableWidgetItem(r["hex_be"]))
            self.tbl_crc.setItem(i, 2, QTableWidgetItem(r["hex_le"]))
            self.tbl_crc.setItem(i, 3, QTableWidgetItem(r["dec"]))
            btn = QPushButton(tr("tools.copy"))
            btn.clicked.connect(lambda _, v=r["hex_le"]: QApplication.clipboard().setText(v))
            self.tbl_crc.setCellWidget(i, 4, btn)

    # --- 2. Radix & IEEE-754 ---
    def _build_radix_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setSpacing(8)

        self.lbl_endian = QLabel()
        self.cmb_endian = QComboBox()
        self.cmb_endian.addItem("", "<")
        self.cmb_endian.addItem("", ">")
        form.addRow(self.lbl_endian, self.cmb_endian)

        self.ed_rx_hex = QLineEdit()
        self.ed_rx_hex.setProperty("mono", "true")
        self.ed_rx_bin = QLineEdit()
        self.ed_rx_bin.setProperty("mono", "true")
        self.ed_rx_dec = QLineEdit()
        self.ed_rx_i16 = QLineEdit()
        self.ed_rx_i32 = QLineEdit()
        self.ed_rx_f32 = QLineEdit()
        self.ed_rx_f64 = QLineEdit()
        self.ed_rx_ascii = QLineEdit()

        for lbl, ed in (
            ("HEX Bytes", self.ed_rx_hex),
            ("Binary", self.ed_rx_bin),
            ("UINT (Dec)", self.ed_rx_dec),
            ("INT16", self.ed_rx_i16),
            ("INT32", self.ed_rx_i32),
            ("Float32 (IEEE-754)", self.ed_rx_f32),
            ("Float64 (Double)", self.ed_rx_f64),
            ("ASCII", self.ed_rx_ascii),
        ):
            form.addRow(lbl, ed)

        self.cmb_endian.currentIndexChanged.connect(lambda: self._on_radix_edit("hex"))
        self.ed_rx_hex.editingFinished.connect(lambda: self._on_radix_edit("hex"))
        self.ed_rx_bin.editingFinished.connect(lambda: self._on_radix_edit("bin"))
        self.ed_rx_dec.editingFinished.connect(lambda: self._on_radix_edit("dec"))
        self.ed_rx_i16.editingFinished.connect(lambda: self._on_radix_edit("i16"))
        self.ed_rx_i32.editingFinished.connect(lambda: self._on_radix_edit("i32"))
        self.ed_rx_f32.editingFinished.connect(lambda: self._on_radix_edit("f32"))
        self.ed_rx_f64.editingFinished.connect(lambda: self._on_radix_edit("f64"))
        self.ed_rx_ascii.editingFinished.connect(lambda: self._on_radix_edit("ascii"))

        scroll.setWidget(inner)
        return scroll

    def _on_radix_edit(self, source: str) -> None:
        if self._syncing_radix:
            return
        end = self.cmb_endian.currentData() or "<"
        try:
            if source == "hex":
                raw = parse_hex_string(self.ed_rx_hex.text())
            elif source == "bin":
                b_txt = self.ed_rx_bin.text().replace(" ", "")
                val = int(b_txt or "0", 2)
                nbytes = max(1, (len(b_txt) + 7) // 8)
                raw = val.to_bytes(nbytes, "big" if end == ">" else "little")
            elif source == "dec":
                val = int(self.ed_rx_dec.text().strip(), 0)
                nbytes = 4 if val <= 0xFFFFFFFF else 8
                raw = val.to_bytes(nbytes, "big" if end == ">" else "little", signed=False)
            elif source == "i16":
                raw = struct.pack(f"{end}h", int(self.ed_rx_i16.text().strip()))
            elif source == "i32":
                raw = struct.pack(f"{end}i", int(self.ed_rx_i32.text().strip()))
            elif source == "f32":
                raw = struct.pack(f"{end}f", float(self.ed_rx_f32.text().strip()))
            elif source == "f64":
                raw = struct.pack(f"{end}d", float(self.ed_rx_f64.text().strip()))
            else:
                raw = self.ed_rx_ascii.text().encode("utf-8")
            self._recalc_from_hex_bytes(raw)
        except Exception:
            pass

    def _recalc_from_hex_bytes(self, raw: bytes) -> None:
        if not raw:
            return
        self._syncing_radix = True
        end = self.cmb_endian.currentData() or "<"
        byteorder = "big" if end == ">" else "little"
        self.ed_rx_hex.setText(format_hex(raw))
        self.ed_rx_bin.setText(" ".join(f"{b:08b}" for b in raw))
        self.ed_rx_dec.setText(str(int.from_bytes(raw, byteorder, signed=False)))
        p2 = (raw + b"\x00\x00")[:2]
        p4 = (raw + b"\x00" * 4)[:4]
        p8 = (raw + b"\x00" * 8)[:8]
        self.ed_rx_i16.setText(str(struct.unpack(f"{end}h", p2)[0]))
        self.ed_rx_i32.setText(str(struct.unpack(f"{end}i", p4)[0]))
        self.ed_rx_f32.setText(f"{struct.unpack(f'{end}f', p4)[0]:.6g}")
        self.ed_rx_f64.setText(f"{struct.unpack(f'{end}d', p8)[0]:.10g}")
        self.ed_rx_ascii.setText("".join(chr(b) if 32 <= b <= 126 else "." for b in raw))
        self._syncing_radix = False

    # --- 3. 32-bit Register Bitfield ---
    def _build_bitfield_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)

        top = FlowLayout(margin=0, h_spacing=6, v_spacing=4)
        self.ed_bit_hex = QLineEdit()
        self.ed_bit_hex.setProperty("mono", "true")
        self.ed_bit_dec = QLineEdit()
        self.btn_bit_zero = QPushButton()
        self.btn_bit_inv = QPushButton()
        for item in (QLabel("HEX:"), self.ed_bit_hex, QLabel("DEC:"), self.ed_bit_dec, self.btn_bit_zero, self.btn_bit_inv):
            top.addWidget(item)
        lay.addLayout(top)

        grid_card = QFrame()
        grid_card.setProperty("card", "true")
        grid = QGridLayout(grid_card)
        grid.setSpacing(4)
        self._bit_btns = [None] * 32
        for bit in range(31, -1, -1):
            byte_row = 3 - (bit // 8)
            col_in_row = 7 - (bit % 8)
            lbl = QLabel(str(bit))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setProperty("muted", "true")
            btn = QPushButton("0")
            btn.setCheckable(True)
            btn.setMinimumWidth(28)
            btn.clicked.connect(lambda checked, b=bit: self._toggle_bit(b, checked))
            grid.addWidget(lbl, byte_row * 2, col_in_row)
            grid.addWidget(btn, byte_row * 2 + 1, col_in_row)
            self._bit_btns[bit] = btn
        lay.addWidget(grid_card)

        sl_row = FlowLayout(margin=0, h_spacing=8, v_spacing=4)
        self.lbl_slice = QLabel()
        self.lbl_msb = QLabel()
        self.sp_msb = QSpinBox()
        self.sp_msb.setRange(0, 31)
        self.sp_msb.setValue(15)
        self.lbl_lsb = QLabel()
        self.sp_lsb = QSpinBox()
        self.sp_lsb.setRange(0, 31)
        self.sp_lsb.setValue(8)
        self.lbl_slice_res = QLabel("-")
        self.lbl_slice_res.setProperty("kpi", "true")
        for item in (self.lbl_slice, self.lbl_msb, self.sp_msb, self.lbl_lsb, self.sp_lsb, self.lbl_slice_res):
            sl_row.addWidget(item)
        lay.addLayout(sl_row)
        lay.addStretch(1)

        self.ed_bit_hex.editingFinished.connect(self._on_bit_hex_edit)
        self.ed_bit_dec.editingFinished.connect(self._on_bit_dec_edit)
        self.btn_bit_zero.clicked.connect(lambda: self._set_reg(0))
        self.btn_bit_inv.clicked.connect(lambda: self._set_reg(self._reg_val ^ 0xFFFFFFFF))
        self.sp_msb.valueChanged.connect(self._update_slice)
        self.sp_lsb.valueChanged.connect(self._update_slice)
        scroll.setWidget(w)
        return scroll

    def _set_reg(self, val: int) -> None:
        self._reg_val = val & 0xFFFFFFFF
        self._sync_bit_ui()

    def _toggle_bit(self, bit: int, on: bool) -> None:
        if on:
            self._reg_val |= 1 << bit
        else:
            self._reg_val &= ~(1 << bit)
        self._sync_bit_ui()

    def _on_bit_hex_edit(self) -> None:
        try:
            self._set_reg(int(self.ed_bit_hex.text().strip(), 16))
        except ValueError:
            pass

    def _on_bit_dec_edit(self) -> None:
        try:
            self._set_reg(int(self.ed_bit_dec.text().strip(), 10))
        except ValueError:
            pass

    def _sync_bit_ui(self) -> None:
        self.ed_bit_hex.setText(f"0x{self._reg_val:08X}")
        self.ed_bit_dec.setText(str(self._reg_val))
        for b in range(32):
            bit_on = bool((self._reg_val >> b) & 1)
            btn = self._bit_btns[b]
            btn.blockSignals(True)
            btn.setChecked(bit_on)
            btn.setText("1" if bit_on else "0")
            btn.setProperty("variant", "primary" if bit_on else "")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.blockSignals(False)
        self._update_slice()

    def _update_slice(self) -> None:
        msb = max(self.sp_msb.value(), self.sp_lsb.value())
        lsb = min(self.sp_msb.value(), self.sp_lsb.value())
        width = msb - lsb + 1
        mask = (1 << width) - 1
        val = (self._reg_val >> lsb) & mask
        self.lbl_slice_res.setText(f"[{msb}:{lsb}] = {val} (0x{val:X})  |  (reg >> {lsb}) & 0x{mask:X}")

    # --- 4. LoRa Air-Time Calculator ---
    def _build_lora_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setSpacing(12)

        left = QFrame()
        left.setProperty("card", "true")
        form = QFormLayout(left)
        form.setSpacing(8)
        self.sp_sf = QSpinBox()
        self.sp_sf.setRange(5, 12)
        self.sp_sf.setValue(7)
        self.cmb_bw = QComboBox()
        for bw in (7.8, 10.4, 15.6, 20.8, 31.25, 41.7, 62.5, 125.0, 250.0, 500.0):
            self.cmb_bw.addItem(f"{bw:g}", bw)
        self.cmb_bw.setCurrentText("125")
        self.cmb_cr = QComboBox()
        for cr, lbl in ((1, "4/5"), (2, "4/6"), (3, "4/7"), (4, "4/8")):
            self.cmb_cr.addItem(lbl, cr)
        self.sp_plen = QSpinBox()
        self.sp_plen.setRange(0, 255)
        self.sp_plen.setValue(24)
        self.sp_pre = QSpinBox()
        self.sp_pre.setRange(6, 65535)
        self.sp_pre.setValue(8)
        self.chk_hdr = QCheckBox()
        self.chk_hdr.setChecked(True)
        self.chk_lora_crc = QCheckBox()
        self.chk_lora_crc.setChecked(True)
        self.cmb_ldro = QComboBox()
        self.cmb_ldro.addItems(["auto", "on", "off"])

        self.lbl_sf = QLabel()
        self.lbl_bw = QLabel()
        self.lbl_cr = QLabel()
        self.lbl_plen = QLabel()
        self.lbl_pre = QLabel()
        self.lbl_hdr = QLabel()
        self.lbl_lcrc = QLabel()
        self.lbl_ldro = QLabel()

        form.addRow(self.lbl_sf, self.sp_sf)
        form.addRow(self.lbl_bw, self.cmb_bw)
        form.addRow(self.lbl_cr, self.cmb_cr)
        form.addRow(self.lbl_plen, self.sp_plen)
        form.addRow(self.lbl_pre, self.sp_pre)
        form.addRow(self.lbl_hdr, self.chk_hdr)
        form.addRow(self.lbl_lcrc, self.chk_lora_crc)
        form.addRow(self.lbl_ldro, self.cmb_ldro)
        lay.addWidget(left, 1)

        right = QFrame()
        right.setProperty("card", "true")
        rform = QFormLayout(right)
        rform.setSpacing(10)
        self.lbl_res_tsym = QLabel()
        self.lbl_val_tsym = QLabel("-")
        self.lbl_res_tpre = QLabel()
        self.lbl_val_tpre = QLabel("-")
        self.lbl_res_nsym = QLabel()
        self.lbl_val_nsym = QLabel("-")
        self.lbl_res_toa = QLabel()
        self.lbl_val_toa = QLabel("-")
        self.lbl_val_toa.setProperty("kpi", "true")
        self.lbl_res_bps = QLabel()
        self.lbl_val_bps = QLabel("-")
        self.lbl_res_duty = QLabel()
        self.lbl_val_duty = QLabel("-")

        for l, v in (
            (self.lbl_res_tsym, self.lbl_val_tsym),
            (self.lbl_res_tpre, self.lbl_val_tpre),
            (self.lbl_res_nsym, self.lbl_val_nsym),
            (self.lbl_res_toa, self.lbl_val_toa),
            (self.lbl_res_bps, self.lbl_val_bps),
            (self.lbl_res_duty, self.lbl_val_duty),
        ):
            rform.addRow(l, v)
        lay.addWidget(right, 1)

        for sig in (
            self.sp_sf.valueChanged,
            self.cmb_bw.currentIndexChanged,
            self.cmb_cr.currentIndexChanged,
            self.sp_plen.valueChanged,
            self.sp_pre.valueChanged,
            self.chk_hdr.toggled,
            self.chk_lora_crc.toggled,
            self.cmb_ldro.currentIndexChanged,
        ):
            sig.connect(self._recalc_lora)
        scroll.setWidget(w)
        return scroll

    def _recalc_lora(self) -> None:
        res = calc_lora_toa(
            sf=self.sp_sf.value(),
            bw_khz=float(self.cmb_bw.currentData() or 125.0),
            cr=int(self.cmb_cr.currentData() or 1),
            payload_len=self.sp_plen.value(),
            preamble_len=self.sp_pre.value(),
            explicit_header=self.chk_hdr.isChecked(),
            crc_on=self.chk_lora_crc.isChecked(),
            ldro=self.cmb_ldro.currentText(),
        )
        self.lbl_val_tsym.setText(f"{res['t_sym_ms']:.3f} ms (LDRO={'ON' if res['ldro_active'] else 'OFF'})")
        self.lbl_val_tpre.setText(f"{res['t_preamble_ms']:.3f} ms")
        self.lbl_val_nsym.setText(str(res["payload_symbols"]))
        self.lbl_val_toa.setText(f"{res['toa_ms']:.2f} ms")
        self.lbl_val_bps.setText(f"{res['bitrate_bps']:.1f} bps")
        self.lbl_val_duty.setText(f"{res['max_packets_per_hour_1pct']} pkt/h")

    def retranslate_ui(self) -> None:
        self.tabs.setTabText(0, tr("tools.tab.crc"))
        self.tabs.setTabText(1, tr("tools.tab.radix"))
        self.tabs.setTabText(2, tr("tools.tab.bitfield"))
        self.tabs.setTabText(3, tr("tools.tab.lora"))

        self.lbl_crc_in.setText(tr("tools.crc.input"))
        self.chk_crc_hex.setText(tr("tools.crc.hex_mode"))
        self.tbl_crc.setHorizontalHeaderLabels([
            tr("tools.crc.algo"), tr("tools.crc.hex_be"), tr("tools.crc.hex_le"), tr("tools.crc.dec"), tr("tools.copy"),
        ])
        self._recalc_crc()

        self.lbl_endian.setText(tr("tools.radix.endian"))
        self.cmb_endian.setItemText(0, tr("tools.radix.little"))
        self.cmb_endian.setItemText(1, tr("tools.radix.big"))

        self.btn_bit_zero.setText(tr("tools.bit.clear"))
        self.btn_bit_inv.setText(tr("tools.bit.invert"))
        self.lbl_slice.setText(tr("tools.bit.slice"))
        self.lbl_msb.setText(tr("tools.bit.msb"))
        self.lbl_lsb.setText(tr("tools.bit.lsb"))

        self.lbl_sf.setText(tr("tools.lora.sf"))
        self.lbl_bw.setText(tr("tools.lora.bw"))
        self.lbl_cr.setText(tr("tools.lora.cr"))
        self.lbl_plen.setText(tr("tools.lora.len"))
        self.lbl_pre.setText(tr("tools.lora.pre"))
        self.lbl_hdr.setText(tr("tools.lora.hdr"))
        self.lbl_lcrc.setText(tr("tools.lora.crc"))
        self.lbl_ldro.setText(tr("tools.lora.ldro"))
        self.lbl_res_tsym.setText(tr("tools.lora.res.tsym"))
        self.lbl_res_tpre.setText(tr("tools.lora.res.tpre"))
        self.lbl_res_nsym.setText(tr("tools.lora.res.nsym"))
        self.lbl_res_toa.setText(tr("tools.lora.res.toa"))
        self.lbl_res_bps.setText(tr("tools.lora.res.bps"))
        self.lbl_res_duty.setText(tr("tools.lora.res.duty"))

    def apply_theme(self, theme: dict[str, str], scale: float) -> None:
        pass
