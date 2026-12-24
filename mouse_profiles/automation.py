"""Mouse recording, playback, and click-sequence transformations."""

import time

from keyboard import (
    ESCAPE,
    click,
    get_main_display_size,
    get_mouse_location,
    is_key_down,
    is_mouse_button_down,
)

from .models import ClickData, Profile


POLL_INTERVAL = 0.01
MOUSE_ABORT_DISTANCE = 25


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
