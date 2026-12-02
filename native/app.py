"""Native Qt/QML entry point. No browser or HTTP service is started."""
import argparse,sys,os
from pathlib import Path
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from .studio_sdk import StudioBridge

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--data',required=True,type=Path);args=parser.parse_args()
 os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
 app=QGuiApplication(sys.argv);bridge=StudioBridge(args.data);engine=QQmlApplicationEngine();engine.rootContext().setContextProperty('bridge',bridge);engine.load(str(Path(__file__).parent/'qml/Main.qml'))
 if not engine.rootObjects():bridge.close();raise SystemExit(1)
 app.aboutToQuit.connect(bridge.close);raise SystemExit(app.exec())
if __name__=='__main__':main()
