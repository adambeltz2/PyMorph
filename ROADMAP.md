# PyMorph Studio roadmap

This file lists the next steps for PyMorph Studio. Do the steps in order. Each step says why it matters and how to know it is done.

## Where the project is now (25 December 2026)

- Version 0.4.0 is complete. [CHANGELOG.md](CHANGELOG.md) lists all its features.
- The **Send test alert** change is in the local folder. It is not committed or pushed yet.
- GitHub has the code on `main` (last commit `9e09ce8`, the README). The CI workflow (automated tests on GitHub) and the release workflow are in `.github/workflows/`.
- Checked on this machine: 480 tests pass. 31 tests were skipped because optional packages are not installed.
- Not checked on this machine: the Docker build, the Windows and macOS bundles, the live MySQL and SQL Server tests, the browser tests with Playwright, and the release workflow.

## Step 1: Finish release 0.4.0

Goal: put every 0.4.0 change on GitHub and publish the first release.

1. **Commit and push Send test alert.**
   Done when `main` has the change and the CI matrix passes on Linux, Windows, and macOS with Python 3.10 to 3.13.
2. **Fix any failed CI job.**
   Done when the full CI run is green.
3. **Build and start the Docker image locally.**
   Use the commands in `deploy/README.md`. Run one project in the container.
   Done when the health check reports healthy and a run writes its export.
4. **Run the full test suite with the dev extras.**
   Install `requirements-dev.txt` and the Playwright browser. Start the embedded PostgreSQL server for tests.
   Done when the suite matches the tutorial count (493 tests) with no failures.
5. **Make the release tag `v0.4.0` and push it.**
   Done when the release workflow creates the GitHub release, the three bundles, and the GHCR image. Start one bundle on each operating system.
6. **Optional: add the signing secrets.**
   The release workflow signs the bundles when the secrets in `packaging/README.md` are set. Without them, the bundles work with an operating system warning.

## Step 2: Run schedules without the open app

Why: today a schedule runs only while PyMorph Studio is open in a terminal. When the app closes, runs and alerts stop.

- Add a headless mode, for example `pymorph schedule run`, that starts the scheduler without the browser and without the web server.
- It must use the same saved schedules, run lock, run guard, history, and alert code as the app. Do not make a second code path for alerts.
- Show the scheduler state in the app (for example "Runs without the app: on") so two schedulers do not run the same project.
- Done when a daily schedule fires with no app window open, writes a history entry, and sends a testable alert.

## Step 3: Make optional packages easier to use

Why: the Docker image and the portable bundles include only the four required packages. S3, SFTP, MySQL, and SQL Server need extra steps.

- Add a build option for Docker and PyInstaller that includes the optional packages.
- Add a short guide in `deploy/README.md` and `packaging/README.md` for the extra image and bundle.
- Done when one command builds an image with S3, SFTP, and MySQL support, and a run uses them.

## Step 4: Update the docs and clips for 0.4.0

- Add one short clip for the new screens: Secrets, the project `.env` editor, bundles, and Send test alert.
- Update the tutorial test count and screenshots after the release checks.
- Done when the tutorial, the clips, and the app match the same version.

## Step 5: Add continuous quality checks

- Run the browser tests in CI for the main screens (workflow, preview, schedules, Secrets).
- Record the live MySQL and SQL Server test result from the `live-databases` CI job in the release notes.
- Keep one performance baseline for a large CSV and Parquet file so slow changes show up.
- Done when a pull request shows test, browser, and performance results.

## Pick the next feature for 0.5.0

Choose one to start after Step 2. Small estimates are in days of work.

| Candidate | Value | Size |
| --- | --- | --- |
| Headless scheduler (Step 2) | Schedules and alerts work with the app closed. This is the largest gap today. | 3 to 5 days |
| Alert targets on command-line runs | `pymorph run` can send the same alerts as a schedule. Useful for Task Scheduler and systemd timer users. | 1 to 2 days |
| Run dashboard across projects | One screen shows the last run, status, and next run for every saved project. | 2 to 4 days |
| More connectors (for example Google Sheets or BigQuery) | Opens new data sources. Each connector needs tests and docs. | 4 to 7 days |

## Not planned for now

- **User login and hosted multi-user use.** PyMorph Studio is a local tool for one user. Login would change the design, the data folder, and the server request checks.
