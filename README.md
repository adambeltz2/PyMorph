# PyMorph Studio

PyMorph Studio is a local visual data workspace with a Python engine. You build a workflow from steps: load data, join and filter rows, add columns, summarize, check data, and export the result. The app runs in your browser on your own computer, so your data files stay on your computer.

It works with CSV, TSV, text, JSON, XML, Excel, and Parquet files, SQLite, DuckDB, and PostgreSQL databases (MySQL and SQL Server are optional), web APIs, and S3 or SFTP paths. It also has project parameters, run history, schedules with alerts, saved backups, and a Secrets screen.

## Requirements

- Python 3.10 or newer.
- A modern web browser.
- Internet access for the first install. It downloads four Python packages: `openpyxl`, `psycopg`, `pyarrow`, and `duckdb`.

## Install

Run these commands in the project folder (the folder with `app.py` and `pyproject.toml`):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

On Windows, use `py -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` (PowerShell) or `.venv\Scripts\activate.bat` (Command Prompt). In the remaining commands, use `python` in place of `python3`.

Optional extras:

- `python -m pip install ".[secrets]"` stores secret values in the OS key store.
- `python -m pip install ".[cloud]"` adds S3 and SFTP support.
- `python -m pip install ".[mysql]"` or `".[sqlserver]"` adds those database drivers.

## Start

With the virtual environment active, run:

```bash
pymorph
```

The app opens at <http://127.0.0.1:3000> and opens your default browser. Press Ctrl+C in the terminal to stop it.

- `pymorph --no-browser` starts the app without opening a browser.
- `pymorph --port 3001` uses another port.
- `pymorph --check` checks Python, the required packages, write access, and the port.
- `./start-pymorph.sh` (macOS and Linux) or `start-pymorph.bat` (Windows) starts the app with one click. Install first.

## Tutorial

- [PyMorph Studio Tutorial](tutorial/PyMorph-Studio-Tutorial.md) walks through the demo project step by step and covers every feature, including install help for Windows, macOS, and Linux.
- [Tutorial video](tutorial/PyMorph-Studio-Tutorial.mp4) shows the basic workflow in about two minutes. Short clips for newer features are in `tutorial/clips/`.
- [Tutorial Projects](tutorial/Tutorial-Projects.md) guides you through eight saved projects in `examples/tutorials/`.
- `examples/regional_sales.pymorph` is the demo project used in the tutorial.

## More

- `pymorph run PROJECT` runs a saved project from the command line. Use `pymorph run --help` for options.
- `pymorph schedule run` runs saved schedules without the app. `pymorph schedule status` shows the scheduler state and next runs.
- `pymorph test` runs the syntax checks and regression tests.
- [CHANGELOG.md](CHANGELOG.md) lists the changes in each version.
- `deploy/` has samples for running projects without the browser window, and `packaging/` has scripts for a portable app build. See the README in each folder.
