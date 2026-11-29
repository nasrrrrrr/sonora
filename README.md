# Sonora

A Windows desktop app that turns YouTube links into tagged audio files.

- Convert single links or whole playlists to MP3, M4A, FLAC, WAV, or Opus
- Embed cover art, title, artist, and year
- Search YouTube without leaving the app
- Keep a library of past conversions
- Check GitHub releases for updates

## Download

Grab `SonoraSetup-<version>.exe` from the
[latest release](https://github.com/nasrrrrrr/sonora/releases/latest). It installs
for the current user, so there is no administrator prompt, and it replaces any
earlier version without touching your settings or library.

Windows builds are signed. Until a release has built up any download history,
SmartScreen may still show "Windows protected your PC" once; choose **More
info**, then **Run anyway**. See the
[code signing policy](docs/code-signing-policy.md) for what is signed and how to
verify a download.

## Requirements

- Windows 10 or newer
- FFmpeg on `PATH`, or point Sonora at `ffmpeg.exe` in Settings

## Run from source

```bash
python -m pip install -r requirements.txt
python main.py
```

## Build

```bash
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean sonora.spec
iscc installer/sonora.iss
```

The executable lands in `dist/Sonora.exe` and the installer in
`dist/SonoraSetup-<version>.exe`. The installer script expects Inno Setup 6.

Pushing a `v<major>.<minor>.<patch>` tag runs
[`.github/workflows/release.yml`](.github/workflows/release.yml), which builds on
`windows-latest`, signs the app and the installer through SignPath Foundation,
and publishes the release. The tag must match `APP_VERSION` in
`sonora/core/paths.py`. Signing is skipped when the `SIGNPATH_ORGANIZATION_ID`
variable is not set, so the workflow also works before SignPath access is
granted.

## Layout

```
sonora/core   downloads, search, tagging, settings, updates
sonora/ui     pages, widgets, theme, window shell
installer     Inno Setup script and wizard artwork
tools         preview renderer, smoke test, icon builder
docs          code signing policy
```

## Code signing

Free code signing provided by [SignPath.io](https://signpath.io/), certificate
by [SignPath Foundation](https://signpath.org/). The
[code signing policy](docs/code-signing-policy.md) lists what is signed, who can
approve a signing request, and what the app sends over the network.

## License

[MIT](LICENSE)
