import json

from all_speakers.settings import MAX_DELAY_MS, Settings


def test_round_trip(tmp_path):
    settings = Settings(tmp_path / "a" / "s.json", tmp_path / "none")
    settings.speaker("Q5").update(enabled=True, volume=40, delay_ms=137)
    settings.options["close_to_tray"] = True
    settings.save()
    again = Settings(tmp_path / "a" / "s.json", tmp_path / "none")
    assert again.speakers == {"Q5": {"enabled": True, "volume": 40, "delay_ms": 137}}
    assert again.options["close_to_tray"] and not again.options["play_on_open"]


def test_old_settings_are_carried_over(tmp_path):
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"Q5": {"enabled": True, "volume": 32, "delay_ms": 194}}))
    assert Settings(tmp_path / "s.json", old).speaker("Q5")["delay_ms"] == 194


def test_bad_files_and_values_fall_back(tmp_path):
    path = tmp_path / "s.json"
    for text in ("not json", "[1]", '{"speakers": 3, "options": []}'):
        path.write_text(text)
        assert Settings(path, tmp_path / "none").speakers == {}
    path.write_text('{"speakers": {"A": {"volume": 9999, "delay_ms": "x"}, "B": {"delay_ms": 5000}}}')
    settings = Settings(path, tmp_path / "none")
    assert settings.speaker("A") == {"enabled": False, "volume": 100, "delay_ms": 0}
    assert settings.speaker("B")["delay_ms"] == MAX_DELAY_MS
