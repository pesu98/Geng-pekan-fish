"""Background mode: talk to one Chrome window directly instead of using the screen,
the keyboard and the mouse.

The bot starts its own Chrome window (own profile folder, remote debugging on a
local port) and from then on
  * gets its pictures from that tab     (Page.startScreencast / Page.captureScreenshot)
  * sends keys and clicks into that tab (Input.dispatchKeyEvent / dispatchMouseEvent)
so the window can sit behind other windows and your own keyboard and mouse stay free.

Only the standard library is used: a small WebSocket client and the JSON messages of
the Chrome DevTools Protocol.
"""
import base64
import io
import itertools
import json
import os
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import numpy as np

GAME_URL = "https://gengpekan.appcademy.app/"
VIEW = (1620, 911)           # the picture size the detectors were tuned at
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "GengPekanAutofish" / "chrome-profile"
KEYS = {                     # name -> (key, code, Windows virtual key)
    "SPACE": (" ", "Space", 32), "F": ("f", "KeyF", 70), "W": ("w", "KeyW", 87), "S": ("s", "KeyS", 83),
    "A": ("a", "KeyA", 65), "D": ("d", "KeyD", 68), "E": ("e", "KeyE", 69),
}


STALE_S = 0.15            # a picture older than this is not "now"


class Lost(Exception):
    """The connection to Chrome (or the game tab) is gone."""


# ------------------------------------------------------------------ websocket
class WebSocket:
    """Just enough of RFC 6455 for a local Chrome: text frames, ping/pong, close."""

    def __init__(self, url, timeout=5.0):
        u = urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.buf = b""
        self.lock = threading.Lock()                     # keys may be let go from another thread
        while b"\r\n\r\n" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise Lost("Chrome closed the connection during the handshake")
            self.buf += chunk
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise Lost("Chrome refused the connection: " + head.split(b"\r\n", 1)[0].decode(errors="replace"))

    def send(self, text, opcode=1):
        data = text.encode() if isinstance(text, str) else text
        n = len(data)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else
                                         bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else
                                         bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        body = (np.frombuffer(data, np.uint8) ^ np.resize(np.frombuffer(mask, np.uint8), n)).tobytes() if n else b""
        try:
            with self.lock:
                self.sock.sendall(head + mask + body)
        except OSError as e:
            raise Lost(f"connection to Chrome lost ({e})")

    def _need(self, n, deadline):
        while len(self.buf) < n:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            self.sock.settimeout(left)
            try:
                chunk = self.sock.recv(1 << 20)
            except socket.timeout:
                return False
            except OSError as e:
                raise Lost(f"connection to Chrome lost ({e})")
            if not chunk:
                raise Lost("Chrome closed the connection")
            self.buf += chunk
        return True

    def recv(self, timeout):
        """One whole text message, or None if nothing complete arrives in time."""
        deadline = time.monotonic() + max(0.0, timeout)
        parts = []
        while True:
            if not self._need(2, deadline):
                return None
            b0, b1 = self.buf[0], self.buf[1]
            n, off = b1 & 0x7F, 2
            if n == 126:
                if not self._need(4, deadline):
                    return None
                n, off = struct.unpack(">H", self.buf[2:4])[0], 4
            elif n == 127:
                if not self._need(10, deadline):
                    return None
                n, off = struct.unpack(">Q", self.buf[2:10])[0], 10
            # once a frame has started, finish it: half a message is of no use
            if not self._need(off + n, max(deadline, time.monotonic() + 5.0)):
                raise Lost("Chrome stopped in the middle of a message")
            data, self.buf = self.buf[off:off + n], self.buf[off + n:]
            op = b0 & 0x0F
            if op == 9:
                self.send(data, opcode=10)
            elif op == 8:
                raise Lost("Chrome closed the connection")
            elif op in (0, 1, 2):
                parts.append(data)
                if b0 & 0x80:
                    return b"".join(parts).decode("utf-8", errors="replace")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# --------------------------------------------------------------------- chrome
def find_chrome():
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if p.exists():
                return str(p)
    return None


def _endpoint(profile):
    """Chrome writes the port it listens on into its profile folder -> ws URL or None."""
    try:
        port, path = (profile / "DevToolsActivePort").read_text().split("\n")[:2]
        return f"ws://127.0.0.1:{int(port)}{path.strip()}"
    except (OSError, ValueError):
        return None


def running_pid(profile=PROFILE):
    """Process id of the bot's Chrome when it is running, else None (asks Chrome, attaches to nothing)."""
    url = _endpoint(profile)
    if not url:
        return None
    try:
        ws = WebSocket(url, timeout=1.0)
    except (OSError, Lost):
        return None
    try:
        ws.send(json.dumps({"id": 1, "method": "SystemInfo.getProcessInfo"}))
        end = time.monotonic() + 3.0
        while True:
            raw = ws.recv(end - time.monotonic())
            if raw is None:
                return 0
            m = json.loads(raw)
            if m.get("id") == 1:
                return next((p["id"] for p in m.get("result", {}).get("processInfo", []) if p.get("type") == "browser"), 0)
    except (OSError, Lost, ValueError):
        return 0                                         # running, but it would not say which process
    finally:
        ws.close()


def launch(profile=PROFILE, url=GAME_URL):
    """Start the bot's own Chrome window (does nothing to your normal Chrome)."""
    exe = find_chrome()
    if exe is None:
        raise Lost("Google Chrome was not found on this PC")
    profile.mkdir(parents=True, exist_ok=True)
    try:
        (profile / "DevToolsActivePort").unlink()
    except OSError:
        pass
    subprocess.Popen([
        exe, f"--user-data-dir={profile}", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
        # keep the game running at full speed while the window is covered or not the active one
        "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
        "--disable-background-timer-throttling", "--disable-features=CalculateNativeWinOcclusion",
        "--window-size=1680,1060", "--new-window", url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


class Game:
    """The game tab in the bot's Chrome window: pictures out, keys and clicks in."""

    def __init__(self, profile=PROFILE, log=lambda m: None):
        self.profile, self.log = Path(profile), log
        self.ws = self.session = self.target = None
        self.view = VIEW
        self.ids = itertools.count(1)
        self.frame = None            # latest decoded picture (RGB array)
        self.frame_at = 0.0          # when it arrived
        self.shot_at = 0.0           # when Chrome drew the newest one (clock time)
        self.scale = 1.0             # picture pixels per page unit (measured; 1 unless Chrome sends more)
        self.shrink = 1.0            # 1 / the screen's scaling, for one-off screenshots
        self.pending = None          # newest picture not decoded yet (base64 text)
        self.casting = False
        self.mouse = (0.0, 0.0)

    # ---- connection
    def connect(self, start=True):
        """Attach to the game tab. start=True opens the bot's Chrome window if it is not running."""
        self.close()
        url = _endpoint(self.profile)
        ws = None
        if url:
            try:
                ws = WebSocket(url, timeout=1.5)
            except (OSError, Lost):
                ws = None
        if ws is None:
            if not start:
                raise Lost("the bot's Chrome window is not open")
            launch(self.profile)
            self.log("opened the bot's Chrome window")
            end = time.monotonic() + 20
            while ws is None and time.monotonic() < end:
                time.sleep(0.4)
                url = _endpoint(self.profile)
                if url:
                    try:
                        ws = WebSocket(url, timeout=1.5)
                    except (OSError, Lost):
                        ws = None
            if ws is None:
                raise Lost("could not reach the bot's Chrome window")
        self.ws = ws
        tab = None
        for _ in range(40):                              # the tab needs a moment after a fresh start
            pages = [t for t in self.call("Target.getTargets", session=None)["targetInfos"] if t["type"] == "page"]
            tab = next((t for t in pages if "gengpekan" in t["url"]), None)
            if tab or not start:
                break
            time.sleep(0.25)
        if tab is None:
            if not start:
                raise Lost("the game is not open in the bot's Chrome window")
            tab = {"targetId": self.call("Target.createTarget", {"url": GAME_URL}, session=None)["targetId"]}
        self.target = tab["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": tab["targetId"], "flatten": True},
                                 session=None)["sessionId"]
        self.call("Page.enable")
        return self

    def browser_pid(self):
        """Process id of this Chrome (to tell its window from your normal Chrome), or None."""
        try:
            procs = self.call("SystemInfo.getProcessInfo", session=None)["processInfo"]
            return next(p["id"] for p in procs if p["type"] == "browser")
        except (Lost, KeyError, StopIteration):
            if self.ws is None:
                raise
            return None

    def close(self):
        if self.ws is not None:
            try:
                self.release()
            except Lost:
                pass
            self.ws.close()
        self.ws = self.session = None
        self.casting = False

    def call(self, method, params=None, session="tab", timeout=8.0):
        if self.ws is None:
            raise Lost("not connected to Chrome")
        mine = next(self.ids)
        msg = {"id": mine, "method": method, "params": params or {}}
        if session == "tab":
            msg["sessionId"] = self.session
        self.ws.send(json.dumps(msg))
        end = time.monotonic() + timeout
        while True:
            raw = self.ws.recv(end - time.monotonic())
            if raw is None:
                raise Lost(f"Chrome did not answer {method}")
            m = json.loads(raw)
            if m.get("id") == mine:
                if "error" in m:
                    raise Lost(f"{method}: {m['error'].get('message')}")
                return m.get("result", {})
            self._event(m)

    def send(self, method, params):
        """Fire and forget (input events): the answer is skipped when it comes by."""
        if self.ws is None:
            raise Lost("not connected to Chrome")
        self.ws.send(json.dumps({"id": next(self.ids), "method": method, "params": params, "sessionId": self.session}))

    def _event(self, m):
        method = m.get("method")
        if method == "Page.screencastFrame":
            p = m["params"]
            self.pending = p["data"]
            self.shot_at = (p.get("metadata") or {}).get("timestamp") or time.time()   # when Chrome drew it
            self.frame_at = time.monotonic()
            self.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]})
        elif method in ("Target.detachedFromTarget", "Target.targetDestroyed", "Inspector.detached"):
            raise Lost("the game tab was closed")

    # ---- pictures
    def evaluate(self, expression):
        return self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True})["result"].get("value")

    def fit_window(self):
        """Size the window so the page area is VIEW page units (as far as the screen allows).

        The game lays its panels out by page units, so this is the layout the detectors were tuned
        on. On a scaled screen (Windows 125 %, 150 % ...) the picture of it simply has more pixels."""
        try:
            want = VIEW
            win = self.call("Browser.getWindowForTarget", {"targetId": self.target}, session=None)
            if win["bounds"].get("windowState", "normal") != "normal":
                self.call("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "normal"}},
                          session=None)
                win = self.call("Browser.getWindowForTarget", {"targetId": self.target}, session=None)
            for _ in range(3):
                iw, ih = self.evaluate("[innerWidth, innerHeight]")
                if (iw, ih) == want:
                    break
                b = win["bounds"]
                b = {"width": b["width"] + want[0] - iw, "height": b["height"] + want[1] - ih}
                self.call("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": b}, session=None)
                time.sleep(0.3)
                win = self.call("Browser.getWindowForTarget", {"targetId": self.target}, session=None)
        except (Lost, KeyError, TypeError) as e:
            if self.ws is None:
                raise
            self.log(f"could not size the window ({e})")
        return tuple(self.evaluate("[innerWidth, innerHeight]"))

    def prepare(self):
        """Take the tab over: page area at the tuned size, behaves as focused, starts sending pictures."""
        self.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.view = self.fit_window()
        # one picture pixel per page unit, also on a scaled screen (Windows 150 % would send 1.5x
        # the pixels: slower, and nothing gained)
        self.shrink = 1.0 / float(self.evaluate("devicePixelRatio") or 1.0)
        self.call("Page.startScreencast", {"format": "png", "everyNthFrame": 1,
                                           "maxWidth": int(self.view[0]), "maxHeight": int(self.view[1])})
        self.casting = True
        self.frame = self.pending = None

    def release(self):
        """Hand the tab back: stop the pictures, let go of every key, give the window its own size again."""
        if self.ws is None or self.session is None:
            return
        for name in KEYS:
            self.key_event(name, False)
        if self.casting:
            self.casting = False
            self.call("Page.stopScreencast")
            self.call("Emulation.setFocusEmulationEnabled", {"enabled": False})

    def grab(self, wait=0.25):
        """Newest picture of the game as an RGB array (the stage, VIEW-sized)."""
        if not self.casting:
            self.prepare()
        end = time.monotonic() + wait
        while True:                                      # read whatever has arrived, keep only the newest
            raw = self.ws.recv(0.0 if self._fresh() else max(0.0, end - time.monotonic()))
            if raw is None:
                break
            self._event(json.loads(raw))
        # Chrome sends the next picture only after the last one was received, so one that sat unread
        # (the bot was busy, or the page stood still) shows the past: then take a new one outright
        old = self.pending is not None and not self._fresh()
        if old or (self.pending is None and (self.frame is None or time.monotonic() - self.frame_at > 2.0)):
            self.pending = self.call("Page.captureScreenshot", {
                "format": "png", "optimizeForSpeed": True,
                "clip": {"x": 0, "y": 0, "width": self.view[0], "height": self.view[1], "scale": self.shrink}},
                timeout=3.0)["data"]         # no answer = the tab draws nothing (minimised?): reconnect, which restores it
            self.shot_at = time.time()
            self.frame_at = time.monotonic()
        if self.pending is not None:
            from PIL import Image
            data, self.pending = self.pending, None
            was = None if self.frame is None else self.frame.shape
            self.frame = np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB"))
            if self.frame.shape != was:                  # first picture, or the window went to another screen
                wide = self.evaluate("innerWidth")
                if wide:
                    self.scale = self.frame.shape[1] / float(wide)
        if self.frame is None:
            raise Lost("no picture from the game tab")
        return self.frame

    def scroll(self, x, y, notches):
        """Mouse wheel over a point of the picture; notches > 0 moves the page / list down."""
        at = {"x": x / self.scale, "y": y / self.scale, "pointerType": "mouse"}
        self.send("Input.dispatchMouseEvent", {**at, "type": "mouseMoved", "button": "none"})
        self.send("Input.dispatchMouseEvent", {**at, "type": "mouseWheel", "deltaX": 0, "deltaY": 100 * int(notches)})

    def _fresh(self):
        return self.pending is not None and time.time() - self.shot_at < STALE_S

    # ---- input
    def key_event(self, name, down):
        key, code, vk = KEYS[name]
        self.send("Input.dispatchKeyEvent", {"type": "rawKeyDown" if down else "keyUp", "key": key, "code": code,
                                             "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk})

    def click(self, x, y):
        """Left click at a point of the picture."""
        base = {"x": x / self.scale, "y": y / self.scale, "button": "left", "pointerType": "mouse"}
        self.send("Input.dispatchMouseEvent", {**base, "type": "mouseMoved", "button": "none"})
        self.send("Input.dispatchMouseEvent", {**base, "type": "mousePressed", "buttons": 1, "clickCount": 1})
        time.sleep(0.03)
        self.send("Input.dispatchMouseEvent", {**base, "type": "mouseReleased", "buttons": 0, "clickCount": 1})
