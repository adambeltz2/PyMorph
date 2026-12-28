# PyMorph Studio

PyMorph Studio is a local visual data workspace with a Python engine. You build a workflow from steps: load data, join and filter rows, add columns, summarize, check data, and export the result. The app runs in your browser on your own computer, so your data files stay on your computer.

It works with CSV, TSV, text, JSON, XML, Excel, and Parquet files, SQLite, DuckDB, and PostgreSQL databases (MySQL and SQL Server are optional), web APIs, Google Sheets, Google BigQuery, Airtable, and S3 or SFTP paths. It also has project parameters, run history, a run dashboard across projects, schedules with alerts, saved backups, and a Secrets screen.

Google Sheets and BigQuery connections sign in with a Google service account key and read-only access by default. Turn on **Allow writes** on a connection to append or update Google Sheets ranges or insert BigQuery rows from a **Send to API** step when you press Run. An append can write the column header row first. BigQuery rows get a stable `insertId`, so a retry does not add duplicates. BigQuery keeps these IDs for a short dedupe window only: a repeated run in that window can have identical rows dropped as duplicates. Airtable connections read records with a personal access token. No extra packages are needed. See section 16 of the tutorial for setup steps.

## Requirements

- Python 3.10 or newer for the source install. The prebuilt bundles include Python.
- A modern web browser.
- Internet access for the first install. It downloads four Python packages: `openpyxl`, `psycopg`, `pyarrow`, and `duckdb`.

## Install

### Prebuilt bundle (no Python needed)

Download the file for your system from the [latest release](https://github.com/adambeltz2/PyMorph/releases/latest):

| System | File | Start |
| --- | --- | --- |
| Windows | `pymorph-studio-windows.zip` | Unzip the file, then double-click `pymorph-studio.exe` in the `pymorph-studio` folder. |
| macOS | `pymorph-studio-macos.zip` | Unzip the file, then run `./pymorph-studio/pymorph-studio`. |
| Linux | `pymorph-studio-linux.tar.gz` | Run `tar -xzf pymorph-studio-linux.tar.gz`, then run `./pymorph-studio/pymorph-studio`. |

The bundles are not signed yet. Windows SmartScreen or macOS Gatekeeper can show a warning. Choose the option to open the app anyway.

### From source

Run these commands in the project folder (the folder with `app.py` and `pyproject.toml`):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

On Windows, use `py -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` (PowerShell) or `.venv\Scripts\activate.bat` (Command Prompt). In the remaining commands, use `python` in place of `python3`.

To start the app without installing the `pymorph` command, run `python app.py` in the source folder after the Python packages are installed. To install the Python packages only, run `python -m pip install -r requirements.txt`.

Optional extras:

- `python -m pip install ".[secrets]"` stores secret values in the OS key store.
- `python -m pip install ".[cloud]"` adds S3 and SFTP support.
- `python -m pip install ".[mysql]"` or `".[sqlserver]"` adds those database drivers. SQL Server also needs the Microsoft ODBC Driver for SQL Server on the computer that runs the app.

### Docker

Pull and start the published image:

```bash
docker pull ghcr.io/adambeltz2/pymorph:0.6.0
docker run -d --name pymorph-studio -p 3000:3000 \
  -v "$PWD/projects:/app/projects" \
  -v "$PWD/.pymorph_data:/app/.pymorph_data" \
  ghcr.io/adambeltz2/pymorph:0.6.0
```

Open <http://127.0.0.1:3000>. See [deploy/README.md](deploy/README.md) for other image tags, optional packages, and container commands.

## Start

With the virtual environment active, run:

```bash
pymorph
```

The app opens at <http://127.0.0.1:3000> and opens your default browser. Press Ctrl+C in the terminal to stop it.

- `pymorph --version` prints the installed version.
- `pymorph --no-browser` starts the app without opening a browser.
- `pymorph --port 3001` uses another port.
- `pymorph --check` checks Python, the required packages, write access, and the port.
- `pymorph verify` checks the app that is running it: packages, app files, the local server (health route, page, script, and demo preview), and a small workflow with an export. Run it on a source install, a bundle (`pymorph-studio verify`), or inside the Docker image (`docker run --rm IMAGE pymorph verify`). It uses temporary folders and a free port, and it does not touch saved projects. The release workflow runs it on each bundle and on the Docker image; on 27 December 2026 it passed for the Linux, Windows, and macOS bundles and the Docker image.
- `./start-pymorph.sh` (macOS and Linux) or `start-pymorph.bat` (Windows) starts the app with one click. Install first.

## Tutorial

- [PyMorph Studio Tutorial](tutorial/PyMorph-Studio-Tutorial.md) walks through the demo project step by step and covers every feature, including install help for Windows, macOS, and Linux.
- [Tutorial video](tutorial/PyMorph-Studio-Tutorial.mp4) shows the basic workflow in about two minutes. Short clips for newer features are in `tutorial/clips/`.
- [Tutorial Projects](tutorial/Tutorial-Projects.md) guides you through eight saved projects in `examples/tutorials/`.
- `examples/regional_sales.pymorph` is the demo project used in the tutorial.

## More

- **Data catalog and SQL editor:** every step card shows its row and column counts, and selecting a step previews its rows and columns live. The **Catalog** button in the top bar lists every table the project makes, with the first rows, the column summary, and lineage (the steps that feed it and the steps that use it), plus the tables you saved. **Save to catalog** stores the full output of the selected live step table as a Parquet copy in `.pymorph_data/catalog`, with its row count, columns, column summary, source step, and save time. A second save of the same table adds a version and keeps the earlier copies. Saved tables stay after you reload the app or run the project again; the catalog lists saved tables beside live tables, with a version picker for each saved table. To clean up saved copies, open a saved table and click **Remove version** to delete the selected version or **Remove saved table** to delete the table with all its versions. Both buttons ask for a confirm first, then delete the Parquet files from `.pymorph_data/catalog`; live step tables do not change. The catalog has a **Scope** choice: **This project** shows the open project, and **Saved projects (projects/)** shows the live step tables from every saved project file in the `projects/` folder, grouped by project. It scans that folder the same way the **Dashboard** list does. A project that cannot load is shown with its path and a clear error, and the other projects still show their tables. The **Search** box filters tables by table name, SQL name, or column name; in **Saved projects** scope it also matches the project name, and the saved tables in **This project** scope match too. In the SQL editor, type a name in **Save result as** and click **Save to catalog** to store the full query result under that name. **Query in SQL editor** opens the **SQL** editor for a live table. The SQL editor runs one SELECT over the project tables with DuckDB and shows the first 500 rows. Each step output gets a SQL table name from its step name, such as `summarize_by_region`; repeated names get `_2`, `_3`, and so on. The editor runs the current project in preview mode: export steps and write steps do not run, and the query cannot read files directly. **Copy CSV** copies the shown rows with one header row as CSV text. The queries you run stay in **Recent** on the left side of the editor in this browser, so you can click one to load it again after you close the editor or reload the app. When a query reads one table, **Use as SQL step** adds a **SQL query** step right after that table's step, with the query filled in and the table name changed to `input` (the previous step). A query that reads two or more tables cannot become a SQL step. Click **Save view** to keep a query result as a named view: a **Table** view shows the rows again, and a **Bar chart** view shows counts or totals for a label column (X axis) and a value column (Y axis, or **Count rows**). Saved views are listed under **Views** on the left of the SQL editor; click one to run its query again, or click **Remove view** (with a confirm) to delete the view while the query stays in the editor. Views belong to the saved project file and live in `.pymorph_data/views`. Saving needs a saved project file.
- The **Dashboard** button in the top bar shows the last run, status, and next run for every saved project. Failed last runs come first. It lists recent projects, projects with run history or a schedule, and `.pymorph` files in the `projects/` folder.
- `pymorph run PROJECT` runs a saved project from the command line. Use `pymorph run --help` for options. Add `--alert-webhook URL` or `--alert-email ADDRESS` to send an alert on failure: `--alert-format json|slack|teams|email` (default `json`), `--alert-retries N` (0 to 5, default 2), and `--alert-on-success` (also alert on a good run). Email uses the `PYMORPH_SMTP_*` settings. An alert error prints one line to stderr and does not change the run exit code.
- `pymorph connections test PROJECT` tests the API connections saved in a project. Use `--name NAME` for one connection and `--json` for JSON output. Use `--shared` to test the shared connections in `.pymorph_data/api_connections.json` instead (the project path is optional with `--shared`). Exit code is 0 when every connection works and 1 when one fails.
- **Shared API connections:** in **APIs**, use **Save to shared list** in the connection editor to save a connection for all projects in `.pymorph_data/api_connections.json`, then **Add to project** from the shared list. A project copy shows **From shared connection** in the list. To change the shared copy, edit it under **Shared connections**, or open a project copy and click **Update shared connection**; a confirm dialog shows the effect on other projects. Sign-in secrets in shared connections must use environment references such as `${API_TOKEN}`.
- **Google writes, sample reads, and pickers:** turn on **Allow writes** on a Google connection to send rows to Google Sheets or BigQuery from **Send to API** on Run. **Include column header row when appending** adds the header row first. BigQuery rows get a stable `insertId`, so a retry does not add duplicates. BigQuery keeps these IDs for a short dedupe window only: a repeated run in that window can have identical rows dropped as duplicates. In **Load from API**, use **Test with sample read**, **Load sheet names**, or **Load datasets** and **Load tables**. **Test with sample read** works for REST steps too: it sends the step's GET request and shows the columns and the first rows. In a saved REST connection editor, **Sample request (optional)** lets **Test sample request** send a GET request from a Load from API step instead of a GET to the base URL, and shows the first rows.
- `pymorph schedule run` runs saved schedules without the app. `pymorph schedule status` shows the scheduler state and next runs.
- `pymorph test` runs the syntax checks and regression tests.
- [CHANGELOG.md](CHANGELOG.md) lists the changes in each version.
- `deploy/` has samples for running projects without the browser window, and `packaging/` has scripts for a portable app build. See the README in each folder.

## License

PyMorph Studio is open source under the MIT License. See [LICENSE](LICENSE).
