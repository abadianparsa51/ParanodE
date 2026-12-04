"""Native Qt/QML entry point. The Studio bridge starts local PEE IPC."""
import argparse
from pathlib import Path
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from shiboken6 import delete

from .studio_sdk import StudioBridge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)

    app = QGuiApplication([sys.argv[0]])
    bridge = StudioBridge(args.data.resolve())
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    previous_handler = signal.signal(signal.SIGTERM, lambda *_: QTimer.singleShot(0, app.quit))
    try:
        engine.load(str(Path(__file__).parent / "qml/Main.qml"))
        if not engine.rootObjects():
            raise SystemExit(1)
        raise SystemExit(app.exec())
    finally:
        # Tear down QML bindings while their context object still exists.
        delete(engine)
        bridge.close()
        signal.signal(signal.SIGTERM, previous_handler)


if __name__ == "__main__":
    main()
