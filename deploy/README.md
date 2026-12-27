# Run PyMorph Studio as a service

This folder has sample files for running PyMorph Studio and scheduled projects without the browser window. Copy a file, change the paths and names to match your computer, and test the command in a terminal first.

## Windows Task Scheduler

Use Task Scheduler to run a saved project when the app is closed.

1. Press Win+R, type `taskschd.msc`, and press Enter to open **Task Scheduler**.
2. Click **Create Task** (not **Create Basic Task**, so you can set every option).
3. On **General**, enter a name such as `Sales report - PyMorph Studio`. Select **Run whether user is logged on or not**. Select **Run with highest privileges** only if the job must access a protected folder or service.
4. On **Triggers**, click **New**. Choose **Daily** (or another schedule) and set the start time. Click **OK**.
5. On **Actions**, click **New**, choose **Start a program**, and enter:
   - **Program/script:** `C:\path\to\pymorph-studio\.venv\Scripts\pymorph.exe` (or `python.exe` after you activate the virtual environment in a wrapper script).
   - **Add arguments:** `run "C:\path\to\project\sales.pymorph"` (add `--param name=value` for parameters, `--progress` for a log, and `--alert-webhook URL` or `--alert-email ADDRESS` to get an alert on failure).
   - **Start in:** `C:\path\to\project` (the folder with `.env`, data files, and exports).
6. On **Settings**, select **Do not start a new instance** so two runs do not overlap. Keep **If the task fails, restart every** turned off unless you want retries.
7. Click **OK**, enter your Windows password if asked, then right-click the task and choose **Run** to test it. The run appears in **History** in the app when the project file is saved in the same place.

Notes:

- Use the full path to the project file. The **Start in** folder is the base folder for relative data and export paths and for `.env`.
- The task runs as the user you select. That user must have read access to the data files and write access to the export folder and `.pymorph_data`.
- Check the result in the task's **Last Run Result** column or in the project **History** inside the app.
- To send an alert when the task fails, add `--alert-webhook URL` with `--alert-format json` (default), `slack`, or `teams`, or add `--alert-email ADDRESS` with `--alert-format email`. Add `--alert-on-success` to also alert on good runs. `--alert-retries N` sets 0 to 5 extra tries (default 2). Email uses the `PYMORPH_SMTP_*` variables in the task's user environment.

## systemd service for the web app (Linux)

The sample unit `pymorph-web.service` starts the browser app on `127.0.0.1:3000` without opening a browser.

```bash
sudo cp deploy/pymorph-web.service /etc/systemd/system/pymorph-web.service
sudo systemctl daemon-reload
sudo systemctl enable --now pymorph-web
systemctl status pymorph-web
```

Edit `WorkingDirectory` and `ExecStart` first to match your install folder. Open `http://127.0.0.1:3000` in a browser on the same computer, or use an SSH tunnel.

To run the service as your own user instead, copy the file to `~/.config/systemd/user/pymorph-web.service`, change `WantedBy=multi-user.target` to `WantedBy=default.target`, and use `systemctl --user daemon-reload` and `systemctl --user enable --now pymorph-web`. Run `loginctl enable-linger "$USER"` if the service must start at boot before you log in.

## systemd timer for a scheduled project (Linux)

`pymorph-run.service` runs one project once. `pymorph-run.timer` starts that service every day at 07:00 and catches up once after a missed time (`Persistent=true`).

```bash
cp deploy/pymorph-run.service ~/.config/systemd/user/pymorph-run.service
cp deploy/pymorph-run.timer ~/.config/systemd/user/pymorph-run.timer
# Edit the WorkingDirectory and ExecStart paths in pymorph-run.service.
systemctl --user daemon-reload
systemctl --user enable --now pymorph-run.timer
systemctl --user list-timers pymorph-run.timer
systemctl --user start pymorph-run.service   # test one run now
journalctl --user -u pymorph-run.service -n 50
```

Change `OnCalendar` in the timer to change the schedule. For example, `OnCalendar=*-*-* 07:30:00` runs at 07:30, and `OnCalendar=hourly` runs every hour on the hour. Add `--param name=value` to `ExecStart` for project parameters. For a failed-run alert, add `--alert-webhook URL` (with `--alert-format json`, `slack`, or `teams`) or `--alert-email ADDRESS` (with `--alert-format email`) to `ExecStart`; add `--alert-on-success` to alert on good runs too, and `--alert-retries N` for 0 to 5 extra tries (default 2). For email, add `EnvironmentFile=` with the `PYMORPH_SMTP_*` values to the service. Keep one scheduler per project: use the headless scheduler, this timer, or the in-app schedule, not more than one for the same project.

## Headless scheduler (schedules without the app)

`pymorph schedule run` starts the scheduler without the browser and without the web server. It uses the same saved schedules (`.pymorph_data/schedules.json`), project run lock, run guard, run history, and alert code as the app.

```bash
pymorph schedule run            # check for due schedules every 2 seconds
pymorph schedule run --once     # run due schedules one time and exit
pymorph schedule status         # show the scheduler state and enabled schedules
```

- The command runs until you press Ctrl+C or systemd stops it. Set `PYMORPH_DATA_DIR` to the same data folder as the app so both see the same schedules and history. Set `PYMORPH_SMTP_*` in the environment when schedules send email alerts.
- One scheduler at a time: the headless scheduler holds a scheduler lock. The app shows **Runs without the app: on** and does not start schedules while the lock is held. A second headless scheduler exits with an error.
- Use `--once` from cron or Windows Task Scheduler if you prefer a one-shot check instead of a long-running service.
- A sample service file is `deploy/pymorph-scheduler.service`. For a user service, copy it to `~/.config/systemd/user/pymorph-scheduler.service`, change `WantedBy=multi-user.target` to `WantedBy=default.target`, edit `WorkingDirectory` and `ExecStart`, then run `systemctl --user daemon-reload && systemctl --user enable --now pymorph-scheduler`. For a system service, copy it to `/etc/systemd/system/`, edit the paths, then run `sudo systemctl daemon-reload && sudo systemctl enable --now pymorph-scheduler`. Check it with `systemctl status pymorph-scheduler` or `pymorph schedule status`.

## Check API connections before a run

Before Task Scheduler, a systemd timer, or cron runs a project that uses API connections, test them from the same user and environment:

```bash
pymorph connections test /path/to/project/sales.pymorph
pymorph connections test /path/to/project/sales.pymorph --name "Orders API" --json
```

The command tests every saved API connection in the project and prints `OK` or `FAIL` with the message. Use `--name NAME` to test one connection and `--base-dir DIR` when `.env` files or key paths live in another folder. The exit code is 0 when every connection works, 1 when one fails, and 2 for a bad project or option. The output does not print sign-in secrets. Google connections with **Allow writes** on test the write scope; connections with writes off keep the read-only scope.

## Docker

The `Dockerfile` at the repo root builds an image that runs the app on port 3000.

```bash
docker build -t pymorph-studio .
docker run -d --name pymorph-studio -p 3000:3000 \
  -v "$PWD/projects:/app/projects" \
  -v "$PWD/.pymorph_data:/app/.pymorph_data" \
  pymorph-studio
```

Check the image with the built-in self-check:

```bash
docker run --rm pymorph-studio pymorph verify
```

The self-check uses temporary folders and a free loopback port. It tests the packages, app files, local server, demo preview, and a small CSV workflow with an export. It does not touch mounted projects or `.pymorph_data`. A manual run of the release workflow on `main` on 27 December 2026 passed `pymorph verify` in the image and started the container; `/api/health` replied.

Open `http://127.0.0.1:3000`. The container runs `pymorph --host 0.0.0.0 --port 3000 --no-browser`. Mount `/app/projects` for your saved projects, `/app/examples` if you want the examples, and `/app/.pymorph_data` to keep history, schedules, and locks after the container is recreated. Check the container health with `docker inspect --format='{{.State.Health.Status}}' pymorph-studio`, and read the logs with `docker logs pymorph-studio`.

To run one project in a container and exit:

```bash
docker run --rm -v "$PWD/projects:/app/projects" pymorph-studio \
  pymorph run /app/projects/sales.pymorph
```

To include optional packages in the image, pass the `PYMORPH_EXTRAS` build argument:

```bash
docker build --build-arg PYMORPH_EXTRAS=cloud,mysql,secrets -t pymorph-studio:extras .
```

`PYMORPH_EXTRAS` takes a comma-separated list of the extras from `pyproject.toml`: `cloud` (S3 and SFTP: `boto3`, `paramiko`), `mysql` (`pymysql`), `sqlserver` (`pyodbc`), and `secrets` (`keyring`). Use `all` to include every extra. SQL Server also needs the Microsoft ODBC Driver for SQL Server in the image; install it with apt in a child image and use the same driver name in the connection settings. Without the build argument, the image contains only the four required packages. The image can also run the headless scheduler: `docker run -d --name pymorph-scheduler -v "$PWD/.pymorph_data:/app/.pymorph_data" pymorph-studio pymorph schedule run`.

## Schedule alerts and email

The schedule (History → Schedule while the app is open, or `pymorph schedule run` without the app window) supports three modes: **Interval** (every N minutes), **Daily** (a time of day and time zone), and **Weekly** (chosen weekdays, a time of day, and time zone). **Upcoming** shows the next five run times. Daily and weekly runs use the IANA time zone's wall clock and handle daylight saving changes.

Alerts can go to a JSON webhook, Slack, Teams, or email. On failure the alert is on by default; tick **Alert on success** to send alerts for good runs too. Webhook and email alerts retry 0 to 5 times (default 2) on network errors, HTTP 429, and HTTP 5xx, with backoff; a numeric `Retry-After` header is honored up to 30 seconds. Set **Alert retries** in the schedule.

Email alerts use these environment variables where PyMorph Studio starts:

| Variable | Meaning |
| --- | --- |
| `PYMORPH_SMTP_HOST` | SMTP server name (required for email alerts) |
| `PYMORPH_SMTP_PORT` | SMTP port (default `587`) |
| `PYMORPH_SMTP_USER` | User name, when the server needs login |
| `PYMORPH_SMTP_PASSWORD` | Password, when the server needs login |
| `PYMORPH_SMTP_FROM` | Sender address (default is the user name) |
| `PYMORPH_SMTP_TLS` | `starttls` (default), `ssl`, or `none` |

Keep these values in the service environment file or the scheduler environment, not in the project file.

### Alerts for command-line runs

`pymorph run` sends the same alerts as a schedule when a run fails, and on success when asked:

- `--alert-webhook URL` with `--alert-format json` (default), `slack`, or `teams`.
- `--alert-email ADDRESS` with `--alert-format email` (or without `--alert-format`).
- `--alert-retries N` sets 0 to 5 extra tries (default 2).
- `--alert-on-success` sends the alert for a good run too. Without it, alerts go only on failure.

Example:

```bash
pymorph run /path/to/project/sales.pymorph --alert-webhook https://example.test/hook --alert-format slack --alert-retries 2 --alert-on-success
```

The alert is sent after the run and its history entry, with `"trigger": "cli"`. An alert error prints one short line to stderr and does not change the exit code: 0 for a good run, 1 for a failed run, 2 for a bad project or option. The webhook URL, email address, and SMTP password do not appear in the output, the JSON result, or the history.

For secrets used by connections and API steps, use the **Secrets** screen in the app. Values go to the OS key store when `keyring` is installed (`python -m pip install ".[secrets]"`) or to an owner-only local file in the data folder. Reference them as `${secret:NAME}` in connection passwords, API tokens, headers, query values, or bodies.

## CI and release workflow

- `.github/workflows/ci.yml` has a `test` matrix for Windows, macOS, and Linux with Python 3.10 to 3.13, a `browser` job that runs the Playwright browser tests, a `performance` job that checks the large CSV and Parquet baseline in `tests/performance_baseline.json`, and a `live-databases` job that runs the MySQL and SQL Server live tests against service containers.
- `.github/workflows/release.yml` runs on a `v*` tag or by hand. It builds bundled apps for Linux, Windows, and macOS, runs `pymorph verify` on each unpacked bundle and on the Docker image, signs the bundles when the signing secrets are set, pushes a Docker image to `ghcr.io/<owner>/<repo>`, runs the `live-databases` job, and creates a GitHub release with the three bundles attached. The release notes record the live MySQL and SQL Server result. A manual run on `main` on 27 December 2026 passed on the Linux, Windows, and macOS bundles and on the Docker image, including the Docker start check.

Optional signing secrets: `WINDOWS_CERT_PFX_BASE64`, `WINDOWS_CERT_PASSWORD`, `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `MACOS_SIGN_IDENTITY`, `MACOS_NOTARY_APPLE_ID`, `MACOS_NOTARY_TEAM_ID`, and `MACOS_NOTARY_PASSWORD`. Without them, the bundles are built unsigned and the workflow still succeeds.

Pull the published image with `docker pull ghcr.io/<owner>/<repo>:latest`, or use the tag name such as `v0.6.0`.
