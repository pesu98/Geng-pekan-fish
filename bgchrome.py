"""Background mode: the game runs in the bot's own Chrome window and is played without the
real mouse, the real keyboard or the active window.

* Picture: PrintWindow on that Chrome window - works while it is covered by other windows or
  parked off the screen (not while it is minimised, so the bot un-minimises it quietly).
* Input: Chrome's DevTools protocol (Input.dispatchKeyEvent / dispatchMouseEvent) - the page
  gets ordinary trusted key, click and wheel events; the pointer on screen does not move.

Chrome only allows DevTools on a profile folder of its own, so the game runs in a separate
Chrome ("chrome-profile" next to the program) where you sign in to the game once. It is
started with the switches that keep a covered window drawing at full speed.
"""
import ctypes
import json
import os
import subprocess
import threading
import time
import urllib.request
from ctypes import wintypes

import numpy as np

import winio

user32, gdi32 = winio.user32, winio.gdi32
_H = wintypes.HANDLE
user32.PrintWindow.argtypes = (wintypes.HWND, _H, wintypes.UINT)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT)
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.IsWindow.argtypes = (wintypes.HWND,)
gdi32.CreateDIBSection.argtypes = (_H, ctypes.POINTER(winio.BITMAPINFOHEADER), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), _H, wintypes.DWORD)
gdi32.CreateDIBSection.restype = _H
PW_RENDERFULLCONTENT = 2
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0004, 0x0010
HWND_BOTTOM = 1
VIEW_W, VIEW_H = 1620, 911          # page size the button labels were cut at (vision.REF_W)

# name -> (key, code, virtual key); text is sent with the key-down like a real key press
KEYS = {"SPACE": (" ", "Space", 0x20), "F": ("f", "KeyF", 0x46), "W": ("w", "KeyW", 0x57),
        "S": ("s", "KeyS", 0x53), "A": ("a", "KeyA", 0x41), "D": ("d", "KeyD", 0x44),
        "E": ("e", "KeyE", 0x45)}

SWITCHES = ["--no-first-run", "--no-default-browser-check",
            # keep drawing and running timers at full speed while covered / not the active window
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling", "--disable-features=CalculateNativeWinOcclusion"]

_no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def find_chrome(path=""):
    """Path of chrome.exe: the configured one, the registered one, or the usual places."""
    if path and os.path.exists(path):
        return path
    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
                    p = winreg.QueryValue(k, None)
                    if p and os.path.exists(p):
                        return p
            except OSError:
                pass
    except ImportError:
        pass
    for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        p = os.path.join(base or "", "Google", "Chrome", "Application", "chrome.exe")
        if os.path.exists(p):
            return p
    return None


def launch(cfg, profile, debug=True):
    """Start the bot's Chrome on the game. debug=False: a plain window on the same profile, for
    signing in when Google refuses a window that has DevTools switched on."""
    exe = find_chrome(cfg.chrome_path)
    if exe is None:
        return False
    args = [exe, f"--user-data-dir={profile}", *SWITCHES, f"--window-size={VIEW_W + 16},{VIEW_H + 95}"]
    if debug:
        args.append(f"--remote-debugging-port={cfg.debug_port}")
        if cfg.mute_game:
            args.append("--mute-audio")
    subprocess.Popen(args + [cfg.game_url], close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return True


class Cdp:
    """One DevTools websocket. A reader thread takes the answers, so input can be sent without
    waiting for the page (send) - the page answers an input event only once it has handled it,
    and when the game is busy for a moment that must not hold up the bot's loop."""

    def __init__(self, url):
        import websocket
        self.ws = websocket.create_connection(url, suppress_origin=True, timeout=5)
        self.ws.settimeout(None)
        self.n = 0
        self.lock = threading.Lock()
        self.waiting = {}           # id -> [Event, answer]
        self.alive = True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            while True:
                m = json.loads(self.ws.recv())
                w = self.waiting.pop(m.get("id"), None)
                if w is not None:
                    w[1] = m
                    w[0].set()
        except Exception:
            pass
        self.alive = False
        for w in list(self.waiting.values()):
            w[0].set()

    def send(self, method, wait=None, **params):
        """Send a command; nobody waits for the answer unless wait is given ([Event, None])."""
        with self.lock:
            if not self.alive:
                raise ConnectionError("DevTools connection closed")
            self.n += 1
            if wait is not None:
                self.waiting[self.n] = wait
            self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
            return self.n

    def call(self, method, timeout=5.0, **params):
        """Send a command and wait for its answer."""
        w = [threading.Event(), None]
        n = self.send(method, wait=w, **params)
        if not w[0].wait(timeout) or w[1] is None:
            self.waiting.pop(n, None)
            raise TimeoutError(method) if self.alive else ConnectionError("DevTools connection closed")
        if "error" in w[1]:
            raise RuntimeError(f"{method}: {w[1]['error'].get('message')}")
        return w[1].get("result", {})

    def close(self):
        self.alive = False
        try:
            self.ws.close()
        except Exception:
            pass


def _text(fn, hwnd):
    buf = ctypes.create_unicode_buffer(512)
    fn(hwnd, buf, 512)
    return buf.value


def _rect(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _pid(hwnd):
    p = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
    return p.value


class BackgroundIO:
    """Same interface as autofish.ScreenIO, for the game in the bot's own Chrome."""

    background = True

    def __init__(self, cfg, profile):
        self.cfg, self.profile = cfg, str(profile)
        self.cdp = None             # DevTools connection to the game tab
        self.pid = None             # that Chrome's main process
        self.hwnd = None
        self.box = None             # stage inside the window picture: left, top, width, height
        self.page = (0, 0)          # page area inside the window picture: left, top
        self.css = 1.0              # page (CSS) pixels per picture pixel
        self.inner_for = None       # page-area width (picture px) that css was worked out for
        self.checked_at = -10.0
        self.launched_at = -100.0
        self.allow_launch = True    # may start Chrome itself (so a window you closed does not keep coming back)
        self.problem = "Not looked yet."
        self.sized = False
        self.size_tries = {}        # page size that is not 1620 x 911 -> times the window was put back from it
        self.home = None           # where the window was before it was parked off the screen
        self._gdi = {}

    # ------------------------------------------------------------ connection
    def _endpoint(self, what):
        with _no_proxy.open(f"http://127.0.0.1:{self.cfg.debug_port}/json/{what}", timeout=1) as f:
            return json.load(f)

    def _connect(self, now):
        """-> problem text, or None with self.cdp / self.pid set."""
        host = self.cfg.game_url.split("//")[-1].split("/")[0]
        try:
            tabs = self._endpoint("list")
        except (OSError, ValueError):
            if self.allow_launch:                      # once per program start / press of Start
                self.allow_launch = False
                self.launched_at = now
                if not launch(self.cfg, self.profile):
                    return "Chrome not found - set chrome_path in config.json."
            if now - self.launched_at < 12.0:
                return "Opening the game in the bot's own Chrome window..."
            return ("The bot's Chrome window is not open - press Start to open it. (If a sign-in "
                    "window of it is open, close that one first.)")
        tab = next((t for t in tabs if t.get("type") == "page" and host in t.get("url", "")), None)
        if tab is None:
            return f"No tab with the game ({host}) in the bot's Chrome window - open it there."
        try:
            b = Cdp(self._endpoint("version")["webSocketDebuggerUrl"])
            try:
                procs = b.call("SystemInfo.getProcessInfo")["processInfo"]
            finally:
                b.close()
            self.pid = next(p["id"] for p in procs if p["type"] == "browser")
            cdp = Cdp(tab["webSocketDebuggerUrl"])
            cdp.call("Emulation.setFocusEmulationEnabled", enabled=True)     # the page believes it is in front
            self.cdp = cdp
            for name in ("SPACE", "A", "D"):                                 # nothing left held by an earlier run
                self.key_event(name, False)
        except Exception as e:
            self._drop()
            return f"Cannot connect to the bot's Chrome ({type(e).__name__})."
        return None

    def _drop(self):
        if self.cdp is not None:
            self.cdp.close()
        self.cdp = None

    def _js(self, expr):
        return self.cdp.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")

    # ---------------------------------------------------------------- window
    def _windows(self):
        out = []

        def on_top(hwnd, _):
            if user32.IsWindowVisible(hwnd) and _pid(hwnd) == self.pid \
                    and _text(user32.GetClassNameW, hwnd).startswith("Chrome_WidgetWin"):
                out.append(hwnd)
            return True

        user32.EnumWindows(winio.WNDENUMPROC(on_top), 0)
        return out

    def _view(self, hwnd):
        best = [None, 0]

        def on_child(child, _):
            if user32.IsWindowVisible(child) and _text(user32.GetClassNameW, child) == "Chrome_RenderWidgetHostHWND":
                l, t, r, b = _rect(child)
                if (r - l) * (b - t) > best[1]:
                    best[0], best[1] = (l, t, r, b), (r - l) * (b - t)
            return True

        user32.EnumChildWindows(hwnd, winio.WNDENUMPROC(on_child), 0)
        return best[0]

    def _resize(self, view):
        """Make the page area 1620 x 911, the size the labels were cut at (at the start of a run, and
        again whenever the window's size was changed)."""
        self.sized = True
        dw, dh = VIEW_W - (view[2] - view[0]), VIEW_H - (view[3] - view[1])
        if not (dw or dh):
            return
        try:
            win = self.cdp.call("Browser.getWindowForTarget")
            b = win["bounds"]
            if b.get("windowState", "normal") != "normal":
                self.cdp.call("Browser.setWindowBounds", windowId=win["windowId"], bounds={"windowState": "normal"})
            self.cdp.call("Browser.setWindowBounds", windowId=win["windowId"],
                          bounds={"width": round(b["width"] + dw * self.css), "height": round(b["height"] + dh * self.css)})
        except Exception:
            pass

    def _park(self, hwnd):
        """hide_window: keep the window off the screen (it still draws there); else bring it back."""
        l, t, r, b = _rect(hwnd)
        left, width = user32.GetSystemMetrics(76), user32.GetSystemMetrics(78)      # virtual screen
        off = l >= left + width
        flags = SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
        if self.cfg.hide_window and not off:
            self.home = (l, t)
            user32.SetWindowPos(hwnd, None, left + width + 200, max(t, 0), 0, 0, flags)
        elif not self.cfg.hide_window and off:
            x, y = self.home or (40, 10)
            user32.SetWindowPos(hwnd, None, x, y, 0, 0, flags)

    def locate(self, now, need_front=False):
        """-> None when the game picture can be read and input sent, else what is in the way."""
        if now - self.checked_at < 1.0:
            return self.problem
        self.checked_at = now
        self.problem = self._locate(now)
        if self.problem:
            self.box = None
        return self.problem

    def _locate(self, now):
        if self.cdp is None:
            problem = self._connect(now)
            if problem:
                return problem
            self.sized, self.inner_for = False, None
        if not self.cdp.alive:
            self._drop()
            return "Lost the connection to the bot's Chrome - reconnecting..."
        wins = self._windows()
        want = self.cfg.window_title.lower()
        hwnd = next((h for h in wins if want in _text(user32.GetWindowTextW, h).lower()), None)
        if hwnd is None:
            return "The game is not the tab showing in the bot's Chrome window - switch to it there."
        if user32.IsIconic(hwnd):                      # a minimised window is not drawn: put it back, behind the rest
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            return "Un-minimising the game window (the bot cannot see a minimised window)..."
        view = self._view(hwnd)
        if view is None:
            return "Waiting for the game page..."
        vw = view[2] - view[0]
        if vw != self.inner_for:                       # page width in CSS px: asked once per window size,
            try:                                       # not every second - a busy page answers late
                inner = self._js("innerWidth")
            except TimeoutError:
                return "Waiting for the game page (it is busy)..."
            except Exception:
                self._drop()
                return "Lost the connection to the bot's Chrome - reconnecting..."
            if not inner:
                return "Waiting for the game page..."
            self.css, self.inner_for = inner / max(vw, 1), vw
        # the page must stay 1620 x 911 (the labels are read at that size): put it back whenever the
        # window was resized or maximised - twice per odd size, so a screen too small is not fought over
        size = (vw, view[3] - view[1])
        if size == (VIEW_W, VIEW_H):
            self.size_tries = {}
        if not self.sized or (size != (VIEW_W, VIEW_H) and self.size_tries.get(size, 0) < 2):
            if self.sized:
                self.size_tries[size] = self.size_tries.get(size, 0) + 1
            self._resize(view)
            return "Sizing the game window..."
        self._park(hwnd)
        wl, wt = _rect(hwnd)[:2]
        rel = (view[0] - wl, view[1] - wt, view[2] - wl, view[3] - wt)
        self.hwnd, self.page = hwnd, rel[:2]
        self.box = tuple(self.cfg.stage) if self.cfg.stage else winio.stage_in_viewport(rel)
        return None

    def in_front(self):
        """Is the bot's game window the active window (for the F8 / F9 keys)?"""
        return self.hwnd is not None and user32.GetForegroundWindow() == self.hwnd

    # --------------------------------------------------------------- picture
    def grab(self):
        """The stage as an RGB array, read from the window itself (covered or off screen is fine)."""
        l, t, r, b = _rect(self.hwnd)
        w, h = r - l, b - t
        g = self._gdi
        if w <= 0 or h <= 0:
            raise OSError("the game window is gone")
        if g.get("size") != (w, h):                    # a bitmap whose pixels numpy can read in place
            g.setdefault("screen", user32.GetDC(None))
            g.setdefault("mem", gdi32.CreateCompatibleDC(g["screen"]))
            bmi = winio.BITMAPINFOHEADER(biSize=ctypes.sizeof(winio.BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                                         biPlanes=1, biBitCount=32, biCompression=0)
            bits = ctypes.c_void_p()
            bmp = gdi32.CreateDIBSection(g["screen"], ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            if not bmp or not bits:
                raise OSError("CreateDIBSection failed")
            gdi32.SelectObject(g["mem"], bmp)
            if "bmp" in g:
                gdi32.DeleteObject(g["bmp"])
            g["bmp"], g["size"] = bmp, (w, h)
            g["px"] = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_ubyte)), shape=(h, w, 4))
            self.checked_at = -10.0                    # window resized: work the stage box out again
        if not user32.PrintWindow(self.hwnd, g["mem"], PW_RENDERFULLCONTENT):
            raise OSError("PrintWindow failed")
        gdi32.GdiFlush()
        x, y, sw, sh = self.box
        return np.ascontiguousarray(g["px"][y:y + sh, x:x + sw, 2::-1])       # BGRA -> RGB

    # ----------------------------------------------------------------- input
    def _send(self, method, **params):
        """Input goes out without waiting for the page's answer (see Cdp)."""
        if self.cdp is None:
            return
        try:
            self.cdp.send(method, **params)
        except Exception:
            self._drop()
            self.checked_at = -10.0

    def key_event(self, name, down):
        key, code, vk = KEYS[name]
        extra = {"text": key} if down else {}
        self._send("Input.dispatchKeyEvent", type="keyDown" if down else "keyUp", key=key, code=code,
                   windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk, **extra)

    def mekong_departure(self, select):
        """Use the visible expedition form. Re-read it on the next frame after changing it."""
        script = """(apply => {
            const field = [...document.querySelectorAll('select[data-k="bertolak"]')].find(el =>
                el.getClientRects().length && !el.disabled &&
                el.closest('.ekp-detail')?.querySelector('[data-k="nama"]')?.textContent.trim() === 'Sungai Mekong');
            if (!field) return 'waiting';
            const offered = [...field.options].filter(o => !o.disabled && !o.hidden);
            const times = ['malam', 'maghrib'];
            if (offered.some(o => o.selected && times.includes(o.value))) return field.value;
            const choice = times.map(time => offered.find(o => o.value === time)).find(Boolean);
            if (!choice) return 'unavailable';
            if (apply) {
                field.value = choice.value;
                field.dispatchEvent(new Event('input', {bubbles:true}));
                field.dispatchEvent(new Event('change', {bubbles:true}));
            }
            return 'selecting';
        })"""
        return self._js(script + ("(true)" if select else "(false)")) or "waiting"

    def sea_time(self, want):
        """The home sea's time of day. want=None: only read it -> {"s": "read", "fasa": ..., "cur": ...}.
        Otherwise one step towards `want` (a key of bot.SEA_TIMES) with the game's own "Tukar waktu":
        a click on the clock above the sea map, then on that time in the list it opens. ->
            {"s": "ok"}       the game is at that time
            {"s": "clock"}    the clock was clicked        {"s": "pick"}  the time was clicked in the list
            {"s": "noclock"}  no clock on this screen      {"s": "dialog"} another question is up
            {"s": "nochoice"} the list does not offer it   {"s": "waiting"} the page is not ready
        each with "fasa" (the time now) where it is known. Clicks are real mouse clicks on the page."""
        script = r"""(want => {
            const BK = window.BK || {}, m = BK.masa;
            if (!m || typeof m.fasa !== 'function') return JSON.stringify({s: 'waiting'});
            const fasa = m.fasa(), cur = BK.main && BK.main.current;
            if (!want) return JSON.stringify({s: 'read', fasa, cur});
            const vis = e => { const r = e.getBoundingClientRect();
                return r.width > 2 && r.height > 2 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
            const mid = e => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
            const names = {subuh: 'subuh', pagi: 'pagi', tengahari: 'tengah hari', petang: 'petang',
                           maghrib: 'maghrib', malam: 'malam'};
            const row = [...document.querySelectorAll('.tq-b')].find(vis);     // (the sea's list is a .lt-nota)
            const dlg = row ? row.parentElement
                : [...document.querySelectorAll('.tanya, [role="dialog"], [aria-modal="true"]')].find(vis);
            if (dlg) {
                if (!/waktu/i.test(dlg.textContent)) return JSON.stringify({s: 'dialog', fasa});
                const btns = [...dlg.querySelectorAll('button')].filter(vis);
                if (fasa === want) {                    // the time came by itself with the list still up
                    const shut = btns.find(b => b.textContent.trim().toLowerCase() === 'tutup');
                    return JSON.stringify(shut ? {s: 'close', fasa, xy: mid(shut)} : {s: 'dialog', fasa});
                }
                const hit = btns.find(b =>
                    b.textContent.trim().toLowerCase().startsWith(names[want]));
                return JSON.stringify(hit ? {s: 'pick', fasa, xy: mid(hit)} : {s: 'nochoice', fasa});
            }
            if (fasa === want) return JSON.stringify({s: 'ok', fasa});
            const t = m.teks();
            const all = [...document.querySelectorAll('body *')].filter(vis);
            const clock = all.find(e => e.title === 'Tukar waktu')
                || all.filter(e => e.textContent.trim() === t).pop();
            return JSON.stringify(clock ? {s: 'clock', fasa, xy: mid(clock)} : {s: 'noclock', fasa});
        })"""
        try:
            res = json.loads(self._js(script + "(" + json.dumps(want) + ")") or "{}")
        except ValueError:
            res = {}
        if "xy" in res:
            self._click_css(*res.pop("xy"))
        return res or {"s": "waiting"}

    def _click_css(self, cx, cy):
        """A left click at a point of the page given in page (CSS) pixels."""
        self._send("Input.dispatchMouseEvent", type="mouseMoved", x=cx, y=cy)
        time.sleep(0.03)
        self._send("Input.dispatchMouseEvent", type="mousePressed", x=cx, y=cy, button="left", buttons=1, clickCount=1)
        time.sleep(0.04)
        self._send("Input.dispatchMouseEvent", type="mouseReleased", x=cx, y=cy, button="left", buttons=0, clickCount=1)

    def type_text(self, text):
        """Put text into the field that has the focus on the page, as if it had been typed."""
        self._send("Input.insertText", text=text)

    def _css(self, x, y):
        """Stage pixel -> page (CSS) pixel."""
        ox = self.box[0] - self.page[0] if self.box else 0
        oy = self.box[1] - self.page[1] if self.box else 0
        return round((ox + x) * self.css, 1), round((oy + y) * self.css, 1)

    def click(self, x, y):
        cx, cy = self._css(x, y)
        self._send("Input.dispatchMouseEvent", type="mouseMoved", x=cx, y=cy)
        time.sleep(0.03)
        self._send("Input.dispatchMouseEvent", type="mousePressed", x=cx, y=cy, button="left", buttons=1, clickCount=1)
        time.sleep(0.04)
        self._send("Input.dispatchMouseEvent", type="mouseReleased", x=cx, y=cy, button="left", buttons=0, clickCount=1)

    def mouse(self, x, y, down):
        """Left button down / up at a stage point, for a button that has to be held."""
        cx, cy = self._css(x, y)
        if down:
            self._send("Input.dispatchMouseEvent", type="mouseMoved", x=cx, y=cy)
            time.sleep(0.03)
        self._send("Input.dispatchMouseEvent", type="mousePressed" if down else "mouseReleased", x=cx, y=cy,
                   button="left", buttons=1 if down else 0, clickCount=1)

    def move(self, x, y):
        """Pointer to a stage point with the left button still down (after mouse(.., True)): a drag."""
        cx, cy = self._css(x, y)
        self._send("Input.dispatchMouseEvent", type="mouseMoved", x=cx, y=cy, button="left", buttons=1)

    def wheel(self, x, y, notches):
        cx, cy = self._css(x, y)
        self._send("Input.dispatchMouseEvent", type="mouseMoved", x=cx, y=cy)
        time.sleep(0.08)
        for _ in range(abs(int(notches))):
            self._send("Input.dispatchMouseEvent", type="mouseWheel", x=cx, y=cy, deltaX=0,
                       deltaY=100 if notches > 0 else -100)
            time.sleep(0.04)

    def close(self):
        """Leave the game window where the user can find it, and let go of the connection."""
        if self.cfg.hide_window and self.hwnd and user32.IsWindow(self.hwnd):
            l, t = _rect(self.hwnd)[:2]
            if l >= user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78):
                x, y = self.home or (40, 10)
                user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        self._drop()
