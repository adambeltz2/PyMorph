"""Scheduled runs for saved projects while the PyMorph Studio server runs.

Schedules live in ``.pymorph_data/schedules.json``. The server starts one
background thread that checks for due projects every few seconds. A scheduled
run behaves like the Run button: it writes exports, database tables, and API
requests, adds an entry to the run history, and can send an alert when it
fails (or also when it succeeds).

Each schedule runs on an interval (``every_minutes``, the default and the
format used by older versions), daily at a time of day, or weekly on chosen
weekdays, in an IANA time zone. Each schedule can carry its own parameter
values, alert settings, and a missed-run policy ("skip" or "run_once").
"""

from __future__ import annotations

import inspect
import json
import os
import re
import tempfile
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .alerts import (
    ALERT_FORMATS,
    DEFAULT_RETRIES as DEFAULT_ALERT_RETRIES,
    alert_summary,
    send_alert,
    send_email_alert,
    validate_email,
    validate_webhook_url,
)
from .history import make_entry, record_run
from .locks import LockBusy, _pid_alive, acquire_project_lock
from .params import clean_params, resolve_param_values
from .projects import load_project_file
from .runner import run_project
from .runtime import data_dir
from .table import MorphError, ProjectError

MIN_MINUTES = 1
MAX_MINUTES = 7 * 24 * 60
DEFAULT_MINUTES = 60
SCHEDULER_POLL_SECONDS = 2.0
MISSED_POLICIES = ("skip", "run_once")
DEFAULT_MISSED_POLICY = "run_once"
SCHEDULE_MODES = ("interval", "daily", "weekly")
DEFAULT_SCHEDULE_MODE = "interval"
DEFAULT_TIME_OF_DAY = "09:00"
DEFAULT_TIMEZONE = "UTC"
MAX_ALERT_RETRIES = 5
UPCOMING_COUNT = 5
SCHEDULER_LOCK_FILE = "scheduler.lock"
SCHEDULER_STATE_FILE = "scheduler_state.json"
_TIME_PATTERN = re.compile(r"^(\d{1,2}):(\d{2})$")


def _project_key(project_path: str) -> str:
    text = str(project_path or "").strip()
    if not text:
        return ""
    return str(Path(text).expanduser().resolve())


def _schedules_file(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / "schedules.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_time(text: Any) -> datetime | None:
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        parsed = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text == "":
        return default
    return text in ("1", "true", "yes", "on")


def _clean_schedule_params(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name:
            continue
        if value is None:
            result[name] = ""
        elif isinstance(value, (str, int, float, bool)):
            result[name] = str(value)
    return result


def _parse_hhmm(raw: Any) -> tuple[int, int]:
    text = str(raw or "").strip()
    match = _TIME_PATTERN.fullmatch(text)
    if not match:
        raise ProjectError("Enter the time of day as HH:MM (for example 09:30).")
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour > 23 or minute > 59:
        raise ProjectError("Enter the time of day as HH:MM (for example 09:30).")
    return hour, minute


def _clean_time_of_day(raw: Any) -> str:
    hour, minute = _parse_hhmm(raw if raw not in (None, "") else DEFAULT_TIME_OF_DAY)
    return f"{hour:02d}:{minute:02d}"


def _clean_weekdays(raw: Any, *, required: bool = False) -> list[int]:
    if raw is None:
        values: list[Any] = []
    elif isinstance(raw, str):
        values = [part.strip() for part in raw.split(",") if part.strip() != ""]
    elif isinstance(raw, (list, tuple, set)):
        values = list(raw)
    else:
        raise ProjectError("Weekday values must be whole numbers from 0 (Monday) to 6 (Sunday).")
    result: list[int] = []
    for item in values:
        if isinstance(item, bool):
            raise ProjectError("Weekday values must be whole numbers from 0 (Monday) to 6 (Sunday).")
        try:
            number = int(str(item).strip())
        except (TypeError, ValueError):
            raise ProjectError("Weekday values must be whole numbers from 0 (Monday) to 6 (Sunday).") from None
        if number < 0 or number > 6:
            raise ProjectError("Weekday values must be whole numbers from 0 (Monday) to 6 (Sunday).")
        if number not in result:
            result.append(number)
    result.sort()
    if required and not result:
        raise ProjectError("Choose at least one weekday for a weekly schedule.")
    return result


def _clean_timezone(raw: Any) -> str:
    name = str(raw or DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        raise ProjectError(f"Unknown time zone '{name}'. Use an IANA name like UTC or Europe/London.") from None
    return name


def _zone_for(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def _clean_schedule_mode(raw: Any) -> str:
    mode = str(raw or DEFAULT_SCHEDULE_MODE).strip().lower() or DEFAULT_SCHEDULE_MODE
    if mode not in SCHEDULE_MODES:
        raise ProjectError("Schedule type must be interval, daily, or weekly.")
    return mode


def _clean_alert_format(raw: Any) -> str:
    fmt = str(raw or "json").strip().lower() or "json"
    if fmt not in ALERT_FORMATS:
        raise ProjectError("Alert format must be json, slack, teams, or email.")
    return fmt


def _clean_alert_retries(raw: Any) -> int:
    if isinstance(raw, bool):
        raise ProjectError(f"Alert retries must be a whole number between 0 and {MAX_ALERT_RETRIES}.")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise ProjectError(f"Alert retries must be a whole number between 0 and {MAX_ALERT_RETRIES}.") from None
    if value < 0 or value > MAX_ALERT_RETRIES:
        raise ProjectError(f"Alert retries must be a whole number between 0 and {MAX_ALERT_RETRIES}.")
    return value


def _clean_entry(key: str, raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    try:
        every = int(raw.get("every_minutes", DEFAULT_MINUTES))
    except (TypeError, ValueError):
        every = DEFAULT_MINUTES
    every = max(MIN_MINUTES, min(every, MAX_MINUTES))
    policy = raw.get("missed_policy")
    if policy not in MISSED_POLICIES:
        policy = DEFAULT_MISSED_POLICY
    webhook = raw.get("alert_webhook")
    try:
        mode = _clean_schedule_mode(raw.get("schedule_mode"))
    except ProjectError:
        mode = DEFAULT_SCHEDULE_MODE
    try:
        time_of_day = _clean_time_of_day(raw.get("time_of_day"))
    except ProjectError:
        time_of_day = DEFAULT_TIME_OF_DAY
    try:
        weekdays = _clean_weekdays(raw.get("weekdays"))
    except ProjectError:
        weekdays = []
    try:
        zone_name = _clean_timezone(raw.get("timezone"))
    except ProjectError:
        zone_name = DEFAULT_TIMEZONE
    try:
        alert_format = _clean_alert_format(raw.get("alert_format"))
    except ProjectError:
        alert_format = "json"
    try:
        alert_email = validate_email(raw.get("alert_email"))
    except ProjectError:
        alert_email = ""
    try:
        alert_retries = _clean_alert_retries(raw.get("alert_retries", DEFAULT_ALERT_RETRIES))
    except ProjectError:
        alert_retries = DEFAULT_ALERT_RETRIES
    return {
        "project_path": key,
        "enabled": bool(raw.get("enabled", False)),
        "every_minutes": every,
        "last_run_at": raw.get("last_run_at") if isinstance(raw.get("last_run_at"), str) else None,
        "next_run_at": raw.get("next_run_at") if isinstance(raw.get("next_run_at"), str) else None,
        "params": _clean_schedule_params(raw.get("params")),
        "alert_webhook": webhook.strip() if isinstance(webhook, str) else "",
        "missed_policy": policy,
        "schedule_mode": mode,
        "time_of_day": time_of_day,
        "weekdays": weekdays,
        "timezone": zone_name,
        "alert_format": alert_format,
        "alert_email": alert_email,
        "alert_on_success": _clean_bool(raw.get("alert_on_success"), False),
        "alert_retries": alert_retries,
    }


def _read_all(folder: Any = None) -> dict[str, dict[str, Any]]:
    path = _schedules_file(folder)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for key, value in raw.items():
        entry = _clean_entry(str(key), value)
        if entry is not None:
            result[str(key)] = entry
    return result


def _write_all(data: dict[str, dict[str, Any]], folder: Any = None) -> None:
    path = _schedules_file(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".schedules-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class SchedulerLockBusy(ProjectError):
    """Another PyMorph scheduler already holds the scheduler lock."""

    def __init__(self, message: str, *, pid: Any = None, owner: str = "", lock_file: str = "") -> None:
        super().__init__(message)
        self.pid = pid
        self.owner = owner
        self.lock_file = lock_file


def _scheduler_lock_file(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / SCHEDULER_LOCK_FILE


def _scheduler_state_file(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / SCHEDULER_STATE_FILE


def _read_json_dict(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def _write_json_atomic(path: Path, data: dict[str, Any], prefix: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class SchedulerLock:
    """A held scheduler lock. Call release() when the scheduler stops."""

    def __init__(self, lock_file: Path, token: str, info: dict[str, Any]) -> None:
        self.lock_file = lock_file
        self.token = token
        self.info = info
        self._released = False

    @property
    def released(self) -> bool:
        return self._released

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        current = _read_json_dict(self.lock_file)
        if current is not None and current.get("token") == self.token:
            try:
                self.lock_file.unlink()
            except OSError:
                pass

    def __enter__(self) -> "SchedulerLock":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def acquire_scheduler_lock(
    *,
    owner: str = "schedule",
    folder: Any = None,
    wait: float = 0.0,
) -> SchedulerLock:
    """Acquire the one-scheduler lock or raise SchedulerLockBusy."""
    path = _scheduler_lock_file(folder)
    deadline = time.monotonic() + max(0.0, float(wait or 0.0))
    while True:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ProjectError(f"Could not create the scheduler lock folder: {exc.strerror or exc}") from None
        token = uuid.uuid4().hex
        info = {
            "pid": os.getpid(),
            "owner": str(owner or "schedule"),
            "started_at": time.time(),
            "token": token,
        }
        payload = json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8")
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            existing = _read_json_dict(path)
            if existing is None or not _pid_alive(existing.get("pid")):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    pass
                continue
            if time.monotonic() < deadline:
                time.sleep(0.1)
                continue
            owner_name = str(existing.get("owner") or "scheduler")
            raise SchedulerLockBusy(
                f"Another PyMorph scheduler is already running (PID {existing.get('pid', '?')}, owner {owner_name}). "
                "Stop it before you start a second scheduler.",
                pid=existing.get("pid"),
                owner=owner_name,
                lock_file=str(path),
            ) from None
        except OSError as exc:
            raise ProjectError(f"Could not create the scheduler lock file: {exc.strerror or exc}") from None
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        return SchedulerLock(path, token, info)


def try_acquire_scheduler_lock(*, owner: str = "app", folder: Any = None) -> SchedulerLock | None:
    """Return a scheduler lock, or None when another scheduler is active."""
    try:
        return acquire_scheduler_lock(owner=owner, folder=folder, wait=0.0)
    except SchedulerLockBusy:
        return None


def write_scheduler_state(
    *,
    started_at: str | None = None,
    last_check_at: str | None = None,
    interval_seconds: float = SCHEDULER_POLL_SECONDS,
    pid: int | None = None,
    folder: Any = None,
) -> dict[str, Any]:
    """Write the heartbeat for the headless scheduler."""
    current = _iso(_now())
    data = {
        "mode": "headless",
        "pid": os.getpid() if pid is None else int(pid),
        "started_at": started_at or current,
        "last_check_at": last_check_at or current,
        "interval_seconds": float(interval_seconds or SCHEDULER_POLL_SECONDS),
    }
    _write_json_atomic(_scheduler_state_file(folder), data, ".scheduler-state-")
    return data


def clear_scheduler_state(*, pid: int | None = None, folder: Any = None) -> None:
    """Remove the headless scheduler heartbeat (only for the given PID, when set)."""
    path = _scheduler_state_file(folder)
    if pid is not None:
        state = _read_json_dict(path)
        if state is not None and state.get("pid") != int(pid):
            return
    try:
        path.unlink()
    except OSError:
        pass


def scheduler_status(folder: Any = None) -> dict[str, Any]:
    """Return whether the headless scheduler is running and owns the scheduler lock."""
    state = _read_json_dict(_scheduler_state_file(folder))
    lock = _read_json_dict(_scheduler_lock_file(folder))
    active = bool(
        state is not None
        and state.get("mode") == "headless"
        and _pid_alive(state.get("pid"))
        and lock is not None
        and lock.get("pid") == state.get("pid")
    )
    return {
        "headless": active,
        "pid": state.get("pid") if active else None,
        "started_at": state.get("started_at") if active else None,
        "last_check_at": state.get("last_check_at") if active else None,
        "message": "Runs without the app: on" if active else "Runs without the app: off",
    }


def list_schedules(*, folder: Any = None, now: datetime | None = None) -> list[dict[str, Any]]:
    """Return every saved schedule with its upcoming run times."""
    data = _read_all(folder)
    return [_with_upcoming(data[key], now=now) for key in sorted(data)]


def _interval_minutes(entry: dict[str, Any]) -> int:
    try:
        interval = int(entry.get("every_minutes", DEFAULT_MINUTES))
    except (TypeError, ValueError):
        interval = DEFAULT_MINUTES
    return max(MIN_MINUTES, min(interval, MAX_MINUTES))


def _schedule_mode(entry: dict[str, Any]) -> str:
    mode = str(entry.get("schedule_mode") or DEFAULT_SCHEDULE_MODE).strip().lower()
    return mode if mode in SCHEDULE_MODES else DEFAULT_SCHEDULE_MODE


def _next_occurrence(entry: dict[str, Any], after: datetime) -> datetime:
    """Return the first run time strictly after ``after`` (UTC)."""
    if after.tzinfo is None:
        after = after.replace(tzinfo=timezone.utc)
    after_utc = after.astimezone(timezone.utc)
    mode = _schedule_mode(entry)
    if mode == "interval":
        return after_utc + timedelta(minutes=_interval_minutes(entry))
    tz = _zone_for(str(entry.get("timezone") or DEFAULT_TIMEZONE))
    hour, minute = _parse_hhmm(entry.get("time_of_day") or DEFAULT_TIME_OF_DAY)
    local = after_utc.astimezone(tz)
    base_date = local.date()
    selected = set(entry.get("weekdays") or []) if mode == "weekly" else None
    if mode == "weekly" and not selected:
        selected = {base_date.weekday()}
    for offset in range(0, 370):
        day = base_date + timedelta(days=offset)
        if selected is not None and day.weekday() not in selected:
            continue
        # Wall-clock time in the zone. A missing local time (DST gap) moves
        # forward when converted to UTC; an ambiguous time uses the first one.
        candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz).astimezone(timezone.utc)
        if candidate > after_utc:
            return candidate
    raise ProjectError("Could not find the next run time for this schedule.")


def next_run_times(entry: dict[str, Any], count: int = UPCOMING_COUNT, now: datetime | None = None) -> list[str]:
    """Return the next ``count`` run times for an enabled schedule, as UTC ISO strings."""
    if not isinstance(entry, dict) or not entry.get("enabled"):
        return []
    try:
        total = max(0, min(int(count), 50))
    except (TypeError, ValueError):
        total = UPCOMING_COUNT
    if total == 0:
        return []
    current = now or _now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    parsed_next = _parse_time(entry.get("next_run_at"))
    if parsed_next is not None and parsed_next >= current:
        upcoming = [parsed_next]
    else:
        upcoming = [_next_occurrence(entry, current)]
    while len(upcoming) < total:
        upcoming.append(_next_occurrence(entry, upcoming[-1]))
    return [_iso(item) for item in upcoming]


def _with_upcoming(entry: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    result = dict(entry)
    result["upcoming"] = next_run_times(entry, UPCOMING_COUNT, now=now)
    return result


def _default_entry(key: str) -> dict[str, Any]:
    return {
        "project_path": key,
        "enabled": False,
        "every_minutes": DEFAULT_MINUTES,
        "last_run_at": None,
        "next_run_at": None,
        "params": {},
        "alert_webhook": "",
        "missed_policy": DEFAULT_MISSED_POLICY,
        "schedule_mode": DEFAULT_SCHEDULE_MODE,
        "time_of_day": DEFAULT_TIME_OF_DAY,
        "weekdays": [],
        "timezone": DEFAULT_TIMEZONE,
        "alert_format": "json",
        "alert_email": "",
        "alert_on_success": False,
        "alert_retries": DEFAULT_ALERT_RETRIES,
    }


def get_schedule(project_path: str, *, folder: Any = None) -> dict[str, Any]:
    key = _project_key(project_path)
    data = _read_all(folder)
    entry = data.get(key)
    if entry is None:
        entry = _default_entry(key)
    return _with_upcoming(entry)


def _validate_schedule_params(key: str, raw: Any) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ProjectError("Schedule parameters must be an object of NAME: VALUE pairs.")
    cleaned: dict[str, str] = {}
    for raw_name, raw_value in raw.items():
        name = str(raw_name or "").strip()
        if not name:
            raise ProjectError("Schedule parameter names cannot be empty.")
        if isinstance(raw_value, (dict, list, tuple, set)):
            raise ProjectError(f"Parameter '{name}' must be a text value.")
        cleaned[name] = "" if raw_value is None else str(raw_value)
    if not cleaned:
        return {}
    project = load_project_file(key)
    known = {item["name"] for item in clean_params(project.get("params") or [])}
    unknown = sorted(name for name in cleaned if name not in known)
    if unknown:
        raise ProjectError(f"Unknown project parameter '{unknown[0]}'.")
    return cleaned


def set_schedule(
    project_path: str,
    enabled: bool,
    every_minutes: Any = DEFAULT_MINUTES,
    *,
    params: Any = None,
    alert_webhook: Any = "",
    missed_policy: Any = DEFAULT_MISSED_POLICY,
    schedule_mode: Any = DEFAULT_SCHEDULE_MODE,
    time_of_day: Any = DEFAULT_TIME_OF_DAY,
    weekdays: Any = None,
    timezone: Any = DEFAULT_TIMEZONE,
    alert_format: Any = "json",
    alert_email: Any = "",
    alert_on_success: Any = False,
    alert_retries: Any = DEFAULT_ALERT_RETRIES,
    folder: Any = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    key = _project_key(project_path)
    if not key:
        raise ProjectError("Choose a saved project before you set a schedule.")
    try:
        every = int(str(every_minutes).strip())
    except (TypeError, ValueError):
        raise ProjectError("Enter the interval as a whole number of minutes.") from None
    if every < MIN_MINUTES or every > MAX_MINUTES:
        raise ProjectError(
            f"The interval must be between {MIN_MINUTES} minute and {MAX_MINUTES // 1440} days ({MAX_MINUTES} minutes)."
        )
    policy = str(missed_policy or DEFAULT_MISSED_POLICY).strip()
    if policy not in MISSED_POLICIES:
        raise ProjectError("Missed-run policy must be 'skip' or 'run_once'.")
    webhook = validate_webhook_url(alert_webhook)
    mode = _clean_schedule_mode(schedule_mode)
    normalized_time = _clean_time_of_day(time_of_day)
    weekdays_list = _clean_weekdays(weekdays, required=(mode == "weekly"))
    zone_name = _clean_timezone(timezone)
    fmt = _clean_alert_format(alert_format)
    email = validate_email(alert_email)
    on_success = _clean_bool(alert_on_success, False)
    tries = _clean_alert_retries(alert_retries)
    schedule_params = _validate_schedule_params(key, params)
    data = _read_all(folder)
    previous = data.get(key)
    current = now or _now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    enabled = bool(enabled)
    last_run_at = previous.get("last_run_at") if previous else None
    next_run_at = None
    plan = {
        "every_minutes": every,
        "schedule_mode": mode,
        "time_of_day": normalized_time,
        "weekdays": weekdays_list,
        "timezone": zone_name,
    }
    if enabled:
        previous_next = _parse_time(previous.get("next_run_at")) if previous is not None else None
        keep_next = (
            previous is not None
            and previous.get("enabled")
            and previous.get("every_minutes") == every
            and previous.get("schedule_mode") == mode
            and previous.get("time_of_day") == normalized_time
            and previous.get("weekdays") == weekdays_list
            and previous.get("timezone") == zone_name
            and previous_next is not None
            and previous_next > current
        )
        if keep_next:
            next_run_at = previous.get("next_run_at")
        else:
            next_run_at = _iso(_next_occurrence(plan, current))
    entry = {
        "project_path": key,
        "enabled": enabled,
        "every_minutes": every,
        "last_run_at": last_run_at,
        "next_run_at": next_run_at,
        "params": schedule_params,
        "alert_webhook": webhook,
        "missed_policy": policy,
        "schedule_mode": mode,
        "time_of_day": normalized_time,
        "weekdays": weekdays_list,
        "timezone": zone_name,
        "alert_format": fmt,
        "alert_email": email,
        "alert_on_success": on_success,
        "alert_retries": tries,
    }
    data[key] = entry
    try:
        _write_all(data, folder)
    except OSError as exc:
        raise ProjectError(f"Could not save the schedule: {exc.strerror or exc}") from None
    return _with_upcoming(entry, now=current)


def _execute_scheduled_project(project_path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    project = load_project_file(project_path)
    base_dir = str(Path(project_path).resolve().parent)
    return run_project(
        project,
        base_dir,
        execute_exports=True,
        preview_limit=250,
        params=params or None,
        project_path=project_path,
    )


def _accepts_params(callback: Callable[..., Any]) -> bool:
    try:
        signature = inspect.signature(callback)
    except (TypeError, ValueError):
        return False
    try:
        signature.bind("project", {})
    except TypeError:
        return False
    return True


def _call_runner(runner: Callable[..., Any], key: str, params: dict[str, str]) -> dict[str, Any]:
    if _accepts_params(runner):
        return runner(key, dict(params))
    return runner(key)


def _effective_history_params(key: str, params: dict[str, str]) -> tuple[dict[str, str], dict[str, Any] | None]:
    project_data: dict[str, Any] | None = None
    if not Path(key).is_file():
        return dict(params), None
    try:
        project_data = load_project_file(key)
        return resolve_param_values(project_data, params), project_data
    except Exception:
        return dict(params), project_data


def _period_seconds(entry: dict[str, Any]) -> int:
    mode = _schedule_mode(entry)
    if mode == "daily":
        return 86400
    if mode == "weekly":
        return 7 * 86400
    return _interval_minutes(entry) * 60


def _advance_after(entry: dict[str, Any], current: datetime) -> str:
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if _schedule_mode(entry) == "interval":
        return _iso(current + timedelta(minutes=_interval_minutes(entry)))
    return _iso(_next_occurrence(entry, current))


def _has_alert_destination(entry: dict[str, Any]) -> bool:
    if str(entry.get("alert_format") or "json") == "email":
        return bool(str(entry.get("alert_email") or "").strip())
    return bool(str(entry.get("alert_webhook") or "").strip())


def _send_schedule_alert(entry: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any] | None:
    if not _has_alert_destination(entry):
        return None
    target = str(entry.get("alert_webhook") or "").strip()
    fmt = str(entry.get("alert_format") or "json").strip().lower()
    retries = entry.get("alert_retries", DEFAULT_ALERT_RETRIES)
    try:
        retry_count = int(str(retries).strip())
    except (TypeError, ValueError):
        retry_count = DEFAULT_ALERT_RETRIES
    retry_count = max(0, min(retry_count, MAX_ALERT_RETRIES))
    if fmt == "email":
        project_name = str(payload.get("project_name") or "project")
        subject = f"PyMorph Studio alert: {payload.get('event') or 'run-failed'} - {project_name}"
        return send_email_alert(
            entry.get("alert_email"),
            subject,
            alert_summary(payload),
            timeout=8.0,
        )
    return send_alert(target, payload, format=fmt, retries=retry_count, timeout=8.0)


def _stored_alert(result: dict[str, Any]) -> dict[str, Any]:
    stored = dict(result)
    if stored.get("attempts") == 1:
        stored.pop("attempts", None)
    return stored


def send_test_alert(
    project_path: str = "",
    *,
    alert_webhook: Any = "",
    alert_format: Any = "json",
    alert_email: Any = "",
    alert_retries: Any = DEFAULT_ALERT_RETRIES,
) -> dict[str, Any]:
    """Send one test alert with the given settings.

    Raises ``ProjectError`` when a setting is not valid. Delivery problems do
    not raise: they return ``ok=False`` with the error text. The test alert
    does not run the project, change run history, or save the schedule.
    """
    fmt = _clean_alert_format(alert_format)
    webhook = validate_webhook_url(alert_webhook)
    email = validate_email(alert_email)
    retries = _clean_alert_retries(alert_retries)
    key = _project_key(project_path) if str(project_path or "").strip() else ""
    project_name = Path(key).stem if key else "Untitled project"
    if key and Path(key).is_file():
        try:
            project = load_project_file(key)
            project_name = str(project.get("name") or project_name) or project_name
        except Exception:
            pass
    if fmt == "email":
        if not email:
            raise ProjectError("Enter an email address for the alert.")
        entry: dict[str, Any] = {"alert_format": "email", "alert_email": email}
    else:
        if not webhook:
            raise ProjectError("Enter a webhook URL for the alert.")
        entry = {"alert_format": fmt, "alert_webhook": webhook, "alert_retries": retries}
    payload = {
        "event": "test",
        "project": key,
        "project_name": project_name,
        "trigger": "test",
        "finished_at": _iso(_now()),
    }
    sent = _send_schedule_alert(entry, payload) or {"ok": False, "error": "No alert target is set."}
    result: dict[str, Any] = {"ok": bool(sent.get("ok")), "format": fmt, "error": sent.get("error")}
    if sent.get("status") is not None:
        result["status"] = sent.get("status")
    if sent.get("attempts") is not None:
        result["attempts"] = sent.get("attempts")
    return result


def run_due(
    *,
    now: datetime | None = None,
    folder: Any = None,
    execute: Callable[..., dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Run every enabled schedule that is due. Returns one summary per run."""
    current = now or _now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    data = _read_all(folder)
    due: list[tuple[str, bool]] = []
    for key, entry in data.items():
        if not entry.get("enabled"):
            continue
        next_time = _parse_time(entry.get("next_run_at"))
        if next_time is None or next_time > current:
            continue
        period = _period_seconds(entry)
        overdue_seconds = (current - next_time).total_seconds()
        missed = overdue_seconds >= period
        due.append((key, missed))
    if not due:
        return []
    runner = execute or _execute_scheduled_project
    reports: list[dict[str, Any]] = []
    for key, missed in due:
        entry = data[key]
        policy = entry.get("missed_policy", DEFAULT_MISSED_POLICY)
        if missed and policy == "skip":
            entry["next_run_at"] = _advance_after(entry, current)
            continue
        schedule_params = dict(entry.get("params") or {})
        result: dict[str, Any] | None = None
        error_text: str | None = None
        if not Path(key).is_file():
            error_text = f"Project file not found: {key}"
        else:
            lock = None
            try:
                lock = acquire_project_lock(key, owner="schedule")
            except LockBusy as exc:
                error_text = str(exc)
            except MorphError as exc:
                error_text = str(exc)
            if lock is not None and error_text is None:
                try:
                    result = _call_runner(runner, key, schedule_params)
                except MorphError as exc:
                    error_text = str(exc)
                except Exception as exc:  # Keep the scheduler alive after unexpected errors.
                    error_text = f"Unexpected error ({type(exc).__name__}): {exc}"
                finally:
                    lock.release()
        history_params, project_data = _effective_history_params(key, schedule_params)
        ok = bool(result and result.get("ok") and not error_text)
        extra: dict[str, Any] = {}
        project_name = ""
        if isinstance(project_data, dict):
            project_name = str(project_data.get("name") or "")
        project_name = project_name or Path(key).stem
        step_errors: list[dict[str, Any]] = []
        top_error: str | None = None
        if not ok:
            preview = make_entry(result, trigger="schedule", params=history_params, error=error_text)
            step_errors = preview.get("errors") or []
            top_error = error_text or (step_errors[0].get("error") if step_errors else None) or "One or more steps failed."
        if not ok and _has_alert_destination(entry):
            payload = {
                "event": "run-failed",
                "project": key,
                "project_name": project_name,
                "trigger": "schedule",
                "error": top_error,
                "errors": step_errors,
                "params": history_params,
                "finished_at": _iso(_now()),
            }
            sent = _send_schedule_alert(entry, payload)
            if sent is not None:
                extra["alert"] = _stored_alert(sent)
        elif ok and entry.get("alert_on_success") and _has_alert_destination(entry):
            payload = {
                "event": "run-succeeded",
                "project": key,
                "project_name": project_name,
                "trigger": "schedule",
                "params": history_params,
                "finished_at": _iso(_now()),
            }
            sent = _send_schedule_alert(entry, payload)
            if sent is not None:
                extra["alert"] = _stored_alert(sent)
        entry_report = record_run(
            key,
            result,
            trigger="schedule",
            params=history_params,
            error=error_text,
            extra=extra or None,
        )
        if extra.get("alert") is not None:
            # Keep the returned history entry and the stored entry in sync.
            reports_alert = extra["alert"]
            if entry_report is not None:
                entry_report["alert"] = reports_alert
        reports.append(
            {
                "project_path": key,
                "ok": ok,
                "error": error_text or (None if ok else "One or more steps failed."),
            }
        )
        entry["last_run_at"] = _iso(current)
        entry["next_run_at"] = _advance_after(entry, current)
    try:
        _write_all(data, folder)
    except OSError:
        traceback.print_exc()
    return reports


class SchedulerThread(threading.Thread):
    """Background thread that calls run_due every few seconds."""

    def __init__(self, interval: float = SCHEDULER_POLL_SECONDS) -> None:
        super().__init__(name="pymorph-scheduler", daemon=True)
        self.interval = max(0.2, float(interval))
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:  # noqa: D102
        while not self._stop_event.wait(self.interval):
            try:
                # A headless scheduler holds this lock for its whole lifetime.
                # When it is active, the app leaves schedule runs to it.
                lock = try_acquire_scheduler_lock(owner="app")
                if lock is None:
                    continue
                try:
                    run_due()
                finally:
                    lock.release()
            except Exception:  # pragma: no cover - keep the server alive
                traceback.print_exc()
