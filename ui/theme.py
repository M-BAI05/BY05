from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

THEMES: dict[str, dict[str, str]] = {
    "day": {
        "id": "day",
        "name_key": "theme.day",
        "is_dark": "0",
        "bg": "#F3F6FB",
        "sidebar": "#EAEFF7",
        "surface": "#FFFFFF",
        "surface_alt": "#EDF2F8",
        "surface_hover": "#E2E8F2",
        "border": "#D2DCE8",
        "text": "#172130",
        "text_muted": "#5A6A80",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_text": "#FFFFFF",
        "rx": "#0F766E",
        "tx": "#1D4ED8",
        "sys": "#B45309",
        "err": "#DC2626",
        "ok": "#15803D",
        "plot_bg": "#FFFFFF",
        "plot_grid": "#DCE4F0",
    },
    "night": {
        "id": "night",
        "name_key": "theme.night",
        "is_dark": "1",
        "bg": "#0D131E",
        "sidebar": "#111927",
        "surface": "#162032",
        "surface_alt": "#1D2A40",
        "surface_hover": "#253550",
        "border": "#2B3B56",
        "text": "#E6EEF8",
        "text_muted": "#8DA2C0",
        "accent": "#38BDF8",
        "accent_hover": "#0EA5E9",
        "accent_text": "#081421",
        "rx": "#34D399",
        "tx": "#60A5FA",
        "sys": "#FBBF24",
        "err": "#F87171",
        "ok": "#4ADE80",
        "plot_bg": "#101726",
        "plot_grid": "#243248",
    },
    "eyecare_warm": {
        "id": "eyecare_warm",
        "name_key": "theme.eyecare_warm",
        "is_dark": "0",
        "bg": "#EDE9DC",
        "sidebar": "#E4DFCF",
        "surface": "#F7F3E8",
        "surface_alt": "#E7E2D2",
        "surface_hover": "#DDD6C3",
        "border": "#CFC7B2",
        "text": "#2D2A22",
        "text_muted": "#6B6556",
        "accent": "#2B7A69",
        "accent_hover": "#226355",
        "accent_text": "#FFFFFF",
        "rx": "#2D6A4F",
        "tx": "#935B24",
        "sys": "#9A6700",
        "err": "#B9382C",
        "ok": "#38761D",
        "plot_bg": "#F7F3E8",
        "plot_grid": "#DBD4C0",
    },
    "eyecare_dark": {
        "id": "eyecare_dark",
        "name_key": "theme.eyecare_dark",
        "is_dark": "1",
        "bg": "#111916",
        "sidebar": "#15201C",
        "surface": "#1B2723",
        "surface_alt": "#22322C",
        "surface_hover": "#2A3E36",
        "border": "#31463E",
        "text": "#D7E2DC",
        "text_muted": "#8AA297",
        "accent": "#4DB6AC",
        "accent_hover": "#3B9E94",
        "accent_text": "#0B1B18",
        "rx": "#81C784",
        "tx": "#7CC4FA",
        "sys": "#E0B354",
        "err": "#E57373",
        "ok": "#66BB6A",
        "plot_bg": "#151F1B",
        "plot_grid": "#273932",
    },
}

THEME_ORDER = ["day", "night", "eyecare_warm", "eyecare_dark"]


def get_theme(theme_id: str) -> dict[str, str]:
    return THEMES.get(theme_id, THEMES["night"])


def scaled_px(base: float, scale: float, minimum: int = 1) -> int:
    return max(minimum, int(round(base * scale)))


def apply_palette(app: QApplication, theme_id: str) -> None:
    t = get_theme(theme_id)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["surface_alt"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["surface_alt"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(t["accent_text"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["surface"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text"]))
    app.setPalette(pal)


def build_stylesheet(theme_id: str, scale: float) -> str:
    t = get_theme(theme_id)
    fs = scaled_px(13, scale, 10)
    fs_sm = scaled_px(11.5, scale, 9)
    fs_title = scaled_px(16, scale, 12)
    fs_kpi = scaled_px(20, scale, 14)
    fs_mono = scaled_px(12.5, scale, 9)
    pad_v = scaled_px(5, scale, 3)
    pad_h = scaled_px(10, scale, 6)
    rad = scaled_px(6, scale, 3)
    rad_lg = scaled_px(10, scale, 5)
    ctrl_h = scaled_px(28, scale, 20)
    nav_h = scaled_px(38, scale, 26)
    sb_w = scaled_px(9, scale, 6)

    return f"""
    QWidget {{
        font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
        font-size: {fs}px;
        color: {t['text']};
    }}
    QMainWindow, QDialog {{
        background-color: {t['bg']};
    }}
    QFrame#SidebarFrame {{
        background-color: {t['sidebar']};
        border-right: 1px solid {t['border']};
    }}
    QFrame#HeaderFrame {{
        background-color: {t['surface']};
        border-bottom: 1px solid {t['border']};
    }}
    QFrame#ConnectionBarFrame {{
        background-color: {t['surface']};
        border-bottom: 1px solid {t['border']};
    }}
    QFrame#FooterFrame {{
        background-color: {t['sidebar']};
        border-top: 1px solid {t['border']};
    }}
    QFrame[card="true"] {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: {rad_lg}px;
    }}
    QLabel#PageTitle {{
        font-size: {fs_title}px;
        font-weight: 700;
        color: {t['text']};
    }}
    QLabel[muted="true"] {{
        color: {t['text_muted']};
        font-size: {fs_sm}px;
    }}
    QLabel[kpi="true"] {{
        font-size: {fs_kpi}px;
        font-weight: 700;
        color: {t['accent']};
    }}
    QLabel[pill="ok"] {{
        background-color: {t['ok']};
        color: #FFFFFF;
        border-radius: {rad}px;
        padding: {scaled_px(2, scale)}px {scaled_px(8, scale)}px;
        font-weight: 600;
        font-size: {fs_sm}px;
    }}
    QLabel[pill="off"] {{
        background-color: {t['surface_alt']};
        color: {t['text_muted']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        padding: {scaled_px(2, scale)}px {scaled_px(8, scale)}px;
        font-size: {fs_sm}px;
    }}
    QPushButton {{
        background-color: {t['surface_alt']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        padding: {pad_v}px {pad_h}px;
        min-height: {ctrl_h}px;
    }}
    QPushButton:hover {{
        background-color: {t['surface_hover']};
        border-color: {t['accent']};
    }}
    QPushButton:pressed {{
        background-color: {t['border']};
    }}
    QPushButton:disabled {{
        color: {t['text_muted']};
        opacity: 0.6;
    }}
    QPushButton[variant="primary"] {{
        background-color: {t['accent']};
        color: {t['accent_text']};
        border: 1px solid {t['accent']};
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{
        background-color: {t['accent_hover']};
    }}
    QPushButton[variant="danger"] {{
        background-color: {t['err']};
        color: #FFFFFF;
        border: 1px solid {t['err']};
        font-weight: 600;
    }}
    QPushButton[variant="success"] {{
        background-color: {t['ok']};
        color: #FFFFFF;
        border: 1px solid {t['ok']};
        font-weight: 600;
    }}
    QPushButton[variant="nav"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {rad}px;
        text-align: left;
        padding: {scaled_px(6, scale)}px {scaled_px(10, scale)}px;
        min-height: {nav_h}px;
        font-weight: 500;
    }}
    QPushButton[variant="nav"]:hover {{
        background-color: {t['surface_hover']};
    }}
    QPushButton[variant="nav"]:checked {{
        background-color: {t['accent']};
        color: {t['accent_text']};
        font-weight: 700;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        padding: {scaled_px(3, scale, 2)}px {scaled_px(8, scale, 4)}px;
        min-height: {ctrl_h}px;
        selection-background-color: {t['accent']};
        selection-color: {t['accent_text']};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border: 1px solid {t['accent']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        selection-background-color: {t['accent']};
        selection-color: {t['accent_text']};
    }}
    QPlainTextEdit, QTextEdit {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        padding: {scaled_px(6, scale)}px;
    }}
    QPlainTextEdit[mono="true"], QTextEdit[mono="true"], QLineEdit[mono="true"] {{
        font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
        font-size: {fs_mono}px;
    }}
    QTableWidget, QTreeWidget, QListWidget {{
        background-color: {t['surface']};
        alternate-background-color: {t['surface_alt']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        gridline-color: {t['border']};
    }}
    QHeaderView::section {{
        background-color: {t['surface_alt']};
        color: {t['text']};
        border: none;
        border-right: 1px solid {t['border']};
        border-bottom: 1px solid {t['border']};
        padding: {scaled_px(5, scale)}px {scaled_px(8, scale)}px;
        font-weight: 600;
    }}
    QTabWidget::pane {{
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        background-color: {t['surface']};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {t['surface_alt']};
        color: {t['text_muted']};
        border: 1px solid {t['border']};
        border-bottom: none;
        border-top-left-radius: {rad}px;
        border-top-right-radius: {rad}px;
        padding: {scaled_px(6, scale)}px {scaled_px(14, scale)}px;
        margin-right: 2px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        background-color: {t['surface']};
        color: {t['accent']};
        font-weight: 700;
        border-bottom: 2px solid {t['accent']};
    }}
    QGroupBox {{
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        margin-top: {scaled_px(10, scale)}px;
        padding: {scaled_px(10, scale)}px {scaled_px(8, scale)}px {scaled_px(8, scale)}px {scaled_px(8, scale)}px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: {scaled_px(10, scale)}px;
        padding: 0 {scaled_px(5, scale)}px;
        color: {t['accent']};
    }}
    QSplitter::handle {{
        background-color: {t['border']};
    }}
    QSplitter::handle:horizontal {{
        width: {scaled_px(3, scale, 2)}px;
    }}
    QSplitter::handle:vertical {{
        height: {scaled_px(3, scale, 2)}px;
    }}
    QCheckBox, QRadioButton {{
        spacing: {scaled_px(6, scale)}px;
    }}
    QProgressBar {{
        background-color: {t['surface_alt']};
        border: 1px solid {t['border']};
        border-radius: {rad}px;
        text-align: center;
        min-height: {scaled_px(16, scale, 12)}px;
    }}
    QProgressBar::chunk {{
        background-color: {t['accent']};
        border-radius: {rad}px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: {sb_w}px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {t['border']};
        border-radius: {max(2, sb_w // 2)}px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {t['text_muted']};
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: {sb_w}px;
        margin: 0;
    }}
    QScrollBar::handle:horizontal {{
        background: {t['border']};
        border-radius: {max(2, sb_w // 2)}px;
        min-width: 24px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0px;
        height: 0px;
    }}
    """
