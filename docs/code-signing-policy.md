# Code signing policy

Sonora is a free, open source Windows application. Its Windows builds are signed
so that Windows can tell an official release from a modified copy.

## What is signed

Every file published on the [Releases](https://github.com/nasrrrrrr/sonora/releases)
page is Authenticode signed and timestamped:

| File | Description |
| --- | --- |
| `Sonora.exe` | The application, as installed |
| `SonoraSetup-<version>.exe` | The installer, which carries the signed application |

Both files are signed in this order: the application first, then the installer
built around it. Signing happens after the build, on the exact binaries that
were produced by CI for the tagged commit. Nothing is rebuilt between signing
and publishing.

Releases also include `SHA256SUMS.txt`. Verify a download with:

```powershell
Get-FileHash .\SonoraSetup-2.2.0.exe -Algorithm SHA256
Get-AuthenticodeSignature .\SonoraSetup-2.2.0.exe | Format-List Status, SignerCertificate
```

`Status` must be `Valid`. The signature is timestamped, so it stays valid after
the certificate expires.

## How builds are made

1. A maintainer pushes a tag shaped `v<major>.<minor>.<patch>`. The tag must
   match `APP_VERSION` in `sonora/core/paths.py`; the workflow fails otherwise.
2. GitHub Actions (`.github/workflows/release.yml`, `windows-latest`) installs
   the pinned dependencies from `requirements.txt` and builds the application
   with PyInstaller from `sonora.spec`.
3. The packaged application runs `Sonora.exe --self-test` before anything is
   signed.
4. The application is submitted to SignPath, approved by a reviewer, and
   returned signed.
5. The installer is compiled with Inno Setup from `installer/sonora.iss`,
   wrapping the signed application, then submitted to SignPath, approved, and
   returned signed.
6. The workflow verifies both signatures, writes `SHA256SUMS.txt`, and creates
   the GitHub release.

Signing requests are submitted to SignPath.io from the GitHub Actions workflow.
No signing key exists on any developer machine.

## Signing provider

Free code signing provided by [SignPath.io](https://signpath.io/), certificate
by [SignPath Foundation](https://signpath.org/).

The certificate is issued to SignPath Foundation, which verifies that each
signed binary was built from this public repository. Windows therefore shows
**SignPath Foundation** as the publisher of Sonora releases.

## Roles

| Role | Who |
| --- | --- |
| Author and maintainer | [@nasrrrrrr](https://github.com/nasrrrrrr) |
| Reviewer and approver of signing requests | [@nasrrrrrr](https://github.com/nasrrrrrr) |
| Submitter (CI only) | `sonora-ci` SignPath user, used by `.github/workflows/release.yml` |

A signing request is only approved for a build produced by this workflow from a
tagged commit on `main`. Each request is approved manually in SignPath after the
build succeeds; the workflow waits for that approval. Multi-factor
authentication is enabled on both the GitHub account and the SignPath account,
and it is required for anyone who can approve a signing request.

## Privacy

Sonora does not collect telemetry. The application makes these network
requests, all of which can be avoided by not using the feature that triggers
them:

- **GitHub releases API** (`api.github.com`): an update check when Sonora opens,
  and a download of the installer when you accept an update. Turn off
  "Check on startup" in Settings to stop the automatic check.
- **YouTube** (via `yt-dlp`): the metadata and audio for links you paste or
  searches you run.
- **YouTube thumbnails**: the preview images shown in the app.

No account, identifier, or usage data is sent anywhere. Settings and your
conversion history stay in `%APPDATA%\Sonora\settings.json` on your machine.

## If SmartScreen still warns

A valid signature is not an instant reputation score. Windows builds trust in a
publisher over time and downloads, so a very new release can still show
"Windows protected your PC" once. Choose **More info → Run anyway**. If you
downloaded the file and would rather not answer the prompt, you can remove the
mark of the web that Windows attached to it:

```powershell
Unblock-File .\SonoraSetup-2.2.0.exe
```
