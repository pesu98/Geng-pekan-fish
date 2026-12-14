"""Windows glue: find the game's Chrome viewport, grab pixels, send keys/clicks.

Only the standard library (ctypes) plus Pillow. All coordinates are physical
screen pixels - the process is made DPI-aware on import so that window rects,
screen grabs and mouse positions agree on scaled displays.
"""
import ctypes
import time
from ctypes import wintypes

import numpy as np
from PIL import ImageGrab

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)      # per-monitor
except Exception:
    user32.SetProcessDPIAware()

ULONG_PTR = ctypes.c_size_t
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_MOVE = 0x0001
VK = {"M": 0x4D, "ENTER": 0x0D, "SPACE": 0x20, "F": 0x46, "W": 0x57, "S": 0x53, "A": 0x41, "D": 0x44, "E": 0x45, "F8": 0x77, "F9": 0x78}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumChildWindows.argtypes = (wintypes.HWND, WNDENUMPROC, wintypes.LPARAM)
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))


# ------------------------------------------------------------------- input
def _send(inp):
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def key_event(name, down):
    vk = VK[name]
    ki = KEYBDINPUT(wVk=vk, wScan=user32.MapVirtualKeyW(vk, 0),
                    dwFlags=0 if down else KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    _send(INPUT(type=INPUT_KEYBOARD, ki=ki))


def click(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    for flag in (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP):
        _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, flag, 0, 0)))
        time.sleep(0.04)


def mouse_button(x, y, down):
    """Left button down / up at a screen point, for a button that has to be held."""
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP, 0, 0)))


def move(x, y):
    """Pointer to a screen point - with the left button held (mouse_button) this is a drag."""
    user32.SetCursorPos(int(x), int(y))
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_MOVE, 0, 0)))


def wheel(x, y, notches):
    """Mouse wheel with the pointer at a screen point; notches > 0 scrolls the content down."""
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.08)
    delta = (-120 if notches > 0 else 120) & 0xFFFFFFFF
    for _ in range(abs(int(notches))):
        _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, delta, MOUSEEVENTF_WHEEL, 0, 0)))
        time.sleep(0.04)


def key_pressed(name):
    """True while a physical key is down (used for the F8 / F9 hotkeys)."""
    return bool(user32.GetAsyncKeyState(VK[name]) & 0x8000)


# ------------------------------------------------------------- keeping awake
ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.SetThreadExecutionState.argtypes = (wintypes.DWORD,)
_kernel32.SetThreadExecutionState.restype = wintypes.DWORD


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


_kernel32.GetTickCount.restype = wintypes.DWORD


def stay_awake(on):
    """Tell Windows this thread needs the PC and its screen (no sleep, no screen saver) until
    it is told otherwise. Belongs to the calling thread: the same one has to take it back."""
    _kernel32.SetThreadExecutionState(ES_CONTINUOUS | ((ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED) if on else 0))


def nudge():
    """A mouse "move" of no distance. Nothing moves and no program gets a click or a key, but
    Windows counts it as input - and "no input for four minutes" is what makes it call the PC
    idle (idle-triggered scheduled tasks, such as one that shuts the PC down, start then)."""
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_MOVE, 0, 0)))


def idle_seconds():
    """Seconds since Windows last saw mouse or keyboard input."""
    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    user32.GetLastInputInfo(ctypes.byref(info))
    return ((_kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


def beep(kind=0x30):
    user32.MessageBeep(kind)


# ------------------------------------------------------------------ windows
def _text(fn, hwnd):
    buf = ctypes.create_unicode_buffer(512)
    fn(hwnd, buf, 512)
    return buf.value


def find_game_window(title_part):
    """Visible Chromium window whose active tab title contains title_part.

    Returns (hwnd, (left, top, right, bottom) of the web page area) or None.
    """
    want = title_part.lower()
    fg = user32.GetForegroundWindow()
    found = []

    def on_top(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) \
                and _text(user32.GetClassNameW, hwnd).startswith("Chrome_WidgetWin") \
                and want in _text(user32.GetWindowTextW, hwnd).lower():
            found.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(on_top), 0)
    if not found:
        return None
    hwnd = fg if fg in found else found[0]

    best = [None, 0]

    def on_child(child, _):
        if user32.IsWindowVisible(child) and _text(user32.GetClassNameW, child) == "Chrome_RenderWidgetHostHWND":
            r = wintypes.RECT()
            user32.GetWindowRect(child, ctypes.byref(r))
            area = (r.right - r.left) * (r.bottom - r.top)
            if area > best[1]:
                best[0], best[1] = (r.left, r.top, r.right, r.bottom), area
        return True

    user32.EnumChildWindows(hwnd, WNDENUMPROC(on_child), 0)
    if best[0] is None:
        return None
    return hwnd, best[0]


def to_front(hwnd):
    """Make a window the active one. Windows only allows this for the process that got the
    last input, so tap Alt first (the usual way round that rule)."""
    if user32.GetForegroundWindow() != hwnd:
        for flag in (0, KEYEVENTF_KEYUP):
            _send(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0x12, wScan=0, dwFlags=flag, time=0, dwExtraInfo=0)))
        user32.SetForegroundWindow(hwnd)


def is_foreground(hwnd):
    return user32.GetForegroundWindow() == hwnd


def foreground_is_ours():
    """Is the active window one of this program's own (the control window)?"""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value == ctypes.windll.kernel32.GetCurrentProcessId()


def stage_in_viewport(view):
    """The game letterboxes a 16:9 stage, centred, inside the page area."""
    l, t, r, b = view
    vw, vh = r - l, b - t
    w = min(vw, round(vh * 16 / 9))
    h = round(w * 9 / 16)
    return l + (vw - w) // 2, t + (vh - h) // 2, w, h


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
_H = wintypes.HANDLE
user32.GetDC.argtypes, user32.GetDC.restype = (wintypes.HWND,), _H
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = (_H,), _H
gdi32.CreateCompatibleBitmap.argtypes = (_H, ctypes.c_int, ctypes.c_int)
gdi32.CreateCompatibleBitmap.restype = _H
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = (_H, _H), _H
gdi32.DeleteObject.argtypes = (_H,)
gdi32.BitBlt.argtypes = (_H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         _H, ctypes.c_int, ctypes.c_int, wintypes.DWORD)
gdi32.GetDIBits.argtypes = (_H, _H, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                            ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT)
_gdi = {}        # screen DC, memory DC and bitmap are reused between grabs


def grab(box):
    """box = (left, top, width, height) in screen px -> RGB uint8 array (GDI BitBlt)."""
    l, t, w, h = (int(v) for v in box)
    try:
        if _gdi.get("size") != (w, h):
            if "bmp" in _gdi:
                gdi32.DeleteObject(_gdi["bmp"])
            _gdi.setdefault("screen", user32.GetDC(None))
            _gdi.setdefault("mem", gdi32.CreateCompatibleDC(_gdi["screen"]))
            _gdi["bmp"] = gdi32.CreateCompatibleBitmap(_gdi["screen"], w, h)
            gdi32.SelectObject(_gdi["mem"], _gdi["bmp"])
            _gdi["size"] = (w, h)
        if not gdi32.BitBlt(_gdi["mem"], 0, 0, w, h, _gdi["screen"], l, t, 0x00CC0020):   # SRCCOPY
            raise OSError("BitBlt failed")
        bmi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                               biPlanes=1, biBitCount=32, biCompression=0)
        buf = np.empty((h, w, 4), dtype=np.uint8)
        if gdi32.GetDIBits(_gdi["mem"], _gdi["bmp"], 0, h, buf.ctypes.data, ctypes.byref(bmi), 0) != h:
            raise OSError("GetDIBits failed")
        return np.ascontiguousarray(buf[..., 2::-1])          # BGRA -> RGB
    except OSError:
        _gdi.pop("size", None)
        img = ImageGrab.grab(bbox=(l, t, l + w, t + h), all_screens=True)
        return np.asarray(img.convert("RGB"))
