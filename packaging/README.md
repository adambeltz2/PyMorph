# Build a portable PyMorph Studio app

The scripts in this folder build a one-folder copy of PyMorph Studio with PyInstaller. The folder includes Python and every required package, so another person can run the app without installing Python.

## What you need

- The PyMorph Studio source folder (`app.py`, `pyproject.toml`, `packaging/`).
- Python 3.10 or newer on the build computer.
- The build package: `python -m pip install pyinstaller`
- The runtime packages installed in the build environment: `python -m pip install .`

## Build

Run these commands in the project folder:

```bash
python -m pip install .
python -m pip install pyinstaller
python packaging/build_executable.py --clean
```

The build takes a few minutes. The output is in `dist/pymorph-studio/`:

- Windows: `dist\pymorph-studio\pymorph-studio.exe`
- macOS and Linux: `dist/pymorph-studio/pymorph-studio`

Start the app:

- Windows: double-click `pymorph-studio.exe`.
- macOS and Linux: run `./dist/pymorph-studio/pymorph-studio`.

The app server opens the browser at `http://127.0.0.1:3000`. The bundled app reads `static/`, `examples/`, `tutorial/`, and `CHANGELOG.md` from its own folder.

## Limits

- Build on each operating system you want to support. A build made on Linux runs on Linux, a build made on Windows runs on Windows, and a build made on macOS runs on macOS. Build on the oldest macOS version you plan to support.
- A local build is not code-signed or notarized. Windows SmartScreen and macOS Gatekeeper may show a warning until you sign the app with your own certificate. The release workflow can sign the bundles when signing secrets are set (see below).
- The build includes the four required Python packages (`openpyxl`, `psycopg`, `pyarrow`, `duckdb`). Optional connectors (MySQL, SQL Server, S3, SFTP) need extra packages. Install them in the build environment before you build, or use `python -m pip install .` in a virtual environment instead.
- If the build fails while collecting a package, check the PyInstaller log. Some antivirus tools block PyInstaller output temporarily.

## Release workflow and signing

`.github/workflows/release.yml` builds the app on Ubuntu, Windows, and macOS when you push a tag that starts with `v` (for example `v0.4.0`), or when you start it by hand. It uploads three artifacts (`pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, `pymorph-studio-macos.zip`), pushes the Docker image to `ghcr.io/<owner>/<repo>`, and creates a GitHub release with the bundles attached.

Signing is optional. Add these repository secrets:

| Secret | Use |
| --- | --- |
| `WINDOWS_CERT_PFX_BASE64` | Base64 text of a code-signing `.pfx` file |
| `WINDOWS_CERT_PASSWORD` | Password for the `.pfx` file |
| `MACOS_CERT_P12_BASE64` | Base64 text of a `.p12` Developer ID certificate |
| `MACOS_CERT_PASSWORD` | Password for the `.p12` file |
| `MACOS_SIGN_IDENTITY` | Certificate name for `codesign` |
| `MACOS_NOTARY_APPLE_ID`, `MACOS_NOTARY_TEAM_ID`, `MACOS_NOTARY_PASSWORD` | Apple notarization values for `notarytool` |

Without these secrets, the bundles are built unsigned and the workflow still succeeds.

## Test the build

```bash
# macOS and Linux
./dist/pymorph-studio/pymorph-studio --version
./dist/pymorph-studio/pymorph-studio --check --port 3987
./dist/pymorph-studio/pymorph-studio --port 3987 --no-browser
```

Open `http://127.0.0.1:3987` to check that the browser files and the tutorial load. On Windows, run `dist\pymorph-studio\pymorph-studio.exe` with the same arguments.

## Related files

- `packaging/pymorph.spec`: PyInstaller spec that collects `static`, `examples`, `tutorial`, `CHANGELOG.md`, and the required packages.
- `Dockerfile` at the repo root: a smaller server image for Docker.
- `deploy/README.md`: service and timer samples.
