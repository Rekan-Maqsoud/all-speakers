import numpy as np

from all_speakers import audio
from all_speakers.audio import DelayLine, DriftGuard, frames


def ramp(count, start=0):
    return np.repeat(np.arange(start, start + count, dtype="float32")[:, None], 2, axis=1)


def test_delay_is_exact_to_the_frame():
    line = DelayLine(frames(1))
    line.push(ramp(1000, start=1))
    out = line.read(1000)[:, 0]
    assert (out[:48] == 0).all()
    assert out[48] == 1 and out[-1] == 952


def test_jump_moves_the_delay_and_ends_on_the_new_position():
    line = DelayLine(0)
    line.push(ramp(5000))
    line.read(2000)
    out = line.jump(480, 240)
    assert out[0, 0] == 2000  # starts where playback was
    assert out[-1, 0] == 2000 - 480 + 239  # ends 480 frames later
    assert line.behind == 3000 + 480 - 240


def test_skew_uses_one_extra_or_one_fewer_frame_without_a_step():
    for skew in (1, -1):
        line = DelayLine(0)
        line.push(ramp(1000))
        out = line.read(480, skew)[:, 0]
        assert len(out) == 480 and line.behind == 1000 - 480 - skew
        assert np.abs(np.diff(out) - 1).max() < 0.01


def test_running_dry_gives_silence():
    line = DelayLine(0)
    line.push(ramp(10, start=1))
    out = line.read(20)
    assert out.shape == (20, 2) and (out[10:] == 0).all() and line.behind == 0


def test_guard_ignores_noise_fixes_drift_gently_and_jumps_when_far_off():
    guard = DriftGuard()
    assert not any(guard.update(e) for e in [200, -200] * 50) and guard.owed == 0
    assert not any(guard.update(30) for _ in range(100)) and guard.owed == 30
    assert [guard.skew() for _ in range(31)] == [1] * 30 + [0]
    assert [guard.update(1000) for _ in range(100)][-1] == -1000


def test_speakers_stay_in_step_when_their_clocks_disagree(monkeypatch):
    """Ten simulated minutes with the target speaker's clock 0.03% fast, then slow."""
    for error in (300e-6, -300e-6):
        clock = [0.0]
        jitter = np.random.default_rng(1)

        class Recorder:
            taken = 0
            def _capture_available_frames(self):
                return 480 if int(clock[0] * 100) * 480 > self.taken else 0
            def _record_chunk(self):
                self.taken += 480
                return np.zeros(960, dtype="float32")

        class Player:
            written = 0
            @property
            def currentpadding(self):
                return max(0, self.written - int(clock[0] * (1 + error) * 100) * 480)
            def _render_available_frames(self):
                return 0

        recorder, player, delays = Recorder(), Player(), []
        copy = audio.Copy(None, None, Named(), {"delay_ms": 200, "volume": 100})

        class Line(DelayLine):
            def read(self, count, skew=0):
                recorded_at = (recorder.taken - self.behind) / audio.RATE
                delays.append(player.written / audio.RATE / (1 + error) - recorded_at)
                return super().read(count, skew)

        def sleep(seconds):
            clock[0] += seconds + jitter.uniform(0, 0.0015)
            if clock[0] > 600:
                copy.stopping.set()

        def write(target, data):
            target.written += len(data)

        monkeypatch.setattr(audio, "DelayLine", Line)
        monkeypatch.setattr(audio, "_write", write)
        monkeypatch.setattr(audio.time, "sleep", sleep)
        copy._loop(recorder, player, player)
        settled = np.array(delays[len(delays) // 60:]) * 1000
        assert np.ptp(settled) < 2, (settled.min(), settled.max())


class Named:
    name = "test"


def test_renumbered_speaker_keeps_its_name():
    assert audio.plain_name("Headphones (2- Q5)") == "Headphones (Q5)"
    assert audio.plain_name("Speakers (Realtek(R) Audio)") == "Speakers (Realtek(R) Audio)"
