"""Saved options and per-speaker volume and delay."""
import json
import os
from pathlib import Path

MAX_DELAY_MS = 800
FOLDER = Path(os.environ.get("APPDATA", Path.home())) / "AllSpeakers"
FILE = FOLDER / "settings.json"
OLD_FILE = FOLDER.parent / "MultiSpeaker" / "settings.json"  # the app's name before 1.0

OPTIONS = {"play_on_open": False, "close_to_tray": False}


def _number(value, low, high, default):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return int(max(low, min(high, value)))


def clean_speaker(saved):
    """Return usable speaker settings whatever the file held."""
    saved = saved if isinstance(saved, dict) else {}
    return {
        "enabled": saved.get("enabled") is True,
        "volume": _number(saved.get("volume"), 0, 100, 100),
        "delay_ms": _number(saved.get("delay_ms"), 0, MAX_DELAY_MS, 0),
    }


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class Settings:
    def __init__(self, path=FILE, old_path=OLD_FILE):
        self.path = path
        data = _read(path)
        if data is None:
            data = {"speakers": _read(old_path) or {}}  # the old file held only speakers
        speakers, options = data.get("speakers"), data.get("options")
        speakers = speakers if isinstance(speakers, dict) else {}
        options = options if isinstance(options, dict) else {}
        self.speakers = {name: clean_speaker(saved) for name, saved in speakers.items()}
        self.options = {key: options.get(key, default) is True for key, default in OPTIONS.items()}

    def speaker(self, name):
        return self.speakers.setdefault(name, clean_speaker(None))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Replace in one step so a crash mid-write cannot leave a broken file.
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"speakers": self.speakers, "options": self.options}, indent=2), encoding="utf-8")
        os.replace(temporary, self.path)
