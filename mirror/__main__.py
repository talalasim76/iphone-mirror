import ctypes, logging, logging.handlers, sys
from PySide6.QtCore import QLockFile, QSettings
from PySide6.QtWidgets import QApplication, QMessageBox
from .airplay import Receiver
from .engine import Engine
from .helper import DATA
from .skin import app_icon
from .window import Window

def main():
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(DATA / "logs/mirror.log", maxBytes=500_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(message)s")
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("iphone.mirror")      # its own taskbar button and icon, not Python's
    app = QApplication(sys.argv); app.setWindowIcon(app_icon()); lock = QLockFile(str(DATA / "logs/mirror.lock"))
    if not lock.tryLock(100): QMessageBox.information(None, "iPhone Mirror", "iPhone Mirror is already open."); return 0
    engine = Engine(receiver=Receiver()); win = Window(engine); place = QSettings(str(DATA / "window.ini"), QSettings.Format.IniFormat); win.restore(place); win.show(); win.screen_.setFocus(); engine.start()
    code = app.exec(); win.remember(place); engine.stop(); return code
if __name__ == "__main__": sys.exit(main())
