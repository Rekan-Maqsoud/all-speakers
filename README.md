# All Speakers

**Play your PC's sound on several speakers at once on Windows.** Bluetooth, wired, USB and monitor speakers, all together and in sync.

<img src="assets/screenshot.png" width="520" alt="The All Speakers window: a main speaker with a volume slider, and two more speakers, each with its own volume and delay">

Windows only plays sound on one output at a time. All Speakers copies that sound to as many others as you like, from any app: Spotify, YouTube, games, films.

- **Volume and delay for each speaker.** Bluetooth lags, so the delay lines the others up with it, 1 ms at a time.
- **Stays in sync.** No two speakers run at exactly the same speed. All Speakers corrects that while you listen.
- **Picks up where you left off.** Settings are saved per speaker, and a speaker that disconnects starts again when it comes back.
- **Out of the way.** Tray icon, optional start with Windows, light and dark mode. No account, no ads, and it never goes online by itself.

## Install

Download **AllSpeakers-Setup** from the [latest release](https://github.com/Rekan-Maqsoud/all-speakers/releases/latest) and run it. It needs 64-bit Windows 10 or 11, and no admin rights. There is also a Portable zip that runs without installing: unzip it somewhere with a short path, such as `C:\AllSpeakers`.

The app isn't code-signed, so Windows may say it protected your PC. If you trust it, choose **More info**, then **Run anyway**. Every release is built from this source by [GitHub Actions](https://github.com/Rekan-Maqsoud/all-speakers/actions).

## Use

1. Connect your speakers in Windows as usual.
2. Open All Speakers and choose your slowest speaker as **Main speaker**, usually a Bluetooth one.
3. Tick the other speakers and press **Start**.
4. Press **Play sync clicks** and adjust each **Delay** until you hear a single tick. If a speaker ticks early, raise its delay.

## Good to know

- The main speaker plays directly from Windows, so it can't be delayed. A speaker slower than the main one will always be a little behind: make it the main one instead.
- Copying adds about 0.1 seconds before any delay you set.
- How many Bluetooth speakers work at once depends on your PC's Bluetooth adapter. If the sound stutters, try fewer.
- Protected audio from some apps can't be copied by Windows, and will stay on the main speaker.

## Something wrong?

[Open an issue](https://github.com/Rekan-Maqsoud/all-speakers/issues) and attach `log.txt` from **Options > Open log folder**. It contains the names of your speakers and any errors.

## Build it yourself

Needs Python 3.14 on Windows.

```
py -m pip install -r requirements-dev.txt
py -m all_speakers
py -m pytest
.\packaging\build.ps1
```

`all_speakers/audio.py` does the copying and timing, and `all_speakers/window.py` is the interface. To release, change the version in `all_speakers/__init__.py` and push a matching tag such as `v1.0.1`.

## License

[MIT](LICENSE). Built with [SoundCard](https://github.com/bastibe/SoundCard), [pycaw](https://github.com/AndreMiras/pycaw), [NumPy](https://numpy.org) and [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL).
