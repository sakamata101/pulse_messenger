from __future__ import annotations

import logging
import signal
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication

from pulse_messenger.config import APP_NAME, ORGANIZATION_NAME
from pulse_messenger.gui.main_window import MainWindow
from pulse_messenger.utils.helpers import default_username

def configure_system_font(app: QApplication) -> None:
    """Select a real platform font instead of Qt's placeholder Sans Serif family."""
    if sys.platform == "darwin":
        candidates = [".AppleSystemUIFont", "Helvetica Neue", "Helvetica"]
    elif sys.platform.startswith("win"):
        candidates = ["Segoe UI", "Arial"]
    else:
        candidates = ["Roboto", "Ubuntu", "DejaVu Sans", "Liberation Sans", "Arial"]

    available = set(QFontDatabase.families())
    for family in candidates:
        if family in available:
            app.setFont(QFont(family))
            return


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(ORGANIZATION_NAME)
    app = QApplication(sys.argv)
    configure_system_font(app)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    # Periodically return to Python bytecode so the SIGINT handler is serviced
    # promptly while Qt's native event loop is active.
    signal_timer = QTimer(app)
    signal_timer.timeout.connect(lambda: None)
    signal_timer.start(250)

    settings = QSettings(ORGANIZATION_NAME, APP_NAME)
    username = settings.value("username", default_username(), type=str)
    window = MainWindow(username=username)
    signal.signal(signal.SIGINT, lambda *_: window.close())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
