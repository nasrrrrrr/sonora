# Sonora

A Windows desktop app that turns YouTube links into tagged audio files.

- Convert single links or whole playlists to MP3, M4A, FLAC, WAV, or Opus
- Embed cover art, title, artist, and year
- Search YouTube without leaving the app
- Keep a library of past conversions
- Check GitHub releases for updates

## Requirements

- Windows 10 or newer
- FFmpeg on `PATH`, or point Sonora at `ffmpeg.exe` in Settings

## Run from source

```bash
python -m pip install PyQt5 yt-dlp mutagen
python main.py
```

## Build

```bash
python -m pip install pyinstaller pillow
python -m PyInstaller --noconfirm --clean sonora.spec
iscc installer/sonora.iss
```

The executable lands in `dist/Sonora.exe` and the installer in
`dist/SonoraSetup-<version>.exe`. The installer script expects Inno Setup 6.

## Layout

```
sonora/core   downloads, search, tagging, settings, updates
sonora/ui     pages, widgets, theme, window shell
installer     Inno Setup script and wizard artwork
tools         preview renderer, smoke test, icon builder
```
