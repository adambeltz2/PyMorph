# PyMorph Studio roadmap

This file lists the next steps for PyMorph Studio. Do the steps in order. Each step says why it matters and how to know it is done.

## Where the project is now (26 December 2026)

- Version 0.4.0 is released on GitHub. Tag `v0.4.0` has the three bundles (`pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, `pymorph-studio-macos.zip`) and the Docker image `ghcr.io/adambeltz2/pymorph` (tags `0.4.0`, `0.4`, `latest`). The bundles are unsigned because no signing secrets are set.
- CI is green on Linux, Windows, and macOS with Python 3.10 to 3.13, plus the live MySQL and SQL Server job.
- The steps in "Next steps for 0.5.0" below are done in the working tree (not released yet):
  1. This roadmap is updated.
  2. Release 0.4.0 check: the release, its three bundles, and the GHCR tags exist. The Linux bundle was downloaded, passed `--version` and `--check`, and served the health endpoint and browser page. The Windows and macOS bundles still need a start check on those systems, and the Docker image needs a start check on a computer with Docker.
  3. **Headless scheduler (the first 0.5.0 feature):** `pymorph schedule run` runs saved schedules without the browser or web app. It uses the same schedules, run lock, run guard, history, and alerts as the app. `--once` runs due schedules one time; `pymorph schedule status` shows the state and next runs. A scheduler lock stops two schedulers from running the same schedule. The app shows **Runs without the app: on** and pauses its own timer while the headless scheduler is active. Added the sample service `deploy/pymorph-scheduler.service`.
  4. **Optional packages in builds:** Docker has `--build-arg PYMORPH_EXTRAS=cloud,mysql,secrets` (or `all`). PyInstaller has `--extras cloud,mysql,secrets` (or `all`). The docs in `deploy/README.md` and `packaging/README.md` explain both.
  5. **Docs and clips:** the tutorial and tutorial projects guide cover the new commands and build options. The 11 tutorial screenshots and test count were refreshed from the current build. The new clip `tutorial/clips/05_new_screens.mp4` shows the Secrets screen, the project `.env` editor, project bundles, Send test alert, and the headless scheduler state.
  6. **Quality checks in CI:** `ci.yml` has separate `browser` and `performance` jobs, so pull requests show test, browser, and performance results. The performance limits are in `tests/performance_baseline.json`. The release workflow runs the `live-databases` job and records the live MySQL and SQL Server result in the release notes.
- Still manual, because this computer has no Docker, Windows, or macOS:
  - Start the Windows and macOS bundles on those systems.
  - Build and start the Docker image locally, and run one project in the container.
  - Optional: add the signing secrets from `packaging/README.md` so the bundles open without an operating system warning.

## Next steps for 0.5.0

1. **Release 0.5.0.** Pick a version, update the changelog, tag it, and check the release workflow. Do the manual bundle and Docker checks above before the tag.
2. **Pick the next feature.** Choose one from the table below and start it.

| Candidate | Value | Size |
| --- | --- | --- |
| Alert targets on command-line runs | `pymorph run` can send the same alerts as a schedule. Useful for Task Scheduler and systemd timer users. | 1 to 2 days |
| Run dashboard across projects | One screen shows the last run, status, and next run for every saved project. | 2 to 4 days |
| More connectors (for example Google Sheets or BigQuery) | Opens new data sources. Each connector needs tests and docs. | 4 to 7 days |
| Signed release bundles | Remove the operating system warning for users who download the bundles. Needs signing certificates and repository secrets. | 1 day plus certificate setup |

## Completed in 0.5.0 so far

- Headless scheduler (`pymorph schedule run`, `--once`, `pymorph schedule status`, scheduler lock and app state line, sample service file).
- Optional packages in Docker and PyInstaller builds.
- Browser and performance jobs in CI and a saved performance baseline.
- Live MySQL and SQL Server result in the release notes.
- Docs, tutorial, and the `05_new_screens.mp4` clip.

## Not planned for now

- **User login and hosted multi-user use.** PyMorph Studio is a local tool for one user. Login would change the design, the data folder, and the server request checks.
