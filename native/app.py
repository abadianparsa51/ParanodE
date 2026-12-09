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
        self._data = Path(data).resolve()
        self._restored_desktops = {}
        self._owns_bridge = bridge is None
        self.bridge = (
            StudioBridge(self._data, autostart=False) if bridge is None else bridge
        )
        self._engine = QQmlApplicationEngine()
        self.bridge.restoredWorkspaceRequested.connect(self._open_restored_workspace)
        try:
            QQmlEngine.setObjectOwnership(
                self.bridge, QQmlEngine.ObjectOwnership.CppOwnership
            )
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

    def _open_restored_workspace(self, directory):
        path = Path(directory)
        try:
            if (
                path.parent != self._data / "recovery"
                or path.resolve() != path
                or not path.name.startswith("restored-")
                or not path.is_dir()
            ):
                raise ValueError("The restored workspace directory is unavailable.")
            existing = self._restored_desktops.get(path)
            if existing is not None:
                existing.window.show()
                existing.window.requestActivate()
                return
            child = NativeDesktop(path)
            child.window.setTitle(child.window.title() + " · Restored workspace")
            self._restored_desktops[path] = child

            def visibility_changed(visible):
                if not visible:
                    QTimer.singleShot(
                        0, lambda: self._close_restored_workspace(path, child)
                    )

            child.window.visibleChanged.connect(visibility_changed)
            child.window.requestActivate()
        except (OSError, RuntimeError, ValueError) as error:
            self.bridge.workspaceRecoveryFinished.emit(
                {}, {"code": "recovery_open_failed", "message": str(error)}
            )

    def _close_restored_workspace(self, path, child):
        if self._restored_desktops.get(path) is child and not child.window.isVisible():
            del self._restored_desktops[path]
            child.close()

    def close(self):
        engine, self._engine = self._engine, None
        if engine is None:
            return
        self.bridge.restoredWorkspaceRequested.disconnect(self._open_restored_workspace)
        children = list(self._restored_desktops.values())
        self._restored_desktops.clear()
        for child in children:
            child.close()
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
    previous_handler = signal.signal(
        signal.SIGTERM, lambda *_: QTimer.singleShot(0, app.quit)
    )
    try:
        raise SystemExit(app.exec())
    finally:
        try:
            desktop.close()
        finally:
            signal.signal(signal.SIGTERM, previous_handler)


if __name__ == "__main__":
    main()
