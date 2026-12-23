"""Print the current macOS mouse coordinates."""

from keyboard import get_mouse_location


x, y = get_mouse_location()
print(f"Mouse is at ({x:.0f}, {y:.0f})")

