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
   - **Add arguments:** `run "C:\path\to\project\sales.pymorph"` (add `--param name=value` for parameters and `--progress` for a log).
   - **Start in:** `C:\path\to\project` (the folder with `.env`, data files, and exports).
6. On **Settings**, select **Do not start a new instance** so two runs do not overlap. Keep **If the task fails, restart every** turned off unless you want retries.
7. Click **OK**, enter your Windows password if asked, then right-click the task and choose **Run** to test it. The run appears in **History** in the app when the project file is saved in the same place.

Notes:

- Use the full path to the project file. The **Start in** folder is the base folder for relative data and export paths and for `.env`.
- The task runs as the user you select. That user must have read access to the data files and write access to the export folder and `.pymorph_data`.
- Check the result in the task's **Last Run Result** column or in the project **History** inside the app.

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

Change `OnCalendar` in the timer to change the schedule. For example, `OnCalendar=*-*-* 07:30:00` runs at 07:30, and `OnCalendar=hourly` runs every hour on the hour. Add `--param name=value` to `ExecStart` for project parameters. Keep one scheduler per project: use either this timer or the in-app schedule, not both.

## Docker

The `Dockerfile` at the repo root builds an image that runs the app on port 3000.

```bash
docker build -t pymorph-studio .
docker run -d --name pymorph-studio -p 3000:3000 \
  -v "$PWD/projects:/app/projects" \
  -v "$PWD/.pymorph_data:/app/.pymorph_data" \
  pymorph-studio
```

Open `http://127.0.0.1:3000`. The container runs `pymorph --host 0.0.0.0 --port 3000 --no-browser`. Mount `/app/projects` for your saved projects, `/app/examples` if you want the examples, and `/app/.pymorph_data` to keep history, schedules, and locks after the container is recreated. Check the container health with `docker inspect --format='{{.State.Health.Status}}' pymorph-studio`, and read the logs with `docker logs pymorph-studio`.

To run one project in a container and exit:

```bash
docker run --rm -v "$PWD/projects:/app/projects" pymorph-studio \
  pymorph run /app/projects/sales.pymorph
```

Remote files (`s3://`, `sftp://`) and optional database drivers need extra packages inside the image or the host. Build a small child image that installs them, for example `RUN python -m pip install boto3 pymysql`.

## Schedule alerts and email

The in-app schedule (History → Schedule while the app is open) supports three modes: **Interval** (every N minutes), **Daily** (a time of day and time zone), and **Weekly** (chosen weekdays, a time of day, and time zone). **Upcoming** shows the next five run times. Daily and weekly runs use the IANA time zone's wall clock and handle daylight saving changes.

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

For secrets used by connections and API steps, use the **Secrets** screen in the app. Values go to the OS key store when `keyring` is installed (`python -m pip install ".[secrets]"`) or to an owner-only local file in the data folder. Reference them as `${secret:NAME}` in connection passwords, API tokens, headers, query values, or bodies.

## CI and release workflow

- `.github/workflows/ci.yml` has a `test` matrix for Windows, macOS, and Linux with Python 3.10 to 3.13, plus a `live-databases` job that runs the MySQL and SQL Server live tests against service containers.
- `.github/workflows/release.yml` runs on a `v*` tag or by hand. It builds bundled apps for Linux, Windows, and macOS, signs them when the signing secrets are set, pushes a Docker image to `ghcr.io/<owner>/<repo>`, and creates a GitHub release with the three bundles attached.

Optional signing secrets: `WINDOWS_CERT_PFX_BASE64`, `WINDOWS_CERT_PASSWORD`, `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `MACOS_SIGN_IDENTITY`, `MACOS_NOTARY_APPLE_ID`, `MACOS_NOTARY_TEAM_ID`, and `MACOS_NOTARY_PASSWORD`. Without them, the bundles are built unsigned and the workflow still succeeds.

Pull the published image with `docker pull ghcr.io/<owner>/<repo>:latest`, or use the tag name such as `v0.4.0`.
