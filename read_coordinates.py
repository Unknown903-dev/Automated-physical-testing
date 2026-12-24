"""Record, manage, and replay named mouse-click profiles on macOS."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from keyboard import (
    ESCAPE,
    click,
    get_main_display_size,
    get_mouse_location,
    has_accessibility_permission,
    is_key_down,
    is_mouse_button_down,
)


PROFILE_DIR = Path(__file__).resolve().parent / "profiles"
POLL_INTERVAL = 0.01
MAX_RUNS = 100
MOUSE_ABORT_DISTANCE = 25

Profile = dict[str, Any]


class ClickData(TypedDict, total=False):
    x: float
    y: float
    time: float
    button: str


def profile_path(name: str) -> Path:
    """Return a safe JSON path for a user-supplied profile name."""
    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("._")
    if not clean_name:
        raise ValueError("Profile name must contain a letter or number.")
    return PROFILE_DIR / f"{clean_name}.json"


def available_profiles() -> list[Path]:
    PROFILE_DIR.mkdir(exist_ok=True)
    return sorted(PROFILE_DIR.glob("*.json"), key=lambda path: path.stem.lower())


def record_clicks() -> list[ClickData]:
    """Record global left- and right-button presses until Escape is pressed."""
    clicks: list[ClickData] = []
    buttons = ("left", "right")
    was_down = {button: is_mouse_button_down(button) for button in buttons}
    started_at = time.monotonic()

    while not is_key_down(ESCAPE):
        for button in buttons:
            is_down = is_mouse_button_down(button)
            if is_down and not was_down[button]:
                x, y = get_mouse_location()
                clicks.append(
                    {
                        "x": round(x, 2),
                        "y": round(y, 2),
                        "time": round(time.monotonic() - started_at, 3),
                        "button": button,
                    }
                )
                label = f"{button.title()} click"
                print(f"  Saved {label} {len(clicks)}: ({x:.0f}, {y:.0f})")
            was_down[button] = is_down
        time.sleep(POLL_INTERVAL)
    return clicks


def wait_or_escape(seconds: float) -> bool:
    """Wait up to `seconds`; return True if Escape is pressed while waiting."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if is_key_down(ESCAPE):
            return True
        remaining = max(deadline - time.monotonic(), 0)
        time.sleep(min(POLL_INTERVAL, remaining))
    return False


def wait_for_playback_abort(
    seconds: float, expected_position: tuple[float, float]
) -> bool:
    """Return True if Escape is pressed or the mouse is deliberately moved."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if is_key_down(ESCAPE):
            return True
        x, y = get_mouse_location()
        distance_squared = (x - expected_position[0]) ** 2 + (
            y - expected_position[1]
        ) ** 2
        if distance_squared > MOUSE_ABORT_DISTANCE**2:
            return True
        remaining = max(deadline - time.monotonic(), 0)
        time.sleep(min(POLL_INTERVAL, remaining))
    return False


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
        run_history = profile.get("run_history")
        if run_history is not None:
            if not isinstance(run_history, dict):
                raise TypeError("'run_history' must be an object")
            for field in ("attempts", "completed", "cancelled"):
                int(run_history.get(field, 0))
            if run_history.get("last_status") not in (None, "completed", "cancelled"):
                raise ValueError("unsupported run status")
        return profile
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Could not read profile '{path.stem}': {error}") from error


def describe_profile(path: Path) -> str:
    try:
        profile = load_profile(path)
        count = len(profile["clicks"])
        click_label = "click" if count == 1 else "clicks"
        return f"{path.stem} ({count} {click_label})"
    except ValueError:
        return f"{path.stem} (unreadable)"


def choose_profile() -> Path | None:
    profiles = available_profiles()
    if not profiles:
        print("No saved profiles yet.")
        return None

    print("\nSaved profiles:")
    for index, path in enumerate(profiles, start=1):
        print(f"  {index}. {describe_profile(path)}")

    while True:
        choice = input("Select a profile number (or q to cancel): ").strip().lower()
        if choice == "q":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(profiles):
            return profiles[int(choice) - 1]
        print("Please enter one of the numbers shown above.")


def create_profile() -> None:
    name = input("Profile/file name: ").strip()
    try:
        path = profile_path(name)
    except ValueError as error:
        print(error)
        return

    if path.exists() and not confirm(f"'{path.stem}' already exists. Replace it?"):
        print("Save cancelled.")
        return

    print("\nSave mode starts in 3 seconds.")
    print("Left- or right-click each location, then press Escape to stop.\n")
    time.sleep(3)
    print("Recording clicks now...")
    clicks = record_clicks()
    if not clicks:
        print("No clicks were recorded; profile was not saved.")
        return

    saved_path = save_profile(name, clicks)
    print(f"Saved {len(clicks)} click(s) as '{saved_path.stem}'.")


def confirm(message: str) -> bool:
    return input(f"{message} [y/N]: ").strip().lower() == "y"


def read_number(prompt: str, default: float, minimum: float, maximum: float) -> float:
    while True:
        value = input(prompt).strip()
        if not value:
            return default
        try:
            number = float(value)
        except ValueError:
            print("Please enter a number.")
            continue
        if minimum <= number <= maximum:
            return number
        print(f"Please enter a value from {minimum:g} to {maximum:g}.")


def read_integer(prompt: str, default: int, minimum: int, maximum: int) -> int:
    while True:
        value = input(prompt).strip()
        if not value:
            return default
        if value.isdigit() and minimum <= int(value) <= maximum:
            return int(value)
        print(f"Please enter a whole number from {minimum} to {maximum}.")


def playback_options() -> tuple[int, float, float]:
    customize = input(
        "Press Enter to run once at normal speed, or c to customize: "
    ).strip().lower()
    if customize != "c":
        return 1, 1.0, 0.0

    runs = read_integer(f"Number of runs [1, max {MAX_RUNS}]: ", 1, 1, MAX_RUNS)
    speed = read_number("Playback speed [1.0]: ", 1.0, 0.1, 10.0)
    gap = 0.0
    if runs > 1:
        gap = read_number("Seconds between runs [1.0]: ", 1.0, 0.0, 60.0)
    return runs, speed, gap


def display_changed(profile: Profile) -> bool:
    saved_display = profile.get("display")
    if not isinstance(saved_display, dict):
        return False
    current_width, current_height = get_main_display_size()
    if current_width <= 0 or current_height <= 0:
        return False
    return (
        saved_display.get("width") != current_width
        or saved_display.get("height") != current_height
    )


def scale_clicks(
    clicks: list[ClickData],
    saved_size: tuple[float, float],
    current_size: tuple[float, float],
) -> list[ClickData]:
    """Return a scaled copy of click coordinates without changing the profile."""
    x_scale = current_size[0] / saved_size[0]
    y_scale = current_size[1] / saved_size[1]
    scaled_clicks = []
    for click_data in clicks:
        scaled_click = click_data.copy()
        scaled_click["x"] = round(float(click_data["x"]) * x_scale, 2)
        scaled_click["y"] = round(float(click_data["y"]) * y_scale, 2)
        scaled_clicks.append(scaled_click)
    return scaled_clicks


def prepare_clicks_for_display(profile: Profile) -> list[ClickData] | None:
    """Offer safe playback choices when the main display size has changed."""
    clicks = profile["clicks"]
    saved_display = profile.get("display")
    if not isinstance(saved_display, dict):
        return clicks

    saved_size = (
        float(saved_display.get("width", 0)),
        float(saved_display.get("height", 0)),
    )
    current_size = tuple(float(value) for value in get_main_display_size())
    if min(*saved_size, *current_size) <= 0 or saved_size == current_size:
        return clicks

    print(
        "Warning: display changed from "
        f"{saved_size[0]:g} x {saved_size[1]:g} to "
        f"{current_size[0]:g} x {current_size[1]:g}."
    )
    while True:
        choice = input(
            "[s] Scale coordinates  [o] Use originals  [c] Cancel: "
        ).strip().lower()
        if choice == "s":
            print("Coordinates will be scaled for this run only.")
            return scale_clicks(clicks, saved_size, current_size)
        if choice == "o":
            return clicks
        if choice == "c":
            return None
        print("Please choose s, o, or c.")


def play_clicks(clicks: list[ClickData], speed: float) -> bool:
    """Play one sequence; return False if the user cancels playback."""
    previous_time = 0.0
    expected_position = get_mouse_location()
    for index, click_data in enumerate(clicks, start=1):
        recorded_time = float(click_data.get("time", previous_time))
        delay = min(max(recorded_time - previous_time, 0.05) / speed, 5.0)
        if wait_for_playback_abort(delay, expected_position):
            return False
        x = float(click_data["x"])
        y = float(click_data["y"])
        click(x, y, button=click_data.get("button", "left"))
        expected_position = (x, y)
        previous_time = recorded_time
        print(f"  Click {index}/{len(clicks)}")
    return True


def run_profile() -> None:
    path = choose_profile()
    if path is None:
        return
    try:
        profile = load_profile(path)
    except ValueError as error:
        print(error)
        return

    if not profile["clicks"]:
        print("That profile contains no clicks.")
        return
    clicks = prepare_clicks_for_display(profile)
    if clicks is None:
        print("Playback cancelled.")
        return

    runs, speed, gap = playback_options()
    print(f"Running '{path.stem}' in 3 seconds. Press Escape to cancel.")
    print("Once playback starts, moving the mouse will also stop it.")
    if wait_or_escape(3):
        print("Playback cancelled.")
        return

    for run_number in range(1, runs + 1):
        if runs > 1:
            print(f"Run {run_number}/{runs}")
        if not play_clicks(clicks, speed):
            record_run_result(path, profile, "cancelled")
            print("Playback cancelled.")
            return
        record_run_result(path, profile, "completed")
        if run_number < runs:
            final_position = (float(clicks[-1]["x"]), float(clicks[-1]["y"]))
            if wait_for_playback_abort(gap, final_position):
                print("Playback cancelled.")
                return
    print("Profile finished.")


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


def print_profile_details(path: Path, profile: Profile) -> None:
    print(f"\nProfile: {profile.get('name') or path.stem}")
    print(f"File: {path.name}")
    print(f"Clicks: {len(profile['clicks'])}")
    if profile.get("created_at"):
        print(f"Created: {profile['created_at']}")
    display = profile.get("display")
    if isinstance(display, dict):
        print(f"Display: {display.get('width')} x {display.get('height')}")
    run_history = profile.get("run_history")
    if isinstance(run_history, dict) and run_history.get("attempts"):
        completed = int(run_history.get("completed", 0))
        attempts = int(run_history["attempts"])
        print(f"Runs: {completed} completed / {attempts} attempted")
        print(
            f"Last run: {run_history.get('last_run_at')} "
            f"({run_history.get('last_status')})"
        )
    else:
        print("Runs: Never")


def click_delays(clicks: list[ClickData]) -> list[float]:
    """Return the delay before each click, including older untimed profiles."""
    delays = []
    previous_time = 0.0
    for click_data in clicks:
        recorded_time = float(click_data.get("time", previous_time + 0.05))
        delays.append(max(recorded_time - previous_time, 0.05))
        previous_time = max(recorded_time, previous_time)
    return delays


def apply_click_delays(clicks: list[ClickData], delays: list[float]) -> None:
    """Convert per-click delays back to the profile's cumulative timestamps."""
    elapsed = 0.0
    for click_data, delay in zip(clicks, delays):
        elapsed += delay
        click_data["time"] = round(elapsed, 3)


def move_click(clicks: list[ClickData], source: int, destination: int) -> None:
    """Move a click using zero-based positions while preserving its delay."""
    delays = click_delays(clicks)
    click_data = clicks.pop(source)
    delay = delays.pop(source)
    clicks.insert(destination, click_data)
    delays.insert(destination, delay)
    apply_click_delays(clicks, delays)


def delete_click(clicks: list[ClickData], position: int) -> None:
    """Delete a click using a zero-based position and keep remaining timing."""
    delays = click_delays(clicks)
    clicks.pop(position)
    delays.pop(position)
    apply_click_delays(clicks, delays)


def print_click_steps(clicks: list[ClickData]) -> None:
    print("\nClick steps:")
    for index, (click_data, delay) in enumerate(
        zip(clicks, click_delays(clicks)), start=1
    ):
        x = float(click_data["x"])
        y = float(click_data["y"])
        button = click_data.get("button", "left")
        print(
            f"  {index}. {button.title()} ({x:.0f}, {y:.0f})  delay {delay:.2f}s"
        )


def choose_step(clicks: list[ClickData], prompt: str) -> int | None:
    """Ask for a displayed step number and return its zero-based position."""
    while True:
        value = input(f"{prompt} (1-{len(clicks)}, or b to cancel): ").strip().lower()
        if value == "b":
            return None
        if value.isdigit() and 1 <= int(value) <= len(clicks):
            return int(value) - 1
        print("Please enter one of the step numbers shown above.")


def save_edited_profile(path: Path, profile: Profile) -> None:
    profile["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_profile(path, profile)


def preview_step(profile: Profile, position: int) -> bool:
    """Preview one click; return False when the user cancels."""
    clicks = prepare_clicks_for_display(profile)
    if clicks is None:
        print("Preview cancelled.")
        return False

    click_data = clicks[position]
    button = click_data.get("button", "left")
    print(f"Testing step {position + 1} in 3 seconds. Press Escape to cancel.")
    if wait_or_escape(3):
        print("Preview cancelled.")
        return False
    click(
        float(click_data["x"]),
        float(click_data["y"]),
        button=button,
    )
    print(f"Step {position + 1} tested ({button} click).")
    return True


def edit_profile_steps(path: Path, profile: Profile) -> None:
    clicks = profile["clicks"]
    while True:
        print_click_steps(clicks)
        choice = input(
            "[t] Test  [m] Move  [d] Delete  [b] Back: "
        ).strip().lower()
        if choice == "t":
            position = choose_step(clicks, "Step to test")
            if position is not None:
                preview_step(profile, position)
        elif choice == "m":
            source = choose_step(clicks, "Step to move")
            if source is None:
                continue
            destination = choose_step(clicks, "New position")
            if destination is None:
                continue
            move_click(clicks, source, destination)
            save_edited_profile(path, profile)
            print("Step moved.")
        elif choice == "d":
            if len(clicks) == 1:
                print("A profile must contain at least one click.")
                continue
            position = choose_step(clicks, "Step to delete")
            if position is None:
                continue
            if confirm(f"Delete step {position + 1}?"):
                delete_click(clicks, position)
                save_edited_profile(path, profile)
                print("Step deleted.")
        elif choice == "b":
            return
        else:
            print("Please choose t, m, d, or b.")


def rename_profile(path: Path, profile: Profile) -> Path:
    new_name = input("New profile name: ").strip()
    try:
        new_path = profile_path(new_name)
    except ValueError as error:
        print(error)
        return path
    if new_path != path and new_path.exists():
        print(f"A profile named '{new_path.stem}' already exists.")
        return path

    profile["name"] = new_name
    write_profile(new_path, profile)
    if new_path != path:
        path.unlink()
    print(f"Renamed profile to '{new_path.stem}'.")
    return new_path


def manage_profiles() -> None:
    path = choose_profile()
    if path is None:
        return
    try:
        profile = load_profile(path)
    except ValueError as error:
        print(error)
        return

    while True:
        print_profile_details(path, profile)
        choice = input(
            "[e] Edit clicks  [r] Rename  [d] Delete  [b] Back: "
        ).strip().lower()
        if choice == "e":
            edit_profile_steps(path, profile)
        elif choice == "r":
            path = rename_profile(path, profile)
        elif choice == "d":
            if confirm(f"Delete '{path.stem}' permanently?"):
                path.unlink()
                print("Profile deleted.")
                return
        elif choice == "b":
            return
        else:
            print("Please choose e, r, d, or b.")


def show_permission_warning() -> None:
    if has_accessibility_permission():
        return
    print("\nPermission needed: macOS has not granted Accessibility access.")
    print("Enable your terminal in System Settings > Privacy & Security >")
    print("Accessibility, then restart the terminal.\n")


def main() -> None:
    print("Mouse Profile Recorder")
    show_permission_warning()
    if confirm("Would you like to save a new profile?"):
        create_profile()

    actions = {"1": create_profile, "2": run_profile, "3": manage_profiles}
    while True:
        print("\n1. Save a new profile")
        print("2. Run a saved profile")
        print("3. Manage profiles")
        print("q. Quit")
        choice = input("Choose an option: ").strip().lower()
        if choice == "q":
            print("Goodbye.")
            return
        action = actions.get(choice)
        if action:
            action()
        else:
            print("Please choose 1, 2, 3, or q.")


if __name__ == "__main__":
    main()
