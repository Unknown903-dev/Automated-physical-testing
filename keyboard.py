import ctypes
import ctypes.util
import time

# macOS CoreGraphics API
cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


class CGRect(ctypes.Structure):
    _fields_ = [("origin", CGPoint), ("size", CGSize)]


# Define the argument and return types for the CoreGraphics functions we will use
cg.CGWarpMouseCursorPosition.argtypes = [CGPoint]
cg.CGWarpMouseCursorPosition.restype = ctypes.c_int32

# Create a keyboard event (key down or key up)
cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p

# Create a mouse event (left button down, left button up, mouse moved)
cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]
cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p

# Post a keyboard or mouse event to the HID system
cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
cg.CGEventPost.restype = None

# Release a Core Foundation object
cg.CFRelease.argtypes = [ctypes.c_void_p]
cg.CFRelease.restype = None

# Set the flags for a keyboard or mouse event
cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
cg.CGEventSetFlags.restype = None

# Set an integer value for a field in a keyboard or mouse event
cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
cg.CGEventSetIntegerValueField.restype = None

# Set the Unicode string for a keyboard event
cg.CGEventKeyboardSetUnicodeString.argtypes = [
    ctypes.c_void_p,
    ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_uint16),
]
cg.CGEventKeyboardSetUnicodeString.restype = None


# Event tap: send events to the HID system
kCGHIDEventTap = 0

# Mouse event types (CGEventTypes.h)
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGMouseButtonLeft = 0
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGMouseButtonRight = 1
kCGEventLeftMouseDragged = 6
kCGEventRightMouseDragged = 7

kCGEventMouseMoved = 5
kCGMouseEventClickState = 1

kCGEventFlagMaskCommand = 0x00100000

MOUSE_BUTTONS = {
    "left": (
        kCGMouseButtonLeft,
        kCGEventLeftMouseDown,
        kCGEventLeftMouseUp,
        kCGEventLeftMouseDragged,
    ),
    "right": (
        kCGMouseButtonRight,
        kCGEventRightMouseDown,
        kCGEventRightMouseUp,
        kCGEventRightMouseDragged,
    ),
}

# Mouse button state. The combined session state works for clicks made in any
# application, not only clicks made in this terminal.
kCGEventSourceStateCombinedSessionState = 0
cg.CGEventSourceButtonState.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
cg.CGEventSourceButtonState.restype = ctypes.c_bool
cg.CGEventSourceKeyState.argtypes = [ctypes.c_uint32, ctypes.c_uint16]
cg.CGEventSourceKeyState.restype = ctypes.c_bool
cg.CGMainDisplayID.argtypes = []
cg.CGMainDisplayID.restype = ctypes.c_uint32
cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
cg.CGDisplayBounds.restype = CGRect
cg.AXIsProcessTrusted.argtypes = []
cg.AXIsProcessTrusted.restype = ctypes.c_bool


# Mac virtual key codes (kVK_* in Carbon's Events.h)
ENTER = 0x24
UP = 0x7E
DOWN = 0x7D
SPACE = 0x31
RIGHT = 0x7C
ESCAPE = 0x35

Letter_C = 0x08
Letter_V = 0x09
Command = 0x37


# Move cursor
def move_cursor(x, y):
    cg.CGWarpMouseCursorPosition(CGPoint(x, y))


# Press and release a key
def press_key(key_code):
    for key_down in (True, False):
        event = cg.CGEventCreateKeyboardEvent(None, key_code, key_down)
        cg.CGEventPost(kCGHIDEventTap, event)
        cg.CFRelease(event)


# Click at (x, y): move the cursor, then send button-down and button-up events.
def click(x, y, clicks=1, button="left"):
    try:
        button_code, mouse_down, mouse_up, _ = MOUSE_BUTTONS[button]
    except KeyError as error:
        raise ValueError(f"Unsupported mouse button: {button}") from error

    point = CGPoint(x, y)
    move = cg.CGEventCreateMouseEvent(None, kCGEventMouseMoved, point, button_code)
    cg.CGEventPost(kCGHIDEventTap, move)
    cg.CFRelease(move)
    time.sleep(0.05)
    for n in range(1, clicks + 1):
        for event_type in (mouse_down, mouse_up):
            event = cg.CGEventCreateMouseEvent(None, event_type, point, button_code)
            cg.CGEventSetIntegerValueField(event, kCGMouseEventClickState, n)
            cg.CGEventPost(kCGHIDEventTap, event)
            cg.CFRelease(event)
        time.sleep(0.05)


def drag(start_x, start_y, end_x, end_y, duration=0.5, button="left", cancel=None):
    """Drag between two points; always release the button before returning."""
    try:
        button_code, mouse_down, mouse_up, mouse_dragged = MOUSE_BUTTONS[button]
    except KeyError as error:
        raise ValueError(f"Unsupported mouse button: {button}") from error

    start = CGPoint(start_x, start_y)
    move = cg.CGEventCreateMouseEvent(None, kCGEventMouseMoved, start, button_code)
    cg.CGEventPost(kCGHIDEventTap, move)
    cg.CFRelease(move)
    time.sleep(0.05)

    down = cg.CGEventCreateMouseEvent(None, mouse_down, start, button_code)
    cg.CGEventPost(kCGHIDEventTap, down)
    cg.CFRelease(down)

    steps = max(round(duration / 0.02), 1)
    step_delay = duration / steps
    last_point = start
    completed = True
    try:
        for step in range(1, steps + 1):
            if cancel and cancel():
                completed = False
                break
            progress = step / steps
            last_point = CGPoint(
                start_x + (end_x - start_x) * progress,
                start_y + (end_y - start_y) * progress,
            )
            event = cg.CGEventCreateMouseEvent(
                None, mouse_dragged, last_point, button_code
            )
            cg.CGEventPost(kCGHIDEventTap, event)
            cg.CFRelease(event)
            time.sleep(step_delay)
    finally:
        up = cg.CGEventCreateMouseEvent(None, mouse_up, last_point, button_code)
        cg.CGEventPost(kCGHIDEventTap, up)
        cg.CFRelease(up)
    return completed


# Backward-compatible name used by older scripts.
Click = click


# Press a key while holding Command (for example, Cmd+C or Cmd+V)
def press_command_key(key_code):
    for key_down in (True, False):
        event = cg.CGEventCreateKeyboardEvent(None, key_code, key_down)
        cg.CGEventSetFlags(event, kCGEventFlagMaskCommand if key_down else 0)
        cg.CGEventPost(kCGHIDEventTap, event)
        cg.CFRelease(event)


# Type a Unicode character by creating a keyboard event with the character's UTF-16 code units
def type_char(ch):
    utf16 = ch.encode("utf-16-le")
    n = len(utf16) // 2
    buf = (ctypes.c_uint16 * n).from_buffer_copy(utf16)
    for key_down in (True, False):
        event = cg.CGEventCreateKeyboardEvent(None, 0, key_down)
        cg.CGEventKeyboardSetUnicodeString(event, n, buf)
        cg.CGEventPost(kCGHIDEventTap, event)
        cg.CFRelease(event)


def type_text(text):
    for ch in text:
        type_char(ch)
        time.sleep(0.1)


def copy():
    press_command_key(Letter_C)


def paste():
    press_command_key(Letter_V)



cg.CGEventCreate.argtypes = [ctypes.c_void_p]
cg.CGEventCreate.restype = ctypes.c_void_p

cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
cg.CGEventGetLocation.restype = CGPoint

# Return the current mouse position as (x, y) in screen points
def get_mouse_location():
    event = cg.CGEventCreate(None)
    point = cg.CGEventGetLocation(event)
    cg.CFRelease(event)
    return point.x, point.y


def is_mouse_button_down(button="left"):
    """Return True while the requested physical mouse button is held down."""
    try:
        button_code = MOUSE_BUTTONS[button][0]
    except KeyError as error:
        raise ValueError(f"Unsupported mouse button: {button}") from error
    return bool(
        cg.CGEventSourceButtonState(
            kCGEventSourceStateCombinedSessionState, button_code
        )
    )


def is_left_mouse_down():
    """Return True while the physical left mouse button is held down."""
    return is_mouse_button_down("left")


def is_key_down(key_code):
    """Return True while a physical key is held down."""
    return bool(
        cg.CGEventSourceKeyState(kCGEventSourceStateCombinedSessionState, key_code)
    )


def get_main_display_size():
    """Return the main display size as integer width and height."""
    bounds = cg.CGDisplayBounds(cg.CGMainDisplayID())
    return round(bounds.size.width), round(bounds.size.height)


def has_accessibility_permission():
    """Return whether macOS trusts this process to control other applications."""
    return bool(cg.AXIsProcessTrusted())


cg.CGEventCreateScrollWheelEvent2.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_uint32,
    ctypes.c_int32,
    ctypes.c_int32,
    ctypes.c_int32,
]
cg.CGEventCreateScrollWheelEvent2.restype = ctypes.c_void_p

kCGScrollEventUnitPixel = 0


def scroll_down(times=50, pixels=-200, delay=0.02):
    for _ in range(times):
        event = cg.CGEventCreateScrollWheelEvent2(None, kCGScrollEventUnitPixel, 1, pixels, 0, 0)
        cg.CGEventPost(kCGHIDEventTap, event)
        cg.CFRelease(event)
        time.sleep(delay)


# Put the current location in a file. Kept as a utility for callers that only
# need to capture one point.
def save_coordinates(path):
    x, y = get_mouse_location()
    with open(path, "a", encoding="utf-8") as file:
        file.write(f"{x}, {y}\n")
