"""Install/uninstall/status for this repository's own launchd agent only (never touches other labels).

macOS only. The label defaults to `local.macro-research-lab` and can be set with `MACRO_LAUNCHD_LABEL` (for example
to keep managing an agent installed under an earlier label). On Linux, schedule `macro run-scheduled` with cron or a
systemd timer instead (docs/operations.md).
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from macro_lab import config

DEFAULT_LABEL = "local.macro-research-lab"


def label() -> str:
    return os.environ.get("MACRO_LAUNCHD_LABEL") or DEFAULT_LABEL


# Local machine time is America/New_York. Weekdays: post-08:30 releases, mid-morning, after H.4.1/H.15, evening.
SLOTS = [(8, 45), (10, 15), (16, 50), (18, 30)]
SATURDAY = (10, 0)  # catches a missed weekly report


def agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def plist_path() -> Path:
    return agents_dir() / f"{label()}.plist"


def other_agents() -> list[Path]:
    """Agents for this project installed under a different label (installing a second one would double-run jobs)."""
    return sorted(p for p in agents_dir().glob("*macro-research-lab*.plist") if p.stem != label())


def render() -> dict:
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    log = config.data_dir() / "logs" / "scheduler.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    intervals = [{"Weekday": d, "Hour": h, "Minute": m} for d in range(1, 6) for h, m in SLOTS]
    intervals.append({"Weekday": 6, "Hour": SATURDAY[0], "Minute": SATURDAY[1]})
    return {
        "Label": label(),
        "ProgramArguments": [uv, "run", "--frozen", "macro", "run-scheduled"],
        "WorkingDirectory": str(config.REPO_ROOT),
        "StartCalendarInterval": intervals,
        "EnvironmentVariables": {"PATH": f"{Path(uv).parent}:/usr/bin:/bin"},
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
        "ProcessType": "Background",
    }


def manage(action: str) -> str:
    if sys.platform != "darwin":
        return "launchd is macOS-only: schedule `uv run --frozen macro run-scheduled` with cron or a systemd timer (docs/operations.md)."
    lbl = label()
    target = f"gui/{os.getuid()}"
    others = other_agents()
    note = (
        f" Other agents for this project exist under different labels: {', '.join(p.stem for p in others)}"
        " (set MACRO_LAUNCHD_LABEL to manage one of them)."
        if others
        else ""
    )
    if action == "install":
        if others:
            return "Not installed: a second agent would run every job twice." + note
        p = plist_path()
        subprocess.run(["launchctl", "bootout", f"{target}/{lbl}"], capture_output=True)  # our label only
        p.write_bytes(plistlib.dumps(render()))
        r = subprocess.run(["launchctl", "bootstrap", target, str(p)], capture_output=True, text=True)
        return f"Installed {p}" if r.returncode == 0 else f"bootstrap failed: {r.stderr.strip()}"
    if action == "uninstall":
        subprocess.run(["launchctl", "bootout", f"{target}/{lbl}"], capture_output=True)
        plist_path().unlink(missing_ok=True)
        return f"Removed {lbl}"
    r = subprocess.run(["launchctl", "print", f"{target}/{lbl}"], capture_output=True, text=True)
    return r.stdout[:1500] if r.returncode == 0 else f"{lbl} not loaded.{note}"
