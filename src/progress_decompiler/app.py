"""Desktop application entrypoint with lazy PySide6 import."""

from __future__ import annotations

import sys

from .config import load_config
from .selftest import SELF_TEST_FLAG, self_test_main


def main(argv: list[str] | None = None) -> int:
    arguments = list(argv[1:]) if argv is not None else sys.argv[1:]
    if arguments and arguments[0] == SELF_TEST_FLAG:
        # Headless path: no Qt import, so it runs where no display exists.
        settings = load_config().settings
        return self_test_main(
            arguments[1:], stdout=sys.stdout, stderr=sys.stderr, line_ending=settings.line_ending
        )

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as error:
        raise RuntimeError("PySide6 is required; install the desktop extra") from error

    from .gui.app_icon import load_app_icon
    from .gui.main_window import MainWindow

    application = QApplication(argv if argv is not None else sys.argv)
    application.setWindowIcon(load_app_icon())
    window = MainWindow(load_config())
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
