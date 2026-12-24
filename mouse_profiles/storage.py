"""JSON persistence and validation for mouse profiles."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from keyboard import get_main_display_size

from .models import ClickData, Profile


PROFILE_DIR = Path(__file__).resolve().parent.parent / "profiles"


def profile_path(name: str) -> Path:
    """Return a safe JSON path for a user-supplied profile name."""
    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("._")
    if not clean_name:
        raise ValueError("Profile name must contain a letter or number.")
    return PROFILE_DIR / f"{clean_name}.json"


def available_profiles() -> list[Path]:
    PROFILE_DIR.mkdir(exist_ok=True)
    return sorted(PROFILE_DIR.glob("*.json"), key=lambda path: path.stem.lower())


def new_profile(name: str, clicks: list[ClickData]) -> Profile:
    width, height = get_main_display_size()
    profile = {
        "version": 1,
        "name": name.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "clicks": clicks,
    }
    if width > 0 and height > 0:
        profile["display"] = {"width": width, "height": height}
    return profile


def write_profile(path: Path, profile: Profile) -> None:
    """Safely write a profile without leaving a partially written JSON file."""
    PROFILE_DIR.mkdir(exist_ok=True)
    temporary_path = path.with_suffix(".json.tmp")
    contents = json.dumps(profile, indent=2) + "\n"
    temporary_path.write_text(contents, encoding="utf-8")
    temporary_path.replace(path)


def save_profile(name: str, clicks: list[ClickData]) -> Path:
    path = profile_path(name)
    write_profile(path, new_profile(name, clicks))
    return path


def load_profile(path: Path) -> Profile:
    """Load a profile, including profiles created by the original version."""
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
        _validate_profile(profile)
        return profile
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Could not read profile '{path.stem}': {error}") from error


def _validate_profile(profile: Profile) -> None:
    clicks = profile["clicks"]
    if not isinstance(clicks, list):
        raise TypeError("'clicks' must be a list")
    for click_data in clicks:
        float(click_data["x"])
        float(click_data["y"])
        if "time" in click_data:
            float(click_data["time"])
        if click_data.get("button", "left") not in ("left", "right"):
            raise ValueError("unsupported mouse button")
        action = click_data.get("action", "click")
        if action not in ("click", "drag"):
            raise ValueError("unsupported mouse action")
        if action == "drag":
            float(click_data["end_x"])
            float(click_data["end_y"])
            if float(click_data["duration"]) < 0:
                raise ValueError("drag duration cannot be negative")

    run_history = profile.get("run_history")
    if run_history is None:
        return
    if not isinstance(run_history, dict):
        raise TypeError("'run_history' must be an object")
    for field in ("attempts", "completed", "cancelled"):
        int(run_history.get(field, 0))
    if run_history.get("last_status") not in (None, "completed", "cancelled"):
        raise ValueError("unsupported run status")


def describe_profile(path: Path) -> str:
    try:
        profile = load_profile(path)
        count = len(profile["clicks"])
        step_label = "step" if count == 1 else "steps"
        return f"{path.stem} ({count} {step_label})"
    except ValueError:
        return f"{path.stem} (unreadable)"


def record_run_result(path: Path, profile: Profile, status: str) -> None:
    """Update a profile's compact playback statistics."""
    if status not in ("completed", "cancelled"):
        raise ValueError(f"Unsupported run status: {status}")

    run_history = profile.setdefault("run_history", {})
    run_history["attempts"] = int(run_history.get("attempts", 0)) + 1
    run_history[status] = int(run_history.get(status, 0)) + 1
    run_history["last_status"] = status
    run_history["last_run_at"] = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )
    write_profile(path, profile)


def save_edited_profile(path: Path, profile: Profile) -> None:
    profile["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_profile(path, profile)
