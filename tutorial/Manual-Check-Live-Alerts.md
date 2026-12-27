# Manual Check: Live Alerts

This guide checks one real webhook alert and one real email from a `pymorph run` command started by Windows Task Scheduler or a systemd timer. Local tests use fake servers. They do not prove real delivery, SMTP sign-in, or the scheduler environment. Do this check before you close item 6 in `ROADMAP.md`.

**Time:** about 20 minutes.

**What you need:**

- PyMorph Studio 0.5.0 or the current `main` branch.
- A saved project that exports a file, and a copy with a missing input file to make the run fail.
- A webhook URL: a Slack incoming webhook, a Teams webhook, or a JSON receiver.
- An email address and SMTP settings in the task or service environment: `PYMORPH_SMTP_HOST`, `PYMORPH_SMTP_PORT`, `PYMORPH_SMTP_USER`, `PYMORPH_SMTP_PASSWORD`, `PYMORPH_SMTP_FROM`, and `PYMORPH_SMTP_TLS`. See [deploy/README.md](../deploy/README.md).
- Do not put the webhook URL, email address, or SMTP password in Git, a chat, or a public issue.

## What already passed (27 December 2026)

On `main`, `pymorph run` sent two real webhook alerts to a public HTTPS endpoint:

- A failed run sent a JSON alert with header `X-PyMorph-Event: run-failed` and exit code 1.
- A good run with `--alert-on-success` sent a Slack text alert with header `X-PyMorph-Event: run-succeeded` and exit code 0.

Still open:

- A real email alert. The test computer blocks outgoing SMTP, so the send failed with `Connection refused`.
- A run started by Task Scheduler or a systemd timer. The test computer has no Task Scheduler, systemd, or cron.

## 1. Check the email alert

Run these commands from the project folder with the `PYMORPH_SMTP_*` settings in the environment.

1. For a failure alert, run the broken project without `--alert-on-success`:

   ```bash
   pymorph run /path/to/project/broken.pymorph --alert-email ops@example.com --alert-format email
   ```

   The exit code must be 1. The message subject is `PyMorph Studio alert: run-failed - <project>`, and the text starts with `PyMorph Studio scheduled run failed: <project>. Error: ...`.

2. For a good run alert, run the good project with `--alert-on-success`:

   ```bash
   pymorph run /path/to/project/sales.pymorph --alert-email ops@example.com --alert-format email --alert-on-success
   ```

   The exit code must be 0. The message subject is `PyMorph Studio alert: run-succeeded - <project>`, and the success email must arrive.

If stderr prints `Alert failed: ...`, fix the SMTP settings. The alert error does not change the run exit code.

## 2. Check the webhook alert (optional when you use email only)

1. For a failure alert, run the broken project with `--alert-format json` (default):

   ```bash
   pymorph run /path/to/project/broken.pymorph --alert-webhook https://example.test/hook
   ```

   The exit code must be 1, and the JSON body must have `"event": "run-failed"`, the project name, the error text, and `"trigger": "cli"`.

2. For a good run alert, run the good project with `--alert-format slack` (or `teams`) and `--alert-on-success`:

   ```bash
   pymorph run /path/to/project/sales.pymorph --alert-webhook https://example.test/hook --alert-format slack --alert-on-success
   ```

   The exit code must be 0, and the message text must arrive in Slack, Teams, or your receiver.

## 3. Run from the scheduler

### Linux (systemd user timer)

1. Copy `deploy/pymorph-run.service` to `~/.config/systemd/user/pymorph-run.service`.
2. Edit `WorkingDirectory` and `ExecStart` for your computer. Add `--alert-webhook URL --alert-format slack` or `--alert-email ADDRESS --alert-format email` to `ExecStart`. For email, add `EnvironmentFile=` with the `PYMORPH_SMTP_*` values.
3. Copy `deploy/pymorph-run.timer` to `~/.config/systemd/user/pymorph-run.timer`. Set `OnCalendar` to a time two minutes from now for the test.
4. Run `systemctl --user daemon-reload && systemctl --user enable --now pymorph-run.timer`. Wait for the time to pass, then check `journalctl --user -u pymorph-run.service -n 50` and your alert target.

### Windows Task Scheduler

1. Follow the Task Scheduler steps in [deploy/README.md](../deploy/README.md).
2. Add `--alert-webhook URL --alert-format slack` or `--alert-email ADDRESS --alert-format email` to **Add arguments**. For email, set the `PYMORPH_SMTP_*` values in the task user's environment.
3. Right-click the task and choose **Run**. Check **Last Run Result** and your alert target.

Confirm that one alert arrived from the scheduled run, and that the run exit code is 0 for a good run or 1 for a failed run.

## Results

Tick each box only when you see the result:

- [ ] Failure email arrived (exit code 1).
- [ ] Success email arrived with `--alert-on-success` (exit code 0).
- [ ] Failure webhook or Slack alert arrived (exit code 1).
- [ ] Success webhook or Slack alert arrived with `--alert-on-success` (exit code 0).
- [ ] One alert arrived from a Task Scheduler or systemd timer run.
- [ ] The output, JSON result, and history contain no webhook URL, email address, or SMTP password.

Record the result:

- Tester:
- Date:
- Commit tested:
- System:
- Notes:

## Close item 6

When every box is checked, change row 6 in `ROADMAP.md` from `In progress` to:

```text
Done: live check passed on <date> with real targets. A failed run and a good run with --alert-on-success sent real webhook and email alerts from a Task Scheduler or systemd timer run. Guide: tutorial/Manual-Check-Live-Alerts.md.
```

Then commit and push the roadmap change. If a box fails, keep item 6 as `In progress` and write the error in the notes.
