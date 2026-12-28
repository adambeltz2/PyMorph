# PyMorph Studio Tutorial: Connect and Prepare Data

This guide walks through the **Regional Sales Report** example step by step and reviews every feature of PyMorph Studio. It covers connecting to data, preparing data for a report, and the newer tools: databases, JSON and XML, web APIs, Parquet, the command line, SQL queries, large-source previews, Parquet folders, pivot and unpivot, duplicate-safe appends, the column summary, undo and redo, `.env` secrets, project parameters, Check data, run history and schedules, incremental loads, split/merge, dates, Top N, CSV previews, copy/paste/drag, packaging, and the regression checks. Newer tools include Clean text, Regex extract, Date math, Fill empty values, Rank rows, Running total, autosave drafts, backups, preview diff, the in-app Help panel, the data catalog, and the SQL editor.

**Hands-on tutorial projects:** `examples/tutorials/` holds eight saved projects that each highlight a different feature, with step-by-step instructions, expected results, and exercises. Open [Tutorial-Projects.md](Tutorial-Projects.md) for the full how-to guide, or see section 37 for the list.

**Install:** follow [Install PyMorph Studio on Windows, macOS, and Linux](#install-pymorph-studio-on-windows-macos-and-linux) to set up Python, a virtual environment, and the `pymorph` command.

**Goal:** turn two raw CSV files into one clean summary:

| region | manager | revenue | units_sold | orders |
| --- | --- | ---: | ---: | ---: |
| West | Mei Tanaka | 2951 | 14 | 6 |
| East | Priya Nair | 2876 | 14 | 6 |
| South | Diego Alvarez | 1742 | 13 | 6 |
| North | Amara Okafor | 1565 | 9 | 6 |

**Time:** about 15 minutes to follow along, or 2 minutes 16 seconds for the video.

**Video:** [PyMorph-Studio-Tutorial.mp4](PyMorph-Studio-Tutorial.mp4) (1920 × 1080, narrated, captions on screen).
**Subtitles:** [PyMorph-Studio-Tutorial.srt](PyMorph-Studio-Tutorial.srt).
**Example project:** `examples/regional_sales.pymorph`.
**Tutorial projects:** eight guided projects in `examples/tutorials/` - open [Tutorial-Projects.md](Tutorial-Projects.md).
**Export created:** `examples/exports/region_summary.csv`.

> [!NOTE]
> The video and this file walkthrough use CSV file connections. PyMorph Studio also reads JSON, XML, TSV, text, Parquet (`.parquet`), and Excel (`.xlsx`, `.xlsm`) files, loads tables and SQL queries from SQLite, DuckDB, and PostgreSQL, writes results to SQLite, DuckDB, or PostgreSQL tables, and loads JSON, XML, or CSV responses from web APIs. See [section 13](#13-load-data-from-a-database-sqlite-duckdb-and-postgresql), [section 14](#14-write-data-to-a-database-table), [section 15](#15-load-json-and-xml-files), [section 16](#16-load-from-a-web-api), and [section 17](#17-read-and-write-parquet-files).

## Video chapters

| Time | Chapter | What it shows |
| --- | --- | --- |
| 0:00 | Overview | The example workflow and live preview |
| 0:13 | Connect a data file | The Load orders step and its file settings |
| 0:22 | Add more files | The file browser and Upload from computer |
| 0:33 | Join two tables | Matching orders to regions on `region` |
| 0:46 | Filter rows | Keeping only paid orders |
| 0:56 | Add a calculated column | Calculating `revenue` |
| 1:06 | Summarize rows | Grouping by region and summing totals |
| 1:20 | Sort rows | Sorting revenue from highest to lowest |
| 1:30 | Run and export | Writing the CSV file with Run |
| 1:43 | More prepare steps | The full Add step list |
| 1:53 | Save the workflow | Saving the project as a `.pymorph` file |
| 2:04 | Recap | The seven moves and where to start |

### Short clips for newer features

The full video covers the basics. These short clips in `tutorial/clips/` show newer features:

- [01_preview_diff.mp4](clips/01_preview_diff.mp4) - Compare steps and preview tools: sort, copy cells, failing rows, and Export CSV.
- [02_new_transforms.mp4](clips/02_new_transforms.mp4) - Clean text, Regex extract, Date math, Fill empty values, Rank rows, and Running total.
- [03_help_and_backups.mp4](clips/03_help_and_backups.mp4) - Help and What's new, project backups, and draft restore.
- [04_schedule_alerts.mp4](clips/04_schedule_alerts.mp4) - Schedule parameters, the failure webhook, missed-run policy, and turning a step off.
- [05_new_screens.mp4](clips/05_new_screens.mp4) - The Secrets screen, the project `.env` editor, the project bundle button, Send test alert, and the scheduler state.
- [06_api_connections.mp4](clips/06_api_connections.mp4) - API connections and shared connections, Allow writes, Airtable, sample reads, sheet and table pickers, and Send to API for Google Sheets and BigQuery.

Rebuild the clips with `python tutorial_build/build_clips.py` and the screenshots with `python tutorial_build/build_screenshots.py` after installing Playwright and ffmpeg.

## Install PyMorph Studio on Windows, macOS, and Linux

PyMorph Studio runs on Python 3.10 or newer. Complete the steps for your system once.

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
   - The live MySQL and SQL Server checks in `tests/test_live_services.py` are skipped unless `PYMORPH_TEST_MYSQL_*` or `PYMORPH_TEST_SQLSERVER_*` variables are set (see section 40). The live S3 and SFTP checks run when `boto3`, `paramiko`, and `moto` are installed.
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

## 1. Start PyMorph Studio

If PyMorph Studio is not installed yet, follow [Install PyMorph Studio on Windows, macOS, and Linux](#install-pymorph-studio-on-windows-macos-and-linux). For a quick start in a source folder that already has the Python packages installed:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:3000` in your browser. The app opens the **Regional Sales Report** example.

If a different project is open, click **Open**, choose **Examples**, select `regional_sales.pymorph`, and click **Open project**.

![PyMorph Studio overview](images/01-overview.jpg)

The window has four parts:

- **Sidebar (left):** the eight workflow steps. Click a step to select it.
- **Workflow (top):** one card per step. The selected step has a colored outline.
- **Data preview (middle):** the rows produced by the selected step. It updates when you change settings.
- **Inspector (right):** the settings for the selected step.

A preview never writes an export file or changes a database table. Only **Run** writes files and database tables.

## 2. Connect a data file

The example starts with two file connections:

| Step | File | Rows | Columns |
| --- | --- | ---: | --- |
| Load regions.csv | `examples/data/regions.csv` | 4 | `region`, `manager`, `target` |
| Load orders.csv | `examples/data/orders.csv` | 40 | `order_id`, `order_date`, `region`, `product`, `status`, `units`, `unit_price` |

Select **Load orders.csv** in the sidebar.

![Load orders.csv settings and preview](images/02-load-a-file.jpg)

The inspector shows the connection settings:

- **Data file:** `data/orders.csv`. The path is relative to the project folder, so the example works from any copy of the `examples` folder.
- **File format:** **Detect from file name** reads the extension. You can also force CSV, TSV, JSON, XML, Parquet, or Excel.
- **Delimiter:** comma by default for CSV files. Semicolon, tab, and pipe are also available.
- **Text encoding:** **Detect automatically** by default. UTF-8, Windows-1252, and Latin-1 can be selected.
- **Excel sheet:** shown for Excel files. Leave it blank to read the first sheet.

The preview header confirms **40 rows × 7 columns**. Numbers such as `units` and `unit_price` are detected as numbers. Codes that start with zero, such as `00417`, stay as text.

### Add another file

1. Click **Add step** in the sidebar.
2. Choose **Load a file**.
3. In the file browser, pick a file, or click **Upload from computer**.

![Choosing a data file](images/03-add-a-file.jpg)

The file browser has shortcuts for **Examples**, **Projects**, **App folder**, and **Home**. To add a file from your own computer, click **Upload from computer** and choose the file. For a saved project, the upload is stored in an `uploads` folder next to the project file. For a new, unsaved project, it is stored in the app's `uploads` folder and linked by its full path.

Supported file extensions are `.csv`, `.tsv`, `.txt`, `.json`, `.xml`, `.parquet`, `.xlsx`, and `.xlsm`. JSON files can use a records path and flatten nested objects; XML files can use a row element path. See section 15. Parquet files and Parquet folders can use the **Columns to read** and **Row limit** settings. See section 17.

> [!TIP]
> You can also drop a data file onto the app window. It is uploaded and added as a new Load file step.

## 3. Join two tables

The orders file has a `region` value on each row, but it does not have the manager name. The regions file supplies that missing column. A **Join** step combines them.

Select **Join orders with regions**.

![Join settings and result](images/04-join-tables.jpg)

The settings are:

- **Previous step = left table:** Load orders.csv (the step just above the Join).
- **Join with = right table:** Load regions.csv. Only earlier steps can be chosen here.
- **Join type:** **Left join (keep all left rows)**. Inner, right, and full joins are also available.
- **Match rows where:** `region` (previous step) equals `region` (Load regions.csv).
- **Duplicate column suffix:** `_regions`. This ending is added only when a right column has the same name as a left column.

Because `region` is a join key with the same name on both sides, it appears once. The right table adds `manager` and `target`. The result is **40 rows × 9 columns**.

To match on more than one column, click **Add key pair** and choose the next pair of columns.

## 4. Filter rows

The report needs paid orders only.

Select **Keep paid orders**.

![Filter settings and result](images/05-filter-rows.jpg)

The settings are:

- **Match:** **All conditions (AND)**. Use **Any condition (OR)** to keep rows that pass at least one condition.
- **Case-sensitive text matching:** off, so `Paid` and `paid` both match.
- **Condition 1:** `status` **equals** `Paid`.

The preview changes from 40 rows to **24 rows × 9 columns**. You can add more conditions with **Add condition**. The available operators are:

`equals`, `does not equal`, `contains`, `does not contain`, `starts with`, `ends with`, `is greater than`, `is greater than or equal to`, `is less than`, `is less than or equal to`, `is empty`, `is not empty`, `is one of`, `is not one of`.

## 5. Add a calculated column

The orders file has `units` and `unit_price`, but no revenue value. An **Add or edit a column** step calculates it.

Select **Calculate revenue**.

![Calculating revenue](images/06-calculate-column.jpg)

The settings are:

- **Column name:** `revenue`. Use a new name to add a column, or an existing name to replace its values.
- **Value type:** **Number (decimals allowed)**. Other choices are **Detect automatically**, **Text**, and **Whole number**.
- **Expression:** `round([units] * [unit_price], 2)`

The preview is now **24 rows × 10 columns**. The new `revenue` column is at the end. For example, order ORD-1001 has 2 units at 48 each, so revenue is 96.

Expression basics:

- Write a column name in square brackets: `[units]`, `[unit_price]`.
- Use `+`, `-`, `*`, `/`, comparisons, and parentheses.
- Empty values give an empty result in math. Use `coalesce([column], 0)` to replace an empty value with zero.
- Click a column chip under **Insert a column** to insert its reference.
- Open **All functions** in the inspector for the full list.

| Function | Purpose |
| --- | --- |
| `round(x, digits)` | Round a number. Digits are optional. |
| `abs(x)` | Absolute value. |
| `int(x)` | Cut decimals to make a whole number. |
| `float(x)` | Convert to a decimal number. |
| `str(x)` | Convert to text. |
| `upper(x)`, `lower(x)` | Change text case. |
| `trim(x)` | Remove spaces at both ends. |
| `len(x)` | Number of characters. |
| `concat(a, b, ...)` | Join values as text. |
| `coalesce(a, b, ...)` | First value that is not empty. |
| `ifelse(cond, yes, no)` | Pick one value based on a condition. |
| `replace(x, old, new)` | Replace part of a text. |
| `left(x, n)`, `right(x, n)` | First or last `n` characters. |

## 6. Summarize rows

Now reduce the 24 paid orders to one row per region.

Select **Summarize by region**.

![Summarizing rows by region](images/07-summarize-rows.jpg)

The settings are:

- **Group by:** `region` and `manager` are checked. All other columns are unchecked. If you uncheck every column, the step summarizes the whole table into one row.
- **Summaries:**
  1. `revenue` → **Sum**, output column `revenue`
  2. `units` → **Sum**, output column `units_sold`
  3. `order_id` → **Count**, output column `orders`

The result is **4 rows × 5 columns**: `region`, `manager`, `revenue`, `units_sold`, `orders`.

| region | manager | revenue | units_sold | orders |
| --- | --- | ---: | ---: | ---: |
| North | Amara Okafor | 1565 | 9 | 6 |
| South | Diego Alvarez | 1742 | 13 | 6 |
| East | Priya Nair | 2876 | 14 | 6 |
| West | Mei Tanaka | 2951 | 14 | 6 |

Available summary operations are **Count**, **Count distinct**, **Sum**, **Average**, **Minimum**, **Maximum**, **First value**, and **Last value**. Sum and average skip empty values. Count on `*` counts every row.

## 7. Sort rows

The summary should read from the highest revenue to the lowest.

Select **Sort by revenue**.

![Sorting the summary](images/08-sort-rows.jpg)

The settings are:

- **Sort key 1:** `revenue`
- **Direction:** **Descending (Z → A, 9 → 0)**

The row order becomes **West (2951), East (2876), South (1742), North (1565)**.

Click **Add sort key** to sort by more columns. Keys apply from top to bottom, and empty values always stay at the bottom.

## 8. Run and export

Select **Export summary.csv**.

![Export settings and finished run](images/09-run-and-export.jpg)

The settings are:

- **Destination file:** `exports/region_summary.csv`. A relative path uses the project folder. Missing folders are created automatically.
- **File format:** **CSV (comma-separated)**. TSV, JSON records, Excel workbook, and detect-from-extension are also available.
- **Delimiter:** comma.
- **Write this file when I press Run:** checked.

Click **Run** in the top bar (or press Ctrl+Enter). PyMorph runs every step again and writes the file. For the example, it writes four rows to `examples/exports/region_summary.csv` and shows:

- a banner in the preview: `Wrote 4 rows to exports/region_summary.csv.`
- a toast in the bottom corner: `Run complete — wrote 4 rows to exports/region_summary.csv`

The CSV file contains UTF-8 text with a byte order mark:

```csv
region,manager,revenue,units_sold,orders
West,Mei Tanaka,2951,14,6
East,Priya Nair,2876,14,6
South,Diego Alvarez,1742,13,6
North,Amara Okafor,1565,9,6
```

> [!IMPORTANT]
> A preview recalculates the steps for the screen. It never writes export files or database tables. **Run** writes all exports and shows a result for every step.

## 9. More prepare steps

The example uses six prepare steps and two data files. To see every step type, click **Add step**.

![The Add step window](images/10-more-prep-steps.jpg)

| Step | What it does |
| --- | --- |
| **Load a file** | Starts a new connection to a CSV, TSV, text, JSON, XML, Parquet, or Excel file. |
| **Load from database** | Loads a table, view, or read-only SQL query from a saved SQLite, DuckDB, or PostgreSQL connection. |
| **Load from API** | Calls a saved web API connection and reads a JSON, XML, or CSV response. GET requests run in preview and Run; POST, PUT, PATCH, and DELETE requests run only on Run. |
| **Filter rows** | Keeps rows that match one or more conditions. |
| **Choose columns** | Keeps only the columns you check, in the order shown. Use the arrows to reorder kept columns. |
| **Rename columns** | Gives columns clearer names. Leave a field blank to keep the current name. |
| **Add or edit a column** | Adds a calculated column or replaces the values of an existing column. |
| **Sort rows** | Orders rows by one or more columns. |
| **Summarize rows** | Groups rows and calculates totals, counts, averages, and more. |
| **SQL query** | Runs one SELECT query over the previous step. The previous step is a table named `input`. See section 19. |
| **Pivot columns** | Turns the values of one column into new columns. See section 22. |
| **Unpivot columns** | Turns checked columns into a column of old names and a column of values. See section 22. |
| **Join two tables** | Adds columns from an earlier step by matching key columns. |
| **Append rows** | Adds the rows of an earlier step below the rows of the previous step. Line up columns by name, or by position when both tables have the same number of columns. |
| **Remove duplicate rows** | Keeps the first or last occurrence of repeated rows. Compare all columns, or only the columns you check. |
| **Export a file** | Writes the result as CSV, TSV, JSON, Parquet, or Excel when you press Run. Parquet exports can also split rows into folders by column value. See section 21. |
| **Export to database** | Writes the result to a SQLite, DuckDB, or PostgreSQL table when you press Run. A preview never changes the table. Append rows can skip rows whose keys already exist. See section 23. |
| **Send to API** | Sends the result to a saved web API connection as JSON with POST, PUT, or PATCH when you press Run. See section 25. |

The **Add step** window inserts the new step after the step that is selected. Select the step you want to follow first. You can also move a step up or down with the arrows in the inspector.

## 10. Save and reopen the workflow

A project file stores the steps, settings, file paths, saved database connections, and saved API connections. It does not store the row data itself. When you open the project later, PyMorph runs the source files, database steps, and API steps again.

1. Click **Save** in the top bar, or press Ctrl+S.
2. The example project is read-only by design. **Save** opens **Save project as** so you do not overwrite the example.
3. Choose a folder. Use the shortcuts for **Examples**, **Projects**, **App folder**, or **Home**.
4. Enter a file name, for example `regional-sales-report.pymorph`.
5. Click **Save here**.

![Saving the project](images/11-save-project.jpg)

**Open** (Ctrl+O) loads a `.pymorph` file from the same file browser. The `projects` folder inside the app is a good place for your own workflows.

A `.pymorph` file is readable JSON. The fields are `version`, `name`, `description`, `connections`, `api_connections`, and `steps`. Each step has an `id`, a `type`, a `name`, and a `config` object. A database step refers to a saved database connection by its `id`; an API step refers to a saved API connection by its `id` in `api_connections`. Projects saved before API connections were added open without changes and get an empty `api_connections` list.

## 11. Build the workflow from scratch

Use this checklist to rebuild the example in a new project. Click **New**, then **Add your first step**. Add each step while the previous step is selected.

| # | Step name | Step type | Settings | Result |
| --- | --- | --- | --- | --- |
| 1 | Load orders.csv | Load a file | File: `data/orders.csv` | 40 rows × 7 columns |
| 2 | Load regions.csv | Load a file | File: `data/regions.csv` | 4 rows × 3 columns |
| 3 | Join orders with regions | Join two tables | Join with step 2; Left join; previous step `region` = step 2 `region` | 40 rows × 9 columns |
| 4 | Keep paid orders | Filter rows | `status` equals `Paid` | 24 rows × 9 columns |
| 5 | Calculate revenue | Add or edit a column | `revenue` = `round([units] * [unit_price], 2)`; Number | 24 rows × 10 columns |
| 6 | Summarize by region | Summarize rows | Group by `region`, `manager`; Sum `revenue` → `revenue`; Sum `units` → `units_sold`; Count `order_id` → `orders` | 4 rows × 5 columns |
| 7 | Sort by revenue | Sort rows | `revenue`, Descending | 4 rows × 5 columns |
| 8 | Export summary.csv | Export a file | Path `exports/region_summary.csv`; CSV; comma | 4 rows written on Run |

> [!TIP]
> If you start from a new, unsaved project in the app folder, the example file paths are relative to `examples`, not the app folder. Use **Browse** to pick `examples/data/orders.csv` directly, or save the new project in `examples` first.

## 12. Tips and troubleshooting

- **A step shows a red error instead of rows.** Read the message in the preview banner and inspector. Steps that depend on a failed step are skipped until the error is fixed. Correct the setting; the preview updates automatically.
- **A file is not found.** Open the Load file step and check **Data file**. A relative path is resolved from the project folder. Use **Browse** to select the file again.
- **Nothing was written to disk, the database, or the API server.** Previews never write files or database tables. Preview sends GET API requests, but it does not send POST, PUT, PATCH, or DELETE requests; a POST-style API step shows a warning and no rows until you press **Run**. Check **Write this file when I press Run** for a file export, then press **Run**. For a database export or a non-GET API step, press **Run**.
- **Run replaces the export file or table.** Running again overwrites the file at the destination path, and a **Replace table** database export drops and recreates the table. Use **Append rows** to add rows to an existing database table. Change the destination if you need to keep several versions.
- **Excel sheets.** For `.xlsx` and `.xlsm` files, leave **Excel sheet** blank for the first sheet, or type the sheet name. Excel support uses the `openpyxl` package from `requirements.txt`.
- **Parquet files.** Parquet load and export use the `pyarrow` package from `requirements.txt`. See sections 17 and 21.
- **DuckDB files.** DuckDB connections use the `duckdb` package from `requirements.txt`. See sections 13 and 14.
- **The preview stopped at 20,000 rows.** Preview reads at most 20,000 rows from a Parquet source and stops a DuckDB source at 20,000 rows, so the screen stays fast. A warning below the table says so. Press **Run** or use the CLI to use every row. See section 20.
- **You want to undo a mistake.** Press **Undo** (or Ctrl+Z) in the top bar to go back, and **Redo** (or Ctrl+Y, or Ctrl+Shift+Z) to go forward again. See section 24.
- **A password or token is not in the project file.** Enter `${NAME}` in the secret field and set `NAME` in a `.env` file next to the project. See section 26.
- **Run without the browser.** `python app.py run myproject.pymorph` runs every step and writes exports. See section 18.
- **Case in filters.** Clear **Case-sensitive text matching** to treat `Paid` and `paid` as equal.
- **Empty values in math.** `[units] * [unit_price]` is empty when either value is empty. Use `coalesce([column], 0)` or `ifelse([column] is None, 0, [column])` to supply a default.
- **Moving a project.** Relative data paths follow the project folder. If you move a `.pymorph` file without its data folder, the connections break; pick the files again with **Browse**. API connections store a base URL, so they keep working from any folder if the server is reachable.

## 13. Load data from a database (SQLite, DuckDB, and PostgreSQL)

Use a database step when the data lives in a SQLite file, a DuckDB file, or on a PostgreSQL server.

1. Click **Connections** in the top bar, then click **SQLite database**, **DuckDB file**, or **PostgreSQL server**.
2. Enter a connection name. For SQLite, choose the `.db` or `.sqlite` file. For DuckDB, choose the `.duckdb` file. For PostgreSQL, enter the host, port, database, user, password, and SSL mode.
3. Click **Test connection**. A green message shows the server version and how many tables and views are available.
4. Click **Save connection**. The connection is saved in the project. Use **Use** in the list, or add a **Load from database** step and pick the connection there.
5. Choose **Pick a table or view**, then select an item from the list. Or choose **Run a SQL query** and enter one `SELECT` statement (a `WITH ... SELECT` query also works).
6. The preview shows the rows as soon as you pick a table or enter a query. Press the refresh icon in the step header, or press **Run**, to read the database again.

The step is a source, like **Load a file**. Steps below it can filter, join, calculate, summarize, sort, and export the database rows. Each preview and run asks the database again, so the workflow shows current data. PyMorph Studio does not store query results in the project file.

- **Loading is read-only.** Load steps open SQLite and DuckDB files in read-only mode. DuckDB queries can also read Parquet files, for example `SELECT * FROM read_parquet('data/orders.parquet')`. PostgreSQL queries run in a read-only transaction, one statement at a time. A write attempt, or a DuckDB `COPY`, `ATTACH`, `EXPORT`, or multi-statement query, fails with a clear error in a load step. To write rows to a table, add an **Export to database** step; see section 14.
- **Saved with the project.** A connection is saved in the `.pymorph` file and is available to every database step in that project. Moving the project does not copy the database itself.
- **Passwords.** A password typed in the form is saved as text in the project file. To keep it out of the file, enter `${SALES_DB_PASSWORD}` in the password field and set that variable in the environment that starts PyMorph Studio, or in a `.env` file in the project folder. If the variable is missing, the step shows an error that names it. See section 26.
- **Database drivers.** SQLite uses Python's built-in `sqlite3` module. DuckDB uses the `duckdb` package and PostgreSQL uses `psycopg[binary]`; both are listed in `requirements.txt`. If a package is missing, the step shows the install command.
- **Database connections.** Click **Connections** in the top bar to add, test, edit, or delete a SQLite, DuckDB, or PostgreSQL connection. See sections 13 and 14 for the full steps.
- **A database query fails.** Read the error in the preview and inspector. For PostgreSQL, check the host, port, database, user, and password. For SQLite or DuckDB, check that the file exists. **Load from database** steps only read data; they cannot run INSERT, UPDATE, DELETE, or CREATE statements. **Export to database** steps write only when you press **Run**.
- **A database password.** Passwords are stored in the project file unless you enter an environment variable reference such as `${SALES_DB_PASSWORD}` and set that variable before you start PyMorph Studio. PostgreSQL connections need the `psycopg` package from `requirements.txt`.

## 14. Write data to a database table

Use **Export to database** when you want the result of a workflow to become a SQLite, DuckDB, or PostgreSQL table. The step is an output, like **Export a file**. It sits at the end of the workflow and previews the rows from the step above it.

1. Select the last step you want to export, then click **Add step** and choose **Export to database**.
2. Choose a saved connection. If the project has no connection yet, click **New connection** and add a SQLite file, DuckDB file, or PostgreSQL server first. The test connection checks that you can reach the database; the PostgreSQL user also needs permission to create and fill tables.
3. Choose **How to write**:
   - **Replace table**: on Run, PyMorph drops the table if it exists, creates it again with columns from this step, and writes every row.
   - **Append rows**: on Run, PyMorph adds the rows to a table that already exists. The table must have every column in this step.
4. Type a **Table name**. For PostgreSQL and DuckDB, **Schema** is optional; leave it blank to use the default schema (usually `public` for PostgreSQL or `main` for DuckDB). For **Append rows**, type the exact name of an existing table. Table and column names with spaces are allowed.
5. Check the preview. The rows and columns are the same as the step above. The subtitle says `press Run to write table …`, and a warning names the table and says preview does not change the database. **A preview does not connect to write and does not change the database.** You can change filters, columns, and the table name and preview again without touching the table.
6. Press **Run**. PyMorph runs the workflow again and writes every row. The preview banner shows `Wrote N rows to table …`, and the toast shows the table name.

**Replace table column types.** PyMorph chooses a type from the values in each column: whole numbers become integer, decimal numbers become a decimal number column, `true`/`false` become boolean (stored as 0/1 in SQLite), and text or mixed values become text. A column with no values becomes text. If the table has no rows, Run creates an empty table with text columns. Drop, create, and insert run in one transaction, so an error leaves the previous table unchanged.

**Append rows.** All columns in this step must already exist in the target table, with the same name. Extra database columns are allowed if they can be empty or have a default. Running again adds the rows again, so a table can get duplicate rows if you press Run twice. Use **Replace table** first to create the table from this step. To stop duplicates, turn on **Skip rows whose keys already exist** and check the key columns. See section 23.

**Preview versus Run.** Previews and live updates never write to a database. Only the **Run** button writes database tables and files. In preview, a database export step names the table in its warning and subtitle instead of showing a success banner. After Run, the subtitle says `written to table …`, and the banner and toast show the written row count and table name.

**Permissions.** For SQLite and DuckDB, the database file must be writable by the user that starts PyMorph Studio. For PostgreSQL, use a user with `CREATE` and `INSERT` rights (and `DROP` for **Replace table**). A read-only user works for **Load from database** steps but cannot run a database export.

## 15. Load JSON and XML files

Use **Load a file** for JSON and XML data. The file is read when the step previews or runs, and the result is a normal table that you can filter, join, calculate, summarize, and export.

1. Add or select a **Load file** step and pick a `.json` or `.xml` file. The format is detected from the file name; you can also choose **JSON records** or **XML rows** in **File format**.
2. For JSON, set **Records path** if the records are nested. Use dots and list indexes, for example `data.items` or `$.data.items[0].rows`. Leave it blank to use the root, or an object with a single list value such as `{"rows": [...]}`. Turn **Flatten nested objects into dotted columns** on to turn `{"customer": {"name": "Ann"}}` into a `customer.name` column. Lists stay as compact JSON text, for example `["a","b"]`.
3. For XML, set **Row element path** if needed. Use a slash path such as `orders/order` or `//order`; `*` matches any one element name. Leave it blank to use the first element that repeats among its siblings, or the root when nothing repeats. XML namespaces are ignored, so `urn:shop` tags match by local name.
4. Check the preview. XML attributes become columns such as `@id`. Single child elements become dotted columns such as `customer.name`. Repeated child elements stay together as JSON list text, such as `items.item` = `["a","b"]`. A text-only row gets a `value` column; an element with attributes and text gets `@attribute` columns and a `value` column.
5. Snapshots of nested values are kept as text so every row can be displayed and exported without losing detail.

- **Old JSON projects.** A JSON file step saved before these options opens with flatten off and no records path, so it reads the same data as before.
- **Empty or wrong data.** If a records path is missing, points past the end of a list, or selects plain text instead of records, the preview shows a clear error. For XML, a row path that matches no element also shows an error.

## 16. Load from a web API

Use **Load from API** to call a web service and turn its response into rows. The step is a source, like **Load a file**. It can be the first step in a workflow.

### Save and test an API connection

Use **APIs** in the top bar to save REST, Google Sheets, Google BigQuery, and Airtable connections. The **API connections** dialog lists the connections saved with the project and, below them, **Shared connections** that are available to every project.

![API connections dialog with project and shared connections](images/12-api-connections.jpg)

1. Click **APIs** in the top bar, then click **New API connection**.
2. Choose a **Connector**: **REST API**, **Google Sheets**, **Google BigQuery**, or **Airtable**. For **REST API**, enter a **Connection name** and a **Base URL**, such as `https://api.example.com/v1`. The URL must start with `http://` or `https://` and include the host name. Include the base path; each step adds its own path. For the other connectors, see the Google and Airtable sections below.
3. For a REST connection, choose **Authentication**:
   - **No authentication** for public APIs.
   - **Bearer token** to send `Authorization: Bearer <token>`.
   - **Basic auth** to send a user name and password.
   - **API key header** to send a custom header such as `X-API-Key`.
   - Do not put a user name or password in the **Base URL**. Use one of the sign-in settings instead.
4. Add **Extra headers** if the API needs them. Each header has a name and a value. You can add, edit, and remove rows.
5. Set **Timeout (seconds)** from 1 to 120. The default is 30. **Verify TLS certificates** is on by default; turn it off only for a local test server with a self-signed certificate.
6. Click **Test connection**. PyMorph sends a GET request to the base URL. A green message shows the status and content type. If the base URL answers 404 or another 4xx status, the test still reports that the server was reached and reminds you to use a valid path in steps. A 401 or 403 error points to the sign-in details. For a saved REST connection, **Sample request (optional)** lists GET **Load from API** steps that use the connection. Pick one and the button becomes **Test sample request**: PyMorph sends that step's GET request with the values in the form and shows the message, the columns, and the first rows below it. Nothing is written. Pick **None — test the base URL only** to test the base URL again.
7. Click **Save connection**. The connection is saved in the project. Use **Use** in the list, or add a **Load from API** step and pick the connection there. To reuse the connection in other projects, click **Save to shared list**; see Shared API connections below.

### Configure the step

1. Choose a saved **Connection** and a **Method**: GET, POST, PUT, PATCH, or DELETE.
2. Enter a **Path or full URL**. `/orders` is added to the base URL. A full `http://` or `https://` URL calls another host. Leave it blank to call the base URL.
3. Add **Query parameters** if needed. Values can use environment variables, such as `${API_KEY}`. Parameter values are URL-encoded.
4. For POST, PUT, and PATCH, choose a **Body type** (JSON or plain text) and enter the body. JSON is checked before the request is sent. Leave the body blank to send no body. DELETE does not show a body field.
5. Choose **Response format**: **Auto-detect from response**, **JSON**, **XML**, or **CSV**. Auto-detect uses the Content-Type header and the first character of the response.
6. For JSON or XML, set **Records path**. JSON uses a dot/index path such as `data.items`; XML uses a slash row path such as `orders/order`. For JSON, **Flatten nested JSON objects into dotted columns** is on by default. The parsing rules are the same as section 15.
7. Check the preview. GET requests run in preview and Run. POST, PUT, PATCH, and DELETE requests do not run in preview: the step shows a warning and an empty table, and no request is sent to the server. Press **Run** to send the request.
8. For a REST GET step, click **Test with sample read** to send the current settings and see the columns, the row count, and the first rows (up to 5 rows). A sample read sends one request: it keeps the first page parameters for page or offset pagination and stops after one response. Nothing is written. For other methods, the step says that sample read works with GET requests only.

**Preview versus Run.** Preview can read with GET, but it never sends POST, PUT, PATCH, or DELETE requests. Only the **Run** button sends those requests. A preview after editing settings does not create, change, or delete data on the server. When a non-GET step is followed by another step, that next step shows an error in preview because the API step returned no columns; this is expected until you press **Run**.

**Secrets and environment variables.** Tokens, passwords, API key values, extra header values, and query parameter values can contain `${NAME}` references. PyMorph replaces them from the environment of the Python server, or from a `.env` file in the project folder, when a request runs, and reports an error that names the missing variable. Plain values you type in the connection form are stored as text in the `.pymorph` file. See section 26.

**Send a table to an API.** **Load from API** reads data from a web service. To send rows to a web service instead, add a **Send to API** step at the end of the workflow. See section 25.

- **HTTP errors.** A failed request shows the status and URL without query parameters, plus a short excerpt of the response body. Redirects are followed. API responses larger than 16 MB are rejected with a clear message.
- **Saved with the project.** API connections live in `api_connections` in the `.pymorph` file. They are separate from database `connections`. A step refers to one by its `id`.
- **No extra packages.** API calls, JSON, XML, and CSV parsing use only the Python standard library.

### Google Sheets and BigQuery connections

You can read Google Sheets and Google BigQuery through a saved API connection. Both use a Google service account with read-only access by default. No extra packages are needed.

1. In the Google Cloud console, create a service account and a JSON key for it. Enable the Google Sheets API or the BigQuery API for the project.
2. Share the Google Sheet with the service account email (Viewer is enough), or give the service account a BigQuery role that can read the data.
3. In **APIs → New API connection**, choose **Connector**: **Google Sheets** or **Google BigQuery**.
4. Paste the service account key JSON in **Service account key JSON**. To keep the key out of the project file, enter `${GOOGLE_SERVICE_ACCOUNT_JSON}` (or another name) and set that variable to the key JSON or to a path such as `keys/service-account.json`. Keep the key file out of shared folders.

![Google Sheets connection settings with service account key](images/13-google-connection.jpg)

5. Leave **API base URL** blank for Google. Set it only for a proxy or a local test server.
6. Click **Test connection**. PyMorph signs in with the service account and shows the read-only scope, or the write scope when **Allow writes** is on. The access token stays in memory and is reused until shortly before it expires.

![Allow writes in the Google connection editor](images/14-google-allow-writes.jpg)

7. Add a **Load from API** step and choose the connection:
   - **Google Sheets:** enter the **Spreadsheet ID or URL** and a **Range** such as `Sheet1!A1:E`. Leave the range blank to read `A:Z` on the first sheet. The first row becomes the column names. Choose **Unformatted values** to keep numbers and true/false, or **Formatted text** to read values as shown in the sheet.
   - **Google BigQuery:** enter the **Project ID** (leave it blank to use `project_id` from the key), a standard **SQL query**, an optional **Location** such as `US` or `EU`, and **Max rows** (default 10000, up to 1000000). Reading stops at Max rows and shows a warning when more rows exist. Rows are read in pages from BigQuery.
8. Preview and Run both read the data. Errors show the Google message without the key.
9. Use **Test with sample read** in the step to read the current settings and see the columns and row count (up to 5 rows). For Google Sheets, click **Load sheet names** and click a tab to fill the range. For BigQuery, click **Load datasets**, click a dataset, then click **Load tables** and click a table to fill a starter SQL query.

![Google Sheets step with sheet tabs and sample read](images/15-google-sheets-step.jpg)

![BigQuery step with dataset picker and sample read](images/16-bigquery-step.jpg)

**Write to Google Sheets or BigQuery.** Google connections are read-only by default. To send rows from a **Send to API** step, edit the connection and turn on **Allow writes**. The connection then asks Google for the write scope instead of the read-only scope. Preview still never writes; press **Run** to append or update a Sheets range or insert BigQuery rows. The key and access token stay out of errors, workflow docs, history, and bundles. See section 25.

- **Secrets in bundles and docs.** The service account key is treated as a secret. Project bundles blank it unless it is an environment placeholder, and workflow docs do not print it.
- **Live check:** follow [Manual Check: Google Sheets and BigQuery](Manual-Check-Google-Connectors.md) to verify both connectors with a real Google account.

### Airtable connections

You can read Airtable records with a personal access token. No extra packages are needed.

1. In Airtable, create a personal access token with the `data.records:read` scope on the base you want to read. Copy the token.
2. In **APIs → New API connection**, choose **Connector**: **Airtable**, and paste the token in **Personal access token**. To keep it out of the project file, enter `${AIRTABLE_TOKEN}` and set it in your environment or `.env` file.
3. Click **Test connection**. PyMorph checks the token with Airtable.
4. Add a **Load from API** step and choose the connection. Enter the **Base ID or URL** (for example `appAbC123` or the full Airtable URL), the **Table name or ID**, an optional **View**, and **Max rows** (default 1000). If the URL includes a table ID and **Table** is blank, that table is used. Nested fields are stored as compact JSON text.

![Airtable step with sample read](images/17-airtable-step.jpg)

5. Preview and Run both read records. Reading stops at **Max rows** with a warning when more rows exist. The connection is read-only; **Send to API** does not send to Airtable.

### Shared API connections across projects

- In the connection editor, click **Save to shared list** to save a connection in `.pymorph_data/api_connections.json` in the app data folder. Shared connections appear under **Shared connections** in the **API connections** dialog in every project.
- Click **Add to project** next to a shared connection to add a copy to the open project. The project copy shows **From shared connection** in the API connections dialog. Edits saved with **Save connection** change only the project copy; they do not change the shared copy.
- To update a shared connection, edit it under **Shared connections** with the edit button, or open a project copy and make your change, then click **Update shared connection**. A confirm dialog shows that the shared copy changes for all projects; copies already in other projects stay the same until you update them. After you confirm, the shared copy and the open project copy keep the new settings.
- Shared connections must keep sign-in secrets as references: use `${API_TOKEN}`, `${secret:NAME}`, or `${GOOGLE_SERVICE_ACCOUNT_JSON}`. A plain token, password, API key header value, or service account key is rejected with a clear message, so the shared file never holds a secret.

## 17. Read and write Parquet files

Use Parquet as a file format in **Load file** and **Export a file**. Parquet is a columnar file format. It keeps column names and basic types: whole numbers, decimal numbers, true/false, and text. Dates and nested values are stored as text.

1. Add a **Load file** step and pick a `.parquet` file, or choose **Parquet file (.parquet)** in **File format**.
2. The preview shows the columns and rows. You can filter, join, calculate, summarize, sort, and append Parquet rows like any other file.
3. To write Parquet, add **Export a file** after the step, choose **Parquet file (.parquet)** (or use **Detect from file extension** with a `.parquet` path), and press **Run**. Preview never writes the file.

- **Read fewer columns or rows.** For a Parquet file or folder, the **Load file** step shows **Columns to read** and **Row limit**. Type column names separated by commas to read only those columns. Type a number in **Row limit** to keep only the first rows. Leave both blank to read everything.
- **Folders of Parquet files.** Set **Data file** to a folder of `.parquet` files, or click **Choose a Parquet folder**, to load every `.parquet` file below it. Columns are combined in the order they first appear. Folder names such as `region=West` become a `region` column with the value `West`. See section 21.
- **Split a Parquet export into folders.** In **Export a file** with Parquet format, choose a column in **Split into folders by column**. Run writes one folder per value, such as `region=West/part-0001.parquet`. Loading that folder adds the column back. See section 21.
- **DuckDB and Parquet.** A DuckDB connection can also read a Parquet file directly in a SQL query: `SELECT * FROM read_parquet('data/orders.parquet')`. Put the query in a **Load from database** step with a DuckDB connection. A relative path is resolved from the project folder.
- **Package.** Parquet support uses the `pyarrow` package from `requirements.txt`. If it is missing, the step shows the install command.

## 18. Run a project from the command line

Use the command line to run a saved `.pymorph` project without opening the browser. This is useful for a scheduled job or a quick check.

```bash
python app.py run myproject.pymorph
python -m pymorph.cli run myproject.pymorph
```

The `run` word is optional. The CLI runs the project the same way as the **Run** button: every step runs, and export files, database tables, and API requests are written or sent. Relative paths use the folder that holds the project file. Use `--base-dir` to choose a different folder for relative paths:

```bash
python app.py run projects/sales.pymorph --base-dir /data/sales
```

The output lists each step with `OK` or `ERROR`, the row and column counts, and the export target. Notes show preview warnings and row limits. The last line shows `Done:` or `Failed:` with the counts and the elapsed time.

| Exit code | Meaning |
| --- | --- |
| `0` | Every step was OK. |
| `1` | A step failed. Other steps still run so you see every error. Error text also goes to the error output. |
| `2` | The project file or base folder could not be loaded. |

Add `--json` to print the whole run result as JSON, with the same fields as the browser preview: results, rows, warnings, column statistics, and exported items.

**Check API connections before a run.** `pymorph connections test PROJECT` tests every saved API connection in a project and prints `OK` or `FAIL` with the message. Use `--name NAME` to test one connection, `--base-dir DIR` for `.env` files and key paths, and `--json` for JSON output. Use `pymorph connections test --shared` to test the shared connections in `.pymorph_data/api_connections.json` instead; the project path is optional and only sets the base folder. The exit code is 0 when every connection works, 1 when one fails, and 2 for a bad project or option.

```bash
pymorph connections test projects/sales.pymorph
pymorph connections test projects/sales.pymorph --name "Orders API" --json
pymorph connections test --shared --name "Team API"
```

> [!NOTE]
> The CLI uses a preview limit of 10 rows in the JSON output, but always reads and exports every row. It also reads `.env` files in the project folder.

## 19. Add a SQL query step

Use **SQL query** to shape the previous step with SQL. The step runs one `SELECT` query in an in-memory DuckDB engine. The previous step is loaded as a table named `input`.

1. Select the step that holds the rows you want to query, then click **Add step** and choose **SQL query**.
2. Type a query in **SQL query**. For example:

   ```sql
   SELECT region, sum(amount) AS total, count(*) AS orders
   FROM input
   GROUP BY region
   ORDER BY total DESC
   ```

3. Click a column chip below the box to insert that column name at the cursor. Column names with spaces are wrapped in double quotes automatically.
4. Check the preview. Errors show the position and a hint in the preview banner.

- **One SELECT only.** `WITH ... SELECT` and window functions work. `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, and several statements separated by semicolons are rejected.
- **No files or network.** External access is off for the in-memory engine, so a query cannot read files or call `read_csv`. Use **Load from database** with a DuckDB or SQLite connection for SQL on saved data.
- **Package.** The SQL step uses the `duckdb` package from `requirements.txt`.

## 20. Preview large Parquet and DuckDB sources

Preview keeps the screen fast on large sources. A **Load file** step for Parquet reads at most the first 20,000 rows in preview. A **Load from database** step on a DuckDB connection also stops at 20,000 rows in preview. A warning below the table says how many rows preview read.

- **Run uses every row.** Press **Run**, or use the CLI, to read and export the whole source. The warning goes away after Run.
- **Row limit on Parquet.** The **Row limit** setting on a Parquet step is different: it keeps only the first N rows in preview and Run. The warning says `Row limit kept the first N rows of this Parquet source`. Leave it blank to read every row.
- **Preview rows on screen.** Use the buttons at the right side of the table footer to show 250, 500, 1,000, or 2,000 rows in the preview. Changing this only changes the screen; the step still calculates every row.

## 21. Load a Parquet folder and split Parquet exports

### Load a folder

A Parquet source can be one file or a folder.

1. Add or select a **Load file** step and click **Choose a Parquet folder**, or type the folder path in **Data file** and choose **Parquet file (.parquet)**.
2. PyMorph reads every `.parquet` file below the folder, including subfolders. Folders whose names start with a dot are skipped.
3. Columns are combined in the order they first appear. A file that does not have a column gets an empty value in that column.
4. Folder names of the form `key=value`, such as `region=West`, become a column named `key` with the value `value`. Folder values are URL-decoded, so `region=New%20York` becomes `New York`. If a file already has a column with that name, the file column is used and the folder value is not added.
5. Use **Columns to read** to read only some columns, such as `id, region`. Use **Row limit** to keep only the first rows. A column name that does not exist shows an error with the available columns.

### Split an export into folders

When you export Parquet, you can split the rows into one folder per value of a column.

1. Add an **Export a file** step after the rows you want to write, choose **Parquet file (.parquet)**, and type a folder path in **Destination file**, for example `exports/by_region`.
2. Choose a column in **Split into folders by column**. Leave it as **Do not split (write one file)** to write one `.parquet` file.
3. Press **Run**. PyMorph writes files such as `exports/by_region/region=West/part-0001.parquet`. The split column is stored in the folder name and is not repeated inside the part files.
4. Load the folder with a **Load file** step to read the rows again; the `region` column is added back from the folder names.

- **Special values.** Empty values go to `__HIVE_DEFAULT_PARTITION__`; empty text goes to `__EMPTY__`. Values with slashes or spaces are cleaned for folder names.
- **Replace on Run.** Each Run replaces the whole export folder, so folders for values that are no longer present are removed.
- **Errors.** Splitting needs Parquet format and at least one column besides the split column. If the destination path is an existing file, PyMorph shows an error.

## 22. Pivot and unpivot columns

### Pivot columns

**Pivot columns** turns the values of one column into new columns.

1. Select the step before the table you want to change, click **Add step**, and choose **Pivot columns**.
2. Check the columns to keep as rows under **Keep these columns as rows**. Leave all unchecked to pivot the whole table into one row.
3. Choose the column whose values become new columns, the column with the values to fill, and how to summarize repeats: sum, average, count, minimum, maximum, and more.
4. Check the preview. For example, rows with `region`, `product`, and `amount` become one row per region with a column for each product.

A blank or empty value becomes a column named `(empty)`. When two values make the same label, the second one gets a suffix such as `_2`. If a new column has the same name as a row key, it also gets a suffix. A column with more than 500 distinct values shows an error; choose a column with fewer values.

### Unpivot columns

**Unpivot columns** does the reverse: it turns checked columns into two columns, one with the old column name and one with the value.

1. Add an **Unpivot columns** step after the table.
2. Check the columns to keep as they are under **Keep these columns**.
3. Check the columns to unpivot under **Columns to unpivot**. Each kept row is repeated once for every column you unpivot.
4. Change the names of the two new columns if you like. The defaults are `variable` for the old column names and `value` for the values.
5. A column cannot be in both lists, and the new names must be different from each other and from kept columns. The preview explains any problem.

## 23. Skip rows that already exist when appending

**Export to database** in **Append rows** mode can skip rows that are already in the table, so running the same workflow twice does not add duplicates.

1. Add or select an **Export to database** step and choose **Append rows**.
2. Turn on **Skip rows whose keys already exist**.
3. Check one or more key columns. A row is skipped when every key column matches a row that is already in the table. A key that repeats inside this step is also skipped after the first row.
4. Press **Run**. The run result and the export count show only the rows that were added.

- **Preview never changes the table.** The preview warning says `add rows to table … and skip rows whose keys already exist`. Only **Run** reads the existing keys and adds new rows.
- **Works with SQLite, DuckDB, and PostgreSQL.**
- **Errors.** Skipping needs **Append rows** mode and at least one key column. A key column that is not in the current data shows an error with the available columns. If the previous step changes and drops a key column, check the key columns again.

## 24. Column summary, more preview rows, undo and redo

- **Column summary.** Below the data preview, click **Column summary** to see one line per column: type (`number`, `text`, `true/false`, `empty`, `mixed`), empty count, distinct count, minimum, and maximum. Open or close it at any time. It uses all rows of the step, not only the rows on screen.
- **More preview rows.** In the table footer, click **250**, **500**, **1,000**, or **2,000** to change how many rows are shown. The default is 250. This changes only the screen; exports and the step result still use every row.
- **Undo and redo.** Click the curved arrow buttons in the top bar, or press Ctrl+Z to undo and Ctrl+Y (or Ctrl+Shift+Z) to redo. PyMorph saves a snapshot after each change, so you can step back through step edits, added and removed steps, and connection changes. When the cursor is in a text box, Ctrl+Z edits the text in that box as usual. Opening a project or pressing Save clears the undo history. The history keeps the last 60 changes for the current session.

## 25. Send a table to an API

Use **Send to API** to send the rows of the previous step to a web service as JSON, or to write rows to Google Sheets or Google BigQuery. The step is an output, like **Export a file**. It sits at the end of the workflow.

Steps 2 to 4 below apply to REST connections. For Google Sheets and Google BigQuery connections, see Send to Google Sheets or BigQuery below the REST steps.

1. Select the last step and click **Add step**, then choose **Send to API**. If the project has no API connection yet, the API connection window opens first.
2. For a REST connection, choose the saved **Connection** and a **Method**: **POST** to send new data, **PUT** to replace data, or **PATCH** to update data. GET and DELETE are not available for sending.
3. For a REST connection, enter a **Path or full URL** and optional **Query parameters**, the same way as **Load from API**.
4. For a REST connection, leave **Wrap rows in a JSON field** blank to send a JSON list of objects, one object per row. Enter a name such as `rows` to send `{"rows": [...]}`.
5. Check the preview. It shows the rows, the target, and a warning that **Preview does not send the table**. No request is sent in preview.
6. Press **Run**. PyMorph sends every row with the connection sign-in details, extra headers, TLS check, and timeout. The banner shows `Sent N rows to …`.

- **JSON values.** Numbers stay numbers, `true`/`false` stay booleans, and empty values become `null`. Dates and other values are sent as text.
- **Errors.** A failed request shows the HTTP status, the URL without query parameters, and a short excerpt of the response. A missing connection or a bad method is shown before any request is sent.
- **Secrets.** The connection token, headers, and parameter values can use `${NAME}` references from the environment or a `.env` file. See section 26.

### Send to Google Sheets or BigQuery

A **Send to API** step also accepts a Google Sheets or Google BigQuery connection when **Allow writes** is on. Preview never sends; only **Run**, the command line, or a scheduled run writes.

1. Edit the Google connection in **APIs** and tick **Allow writes**. Click **Test connection**: the message shows the write scope.
2. Add or select a **Send to API** step and choose the Google connection. Google connections with Allow writes off are marked read-only.
3. For **Google Sheets**, enter the **Spreadsheet ID or URL** and the **Range**. Choose **Append rows** to add rows after the last row in the range (for example `Orders!A:D`), or **Update range** to write the column header row first and then the rows into the range (for example `Orders!A1:D`). Tick **Include column header row when appending** to write the column header row first on an append; it is off by default. Choose **Raw values** or **User-entered values** (formulas and formats).

![Send to Google Sheets step with Append rows](images/18-send-to-google-sheets.jpg)

4. For **Google BigQuery**, enter an optional **Project ID** and the **Dataset and table** as `dataset.table` or `project.dataset.table`. The table must already exist and the service account needs insert access (for example the **BigQuery Data Editor** role). Each row is sent with a stable `insertId` made from the target table, the row number, and the row values, so a retry does not add the same row twice. BigQuery keeps these IDs for a short dedupe window only; see the notes below.

![Send to BigQuery step with Dataset and table](images/19-send-to-bigquery.jpg)

5. Set **Timeout (seconds)**, **Retries**, and **Retry backoff (seconds)** as needed, then check the preview. Press **Run** to send the rows. The result shows the rows sent.

- **Scopes:** reads use the Google read-only scope. Writes use the Google Sheets `spreadsheets` scope or the BigQuery `bigquery.insertdata` scope. The access token and service account key stay out of errors, history, workflow docs, and bundles.
- **Empty tables:** appending with no rows or inserting no rows into BigQuery stops with a clear error, unless **Include column header row when appending** is on: then an empty append writes only the column header row and sends 0 rows. Updating a Sheets range with an empty table writes only the column header row.
- **Retries and duplicates:** each BigQuery row carries a stable `insertId`. A retry after a timeout or an HTTP 429/5xx error sends the same `insertId`, so BigQuery can drop the duplicate row. BigQuery keeps these IDs for a short dedupe window only: a retry or a repeated run in that window can have identical rows dropped as duplicates. After the window, a repeated run adds the same rows again.
- **Check data first:** add a **Check data** step before **Send to API**. If a check fails, PyMorph skips the send step and writes no rows.
- **Airtable** connections are read-only. Choose a REST or Google connection for **Send to API**.

## 26. Keep secrets in a `.env` file

A `.env` file keeps passwords and tokens out of the `.pymorph` project file. It is a plain text file named `.env` with one `NAME=value` pair per line.

```text
SALES_DB_PASSWORD=my secret password
export API_TOKEN="token-from-the-api"
API_KEY=abc123
```

1. Put the `.env` file in the project folder, next to the `.pymorph` file. A `.env` file in the PyMorph Studio app folder also works.
2. In a database connection, API connection, API step, or **Send to API** step, type the reference in place of the secret, for example `${SALES_DB_PASSWORD}` or `${API_TOKEN}`. You can use a reference inside a longer value, such as `Bearer ${API_TOKEN}`.
3. Run or preview the step. PyMorph replaces each reference with the value before it connects or sends a request.

- **Edit from the app.** Click **Secrets** in the top bar, edit the **Project .env file** box, and click **Save .env**. The file is saved as plain text in the project folder. Save the project first so it has a folder.
- **Order of lookup.** A variable set in the environment that starts PyMorph Studio wins. Next is the `.env` file in the project folder, then the `.env` file in the app folder.
- **File syntax.** Blank lines and lines that start with `#` are ignored. A leading `export ` is allowed. Values can be in single or double quotes; use quotes when the value has spaces or `#`. Double-quoted values understand `\n` and `\t`.
- **Missing variable.** The step shows `Environment variable NAME is not set. Set it in your environment or in a .env file in the project folder before this step runs.`
- **Keep it out of source control.** `.env` files are listed in `.gitignore`, so they are not committed by accident. Share the values with your team in another safe way.
- **Changes are picked up.** When you edit `.env`, the next preview or run uses the new value without restarting the app.

```bash
# .env is ignored by git; a project still refers to it only by variable name
python app.py run projects/sales.pymorph
```

## 27. Project parameters

Project parameters are named values that you can use in many step settings and change for each run without editing the steps.

1. In the left sidebar footer, click **Project overview** (next to **Save as…**). The right panel shows the project overview. Select any step in the list to return to step settings.
2. In **Project parameters**, click **Add parameter**. Enter a name (letters, numbers, and underscores only, such as `region`), an optional default value, and an optional description. Click the trash icon to remove a parameter.
3. In any step setting, connection setting, API setting, or SQL query, type `${name}`, for example `${region}` in a filter value, `data/${region}.csv` in a file path, `exports/${region}_report.csv` in an export path, or `WHERE region = '${region}'` in a query.
4. Leave a default value to run without typing anything. A parameter with an empty default must be given a value before the run.
5. Press **Run**. A **Run workflow** window asks for a value for every parameter. The values apply to that run only and are not saved to the project. Press Enter in a field or click **Run** to start.
6. From the terminal, set values with `--param` (repeat it for more than one):

```bash
python app.py run projects/sales.pymorph --param region=West --param out=east_report
```

- **Only project parameters are replaced.** `${name}` is replaced only when `name` is a parameter in the project. Other references such as `${API_TOKEN}` stay as they are for the `.env` lookup in section 26.
- **Unknown names are errors.** `--param nope=1` stops with `Unknown parameter 'nope'`.
- **Errors in the project.** Parameter names must start with a letter or underscore, use only letters, numbers, and underscores, and be unique. The project checks these rules when it is saved or loaded.

## 28. Check data before exports

The **Check data** step is a data quality gate. It passes the table through unchanged when every rule passes. If a rule fails, the step shows an error, the steps below it are skipped, and no exports run.

1. Select the step that produces the data to check, click **Add step**, and choose **Check data** under **CHECK**.
2. A new check starts with one **Row count** rule. Click **Add a check rule** to add more rules, and the trash icon to remove a rule.
3. Choose a **Rule type**:
   - **Row count** — compare the number of rows with **is at least**, **is more than**, **is at most**, **is fewer than**, or **is exactly** a whole number.
   - **No empty values** — pick a column. Empty text and `null` fail the rule.
   - **Unique values** — tick one or more columns. A row fails when its combination of values already appeared in an earlier row.
   - **Allowed values only** — pick a column and type the allowed values separated by commas. Values are compared without case. Empty cells are ignored here; add a **No empty values** rule to reject them.
4. Preview the step. The preview shows the rows and rules run in preview too, so a failing rule is visible before you press Run. The error starts with `Check failed:` and shows the first failing row or the count of bad values.
5. Put the check above export, database export, and Send to API steps so a failed check blocks every output.

- **First failure wins.** Rules run from top to bottom and the first failing rule is reported.
- **Fix data or loosen rules.** Edit the earlier steps, or change the rule values, until the check passes.

## 29. Run history and a simple schedule

**Run history** keeps the last 50 runs for each saved project. Open it with the **History** button in the top bar.

**Run dashboard.** Click **Dashboard** in the top bar to see every saved project in one screen. Each row shows the last run, its status (**OK**, **Failed**, or **Never run**), and the next scheduled run. Failed last runs come first, with the error text. The screen lists recent projects, projects with run history or a saved schedule, and `.pymorph` files in the `projects/` folder. Click **Open** to open a project. The counters at the top show the number of projects, failed last runs, and enabled schedules, plus the headless scheduler state.

1. Save the project first. Run history and schedules need a saved `.pymorph` file.
2. Press **Run** in the app, run the project from the command line, or let a schedule run it. Each finished run adds an entry with its time, trigger (**Run button**, **Command line**, or **Schedule**), status, step count, duration, exported items, parameter values, and error messages.
3. Click **History** to see the newest runs first. Click **Refresh** to load newer entries. History is stored in `.pymorph_data/runs.json` in the app folder (set `PYMORPH_DATA_DIR` to keep it elsewhere). It is not added to git.
4. Click **Run** on a project that has parameters and the values used for that run appear as chips in its history entry.
5. From the terminal, use `--no-history` to skip recording a run: `python app.py run project.pymorph --no-history`.

### Schedule while the app is open

1. Open **History** and find **Schedule while the app is open**.
2. Tick **Run this saved project on a timer**.
3. Choose the **Schedule** mode:
   - **Interval:** set **Every (minutes)** from 1 to 10080 (7 days). The next run is that many minutes after you save.
   - **Daily:** set **Time of day** (24-hour `HH:MM`) and **Time zone**. The project runs at that local time each day.
   - **Weekly:** set **Time of day**, tick the **Weekdays** (Monday to Sunday), and choose **Time zone**. The project runs on those days each week.
   - **Time zone:** enter an IANA name such as `UTC`, `Europe/London`, or `America/New_York` (default `UTC`). Daily and weekly runs use the zone's wall clock and handle daylight saving changes. The next run is the next matching wall-clock time.
4. Set the schedule options you need:
   - **Run parameters:** each project parameter has an input. A scheduled run uses these values, so one saved project can run for different regions or limits on different schedules. Leave a value empty to use the parameter default. Unknown parameter names are rejected.
   - **Alert on failure (optional):** enter an `http://` or `https://` address for a JSON, Slack, or Teams webhook. When a scheduled run fails, PyMorph sends a POST with `event: "run-failed"`, the project name and path, trigger, error text, step errors, parameter values, and finish time. The header `X-PyMorph-Event` is the event name. A failed webhook is recorded in History as `Alert failed: ...` and does not change the run result.
   - **Alert delivery:** choose **JSON webhook** (default), **Slack**, **Teams**, or **Email**. Slack sends `{"text": "..."}`. Teams sends a MessageCard with `summary` and `sections`. Email sends a short message to **Alert email** through the SMTP server in the `PYMORPH_SMTP_*` settings (see [section 41](#41-operations-schedules-alerts-services-docker-ci-portable-builds-and-checks)).
   - **Alert on success:** tick to send the same kind of alert when a scheduled run succeeds (`event: "run-succeeded"`). Leave it off to alert only on failure.
   - **Alert retries:** 0 to 5 (default 2). Network errors, HTTP 429, and HTTP 5xx are retried with backoff. A numeric `Retry-After` header is honored up to 30 seconds.
   - **Send test alert:** click **Send test alert** to send one test message to the target in the form, with the chosen delivery and retries. It does not run the project or save the schedule. JSON, Slack, and Teams get `event: "test"`; email sends the subject `PyMorph Studio alert: test - <project>`. The result shows next to the button.
   - **If scheduled runs were missed:** choose **Skip missed runs** or **Run once after a missed run** (the default). A slot is missed when it is overdue by at least one full period (the interval, one day, or one week). Skip advances the next run without running or adding history. Run once starts a single catch-up run, then waits for the next period.
5. **Upcoming** shows the next five run times in your local time. Click **Save schedule**.
6. The timer starts while PyMorph Studio is running and checks for due projects every few seconds. A scheduled run uses the **saved** project file, writes exports, database tables, and API requests just like the Run button, and adds a **Schedule** entry to the history. History shows the parameters used and any alert result.
7. Untick the box and click **Save schedule** to stop the timer.
8. To run the same saved schedule without the app window, start `pymorph schedule run` (see below). While it runs, **History** shows **Runs without the app: on** and the app timer pauses so the two do not run the same schedule.

### Schedules without the app: headless scheduler, Windows Task Scheduler, or cron

The in-app timer works only while the app is open. Use the **headless scheduler** to run the saved schedules in `.pymorph_data/schedules.json` without the app or the web server:

```bash
pymorph schedule run            # keep checking for due schedules every 2 seconds
pymorph schedule run --once     # run due schedules one time and exit
pymorph schedule status         # show "Runs without the app: on/off" and enabled schedules
```

The headless scheduler uses the same saved schedules, project run lock, run guard, run history, and alerts as the app. It holds a scheduler lock, so the app shows **Runs without the app: on** and pauses its own timer; a second headless scheduler exits with an error. Use the same `PYMORPH_DATA_DIR` as the app. On Linux, use the sample service `deploy/pymorph-scheduler.service`; see [deploy/README.md](../deploy/README.md).

For a single project at a set time, you can also ask Windows Task Scheduler, systemd, or cron to start the command-line runner. The command exits with code 0 when every step is OK and 1 when a step fails.

To get an alert from a command-line run, add alert flags:

- `--alert-webhook URL` with `--alert-format json` (default), `slack`, or `teams`.
- `--alert-email ADDRESS` with `--alert-format email` (or without `--alert-format`).
- `--alert-retries N` sets 0 to 5 extra tries (default 2).
- `--alert-on-success` sends the alert for a good run too. Without it, alerts go only on failure.

The alert body matches a schedule alert, with `"trigger": "cli"`. The CLI sends the alert after the run and its history entry. An alert error prints one line to stderr and does not change the exit code: 0 for a good run, 1 for a failed run, 2 for a bad project or option. Example:

```bash
pymorph run projects/sales.pymorph --alert-webhook https://example.test/hook --alert-format slack --alert-on-success
```

- **Live check:** follow [Manual Check: Live Alerts](Manual-Check-Live-Alerts.md) to check real webhook and email alerts from a Task Scheduler or systemd timer run.

Windows Task Scheduler:

1. Open **Task Scheduler** and click **Create Task**.
2. On **Triggers**, add a trigger such as **Daily** at 07:00.
3. On **Actions**, add **Start a program**. Program: `C:\path\to\pymorph-studio\.venv\Scripts\pymorph.exe` (after `pip install .`) or `python.exe`. Arguments: `run "C:\path\to\project\sales.pymorph"` (add `--param name=value` if needed, and `--alert-webhook URL` or `--alert-email ADDRESS` for alerts). Start in: the project folder that contains the `.env` file.
4. On **General**, select **Run whether user is logged on or not**. Set **Start in** to the project folder so relative paths and `.env` load correctly. Select **Run with highest privileges** only when the job needs access to a protected folder or service.
5. Save the task. Right-click it and choose **Run** once to test. The full recipe is in [deploy/README.md](../deploy/README.md).

cron (macOS and Linux):

```cron
0 7 * * * cd /path/to/project && /path/to/pymorph-studio/.venv/bin/pymorph run /path/to/project/sales.pymorph --no-history >> /path/to/project/cron.log 2>&1
```

- **Keep the project saved.** Changes you have not saved in the editor are not seen by scheduled runs.
- **Parameters.** A scheduled run uses the values saved with the schedule, then the project defaults. A required parameter without a default or saved value makes the scheduled run fail with a clear error in the history.
- **Prefer one scheduler.** Use the headless scheduler, the in-app timer, or a system scheduler for the same project, not more than one.
- **systemd and Docker.** For Linux, sample service and timer files live in `deploy/` (`pymorph-web.service`, `pymorph-scheduler.service`, `pymorph-run.service`, `pymorph-run.timer`). See [section 41](#41-operations-schedules-alerts-services-docker-ci-portable-builds-and-checks) and [deploy/README.md](../deploy/README.md).

## 30. Incremental loads with a saved watermark

An incremental load keeps only rows that are newer than the last value seen in a "watermark" column, such as `updated_at` or `id`. This avoids loading the same rows again.

1. Select a **Load file** or **Load from database** step.
2. Under **Incremental load**, enter a **Watermark column** name, for example `updated_at` or `id`. Leave it blank to keep loading every row.
3. Optionally enter a **First value**, such as `2026-01-01` or `1000`, to use before any Run has saved a value. Leave it blank to load all rows on the first Run.
4. Preview. Preview uses the saved watermark (or the first value) but never changes it. The step warns with `Incremental load kept N of M rows newer than …` when a watermark is active.
5. Press **Run**. After every step succeeds, the newest value in the column is saved to `.pymorph_state.json` in the project folder and the next Run starts after that value.
6. Press **Run** again. Only newer rows pass through the source step; the rest of the workflow runs on that smaller table.

- **Numbers and text compare naturally.** Whole numbers and decimals compare as numbers. Text values such as ISO dates compare as text; use a sortable format like `yyyy-MM-dd` or `yyyy-MM-dd HH:mm:ss`.
- **Empty values are skipped.** A row with an empty watermark cell is not loaded as "newer".
- **State is committed only after success.** If any step fails, the saved watermark does not change, so the next run tries the same rows again.
- **Per step and per project.** Each source step keeps its own watermark keyed by the project file path and step id. If you change the watermark column, the old value is ignored and the first value (or all rows) is used.
- **Deleting the state.** Delete `.pymorph_state.json` from the project folder to load all rows again on the next Run.

## 31. Split and merge columns

### Split a column into parts

1. Add **Split column** after the step with the text to split.
2. Choose the **Column to split**, and enter a **Delimiter** such as `,`, `;`, `|`, or `\t` for a tab.
3. Tick **Keep the original column** if you want to keep it next to the new columns. Tick **Remove spaces around each part** (on by default) to trim each part.
4. Preview. Parts become new columns named `column_1`, `column_2`, and so on, placed where the original column was. Rows with fewer parts leave the extra columns empty; empty cells produce empty new columns. Names are made unique if a column already has that name.

### Merge columns into one

1. Add **Merge columns** after the step with the columns to join.
2. Tick the columns to merge in the **Columns to merge** list. Values join in the order they appear in the table; empty values are skipped.
3. Enter a **Separator** (default is a space; clear it to join with nothing between values).
4. Enter a **Merged column name**. If a column with that name exists, it is replaced in place; otherwise a new column is added.
5. Leave **Keep the original columns** unchecked to replace the merged columns with the merged result. Tick it to keep them and add the merged column at the end.

## 32. Format dates, Top N rows

### Format dates

1. Add **Format dates** after the step with the date column.
2. Choose the **Date column**.
3. Leave **Input format** blank to detect common formats such as `2026-03-05`, `2026/03/05`, `05.03.2026`, `2026-03-05 14:30:00`, and ISO date-time text. Enter a format to be exact, using the tokens `yyyy` (year), `yy` (two-digit year), `MM` (month), `dd` (day), `HH` (hour), `mm` (minute), and `ss` (second), for example `dd/MM/yyyy HH:mm:ss`.
4. Enter an **Output format** such as `yyyy-MM-dd` (the default), `dd/MM/yyyy`, or `yyyy-MM-dd HH:mm:ss`.
5. Leave **Write result to** blank to replace the date column. Type a new name to add a formatted column.
6. Preview. Empty cells stay empty. A value that cannot be read as a date stops the step with the row number and the text, for example `Data row 2: 'not a date' in column 'day' is not a date.`

### Top N rows

1. Add **Top N rows** after the step to rank.
2. Enter **Rows to keep** (default 10).
3. Choose the **Rank by column** and the **Direction**: **Top — highest values first** or **Bottom — lowest values first**.
4. Optionally tick one or more **Groups** columns to keep the top N rows inside each group, such as the top 3 orders per region. Leave all unchecked for the whole table.
5. Preview. Kept rows stay in their original table order. Empty values rank last in both directions; ties keep the earlier row first.

## 33. Larger CSV previews

Preview reads at most 20,000 rows from CSV and TSV sources, matching Parquet and DuckDB sources. The step shows the warning `Preview read the first 20,000 rows of this CSV source. Press Run to use all 20,005 rows.` Press **Run** to process every row and write full exports.

- The 250 / 500 / 1000 / 2000 chips above the preview change how many rows are shown in the table, not how many rows are read for the steps.
- A workflow Preview never writes files, changes database tables, or sends API requests.

## 34. Copy, paste, and drag steps

- **Drag to reorder.** Drag a step in the left sidebar or a card in the Workflow diagram and drop it before or after another step. A line shows where it will land. The order changes, the preview updates, and Undo (Ctrl+Z) puts it back.
- **Copy a step.** Select a step and click the clipboard icon in the step header, or press **Ctrl+C** (Cmd+C on macOS) when no text is selected and you are not typing in a field.
- **Paste a step.** Select the step you want to insert after and click **Paste** under the sidebar step list (or press **Ctrl+V** / Cmd+V). The copy is inserted after the selected step and named `… copy`. If no step is selected, it is added at the end. The clipboard keeps the step when you open another project, so you can copy steps between projects.

## 35. Install as a command and start with one click

PyMorph Studio can be installed as the `pymorph` command. For the full steps for each system (Python setup, virtual environment, install, check, and start scripts), see [Install PyMorph Studio on Windows, macOS, and Linux](#install-pymorph-studio-on-windows-macos-and-linux). In short, from the project folder:

```bash
python -m venv .venv
source .venv/bin/activate           # macOS and Linux
.venv\Scripts\activate              # Windows Command Prompt
.\.venv\Scripts\Activate.ps1        # Windows PowerShell
python -m pip install .
pymorph --version                   # prints PyMorph Studio 0.6.0
pymorph                             # start the browser app on http://127.0.0.1:3000
pymorph --port 3001 --no-browser    # another port, do not open a browser
pymorph run projects/sales.pymorph --param region=West
pymorph run projects/sales.pymorph --alert-webhook https://example.test/hook --alert-format slack --alert-retries 2
pymorph test                        # syntax checks and regression tests
```

- **One-click start scripts.** In a source checkout, double-click `start-pymorph.bat` on Windows, `start-pymorph.command` on macOS, or run `./start-pymorph.sh` on macOS or Linux. Each script uses `.venv/bin/python` (or `.venv\Scripts\python.exe`) when it exists, otherwise Python on the PATH, and starts `app.py`.
- **Installed files.** The wheel puts the browser files and examples under `share/pymorph` next to the Python environment. Set `PYMORPH_HOME` to point at a folder with your own `static/` and `examples/` if needed.
- **Run from the source folder.** `python app.py` and `python app.py run …` work the same way as before.

## 36. Run the regression checks (`pymorph test`)

Run the self-test after every change to keep the platform stable:

```bash
pymorph test            # or: python app.py test
pymorph test -v         # show every test name
```

`pymorph test` runs three checks and returns exit code 0 only when all pass:

1. A Python syntax check of every file in the `pymorph` package.
2. A JavaScript syntax check of `static/app.js` with Node.js, when `node` is installed (skipped with a note when it is not).
3. The full `unittest` regression suite in `tests/`.

What the regression suite protects:

- **Golden demo snapshot** (`tests/test_regression.py`). Runs a clean copy of the example project and compares every step result and the exported CSV with `tests/golden/demo_preview.json`. If you change engine behavior on purpose, update the snapshot once with `PYMORPH_UPDATE_GOLDEN=1 python -m unittest tests.test_regression` and review the diff.
- **Step registry guards.** Every step type must have an executor, a default name, a type card, an add-dialog entry, a step name, an icon, and a settings renderer. Adding a new step type without the matching browser pieces fails the suite.
- **Feature tests per area.** Parameters, Check data, history and schedule, incremental loads, split/merge/date/Top N, the CSV preview cap, packaging and start scripts, live PostgreSQL tests (when `pgserver` is installed; see `requirements-dev.txt`), and API endpoints each have their own test file.
- **Endpoint smoke test.** The local server must still serve the app, the state, a preview, and the step type list.

Install the test extra to include live PostgreSQL tests: `pip install -e ".[test]"` (or `pip install -r requirements-dev.txt`). Without `pgserver` those tests are skipped with a clear message; all other tests still run.

## 37. Tutorial projects: practice each feature

Eight saved tutorial projects live in `examples/tutorials/`. Each one highlights a different group of features, and each one works offline. Open **Tutorial-Projects.md** in this folder for the full how-to guide: step-by-step instructions, expected rows, Run outputs, exercises, a feature-by-feature how-to review, and troubleshooting.

| # | Project | What it highlights |
| --- | --- | --- |
| Tutorial 01 | `01_sales_report.pymorph` | CSV connections, Join, Filter, calculated column, Summarize, Choose columns, Rename columns, Sort, CSV export |
| Tutorial 02 | `02_clean_and_check.pymorph` | Excel input, Split column, Merge columns, Rename, Format dates, Remove duplicate rows, Top N per group, Check data |
| Tutorial 03 | `03_parameters_and_pivot.pymorph` | Project parameters in a filter and an export path, the Run prompt, Pivot columns, Unpivot columns, Check data |
| Tutorial 04 | `04_batches_sql_parquet.pymorph` | Append rows, Remove duplicate rows, SQL query, Parquet source, CSV and Parquet exports, Parquet folder export |
| Tutorial 05 | `05_files_formats_sqlite.pymorph` | XML and JSON sources, SQLite load, two Joins, Excel/JSON/TSV exports, Export to database (Replace table) |
| Tutorial 06 | `06_incremental_topn.pymorph` | Incremental load with a saved watermark, Remove duplicate rows (Keep last), Top N per group, Check data, `.pymorph_state.json` |
| Tutorial 07 | `07_api_load_send.pymorph` | API connection, Load from API (GET), Send to API (POST), Check data, a local test API (`examples/tutorials/mock_api.py`) |
| Tutorial 08 | `08_text_dates_ranking.pymorph` | Clean text, Regex extract, Date math, Fill empty values, Rank rows, Running total, Check data, CSV export, Plugin step |

Open a project: click **Open**, click **Examples**, open the `tutorials` folder, select the project, and click **Open project**. Project 07 also needs its local test API: run `python examples/tutorials/mock_api.py` in a terminal first and leave it open.

Every step type appears in at least one tutorial project (30 types across the eight projects). The feature-by-feature how-to in [Tutorial-Projects.md](Tutorial-Projects.md#feature-by-feature-how-to-review) covers every step and workspace feature, including history, schedules, alerts, incremental state, preview caps, undo/redo, copy/paste/drag, `.env` secrets, the command line, packaging, backups, preview diff, workflow groups, Help, plugin steps, fuzzy dedupe, stronger checks, the Secrets key store, project bundles, and the regression checks.

Run a tutorial project from the terminal:

```bash
python app.py run examples/tutorials/01_sales_report.pymorph
python app.py run examples/tutorials/03_parameters_and_pivot.pymorph --param region=East --param min_units=2
```

The regression suite includes `tests/test_tutorial_projects.py`. It previews every tutorial project on a temporary copy, runs it with exports, checks the rows and files, checks the SQLite table and the local mock API, and confirms that all step types are covered. Rebuild the projects and data after a change with `python tutorial_build/build_tutorial_projects.py`.

## 38. Text, regex, dates, fill, rank, and running totals

These six steps live in **Add step → TRANSFORM**. Each one keeps the input column order unless it adds a new target column. Empty cells stay empty unless the step says otherwise. A bad setting or value shows a clear `Data row N: ...` error.

### Clean text

1. Add **Clean text** after the table you want to clean.
2. Tick the **Columns** to clean. Leave all boxes clear to clean every column.
3. Choose the options: **Trim spaces** (on by default), **Collapse spaces** (runs of spaces and tabs become one space), **Case** (none, lower, upper, or title), and optional **Find** and **Replace** text. Replace is literal text, not a pattern.
4. Preview. Only text values change; numbers, true/false values, and empty cells stay as they are.

### Extract with regex

1. Add **Regex extract** and choose the **Column** with the text.
2. Enter a regular expression such as `^ORD-(\d+)$`. Turn on **Ignore case** when needed.
3. Enter the **Group** number: `0` is the whole match, `1` is the first bracketed part, and so on. The default is `1`.
4. Enter a **Target column** (default `<column>_match`). Rows with no match get an empty value. A bad pattern or a group that does not exist stops the step with a clear error.

### Date math

1. Add **Date math** and choose the date **Column**.
2. Choose the **Mode**:
   - **Shift:** add or subtract time. Set **Unit** (days, weeks, months, or years) and **Amount**. A negative amount subtracts. Months and years use calendar math and clamp the end of a month (31 January plus one month becomes 28 or 29 February). Dates print as `yyyy-MM-dd`; date-time values keep their time part.
   - **Difference:** set the **Other column**. The step returns whole days as `column` minus `other_column` (it can be negative).
3. Enter a **Target column**. Leave it empty to replace the date column in Shift mode; in Difference mode the default is `<column>_diff_days`.
4. Empty cells stay empty. A text value that is not a date stops the step with `Data row N: ...`.

### Fill empty values

1. Add **Fill empty values**. Tick **Columns** to fill, or leave all clear for every column.
2. Choose the **Method**:
   - **Value:** fill empty cells with the text in **Value**.
   - **Column:** copy the same-row value from **Source column** when the source is not empty.
   - **Forward:** carry the last non-empty value down the column.
   - **Backward:** carry the next non-empty value up the column.
3. Preview. A value counts as empty when it is blank or only spaces.

### Rank rows

1. Add **Rank rows**. Choose **Mode**: Row number, Rank (1, 1, 3), or Dense rank (1, 1, 2).
2. Choose the **Column** to rank by (optional for Row number, which then uses the current row order), **Direction** (highest first is the default), and optional **Group by** columns. Ranks restart in each group.
3. Enter the **Target column** (default `rank`). Rows stay in their original order. Empty values sort last. Equal values tie in Rank and Dense rank.

### Running total

1. Add **Running total**, choose the number **Column**, and optional **Group by** columns.
2. Enter the **Target column** (default `<column>_running`). Rows stay in the original order. The sum resets in each group. Empty and non-number values count as 0 for the sum.

**Try it:** open Tutorial 08 to see all six steps in one workflow.

## 39. Workspace tools: draft, backups, run guard, preview tools, groups, and Help

### Autosave draft and project backups

- While you edit, the browser saves a draft of unsaved changes in local storage. If you reload the page or close the tab before saving, a banner shows **Unsaved draft from ...** with **Restore draft** and **Discard**. Restore brings the draft back as unsaved changes. Discard removes it. Saving, opening another project, or starting a new project clears the draft.
- Every save of an existing project keeps up to five earlier copies in a `.pymorph_backups/` folder next to the `.pymorph` file. Names look like `sales.20261224-101112-123456.pymorph.bak`. Saving unchanged content does not add a copy.
- To restore a copy, open **Project overview** and find **Backups**. Each copy shows its time and size. Click **Restore**, confirm, and the backup replaces the current project file. The page reloads the project from that copy.
- The backup folder is ignored by git. Copy it with your project if you move the project to another computer.

### Run guard, run lock, and progress

- **Run guard:** before a real Run starts, the app checks the current preview for steps with errors. If any step failed, a dialog lists the problems and asks **Run anyway**. This protects you from a run with an error, but still lets you run after checking. A required parameter with no value stops the Run prompt with a message before the run starts.
- **Run lock:** only one run can be active for the same project at a time. This covers the Run button, `pymorph run`, and scheduled runs. A second attempt shows a message with the lock owner and start time. Lock files live in `.pymorph_data/locks/`. A lock is treated as stale when its process no longer exists or after `PYMORPH_LOCK_STALE_SECONDS` (default 6 hours, 21600 seconds).
- **Run progress:** while a real run works, a progress bar above the workflow shows `Running step N of M: step name` with a percent. The app polls `/api/run-progress`. For the command line, add `--progress` to print each step to standard error:

  ```bash
  pymorph run examples/tutorials/01_sales_report.pymorph --progress
  ```

### Preview tools

- **Sort:** click a column header in the data preview to sort rows. Click again to flip direction. Numbers sort as numbers; empty cells stay last. An arrow in the header shows the active column and direction. Sorting changes only what you see on screen.
- **Copy cells:** click a preview cell to select it. Shift+click another cell to select a rectangle. Press Ctrl+C (Cmd+C on macOS) or click **Copy cells**. The cells copy as tab-separated text, ready to paste into a spreadsheet. Press Escape to clear the selection.
- **Export preview CSV:** click **Export CSV** to download the rows you see now (after filter and sort) as `preview-<step name>.csv`.
- **Failing check rows:** when a Check data step fails, the preview still shows the table that was checked. Rows named in the error are highlighted in red, and the error banner lists `Failing row(s): ...`. Fix the data or the rule and preview again.
- **Compare steps (diff):** select a step and click **Compare** in the preview toolbar. Choose **From step** (the previous step by default) and **To step** (the selected step), then click **Compare steps**. The dialog shows rows before and after, how many rows were added, removed, or changed, added and removed columns, changed cells (row, column, before, after), and sample added or removed rows. If nothing changed it says `No changes between these steps.` Compare works on up to 1,000 preview rows per step and shows a note when the preview was cut short.

### Expression validation and autocomplete

1. Add or select **Add or edit a column** and type in the expression box.
2. Under the box a status line appears after a short pause. It says `Expression is valid.` or shows the error text from the parser.
3. Autocomplete helps you type:
   - Type `[` (or `[` plus letters) to see matching column names. Click one or press Tab to insert it as `[Column Name]`.
   - Type letters to see matching function names. Click one or press Tab to insert `name(`.
   - Press Escape to hide the list.
4. The function help and the column buttons below the box still work.

### Turn a step off and on

1. Select a step and click the toggle in the inspector header: **Step is on** or **Step is off**. You can also see an `Off` badge on the workflow card and a dimmed entry in the sidebar.
2. An off step is skipped during preview and Run. It passes the table from the step above to the steps below. An off step never writes an export, database table, or API request. Its preview shows status `Off` and the passed-through rows when there are any.
3. Click the toggle again to turn the step back on. The project file stores `"disabled": true` only for off steps.

### Step search, workflow groups, and notes

- **Search:** type in **Search steps** at the top of the sidebar. The list filters by step name, type, and summary. Clear the box to see all steps. If nothing matches, `No steps match.` appears.
- **Groups:** open **Project overview** and find **Workflow groups**. Click **Add group**, enter a name, choose **From step** and **To step** (the steps in between are included), pick a color, and click **Create group**. A group appears as a color box on the workflow canvas and as a header in the sidebar. Click the collapse button to hide its steps; the canvas shows one summary card with the hidden count, and the sidebar shows how many steps are hidden. Click again to expand. **Delete group** removes the box; it does not delete steps. A step can be in one group at a time; adding it to a new group moves it.
- **Notes:** click **Add note** above the workflow. A note card appears with a text box. Type your note; it saves in the project file with the steps. Click the trash icon to delete a note.
- Groups and notes are saved in the `.pymorph` file and travel with the project.

### Templates, recent projects, keyboard reorder, and duplicate

- **Templates:** click **New** in the top bar. Pick **Blank project**, **CSV clean and export**, or **Regional sales summary**. The two starter workflows use `examples/data/orders.csv`, show a clean 5-step flow, and preview right away when run from the app folder. Change the file path if you save the project in another folder.
- **Recent projects:** click **Open**. Above the file list, **Recent projects** shows the last ten saved or opened projects. Click one to open it directly. The list lives in `.pymorph_data/recent.json`; missing files are removed. Opening, saving, and restoring a backup update the list.
- **Keyboard reorder:** select a step, then press Alt+Arrow Up or Alt+Arrow Down. The step moves one place and stays selected. This works when no dialog is open and the cursor is not in a text field.
- **Duplicate step:** select a step and click the duplicate button in the inspector header (or use the existing copy and paste actions). The copy is placed right after the original and named `... copy`.

### Help and What's new

Click **Help** in the top bar to open a panel with four tabs:

- **This project:** the project name, description or instructions, parameters, and a list of steps with summaries. Use this tab to read the instructions saved in a tutorial project.
- **Tutorial:** the full main tutorial.
- **Tutorial projects:** the tutorial projects guide.
- **What's new:** the `CHANGELOG.md` page for the current version (`0.6.0`).

Markdown headings, lists, tables, code blocks, and links render as readable text. The Help panel does not run scripts or raw HTML.

## 40. More connectors: pagination, MySQL, SQL Server, S3, and SFTP

### Page through REST API results

1. Select **Load from API** (or add one) and use the **GET** method.
2. In **Pagination**, choose **Page** or **Offset**. The other fields appear when pagination is on:
   - **Page:** **Page parameter** (default `page`), **First page** (default `1`), **Page size parameter** (default `page_size`), **Page size** (default `100`), and **Max pages** (default `50`).
   - **Offset:** **Offset parameter** (default `offset`), **Page size parameter**, **Page size**, and **Max pages**. The first offset is `0`.
3. Preview or Run. PyMorph reads page after page and joins the rows in order. Columns are the union of columns seen on the pages, in first-seen order; missing columns get empty cells. It stops when a page is empty or has fewer rows than the page size (without asking for an extra page), or after **Max pages** pages. If it stops at the limit while the last page was full, the step shows a warning.
4. Pagination works with GET requests only. Another method with pagination on stops with a clear error.
5. To try pagination locally, start the mock API (`python examples/tutorials/mock_api.py`) and load `http://127.0.0.1:8765/paged_orders` with the token `demo-token`, page size `5`, and a page or offset mode. It returns 12 orders in three pages.

### Request timeout, retries, and resume

- **Timeout (seconds):** 1 to 120. The default is the connection's timeout. This covers Load from API and Send to API.
- **Retries:** 0 to 5 (default 0). PyMorph retries HTTP 429, 500, 502, 503, and 504 responses and connection or timeout errors. Other 4xx errors and certificate errors are not retried.
- **Retry backoff (seconds):** 0 to 10 (default 0.5). Each wait doubles (0.5, 1, 2, ...) and stops at 10 seconds. A numeric `Retry-After` header is used when present and capped at 30 seconds.
- **Resume:** turn on **Resume from where the last Run stopped** for a paginated GET load. After each full page, PyMorph saves the next page or offset under `api-resume::<project>::<step>` in `.pymorph_state.json`. The next Run with the same request continues from that page. A finished load clears the saved progress. Preview reads saved progress but never writes it. A different request signature starts from the first page.

Preview still never sends POST requests. Retry and timeout values are checked before any network call.

### MySQL and SQL Server connections

The **Connections** editor includes **MySQL** and **SQL Server** next to SQLite, DuckDB, and PostgreSQL.

| Kind | Driver package | Default port | Connection fields |
| --- | --- | ---: | --- |
| MySQL | `pymysql` | 3306 | Host, Port, Database, User, Password |
| SQL Server | `pyodbc` | 1433 | Host, Port, Database, User, Password, Schema (default `dbo`), optional Driver |

- Install the driver package when you need it: `python -m pip install pymysql` or `python -m pip install pyodbc`. Or install the extras: `python -m pip install ".[mysql]"`, `python -m pip install ".[sqlserver]"`.
- Without the driver package, **Test connection** and the steps show a message with the install command.
- SQL Server on Windows also needs a configured ODBC driver (for example `ODBC Driver 18 for SQL Server`). Enter its name in **Driver** when the default does not match.
- Load, test, list tables, and export (Replace table, Append rows, including skip-existing keys, and Update or insert rows) work the same way as the other database kinds. Loading runs read-only. A live MySQL or SQL Server service is needed for real data work. The default test suite uses fake drivers. CI has a `live-databases` job that runs the live MySQL and SQL Server tests against service containers. `tests/test_live_services.py` runs opt-in live MySQL and SQL Server tests when `PYMORPH_TEST_MYSQL_HOST`, `PYMORPH_TEST_MYSQL_DATABASE`, and `PYMORPH_TEST_MYSQL_USER` (or `PYMORPH_TEST_SQLSERVER_...` in the same way) are set; `_PORT`, `_PASSWORD`, and `_DRIVER` are optional.

### S3 and SFTP source files

- **S3:** in a **Load a file** step, enter a path such as `s3://my-bucket/folder/orders.csv`. Install `boto3` first: `python -m pip install boto3` (or `python -m pip install ".[cloud]"`). PyMorph uses the normal AWS credential chain: environment variables, shared credentials file, or an instance role.
- **SFTP:** enter a path such as `sftp://user@server.example.com:22/data/orders.csv`. Install `paramiko`: `python -m pip install paramiko`. Set the password in `PYMORPH_SFTP_PASSWORD` or set `PYMORPH_SFTP_KEY` to the path of a private key file in the environment or the project `.env` file. Do not put a password in the `sftp://` URL. Keep secrets out of the project file.
- The file type comes from the file extension, just like a local path: CSV, TSV, JSON, XML, Parquet, or Excel. Preview caps and warnings work the same way.
- **Export to S3 or SFTP:** in an **Export a file** step, enter a path such as `s3://my-bucket/folder/orders.csv` or `sftp://user@server.example.com:22/data/orders.csv`. Use the same `boto3` or `paramiko` package and the same `PYMORPH_SFTP_PASSWORD` or `PYMORPH_SFTP_KEY` setting as loading. Missing SFTP folders are created. The file format comes from the extension. **Split by column** works for local folders only; a remote path with split-by-column stops with a clear error. Preview does not upload; press Run to upload.
- Without the optional package, the source or export step shows a message with the pip install command. The default unit tests use fake S3 and SFTP modules. `tests/test_live_services.py` also checks real `boto3` against a local `moto` S3 server and real `paramiko` against a local SFTP server when those packages are installed (`python -m pip install ".[dev]"`). A real bucket or SSH server is still needed for your own data.

### Google Sheets and BigQuery

- **Add a Google connection:** in **APIs → New API connection**, choose **Connector**: **Google Sheets** or **Google BigQuery**. Enter the service account key JSON or an environment placeholder such as `${GOOGLE_SERVICE_ACCOUNT_JSON}`. See section 16 for the setup steps.
- **Google Sheets:** in a **Load from API** step, enter the spreadsheet ID or full URL and a range such as `Sheet1!A1:E`. The first row becomes column names. Choose unformatted values or formatted text.
- **Google BigQuery:** in a **Load from API** step, enter the project ID (optional), a standard SQL query, an optional location, and Max rows. Rows are read in pages and converted to numbers, true/false, and text. Results that pass Max rows show a warning.
- **Read-only and secrets:** both connectors request read-only access by default. Turn on **Allow writes** to send rows from a **Send to API** step (see section 25). Use **Test with sample read** and the sheet, dataset, and table pickers to check settings before a run. The key and access token stay out of errors, workflow docs, history, and project bundles (the key is blanked in bundles unless it is an environment placeholder). Local tests in `tests/test_google_connectors.py` use a fake Google server, so no Google account is needed to run them.

### Large file safety

- **CSV and Parquet previews:** preview reads at most 20,000 rows and tells you when it stops early. Parquet preview reads 4,096-row batches and stops at the cap instead of loading the whole file. Run reads all rows.
- **Memory limit warning:** set `PYMORPH_MEMORY_LIMIT_MB` to a number of megabytes (default 2048). When the process memory use is above that limit, the last step of a run and the run warnings show `Memory use is N MB, above the PYMORPH_MEMORY_LIMIT_MB limit of ... MB.` Use it as an early warning to filter rows, select fewer columns, or split a large input.
- **Run progress:** for a long Run, watch the progress bar or use `pymorph run --progress`.

## 41. Operations: schedules, alerts, services, Docker, CI, portable builds, and checks

### Schedules and failure alerts

- Schedule fields and behavior are covered in [section 29](#29-run-history-and-a-simple-schedule): interval, daily, and weekly modes, time zone, the next five run times, per-schedule parameter values, alert delivery, and missed-run policy.
- A scheduled run is also protected by the project run lock, so a schedule and a manual Run cannot write exports at the same time.
- **Alert delivery:** **JSON webhook** (default), **Slack**, **Teams**, or **Email**. Slack sends `{"text": "..."}`. Teams sends a MessageCard with `summary` and `sections[0].text`. Email sends a short message to **Alert email** through the SMTP server in these environment variables:

  | Variable | Meaning |
  | --- | --- |
  | `PYMORPH_SMTP_HOST` | SMTP server name (required for email alerts) |
  | `PYMORPH_SMTP_PORT` | Port (default `587`) |
  | `PYMORPH_SMTP_USER` | User name, when the server needs login |
  | `PYMORPH_SMTP_PASSWORD` | Password, when the server needs login |
  | `PYMORPH_SMTP_FROM` | Sender address (default is the user name) |
  | `PYMORPH_SMTP_TLS` | `starttls` (default), `ssl`, or `none` |

  Put these in the environment that starts PyMorph Studio, not in the project file.
- **Alert on success** is off by default. Turn it on to send `event: "run-succeeded"` alerts too.
- **Retries:** each alert tries 0 to 5 extra times (default 2) on network errors, HTTP 429, and HTTP 5xx, with backoff. A numeric `Retry-After` header is honored up to 30 seconds. History stores the final alert result.
- **Test the alert target:** click **Send test alert** in the schedule block before you rely on it. It uses the values in the form (saved or not), sends `event: "test"` with the header `X-PyMorph-Event: test`, honors **Retries**, and does not run the project, change History, or save the schedule.
- **Command-line alerts:** `pymorph run` takes the same alert targets: `--alert-webhook URL`, `--alert-email ADDRESS`, `--alert-format json|slack|teams|email`, `--alert-retries N`, and `--alert-on-success`. Alerts go on failure by default. The alert is sent after the run and history entry with `"trigger": "cli"`. An alert error prints one line to stderr and does not change the exit code. The webhook URL, email address, and SMTP password are not printed or saved to history.
- The webhook gets a POST with the `X-PyMorph-Event: run-failed` header for the default JSON format. Example body:

  ```json
  {
    "event": "run-failed",
    "project": "/path/to/sales.pymorph",
    "project_name": "Sales report",
    "trigger": "schedule",
    "error": "Check failed: ...",
    "errors": [{"step_id": "chk", "name": "Check data", "error": "Check failed: ..."}],
    "params": {"region": "West"},
    "finished_at": "2026-12-24T07:00:03Z"
  }
  ```

### Service guides

The complete recipes and sample files are in [deploy/README.md](../deploy/README.md).

**Windows Task Scheduler:**

1. Open Task Scheduler and click **Create Task**.
2. On **General**, name the task and select **Run whether user is logged on or not**. Select **Run with highest privileges** only if the job needs protected files.
3. On **Triggers**, add a daily or other schedule.
4. On **Actions**, start `C:\path\to\pymorph-studio\.venv\Scripts\pymorph.exe` with arguments `run "C:\path\to\project\sales.pymorph"` and **Start in** set to the project folder.
5. On **Settings**, select **Do not start a new instance**. Save and run the task once to test it.

**systemd (Linux):**

- Web app service: copy `deploy/pymorph-web.service` to `/etc/systemd/system/` or `~/.config/systemd/user/`, edit the paths, then run `systemctl daemon-reload` and `systemctl enable --now pymorph-web` (add `--user` for a user service).
- Scheduled project: copy `deploy/pymorph-run.service` and `deploy/pymorph-run.timer`, edit `WorkingDirectory`, `ExecStart`, and `OnCalendar`, then run `systemctl --user daemon-reload` and `systemctl --user enable --now pymorph-run.timer`. Use `journalctl --user -u pymorph-run.service` to read the log.
- The timer sample uses `Persistent=true`, so a missed run starts once after the computer turns on again. That matches the **Run once after a missed run** policy.

**cron (macOS and Linux):** see [section 29](#29-run-history-and-a-simple-schedule).

### Docker

A `Dockerfile` at the repo root builds the app on `python:3.12-slim` and starts it on port 3000:

```bash
docker build -t pymorph-studio .
docker run -d --name pymorph-studio -p 3000:3000 \
  -v "$PWD/projects:/app/projects" \
  -v "$PWD/.pymorph_data:/app/.pymorph_data" \
  pymorph-studio
```

Open `http://127.0.0.1:3000`. The image runs `pymorph --host 0.0.0.0 --port 3000 --no-browser`, has a health check on `/api/health`, and runs as a non-root user. Mount `/app/projects` for saved projects and `/app/.pymorph_data` to keep history, schedules, and locks after the container is recreated. To run one project and exit, use `docker run --rm -v "$PWD/projects:/app/projects" pymorph-studio pymorph run /app/projects/sales.pymorph`.

To include optional packages in the image, pass the `PYMORPH_EXTRAS` build argument:

```bash
docker build --build-arg PYMORPH_EXTRAS=cloud,mysql,secrets -t pymorph-studio:extras .
```

`PYMORPH_EXTRAS` takes a comma-separated list of the extras from `pyproject.toml`: `cloud` (S3 and SFTP: `boto3`, `paramiko`), `mysql` (`pymysql`), `sqlserver` (`pyodbc`), and `secrets` (`keyring`). Use `all` to include every extra. SQL Server also needs the Microsoft ODBC Driver for SQL Server in the image. The image can also run the headless scheduler: `docker run -d --name pymorph-scheduler -v "$PWD/.pymorph_data:/app/.pymorph_data" pymorph-studio pymorph schedule run`.

### CI test matrix

`.github/workflows/ci.yml` runs on every push and pull request. It tests a matrix of three systems (`ubuntu-latest`, `windows-latest`, `macos-15-intel`) and four Python versions (3.10, 3.11, 3.12, 3.13). Each job installs the package, checks `pymorph --version`, `pymorph --check --port 3987`, and `pymorph verify`, checks the browser script syntax with Node.js, checks the start scripts with `bash -n` on macOS and Linux, and runs `pymorph test` (including the browser checks when Playwright and Chromium are available, and the local S3/SFTP live protocol tests when `boto3`, `paramiko`, and `moto` are installed).

Two more jobs show quality results on every pull request: `browser` runs `tests.test_browser_ui` and `tests.test_browser_followups` with Playwright and fails if a test skips, and `performance` runs `tests.test_performance` against the time baseline in `tests/performance_baseline.json`.

The workflow also has a `live-databases` job on `ubuntu-latest`. It starts MySQL 8.4 and SQL Server 2022 service containers, installs `pymysql`, `pyodbc`, and the Microsoft ODBC Driver 18, and runs `tests/test_live_services.py` with the `PYMORPH_TEST_MYSQL_*` and `PYMORPH_TEST_SQLSERVER_*` variables. The job fails when either live database test is skipped. CI cannot be run on this computer; the workflow file is checked by the test suite and the same commands run locally.

### Release workflow and optional signing

`.github/workflows/release.yml` runs when you push a tag that starts with `v` (for example `v0.6.0`) or when you start it by hand. It has four jobs:

1. **build-bundles** builds the PyInstaller app on Ubuntu, Windows, and macOS, runs `pymorph verify` on each unpacked bundle, and uploads `pymorph-studio-linux.tar.gz`, `pymorph-studio-windows.zip`, and `pymorph-studio-macos.zip`.
2. **docker** builds the root `Dockerfile`, runs `pymorph verify` in the image and a start check on `/api/health`, and pushes it to `ghcr.io/<owner>/<repo>` with the tag name and `latest` on tag pushes. It uses the workflow `GITHUB_TOKEN`.
3. **live-databases** runs the MySQL and SQL Server live tests against service containers, as in CI. The release starts only when this job passes.
4. **release** creates a GitHub Release for the tag and attaches the three bundles. The release notes record the live MySQL and SQL Server result, list the Docker image name, and remind you to check signing.

Signing is optional. Add these repository secrets to sign the builds:

| Secret | Use |
| --- | --- |
| `WINDOWS_CERT_PFX_BASE64` | Base64 text of a code-signing `.pfx` file |
| `WINDOWS_CERT_PASSWORD` | Password for the `.pfx` file |
| `MACOS_CERT_P12_BASE64` | Base64 text of a `.p12` Developer ID certificate |
| `MACOS_CERT_PASSWORD` | Password for the `.p12` file |
| `MACOS_SIGN_IDENTITY` | Certificate name for `codesign`, for example `Developer ID Application: Your Name (TEAMID)` |
| `MACOS_NOTARY_APPLE_ID`, `MACOS_NOTARY_TEAM_ID`, `MACOS_NOTARY_PASSWORD` | Apple notarization values for `notarytool` |

Without these secrets, the bundles are built unsigned and the workflow still succeeds. Windows SmartScreen and macOS Gatekeeper may show a warning for unsigned bundles.

### Portable builds and one-click installers

The `packaging/` folder has a PyInstaller spec and build script. It produces a one-folder app that includes Python, the app files, examples, tutorials, and `CHANGELOG.md`:

```bash
python -m pip install .
python -m pip install pyinstaller
python packaging/build_executable.py --clean
```

The result is `dist/pymorph-studio/pymorph-studio` (`pymorph-studio.exe` on Windows). Build on each operating system you support. To include optional packages, install the matching extra and pass `--extras`, for example `python -m pip install ".[cloud]"` then `python packaging/build_executable.py --clean --extras cloud`. Values: `cloud` (S3 and SFTP), `mysql`, `sqlserver`, `secrets`, or `all`. The build is not code-signed by default; Windows SmartScreen and macOS Gatekeeper may warn until you sign it. The release workflow can sign the bundles when signing secrets are set; see [Release workflow and optional signing](#release-workflow-and-optional-signing). More notes are in [packaging/README.md](../packaging/README.md). Users who run the bundled app do not install Python. See also the installer and start-script notes in [section 35](#35-install-as-a-command-and-start-with-one-click).

### Check the install with `pymorph --check`

```bash
pymorph --check
pymorph --check --port 3001
```

`pymorph --check` runs four checks and prints one line per check:

| Check | What it tests |
| --- | --- |
| Python | Python 3.10 or newer |
| Packages | `openpyxl`, `psycopg`, `pyarrow`, and `duckdb` import correctly |
| Write access | PyMorph can create a temp file in its data folder (`.pymorph_data` or `PYMORPH_DATA_DIR`) |
| Port | The port (default 3000) is free on the host |

It exits with code 0 when every check passes and 1 when a check fails. Fix the failed item and run it again.

### Check a bundle or Docker image with `pymorph verify`

```bash
./pymorph-studio/pymorph-studio verify      # bundle on macOS or Linux
pymorph-studio.exe verify                   # bundle on Windows
docker run --rm IMAGE pymorph verify        # Docker image
pymorph verify                              # source install
```

`pymorph verify` checks the app that is running it. It tests Python and the required packages, write access in a temporary folder, app files (interface, demo project, tutorial, and changelog), the local server on a free loopback port (health route, page, script, and demo preview), and a small CSV workflow with an export. It uses temporary folders and does not open the browser or touch saved projects. It prints `[OK]` or `[FAIL]` for each check and exits 0 when every check passes. The release workflow runs `pymorph verify` on each unpacked bundle and on the Docker image before it publishes them. A manual run on `main` on 27 December 2026 passed `verify` on the Linux, Windows, and macOS bundles and on the Docker image, and the Docker start check passed.

### Automated browser tests and performance tests

- **Browser tests:** `tests/test_browser_ui.py` starts a temporary copy of the app and drives the real pages with Playwright: open the demo, preview steps, use preview tools, compare steps, edit expressions, manage groups and notes, restore drafts, check Help, and run templates. `tests/test_browser_followups.py` covers the newer screens and accessibility checks: Secrets, schedule recurrence and alerts, bundles, workflow guide export, backup Compare, canvas zoom and multi-select, new step settings, focus trap, and high contrast. Install the tools with `python -m pip install playwright` and `python -m playwright install chromium`. When Playwright or Chromium is missing, the tests skip with a message. Shared test helpers live in `tests/support.py`. The `browser` CI job runs both files on every push and pull request and fails if a test skips.
- **Performance tests:** `tests/test_performance.py` uses large generated CSV and Parquet files to check that previews stay capped, parsing stays fast, SQL and aggregates work on many rows, and Parquet preview streaming returns the cap. The time limits and row counts are in `tests/performance_baseline.json` and are generous so slower computers still pass. Each test prints its measured time, and the `performance` CI job runs the file on every push and pull request.
- **Start scripts:** `start-pymorph.bat`, `start-pymorph.command`, and `start-pymorph.sh` start `app.py` from the project folder. They check `.venv` first and do not install packages.
- Run everything with `pymorph test`.

## 42. Reliability, secrets, bundles, and history tools

### Daily and weekly schedules with time zones

The in-app schedule now has three modes. Open **History** and look at **Schedule while the app is open**. The same saved schedule can run without the app with `pymorph schedule run`. When the headless scheduler is active, **History** shows **Runs without the app: on** and the app timer pauses.

1. Tick **Run this saved project on a timer**.
2. In **Schedule**, choose **Interval**, **Daily**, or **Weekly**.
   - **Interval:** set **Every (minutes)**. The run starts that many minutes after you save.
   - **Daily:** set **Time of day** (`HH:MM`, 24-hour clock) and **Time zone**. The run starts at that time each day.
   - **Weekly:** set **Time of day**, tick the **Weekdays** (Monday to Sunday), and choose **Time zone**. The run starts on those days each week.
3. **Time zone** takes an IANA name such as `UTC`, `Europe/London`, or `America/New_York`. Daily and weekly runs use the zone's wall clock and handle daylight saving changes. The next run is the next matching local time.
4. **Upcoming** lists the next five run times. Save the schedule.
5. Missed runs still follow **If scheduled runs were missed**. For daily and weekly runs, one missed period is one day or one week. **Run once after a missed run** starts one catch-up run; **Skip missed runs** only moves the timer forward.
6. The schedule is stored in `.pymorph_data/schedules.json`. Old schedules without a mode still load as **Interval**.

### Alert delivery: JSON webhook, Slack, Teams, and email

In the same schedule block:

1. Enter an `http://` or `https://` address in **Alert webhook** for JSON, Slack, or Teams, or enter **Alert email** for email.
2. Choose **Alert delivery**: **JSON webhook** (default), **Slack**, **Teams**, or **Email**.
   - **JSON webhook** sends the full event object with `X-PyMorph-Event: run-failed` (or `run-succeeded`).
   - **Slack** sends `{"text": "..."}` with a short summary.
   - **Teams** sends a MessageCard with `summary` and `sections[0].text`.
   - **Email** sends a short message through SMTP. Set these environment variables where PyMorph starts (not in the project file): `PYMORPH_SMTP_HOST`, `PYMORPH_SMTP_PORT` (default 587), `PYMORPH_SMTP_USER`, `PYMORPH_SMTP_PASSWORD`, `PYMORPH_SMTP_FROM` (default is the user name), and `PYMORPH_SMTP_TLS` (`starttls` default, `ssl`, or `none`).
3. Tick **Alert on success** to also send the alert when the run succeeds. It is off by default.
4. Set **Alert retries** from 0 to 5 (default 2). A network error, HTTP 429, or HTTP 5xx response is retried with backoff. A numeric `Retry-After` header is honored up to 30 seconds.
5. Click **Send test alert** to check the target with the settings in the form. It sends one test message and does not save the schedule or run the project.
6. Save the schedule. History shows the alert result. An alert error does not change the run result.

### Secrets key store

Use **Secrets** in the top bar to keep passwords and tokens outside project files and `.env` files.

1. Click **Secrets**. The dialog shows the current backend: **OS key store** or **Local secret file**.
2. Enter a name (letters, numbers, and `_`, starting with a letter or `_`) and a value. Click **Save secret**. The value is stored and then cleared from the box. The screen lists names and status only; it never shows a stored value.
3. To update a secret, save the same name again. To remove it, click **Delete**.
4. In a connection password, API token, header, query value, or API body, use `${secret:NAME}`. PyMorph reads the value from the secret store at the moment of the request. `${keyring:NAME}` is an alias. Plain `${NAME}` still reads the environment and `.env` files as before.
5. A missing secret stops the step with `Secret NAME is not set. Add it in Secrets.`
6. The same dialog has a **Project .env file** section to edit the `.env` file in the project folder. Those values are plain text in that folder. **Save .env** applies them to the next preview or run.

Stored files:

- With the optional `keyring` package, values go to the operating system key store under the service name `pymorph-studio`. Install it with `python -m pip install ".[secrets]"` or `python -m pip install keyring`.
- Without a usable OS key store, values go to `secrets.local.json` in the data folder (`.pymorph_data` or `PYMORPH_DATA_DIR`) with owner-only permissions. The name list is in `secrets.json` and holds no values.
- Set `PYMORPH_SECRET_BACKEND=local` or `os` to force one backend.
- Project bundles and workflow documentation never include secret values. Exported bundles blank literal secret fields; `${...}` references stay as references.

### Export bundle and Import bundle

A project bundle is a zip with the project file, its local data files, and a manifest.

1. Save the project. Open **Project overview**.
2. Click **Export bundle**. Leave **Destination folder** empty to write `<project>-bundle.zip` next to the project, or choose a folder. Click **Export bundle** again.
3. The zip holds `manifest.json`, `project.pymorph`, and the project's data and plugin files. The project copy has literal secret values blanked, and URL passwords and secret query values are masked. `.env`, hidden folders, `exports` folders, and files over 50 MB are left out. The limits are 500 files and 200 MB total. The result shows skipped files in the warnings list.
4. To restore a bundle, click **Import bundle**. Enter the bundle path (or use **Browse**) and a destination folder. Click **Import bundle**. PyMorph checks for unsafe paths and unpacked sizes, then opens the imported project.
5. If the destination folder already has files, PyMorph uses a subfolder named after the bundle. Existing files are never overwritten. After import, enter any secrets again with the Secrets screen or `${secret:NAME}`.

### Compare a saved backup (Backup Compare)

1. Open **Project overview** and find **Backups**.
2. Click **Compare** next to a backup. PyMorph shows what changed between that backup and the current saved project: project details and parameters, connections and API connections, and steps added, removed, or changed with field and setting changes. Secret values, URL passwords, and secret query values are shown as `***`.
3. Click **Restore** in the compare dialog (or **Restore** in the backup row) to put the backup back. Restoring saves the project file and keeps a backup of the version you replaced.

### Workflow docs export

1. Open **Project overview** and click **Export workflow docs**.
2. Optionally enter an output path. Leave it empty to write `<project>-workflow.md` next to the project.
3. The Markdown file lists the name, description, instructions, parameters, database connections, API connections, steps with type, state, group, settings, step references, groups, and canvas notes. Passwords, tokens, URL passwords, and secret query values are masked as `***`.

## 43. Data quality, plugins, accessibility, and release tools

### API timeout, retries, and resume

In **Load from API**:

1. Open **Advanced request settings**. Set **Timeout (seconds)** (1 to 120), **Retries** (0 to 5), and **Retry backoff (seconds)** (0 to 10). PyMorph retries HTTP 429, 500, 502, 503, and 504 and connection errors with backoff. It honors a numeric `Retry-After` header up to 30 seconds. Other 4xx responses and certificate errors are not retried.
2. For a paginated GET load, tick **Resume from where the last Run stopped**. After each full page, the next page or offset is saved in `.pymorph_state.json`. The next Run with the same request continues from there. A finished load clears the progress; a changed request starts from the first page. Preview reads progress but never writes it.
3. **Send to API** has the same Timeout, Retries, and Retry backoff fields.

### Export files to S3 and SFTP

1. Select an **Export a file** step and enter a remote path: `s3://bucket/folder/orders.csv` or `sftp://user@host[:port]/folder/orders.csv`.
2. Install `boto3` or `paramiko` (`python -m pip install ".[cloud]"`). For SFTP, set `PYMORPH_SFTP_PASSWORD` or `PYMORPH_SFTP_KEY` as for loading.
3. Preview shows that the file will be written on Run. Press Run to upload. The format comes from the file name, and missing SFTP parent folders are created. **Split by column** works for local folders only; a remote path with split-by-column stops with a clear error.

### Update or insert rows in a database (upsert)

1. Add **Export to database** and choose a connection and table.
2. In **Write mode**, choose **Update or insert rows**.
3. Tick one or more **Key columns**. Tick **Update columns** when you want to change only some columns; leave them all clear to update every non-key column.
4. Preview shows the planned action. Press Run. If the table is missing, PyMorph creates it from the data and inserts every row. If the table exists, rows with a matching key are updated and rows with a new key are inserted. The step report shows rows inserted plus rows updated.
5. Key columns must exist in the data and in the target table. Key columns cannot be update columns. Null key values do not match existing rows.

### Fuzzy dedupe

1. Add **Remove duplicates** and set **Match** to **Similar text (fuzzy)**.
2. Tick the text columns to compare. Leave all clear to compare every text column.
3. Set **Similarity threshold** from 0 to 1 (default 0.85). Turn on **Ignore case and spacing** to compare trimmed, single-spaced, lower-case text.
4. Choose **Keep** First or Last occurrence. Rows join a group when their text similarity is at or above the threshold. Exact duplicates always group. The default **Exact values** mode is unchanged.

### Regex and step reference checks

In **Check data**, add a rule and choose a type:

- **Value matches a pattern:** choose a column, enter a regular expression (for example `^ORD-\d{4}$`), and choose **Full match** or **Find in text**. Empty values fail unless **Allow empty values** is ticked.
- **Value exists in another step:** choose a column, an earlier step, and the column to look up in that step. Empty values pass unless **Allow empty values** is unticked.

A failed rule stops the check and highlights the failing rows, as with the other check types. A bad pattern or a missing step or column shows a clear error.

### Plugin step

A plugin step runs a Python function from a `.py` file inside the project folder. The function receives a copy of the previous table and a dictionary of text parameters.

1. Put a Python file in the project folder, for example `plugins/add_priority.py`:

   ```python
   from pymorph.table import Table

   def transform(table, params):
       threshold = float(params.get("high_threshold") or 500)
       label = params.get("label") or "High"
       index = table.columns.index("revenue")
       rows = []
       for row in table.rows:
           new_row = list(row)
           new_row.append(label if float(row[index]) >= threshold else "Standard")
           rows.append(new_row)
       return Table(table.columns + ["priority"], rows)
   ```

2. Add **Plugin step** from **Add step → TRANSFORM**. Set **Path** to `plugins/add_priority.py`, **Function** to `transform`, and add parameter rows `high_threshold` = `500` and `label` = `High`. Click **Browse** to pick the file.
3. Preview. Tutorial 08 adds a `priority` column with this plugin (`plugins/add_priority.py`) as its last step.
4. The function can return a `Table`, a dict with `columns` and `rows`, or a `(columns, rows)` pair. Column names must be text and each row must match the column count. Any error stops the step with `Plugin step failed: <file>: ...`.
5. The plugin file must be inside the project folder. Plugin code runs with the same rights as PyMorph on your computer. Only use plugin files you trust. Export bundles include plugin files; plugin files are never run on import.

### Canvas zoom and multi-select

- **Zoom:** use the zoom buttons above the workflow (**−**, the percentage, **+**), **Fit** to fit the width, and **Auto layout** to wrap the cards into a compact grid. Auto layout is a view setting kept in the browser; it does not change the project file.
- **Multi-select:** hold Ctrl (Cmd on macOS) or Shift and click steps in the sidebar or on the canvas. Selected steps get an outline. The inspector shows **N steps selected** with **Duplicate**, **Turn on**, **Turn off**, **Delete**, and **Clear** buttons. Press Delete or Backspace to remove the selected steps when focus is not in a text field, or Escape to clear the selection. Undo brings deleted steps back.

### Accessibility and High contrast

- **Keyboard:** Tab moves through buttons and fields. Enter or Space selects a step card. Dialogs keep focus inside, Escape closes them, and focus returns to the button that opened the dialog. Icon buttons have text labels for screen readers. Step cards show their selected state.
- **High contrast:** click the **High contrast** button in the top bar to switch to stronger colors and borders. The choice is saved in the browser. Click it again to turn it off.
- **Reduced motion:** when the computer asks for reduced motion, animations are shortened or removed. Focus outlines are always visible.

### Live database CI and release tools

- **Live database CI:** the `live-databases` job in `.github/workflows/ci.yml` runs the MySQL and SQL Server tests in `tests/test_live_services.py` against service containers. It fails if either test is skipped. See [section 41](#41-operations-schedules-alerts-services-docker-ci-portable-builds-and-checks).
- **Release workflow and signing:** `.github/workflows/release.yml` builds Linux, Windows, and macOS bundles on a `v*` tag, signs them when the signing secrets are set, pushes the Docker image to GHCR, and creates a GitHub release. See [section 41](#41-operations-schedules-alerts-services-docker-ci-portable-builds-and-checks).
- **Optional packages:** `python -m pip install ".[secrets]"` adds the OS key store, `".[cloud]"` adds S3 and SFTP, `".[mysql]"` and `".[sqlserver]"` add database drivers, and `".[dev]"` adds test tools.

## 44. Data catalog and SQL editor

### Preview data at every step

1. Select a step on the workflow canvas or in the sidebar. The preview panel shows the rows of that step, and it updates after each change (live preview). Every step card shows its row and column counts.
2. Click **Catalog** in the top bar to see every table the project makes in one place. Pick a table on the left to see its first rows, its columns and column summary (type, empty values, distinct values, minimum, and maximum), and its lineage: the steps that feed it, the steps that use it, and the file or table that Run writes.
3. **Open step** selects that step in the workflow. **Refresh** reads the current project again. Steps that are turned off pass rows through and stay in the list with a note; steps with errors are listed above the tables with the step name and error text.

### Catalog across projects and search

1. Open **Catalog** and pick **Saved projects (projects/)** in **Scope** to see the tables from every project file in the `projects/` folder. The left side groups the tables by project, and each table opens with its preview rows and columns. Like the **Dashboard** list, it reads each `*.pymorph` file in `projects/`. This scope shows live step tables.
2. If a project file cannot be loaded, the catalog shows its path and a clear error, such as `Could not load the project: This is not a valid project file`. The other projects still show their tables.
3. Type in **Search** to filter tables by table name, SQL name, or column name. For example, `unit_price` finds the tables that carry that column, and `manager` finds every table with a `manager` column. In **Saved projects** scope, search also matches the project name. Click **Clear** to remove the search.
4. Search also works in **This project** scope, where it filters the live step tables and the saved tables. Pick **This project** in **Scope** to save tables, remove saved versions, or open a table in the SQL editor.

### Query project tables in the SQL editor

1. Click **SQL** in the top bar. The left side lists the tables from the current project with their row counts and columns. Click a table name to add it to the query.
2. Each step output gets a SQL table name from its step name: lower-case letters, numbers, and single underscores, such as `summarize_by_region`. Repeated names get `_2`, `_3`, and so on. A step with no name uses its type name, such as `filter_rows`. The catalog shows the SQL table name for each table.
3. The editor fills a starter query for the last table: `SELECT * FROM "summarize_by_region" LIMIT 100;`. Change it, then press **Run query** or Ctrl+Enter. The result shows the row count, the time, and up to 500 rows. A longer result says that the rows are cut off at the limit.
4. The SQL editor only reads. It runs the current project in preview mode, so export steps, database writes, and API send steps do not run. The query cannot read files from disk. Use one SELECT statement (or `WITH ... SELECT`). Write statements, `COPY`, `ATTACH`, and `EXPORT` show an error.
5. Click **Copy CSV** to copy the shown rows as CSV text with one header row, ready to paste in a spreadsheet. The copy uses the rows shown, up to 500.
6. The queries you run stay in **Recent** on the left side of the editor in this browser. Click one to put it back in the editor. They stay after you close the editor or reload the app.
7. To put a query inside the workflow, click **Use as SQL step**. It works when the query reads one table. PyMorph adds a **SQL query** step after that table's step, with the query filled in and the table name changed to `input` (the previous step). A query that reads two or more tables cannot become a SQL step: add a **SQL query** step by hand instead.
8. In the catalog, **Query in SQL editor** opens the editor with a query for the selected table.

### Save SQL editor views and charts

1. In **SQL**, run a query, then click **Save view**. Type a **View name** and pick a **View type**: **Table** keeps the rows as a table view, and **Bar chart** draws a bar chart. Click **Save view** in the dialog. Saving needs a saved project file.
2. For a **Bar chart**, pick **Chart labels (X axis)** and **Chart values (Y axis)**. **Count rows** shows the number of rows in each group; pick a number column to show its total for each group. The chart sorts the bars from high to low and shows up to 12 groups.
3. Saved views are listed under **Views** on the left side of the SQL editor with their type. Click a view to load its query and run it again. A table view shows its rows; a bar chart shows counts or totals. Views stay in `.pymorph_data/views` under the project file path, so they stay after you reload the app.
4. Saving a view with the same name again updates it. Click **Remove view** in the view header to delete a saved view, then confirm the dialog. The query stays in the editor.

### Save catalog tables and versions

1. Open **Catalog**, pick a live table on the left, and click **Save to catalog**. PyMorph runs the current project in preview mode and saves the full output of that step as a Parquet copy in `.pymorph_data/catalog`, under the project file path. The table appears in the **Saved tables** list beside the live tables.
2. Pick a saved table to see its version, preview rows, column summary, and source: the step that made it, or the SQL query that made it.
3. Click **Save to catalog** on the live table again to save a new version. The earlier versions stay: pick an older version in the **Show** list to see its rows and save time.
4. In the **SQL** editor, run a query, type a name in **Save result as**, and click **Save to catalog**. The full result is saved under that name, with the SQL query as its source. Saving the same name again adds a version.
5. To remove a saved copy, pick the saved table, then click **Remove version** for the selected version or **Remove saved table** for the table and all its versions. Confirm the dialog. The Parquet copy is deleted from `.pymorph_data/catalog`. Live step tables do not change.
6. Saved tables stay after you reload the app or run the project again. Saving needs a saved project file: save the project first (Ctrl+S) to turn on **Save to catalog**. If a saved copy is missing, the catalog shows a warning.

### License

PyMorph Studio is open source under the MIT License. See `LICENSE` in the project folder.
