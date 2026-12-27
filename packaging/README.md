# Build a portable PyMorph Studio app

The scripts in this folder build a one-folder copy of PyMorph Studio with PyInstaller. The folder includes Python and every required package, so another person can run the app without installing Python.

## What you need

- The PyMorph Studio source folder (`app.py`, `pyproject.toml`, `packaging/`).
- Python 3.10 or newer on the build computer.
- The build package: `python -m pip install pyinstaller`
- The runtime packages installed in the build environment: `python -m pip install .`
- For optional connectors, install the matching extra in the build environment too, for example `python -m pip install ".[cloud]"`.

## Build

Run these commands in the project folder:

```bash
python -m pip install .
python -m pip install pyinstaller
python packaging/build_executable.py --clean
```

To include optional packages in the bundle, install the same extra in the build environment and pass `--extras`:

```bash
python -m pip install ".[cloud]" pyinstaller
python packaging/build_executable.py --clean --extras cloud
```

`--extras` takes a comma-separated list: `cloud` (S3 and SFTP: `boto3`, `paramiko`), `mysql` (`pymysql`), `sqlserver` (`pyodbc`), and `secrets` (`keyring`). Use `all` to include every extra. The build stops with a message when a package for an extra is not installed. The build takes a few minutes. The output is in `dist/pymorph-studio/`:

- Windows: `dist\pymorph-studio\pymorph-studio.exe`
- macOS and Linux: `dist/pymorph-studio/pymorph-studio`

Start the app:

- Windows: double-click `pymorph-studio.exe`.
- macOS and Linux: run `./dist/pymorph-studio/pymorph-studio`.

The app server opens the browser at `http://127.0.0.1:3000`. The bundled app reads `static/`, `examples/`, `tutorial/`, and `CHANGELOG.md` from its own folder.

## Limits

- Build on each operating system you want to support. A build made on Linux runs on Linux, a build made on Windows runs on Windows, and a build made on macOS runs on macOS. Build on the oldest macOS version you plan to support.
- A local build is not code-signed or notarized. Windows SmartScreen and macOS Gatekeeper may show a warning until you sign the app with your own certificate. The release workflow can sign the bundles when signing secrets are set (see below).
- The build includes the four required Python packages (`openpyxl`, `psycopg`, `pyarrow`, `duckdb`). Optional connectors (MySQL, SQL Server, S3, SFTP) are included when you build with `--extras` (see above). SQL Server also needs the Microsoft ODBC Driver for SQL Server on the computer that runs the app.
- If the build fails while collecting a package, check the PyInstaller log. Some antivirus tools block PyInstaller output temporarily.

## Release workflow and signing

`.github/workflows/release.yml` builds the app on Ubuntu, Windows, and macOS when you push a tag that starts with `v` (for example `v0.5.0`), or when you start it by hand. It uploads three artifacts (`pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, `pymorph-studio-macos.zip`), pushes the Docker image to `ghcr.io/<owner>/<repo>`, and creates a GitHub release with the bundles attached.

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

Run the self-check from the built folder:

```bash
# macOS and Linux
./dist/pymorph-studio/pymorph-studio verify
```

```powershell
# Windows
.\dist\pymorph-studio\pymorph-studio.exe verify
```

The check uses temporary folders and a free loopback port. It tests Python and the required packages, write access, the app files (interface, demo project, tutorial, and changelog), the local server (health route, page, script, and demo preview), and a small CSV workflow with an export. It prints `[OK]` or `[FAIL]` for each check and exits 0 when every check passes. It does not open the browser or touch saved projects.

Quick manual checks are still useful:

```bash
./dist/pymorph-studio/pymorph-studio --version
./dist/pymorph-studio/pymorph-studio --check --port 3987
./dist/pymorph-studio/pymorph-studio --port 3987 --no-browser
```

Open `http://127.0.0.1:3987` to check the page in a browser. On Windows, run `dist\pymorph-studio\pymorph-studio.exe` with the same arguments. The release workflow runs `verify` on each unpacked bundle before it uploads the bundle. A manual run of the release workflow on `main` on 27 December 2026 passed `verify` on the Linux, Windows, and macOS bundles.

## Related files

- `packaging/pymorph.spec`: PyInstaller spec that collects `static`, `examples`, `tutorial`, `CHANGELOG.md`, the required packages, and the optional packages named in `PYMORPH_BUILD_EXTRAS` (set by `--extras`).
- `Dockerfile` at the repo root: a smaller server image for Docker. Use `--build-arg PYMORPH_EXTRAS=cloud,mysql,secrets` to include optional packages.
- `deploy/README.md`: service and timer samples.
