"""Native Qt/QML entry point. The Studio bridge starts local PEE IPC."""
import argparse
from pathlib import Path
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine
from shiboken6 import delete

from .studio_sdk import StudioBridge


class NativeDesktop:
    """Keep the shared bridge alive until all QML objects have been destroyed."""

    def __init__(self, data, *, bridge=None):
        self._owns_bridge = bridge is None
        self.bridge = StudioBridge(data, autostart=False) if bridge is None else bridge
        self._engine = QQmlApplicationEngine()
        try:
            QQmlEngine.setObjectOwnership(self.bridge, QQmlEngine.ObjectOwnership.CppOwnership)
            self._engine.setInitialProperties({"bridge": self.bridge})
            self._engine.load(str(Path(__file__).parent / "qml/Main.qml"))
            roots = self._engine.rootObjects()
            if not roots:
                raise RuntimeError("Native desktop QML failed to load.")
            self.window = roots[0]
            if self._owns_bridge:
                self.bridge.start()
        except BaseException:
            self.close()
            raise

    def close(self):
        engine, self._engine = self._engine, None
        if engine is None:
            return
        self.window = None
        try:
            delete(engine)
        finally:
            if self._owns_bridge:
                self.bridge.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)

    app = QGuiApplication([sys.argv[0]])
    desktop = NativeDesktop(args.data.resolve())
    previous_handler = signal.signal(signal.SIGTERM, lambda *_: QTimer.singleShot(0, app.quit))
    try:
        raise SystemExit(app.exec())
    finally:
        try:
            desktop.close()
        finally:
            signal.signal(signal.SIGTERM, previous_handler)


if __name__ == "__main__":
    main()
