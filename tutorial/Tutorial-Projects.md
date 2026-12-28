# PyMorph Studio Tutorial Projects: How-To Guide

This guide is the hands-on companion to the main [PyMorph Studio Tutorial](PyMorph-Studio-Tutorial.md). It has two parts:

1. **Eight tutorial projects** in `examples/tutorials/`. Each project highlights a different set of features and has step-by-step instructions, expected results, exercises, and notes.
2. **A feature-by-feature how-to review.** Every step type and every workspace feature has a short "how to use it" note with a project or tutorial section where you can see it in action.

All eight projects are saved, tested, and ready to open. They use only local files, so they work offline. Project 07 also uses a small local test API server (`examples/tutorials/mock_api.py`).

## Install PyMorph Studio on Windows, macOS, and Linux

PyMorph Studio runs on Python 3.10 or newer. Complete the steps for your system once. The same steps are in the main [tutorial](PyMorph-Studio-Tutorial.md#install-pymorph-studio-on-windows-macos-and-linux).

**What you need:**

- The PyMorph Studio project folder on your computer. It is the folder that contains `app.py` and `pyproject.toml`. If you downloaded a `.zip` file, extract it first.
- Python 3.10 or newer.
- An internet connection for the first `pip install .`. It downloads these Python packages: `openpyxl`, `psycopg`, `pyarrow`, and `duckdb`.
- A terminal window in the project folder. Use PowerShell or Command Prompt on Windows, Terminal on macOS, or any terminal on Linux.

> [!NOTE]
> The start scripts and `python app.py` start the app from the project folder. The `pymorph` command works from any folder after `pip install .`, while the virtual environment is active.

### Windows

#### 1. Install Python

1. Download the Python 3.10 or newer installer from [python.org/downloads](https://www.python.org/downloads/) and run it.
2. On the first installer page, tick **Add python.exe to PATH**.
3. Click **Install Now** and finish the setup.
4. Close the installer. Open a new terminal window (PowerShell or Command Prompt) so it reads the new PATH.
5. Check Python:

```powershell
py --version
```

If `py` is not found, try `python --version`. The result must say Python 3.10 or newer.

#### 2. Open a terminal in the project folder

Open **PowerShell** from the Start menu and go to the project folder:

```powershell
cd "C:\path\to\pymorph-studio"
```

Replace the path with the real path to your project folder. Tip: in File Explorer, open the project folder, click the address bar, type `powershell`, and press Enter. Keep this terminal open for the remaining steps.

#### 3. Create and activate a virtual environment

A virtual environment is a private Python folder for this project. Its packages do not mix with other projects.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

- `py -m venv .venv` creates the folder `.venv` in the project folder. Run it only once.
- After activation, the prompt starts with `(.venv)`. Activate the environment again in each new terminal window.
- If PowerShell blocks the script with an execution policy error, run this once for your user, then activate again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

- Or use **Command Prompt** instead of PowerShell. Open Command Prompt in the project folder and run `.venv\Scripts\activate.bat`.

#### 4. Install PyMorph Studio

With `(.venv)` at the start of the prompt, run:

```powershell
python -m pip install .
```

The dot at the end is important. It installs PyMorph Studio from the current folder. `pip` installs the Python packages, the `pymorph` command, the browser files, the example project, and the tutorial projects.

#### 5. Use the `pymorph` command

```powershell
pymorph --version
pymorph
```

- `pymorph --version` prints `PyMorph Studio 0.6.0` (the version can be newer).
- `pymorph` starts the app. It prints `PyMorph Studio is running.` and `Open http://127.0.0.1:3000 in your browser.` and opens the default browser. If the browser does not open, open `http://127.0.0.1:3000` yourself.
- Press Ctrl+C in the terminal to stop the app.
- If `pymorph` is not found, the environment is not active. Activate it again, or run the command by its path: `.\.venv\Scripts\pymorph.exe`.

#### 6. Start with one click

Double-click `start-pymorph.bat` in the project folder. The script uses `.venv\Scripts\python.exe` when it exists, then `venv\Scripts\python.exe`, then Python on the PATH. It starts `app.py` and keeps the window open if there is an error. The script does not install packages. Do step 4 first.

To pass options from a terminal, run `.\start-pymorph.bat --port 3001 --no-browser` from the project folder.

### macOS

#### 1. Install Python

1. Install Python 3.10 or newer:
   - Download the macOS installer from [python.org/downloads](https://www.python.org/downloads/) and run it, or
   - If you use Homebrew, run `brew install python` in Terminal.
2. Open **Terminal** (Applications > Utilities > Terminal).
3. Check Python:

```bash
python3 --version
```

The result must say Python 3.10 or newer. If it shows an older version, install the python.org package or Homebrew Python, open a new Terminal window, and check again.

#### 2. Open a terminal in the project folder

In Terminal, type `cd`, a space, drag the project folder from Finder into the Terminal window, and press Enter. The prompt now shows the project folder. Keep this terminal open for the remaining steps.

#### 3. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

- `python3 -m venv .venv` creates the folder `.venv` in the project folder. Run it only once.
- After activation, the prompt starts with `(.venv)`. Run `source .venv/bin/activate` again in each new terminal window.

#### 4. Install PyMorph Studio

With `(.venv)` at the start of the prompt, run:

```bash
python -m pip install .
```

The dot at the end is important. `pip` installs the Python packages, the `pymorph` command, the browser files, the example project, and the tutorial projects.

#### 5. Use the `pymorph` command

```bash
pymorph --version
pymorph
```

- `pymorph --version` prints `PyMorph Studio 0.6.0` (the version can be newer).
- `pymorph` starts the app and opens your default browser on `http://127.0.0.1:3000`. If the browser does not open, open that address yourself.
- Press Ctrl+C in Terminal to stop the app.
- If `pymorph` is not found, activate the environment again, or run `./.venv/bin/pymorph`.

#### 6. Start with one click

Double-click `start-pymorph.command` in Finder. It runs `start-pymorph.sh` and starts `app.py`.

- If macOS says the file cannot be opened, hold Control and click the file, choose **Open**, then confirm **Open**.
- If Terminal reports `Permission denied`, make the scripts executable once:

```bash
chmod +x start-pymorph.command start-pymorph.sh
./start-pymorph.sh
```

The scripts use `.venv/bin/python` when it exists, then `venv/bin/python`, then `python3` or `python` on the PATH. They do not install packages. Do step 4 first.

To pass options, run `./start-pymorph.sh --port 3001 --no-browser` from a terminal in the project folder.

### Linux

#### 1. Install Python

Use the package manager for your distribution. These commands install Python 3, pip, and the virtual environment module:

Debian and Ubuntu:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
```

Fedora:

```bash
sudo dnf install python3 python3-pip
```

Arch Linux:

```bash
sudo pacman -S python python-pip
```

Check Python:

```bash
python3 --version
```

The result must say Python 3.10 or newer. If your distribution provides an older Python, install Python 3.10 or newer for your distribution first. Package names can differ on other distributions; install Python 3.10 or newer, pip, and the `venv` module.

#### 2. Open a terminal in the project folder

Open a terminal and go to the project folder:

```bash
cd /path/to/pymorph-studio
```

Replace the path with the real path to your project folder. Keep this terminal open for the remaining steps.

#### 3. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

- `python3 -m venv .venv` creates the folder `.venv` in the project folder. Run it only once. On Debian and Ubuntu, this step needs the `python3-venv` package from step 1.
- After activation, the prompt starts with `(.venv)`. Run `source .venv/bin/activate` again in each new terminal window.

#### 4. Install PyMorph Studio

With `(.venv)` at the start of the prompt, run:

```bash
python -m pip install .
```

The dot at the end is important. `pip` installs the Python packages, the `pymorph` command, the browser files, the example project, and the tutorial projects. If pip reports an `externally-managed-environment` error, you are not inside the virtual environment. Run `source .venv/bin/activate` and try again.

#### 5. Use the `pymorph` command

```bash
pymorph --version
pymorph
```

- `pymorph --version` prints `PyMorph Studio 0.6.0` (the version can be newer).
- `pymorph` starts the app on `http://127.0.0.1:3000` and opens the default browser when a desktop display is available. On a computer without a desktop, run `pymorph --no-browser` and open `http://127.0.0.1:3000` from a browser on the same machine.
- Press Ctrl+C in the terminal to stop the app.
- If `pymorph` is not found, activate the environment again, or run `./.venv/bin/pymorph`.

#### 6. Start with one click

In a terminal in the project folder, run:

```bash
chmod +x start-pymorph.sh    # once, if the script is not executable yet
./start-pymorph.sh
```

The script uses `.venv/bin/python` when it exists, then `venv/bin/python`, then `python3` or `python` on the PATH. It does not install packages. Do step 4 first. To pass options, run `./start-pymorph.sh --port 3001 --no-browser`.

### Check that it works

Run these checks in a terminal in the project folder with the virtual environment active (`(.venv)` at the start of the prompt).

1. Check the `pymorph` command:

   ```bash
   pymorph --version
   ```

   It prints `PyMorph Studio 0.6.0` (the version can be newer). If the command is not found, activate the virtual environment, or use `.\.venv\Scripts\pymorph.exe` on Windows or `./.venv/bin/pymorph` on macOS and Linux.

2. Check the environment:

   ```bash
   pymorph --check
   ```

   The output looks like this:

   ```text
   PyMorph Studio environment check
   [OK] Python: Python 3.12.4 (3.10 or newer)
   [OK] Packages: All required packages are installed (openpyxl, psycopg, pyarrow, duckdb).
   [OK] Write access: Write access works in ...
   [OK] Port: Port 3000 is free on 127.0.0.1
   All checks passed.
   ```

   `pymorph --check` checks Python 3.10 or newer, the four required packages, write access to the data folder, and that port 3000 is free. Use `pymorph --check --port 3001` to check a different port. It exits with code 0 only when every check passes.

3. Run the self-test:

   ```bash
   pymorph test
   ```

   The output starts with `PyMorph Studio self-test` and ends like this:

   ```text
   [1/3] Python syntax check ... OK
   [2/3] Browser script syntax check ... OK
   [3/3] Regression tests in ...
   Ran 567 tests in ...
   OK (skipped=23)
   Self-test passed. 567 tests ran.
   ```

   - `[2/3]` says `skipped (node is not installed)` when Node.js is not installed. That is fine; the other checks still run.
   - The live PostgreSQL tests are skipped unless you install the test extra with `python -m pip install -r requirements-dev.txt`.
   - The live MySQL and SQL Server checks in `tests/test_live_services.py` are skipped unless `PYMORPH_TEST_MYSQL_*` or `PYMORPH_TEST_SQLSERVER_*` variables are set. The live S3 and SFTP checks run when `boto3`, `paramiko`, and `moto` are installed.
   - The test count can change as tests are added, and the skipped count depends on which optional packages and browsers are installed. The important text is `Self-test passed.` and exit code `0`. On Windows, `echo %errorlevel%` shows the exit code in Command Prompt; `$LASTEXITCODE` shows it in PowerShell; on macOS and Linux use `echo $?`.

4. Start the app:

   ```bash
   pymorph
   ```

   The terminal prints:

   ```text
   PyMorph Studio is running.
   Open http://127.0.0.1:3000 in your browser.
   ...
   Press Ctrl+C to stop.
   ```

   The browser opens the **Regional Sales Report** example with 8 steps in the sidebar. If the browser does not open by itself, open `http://127.0.0.1:3000` in your browser. Press Ctrl+C in the terminal to stop the app.

5. Optional: run a tutorial project from the terminal with step progress. Keep the app open or stop it first.

   ```bash
   pymorph run examples/tutorials/01_sales_report.pymorph --progress
   ```

   The last line says `Done: 10 steps OK, 0 errors, 1 export.` and the run writes 4 rows to `examples/tutorials/exports/01_region_summary.csv`. `--progress` prints each step to standard error while the run works.

### Common install problems

| Problem | What to do |
| --- | --- |
| `python` or `py` is not found on Windows | Run the Python installer again and tick **Add python.exe to PATH**. Open a new terminal window. |
| `python3` is not found on macOS or Linux | Install Python 3.10 or newer as shown in step 1 for your system. On Debian and Ubuntu, install `python3`. |
| PowerShell cannot run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, or use Command Prompt with `.venv\Scripts\activate.bat`. |
| `python3 -m venv .venv` fails on Linux with a message about `ensurepip` | Install the `python3-venv` package, then run the command again. |
| `pymorph` is not found | The virtual environment is not active, or `pip install .` did not run in the project folder. Activate the environment and run `python -m pip install .` again. You can also run `.\.venv\Scripts\pymorph.exe` (Windows) or `./.venv/bin/pymorph` (macOS and Linux). |
| `pip install .` fails with "No such file or directory" or "not a Python project" | Run the command in the project folder that contains `pyproject.toml`. Use `cd` to go there first. |
| `pymorph` says the port is already in use | Another app uses port 3000. Run `pymorph --check` to confirm, then run `pymorph --port 3001` and open `http://127.0.0.1:3001`. Use `pymorph --check --port 3001` to check the new port. |
| The browser does not open | Open `http://127.0.0.1:3000` yourself. On Linux without a desktop, use `pymorph --no-browser`. |
| `start-pymorph` scripts close at once or do nothing | Run the install steps first, then start the script from a terminal to read the error. |

## Before you start

### Open a tutorial project

1. Click **Open** in the top bar (or press Ctrl+O).
2. Click the **Examples** shortcut.
3. Open the `tutorials` folder.
4. Select a `.pymorph` file, for example `01_sales_report.pymorph`, and click **Open project**.

The project opens with its steps and a live preview. The data files are in `examples/tutorials/data/` and are referenced with relative paths, so the projects work from any copy of the `examples` folder.

> [!NOTE]
> The `examples` files are read-only by design. To save changes, click **Save**. PyMorph opens **Save project as** so the original tutorial project stays clean. To start a project over, make a copy, or delete the files that a Run wrote (`exports/` and, for project 06, `.pymorph_state.json`).

### Preview and Run

- A **preview** recalculates every step for the screen. It never writes export files, database tables, API POST requests, or incremental state.
- **Run** (the blue button or Ctrl+Enter) runs the workflow again and writes files, database tables, API requests, and the incremental watermark. Each finished Run is added to the run **History**.

### Run a tutorial project from the terminal

Every project works with the command-line runner too. The base folder is the folder that holds the project file. These commands use `python app.py` from the source folder. After the install guide above, with the virtual environment active, you can use `pymorph run examples/tutorials/01_sales_report.pymorph` from any folder instead.

```bash
python app.py run examples/tutorials/01_sales_report.pymorph
python app.py run examples/tutorials/03_parameters_and_pivot.pymorph --param region=East --param min_units=2
python examples/tutorials/mock_api.py          # start this first for project 07
python app.py run examples/tutorials/07_api_load_send.pymorph
```

Add `--json` to print the whole run result as JSON, or `--no-history` to skip the history entry.

### The tutorial projects at a glance

| # | Project file | Main focus | Files written on Run |
| --- | --- | --- | --- |
| 01 | `01_sales_report.pymorph` | Connect, join, filter, derive, summarize, choose, rename, sort, export CSV | `exports/01_region_summary.csv` |
| 02 | `02_clean_and_check.pymorph` | Excel input, split, merge, rename, dates, dedupe, Top N per group, Check data | `exports/02_top_orders.csv` |
| 03 | `03_parameters_and_pivot.pymorph` | Project parameters, Run prompt, pivot, unpivot, check, parameter in export path | `exports/<region>_product_status.csv` |
| 04 | `04_batches_sql_parquet.pymorph` | Two CSV batches, append, dedupe, SQL query, Parquet lookup, CSV and Parquet exports, folder export | `exports/04_paid_by_region.csv`, `.parquet`, `exports/04_by_region/` |
| 05 | `05_files_formats_sqlite.pymorph` | XML, JSON, SQLite source, Excel/JSON/TSV exports, database table export | `exports/05_customers.xlsx`, `.json`, `.tsv`, `customer_report` table in `data/tutorial_output.sqlite` |
| 06 | `06_incremental_topn.pymorph` | Incremental load with watermark, dedupe keep last, Top N per group, check | `exports/06_new_orders_top.csv`, `.pymorph_state.json` |
| 07 | `07_api_load_send.pymorph` | API connection, GET load, filter, summarize, POST send, check, CSV export | `exports/07_api_summary.csv` and a POST to the local mock API |
| 08 | `08_text_dates_ranking.pymorph` | Dirty text cleanup, regex extract, date shift and difference, fill empty values, sort, rank per group, running total per group, check, CSV export, plugin step | `exports/08_orders_enriched.csv` |

### Feature coverage map

Every step type is used by at least one tutorial project:

| Step type | Where it is highlighted |
| --- | --- |
| Load a file | 01 (CSV), 02 (Excel), 04 (Parquet), 05 (XML, JSON) |
| Load from database | 05 (SQLite table) |
| Load from API | 07 (GET) |
| Filter rows | 01, 03, 07 |
| Choose columns | 01, 03, 04, 05 |
| Rename columns | 02, 05 |
| Add or edit a column | 01, 02, 03, 04, 05, 06, 07, 08 |
| SQL query | 04 |
| Sort rows | 01, 03, 04, 06, 07, 08 |
| Summarize rows | 01, 07 |
| Pivot columns | 03 |
| Unpivot columns | 03 |
| Split column | 02 |
| Merge columns | 02 |
| Format dates | 02 |
| Top N rows | 02, 06 |
| Check data | 02, 03, 04, 05, 06, 07, 08 |
| Join two tables | 01, 04, 05 |
| Append rows | 04 |
| Remove duplicate rows | 02, 04, 06 |
| Export a file | 01, 02, 03, 04, 05, 06, 07, 08 |
| Export to database | 05 (Replace table) |
| Send to API | 07 (POST) |
| Clean text | 08 |
| Extract with regex | 08 |
| Date math | 08 |
| Fill empty values | 08 |
| Rank rows | 08 |
| Running total | 08 |
| Plugin step | 08 (step 14 adds a priority column with `plugins/add_priority.py`) |

Project parameters, run history, daily and weekly schedules and alerts, incremental loads, `.env` secrets, the Secrets key store, project bundles, the command line, copy/paste/drag, undo/redo, the preview caps, autosave drafts, backups, Backup Compare, preview diff, expression help, workflow groups and notes, canvas zoom and multi-select, Help and What's new, and the self-test are covered in the project exercises and in the [feature-by-feature how-to review](#feature-by-feature-how-to-review).

### Automated checks for tutorial projects

The regression suite (`pymorph test` or `python app.py test`) includes `tests/test_tutorial_projects.py`. It loads every tutorial project, previews it on a temporary copy, runs it, and checks the exported files and key rows. It also checks that all 30 step types appear in the tutorial projects. The suite also includes browser checks with Playwright (`tests/test_browser_ui.py` and `tests/test_browser_followups.py`; skipped when Playwright is not installed) and performance checks with large files (`tests/test_performance.py`). Shared test helpers live in `tests/support.py`. If you change the engine or the projects on purpose, update the generator in `tutorial_build/build_tutorial_projects.py` and run it again:

```bash
python tutorial_build/build_tutorial_projects.py
```

---

## Project 01 - Sales Report Basics

**File:** `examples/tutorials/01_sales_report.pymorph`
**Data:** `data/orders.csv` (40 rows), `data/regions.csv` (4 rows)

**Goal:** turn two raw CSV files into a clean regional revenue report.

**What you will learn:** Load a file, Join two tables, Filter rows, Add or edit a column, Summarize rows, Choose columns, Rename columns, Sort rows, Export a file.

### Step-by-step review

Select each step in the sidebar and compare the settings and the preview.

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load regions.csv | Data file `data/regions.csv`; format Detect from file name | 4 rows x 3 columns: `region`, `manager`, `target` |
| 2 | Load orders.csv | Data file `data/orders.csv` | 40 rows x 7 columns |
| 3 | Join orders with regions | Join with `Load regions.csv`; Left join; previous `region` = `region`; suffix `_regions` | 40 rows x 9 columns; adds `manager` and `target` |
| 4 | Keep paid orders | `status` equals `Paid`; Match All conditions; case-sensitive off | 24 rows x 9 columns |
| 5 | Calculate revenue | Column name `revenue`; type Number; expression `round([units] * [unit_price], 2)` | 24 rows x 10 columns; new `revenue` at the end |
| 6 | Summarize by region | Group by `region`, `manager`; Sum `revenue` to `revenue`; Sum `units` to `units_sold`; Count `order_id` to `orders` | 4 rows x 5 columns |
| 7 | Choose report columns | `region`, `manager`, `orders`, `units_sold`, `revenue` (in that order) | 4 rows x 5 columns in the new order |
| 8 | Rename manager column | `manager` becomes `manager_name` | 4 rows x 5 columns |
| 9 | Sort by revenue | `revenue`, Descending (Z to A, 9 to 0) | West first, then East, South, North |
| 10 | Export 01_region_summary.csv | Path `exports/01_region_summary.csv`; CSV; comma; Write this file when I press Run checked | The export step shows a warning: the file will be written on Run |

### Expected result

| region | manager_name | orders | units_sold | revenue |
| --- | --- | ---: | ---: | ---: |
| West | Mei Tanaka | 6 | 14 | 2951 |
| East | Priya Nair | 6 | 14 | 2876 |
| South | Diego Alvarez | 6 | 13 | 1742 |
| North | Amara Okafor | 6 | 9 | 1565 |

### Press Run

Click **Run**. The toast says `Run complete - wrote 4 rows to exports/01_region_summary.csv`. The file contains UTF-8 text with a byte order mark:

```csv
region,manager_name,orders,units_sold,revenue
West,Mei Tanaka,6,14,2951
East,Priya Nair,6,14,2876
South,Diego Alvarez,6,13,1742
North,Amara Okafor,6,9,1565
```

Open **History** in the top bar to see the new entry with the Run button trigger, the step count, the duration, and the exported file.

### Try this

- Change **Keep paid orders** to `Refunded` and watch the summary update. Then press Ctrl+Z to undo it.
- Select **Choose report columns** and remove `orders` from the list. Select it again and add it back.
- Drag **Rename manager column** above **Choose report columns** in the sidebar or in the workflow diagram. Both orders work; Undo puts it back.
- Click **Column summary** under the preview to see types, empty counts, distinct counts, minimums, and maximums for all rows.
- Select a step and click the clipboard icon in the step header, then select another step and click **Paste** in the sidebar. Remove the copy with the trash icon; Undo removes it for you if you act right away.

**Main tutorial sections:** 2 to 8, 24, 34.

---

## Project 02 - Clean, Shape, and Check

**File:** `examples/tutorials/02_clean_and_check.pymorph`
**Data:** `data/messy_orders.xlsx` (30 rows: 28 unique orders plus 2 repeated rows at the end)

The Excel workbook stores each product as one packed label, for example `Atlas|Desk|Lamp`, and uses ISO dates. You will split the label, join two parts for the product name, rename the parts, format the dates, remove the repeated orders, keep the top two orders per region, and protect the export with a Check data step.

**What you will learn:** Load an Excel file, Split column, Merge columns, Rename columns, Format dates, Add or edit a column, Remove duplicate rows, Top N rows, Check data, Export a file.

### Step-by-step review

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load messy_orders.xlsx | Data file `data/messy_orders.xlsx`; format Excel workbook; Excel sheet `Orders` | 30 rows x 7 columns |
| 2 | Split product label | Column `product`; delimiter `|`; Remove spaces around each part on; Keep the original column off | 30 rows x 9 columns; `product_1` (`Atlas`), `product_2` (`Desk`), `product_3` (`Lamp`) replace `product` |
| 3 | Merge product name | Tick `product_2` and `product_3`; separator is one space; Merged column name `product_name`; Keep the original columns off | 30 rows x 8 columns; `product_name` is `Desk Lamp` |
| 4 | Rename category and product | `product_1` becomes `category`; `product_name` becomes `product` | 30 rows x 8 columns: `order_id`, `order_date`, `region`, `category`, `product`, `status`, `units`, `unit_price` |
| 5 | Format order_date | Date column `order_date`; Input format blank (detect); Output format `dd/MM/yyyy`; Write result to blank | Dates become `05/02/2026` style |
| 6 | Calculate revenue | Column `revenue`; Number; `round([units] * [unit_price], 2)` | 30 rows x 9 columns |
| 7 | Remove duplicate orders | Keep Last occurrence; Compare these columns: `order_id` only | 28 rows x 9 columns; ORD-2005 and ORD-2018 appear once |
| 8 | Top 2 orders per region | Rows to keep `2`; Rank by `revenue`; Top - highest values first; Groups: `region` | 8 rows x 9 columns; 2 orders for each of the 4 regions, in their original table order |
| 9 | Check top orders | Five rules: row count at least 8; no empty values in `order_id`; unique `order_id`; allowed values in `region`: `North, South, East, West`; allowed values in `status`: `Paid, Refunded, Pending, Cancelled` | 8 rows x 9 columns, status OK. A green check badge shows all rules pass |
| 10 | Export 02_top_orders.csv | Path `exports/02_top_orders.csv`; CSV; comma | File written on Run |

### Expected result

| order_id | order_date | region | category | product | status | units | unit_price | revenue |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| ORD-2003 | 03/03/2026 | North | Drift | Office Chair | Cancelled | 4 | 219.5 | 878 |
| ORD-2008 | 08/02/2026 | South | Cedar | Standing Desk | Refunded | 2 | 389 | 778 |
| ORD-2009 | 09/03/2026 | South | Drift | Office Chair | Paid | 4 | 219.5 | 878 |
| ORD-2015 | 15/03/2026 | East | Drift | Office Chair | Cancelled | 3 | 219.5 | 658.5 |
| ORD-2017 | 17/02/2026 | East | Nook | Storage Cabinet | Paid | 3 | 156 | 468 |
| ORD-2026 | 26/02/2026 | West | Cedar | Standing Desk | Pending | 3 | 389 | 1167 |
| ORD-2027 | 27/03/2026 | West | Drift | Office Chair | Cancelled | 4 | 219.5 | 878 |
| ORD-2005 | 05/02/2026 | North | Nook | Storage Cabinet | Paid | 3 | 156 | 468 |

The order within each region is the original row order from the workbook, not the revenue order.

### Press Run

Click **Run**. It writes 8 rows to `exports/02_top_orders.csv` and adds a History entry.

### Try this

- Select **Check top orders**, click **Add a check rule**, and add a **Row count** rule with **is exactly** `999`. The preview shows `Check failed: ...` in the step and the export is skipped. Change the rule back or remove it.
- Change the allowed values of `region` to `North, South`. The check fails and names the rows that use other values. Change it back to `North, South, East, West`.
- Select **Top 2 orders per region** and set Rows to keep to `3`. The check still passes (row count is at least 8), and you see 12 rows. Set it back to `2`.
- Select **Split product label** and tick **Keep the original column**. You now see `product` next to the new part columns.
- Select **Remove duplicate orders** and change Keep to **First occurrence**. The repeated rows at the end are dropped instead of the originals. The result is the same for this data; the difference matters when the repeated rows have new values.
- Insert a **Sort rows** step after **Check top orders** and sort by `revenue` descending to see the ranked view. Remove the step to return to the rows in their original order.

**Main tutorial sections:** 15 (JSON/XML/Excel rules), 28 (Check data), 31 (Split and Merge), 32 (Dates and Top N).

---

## Project 03 - Parameters and Pivot

**File:** `examples/tutorials/03_parameters_and_pivot.pymorph`
**Data:** `data/orders.csv` (40 rows)

The project defines two **project parameters**:

| Name | Default | Description |
| --- | --- | --- |
| `region` | `West` | Region to report: North, South, East, or West |
| `min_units` | `1` | Keep orders with at least this many units |

The filter uses `${region}` and `${min_units}`, and the export file name uses `${region}` too. **Run** opens a **Run workflow** prompt with these two values. Preview uses the defaults.

**What you will learn:** Project parameters, the Run prompt, Filter rows, Add a column, Pivot columns, Unpivot columns, Choose columns, Sort rows, Check data, a parameter in an export path.

### Step-by-step review

| # | Step | Settings to check | Preview with defaults (West, 1) |
| --- | --- | --- | --- |
| 1 | Load orders.csv | `data/orders.csv` | 40 rows x 7 columns |
| 2 | Filter by parameters | Condition 1: `region` equals `${region}`; condition 2: `units` is greater than or equal to `${min_units}` | 10 rows x 7 columns (all West orders) |
| 3 | Calculate revenue | `revenue` = `round([units] * [unit_price], 2)`, Number | 10 rows x 8 columns |
| 4 | Pivot status into columns | Keep `product` as rows; column where values become new columns: `status`; column with the values to fill: `revenue`; summarize repeats with Sum | 6 rows x 5 columns: `product`, `Paid`, `Cancelled`, `Refunded`, `Pending` |
| 5 | Unpivot status columns | Keep `product`; Columns to unpivot: `Paid`, `Pending`, `Cancelled`, `Refunded`; names `status` and `revenue` | 24 rows x 3 columns: `product`, `status`, `revenue` (including empty cells) |
| 6 | Drop empty combinations | `revenue` is not empty | 9 rows x 3 columns |
| 7 | Choose output columns | `product`, `status`, `revenue` | 9 rows x 3 columns |
| 8 | Sort by revenue | `revenue` descending; then `product` ascending; then `status` ascending | 9 rows x 3 columns |
| 9 | Check product status rows | Row count at least 1; no empty `product`; no empty `revenue`; unique `product` + `status`; allowed `status`: `Paid, Pending, Cancelled, Refunded` | 9 rows x 3 columns, OK |
| 10 | Export ${region}_product_status.csv | Path `exports/${region}_product_status.csv`; CSV; comma | Written on Run |

### Expected result (default parameters)

| product | status | revenue |
| --- | --- | ---: |
| Cedar Standing Desk | Paid | 1945 |
| Cedar Standing Desk | Cancelled | 778 |
| Drift Office Chair | Paid | 439 |
| Lumen Monitor Arm | Refunded | 296 |
| Orbit Keyboard | Paid | 267 |
| Nook Storage Cabinet | Paid | 156 |
| Lumen Monitor Arm | Pending | 148 |
| Atlas Desk Lamp | Paid | 144 |
| Atlas Desk Lamp | Pending | 96 |

### Press Run with your own values

1. Click **Run**. The **Run workflow** window asks for `region` and `min_units`, pre-filled with `West` and `1`.
2. Keep `West` and `1`, or enter `East` and `2`, then press Enter or click **Run**.
3. With `East` and `2`, the filter keeps 7 rows, the unpivot step starts from 16 tidy rows, the empty filter leaves 6 rows, and the export writes `exports/East_product_status.csv` with 6 rows. The first rows are `Cedar Standing Desk / Paid / 1945` and `Nook Storage Cabinet / Pending / 780`.
4. Open **History**. The entry shows the parameter values used for that run as chips.

From the terminal:

```bash
python app.py run examples/tutorials/03_parameters_and_pivot.pymorph --param region=East --param min_units=2
python app.py run examples/tutorials/03_parameters_and_pivot.pymorph --param nope=1   # stops with Unknown parameter 'nope'
```

> [!NOTE]
> Keep `min_units` at `1` or `2` when you follow the pivot and unpivot steps. With `3` or more, a status can lose all its rows (for example `Cancelled` in West has only 2-unit and smaller orders), so the pivot output no longer has that column. The Unpivot step then shows an error that names the missing column. Lower `min_units` again, or edit the Unpivot step to list the columns that exist.

**Main tutorial sections:** 27 (Project parameters), 22 (Pivot and unpivot).

---

## Project 04 - Batches, SQL, and Parquet

**File:** `examples/tutorials/04_batches_sql_parquet.pymorph`
**Data:** `data/regions.parquet` (4 regions), `data/orders_batch1.csv` (older, 12 rows), `data/orders_batch2.csv` (newer, 12 rows)

The newer batch repeats orders B-2009 to B-2012 with new values and adds new orders. The older batch holds the remaining orders. The workflow appends the batches, keeps the newest copy of each order, calculates revenue, summarizes paid orders with a SQL query, joins regional managers from Parquet, and writes three export shapes.

**What you will learn:** Parquet file source, Append rows, Remove duplicate rows, SQL query, Join, Choose columns, Sort, Check data, CSV export, Parquet export, and a Parquet folder export.

### Step-by-step review

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load regions.parquet | Data file `data/regions.parquet`; format Parquet file | 4 rows x 3 columns: `region`, `manager`, `target` |
| 2 | Load older batch.csv | `data/orders_batch1.csv` | 12 rows x 7 columns |
| 3 | Load newer batch.csv | `data/orders_batch2.csv` | 12 rows x 7 columns |
| 4 | Append older batch | Append rows from `Load older batch.csv`; Line up columns: Match columns by name. The previous step is the newer batch, so newer rows come first | 24 rows x 7 columns |
| 5 | Keep newest copy of each order | Keep First occurrence; Compare these columns: `order_id` | 20 rows x 7 columns; B-2009 to B-2012 keep the newer values |
| 6 | Calculate revenue | `revenue` = `round([units] * [unit_price], 2)`, Number | 20 rows x 8 columns |
| 7 | Summarize paid orders with SQL | Query shown below | 4 rows x 4 columns: `region`, `orders`, `units_sold`, `revenue` |
| 8 | Join region managers | Join with `Load regions.parquet`; Left join; previous `region` = `region`; suffix `_regions` | 4 rows x 6 columns; adds `manager` and `target` |
| 9 | Choose report columns | `region`, `manager`, `orders`, `units_sold`, `revenue` | 4 rows x 5 columns |
| 10 | Sort by revenue and region | `revenue` descending; `region` ascending | South, East, North, West |
| 11 | Check region summary | Row count is exactly 4; no empty `manager`; unique `region`; allowed `region`: `North, South, East, West` | 4 rows x 5 columns, OK |
| 12 | Export 04_paid_by_region.csv | CSV; comma | Written on Run |
| 13 | Export 04_paid_by_region.parquet | Path `exports/04_paid_by_region.parquet`; format Parquet file; no split column | Written on Run |
| 14 | Export Parquet folder by region | Path `exports/04_by_region`; format Parquet file; Split into folders by column: `region` | A folder is written on Run |

SQL query in step 7:

```sql
SELECT region,
       count(*) AS orders,
       sum(units) AS units_sold,
       sum(revenue) AS revenue
FROM input
WHERE status = 'Paid'
GROUP BY region
ORDER BY revenue DESC, region ASC
```

The previous step is the table `input`. The SQL step uses the in-memory DuckDB engine, so it needs the `duckdb` package from `requirements.txt`. Parquet needs `pyarrow`.

### Expected result

| region | manager | orders | units_sold | revenue |
| --- | --- | ---: | ---: | ---: |
| South | Diego Alvarez | 4 | 10 | 1355.5 |
| East | Priya Nair | 3 | 6 | 672 |
| North | Amara Okafor | 3 | 4 | 559 |
| West | Mei Tanaka | 3 | 4 | 559 |

North comes before West because the sort breaks the revenue tie with `region` ascending.

### Press Run

Press **Run**. It writes:

- `exports/04_paid_by_region.csv` with 4 data rows;
- `exports/04_paid_by_region.parquet` with 4 rows;
- `exports/04_by_region/` with one folder per region value: `region=South/part-0001.parquet`, `region=East/part-0001.parquet`, `region=North/part-0001.parquet`, and `region=West/part-0001.parquet`. The split column is stored in the folder name and is not repeated inside the part files.

To load the folder back, add a **Load a file** step, type `exports/04_by_region` as the Data file, choose **Parquet file (.parquet)**, or click **Choose a Parquet folder**. The `region` column comes back from the folder names.

### Try this

- Select **Append older batch** and check what changes if you swap the two source batches. The "keep first" rule then keeps the older copy. Make the step match the batch order, or use Keep First with newer rows first as in the saved project.
- In the SQL step, remove `WHERE status = 'Paid'`. Revenue and order counts rise for every region. Add it back.
- Add a rule to **Check region summary**, for example Row count is at most `2`. The check fails with `Check failed: ...` and the three export steps are skipped.
- Select **Export Parquet folder by region** and clear the split column. Restore `region` to see the warning that a folder will be written instead of one file.

**Main tutorial sections:** 17 (Parquet), 19 (SQL query), 21 (Parquet folders), 14 (exports).

---

## Project 05 - Files, Formats, and SQLite

**File:** `examples/tutorials/05_files_formats_sqlite.pymorph`
**Data:** `data/regions.xml`, `data/customers.json`, `data/tutorial.sqlite`, `data/tutorial_output.sqlite`

The project has two saved SQLite connections:

| Connection name | File | Use |
| --- | --- | --- |
| Tutorial SQLite (read) | `data/tutorial.sqlite` | Load the `credit_limits` table (read-only) |
| Tutorial SQLite (write) | `data/tutorial_output.sqlite` | Replace the `customer_report` table on Run |

The output database starts with one old sample row. Preview never changes it. Run replaces the table.

**What you will learn:** XML and JSON file sources, Load from database (SQLite), two Joins, Add a column, Rename, Choose columns, Check data, Excel/JSON/TSV exports, and Export to database (Replace table).

### Step-by-step review

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load regions.xml | Format XML rows; Row element path `regions/region`; leave Flatten off | 4 rows x 3 columns: `code`, `manager`, `target` |
| 2 | Load credit limits (SQLite) | Connection `Tutorial SQLite (read)`; Pick a table or view; `credit_limits` | 6 rows x 3 columns: `customer_id`, `credit_limit`, `tier` |
| 3 | Load customers.json | Format JSON records; Records path `customers`; Flatten nested objects on | 6 rows x 4 columns: `customer_id`, `name`, `region.code`, `contact` |
| 4 | Join customer region manager | Join with `Load regions.xml`; Left join; previous `region.code` = `code`; suffix `_regions` | 6 rows x 7 columns; adds `code`, `manager`, `target` |
| 5 | Join credit limits | Join with `Load credit limits (SQLite)`; Left join; `customer_id` = `customer_id`; suffix `_limits` | 6 rows x 9 columns; adds `credit_limit` and `tier` |
| 6 | Credit limit in thousands | New column `credit_limit_k`; Number; `round([credit_limit] / 1000, 1)` | 6 rows x 10 columns |
| 7 | Rename region column | `region.code` becomes `region` | 6 rows x 10 columns |
| 8 | Choose report columns | `customer_id`, `name`, `region`, `manager`, `tier`, `credit_limit`, `credit_limit_k` | 6 rows x 7 columns |
| 9 | Check customer report | Row count is exactly 6; no empty `name`; no empty `manager`; unique `customer_id`; allowed `region`: `North, South, East, West`; allowed `tier`: `Gold, Standard` | 6 rows x 7 columns, OK |
| 10 | Export 05_customers.xlsx | Format Excel workbook (.xlsx) | Written on Run |
| 11 | Export 05_customers.json | Format JSON records | Written on Run |
| 12 | Export 05_customers.tsv | Format TSV; delimiter tab | Written on Run |
| 13 | Save customer_report table | Connection `Tutorial SQLite (write)`; How to write: Replace table; Table name `customer_report` | Warning: Preview does not change the database. Press Run to replace table `customer_report` |

### Expected result

| customer_id | name | region | manager | tier | credit_limit | credit_limit_k |
| --- | --- | --- | --- | --- | ---: | ---: |
| C-01 | Northwind Retail | North | Amara Okafor | Gold | 50000 | 50 |
| C-02 | Summit Supply | North | Amara Okafor | Standard | 20000 | 20 |
| C-03 | Harbor Goods | South | Diego Alvarez | Standard | 35000 | 35 |
| C-04 | Pine & Co | East | Priya Nair | Gold | 60000 | 60 |
| C-05 | Metro Mart | East | Priya Nair | Gold | 45000 | 45 |
| C-06 | Canyon Traders | West | Mei Tanaka | Standard | 25000 | 25 |

The XML `target` values arrive as text (`42000`). They are not part of the report.

### Press Run

Press **Run**. It writes `exports/05_customers.xlsx`, `exports/05_customers.json`, and `exports/05_customers.tsv`, and replaces the `customer_report` table in `examples/tutorials/data/tutorial_output.sqlite` with these 6 rows. The old sample row is gone.

To check the table, open `data/tutorial_output.sqlite` in a SQLite viewer, or connect to it from a new PyMorph project with **Connections**, **SQLite database**, and add a **Load from database** step for `customer_report`. Running the project again simply replaces the table again with the same 6 rows.

> [!NOTE]
> Preview reads `data/tutorial.sqlite` and shows the rows, but it never writes to `data/tutorial_output.sqlite`. Only **Run** replaces the table. If you use your own copy of the tutorial folder, Run changes only that copy.

### Try this

- Select **Save customer_report table** and switch **How to write** to **Append rows**. Turn on **Skip rows whose keys already exist** and tick `customer_id` in Key columns. The preview warning now says it will add rows and skip rows whose keys already exist. After a Run that created the table, switch to Append rows with the key option and press Run again: 0 rows are added because all 6 keys exist.
- Edit `data/customers.json` in a copy of the project and add a seventh customer. If you remove the key-skip option and use Append rows, Run adds the new row to the table.
- Select **Load customers.json** and turn **Flatten nested objects into dotted columns** off. The region becomes a JSON text value instead of a `region.code` column, and the Join step reports an error that names the missing column. Turn flatten back on.
- Add a **Load a file** step for `exports/05_customers.xlsx` to see the Excel file that Run wrote.

**Main tutorial sections:** 13 (database load), 14 (database export), 15 (JSON and XML), 23 (skip existing rows), 26 (`.env` secrets).

---

## Project 06 - Incremental Load and Top N

**File:** `examples/tutorials/06_incremental_topn.pymorph`
**Data:** `data/order_updates.csv` (17 update rows for 11 orders, `updated_at` from 2026-03-01 to 2026-03-15)

The source step has an **incremental load**:

- **Watermark column:** `updated_at`
- **First value:** `2026-03-05`

Rows with `updated_at` after `2026-03-05` pass through. Rows on or before that date are skipped. ORD-3009 arrives twice after the cutoff (U-10 and U-17), so the dedupe step keeps the last update.

**What you will learn:** Incremental load with a saved watermark, Remove duplicate rows (Keep last), Add a column, Top N rows per group, Check data, Sort, Export, and the state file.

### Step-by-step review

| # | Step | Settings to check | Preview (no saved state yet) |
| --- | --- | --- | --- |
| 1 | Load order updates.csv | Incremental load: Watermark column `updated_at`; First value `2026-03-05`. The badge shows On | 9 of 17 rows. Warning: `Incremental load kept 9 of 17 rows newer than 2026-03-05 in column 'updated_at'.` |
| 2 | Keep last update per order | Keep Last occurrence; Compare `order_id` | 8 rows x 8 columns; ORD-3009 keeps row U-17 (2026-03-15) |
| 3 | Calculate revenue | `revenue` = `round([units] * [unit_price], 2)`, Number | 8 rows x 9 columns |
| 4 | Top order per region | Rows to keep `1`; Rank by `revenue`; Top - highest values first; Groups: `region` | 4 rows x 9 columns |
| 5 | Check new orders | Row count at least 1; no empty `order_id`; no empty `revenue`; unique `order_id`; allowed `region`: `North, South, East, West`; allowed `status`: `Paid, Refunded, Pending, Cancelled` | 4 rows x 9 columns, OK |
| 6 | Sort by revenue | `revenue` descending | 4 rows |
| 7 | Export 06_new_orders_top.csv | Path `exports/06_new_orders_top.csv`; CSV; comma | Written on Run |

### Expected result (first preview)

| update_id | updated_at | order_id | region | product | status | units | unit_price | revenue |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| U-17 | 2026-03-15 | ORD-3009 | North | Cedar Standing Desk | Paid | 4 | 389 | 1556 |
| U-16 | 2026-03-13 | ORD-3014 | West | Drift Office Chair | Paid | 2 | 219.5 | 439 |
| U-14 | 2026-03-12 | ORD-3005 | East | Lumen Monitor Arm | Paid | 5 | 74 | 370 |
| U-12 | 2026-03-11 | ORD-3011 | South | Orbit Keyboard | Paid | 4 | 89 | 356 |

### Preview, Run, and the saved watermark

1. Look at the preview. The source shows the warning `Incremental load kept 9 of 17 rows newer than 2026-03-05...`. Preview uses the first value but never saves it. No `.pymorph_state.json` file exists in `examples/tutorials/` yet.
2. Press **Run**. It writes 4 rows to `exports/06_new_orders_top.csv` and, because every step succeeded and the export ran, saves the newest value `2026-03-15` for this project and this source step to `examples/tutorials/.pymorph_state.json`.
3. Look at the preview again. It now shows `Incremental load kept 0 of 17 rows newer than 2026-03-15 in column 'updated_at'.` The Top N step has 0 rows, and **Check new orders** fails because the row count is 0 (it requires at least 1). The export is skipped. This is expected: no new rows arrived since the last Run. The failed check is a useful alarm for an incremental feed that returns nothing unexpectedly.
4. To repeat the lesson, delete `examples/tutorials/.pymorph_state.json` (or work in a copy and delete the file there). The next preview loads 9 rows again. You can also add a row at the end of the CSV with an `updated_at` value after `2026-03-15`; the next Run loads only that new row.

### Try this

- Select **Load order updates.csv** and change **First value** to `2026-03-01`. All 17 rows pass the source, and you can see how the dedupe and Top N steps behave on the full feed. Change it back to `2026-03-05`.
- Select **Keep last update per order** and choose **First occurrence** instead. ORD-3009 keeps U-10 (revenue 778) instead of U-17 (1556), so the North winner changes. Change it back to Last occurrence.
- Set **Rows to keep** in **Top order per region** to `2`. The check still passes because it only requires at least 1 row, and you see more rows.
- Change the Check rule **Row count** from at least `1` to exactly `4`. With the default state, the first preview and Run pass. After a Run, the empty preview fails the check with `Check failed: ...`.
- Run the project from the terminal with `--no-history` to skip the history entry: `python app.py run examples/tutorials/06_incremental_topn.pymorph --no-history`.

> [!NOTE]
> The saved watermark is stored per project file path and step id. If you copy the project to a new folder, it starts from the First value again. Changing the watermark column makes PyMorph ignore the saved value for the old column. Preview reads the saved value but never changes it; only a fully successful Run commits a new value. If any step fails, the state file keeps its old value.

**Main tutorial sections:** 30 (Incremental loads), 29 (Run history and schedule), 32 (Top N rows).

---

## Project 07 - API Load and Send

**File:** `examples/tutorials/07_api_load_send.pymorph`
**Local test API:** `examples/tutorials/mock_api.py`
**Address:** `http://127.0.0.1:8765`
**Bearer token:** `demo-token`

This project calls a small local web API. The API reads sample orders and accepts a summary it receives. The script uses only the Python standard library.

**What you will learn:** Save and test an API connection, Load from API (GET), Filter rows, Add a column, Summarize rows, Sort, Check data, Send to API (POST), Export a file, preview safety, and secrets with `.env`.

### Start the local API first

Run this in a terminal and leave the window open:

```bash
python examples/tutorials/mock_api.py
```

It prints `Tutorial API is running at http://127.0.0.1:8765 (token: demo-token). Press Ctrl+C to stop.` Press Ctrl+C in that terminal when you are finished with the project.

Open the project (`examples/tutorials/07_api_load_send.pymorph`). The preview runs the GET step, so the local API must be running before you open the project. If it is not running, step 1 shows `Could not reach the API at http://127.0.0.1:8765/orders: ...`.

In PyMorph Studio, click **APIs** in the top bar to see the saved connection:

- **Connection name:** Tutorial local API
- **Base URL:** `http://127.0.0.1:8765`
- **Authentication:** Bearer token, token `demo-token`
- **Timeout:** 10 seconds, **Verify TLS certificates** on (the mock server uses plain HTTP on localhost)

Click **Test connection** to check it. A green message shows the status and content type.

### Step-by-step review

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load orders from API | Connection `Tutorial local API`; Method GET; path `/orders`; Response format JSON; Records path `orders`; Flatten nested JSON on | 12 rows x 7 columns: `order_id`, `order_date`, `region`, `product`, `status`, `units`, `unit_price` |
| 2 | Keep paid orders | `status` equals `Paid` | 8 rows x 7 columns |
| 3 | Calculate revenue | `revenue` = `round([units] * [unit_price], 2)`, Number | 8 rows x 8 columns |
| 4 | Summarize by region | Group by `region`; Sum `revenue` to `revenue`; Count `order_id` to `orders` | 4 rows x 3 columns: `region`, `revenue`, `orders` |
| 5 | Sort by revenue | `revenue` descending | 4 rows |
| 6 | Check API summary | Row count at least 1; no empty `region`; unique `region`; no empty `revenue` | 4 rows, OK |
| 7 | Send summary to API | Connection `Tutorial local API`; Method POST; path `/received`; Wrap rows in a JSON field: `rows` | Warning: `Preview does not send the table. Press Run to send 4 rows to http://127.0.0.1:8765/received.` |
| 8 | Export 07_api_summary.csv | Path `exports/07_api_summary.csv`; CSV | File written on Run |

### Expected result

| region | revenue | orders |
| --- | ---: | ---: |
| West | 828 | 2 |
| East | 500 | 2 |
| North | 485 | 2 |
| South | 460 | 2 |

### Preview versus Run

- **Preview** runs the GET request and shows the rows. It does **not** send the POST from **Send summary to API**; that step shows a warning and passes the rows through.
- **Run** runs the GET request, then sends the summary with POST to `http://127.0.0.1:8765/received` as `{"rows": [...]}` using `Authorization: Bearer demo-token`. The step banner shows `Sent 4 rows to http://127.0.0.1:8765/received.` The Run also writes `exports/07_api_summary.csv`.

To see what the mock API received, open a browser or a command-line tool at `http://127.0.0.1:8765/received` with the header `Authorization: Bearer demo-token`, or add a temporary **Load from API** step with GET `/received`. The mock server keeps received batches in memory until you stop it. It does not print request logs, so the Received route is the way to inspect them.

Without the local API running, preview shows an error on the first step; start `mock_api.py` and refresh the preview (select the step again or change a setting).

### Try this

- Change **Wrap rows in a JSON field** on **Send summary to API** to blank. Press Run. The mock API now receives a JSON list of row objects instead of `{"rows": [...]}`.
- In **APIs**, change the token to `wrong-token`. The preview of **Load orders from API** now fails with `API request failed: HTTP 401 ...`, because `/orders` needs the bearer token. Change the token back to `demo-token`.
- Send only the first rows: add a **Top N rows** step before **Send summary to API** (top 2 by revenue) and press Run. The API receives 2 rows.
- Select **Send summary to API** and check the preview: it shows the 4 rows and the warning that preview does not send the table. No POST request leaves PyMorph until you press **Run**.

### Secrets in a `.env` file

The project stores `demo-token` as plain text so it works out of the box. For a real service, keep the token out of the `.pymorph` file:

1. In a copy of the project folder, create a file named `.env` next to the `.pymorph` file, or click **Secrets** in the top bar and edit the **Project .env file** box:
   ```text
   TUTORIAL_API_TOKEN=demo-token
   ```
2. Click **APIs**, edit **Tutorial local API**, and replace the token with `${TUTORIAL_API_TOKEN}`.
3. Click **Test connection** or preview the project. PyMorph reads the value from `.env` at the moment of the request and reports an error that names the variable if it is missing.

`.env` files are ignored by git. A variable set in the environment that starts PyMorph Studio wins over `.env`; next comes `.env` in the project folder, then `.env` in the app folder. You can use `${NAME}` in tokens, passwords, API key headers, extra headers, query parameters, and API step bodies.

From the terminal, with `mock_api.py` running:

```bash
python app.py run examples/tutorials/07_api_load_send.pymorph
```

**Main tutorial sections:** 16 (Load from a web API), 25 (Send to API), 26 (secrets in `.env`).

---

## Project 08 - Text, Dates, Fill, Rank, and Running Totals

**File:** `examples/tutorials/08_text_dates_ranking.pymorph`
**Data:** `data/dirty_orders.csv` (12 order rows with untidy text and empty cells) and `plugins/add_priority.py` (a small plugin)

This project cleans a messy order file and adds useful order facts: an order number, a ship date, days to ship, a filled status and support rep, ranks, running totals, and a priority label from a plugin.

**What you will learn:** Clean text, Regex extract, Date math (Shift and Difference), Fill empty values (Value and Forward), Sort, Rank rows (Rank with groups), Running total with groups, Check data, Export a file, Plugin step.

### Step-by-step review

| # | Step | Settings to check | Preview |
| --- | --- | --- | --- |
| 1 | Load dirty_orders.csv | Path `data/dirty_orders.csv`; format Auto | 12 rows x 8 columns |
| 2 | Clean region, product, status, and rep text | Columns `region`, `product`, `status`, `support_rep`; Trim on; Collapse spaces on; Case Title | 12 rows; ` north ` becomes `North`, `atlas  desk lamp` becomes `Atlas Desk Lamp`, `mei tanaka` becomes `Mei Tanaka` |
| 3 | Extract the order number | Column `order_id`; pattern `^ORD-(\d+)$`; group `1`; target `order_number` | New column `order_number`: `8001` to `8012` |
| 4 | Ship date: add 3 days | Column `order_date`; Shift; Unit days; Amount `3`; target `ship_date` | `2026-04-01` becomes `2026-04-04` |
| 5 | Days from order to ship | Column `ship_date`; mode Difference; Other column `order_date`; target `shipping_days` | New column `shipping_days`: `3` for every row |
| 6 | Fill empty status with Pending | Column `status`; method Value; value `Pending` | The two empty statuses become `Pending` |
| 7 | Fill empty rep from the row above | Column `support_rep`; method Forward | Empty reps copy the rep above in the same region |
| 8 | Calculate revenue | `revenue` = `round([units] * [unit_price], 2)`, Number | 12 rows x 12 columns |
| 9 | Sort by region and revenue | `region` ascending, then `revenue` descending | Rows grouped East, North, South |
| 10 | Rank orders by revenue in each region | Mode Rank; column `revenue`; direction Top - highest values first; Group by `region`; target `region_rank` | Ranks restart at 1 in each region; ties share a rank |
| 11 | Running revenue by region | Column `revenue`; Group by `region`; target `running_revenue` | Running sum resets at each region |
| 12 | Check enriched orders | Row count equals 12; no empty `order_number`, `region`, `status`; unique `order_id`; allowed `region`: `North, South, East, West` | 12 rows, OK |
| 13 | Export 08_orders_enriched.csv | Path `exports/08_orders_enriched.csv`; CSV; comma | Written on Run |
| 14 | Add priority label with a plugin | Path `plugins/add_priority.py`; Function `transform`; Params `high_threshold` = `500`, `label` = `High` | New column `priority`: `High` when revenue is at least 500 (for example ORD-8009 with 658.5), else `Standard` |

### Expected result

12 rows x 14 columns: `order_id`, `order_date`, `region`, `product`, `status`, `units`, `unit_price`, `support_rep`, `order_number`, `ship_date`, `shipping_days`, `revenue`, `region_rank`, `running_revenue`.

First rows:

| order_id | order_date | region | product | status | units | unit_price | support_rep | order_number | ship_date | shipping_days | revenue | region_rank | running_revenue |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | ---: |
| ORD-8009 | 2026-04-02 | East | Drift Office Chair | Paid | 3 | 219.5 | Priya Nair | 8009 | 2026-04-05 | 3 | 658.5 | 1 | 658.5 |
| ORD-8011 | 2026-04-06 | East | Cedar Standing Desk | Paid | 1 | 389 | Priya Nair | 8011 | 2026-04-09 | 3 | 389 | 2 | 1047.5 |
| ORD-8012 | 2026-04-08 | East | Lumen Monitor Arm | Paid | 4 | 74 | Priya Nair | 8012 | 2026-04-11 | 3 | 296 | 3 | 1343.5 |
| ORD-8010 | 2026-04-04 | East | Atlas Desk Lamp | Pending | 2 | 48 | Priya Nair | 8010 | 2026-04-07 | 3 | 96 | 4 | 1439.5 |
| ORD-8003 | 2026-04-05 | North | Drift Office Chair | Pending | 4 | 219.5 | Mei Tanaka | 8003 | 2026-04-08 | 3 | 878 | 1 | 878 |
| ORD-8002 | 2026-04-03 | North | Cedar Standing Desk | Pending | 1 | 389 | Mei Tanaka | 8002 | 2026-04-06 | 3 | 389 | 2 | 1267 |

Check these details:

- Every `shipping_days` value is `3`.
- `ORD-8002` had an empty status and an empty rep. Clean text left both empty; **Fill empty status** set the status to `Pending`, and **Fill empty rep** copied `Mei Tanaka` from the row above (`ORD-8001`).
- `East` and `South` regions look the same after **Clean text**, so the allowed-values check passes.
- Tied revenue in a region shares a rank (for example, two rows with `96` both have rank `3`), and the next rank is `4`.
- Step 14 is a **Plugin step**. It reads `plugins/add_priority.py` from the project folder and adds the `priority` column after the export. The export keeps its 14 columns; the final preview has 15 columns.

### Press Run

Press **Run**. The run writes 12 rows to `exports/08_orders_enriched.csv` and adds a Run entry to History. Preview never writes the CSV file.

### Try this

- Select **Ship date: add 3 days** and change **Amount** to `10`. Update **Days from order to ship** preview: `shipping_days` becomes `10`. Change it back to `3`.
- On **Clean text**, set **Case** to `none`. ` north ` becomes `north`, and the Check step then fails on `allowed region` because lowercase names do not match. It shows the checked table with the failing rows highlighted. Set **Case** back to `Title`.
- On **Rank orders by revenue in each region**, change **Mode** to `Dense rank`. Tied values share a rank and the next rank has no gap (1, 2, 3, 3, 4).
- On **Fill empty status with Pending**, change the value to `Unknown`. The check still passes (it only checks that status is not empty), and you can see the new label in the preview.
- Add a **Regex extract** step after the order number with pattern `^(\d{2})` and group `1` to get the first two digits of the order number.
- Turn **Fill empty rep from the row above** off with the inspector toggle. The check still passes, but the empty rep cells stay empty and you can see the difference in the table.
- Use **Compare** on **Sort by region and revenue** (From: Calculate revenue) to see the changed row order.
- On **Add priority label with a plugin**, change `high_threshold` to `300`. ORD-8011 (389) and ORD-8005 become `High` too. Change `label` to `Priority` to rename the label. To see a plugin error, enter a path that does not exist or a function name that is missing; the step stops with `Plugin step failed: ...` or a clear path error.

**Main tutorial sections:** 38 (the six new transforms), 39 (workspace tools), 42 (schedules, alerts, secrets, bundles, and history), 43 (data quality, plugins, accessibility, and release tools), 36 (regression checks).

---

## Feature-by-feature how-to review

Use this table as a quick reference after you finish the projects. Every feature has a short how-to and a place where you can review it.

### Input steps

| Feature | How to use it | Review it |
| --- | --- | --- |
| Load a CSV or TSV file | **Add step**, **Load a file**, pick a file. Format is detected from the name. Delimiter, Text encoding, and Excel sheet settings appear as needed. | Project 01, 02, 04, 06 |
| Load JSON | **Load a file** with a `.json` file. Set **Records path** (for example `customers` or `data.items`) and turn **Flatten nested objects** on to get dotted columns such as `region.code`. | Project 05, step 3 |
| Load XML | **Load a file** with an `.xml` file. Set **Row element path** such as `regions/region` or `//order`. Attributes become `@name` columns; nested elements become dotted columns. | Project 05, step 1 |
| Load Parquet | **Load a file** with a `.parquet` file, or a folder of `.parquet` files. **Columns to read** and **Row limit** are optional. Folder names like `region=West` become columns. | Project 04, step 1 (and Try this) |
| Load Excel | **Load a file** with `.xlsx` or `.xlsm`. Leave **Excel sheet** blank for the first sheet, or type a sheet name. | Project 02, step 1 |
| Load from database | **Connections** in the top bar, add SQLite, DuckDB, or PostgreSQL, test it, and save it. Add **Load from database**, choose the connection, then a table/view or a read-only `SELECT`. Loading never writes. | Project 05, step 2; main tutorial 13 |
| Load from API | **APIs** in the top bar, add a connection (base URL, authentication, headers, timeout), test it. Add **Load from API**, choose method and path, response format, and records path. GET runs in preview and Run; POST, PUT, PATCH, and DELETE run only on Run. | Project 07, step 1 |

### Prepare steps

| Feature | How to use it | Review it |
| --- | --- | --- |
| Filter rows | Add **Filter rows**, choose All conditions (AND) or Any condition (OR), pick a column, an operator, and a value. Operators include equals, contains, starts/ends with, comparisons, is empty / is not empty, and is one of / is not one of. Case-sensitive matching is optional. Values can use `${parameter}`. | Project 01 step 4, Project 03 step 2, Project 07 step 2 |
| Choose columns | Add **Choose columns**, tick the columns to keep, and use the arrows to set their order. | Project 01 step 7, Project 03 step 7, Project 04 step 9, Project 05 step 8 |
| Rename columns | Add **Rename columns**, set From and To for each change. A blank To keeps the current name. | Project 02 step 4, Project 05 step 7 |
| Add or edit a column | Add **Add or edit a column**, enter a column name, a value type (Auto, Text, Whole number, Number), and an expression such as `round([units] * [unit_price], 2)`. Use `[column]` for values; `coalesce`, `ifelse`, `upper`, `lower`, `trim`, `concat`, and more are listed under **All functions**. | Every project; Project 01 step 5 |
| SQL query | Add **SQL query** after the table. Write one `SELECT` (or `WITH ... SELECT`) over the table named `input`. Click column chips to insert names. The step runs in memory with DuckDB and cannot read files or the network. | Project 04, step 7 |
| Pivot columns | Add **Pivot columns**, tick the row keys to keep, choose the column whose values become new columns, the value column, and a summary operation for repeats. Blank values become `(empty)`; more than 500 distinct values is an error. | Project 03, step 4 |
| Unpivot columns | Add **Unpivot columns**, tick columns to keep and columns to unpivot, and name the two new columns (defaults `variable` and `value`). Empty cells stay as rows until you filter them out. | Project 03, steps 5 and 6 |
| Split column | Add **Split column**, choose the column and delimiter (use `\t` for a tab), and decide whether to trim parts and keep the original column. Parts become `column_1`, `column_2`, and so on. | Project 02, step 2 |
| Merge columns | Add **Merge columns**, tick the columns to join, set a separator (space by default), a target name, and whether to keep the originals. Empty values are skipped. | Project 02, step 3 |
| Format dates | Add **Format dates**, choose the column, leave Input format blank to detect common formats or type one with `yyyy`, `yy`, `MM`, `dd`, `HH`, `mm`, `ss`, and set an Output format such as `dd/MM/yyyy`. Leave Write result to blank to replace the column. | Project 02, step 5 |
| Top N rows | Add **Top N rows**, set Rows to keep, the Rank by column, Top (highest first) or Bottom (lowest first), and optional group columns. Kept rows stay in their original order; empty values rank last; ties keep the earlier row first. | Project 02 step 8, Project 06 step 4 |
| Check data | Add **Check data** before exports. Add rules of six types: Row count (comparison and number), No empty values (column), Unique values (columns), Allowed values only (column and comma-separated values, case-insensitive, empties ignored), Value matches a pattern (regex: column, pattern, full match or find, allow empty), and Value exists in another step (column, earlier step, other column, allow empty). The first failing rule stops the step and the steps below it. The error starts with `Check failed:`. | Project 02 step 9, Project 03 step 9, Project 04 step 11, Project 05 step 9, Project 06 step 5, Project 07 step 6; main tutorial 43 |
| Join two tables | Add **Join two tables** after the left table. Choose an earlier step as the right table, the join type (Left, Inner, Right, Full), key pairs, and a duplicate column suffix. Add key pairs for multi-column matches. | Project 01 step 3, Project 04 step 8, Project 05 steps 4 and 5 |
| Append rows | Add **Append rows** after the top table, choose an earlier step to append, and line up columns by name or by position. The previous step decides the output columns. | Project 04, step 4 |
| Remove duplicate rows | Add **Remove duplicate rows**, choose First or Last occurrence, and tick the columns to compare (leave all unchecked to compare complete rows). For near-duplicate text, set **Match** to **Similar text (fuzzy)** and set the similarity threshold (default 0.85), with optional case and space normalization. | Project 02 step 7, Project 04 step 5, Project 06 step 2; main tutorial 43 |
| Sort rows | Add **Sort rows**, choose one or more keys and directions. Keys apply from top to bottom; empty values stay at the bottom. | Project 01 step 9, Project 03 step 8, Project 04 step 10, Project 06 step 6, Project 07 step 5, Project 08 step 9 |

### Text, date, fill, and ranking steps

| Feature | How to use it | Review it |
| --- | --- | --- |
| Clean text | Add **Clean text**, tick the columns to change (or leave all clear for every column), then choose Trim spaces, Collapse spaces, Case (none, lower, upper, title), and optional literal Find and Replace text. Numbers, true/false values, and empty cells stay as they are. | Project 08 step 2 |
| Extract with regex | Add **Regex extract**, choose the column, enter a pattern and group number (`0` is the whole match, `1` is the first bracketed part), turn Ignore case on when needed, and set the target column (default `<column>_match`). Rows with no match get an empty value; bad patterns and missing groups show a clear error. | Project 08 step 3 |
| Date math | Add **Date math** and choose Shift (add or subtract an amount of days, weeks, months, or years; negative subtracts; months and years clamp the end of the month) or Difference (whole days, column minus other column). Set the target column; leave it empty to replace the column in Shift mode. Dates print as `yyyy-MM-dd`; bad dates show the data row number. | Project 08 steps 4 and 5 |
| Fill empty values | Add **Fill empty values**, tick the columns (or leave all clear), choose Value, Column, Forward, or Backward, and enter the value or source column. Blank cells and cells with only spaces count as empty. | Project 08 steps 6 and 7 |
| Rank rows | Add **Rank rows**, choose Row number, Rank (1, 1, 3), or Dense rank (1, 1, 2), the ranking column and direction, optional Group by columns, and the target column (default `rank`). Rows keep their order; empty values sort last; ranks restart per group. Row number can rank by the current order. | Project 08 step 10 |
| Running total | Add **Running total**, choose the number column and optional Group by columns, and set the target column (default `<column>_running`). Rows keep their order, totals reset per group, and empty or non-number values count as 0. | Project 08 step 11 |
| Fuzzy dedupe | Use **Remove duplicates** with **Match** set to **Similar text (fuzzy)**. Tick the text columns, set the similarity threshold from 0 to 1, turn case and space normalization on or off, and choose First or Last occurrence. | Main tutorial 43 |
| Plugin step | Add **Plugin step**, choose a `.py` file inside the project folder and a function (default `transform`), and add optional parameter rows. The function receives a copy of the table and the parameters and returns a Table, a dict with columns and rows, or a `(columns, rows)` pair. Plugin code runs with local Python rights. | Project 08 step 14; main tutorial 43 |

### Output steps

| Feature | How to use it | Review it |
| --- | --- | --- |
| Export a file | Add **Export a file**, set a path relative to the project folder (or click Browse), pick the format: CSV, TSV, JSON, Parquet, Excel, or detect from the extension. CSV/TSV have a delimiter; Parquet has **Split into folders by column** (local folders only). Keep **Write this file when I press Run** checked. Preview never writes; Run replaces the file or folder. Remote paths `s3://bucket/key` and `sftp://user@host/path` upload on Run when `boto3` or `paramiko` is installed. | Projects 01 to 07; Project 04 steps 12 to 14, Project 05 steps 10 to 12; main tutorial 43 |
| Export to database | Add **Export to database**, choose a saved connection, choose **Replace table**, **Append rows**, or **Update or insert rows** (upsert), and enter a table name. In Append mode, turn on **Skip rows whose keys already exist** and tick key columns to avoid duplicates. In Update or insert rows mode, tick **Key columns** and optional **Update columns**; rows with a matching key are updated and new rows are inserted, and a missing table is created. Preview never changes the database; Run writes. | Project 05 step 13; main tutorial 14, 23, and 43 |
| Send to API | Add **Send to API**, choose a connection and POST, PUT, or PATCH, a path, optional query parameters, and an optional JSON wrapper field (`body_key`). Preview never sends; Run sends every row as JSON. | Project 07 step 7 |

### Workspace features

| Feature | How to use it | Review it |
| --- | --- | --- |
| Project parameters | Click **Project overview** in the sidebar footer, then **Add parameter** (name, default, description). Use `${name}` in step, connection, API, SQL, and export path settings. Press Run to get the prompt; use `--param name=value` on the command line. Unknown names are errors. | Project 03 |
| Run history | Save the project first. Click **History** in the top bar. Each Run, CLI run, or scheduled run adds an entry (newest first, last 50 per project) with trigger, status, duration, exports, parameter chips, and errors. Stored in `.pymorph_data/runs.json`; `PYMORPH_DATA_DIR` moves it; `--no-history` skips recording. | Run Project 01 or 06, then open History |
| Run dashboard | Click **Dashboard** in the top bar to see the last run, status, and next run for every saved project. It lists recent projects, projects with run history or a saved schedule, and `.pymorph` files in the `projects/` folder. Failed last runs come first. Click **Open** to open a project and **Refresh** to reload the list. | Run Project 01, then click Dashboard |
| Schedule while the app is open | Open **History** for a saved project, tick **Run this saved project on a timer**, set **Every (minutes)** from 1 to 10080, choose parameter values, alert settings, and missed-run policy, then click **Save schedule**. The timer runs the saved file and adds a Schedule history entry. Untick and save to stop. The same saved schedule can run without the app with `pymorph schedule run`; History shows **Runs without the app: on** while the headless scheduler holds the scheduler lock. | Run Project 01, open History, enable a timer |
| Daily and weekly schedules | In the schedule block, choose **Daily** or **Weekly**, set **Time of day** (`HH:MM`), tick weekdays for Weekly, and enter a **Time zone** (IANA name, default `UTC`). **Upcoming** lists the next five run times. Daily and weekly runs use the zone's wall clock and handle daylight saving. Missed runs follow the missed-run policy for one day or one week. | Main tutorial 29 and 42 |
| Schedule parameters | In the schedule block of **History**, each project parameter has an input. Save values to run one saved project for different regions or limits. Unknown names are rejected; empty values use the project default. Scheduled history entries show the values used. | Project 03 History; main tutorial 29 |
| Schedule alert webhook | Enter an `http://` or `https://` address in **Alert webhook**. A failed scheduled run sends a POST with `X-PyMorph-Event: run-failed`, the project, trigger, errors, params, and finish time. Choose **Alert delivery**: JSON webhook (default), Slack, Teams, or Email. Enter **Alert email** for email; set the `PYMORPH_SMTP_*` variables for the SMTP server. Tick **Alert on success** to send alerts for good runs too. Set **Alert retries** from 0 to 5; failed calls are retried with backoff and honor `Retry-After`. Click **Send test alert** to check the target first: it sends `event: "test"` and does not run the project or save the schedule. History shows the alert result. | Main tutorial 29, 41, and 42 |
| Missed-run policy | In **History**, choose **Skip missed runs** or **Run once after a missed run** (default). A slot is missed when it is overdue by one full interval. Skip advances the timer with no run; run once starts one catch-up run. | Main tutorial 29 and 41 |
| Always-on schedule | Headless scheduler: `pymorph schedule run` runs the saved schedules without the app or web server; `--once` runs due schedules once, and `pymorph schedule status` shows the state and next runs. The sample `deploy/pymorph-scheduler.service` runs it as a service. For one project, Windows Task Scheduler, systemd timers, cron, or Docker can run `pymorph run <project>` on a schedule. The command exits 0 on success and 1 on a failed step. | Main tutorial 29 and 41; `deploy/README.md` |
| Incremental loads | On a Load a file or Load from database step, enter **Watermark column** and an optional **First value**. Preview uses the saved value or first value and never saves it; a fully successful Run commits the newest value to `.pymorph_state.json` in the project folder. Rows with empty watermark are skipped. Delete the state file to load all rows again. | Project 06 |
| Autosave draft | While you edit, the browser saves a draft of unsaved changes. After a reload, a banner offers **Restore draft** or **Discard**. Saving, opening another project, or starting a new project clears the draft. | Change a step, reload the page, restore the draft |
| Project backups and restore | Each save of an existing project keeps up to five earlier copies in `.pymorph_backups/` beside the file. Open **Project overview → Backups**, click **Restore**, and confirm. Unchanged content adds no copy. | Open a copy, save twice, restore the first backup |
| Run guard | Press **Run** when preview has failed steps. A dialog lists the errors and asks **Run anyway**. Empty required parameters in the Run prompt stop with a clear message. A second run of the same project while one is active shows the lock message. | Edit a Check step to fail, press Run |
| Run progress | While a real Run works, the progress bar shows `Running step N of M: name`. In a terminal, add `--progress`; lines print to standard error so `--json` output on standard output stays valid. | Run Project 08 with `--progress`; main tutorial 39 |
| Preview sort, copy, failing rows, and Export CSV | Click a preview header to sort (click again to flip; empties stay last). Click a cell, Shift+click another to select a rectangle, then Ctrl/Cmd+C or **Copy cells**. Click **Export CSV** to download the shown rows as `preview-<step>.csv`. A failed Check step shows the checked table with failing rows highlighted and a `Failing row(s): ...` note. | Projects 01 and 08; main tutorial 39 |
| Compare steps (diff) | Select a step and click **Compare**. Pick From and To steps and click **Compare steps**. See rows before and after, added/removed/changed rows, column changes, changed cells, and sample added or removed rows. Up to 1,000 preview rows per step are compared; a note shows when the data was cut. | Project 08 step 9 compared with step 8 |
| Expression validation and autocomplete | In **Add or edit a column**, type an expression. The status line shows `Expression is valid.` or the exact error. Type `[` for column suggestions and letters for function suggestions; click or press Tab to insert; Escape hides the list. | Project 01 step 5 and Try this |
| Turn a step off and on | Use the **Step is on / Step is off** toggle in the inspector header. Off steps pass the previous table through, never export, and show `Off` in the sidebar, card, and preview. The project file stores `disabled: true`. | Project 03: turn Check data off and on |
| Step search | Type in **Search steps** at the top of the sidebar. The list filters by name, type, and summary; `No steps match.` appears when nothing matches. | Search `pivot` or `rank` in any project |
| Workflow groups | Open **Project overview → Workflow groups → Add group**. Set a name, From step, To step, and color. Groups appear on the canvas and in the sidebar; collapse hides member steps and shows the hidden count. Delete group keeps the steps. | Group steps 2 to 5 of Project 08 |
| Canvas notes | Click **Add note** above the workflow. Type in the note card; click the trash icon to delete. Notes save in the project file with the steps. | Add a note to Project 01 |
| Step templates and recent projects | Click **New** to choose Blank project, CSV clean and export, or Regional sales summary. Click **Open** to see **Recent projects** (last ten, saved in `.pymorph_data/recent.json`); click one to open it. | New → Regional sales summary; Open → Recent projects |
| Keyboard reorder and duplicate | Select a step, then press Alt+Arrow Up or Alt+Arrow Down when no dialog is open and focus is not in a field. Click the duplicate button in the inspector header to copy a step right after it. | Reorder and duplicate Project 08 steps, then undo |
| Page through REST API results | In **Load from API** (GET), choose Pagination Page or Offset, then set the parameter names, size, start, and Max pages. The step stops on an empty or short page, joins columns in first-seen order, and warns when it stops at Max pages. | Start `mock_api.py` and load `/paged_orders` with page size 5; main tutorial 40 |
| REST sample request and sample read | In **APIs**, edit a saved REST connection. In **Sample request (optional)**, pick a GET **Load from API** step that uses the connection, then click **Test sample request**. The dialog shows the message, the columns, and the first rows. In a REST GET **Load from API** step, click **Test with sample read** to send the step's settings and show the first rows. Sample reads send GET requests only and never write. | Project 07 with `mock_api.py`; main tutorial 16 |
| Saved catalog tables and versions | In **Catalog**, pick a live table and click **Save to catalog**; save again to add a version. In **SQL**, run a query, type a name in **Save result as**, and click **Save to catalog**. Saved copies live in `.pymorph_data/catalog`. Use **Remove version** or **Remove saved table** (with a confirm) to delete saved copies. | Demo project; main tutorial 44 |
| SQL editor extras | In **SQL**, run queries to fill **Recent** in the browser, click **Copy CSV** to copy the shown rows, and click **Use as SQL step** when the query reads one table to add a **SQL query** step after that table's step with `input` in place of the table name. | Demo project; main tutorial 44 |
| Catalog across projects and search | Open **Catalog**, pick **Saved projects (projects/)** in **Scope** to see tables from the project files in `projects/`, and type in **Search** to find a table or column name. A project that cannot load shows its path and a clear error. | Save two projects in `projects/`; main tutorial 44 |
| SQL editor views and charts | In **SQL**, run a query and click **Save view** to keep a **Table** view or a **Bar chart** view (row counts or number totals). Click a view under **Views** on the left to run its query again, or **Remove view** to delete it after a confirm. Views live in `.pymorph_data/views`. | Demo project; main tutorial 44 |
| MySQL and SQL Server | Add a **MySQL** connection (needs `pymysql`, port 3306) or **SQL Server** connection (needs `pyodbc`, port 1433, schema `dbo`, optional Driver) in **Connections**. Use them like SQLite or PostgreSQL for test, list tables, load, and export. A missing driver shows the pip install hint. | Connections dialog; main tutorial 40 |
| S3 and SFTP files | Type `s3://bucket/key.csv` (needs `boto3`) or `sftp://user@host/path.csv` (needs `paramiko`; set `PYMORPH_SFTP_PASSWORD` or `PYMORPH_SFTP_KEY`) as the **Load a file** path. File type comes from the extension; preview caps work. The same remote paths work in **Export a file** and upload on Run; split-by-column export stays local. | Main tutorial 40 and 43 |
| Memory limit warning | Set `PYMORPH_MEMORY_LIMIT_MB` (default 2048). When process memory is above the limit, the last step and run warnings show `Memory use is N MB, above the PYMORPH_MEMORY_LIMIT_MB limit...`. | Main tutorial 40; large-file performance tests |
| Help and What's new | Click **Help** in the top bar. Tabs show **This project** (name, instructions, parameters, steps), **Tutorial**, **Tutorial projects**, and **What's new** (version `0.6.0` changelog). Markdown renders safely. | Open Help in Project 08, then read What's new |
| CSV and TSV preview cap | Preview reads at most 20,000 rows from CSV and TSV sources and shows a warning with the total row count. Run reads all rows. The 250 / 500 / 1,000 / 2,000 footer chips change only how many rows are shown on screen. | Main tutorial section 33; try with your own file over 20,000 rows |
| Parquet and DuckDB preview cap | Preview reads at most 20,000 rows from Parquet and DuckDB sources with a warning; Run uses all rows. Parquet **Row limit** is a real limit in preview and Run. | Main tutorial sections 17, 20, 21 |
| Column summary and preview rows | Click **Column summary** below the table for type, empty count, distinct count, min, and max for all rows. Use the footer chips to show 250, 500, 1,000, or 2,000 rows. | Project 01 Try this; main tutorial 24 |
| Undo and redo | Use the arrows in the top bar or Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z). Keeps the last 60 changes for the session. Undo also reverses added steps, drag reorder, and paste. | Any project; main tutorial 24 |
| Copy, paste, drag | Select a step and use the clipboard icon or Ctrl+C. Select the step to insert after and click **Paste** in the sidebar or press Ctrl+V. Drag steps in the sidebar or workflow cards to reorder. The clipboard survives opening another project. | Project 01 Try this; main tutorial 34 |
| `.env` secrets | Put `NAME=value` lines in `.env` next to the `.pymorph` file or in the app folder. You can also edit the project `.env` file in **Secrets → Project .env file** and click **Save .env**; values are plain text in that folder. Type `${NAME}` in a connection, API, or secret setting. Environment variables win over project `.env`, which wins over app `.env`. Missing variables show an error naming the variable. | Project 07 Try this; main tutorial 26 |
| Command line | `python app.py run project.pymorph` or `pymorph run project.pymorph`. Options: `--param name=value`, `--base-dir`, `--json`, `--no-history`, `--progress`. Exit code 0 when all steps pass, 1 on a step error or active run lock, 2 on a load error. | Every project; main tutorial 18 |
| Install and start scripts | Follow the install guide above for Windows, macOS, or Linux: Python 3.10 or newer, virtual environment, `python -m pip install .`, `pymorph --version`, `pymorph --check`, `pymorph test`, and the start scripts. `pip install .` installs the `pymorph` command (`pymorph` starts the app, `pymorph run`, `pymorph test`, `--check`, `--version`). Start scripts: `start-pymorph.bat`, `start-pymorph.command`, `start-pymorph.sh`. | Install section above; main tutorial install guide and section 35 |
| Docker | Build the repo root image with `docker build -t pymorph-studio .` and run it on port 3000 with `docker run -d -p 3000:3000 -v "$PWD/projects:/app/projects" pymorph-studio`. Mount `/app/.pymorph_data` to keep history and schedules. The image includes a health check. Add optional packages with `--build-arg PYMORPH_EXTRAS=cloud,mysql,secrets` (or `all`). | Main tutorial 41; `deploy/README.md` |
| CI test matrix | `.github/workflows/ci.yml` runs on push and pull requests for Windows, macOS, and Linux with Python 3.10, 3.11, 3.12, and 3.13. It installs the package, checks `pymorph --check --port 3987`, runs `node --check static/app.js`, checks start scripts with `bash -n` on macOS and Linux, and runs `pymorph test`. Separate `browser`, `performance`, and `live-databases` jobs run the Playwright screens, the baseline in `tests/performance_baseline.json`, and the live MySQL and SQL Server tests. The release workflow runs `live-databases` and records the result in the release notes. | `.github/workflows/ci.yml`; main tutorial 41 |
| Portable builds | Run `python packaging/build_executable.py --clean` after `python -m pip install pyinstaller`. Add `--extras cloud,mysql,secrets` (or `all`) after installing the matching extra to include optional packages. Output is `dist/pymorph-studio/` with a bundled Python for that operating system. Builds are not code-signed. Users run `pymorph-studio` (`.exe` on Windows) without installing Python. | `packaging/README.md`; main tutorial 41 |
| Browser tests | `tests/test_browser_ui.py` and `tests/test_browser_followups.py` drive the real pages with Playwright on a temporary app copy, including accessibility checks. Install with `python -m pip install playwright` and `python -m playwright install chromium`. Tests skip when Playwright or Chromium is not installed. Shared helpers live in `tests/support.py`. The `browser` CI job runs both files and fails if a test skips. | Run `pymorph test`; main tutorial 41 |
| Performance tests | `tests/test_performance.py` uses large generated CSV and Parquet files to check preview caps, parsing speed, SQL and aggregates, and Parquet batch streaming with generous time limits. The limits live in `tests/performance_baseline.json`; each test prints its measured time. | Run `pymorph test`; main tutorial 41 |
| Regression checks | Run `pymorph test` or `python app.py test`. It checks Python syntax, `static/app.js` syntax with Node.js, and the unittest suite (golden demo snapshot, step registry guards, feature tests, tutorial project tests, browser checks when Playwright is installed, performance tests, live PostgreSQL tests when `pgserver` is installed). | Main tutorial 36; `tests/test_tutorial_projects.py` |
| Live connector tests | `tests/test_live_services.py` runs real `boto3` against a local `moto` S3 server and real `paramiko` against a local SFTP server when those packages are installed. Live MySQL and SQL Server tests run when `PYMORPH_TEST_MYSQL_*` or `PYMORPH_TEST_SQLSERVER_*` variables are set. | `python -m unittest tests.test_live_services` |
| Secrets key store | Click **Secrets** in the top bar. Enter a name and value; the value is stored in the OS key store when the optional `keyring` package is installed (`python -m pip install ".[secrets]"`) or in an owner-only local file. The screen lists names and status, never values. Use `${secret:NAME}` (alias `${keyring:NAME}`) in connection passwords, API tokens, headers, query values, or bodies. Plain `${NAME}` still reads the environment and `.env`. | Main tutorial 42 |
| Project bundles | **Project overview → Export bundle** writes a zip with `manifest.json`, a project copy (literal secret values blanked), plugin files, and local data files. `.env`, hidden folders, exports, and very large files are skipped. **Import bundle** checks unsafe paths and unpacked sizes, then restores the project into a folder. | Main tutorial 42 |
| Workflow docs export | **Project overview → Export workflow docs** writes `<project>-workflow.md` (or your chosen path) with details, parameters, connections, steps, settings, step references, groups, and notes. Passwords and tokens are masked. | Main tutorial 42 |
| Backup Compare | **Project overview → Backups → Compare** shows changed project details, parameters, connections, and steps (with field and setting changes) between a backup and the current file. Secret values show as `***`. Use **Restore** to put the backup back. | Main tutorial 42 |
| Canvas zoom and multi-select | Use the zoom buttons, **Fit**, and **Auto layout** above the workflow. Ctrl/Cmd/Shift-click steps to select several; the inspector offers **Duplicate**, **Turn on**, **Turn off**, **Delete**, and **Clear**. Delete removes selected steps when focus is not in a field. | Main tutorial 43 |
| High contrast | Click **High contrast** in the top bar to use stronger colors and borders. The choice is saved in the browser. Dialogs trap focus, Escape closes them, steps work from the keyboard, and reduced motion is respected. | Main tutorial 43 |
| API timeout, retries, and resume | In **Load from API** (and **Send to API**), set **Timeout (seconds)** 1 to 120, **Retries** 0 to 5, and **Retry backoff (seconds)** 0 to 10. PyMorph retries HTTP 429/500/502/503/504 and connection errors with backoff and honors `Retry-After`. For paginated GET loads, tick **Resume from where the last Run stopped** to continue from the saved page in `.pymorph_state.json`. | Main tutorial 40 and 43 |
| Google Sheets and BigQuery | In **APIs → New API connection**, choose **Google Sheets** or **Google BigQuery** and paste a service account key JSON (or `${GOOGLE_SERVICE_ACCOUNT_JSON}`). In **Load from API**, enter a spreadsheet ID and range for Sheets, or a project, SQL query, location, and Max rows for BigQuery. Use **Test with sample read** and the sheet tab or dataset and table pickers. Turn on **Allow writes** on the connection to append or update Sheets ranges or insert BigQuery rows from **Send to API** when you press Run. **Include column header row when appending** writes the header row first on an append, and each BigQuery row gets a stable `insertId` so a retry does not add duplicates. BigQuery keeps these IDs for a short dedupe window only: a repeated run in that window can have identical rows dropped as duplicates. Add **Check data** before the send step so a failed check stops the write. Reads use the read-only scope by default; the key and token stay out of errors, docs, and bundles. | Main tutorial sections 16, 25, and 40; `tests/test_google_connectors.py` |
| Airtable | In **APIs → New API connection**, choose **Airtable** and paste a personal access token (or `${AIRTABLE_TOKEN}`) with `data.records:read`. In **Load from API**, enter the base ID or URL, table name or ID, optional view, and Max rows. Paging, nested-field flattening, and the Max rows warning work as in Google loads. Airtable is read-only. | Main tutorial section 16; `tests/test_airtable.py` |
| Shared API connections | In the connection editor, click **Save to shared list** to save a connection in `.pymorph_data/api_connections.json`. Open **APIs** in another project to see it under **Shared connections** and click **Add to project**. The copy shows **From shared connection**. Edit a shared connection with its edit button, or open a project copy and click **Update shared connection**; a confirm dialog warns that the shared copy changes for all projects. Secrets in shared connections must be references such as `${API_TOKEN}` or `${secret:NAME}`. | Any project; main tutorial section 16; `tests/test_shared_api.py` |
| Check API connections from the terminal | Run `pymorph connections test PROJECT` to test every saved API connection. Add `--name NAME` for one connection, `--base-dir DIR`, or `--json`. Use `pymorph connections test --shared` to test the shared list in `.pymorph_data/api_connections.json`. Exit code 0 means every connection works, 1 means a failure, and 2 means a bad project or option. | Any project with API connections; main tutorial section 18; `tests/test_cli_connections.py` |
| Release workflow | `.github/workflows/release.yml` runs on a `v*` tag. It builds Linux, Windows, and macOS bundles, signs them when the signing secrets are set, pushes the Docker image to GHCR, and creates a GitHub release. | Main tutorial 41; `packaging/README.md`; `deploy/README.md` |
| Live database CI | The `live-databases` job in `.github/workflows/ci.yml` starts MySQL 8.4 and SQL Server 2022 service containers, installs `pymysql`, `pyodbc`, and ODBC Driver 18, and runs `tests/test_live_services.py`. It fails if either live test is skipped. | `.github/workflows/ci.yml`; main tutorial 41 |

## Troubleshooting the tutorial projects

- **"Another run is already active for this project" in the browser or CLI.** A run is still working, or a stale lock file is left from a crashed run. Wait for the active run to finish. The message shows the lock file path. Delete that file only when you are sure no run is active; a lock also clears automatically after `PYMORPH_LOCK_STALE_SECONDS` (default 6 hours) or when its process is gone.
- **A backup is missing or restore is not offered.** Backups are made when an existing project file changes on Save. Save the project at least twice with a change between saves. Backups live in `.pymorph_backups/` beside the project file; copy that folder with the project if you move it.
- **The schedule alert webhook did not arrive.** Click **Send test alert** in **History** to check the target and see any delivery error at once. Then check the URL starts with `http://` or `https://`, the receiving service is reachable from this computer, and the run actually failed inside the app. Successful runs send no alert. Open History: an `Alert failed: ...` note gives the webhook error; the run result itself does not change.
- **A missed scheduled run did not run (or ran once unexpectedly).** This is the **If scheduled runs were missed** option. **Skip missed runs** only moves the timer forward; **Run once after a missed run** starts one catch-up run. A slot counts as missed when it is overdue by at least one full interval.
- **The draft banner shows old changes.** Choose **Discard** to delete the draft and keep the saved project, or **Restore draft** to bring the changes back as unsaved edits. Save the project to clear the draft.
- **A graph or table looks different after sorting or filtering the preview.** Preview sort, the preview filter box, and **Export CSV** change only the shown rows. They do not change the workflow or the saved project.
- **MySQL, SQL Server, S3, or SFTP fails with a missing package.** Install the optional package shown in the error: `python -m pip install pymysql`, `python -m pip install pyodbc`, `python -m pip install boto3`, or `python -m pip install paramiko`. Real servers, buckets, and keys are needed for your own data. The default unit tests use fake drivers; `tests/test_live_services.py` tests S3 and SFTP against local servers and runs live MySQL and SQL Server tests when the `PYMORPH_TEST_*` variables are set.
- **A secret shows `Secret NAME is not set. Add it in Secrets.`** Open **Secrets** and save that name, or set the matching environment variable for plain `${NAME}` references. Install `keyring` (`python -m pip install ".[secrets]"`) to use the OS key store; without it, secrets are kept in an owner-only local file in the data folder.
- **A schedule did not run at the daily or weekly time.** Check the **Time zone** (IANA name such as `Europe/London`) and the saved **Time of day**. **Upcoming** lists the next five runs. For email alerts, set `PYMORPH_SMTP_HOST` and the other `PYMORPH_SMTP_*` variables, and enter **Alert email**. Look in History for `Alert failed: ...`.
- **A plugin step fails.** Check that the `.py` file is inside the project folder, that the **Function** name exists, and that the function returns a Table, a dict with columns and rows, or a `(columns, rows)` pair. Plugin errors start with `Plugin step failed:` and name the file.
- **An imported bundle asks for secrets.** Bundles strip literal secret values and `.env` files on purpose. Save the secrets again in **Secrets** and use `${secret:NAME}` in the connection or API settings.
- **An upsert step fails on key columns.** Key columns must exist in the incoming data and in the target table, and cannot also be update columns. Null key values do not match existing rows.
- **API calls fail once and then succeed.** Check **Retries** and **Retry backoff** in the API step. Only HTTP 429/500/502/503/504 and connection errors are retried. Paginated loads with **Resume** continue from `.pymorph_state.json` after a partial Run.
- **The release workflow built unsigned bundles.** Add the signing secrets listed in the main tutorial section 41 (`WINDOWS_CERT_PFX_BASE64`, `WINDOWS_CERT_PASSWORD`, `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `MACOS_SIGN_IDENTITY`, and the `MACOS_NOTARY_*` values). Without them, builds are unsigned and the workflow still succeeds.
- **A Check step fails and shows highlighted rows.** The preview now keeps the checked table so you can see the failing rows. Fix the data in earlier steps or edit the rule; the export steps below stay skipped until the check passes.
- **`pymorph --check` reports the port is in use.** Stop the other program on port 3000, or start PyMorph with `pymorph --port 3001` and check it with `pymorph --check --port 3001`.
- **Help shows an empty tab.** Open the app from the source folder or reinstall with `python -m pip install .` so `tutorial/` and `CHANGELOG.md` are installed with the app.
- **"Could not reach the API" in project 07.** Start `python examples/tutorials/mock_api.py` and leave it running. Check that port 8765 is free. After the server starts, select the first step again to refresh the preview.
- **Project 06 shows `Incremental load kept 0 of 17 rows...` and the check fails.** A previous Run saved the watermark `2026-03-15`. Delete `.pymorph_state.json` in the project folder (or in your copy) to start from the First value again.
- **Project 03 fails in Unpivot columns after changing `min_units`.** A high `min_units` removed every row of a status, so that status column no longer exists after the Pivot step. Set `min_units` back to `1` or `2`, or edit the Unpivot step to list only the columns that exist.
- **"DuckDB is not installed" or "Parquet needs pyarrow".** Install the project requirements: `python -m pip install -r requirements.txt`.
- **Excel input or export fails.** Excel support uses `openpyxl` from `requirements.txt`. Install it with `python -m pip install -r requirements.txt`.
- **An export file is missing.** Exports are written only on **Run**, never on preview. Check that **Write this file when I press Run** is checked, then press Run.
- **Save does not overwrite the example.** The files under `examples/` are read-only by design. Save opens **Save project as**; choose another folder, such as `projects/`, for your edited copy.
- **Run did not replace the SQLite table in project 05.** Check that you opened your copy of the project folder and that the database file is writable. The step uses the connection `Tutorial SQLite (write)` and the table `customer_report`. Preview never writes; only Run replaces the table.
- **A tutorial project result changed.** Rebuild the generated data and projects with `python tutorial_build/build_tutorial_projects.py`, then run `pymorph test` to check all tutorial projects and exports.

## Keeping the tutorial projects current

The tutorial projects and their data are generated by `tutorial_build/build_tutorial_projects.py`. When you add a feature or a step type:

1. Add or update a tutorial project in the generator so the feature appears in a real workflow.
2. Run `python tutorial_build/build_tutorial_projects.py`.
3. Update this guide and the main tutorial.
4. Run `pymorph test`. The tutorial project tests cover every step type, preview, Run, exports, database output, the mock API, and parameter overrides.
