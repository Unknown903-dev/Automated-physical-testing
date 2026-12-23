"""Record and replay named mouse-click profiles on macOS."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from keyboard import ESCAPE, Click, get_mouse_location, is_key_down, is_left_mouse_down


PROFILE_DIR = Path(__file__).resolve().parent / "profiles"
POLL_INTERVAL = 0.01


def profile_path(name: str) -> Path:
    """Return a safe JSON path for a user-supplied profile name."""
    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("._")
    if not clean_name:
        raise ValueError("Profile name must contain a letter or number.")
    return PROFILE_DIR / f"{clean_name}.json"


def available_profiles() -> list[Path]:
    PROFILE_DIR.mkdir(exist_ok=True)
    return sorted(PROFILE_DIR.glob("*.json"), key=lambda path: path.stem.lower())


def record_clicks() -> list[dict[str, float]]:
    """Record global left-button presses until Escape is pressed."""
    clicks: list[dict[str, float]] = []
    was_down = is_left_mouse_down()
    started_at = time.monotonic()
    while not is_key_down(ESCAPE):
        is_down = is_left_mouse_down()
        if is_down and not was_down:
            x, y = get_mouse_location()
            clicks.append(
                {
                    "x": round(x, 2),
                    "y": round(y, 2),
                    "time": round(time.monotonic() - started_at, 3),
                }
            )
            print(f"  saved click {len(clicks)}: ({x:.0f}, {y:.0f})")
        was_down = is_down
        time.sleep(POLL_INTERVAL)
    return clicks


def wait_or_escape(seconds: float) -> bool:
    """Wait up to `seconds`; return True if Escape is pressed while waiting."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if is_key_down(ESCAPE):
            return True
        time.sleep(min(POLL_INTERVAL, max(deadline - time.monotonic(), 0)))
    return False


def save_profile(name: str, clicks: list[dict[str, float]]) -> Path:
    path = profile_path(name)
    PROFILE_DIR.mkdir(exist_ok=True)
    contents = {"name": name.strip(), "clicks": clicks}
    path.write_text(json.dumps(contents, indent=2) + "\n", encoding="utf-8")
    return path


def load_profile(path: Path) -> list[dict[str, float]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        clicks = data["clicks"]
        for click in clicks:
            float(click["x"])
            float(click["y"])
        return clicks
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Could not read profile '{path.stem}': {error}") from error


def choose_profile() -> Path | None:
    profiles = available_profiles()
    if not profiles:
        print("No saved profiles yet.")
        return None

    print("\nSaved profiles:")
    for index, path in enumerate(profiles, start=1):
        print(f"  {index}. {path.stem}")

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

    if path.exists():
        replace = input(f"'{path.stem}' already exists. Replace it? [y/N]: ").lower()
        if replace != "y":
            print("Save cancelled.")
            return

    print("\nSave mode starts in 3 seconds.")
    print("Click every location you want to save, then press Escape to stop.\n")
    time.sleep(3)
    print("Recording clicks now...")
    clicks = record_clicks()
    if not clicks:
        print("No clicks were recorded; profile was not saved.")
        return

    saved_path = save_profile(name, clicks)
    print(f"Saved {len(clicks)} click(s) as '{saved_path.stem}'.")


def run_profile() -> None:
    path = choose_profile()
    if path is None:
        return
    try:
        clicks = load_profile(path)
    except ValueError as error:
        print(error)
        return

    if not clicks:
        print("That profile contains no clicks.")
        return

    print(f"Running '{path.stem}' in 3 seconds. Press Escape to cancel.")
    if wait_or_escape(3):
        print("Playback cancelled.")
        return
    previous_time = 0.0
    for index, click in enumerate(clicks, start=1):
        recorded_time = float(click.get("time", previous_time))
        # Reproduce click timing, but avoid unexpectedly long saved pauses.
        delay = min(max(recorded_time - previous_time, 0.05), 5.0)
        if wait_or_escape(delay):
            print("Playback cancelled.")
            return
        Click(float(click["x"]), float(click["y"]))
        previous_time = recorded_time
        print(f"  ran click {index}/{len(clicks)}")
    print("Profile finished.")


def main() -> None:
    print("Mouse Profile Recorder")
    save_now = input("Would you like to save a new profile? [y/N]: ").strip().lower()
    if save_now == "y":
        create_profile()

    while True:
        print("\n1. Save a new profile")
        print("2. Run a saved profile")
        print("3. List saved profiles")
        print("q. Quit")
        choice = input("Choose an option: ").strip().lower()
        if choice == "1":
            create_profile()
        elif choice == "2":
            run_profile()
        elif choice == "3":
            profiles = available_profiles()
            print("\n".join(path.stem for path in profiles) or "No saved profiles yet.")
        elif choice == "q":
            print("Goodbye.")
            return
        else:
            print("Please choose 1, 2, 3, or q.")


if __name__ == "__main__":
    main()
