# Changelog

All notable changes to PyMorph Studio. Versions follow the format `major.minor.patch`.

## 0.6.0

### Added

- **Install check for bundles and Docker.** `pymorph verify` checks the app that is running it: Python and required packages, write access in a temporary folder, app files (interface, demo project, tutorial, and changelog), the local server (health route, page, script, and demo preview), and a small CSV workflow with an export. It uses temporary folders and a free port and exits 0 when every check passes. CI runs `pymorph verify` on Windows, macOS, and Linux with every supported Python version. The release workflow runs `verify` on the unpacked Windows, macOS, and Linux bundles and on the Docker image before it publishes them. A manual run of the release workflow on `main` on 27 December 2026 passed `verify` on all three bundles and on the Docker image, and the Docker container start check passed. `README.md`, `packaging/README.md`, and `deploy/README.md` document the command. New tests are in `tests/test_verify.py`.
- **Alert targets on command-line runs.** `pymorph run` accepts `--alert-webhook URL`, `--alert-email ADDRESS`, `--alert-format json|slack|teams|email` (default `json`), `--alert-retries N` (0 to 5, default 2), and `--alert-on-success`. Alerts go on failure by default, use the same delivery code as schedule alerts, and are sent after the run and its history entry with `"trigger": "cli"`. An alert error prints one short line to stderr and does not change the run exit code. The webhook URL, email address, and SMTP password are not printed or saved to history. `README.md`, `deploy/README.md`, and the tutorial document the flags. New tests are in `tests/test_cli_alerts.py`.
- **Run dashboard across projects.** The **Dashboard** button in the top bar opens one screen with the last run, status, and next run for every saved project. It lists recent projects, projects with run history or a saved schedule, and `.pymorph` files in the `projects/` folder. Failed last runs come first, with the error text. `GET /api/dashboard` returns the same summary and does not include alert targets. `README.md`, the tutorial, and the tutorial projects guide document the screen. New tests are in `tests/test_dashboard.py`, with a browser test in `tests/test_browser_followups.py`.
- **Google Sheets and BigQuery connectors.** API connections have a new **Connector** choice: REST API, Google Sheets, or Google BigQuery. Google connections sign in with a Google service account key and read access by default. A Load from API step reads a Google Sheets A1 range (first row as column names, unformatted or formatted values) or runs a standard SQL BigQuery query with typed rows, pagination, optional location, and a Max rows limit with a warning. Access tokens stay in memory and are reused. No extra packages are needed. The key stays out of errors, workflow docs, and project bundles. Write support is listed below. Docs are updated in `README.md`, the tutorial, and the tutorial projects guide. New tests are in `tests/test_google_connectors.py`, with a browser test in `tests/test_browser_followups.py`.
- **Google write support in Send to API.** Google Sheets and BigQuery connections have a new **Allow writes** setting, off by default. With it off, the connection keeps the read-only Google scope. With it on, a **Send to API** step can append rows to a Google Sheets range (with an optional **Include column header row when appending** setting, off by default), update a range (the column header row is written first), or insert rows into an existing BigQuery table with insertAll. Each BigQuery row carries a stable `insertId` made from the target table, row number, and row values, so a retry after a timeout does not add duplicates. BigQuery keeps these IDs for a short dedupe window only: a repeated run in that window can have identical rows dropped as duplicates. The tutorial, README, and tutorial projects guide note this limit. A **Check data** step before **Send to API** stops the write when a check fails. Writes run only when you press Run (or a CLI or scheduled run), not in preview, and reuse the step Timeout, Retries, and Retry backoff. The service account key and access token stay out of errors, workflow docs, history, and bundles. Docs are updated in `README.md`, the tutorial, and `tutorial/Tutorial-Projects.md`. New mock-server tests are in `tests/test_google_connectors.py`.
- **Sample read and sheet or table pickers.** Load from API steps for REST, Google, and Airtable connections have a **Test with sample read** button. It reads the current step settings and shows the columns, the row count, and the first rows (up to 5 rows). REST sample reads send GET requests only, keep the first page parameters, and stop after one response; other methods ask you to press Run. In a saved REST connection editor, **Sample request (optional)** picks a GET Load from API step, so **Test sample request** sends that step's request with the unsaved connection values and shows the first rows in the dialog. Google Sheets steps can load tab names from the spreadsheet and click one to fill the range. BigQuery steps can load datasets and tables and click a table to fill a starter SQL query. New routes: `POST /api/apis/sample` and `POST /api/apis/picker`. Tests are in `tests/test_apis.py`, `tests/test_google_connectors.py`, `tests/test_server.py`, and `tests/test_browser_followups.py`.
- **Shared API connections.** The API connections dialog shows a **Shared connections** list stored in `api_connections.json` in the app data folder. **Save to shared list** in the connection editor saves a connection for all projects; **Add to project** adds a copy. Shared connections must keep sign-in secrets as environment references such as `${API_TOKEN}` or `${secret:NAME}`, so the shared file never holds a plain secret. Project copies store the shared ID and show **From shared connection** in the list. Shared connections can be edited from the editor with a confirm that warns about the effect on other projects; **Update shared connection** also refreshes the open project copy. New routes: `GET /api/apis/shared`, `POST /api/apis/shared/save`, and `POST /api/apis/shared/delete`. Tests are in `tests/test_shared_api.py` and `tests/test_cli_connections.py`.
- **Command-line API connection check.** `pymorph connections test PROJECT` tests every saved API connection in a project and prints `OK` or `FAIL` with the message. Use `--name NAME` for one connection, `--base-dir DIR` for `.env` and key files, and `--json` for JSON output. Use `pymorph connections test --shared` to test the shared connections in the app data folder instead; the project path is optional and only sets the base folder. Exit code is 0 when every connection works, 1 when one fails, and 2 for a bad project or option. Tests are in `tests/test_cli_connections.py`.
- **Airtable connector.** API connections have a new **Airtable** connector. Add a personal access token (or `${AIRTABLE_TOKEN}`), then a **Load from API** step reads records from a base and table or view with paging, an optional Max rows limit with a warning, and flattened nested fields. Test connection checks the token with Airtable. No extra packages are needed. Tests are in `tests/test_airtable.py`.
- **MIT License.** PyMorph Studio is now open source under the MIT License. Added the `LICENSE` file, the license field in `pyproject.toml`, and a License section in `README.md`. The portable build and Python package include the license file.
- **Data catalog.** The **Catalog** button in the top bar opens one screen with every table the project makes: each step output with its preview rows, row and column counts, column summary (type, empty, distinct, minimum, maximum), and lineage (the steps that feed it and the steps that use it). Steps that are turned off pass rows through and stay in the list with a note. Steps with errors are listed above the tables with the step name and error text. **Open step** selects the step in the workflow, and **Query in SQL editor** opens the SQL editor for the selected table. Each table gets a stable SQL name from its step name. `POST /api/catalog` returns the same data from a preview run; nothing is written.
- **SQL editor.** The **SQL** button in the top bar opens an editor that runs one SELECT over the tables from the current project with DuckDB. The left side lists the tables with their row counts and columns; click a name to add it to the query. The editor fills a starter query for the last table, runs with **Run query** or Ctrl+Enter, and shows up to 500 rows with the row count, time, and a note when the result is cut off. It runs the current unsaved project in preview mode: export steps and write steps do not run, the query cannot read files directly, and only SELECT statements are allowed. `POST /api/sql` returns the table list for an empty query and the result rows for a query. Docs are updated in `README.md`, the tutorial, and `ROADMAP.md`.
- **0.6.0 release prep.** Version bumped to 0.6.0 in `pymorph/__init__.py` and `pyproject.toml`, with this changelog section. Docs are updated in `README.md`, the tutorial, `tutorial/Tutorial-Projects.md`, the manual check guides, and `ROADMAP.md`.
- **Tutorial screenshots and clips for 0.6.0.** All 11 walkthrough screenshots were refreshed from the current interface. Eight new screenshots cover the API connections dialog with shared connections, Google connection settings, **Allow writes**, the Google Sheets, BigQuery, and Airtable steps with sample reads and pickers, and **Send to API** for Google Sheets and BigQuery. Clips 01 to 05 were re-recorded, clip 05 now shows the scheduler state, and the new clip `06_api_connections.mp4` shows shared connections, Google writes, Airtable, sample reads, and pickers. New script `tutorial_build/build_screenshots.py` and updated `tutorial_build/build_clips.py` rebuild the assets with local fake servers.

## 0.5.0

### Added

- **Headless scheduler.** `pymorph schedule run` runs saved schedules without the browser and without the web server. It uses the same saved schedules, project run lock, run guard, run history, and alert code as the app. `pymorph schedule run --once` runs due schedules one time and exits; `--interval SECONDS` changes the check interval; `pymorph schedule status` shows the scheduler state and enabled schedules. A scheduler lock stops two schedulers from running the same schedule. The History modal shows **Runs without the app: on** and pauses the app timer while the headless scheduler holds the lock. Added the sample service `deploy/pymorph-scheduler.service`.
- **Optional packages in builds.** Docker accepts `--build-arg PYMORPH_EXTRAS=cloud,mysql,secrets` (or `all`). `packaging/build_executable.py` accepts `--extras cloud,mysql,secrets` (or `all`) and checks that the matching packages are installed before it builds. `deploy/README.md` and `packaging/README.md` explain both options.
- **Quality checks in CI.** `ci.yml` adds a `browser` job that runs the Playwright browser tests and fails if a test skips, and a `performance` job that runs the large CSV and Parquet tests against `tests/performance_baseline.json`. The release workflow runs the `live-databases` job and records the live MySQL and SQL Server result in the release notes.
- **New clip.** `tutorial/clips/05_new_screens.mp4` shows the Secrets screen, the project `.env` editor, project bundles, and Send test alert.

### Changed

- The tutorial and tutorial projects guide cover the headless scheduler, the optional build extras, the new CI jobs, and the new clip. The tutorial test count matches the full suite (491 tests with the dev extras and Chromium), and the tutorial screenshots are refreshed from the current build.
- `pymorph --help` lists the `pymorph schedule` commands.
- The roadmap now shows the 0.5.0 release as done and lists the next feature candidates.

## 0.4.0

### Added

- **Daily and weekly schedules.** Each schedule can run on an interval, at a set time every day, or on chosen weekdays at a set time. Choose a time zone (IANA name, default UTC) and see the next five run times. Daily and weekly runs move to the next wall-clock time and handle daylight saving changes. The missed-run policy still applies.
- **More alert options.** Send schedule alerts to a JSON webhook, Slack, Teams, or email. Alerts can fire on failure, on success (optional), or both. Webhook alerts retry on network errors, HTTP 429, and HTTP 5xx with backoff and honor `Retry-After`. Email uses the `PYMORPH_SMTP_*` settings. The number of alert retries is a schedule setting.
- **Send test alert.** Each schedule has a **Send test alert** button. It sends one test message to the webhook, Slack, Teams, or email target in the form with the chosen delivery and retries. It does not run the project, add a history entry, or save the schedule. The message has `event: "test"` (header `X-PyMorph-Event: test`), and the result shows next to the button.
- **Secrets key store.** The **Secrets** screen stores secret values in the OS key store when the optional `keyring` package is installed (`python -m pip install ".[secrets]"`), or in an owner-only local file when it is not. The screen lists names and status, never values. Use `${secret:NAME}` (or `${keyring:NAME}`) in connections, API settings, headers, query values, and bodies. Plain `${NAME}` still reads the environment and `.env` files.
- **Project `.env` editor.** The **Secrets** screen now shows and edits the `.env` file in the project folder. Click **Save .env** to write it; the next preview or run uses the new values without a restart. Values are plain text in the project folder, and the screen says so. A variable set in the app environment still wins.
- **Project bundles.** **Project overview → Export bundle** writes a zip with the project file, its local data files, and a manifest. Secret values and `.env` files are left out. **Import bundle** checks the zip for unsafe paths and unpacked sizes, then restores the project and its files into a folder.
- **API request controls.** Load from API and API export accept Timeout (1 to 120 seconds), Retries (0 to 5), and Retry backoff (0 to 10 seconds). Retries cover GET/POST failures on HTTP 429/500/502/503/504 and connection errors. Paginated GET loads can turn on Resume to continue from where the last successful Run stopped; progress is kept in `.pymorph_state.json` and cleared when the load finishes.
- **S3 and SFTP export.** Export a file steps accept `s3://bucket/key` and `sftp://user@host/path` paths. Split-by-column export stays local. The same optional `boto3` and `paramiko` packages and SFTP environment variables as the load paths are used.
- **Database upsert.** Database export has a new **Update or insert rows** mode. Set the key columns and optional update columns. Missing tables are created; existing rows are updated by key and new rows are inserted. The step report shows rows inserted plus rows updated.
- **Fuzzy dedupe.** Remove duplicate rows can match similar text with a similarity threshold (0 to 1, default 0.85) and optional case and space normalization. Exact matching is still the default.
- **Stronger data checks.** Check data has two new rules: **Value matches a pattern** (regular expression, full match or find, optional allow empty) and **Value exists in another step** (column, earlier step, other column, optional allow empty).
- **Canvas tools.** Zoom in, zoom out, Fit, and Auto layout on the workflow canvas. Ctrl/Cmd/Shift-click selects several steps; the inspector shows bulk Duplicate, Turn on/Turn off, Delete, and Clear actions. Delete removes selected steps when focus is not in a field.
- **Saved version compare.** Project overview → Backups has Compare next to Restore. It shows changed steps, fields, and settings between a backup and the current file, with secret values masked, and a Restore button.
- **Workflow documentation export.** Project overview → Export workflow docs writes a Markdown file with the project details, parameters, connections (no secrets), steps, settings, groups, notes, and step references.
- **Accessibility.** Dialogs trap and restore focus, icon buttons have labels, steps work from the keyboard, `:focus-visible` outlines are clear, reduced motion is respected, and a topbar **High contrast** toggle saves its choice.
- **Plugin step.** A new step type runs a Python function from a `.py` file inside the project folder. The function receives a copy of the table and the step parameters. Files must be trusted: plugin code runs with local Python rights.
- **Release workflow.** `.github/workflows/release.yml` builds Linux, Windows, and macOS bundles on a `v*` tag, signs them when signing secrets are set, pushes a Docker image to GHCR, and creates a GitHub release. CI adds a `live-databases` job that runs the live MySQL and SQL Server tests against service containers.
- **More tests.** New test files cover schedule recurrence and alerts, API retries and resume, cloud export, database upsert, fuzzy dedupe, regex and reference checks, plugin steps, bundles, workflow docs, backup compare, secrets, server endpoints, and workflows. Tutorial 08 adds a small plugin step.

### Changed

- **Test suite cleanup.** Shared test helpers live in `tests/support.py`. Large mixed test files are split by topic (API pagination, database drivers, remote sources, project safety, alerts, server, and CLI tests). New browser tests in `tests/test_browser_followups.py` cover the new screens and accessibility checks.

### Fixed

- **Narrow-window layout.** On phones and small windows, the topbar, workflow toolbar, and preview tools now wrap instead of clipping the project name, Run button, or preview title. Auto layout uses a fixed-height scrolling canvas so the preview stays visible. The Connections dialog footer wraps, and the Secrets name and value fields have equal width.
- **API resume keeps progress after a failure.** When a later page fails (or a later step fails), the cursor from the last full page is saved, so the next run continues where it stopped.
- **Secret references in API bodies.** `${secret:NAME}` and `${NAME}` now resolve in JSON and text request bodies, including nested JSON values.
- **One secret masking path.** Bundles, workflow docs, and backup Compare share `pymorph/redact.py`. URL passwords and secret query values such as `api_key` are masked, and an API base URL with a user name or password is rejected with a clear message.
- **SFTP settings from the project `.env`.** SFTP loads and exports read `PYMORPH_SFTP_PASSWORD` and `PYMORPH_SFTP_KEY` from the project `.env` file, as the tutorial says. SFTP error messages hide a password in the URL.
- **Server request checks.** POST routes require `Content-Type: application/json` and reject cross-origin browser requests. The server header shows the app version.
- **Release notes Docker tag.** Release notes now use the same image tag that the workflow publishes (without the `v` prefix).
- **Smaller code.** Removed unused step-note handling from workflow docs and backup Compare (projects do not keep step notes), shared the SFTP connect code, and fixed unused imports and variables.
- The Dockerfile uses a numeric user ID and JSON form for the health check, so `hadolint` reports no issues.
- Two database tests used `mysql` as an example of an unsupported database kind. They now use `oracle`, so they pass when the MySQL driver is installed.

## 0.3.0

### Added

- **Autosave draft and project backups.** The browser keeps a draft of unsaved changes and offers to restore it after a reload. Each save keeps up to five earlier copies in `.pymorph_backups/` next to the project. **Project overview → Backups** lists copies and restores one.
- **Run guard and run locks.** Run asks before it starts when preview shows failed steps, or when a required parameter is empty. One active run is allowed per project across the browser, the command line, and the scheduler. A second run shows a clear message.
- **Run progress and larger-file safety.** The app shows step progress while a run works. The command line has `pymorph run --progress`. Parquet preview reads batches up to the preview cap. A memory warning appears when the process passes `PYMORPH_MEMORY_LIMIT_MB` (default 2048).
- **Preview diff.** **Compare** shows rows added, removed, or changed between two steps, plus column changes and sample rows.
- **Preview tools.** Sort by clicking a column header. Select a cell range and copy it as TSV with Ctrl/Cmd+C or **Copy cells**. Copy all shown rows with **Export CSV**. A failed Check step highlights the failing rows in the checked table.
- **Expression help.** Add or edit a column shows live expression validation and suggests column references and function names.
- **Six new step types.** Clean text, Regex extract, Date math, Fill empty values, Rank rows, and Running total. See the main tutorial section 38 and Tutorial 08.
- **Turn a step off and on.** The inspector toggle skips a step and passes the previous table through it without exporting.
- **Step search, workflow groups, and canvas notes.** Search the sidebar, group steps in color boxes that collapse, and add notes above the workflow canvas.
- **Templates and recent projects.** New offers starter templates. Open shows the last ten projects.
- **Keyboard reorder and duplicate step.** Alt+Arrow Up/Down moves the selected step. The duplicate button copies it right after it.
- **Schedule tools.** Each schedule can save project parameter values, send a failure alert to an optional webhook, and choose a missed-run policy: Skip missed runs or Run once after a missed run.
- **More connectors.** REST pagination for Load from API (page or offset), optional MySQL and SQL Server connections, and remote source paths (`s3://` and `sftp://`) with optional driver packages. The mock API adds `/paged_orders`.
- **In-app Help and What's new.** The Help button shows project instructions, the tutorial, the tutorial projects guide, and this changelog with the app version.
- **Install and environment check.** `pymorph --check` checks Python, required packages, write access, and the port.
- **Operations files.** Dockerfile, `.dockerignore`, systemd and service samples in `deploy/`, and a CI workflow that tests Windows, macOS, and Linux with Python 3.10 to 3.13.
- **Portable build.** `packaging/build_executable.py` and `packaging/pymorph.spec` build a one-folder PyInstaller app that bundles Python and the app files.
- **More tests.** Browser checks with Playwright, performance checks with large CSV and Parquet files, tests for every new feature and tutorial project, and live protocol checks in `tests/test_live_services.py` (real `boto3` against a local `moto` S3 server, real `paramiko` against a local SFTP server, and opt-in live MySQL and SQL Server checks when `PYMORPH_TEST_*` variables are set).
- **New tutorial project and clips.** Tutorial 08 covers the six new step types. Four short clips in `tutorial/clips/` show newer features.

### Fixed

- Saving an unchanged project no longer creates a duplicate backup.
- A failed Check step now keeps the checked table for the preview so the UI can mark failing rows.

## 0.2.0

### Added

- Database connections for PostgreSQL, SQLite, and DuckDB, with load, export, replace, append, and skip-existing rows.
- JSON, XML, Excel, TSV, and Parquet sources and exports, Parquet folder loading, and split Parquet exports.
- Web API connections and steps: Load from API, Send to API, and secrets from `.env` files.
- Project parameters, Check data, run history, an in-app schedule, incremental loads with `.pymorph.json` state, duplicate-safe appends, Pivot and Unpivot, Split and Merge, dates, Top N rows, SQL query step, and large-source preview caps.
- Seven tutorial projects, the tutorial projects guide, the how-to review, and the regression suite.
- Packaging, the `pymorph` command, start scripts for Windows, macOS, and Linux, the tutorial projects guide, and the step-by-step install guide for all three systems.

## 0.1.0

### Added

- First PyMorph Studio release: browser workspace with a local Python engine.
- Load CSV files, Join, Filter rows, Add or edit a column, Summarize, Sort, Choose columns, Rename columns, Export, Check data, and Preview.
- Undo and redo, copy, paste, drag reorder, run history, and the Regional Sales Report demo project.
