"""Mouse recording, playback, and click-sequence transformations."""

import time

from keyboard import (
    ESCAPE,
    click,
    drag,
    get_main_display_size,
    get_mouse_location,
    is_key_down,
    is_mouse_button_down,
)

from .models import ClickData, Profile


POLL_INTERVAL = 0.01
MOUSE_ABORT_DISTANCE = 25
DRAG_RECORD_DISTANCE = 8


def record_clicks() -> list[ClickData]:
    """Record global clicks and drags until Escape is pressed."""
    clicks: list[ClickData] = []
    buttons = ("left", "right")
    was_down = {button: is_mouse_button_down(button) for button in buttons}
    pressed: dict[str, tuple[float, float, float, float]] = {}
    started_at = time.monotonic()

    while not is_key_down(ESCAPE):
        for button in buttons:
            is_down = is_mouse_button_down(button)
            if is_down and not was_down[button]:
                x, y = get_mouse_location()
                pressed_at = time.monotonic()
                pressed[button] = (x, y, pressed_at - started_at, pressed_at)
            elif not is_down and was_down[button] and button in pressed:
                end_x, end_y = get_mouse_location()
                start_x, start_y, recorded_time, pressed_at = pressed.pop(button)
                duration = max(time.monotonic() - pressed_at, 0)
                distance_squared = (end_x - start_x) ** 2 + (end_y - start_y) ** 2
                click_data: ClickData = {
                    "x": round(start_x, 2),
                    "y": round(start_y, 2),
                    "time": round(recorded_time, 3),
                    "button": button,
                }
                if distance_squared > DRAG_RECORD_DISTANCE**2:
                    click_data.update(
                        {
                            "action": "drag",
                            "end_x": round(end_x, 2),
                            "end_y": round(end_y, 2),
                            "duration": round(duration, 3),
                        }
                    )
                    label = f"{button.title()} drag"
                    location = (
                        f"({start_x:.0f}, {start_y:.0f}) -> "
                        f"({end_x:.0f}, {end_y:.0f})"
                    )
                else:
                    label = f"{button.title()} click"
                    location = f"({start_x:.0f}, {start_y:.0f})"
                clicks.append(click_data)
                print(f"  Saved {label} {len(clicks)}: {location}")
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
        if click_data.get("action") == "drag":
            scaled_click["end_x"] = round(float(click_data["end_x"]) * x_scale, 2)
            scaled_click["end_y"] = round(float(click_data["end_y"]) * y_scale, 2)
        scaled_clicks.append(scaled_click)
    return scaled_clicks


def action_end_position(click_data: ClickData) -> tuple[float, float]:
    if click_data.get("action") == "drag":
        return float(click_data["end_x"]), float(click_data["end_y"])
    return float(click_data["x"]), float(click_data["y"])


def action_duration(click_data: ClickData) -> float:
    if click_data.get("action") == "drag":
        return max(float(click_data["duration"]), 0)
    return 0.0


def perform_action(click_data: ClickData, speed: float = 1.0) -> bool:
    """Perform one click or drag; return False when a drag is cancelled."""
    button = click_data.get("button", "left")
    if click_data.get("action") == "drag":
        duration = min(max(float(click_data["duration"]) / speed, 0.05), 5.0)
        return drag(
            float(click_data["x"]),
            float(click_data["y"]),
            float(click_data["end_x"]),
            float(click_data["end_y"]),
            duration=duration,
            button=button,
            cancel=lambda: is_key_down(ESCAPE),
        )
    click(float(click_data["x"]), float(click_data["y"]), button=button)
    return True


def play_clicks(clicks: list[ClickData], speed: float) -> bool:
    """Play one sequence; return False if the user cancels playback."""
    previous_end_time = 0.0
    expected_position = get_mouse_location()
    for index, click_data in enumerate(clicks, start=1):
        recorded_time = float(click_data.get("time", previous_end_time + 0.05))
        delay = min(max(recorded_time - previous_end_time, 0.05) / speed, 5.0)
        if wait_for_playback_abort(delay, expected_position):
            return False
        if not perform_action(click_data, speed):
            return False
        expected_position = action_end_position(click_data)
        previous_end_time = recorded_time + action_duration(click_data)
        action = click_data.get("action", "click").title()
        print(f"  {action} {index}/{len(clicks)}")
    return True


def click_delays(clicks: list[ClickData]) -> list[float]:
    """Return the delay before each click, including older untimed profiles."""
    delays = []
    previous_end_time = 0.0
    for click_data in clicks:
        recorded_time = float(click_data.get("time", previous_end_time + 0.05))
        delays.append(max(recorded_time - previous_end_time, 0.05))
        previous_end_time = max(
            recorded_time + action_duration(click_data), previous_end_time
        )
    return delays


def apply_click_delays(clicks: list[ClickData], delays: list[float]) -> None:
    """Convert per-click delays back to the profile's cumulative timestamps."""
    previous_end_time = 0.0
    for click_data, delay in zip(clicks, delays):
        recorded_time = previous_end_time + delay
        click_data["time"] = round(recorded_time, 3)
        previous_end_time = recorded_time + action_duration(click_data)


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
