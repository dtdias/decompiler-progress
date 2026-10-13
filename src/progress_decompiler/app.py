"""Desktop application entrypoint with lazy PySide6 import."""

from __future__ import annotations

import sys

from .config import load_config


def main(argv: list[str] | None = None) -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as error:
        raise RuntimeError("PySide6 is required; install the desktop extra") from error

    from .gui.main_window import MainWindow

    application = QApplication(argv if argv is not None else sys.argv)
    window = MainWindow(load_config())
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
