"""Interactive command-line interface for mouse profiles."""

import time
from pathlib import Path

from keyboard import has_accessibility_permission

from . import automation, storage
from .models import ClickData, Profile


MAX_RUNS = 100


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


def choose_profile() -> Path | None:
    profiles = storage.available_profiles()
    if not profiles:
        print("No saved profiles yet.")
        return None

    print("\nSaved profiles:")
    for index, path in enumerate(profiles, start=1):
        print(f"  {index}. {storage.describe_profile(path)}")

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
        path = storage.profile_path(name)
    except ValueError as error:
        print(error)
        return

    if path.exists() and not confirm(f"'{path.stem}' already exists. Replace it?"):
        print("Save cancelled.")
        return

    print("\nSave mode starts in 3 seconds.")
    print("Click or drag with either mouse button, then press Escape to stop.\n")
    time.sleep(3)
    print("Recording clicks now...")
    clicks = automation.record_clicks()
    if not clicks:
        print("No clicks were recorded; profile was not saved.")
        return

    saved_path = storage.save_profile(name, clicks)
    print(f"Saved {len(clicks)} step(s) as '{saved_path.stem}'.")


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
    current_size = tuple(float(value) for value in automation.get_main_display_size())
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
            return automation.scale_clicks(clicks, saved_size, current_size)
        if choice == "o":
            return clicks
        if choice == "c":
            return None
        print("Please choose s, o, or c.")


def run_profile() -> None:
    path = choose_profile()
    if path is None:
        return
    try:
        profile = storage.load_profile(path)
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
    if automation.wait_or_escape(3):
        print("Playback cancelled.")
        return

    for run_number in range(1, runs + 1):
        if runs > 1:
            print(f"Run {run_number}/{runs}")
        if not automation.play_clicks(clicks, speed):
            storage.record_run_result(path, profile, "cancelled")
            print("Playback cancelled.")
            return
        storage.record_run_result(path, profile, "completed")
        if run_number < runs:
            final_position = automation.action_end_position(clicks[-1])
            if automation.wait_for_playback_abort(gap, final_position):
                print("Playback cancelled.")
                return
    print("Profile finished.")


def print_profile_details(path: Path, profile: Profile) -> None:
    print(f"\nProfile: {profile.get('name') or path.stem}")
    print(f"File: {path.name}")
    print(f"Steps: {len(profile['clicks'])}")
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


def print_click_steps(clicks: list[ClickData]) -> None:
    print("\nProfile steps:")
    for index, (click_data, delay) in enumerate(
        zip(clicks, automation.click_delays(clicks)), start=1
    ):
        x = float(click_data["x"])
        y = float(click_data["y"])
        button = click_data.get("button", "left")
        if click_data.get("action") == "drag":
            end_x = float(click_data["end_x"])
            end_y = float(click_data["end_y"])
            duration = float(click_data["duration"])
            description = (
                f"{button.title()} drag ({x:.0f}, {y:.0f}) -> "
                f"({end_x:.0f}, {end_y:.0f}) over {duration:.2f}s"
            )
        else:
            description = f"{button.title()} click ({x:.0f}, {y:.0f})"
        print(f"  {index}. {description}  delay {delay:.2f}s")


def choose_step(clicks: list[ClickData], prompt: str) -> int | None:
    """Ask for a displayed step number and return its zero-based position."""
    while True:
        value = input(f"{prompt} (1-{len(clicks)}, or b to cancel): ").strip().lower()
        if value == "b":
            return None
        if value.isdigit() and 1 <= int(value) <= len(clicks):
            return int(value) - 1
        print("Please enter one of the step numbers shown above.")


def preview_step(profile: Profile, position: int) -> bool:
    """Preview one click; return False when the user cancels."""
    clicks = prepare_clicks_for_display(profile)
    if clicks is None:
        print("Preview cancelled.")
        return False

    click_data = clicks[position]
    print(f"Testing step {position + 1} in 3 seconds. Press Escape to cancel.")
    if automation.wait_or_escape(3):
        print("Preview cancelled.")
        return False
    if not automation.perform_action(click_data):
        print("Preview cancelled.")
        return False
    action = click_data.get("action", "click")
    print(f"Step {position + 1} tested ({action}).")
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
            automation.move_click(clicks, source, destination)
            storage.save_edited_profile(path, profile)
            print("Step moved.")
        elif choice == "d":
            if len(clicks) == 1:
                print("A profile must contain at least one click.")
                continue
            position = choose_step(clicks, "Step to delete")
            if position is None:
                continue
            if confirm(f"Delete step {position + 1}?"):
                automation.delete_click(clicks, position)
                storage.save_edited_profile(path, profile)
                print("Step deleted.")
        elif choice == "b":
            return
        else:
            print("Please choose t, m, d, or b.")


def rename_profile(path: Path, profile: Profile) -> Path:
    new_name = input("New profile name: ").strip()
    try:
        new_path = storage.profile_path(new_name)
    except ValueError as error:
        print(error)
        return path
    if new_path != path and new_path.exists():
        print(f"A profile named '{new_path.stem}' already exists.")
        return path

    profile["name"] = new_name
    storage.write_profile(new_path, profile)
    if new_path != path:
        path.unlink()
    print(f"Renamed profile to '{new_path.stem}'.")
    return new_path


def manage_profiles() -> None:
    path = choose_profile()
    if path is None:
        return
    try:
        profile = storage.load_profile(path)
    except ValueError as error:
        print(error)
        return

    while True:
        print_profile_details(path, profile)
        choice = input(
            "[e] Edit steps  [r] Rename  [d] Delete  [b] Back: "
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
