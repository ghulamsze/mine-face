import sys
import os
import ctypes
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from app.controller import ApplicationController
from ui.main_window import MainWindow


def main():
    # Set Windows taskbar AppUserModelID agar icon.ico muncul di taskbar/tab
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mineface.minecraft.face.app")
    except Exception:
        pass

    qt_app = QApplication(sys.argv)

    icon_path = Path(__file__).resolve().parent / "icon.ico"
    if icon_path.exists():
        qt_app.setWindowIcon(QIcon(str(icon_path)))

    controller = ApplicationController()
    window = MainWindow(controller)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))

    # Show window immediately while camera + ML models boot asynchronously in background
    window.show()
    controller.start(async_init=True)

    return qt_app.exec()


if __name__ == "__main__":

    sys.exit(main())