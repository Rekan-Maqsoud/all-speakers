"""The window and tray icon."""
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
    QPushButton, QScrollArea, QSlider, QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import __version__
from .settings import FOLDER, MAX_DELAY_MS

HOME = "https://github.com/Rekan-Maqsoud/all-speakers"
ICON = Path(__file__).parent / "icon.ico"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, "AllSpeakers")
            return True
    except OSError:
        return False


def set_starts_with_windows(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, "AllSpeakers", 0, winreg.REG_SZ, f'"{sys.executable}" --minimized')
        else:
            winreg.DeleteValue(key, "AllSpeakers")


class Slider(QSlider):
    """A slider that leaves the mouse wheel to the scrolling list it sits in."""

    def __init__(self, high, name):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0, high)
        self.setPageStep(10)
        self.setAccessibleName(name)
        self.setMinimumWidth(140)

    def wheelEvent(self, event):
        event.ignore()


class NumberBox(QSpinBox):
    def __init__(self, high, suffix, name):
        super().__init__()
        self.setRange(0, high)
        self.setSuffix(suffix)
        self.setAccessibleName(name)
        self.setFixedWidth(104)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setKeyboardTracking(False)  # typing 137 must not pass through 1 and 13

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


def linked(high, suffix, name, value, changed):
    """A slider and a number box that always show the same value."""
    slider, box = Slider(high, name), NumberBox(high, suffix, name)
    slider.setValue(value)
    box.setValue(value)
    slider.valueChanged.connect(box.setValue)
    box.valueChanged.connect(slider.setValue)
    box.valueChanged.connect(changed)
    return slider, box


def secondary(label):
    label.setForegroundRole(label.foregroundRole().PlaceholderText)
    return label


class SpeakerRow(QWidget):
    changed = Signal()

    def __init__(self, name, settings):
        super().__init__()
        self.settings = settings
        self.tick = QCheckBox(name)
        self.tick.setChecked(settings["enabled"])
        self.tick.toggled.connect(self._ticked)
        self.status = secondary(QLabel())
        top = QHBoxLayout()
        top.addWidget(self.tick, 1)
        top.addWidget(self.status)

        self.controls = QWidget()
        grid = QGridLayout(self.controls)
        grid.setContentsMargins(28, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        for row, (label, key, high, suffix) in enumerate([
                ("Volume", "volume", 100, " %"), ("Delay", "delay_ms", MAX_DELAY_MS, " ms")]):
            slider, box = linked(high, suffix, f"{label} for {name}", settings[key],
                                 lambda value, key=key: self._set(key, value))
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(slider, row, 1)
            grid.addWidget(box, row, 2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.addLayout(top)
        layout.addWidget(self.controls)
        self.controls.setVisible(settings["enabled"])

    def _ticked(self, on):
        self.controls.setVisible(on)
        self._set("enabled", on)

    def _set(self, key, value):
        self.settings[key] = value
        self.changed.emit()

    def show_state(self, state, name):
        if name not in state.speakers:
            text = "Not connected"
        elif name in state.failed:
            text = "Can't play, retrying"
        else:
            text = "Playing" if name in state.playing else ""
        self.status.setText(text)


class Window(QMainWindow):
    state_changed = Signal(object)  # carries engine updates onto the window's thread

    def __init__(self, settings, make_engine):
        super().__init__()
        self.settings = settings
        self.rows = {}
        self.state = None
        self.leaving = False
        self.setWindowTitle("All Speakers")
        self.setWindowIcon(QIcon(str(ICON)))

        self.save_timer = QTimer(self, singleShot=True, interval=500)
        self.save_timer.timeout.connect(self.save)
        self._build()
        self._build_tray()
        self.resize(520, 640)

        self.state_changed.connect(self.show_state)
        self.engine = make_engine(settings, self.state_changed.emit)
        self.engine.start()
        if settings.options["play_on_open"]:
            self.engine.set_running(True)

    def _build(self):
        self.play = QPushButton("Start")
        self.play.setDefault(True)
        self.play.setMinimumWidth(110)
        self.play.setEnabled(False)
        self.play.clicked.connect(self.toggle)
        self.summary = QLabel("Looking for speakers…")
        self.summary.setWordWrap(True)
        top = QHBoxLayout()
        top.addWidget(self.summary, 1)
        top.addWidget(self.play)

        self.main = QComboBox()
        self.main.setAccessibleName("Main speaker")
        self.main.activated.connect(lambda: self.engine.set_main(self.main.currentText()))
        self.main_slider, self.main_box = linked(
            100, " %", "Volume for the main speaker", 0, lambda value: self.engine.set_main_volume(value))
        main = QGridLayout()
        main.setHorizontalSpacing(12)
        main.setColumnStretch(1, 1)
        main.addWidget(self.main, 0, 0, 1, 3)
        main.addWidget(QLabel("Volume"), 1, 0)
        main.addWidget(self.main_slider, 1, 1)
        main.addWidget(self.main_box, 1, 2)
        main_note = secondary(QLabel(
            "This is your Windows output. It can't be delayed, so pick your slowest speaker, usually Bluetooth."))
        main_note.setWordWrap(True)
        main.addWidget(main_note, 2, 0, 1, 3)

        self.empty = secondary(QLabel(
            "No other speakers are connected. Connect one in Windows and it will show up here."))
        self.empty.setWordWrap(True)
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.addWidget(self.empty)
        self.list.addStretch(1)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)

        self.clicks = QPushButton("Play sync clicks", checkable=True)
        self.clicks.setToolTip("Ticks once a second on every speaker. Adjust the delays until you hear a single tick.")
        self.clicks.clicked.connect(lambda on: self.engine.set_clicking(on))
        options = QPushButton("Options")
        options.setMenu(self._options_menu())
        bottom = QHBoxLayout()
        bottom.addWidget(self.clicks)
        bottom.addStretch(1)
        bottom.addWidget(options)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)
        layout.addLayout(top)
        layout.addSpacing(12)
        layout.addWidget(self._heading("Main speaker"))
        layout.addLayout(main)
        layout.addSpacing(16)
        layout.addWidget(self._heading("Also play on"))
        layout.addWidget(scroll, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(page)

    def _heading(self, text):
        label = QLabel(text)
        font = label.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        font.setWeight(font.Weight.DemiBold)
        label.setFont(font)
        return label

    def _options_menu(self):
        menu = QMenu(self)
        if getattr(sys, "frozen", False):  # only the installed app has a program to start
            action = menu.addAction("Start with Windows")
            action.setCheckable(True)
            action.setChecked(starts_with_windows())
            action.toggled.connect(set_starts_with_windows)
        for key, text in [("play_on_open", "Start playing when the app opens"),
                          ("close_to_tray", "Keep running in the tray when closed")]:
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(self.settings.options[key])
            action.toggled.connect(lambda on, key=key: self._set_option(key, on))
        menu.addSeparator()
        menu.addAction("Check for a new version", lambda: QDesktopServices.openUrl(QUrl(HOME + "/releases")))
        menu.addAction("Open log folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(FOLDER))))
        menu.addAction("About", self._about)
        return menu

    def _build_tray(self):
        self.tray_play = QAction("Start", self)
        self.tray_play.triggered.connect(self.toggle)
        menu = QMenu(self)
        menu.addAction("Open", self.bring_up)
        menu.addAction(self.tray_play)
        menu.addSeparator()
        menu.addAction("Quit", self.leave)
        self.tray = QSystemTrayIcon(QIcon(str(ICON)), self)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda why: self.bring_up() if why == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _about(self):
        QMessageBox.about(self, "About All Speakers",
                          f"<b>All Speakers {__version__}</b><p>Plays your PC's sound on several speakers "
                          f"at once.</p><p>Free and open source (MIT).<br><a href='{HOME}'>{HOME}</a></p>")

    def _set_option(self, key, on):
        self.settings.options[key] = on
        self.save_timer.start()

    def _row_changed(self):
        self.save_timer.start()
        self.engine.refresh()

    def toggle(self):
        self.engine.set_running(not (self.state and self.state.running))

    def show_state(self, state):
        self.state = state
        connected = ([state.main] if state.main else []) + state.speakers
        self.main.clear()
        self.main.addItems(sorted(connected))
        self.main.setCurrentText(state.main or "")
        self.main.setEnabled(bool(connected))
        for control in (self.main_slider, self.main_box):
            control.setEnabled(state.main_volume is not None)
        if state.main_volume is not None and not self.main_slider.isSliderDown() and not self.main_box.hasFocus():
            for control in (self.main_slider, self.main_box):  # showing the value must not set it again
                control.blockSignals(True)
                control.setValue(state.main_volume)
                control.blockSignals(False)

        # Ticked speakers stay listed while they are away, so it is clear they will come back.
        away = [name for name, saved in self.settings.speakers.items()
                if saved["enabled"] and name not in connected]
        names = state.speakers + sorted(away)
        for name in [name for name in self.rows if name not in names]:
            self.rows.pop(name).deleteLater()
        for position, name in enumerate(names):
            if name not in self.rows:
                row = self.rows[name] = SpeakerRow(name, self.settings.speaker(name))
                row.changed.connect(self._row_changed)
            self.list.insertWidget(position, self.rows[name])
            self.rows[name].show_state(state, name)
        self.empty.setVisible(not names)

        self.play.setEnabled(state.main is not None)
        for action in (self.play, self.tray_play):
            action.setText("Stop" if state.running else "Start")
        self.clicks.setChecked(state.clicking)
        self.summary.setText(self._summary(state))
        self.tray.setToolTip(f"All Speakers\n{self.summary.text()}")

    def _summary(self, state):
        if not state.main:
            return "No speakers found. Connect one in Windows."
        if not state.running:
            return "Stopped. Press Start, then play anything."
        if state.playing:
            return f"Playing on {len(state.playing) + 1} speakers."
        return "Running, but no other speaker is playing. Tick one below."

    def bring_up(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def save(self):
        try:
            self.settings.save()
        except OSError as error:
            self.summary.setText(f"Your settings could not be saved: {error.strerror}")

    def leave(self):
        self.leaving = True
        self.close()

    def closeEvent(self, event):
        if self.settings.options["close_to_tray"] and not self.leaving:
            event.ignore()
            self.hide()
            return
        self.save()
        self.tray.hide()
        self.engine.quit()
        event.accept()
        QApplication.quit()
