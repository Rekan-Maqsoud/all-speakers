import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from all_speakers.audio import Engine
from all_speakers.settings import FOLDER, Settings
from all_speakers.window import Window

SOCKET = f"AllSpeakers-{os.environ.get('USERNAME', '')}"


def already_running():
    """Ask a running copy to show its window. Two at once would play everything twice."""
    socket = QLocalSocket()
    socket.connectToServer(SOCKET)
    return socket.waitForConnected(500)


def start_log():
    handlers = []
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        handlers = [RotatingFileHandler(FOLDER / "log.txt", maxBytes=200_000, backupCount=1, encoding="utf-8")]
    except OSError:
        pass  # a missing log must not stop the app
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=handlers or [logging.NullHandler()])
    sys.excepthook = lambda *error: logging.critical("Crash", exc_info=error)
    threading.excepthook = lambda e: logging.critical("Crash", exc_info=(e.exc_type, e.exc_value, e.exc_traceback))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("All Speakers")
    app.setQuitOnLastWindowClosed(False)
    if already_running():
        return 0
    start_log()
    window = Window(Settings(), Engine)
    server = QLocalServer()
    server.newConnection.connect(window.bring_up)
    server.listen(SOCKET)
    if "--minimized" not in sys.argv:
        window.show()
    return app.exec()


if __name__ == "__main__":
    code = main()
    logging.shutdown()
    os._exit(code)  # a sound driver stuck in a call must not keep the closed app alive
