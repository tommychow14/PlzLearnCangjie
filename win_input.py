"""Windows input: SendInput Unicode typing, foreground check, hotkey polling.

No keyboard hook is installed. Hotkey state is polled with
GetAsyncKeyState, which does not inject into or subclass the game.
On non-Windows every function degrades to a safe no-op / False so the
module imports and unit-tests on Linux.
"""
import sys
import time

IS_WINDOWS = sys.platform.startswith("win")

VK = {
    "CAPSLOCK": 0x14, "SCROLLLOCK": 0x91, "NUMLOCK": 0x90,
    "PAUSE": 0x13, "INSERT": 0x2D, "DELETE": 0x2E, "HOME": 0x24,
    "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22,
    "ENTER": 0x0D, "SHIFT": 0x10, "CTRL": 0x11, "ALT": 0x12,
    "LSHIFT": 0xA0, "RSHIFT": 0xA1, "LCTRL": 0xA2, "RCTRL": 0xA3,
    "LALT": 0xA4, "RALT": 0xA5, "WIN": 0x5B,
    "SPACE": 0x20, "TAB": 0x09, "ESC": 0x1B, "BACKSPACE": 0x08,
    "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28,
    "MOUSE3": 0x04, "MOUSE4": 0x05, "MOUSE5": 0x06,
    "MINUS": 0xBD, "EQUAL": 0xBB, "COMMA": 0xBC, "PERIOD": 0xBE,
    "SLASH": 0xBF, "SEMICOLON": 0xBA, "QUOTE": 0xDE,
    "LBRACKET": 0xDB, "RBRACKET": 0xDD, "BACKSLASH": 0xDC,
    "GRAVE": 0xC0,
}
VK.update({f"F{i}": 0x6F + i for i in range(1, 25)})          # F1..F24
VK.update({chr(c): c for c in range(ord("A"), ord("Z") + 1)})  # A..Z
VK.update({str(d): 0x30 + d for d in range(10)})               # 0..9
VK.update({f"NUMPAD{d}": 0x60 + d for d in range(10)})
HOTKEY_CHOICES = ["F6", "F7", "F8", "F9", "F10", "F11", "F12",
                  "CAPSLOCK", "SCROLLLOCK", "PAUSE", "INSERT",
                  "MOUSE4", "MOUSE5"]
MODIFIERS = ("CTRL", "SHIFT", "ALT", "WIN",
             "LCTRL", "RCTRL", "LSHIFT", "RSHIFT", "LALT", "RALT")
_ALIASES = {"CONTROL": "CTRL", "ESCAPE": "ESC", "DEL": "DELETE",
            "PGUP": "PAGEUP", "PGDN": "PAGEDOWN", "RETURN": "ENTER",
            "SPACEBAR": "SPACE", "MOUSEMIDDLE": "MOUSE3"}


def parse_hotkey(spec):
    """'CTRL+ALT+V' -> ['CTRL','ALT','V']. Raises ValueError if invalid.

    A hotkey is zero or more modifiers plus exactly one main key,
    or a single modifier/mouse key on its own.
    """
    if not spec or not str(spec).strip():
        raise ValueError("empty hotkey")
    parts = []
    for raw in str(spec).split("+"):
        name = raw.strip().upper()
        name = _ALIASES.get(name, name)
        if name not in VK:
            raise ValueError(f"unknown key: {raw!r}")
        if name not in parts:
            parts.append(name)
    main = [p for p in parts if p not in MODIFIERS]
    if len(main) > 1:
        raise ValueError(f"hotkey needs one main key: {spec!r}")
    if not main and len(parts) > 1:
        raise ValueError(f"hotkey needs a main key: {spec!r}")
    mods = [p for p in parts if p in MODIFIERS]
    return mods + main


def format_hotkey(spec):
    return "+".join(parse_hotkey(spec))

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004


def _physical_down(name):
    if not IS_WINDOWS:
        return False
    return bool(_user32.GetAsyncKeyState(VK[name]) & 0x8000)


def key_down(spec, state_fn=None):
    """True while every key of the hotkey spec is held (polling, no hook).

    state_fn(name)->bool is injectable for tests.
    """
    try:
        parts = parse_hotkey(spec)
    except ValueError:
        return False
    down = state_fn or _physical_down
    return all(down(p) for p in parts)


# Capture scan order: mouse/F-keys first, then letters/digits/misc.
_SCAN_MAIN = (["MOUSE3", "MOUSE4", "MOUSE5"]
              + [f"F{i}" for i in range(1, 25)]
              + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
              + [str(d) for d in range(10)]
              + ["SPACE", "TAB", "CAPSLOCK", "SCROLLLOCK", "NUMLOCK",
                 "PAUSE", "INSERT", "DELETE", "HOME", "END",
                 "PAGEUP", "PAGEDOWN", "LEFT", "UP", "RIGHT", "DOWN",
                 "MINUS", "EQUAL", "COMMA", "PERIOD", "SLASH",
                 "SEMICOLON", "QUOTE", "LBRACKET", "RBRACKET",
                 "BACKSLASH", "GRAVE", "BACKSPACE", "ENTER"]
              + [f"NUMPAD{d}" for d in range(10)])


def scan_pressed(state_fn=None):
    """Spec of the hotkey currently being pressed, or None.

    For GUI capture: returns 'ESC' alone for cancel, None while only
    modifiers (or nothing) are held.
    """
    down = state_fn or _physical_down
    if down("ESC"):
        return "ESC"
    mods = [m for m in ("CTRL", "SHIFT", "ALT", "WIN") if down(m)]
    for name in _SCAN_MAIN:
        if down(name):
            return "+".join(mods + [name])
    return None


def foreground_title():
    if not IS_WINDOWS:
        return ""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def foreground_process_name():
    """Lowercase exe basename of the foreground window, or ''."""
    if not IS_WINDOWS:
        return ""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = _kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if _kernel32.QueryFullProcessImageNameW(
                handle, 0, buf, ctypes.byref(size)):
            return buf.value.replace("\\", "/").rsplit("/", 1)[-1].lower()
        return ""
    finally:
        _kernel32.CloseHandle(handle)


LOL_PROCESSES = {"league of legends.exe", "leagueclientux.exe",
                 "leagueclient.exe"}


def is_lol_foreground():
    return foreground_process_name() in LOL_PROCESSES


def _send_inputs(inputs):
    if not inputs:
        return 0
    arr = (_INPUT * len(inputs))(*inputs)
    sent = _user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT))
    return sent


def _unicode_input(code_unit, key_up=False):
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if key_up else 0)
    inp = _INPUT(type=INPUT_KEYBOARD)
    inp.union.ki = _KEYBDINPUT(0, code_unit, flags, 0, None)
    return inp


def _vk_input(vk, key_up=False):
    flags = KEYEVENTF_KEYUP if key_up else 0
    inp = _INPUT(type=INPUT_KEYBOARD)
    inp.union.ki = _KEYBDINPUT(vk, 0, flags, 0, None)
    return inp


def type_text(text, per_char_delay=0.0):
    """Type text via SendInput KEYEVENTF_UNICODE (surrogate pairs split).

    Returns number of characters sent. No-op returning 0 off Windows.
    """
    if not IS_WINDOWS or not text:
        return 0
    count = 0
    for ch in text:
        data = ch.encode("utf-16-le")
        units = [int.from_bytes(data[i:i + 2], "little")
                 for i in range(0, len(data), 2)]
        inputs = []
        for unit in units:
            inputs.append(_unicode_input(unit))
            inputs.append(_unicode_input(unit, key_up=True))
        if _send_inputs(inputs):
            count += 1
        if per_char_delay:
            time.sleep(per_char_delay)
    return count


def press_enter(shift=False):
    """Send Enter (or Shift+Enter) as a virtual-key press."""
    if not IS_WINDOWS:
        return False
    inputs = []
    if shift:
        inputs.append(_vk_input(VK["SHIFT"]))
    inputs.append(_vk_input(VK["ENTER"]))
    inputs.append(_vk_input(VK["ENTER"], key_up=True))
    if shift:
        inputs.append(_vk_input(VK["SHIFT"], key_up=True))
    return _send_inputs(inputs) == len(inputs)


def deliver(text, send_mode="enter", auto_send=False):
    """Deliver converted text according to send_mode.

    send_mode: 'enter'  -> press Enter to open chat, type, (auto_send: Enter)
               'shift_enter' -> Shift+Enter opens all-chat in LoL, type,
                                (auto_send: Enter)
               'cursor' -> type at current cursor only, never presses Enter
    Returns True if typing happened.
    """
    if not text:
        return False
    if send_mode in ("enter", "shift_enter"):
        press_enter(shift=(send_mode == "shift_enter"))
        time.sleep(0.08)  # let the chat box open/focus
    typed = type_text(text)
    if auto_send and send_mode in ("enter", "shift_enter"):
        time.sleep(0.03)
        press_enter()
    return typed > 0 or not IS_WINDOWS
