# PyMorph Studio roadmap

This file lists the next steps for PyMorph Studio. Do the steps in order. Each step says why it matters and how to know it is done.

## Where the project is now (28 December 2026)

- Version 0.6.0 is released on GitHub. Tag `v0.6.0` has the three bundles (`pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, `pymorph-studio-macos.zip`) and the Docker image `ghcr.io/adambeltz2/pymorph` (tags `0.6.0`, `0.6`, `latest`). The bundles are unsigned because no signing secrets are set. The six **Next steps (agent plan, 27 December 2026)** items are done in code, docs, tests, screenshots, and clips. The **Flowfile-inspired features (28 December 2026)** are also in: MIT License, data catalog with saved tables and versions, catalog scope and search across saved projects in `projects/`, SQL editor, the SQL editor extras (recent queries, Copy CSV, and **Use as SQL step**), and SQL editor views and charts, on top of the live step preview that was already in the app. Manual checks remain in **Your list**.
- Version 0.5.0 is released on GitHub. Tag `v0.5.0` has the three bundles (`pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, `pymorph-studio-macos.zip`) and the Docker image `ghcr.io/adambeltz2/pymorph` (tags `0.5.0`, `0.5`, `latest`). The bundles are unsigned because no signing secrets are set.
- CI is green on Linux, Windows, and macOS with Python 3.10 to 3.13, plus the `browser`, `performance`, and live MySQL and SQL Server jobs.
- Release workflow check (27 December 2026): a manual run of `.github/workflows/release.yml` on `main` (run 7, run ID `52138539760`) passed on Linux, Windows, macOS, Docker, and live databases with zero warnings. All actions run on Node.js 24. On a manual run, the Docker login step and the `release` job are skipped. So the tag-only release steps (artifact download, GHCR login, and GitHub Release) are still untested until a release tag.
- The 0.5.0 steps are done and released:
  1. This roadmap is updated.
  2. Release check: the release, its three bundles, and the GHCR tags exist. The Linux bundle was downloaded, passed `--version` and `--check`, and served the health endpoint and browser page. On 27 December 2026, a manual run of `.github/workflows/release.yml` on `main` (run 6) passed `pymorph verify` on the unpacked Linux, Windows, and macOS bundles and on the Docker image. The Docker job also started the container and got a healthy `/api/health` reply.
  3. **Headless scheduler (the first 0.5.0 feature):** `pymorph schedule run` runs saved schedules without the browser or web app. It uses the same schedules, run lock, run guard, history, and alerts as the app. `--once` runs due schedules one time; `pymorph schedule status` shows the state and next runs. A scheduler lock stops two schedulers from running the same schedule. The app shows **Runs without the app: on** and pauses its own timer while the headless scheduler is active. Added the sample service `deploy/pymorph-scheduler.service`.
  4. **Optional packages in builds:** Docker has `--build-arg PYMORPH_EXTRAS=cloud,mysql,secrets` (or `all`). PyInstaller has `--extras cloud,mysql,secrets` (or `all`). The docs in `deploy/README.md` and `packaging/README.md` explain both.
  5. **Docs and clips:** the tutorial and tutorial projects guide cover the new commands and build options. The 11 tutorial screenshots and test count were refreshed from the current build. The new clip `tutorial/clips/05_new_screens.mp4` shows the Secrets screen, the project `.env` editor, project bundles, Send test alert, and the headless scheduler state.
  6. **Quality checks in CI:** `ci.yml` has separate `browser` and `performance` jobs, so pull requests show test, browser, and performance results. The performance limits are in `tests/performance_baseline.json`. The release workflow runs the `live-databases` job and records the live MySQL and SQL Server result in the release notes.
- Checked by the release workflow (run 6 on `main`, 27 December 2026): Linux, Windows, and macOS bundles passed `pymorph verify` after unpacking. The Docker image built, passed `pymorph verify`, started, and replied on `/api/health`.
- Still manual or optional:
  - Open the app in a browser on a Windows or macOS computer to check the page by eye. `pymorph verify` tests the server routes, demo preview, and a CSV workflow, but it does not click through the screen.
  - Optional: add the signing secrets from `packaging/README.md` so the bundles open without an operating system warning.

## Your list (manual work for later)

These tasks need your computer, accounts, or certificates. The agent cannot finish them in this workspace. Tick each one when you have checked it.

| # | Task | What to do | What you need |
| --- | --- | --- | --- |
| 3 | Signed release bundles | Add the signing secrets from `packaging/README.md`, then run the Release workflow on a `v*` tag and check that the bundles are signed. | Windows and macOS signing certificates, notary values, and repository secrets. |
| 4 | Google connectors live check | Follow sections 3 to 6 of `tutorial/Manual-Check-Google-Connectors.md` and fill in the results box. Check Sheets and BigQuery reads, sample reads, sheet/table pickers, and key masking. | A Google Cloud project, a service account key, a Google Sheet, and a BigQuery table. |
| 6 | Live email and scheduler alert check | Follow `tutorial/Manual-Check-Live-Alerts.md`. The webhook check already passed on 27 December 2026. | SMTP settings, an email address, a webhook URL, and a computer with Task Scheduler or systemd. |
| 5 (optional) | Browser look on Windows or macOS | Open the bundle and check the page by eye. `pymorph verify` does not click through the screen. | A Windows or macOS computer. |
| 7 | Google write live check | Follow section 7 of `tutorial/Manual-Check-Google-Connectors.md`: turn on **Allow writes**, append rows to a test sheet tab, insert rows into a test BigQuery table, and check the results. | A Google Cloud project, a service account key with **BigQuery Data Editor**, a Google Sheet with a `WriteCheck` tab, and a BigQuery test table. |
| 8 | Airtable live check | Create a personal access token with `data.records:read`, add an **Airtable** connection with the token as `${AIRTABLE_TOKEN}`, click **Test connection**, load a base and table, check the rows, and check that the project file keeps the placeholder. | An Airtable account, a base with a table, and a personal access token. |

## Next steps (agent plan, 27 December 2026)

These are the next tasks the agent can do without your accounts, in order. The agent starts with the first item unless you choose another. Update this section when an item starts or ends.

| Order | Item | Size | Why it is next | Status (27 December 2026) |
| --- | --- | --- | --- | --- |
| 1 | Google write support in Send to API | 2 to 3 days | The Google read connectors are built, but Send to API stays REST only. Writing rows to Sheets and BigQuery closes that gap. | Done: **Allow writes** on Google connections (off by default), Sheets append and range update, BigQuery insertAll, read/write scopes, retries and key masking, mock-server tests in `tests/test_google_connectors.py`, docs. Live write check is **Your list** item 7. |
| 2 | Connection test with sample read and a sheet or table picker | 2 to 4 days | Test connection only checks Google sign-in. A sample read and a picker for sheet and table names cut setup errors and help the live check. | Done: **Test with sample read** in Load from API steps, `POST /api/apis/sample`, `POST /api/apis/picker`, Google Sheets tab picker, BigQuery dataset and table picker, tests and docs. |
| 3 | Reusable API connections across projects | 2 to 4 days | API connections are saved in one project file. A shared list in the data folder lets users reuse them with secrets still by reference. | Done: `pymorph/shared.py`, shared list in the API connections dialog, `GET /api/apis/shared`, `POST /api/apis/shared/save` and `/delete`, plain secrets rejected, tests in `tests/test_shared_api.py`, docs. |
| 4 | Check API connections from the command line | 1 to 2 days | Test connection exists only in the app. A small CLI command lets Task Scheduler and systemd users check a connection before a run. | Done: `pymorph connections test PROJECT` with `--name`, `--base-dir`, and `--json`, launcher usage, tests in `tests/test_cli_connections.py`, docs. |
| 5 | More connectors (for example Airtable or Notion) | 4 to 7 days | Each new provider needs sign-in, mock tests, docs, and a live check on your list. Do this after the Google work is complete. | Done for Airtable reads: provider, personal access token, paging, view, Max rows warning, nested-field flattening, mock tests in `tests/test_airtable.py`, UI and docs. Live check is **Your list** item 8. Notion is not built. |
| 6 | 0.6.0 packaging and release prep | 1 to 2 days | Bump the version, refresh the tutorial screenshots and clips, and update the changelog after the next feature ships. | Done for the version and assets: version 0.6.0 in `pyproject.toml` and `pymorph/__init__.py`, `CHANGELOG.md` section, README, tutorial, tutorial projects, manual check guides, 19 screenshots (11 refreshed and 8 new connection screens), and 6 clips (01 to 05 re-recorded, new `06_api_connections.mp4`). The `v0.6.0` tag and release were published on 28 December 2026. Live checks remain in **Your list**. |

### Pick: Google write support in Send to API

Send to API will send table rows to saved Google connections as well as REST connections:

- **Google Sheets:** choose append rows or update a range. Enter the spreadsheet ID or URL, the range, and whether values are raw or user-entered. Use the `https://www.googleapis.com/auth/spreadsheets` scope.
- **BigQuery:** choose a dataset and table and insert rows with the insertAll method. Use the `https://www.googleapis.com/auth/bigquery.insertdata` scope.
- **Writes are opt-in:** add an **Allow writes** setting to Google connections, off by default. A connection with this setting off keeps its read-only scope. Preview stays read-only: Send to API runs only on Run, after a Check data step if the project has one.
- **Same request controls:** reuse the Send to API timeout, retries, retry backoff, and the run-only rule. Keep the service account key and access token out of errors, workflow docs, history, and project bundles.
- **Tests and docs:** add mock-server tests in `tests/test_google_connectors.py` for appends, range updates, BigQuery inserts, an off-by-default write setting, retries, and key masking. Update `README.md`, the tutorial, and `tutorial/Tutorial-Projects.md`. Add a live Google write check to **Your list** after the build.

## Next steps after 0.5.0

1. **Finish the 0.5.0 release check.** Done for the bundles and Docker: `pymorph verify` passed on the Linux, Windows, and macOS bundles and on the Docker image in release run 6 (27 December 2026). Docker also started the container and passed the `/api/health` check. Optional and still open: a browser look on Windows or macOS, and the signing secrets.
2. **Brainstorm features.** Done: see **Feature pick after 0.5.0** below. The pick is alert targets on command-line runs.
3. **Brainstorm testing.** Done: see **Tests to add** below.
4. **Write the test plan first.** Done: the test plan is below. Start the code next.
5. **Build, document, and release.** Done for items 1, 2, 4, and 5 of the backlog. Next: work the **Next steps (agent plan)** below, and finish **Your list** when you can. Bump the version and tag the release when CI is green and the manual checks pass.

| Candidate | Value | Size |
| --- | --- | --- |
| Alert targets on command-line runs | `pymorph run` can send the same alerts as a schedule. Useful for Task Scheduler and systemd timer users. | 1 to 2 days |
| Run dashboard across projects | One screen shows the last run, status, and next run for every saved project. | 2 to 4 days |
| More connectors (for example Google Sheets or BigQuery) | Opens new data sources. Each connector needs tests and docs. | 4 to 7 days |
| Signed release bundles | Remove the operating system warning for users who download the bundles. Needs signing certificates and repository secrets. | 1 day plus certificate setup |

## Backlog (priority order)

All open work lives here in priority order. Build and check each item in this order. Every item adds or extends its tests before it is done. Keep the full test suite green before each commit.

| Priority | Item | Score | Size | Status |
| --- | --- | --- | --- | --- |
| 1 | Alert targets on command-line runs (`pymorph run --alert-webhook`, `--alert-email`, `--alert-format`, `--alert-retries`, `--alert-on-success`) | 8.7 | 1 to 2 days | Done: commit `1a43b26` pushed to `main`; CI passed (15 of 15 jobs). `tests/test_cli_alerts.py` and docs are on `main`. |
| 2 | Run dashboard across projects | 6.7 | 2 to 4 days | Done: `GET /api/dashboard`, the top-bar **Dashboard** screen, `tests/test_dashboard.py`, browser test, and docs. The dashboard finds projects from recent projects, run history, saved schedules, and the `projects/` folder. |
| 3 | Signed release bundles | 6.0 | 1 day plus certificate setup | Waiting on you: add the signing secrets from `packaging/README.md` (see **Your list**). |
| 4 | More connectors (for example Google Sheets or BigQuery) | 5.3 | 4 to 7 days | In progress: Google Sheets and Google BigQuery read connectors are built with a service account key, mock-server tests, docs, and a browser test. Waiting on you: the live check with a real Google account (see **Your list** and `tutorial/Manual-Check-Google-Connectors.md`). |
| 5 | Manual 0.5.0 release checks: start the Windows and macOS bundles; build and start the Docker image locally and run one project | none | 0.5 day | Done: manual release workflow run 6 on `main` (27 December 2026) passed. `pymorph verify` passed on the unpacked Linux, Windows, and macOS bundles and on the Docker image, and the Docker container started and passed the `/api/health` check. Manual release workflow run 7 (run ID `52138539760`, 27 December 2026) passed on Linux, Windows, macOS, Docker, and live databases with zero warnings. `release.yml` runs these checks on each release. Tag-only steps (artifact download, GHCR login, and GitHub Release) are still untested until a release tag. Optional: open the app in a browser on Windows or macOS to look at the page by eye. |
| 6 | Live alert check: one real webhook or Slack alert and one real email from a Task Scheduler or systemd timer run | none | 0.5 day | Waiting on you: the webhook check passed on 27 December 2026 (JSON failure and Slack success alerts arrived). Still open: the real email alert and the Task Scheduler or systemd timer run (see **Your list** and `tutorial/Manual-Check-Live-Alerts.md`). |

## Feature pick after 0.5.0 (26 December 2026)

Status: done. The pick is on `main` as item 1 of the **Backlog**, with tests in `tests/test_cli_alerts.py` and docs in `README.md`, `deploy/README.md`, and the tutorial.

### Scores

Each candidate gets 1 to 5 for **value**, **fit** (can we build, test, and finish it now?), and **safety** (5 is low risk of data loss, hard-to-undo changes, or security problems). The score is the average times 2, out of 10.

| Candidate | Size | Value | Fit | Safety | Score |
| --- | --- | --- | --- | --- | --- |
| Alert targets on command-line runs | 1 to 2 days | 4 | 5 | 4 | 8.7 |
| Run dashboard across projects | 2 to 4 days | 4 | 3 | 3 | 6.7 |
| More connectors (Google Sheets or BigQuery) | 4 to 7 days | 4 | 2 | 2 | 5.3 |
| Signed release bundles | 1 day plus certificate setup | 4 | 2 | 3 | 6.0 |

Notes:

- **Alert targets on command-line runs:** The alert code already exists (`pymorph/alerts.py` and the schedule alert code in `pymorph/scheduler.py`). The headless scheduler and the Task Scheduler and systemd timer docs help users run projects without the app, but those runs send no alert on failure. Small change, no new accounts or certificates.
- **Run dashboard across projects:** Good value for users with many projects. It needs a new server endpoint, a new screen, and browser tests. Where the dashboard finds projects needs a design choice.
- **More connectors:** High value but large. Needs new packages, credentials, mock servers, and docs. Live tests need real accounts.
- **Signed release bundles:** Removes the warning on every bundle, but it waits for signing certificates and repository secrets. It cannot be tested on this computer. Do it when the certificates exist.

### Pick: alert targets on command-line runs

`pymorph run` will send the same alerts as a schedule when a run fails, and on success when asked. Users pass the target on the command line:

- `--alert-webhook URL` with `--alert-format json|slack|teams` (default `json`).
- `--alert-email ADDRESS` with `--alert-format email`. Uses the `PYMORPH_SMTP_*` settings in the environment.
- `--alert-retries N` (0 to 5, default 2).
- `--alert-on-success` sends an alert for a good run too. By default, alerts go only on failure.

Reuse `send_alert`, `send_email_alert`, `alert_summary`, `validate_webhook_url`, and `validate_email`. Send the alert after the run and the history record. Do not change the exit code: 1 for a failed run, 0 for a good run, 2 for a bad project or option. If the alert fails, print one short line to stderr and keep the run result. Keep the webhook URL, email address, and SMTP password out of the output, the JSON result, and the history entry. Do not send an alert when the project file cannot be loaded, a parameter is not valid, or the run lock is busy.

### Tests to add

New test file `tests/test_cli_alerts.py` (reuse `WebhookServer` from `tests/test_alerts_ops.py` and `FakeSMTP` from `tests/test_schedule_recurrence.py`):

1. **Success and failure:** a failed run with `--alert-webhook` sends one JSON alert with `event: run-failed`, project name, error text, and trigger `cli`, and exits 1. A good run sends no alert by default. With `--alert-on-success`, a good run sends `event: run-succeeded` and exits 0.
2. **Formats:** `slack` and `teams` send the same summary text as schedule alerts. An unknown format exits 2 and runs nothing.
3. **Option checks:** a bad webhook URL or bad email address exits 2 before the project runs. `--alert-retries` outside 0 to 5 exits 2 with a clear message.
4. **Email:** `--alert-format email --alert-email ops@example.test` uses a patched SMTP client and the `PYMORPH_SMTP_*` environment. A missing `PYMORPH_SMTP_HOST` gives a clear alert error and does not change the run exit code.
5. **Retries:** HTTP 500, HTTP 429, and network errors are retried with backoff; `--alert-retries 0` makes one attempt; HTTP 400 makes one attempt. (Retry loop tests exist for `send_alert`; these check the CLI pass-through.)
6. **Delivery failure keeps the result:** when the webhook returns 500 on every try, a failed run still exits 1, a good run with `--alert-on-success` still exits 0, history records the run once, and stderr prints the alert error without the URL.
7. **Secrets and JSON:** the `--json` output, the printed result, and the history entry contain no webhook URL, email address, or SMTP password.
8. **No alert cases:** no alert without alert options; no alert when the project file is missing or invalid, a `--param` is not valid, or the project run lock is busy. `--no-history` still sends the alert when alert options are given.
9. **History stays the same as today:** the history entry trigger remains `cli`, and adding alerts does not change its fields.

Docs and doc tests:

- Update `README.md`, `deploy/README.md` (Task Scheduler and systemd timer samples), and the tutorial with the new flags.
- Add checks in `tests/test_cli_alerts.py` that the README, `deploy/README.md`, and `pymorph run --help` mention `--alert-webhook`, `--alert-email`, `--alert-format`, and `--alert-on-success`.

Manual check before release: send one real webhook alert (for example to Slack) and one real email from a Task Scheduler or systemd timer run. The local tests do not cover real servers.

## Follow-ups after 0.6.0 (27 December 2026)

These are the next tasks after the 0.6.0 work, in order. Start at the top unless you choose another.

| Order | Item | Size | Why it is next |
| --- | --- | --- | --- |
| 1 | Refresh tutorial screenshots and clips for 0.6.0 | 0.5 to 1 day | Done (27 December 2026): 11 walkthrough screenshots refreshed, 8 connection screenshots added, clips 01 to 05 re-recorded, new `06_api_connections.mp4`, and tutorial text updated for the new connection controls. Assets were built with `tutorial_build/build_screenshots.py` and `tutorial_build/build_clips.py`; frames were checked by eye. |
| 2 | Complete the manual checks in **Your list** | Your time | Live Google reads and writes (items 4 and 7), Airtable (item 8), email and scheduler alerts (item 6), and signing secrets (item 3). The `v0.6.0` tag and release were published on 28 December 2026. |
| 3 | Harden Google and BigQuery writes | 1 to 2 days | Done (27 December 2026): each BigQuery row gets a stable `insertId` made from the target table, row number, and row values, so a retry does not add duplicates. Sheets append has an **Include column header row when appending** setting, off by default. Tests cover a retry after HTTP 503, the header row, and **Check data** before **Send to API** (a failed check skips the write). Docs, changelog, and helper tests are updated. The docs note that BigQuery keeps insert IDs for a short dedupe window only, so a repeated run in that window can have identical rows dropped. Screenshot 18 is refreshed with the append header checkbox, and the browser test checks that checkbox. |
| 4 | Shared connections polish | 1 to 2 days | Done (27 December 2026): `pymorph connections test --shared` tests the shared list (project path optional, only sets the base folder; `--name` and `--json` work). Project copies store `shared_id` and show **From shared connection** in the list. Shared connections have an edit button, and a project copy shows **Update shared connection**; both ask for a confirm that warns about other projects. **Update shared connection** from a project copy also saves that copy. Docs, changelog, CLI tests, store tests, and the browser test cover the new behavior. |
| 5 | Sample read and test for REST connections | 2 to 3 days | Done (27 December 2026): **Test with sample read** works for REST **Load from API** steps. It sends GET only (other methods ask for Run), keeps the first page parameters, stops after one response, and shows the columns and the first rows. A saved REST connection editor has **Sample request (optional)**: pick a GET Load from API step, and **Test sample request** sends that step's request with the unsaved connection values and shows the first rows. Nothing is written. Unit, route, browser, and docs tests cover the change. |
| 6 | More connectors and writes | 4 to 7 days | Add Notion reads or Airtable writes after the live Airtable check passes. Each provider needs sign-in, mock tests, docs, and a live check in **Your list**. |
| 7 | MIT License, data catalog, and SQL editor | 4 to 7 days | Done (28 December 2026): see **Flowfile-inspired features** below. Unit, route, browser, and docs tests cover the change. |

### Next pick

Follow-up 1 (refresh tutorial screenshots and clips), follow-up 3 (harden Google and BigQuery writes), follow-up 4 (shared connections polish), follow-up 5 (sample read and test for REST connections), and follow-up 7 (MIT License, data catalog, and SQL editor) are done. Next is **Your list** when the accounts and certificates are ready, then follow-up 6 (more connectors and writes) after the live Airtable check passes. Phase 2 (SQL editor extras), phase 3 (catalog across projects and search), and phase 4 (SQL editor views and charts) are done as well. All four parts of the **Flowfile-inspired features** below are done. The next agent-only step is follow-up 6 (more connectors and writes) after the live Airtable check passes.

## Flowfile-inspired features (28 December 2026)

Flowfile (flowfile.io) is a visual ETL tool with a canvas, a data catalog, a SQL editor, dashboards, and a Python view. PyMorph Studio is an ETL tool too. This section records what we took from Flowfile, how each part fits the app, and what comes next.

### What is in 0.6.0 now

| Item | Status | How it fits PyMorph Studio |
| --- | --- | --- |
| MIT License | Done (28 December 2026) | `LICENSE`, `pyproject.toml` license field, package and PyInstaller data, README License section, tutorial. |
| Preview data at every step | Already in the app; catalog extends it (28 December 2026) | The preview panel updates live for the selected step, and each step card shows row and column counts. The new data catalog adds the first rows and column summary for every step output in one place, so you can check any step without selecting it first. |
| Data catalog | Done (28 December 2026) | **Catalog** in the top bar lists every table the project makes with preview rows, columns, column summary, and lineage (inputs, used by, output). It runs the current project in preview mode, so unsaved edits show and nothing is written. Tables are live step outputs; saved copies are listed beside them. |
| Saved catalog tables and versions | Done (28 December 2026) | **Save to catalog** stores the full output of a live step table as a Parquet copy in `.pymorph_data/catalog` with its metadata. **Save result as** in the SQL editor stores a named SQL result the same way. A second save adds a version and keeps the earlier copies. The catalog shows saved tables beside live tables, with a version picker, preview, column summary, and source. **Remove version** and **Remove saved table** delete copies after a confirm. Saving needs a saved project file. |
| SQL editor | Done (28 December 2026) | **SQL** in the top bar opens a DuckDB editor over the project tables. Each step output gets a stable SQL name from the step name. It runs one SELECT, shows up to 500 rows, and writes nothing. External access is off, as in the SQL query step. |
| SQL editor extras | Done (28 December 2026) | **Recent** keeps the last 10 queries you run in the browser. **Copy CSV** copies the shown rows with a header row. **Use as SQL step** adds a **SQL query** step after the single table's step when the query reads one table, and changes that table name to `input` (the previous step). |
| Catalog across projects and search | Done (28 December 2026) | A **Scope** choice switches the catalog from **This project** to **Saved projects (projects/)**, which groups the live step tables from every saved project file in the `projects/` folder. A **Search** box filters by table and column names. A project that cannot load shows its path and a clear error, and the other projects stay. |
| SQL editor views and charts | Done (28 December 2026) | **Save view** in the SQL editor keeps a query as a named **Table** view or **Bar chart** view. A chart shows row counts or number totals by a label column, sorted high to low. Saved views show in **Views** on the left; click one to run its query again, or **Remove view** to delete it after a confirm. Views live in `.pymorph_data/views` under the saved project path. |

The workflow stays a linear list of steps. These features add reading and checking tools around it; they do not change the project file format or the run path.

### How to work the next parts in (in order)

| Order | Item | Size | How it fits | Done when | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | Saved catalog tables and versions | 3 to 5 days | Add **Save to catalog** (or catalog on Run) for an export or SQL result. Store a Parquet copy and metadata in the project folder or `.pymorph_data`, with row count, columns, source step, and last run time. The catalog then shows saved tables beside live step tables. | A saved table stays after reload, a second save keeps a version, and the catalog lists both. Tests and docs cover it. | Done (28 December 2026): **Save to catalog** on live step tables and SQL results, Parquet copies and metadata in `.pymorph_data/catalog`, versions kept on each save, saved tables beside live tables with a version picker, `POST /api/catalog/save`. **Remove version** and **Remove saved table** with a confirm delete copies, through `POST /api/catalog/delete`. Unit, route, browser, and docs tests cover it. |
| 2 | SQL editor extras | 1 to 2 days | Keep recent queries in the browser, copy results as CSV, and add **Use as SQL step** when the query only uses `input` (the previous step). | Queries survive closing the modal, Copy CSV works, and the step adds with the query filled in. Tests cover it. | Done (28 December 2026): **Recent** keeps the last 10 queries in the browser, **Copy CSV** copies the shown rows with a header row, and **Use as SQL step** adds a SQL step after the single table's step with `input` in place of the table name. `POST /api/sql` adds `used_tables` and `step_query`. Unit, browser, and docs tests cover it. |
| 3 | Catalog across projects and search | 2 to 3 days | Add a catalog scope choice for saved projects in `projects/`, and a search box for table and column names. Use the existing run dashboard pattern for the project list. | The catalog shows tables from several projects, search finds a column, and a project that fails to load shows a clear error. | Done (28 December 2026): **Scope** choice for **This project** or **Saved projects (projects/)**, **Search** box for table and column names, a scan of `projects/` like the run dashboard, and a clear error for a project that cannot load. `POST /api/catalog` accepts `scope` and `search`; the projects scope returns `projects`, `project_count`, and `failed_count`. Unit, route, browser, and docs tests cover it. |
| 4 | SQL editor views and charts | 3 to 5 days | Save a query result as a chart or table view, as Flowfile does with dashboards. Start with a saved result table; charts can follow. | A saved view reloads from its query, and a chart shows counts or totals. Tests and docs cover it. | Done (28 December 2026): **Save view** saves a query as a **Table** view or a **Bar chart** view of row counts or number totals; views show in **Views** on the left, run their query again when opened, and **Remove view** deletes a view after a confirm. Views live in `.pymorph_data/views`. Routes: `POST /api/views/save`, `POST /api/views/delete`, and `views` in `POST /api/sql`. Unit, route, browser, and docs tests cover it. |

Not planned for now: a canvas graph with branches (PyMorph stays a step list), a Python notebook, and publishing flows as HTTP endpoints. Revisit these after the items above.

## Completed in 0.6.0

- Google write support in Send to API: **Allow writes** (off by default), Sheets append and range update, BigQuery insertAll, read and write scopes.
- Google write hardening: stable BigQuery `insertId` per row for retries, optional column header row for Sheets append, and tests for **Check data** before **Send to API**.
- Connection test with sample read (`POST /api/apis/sample`) and sheet, dataset, and table pickers (`POST /api/apis/picker`).
- Shared API connections in the app data folder, with secret references only.
- `pymorph connections test PROJECT` on the command line.
- Airtable read connector with personal access token.
- MIT License (`LICENSE`, package metadata, build data, README).
- Data catalog (`POST /api/catalog`, **Catalog** screen) and SQL editor (`POST /api/sql`, **SQL** screen) over the project step tables.
- Saved catalog tables and versions (phase 1 of the Flowfile-inspired roadmap): **Save to catalog** for step tables and SQL results, Parquet copies and metadata in `.pymorph_data/catalog`, a version kept on each save, saved tables listed beside live tables with a version picker, `POST /api/catalog/save`, and **Remove version** / **Remove saved table** with a confirm through `POST /api/catalog/delete`.
- SQL editor extras (phase 2 of the Flowfile-inspired roadmap): **Recent** queries kept in the browser, **Copy CSV**, **Use as SQL step** for one-table queries, and `used_tables` / `step_query` in `POST /api/sql`.
- Catalog across projects and search (phase 3 of the Flowfile-inspired roadmap): **Scope** choice for saved projects in `projects/`, **Search** box for table and column names, and clear errors for projects that cannot load, through `scope` and `search` in `POST /api/catalog`.
- SQL editor views and charts (phase 4 of the Flowfile-inspired roadmap): **Save view** for **Table** and **Bar chart** views (row counts or number totals), **Views** list, **Remove view** after a confirm, storage in `.pymorph_data/views`, `POST /api/views/save`, `POST /api/views/delete`, and `views` in `POST /api/sql`.
- Version 0.6.0, changelog, README, tutorial, tutorial projects, and manual check guides.
- New tests: `tests/test_airtable.py`, `tests/test_shared_api.py`, `tests/test_cli_connections.py`, and new cases in `tests/test_google_connectors.py`.
- Tutorial screenshots and clips refreshed for 0.6.0: 11 walkthrough screenshots, 8 new connection screenshots, clips 01 to 05 re-recorded, new `06_api_connections.mp4`, and tutorial text updated.
- Released: tag `v0.6.0` and GitHub Release on 28 December 2026 with the Linux, Windows, and macOS bundles. Open: live checks remain in **Your list**.

## Completed in 0.5.0

- Headless scheduler (`pymorph schedule run`, `--once`, `pymorph schedule status`, scheduler lock and app state line, sample service file).
- Optional packages in Docker and PyInstaller builds.
- Browser and performance jobs in CI and a saved performance baseline.
- Live MySQL and SQL Server result in the release notes.
- Docs, tutorial, and the `05_new_screens.mp4` clip.

## Not planned for now

- **User login and hosted multi-user use.** PyMorph Studio is a local tool for one user. Login would change the design, the data folder, and the server request checks.
