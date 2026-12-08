import sys
from pathlib import Path

import pyqtgraph as pg
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core import ConfigManager, TransportManager, i18n
from ui.main_window import MainWindow


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    pg.setConfigOptions(antialias=True, useOpenGL=False)

    app = QApplication(sys.argv)
    app.setApplicationName("BY05")

    config = ConfigManager()
    i18n.set_language(config.get("language", "zh_CN"))
    transport = TransportManager()

    win = MainWindow(config, transport)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
