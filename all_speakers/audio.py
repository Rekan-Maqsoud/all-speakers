"""Copies what the main speaker plays to other speakers, each with its own volume and delay."""
import logging
import queue
import re
import sys
import threading
import time
import warnings
from dataclasses import dataclass, field

import numpy as np

from .settings import MAX_DELAY_MS

log = logging.getLogger(__name__)

RATE = 48000


def frames(ms):
    return ms * RATE // 1000


def plain_name(name):
    """Drop the number Windows adds when a speaker is paired again: "Headphones (2- Q5)"."""
    return re.sub(r"\(\d+- ", "(", name, count=1)


# What copying costs on top of the chosen delay. Changing it shifts every delay people have tuned.
LATENCY = frames(110)
# Audio kept queued in the speaker's own buffer, to survive short stalls.
CUSHION = frames(60)
BUFFER = frames(200)
TICK = 0.005
POLL = 1.0


class DelayLine:
    """Recent audio, read from a position that trails the newest frame by `behind` frames."""

    SIZE = frames(MAX_DELAY_MS + 400)

    def __init__(self, behind):
        self.audio = np.zeros((self.SIZE, 2), dtype="float32")
        self.behind = behind

    def push(self, chunk):
        self.audio = np.concatenate([self.audio, chunk])[-self.SIZE:]
        self.behind = min(self.behind + len(chunk), self.SIZE)

    def read(self, count, skew=0):
        """Return `count` frames. `skew` squeezes in that many extra frames, or stretches if negative."""
        start = self.SIZE - self.behind
        taken = self.audio[start:start + count + skew]
        self.behind -= len(taken)
        if len(taken) < count + skew:  # ran dry
            return np.concatenate([taken, np.zeros((count + skew - len(taken), 2), dtype="float32")])[:count]
        if not skew:
            return taken
        at = np.arange(count) * (len(taken) / count)
        return np.stack([np.interp(at, np.arange(len(taken)), taken[:, c]) for c in (0, 1)], axis=1)

    def jump(self, change, count):
        """Move `change` frames further behind and return `count` frames faded across the move."""
        here = self.behind
        before = self.read(count)
        self.behind = max(0, min(self.SIZE, here + change))
        fade = np.linspace(0, 1, count, dtype="float32")[:, None]
        return before * (1 - fade) + self.read(count) * fade


class DriftGuard:
    """Turns noisy readings of the queue length into rare, small corrections.

    Two sound devices never run at exactly the same speed, so without this the speakers slide apart.
    """

    READINGS = 100
    IGNORE = frames(1) // 4
    TOO_FAR = frames(3)

    def __init__(self):
        self.readings = []
        self.owed = 0  # frames still to squeeze out (or stretch in, if negative)

    def update(self, error):
        """Take one reading in frames. Return how far to jump, which is nearly always 0."""
        if self.owed:
            return 0
        self.readings.append(error)
        if len(self.readings) < self.READINGS:
            return 0
        average = round(sum(self.readings) / len(self.readings))
        self.readings.clear()
        if abs(average) > self.TOO_FAR:
            return -average
        if abs(average) > self.IGNORE:
            self.owed = average
        return 0

    def skew(self):
        step = (self.owed > 0) - (self.owed < 0)
        self.owed -= step
        return step


def _write(player, audio):
    # Not player.play(): it submits a whole buffer even when given less audio, which adds gaps.
    buffer = player._render_buffer(len(audio))
    player_bytes = np.ascontiguousarray(audio, dtype="float32").tobytes()
    _ffi().memmove(buffer[0], player_bytes, len(player_bytes))
    player._render_release(len(audio))


def _ffi():
    from soundcard import mediafoundation
    return mediafoundation._ffi


class Copy(threading.Thread):
    """Plays a delayed copy of `source` on `target` until stopped or until a device goes away."""

    def __init__(self, sc, source, target, wanted):
        super().__init__(daemon=True, name=f"copy to {target.name}")
        self.sc, self.source, self.target = sc, source, target
        self.wanted = wanted  # live speaker settings, changed by the window while playing
        self.stopping = threading.Event()
        self.error = None

    def run(self):
        try:
            microphone = self.sc.get_microphone(self.source.id, include_loopback=True)
            with microphone.recorder(RATE, channels=2, blocksize=BUFFER) as recorder, \
                    self.target.player(RATE, channels=2, blocksize=BUFFER) as player, \
                    self.source.player(RATE, channels=2, blocksize=BUFFER) as keep_awake:
                self._loop(recorder, player, keep_awake)
        except Exception as error:  # nearly always a speaker that was just disconnected
            if not self.stopping.is_set():
                self.error = f"{type(error).__name__}: {error}"

    def _loop(self, recorder, player, keep_awake):
        delay, volume = frames(self.wanted["delay_ms"]), self.wanted["volume"] / 100
        line, guard = DelayLine(delay + LATENCY), DriftGuard()
        while not self.stopping.is_set():
            time.sleep(TICK)
            # Windows only reports what the main speaker plays while something is playing,
            # so play silence there to keep the timing steady between songs.
            room = keep_awake._render_available_frames()
            if room:
                _write(keep_awake, np.zeros((room, 2), dtype="float32"))
            while recorder._capture_available_frames():
                line.push(recorder._record_chunk().reshape(-1, 2))

            queued = player.currentpadding
            jump = guard.update(line.behind + queued - delay - LATENCY)
            new_delay = frames(self.wanted["delay_ms"])
            if new_delay != delay:
                jump += new_delay - delay
                delay = new_delay
                guard = DriftGuard()  # its readings were for the old delay
            count = CUSHION - queued
            if jump:
                count = max(count, frames(5))
                audio = line.jump(jump, count)
            elif count > 0:
                audio = line.read(count, guard.skew())
            else:
                continue
            new_volume = self.wanted["volume"] / 100
            _write(player, audio * np.linspace(volume, new_volume, count, dtype="float32")[:, None])
            volume = new_volume


@dataclass
class State:
    """What the window shows."""
    main: str | None = None  # name of the Windows default output
    main_volume: int | None = None
    speakers: list = field(default_factory=list)  # names of the other connected outputs
    playing: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    running: bool = False
    clicking: bool = False


class Engine(threading.Thread):
    """Owns every audio call. Windows' audio system and the window toolkit need separate threads."""

    def __init__(self, settings, on_change):
        super().__init__(daemon=True, name="engine")
        self.settings, self.on_change = settings, on_change
        self.commands = queue.Queue()
        self.running = False
        self.copies = {}
        self.errors = {}
        self.clicks = None
        self.devices = {}
        self.state = None

    # Called from the window.

    def set_running(self, running):
        def command():
            self.running = running
        self.commands.put(command)

    def set_main_volume(self, percent):
        self.commands.put(lambda: self._main_volume_control().SetMasterVolumeLevelScalar(percent / 100, None))

    def set_main(self, name):
        def command():
            from pycaw.constants import ERole
            if name in self.devices:
                self.pycaw.SetDefaultDevice(self.devices[name].id, [ERole.eConsole, ERole.eMultimedia])
        self.commands.put(command)

    def set_clicking(self, clicking):
        def command():
            self._stop_clicks()
            if clicking:
                self.clicks = threading.Event()
                threading.Thread(target=self._click, args=(self.clicks,), daemon=True).start()
        self.commands.put(command)

    def refresh(self):
        """Apply changed settings now instead of at the next poll."""
        self.commands.put(lambda: None)

    def quit(self):
        self.commands.put(None)
        self.join(3)

    # Runs on the engine thread.

    def run(self):
        sys.coinit_flags = 0  # pycaw must use the same COM mode as soundcard
        import soundcard
        from pycaw.pycaw import AudioUtilities
        warnings.filterwarnings("ignore", "data discontinuity")
        self.sc, self.pycaw = soundcard, AudioUtilities
        while True:
            try:
                commands = [self.commands.get(timeout=POLL)]
            except queue.Empty:
                commands = []
            while not self.commands.empty():
                commands.append(self.commands.get())
            for command in commands:
                if command is None:
                    self._stop_clicks()
                    self._stop_copies(list(self.copies))
                    return
                try:
                    command()
                except Exception:
                    log.exception("Command failed")
            try:
                self._update()
            except Exception:
                log.exception("Update failed")

    def _main_volume_control(self):
        return self.pycaw.GetSpeakers().EndpointVolume

    def _update(self):
        try:
            main = self.sc.default_speaker()
            found = [(speaker.name, speaker) for speaker in self.sc.all_speakers()]
            plain = [plain_name(name) for name, _ in found]
            self.devices = {short if plain.count(short) == 1 else name: speaker
                            for short, (name, speaker) in zip(plain, found)}
        except Exception:  # Windows reports having no output at all as an error
            main, self.devices = None, {}
        others = {name: s for name, s in self.devices.items() if main and s.id != main.id}
        wanted = {name for name in others if self.running and self.settings.speaker(name)["enabled"]}

        self._stop_copies([name for name, copy in self.copies.items()
                           if name not in wanted or copy.source.id != main.id
                           or copy.target.id != others[name].id])
        for name in wanted:
            copy = self.copies.get(name)
            if copy and copy.is_alive():
                self.errors.pop(name, None)
                continue
            if copy and self.errors.get(name) != copy.error:
                log.warning("%s stopped: %s", name, copy.error)
                self.errors[name] = copy.error
            self.copies[name] = Copy(self.sc, main, others[name], self.settings.speaker(name))
            self.copies[name].start()

        try:
            volume = round(self._main_volume_control().GetMasterVolumeLevelScalar() * 100) if main else None
        except Exception:
            volume = None
        failed = sorted(wanted & self.errors.keys())
        main_name = next((name for name, s in self.devices.items() if main and s.id == main.id), None)
        state = State(main_name, volume, sorted(others),
                      sorted(wanted - set(failed)), failed, self.running, self.clicks is not None)
        if state != self.state:
            self.state = state
            self.on_change(state)

    def _stop_copies(self, names):
        for name in names:
            self.copies[name].stopping.set()
        for name in names:
            self.copies.pop(name).join(1)
            self.errors.pop(name, None)

    def _stop_clicks(self):
        if self.clicks:
            self.clicks.set()
        self.clicks = None

    def _click(self, stop):
        """Tick once a second on the main speaker, which copies carry to every other one."""
        t = np.arange(frames(30)) / RATE
        tick = np.zeros((frames(50), 2), dtype="float32")
        tick[:len(t)] = (0.4 * np.sin(2 * np.pi * 1500 * t) * np.exp(-t * 150))[:, None]
        try:
            with self.sc.default_speaker().player(RATE, channels=2, blocksize=BUFFER) as player:
                while not stop.wait(1):
                    _write(player, tick)
        except Exception:
            log.exception("Sync clicks stopped")
