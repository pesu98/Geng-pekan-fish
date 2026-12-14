"""Geng Pekan auto-fisher: reads the game off the screen, plays bottom fishing.

    python autofish.py            control window (F8 start/pause, F9 quit)
    python autofish.py --dry-run  same, but only watches - sends no keys or clicks
    python autofish.py --start    brings the game to the front and starts at once (no F8)
    python autofish.py check      one-off: save check.png showing what the bot sees
    python autofish.py login      background mode: open the bot's Chrome as a plain window to sign in
    python autofish.py --background / --normal   start in that mode (same as the tick box; see the two .bat files)

Have the game open in Chrome on the fishing screen with "Pancing Dasar" ready,
then press F8 while the game has focus. The bot only acts while the game's
browser window is the active window. When the basket is full it sails to the
port, sells, fills the tank, sails back and carries on (see bot.py, _trip).

Background mode ("background": true / the tick box) plays the game in the bot's own Chrome
window instead, without the real mouse or keyboard and with that window anywhere behind your
other windows - see bgchrome.py.
"""
import json
import os
from queue import Empty, SimpleQueue
import sys
import threading
import time
from dataclasses import asdict, fields
from pathlib import Path

import vision
import winio
from bot import (BAITS, LURE_STYLES, PLACES, SEA_TIMES, SPOT_NO_TECH, SPOTS, TECH_HINT, WORLD_NO_PLAY, WORLD_SPOTS, WORLDS, TECHS, Bot, Config, Stop, bait_order, spot_baits, spot_depths,
                 technique)

# settings, log and pictures live next to the program - next to the .exe when built as one
# (see build.bat), where __file__ would point into PyInstaller's temporary folder
HERE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
CONFIG_PATH = HERE / "config.json"
LOG_PATH = HERE / "autofish.log"        # everything the control window logs
STOP_PATH = HERE / "stop.png"           # the game picture at the moment the bot last stopped by itself
STOPS_DIR = HERE / "stops"              # ... and the last few of those, by date and time (to see later what was up)
PROFILE_PATH = HERE / "chrome-profile"  # background mode: the bot's own Chrome keeps its sign-in here
_OLD_PROFILE = Path(os.environ.get("LOCALAPPDATA", "")) / "GengPekanAutofish" / "chrome-profile"
if not PROFILE_PATH.exists() and os.environ.get("LOCALAPPDATA") and _OLD_PROFILE.is_dir():
    PROFILE_PATH = _OLD_PROFILE         # a PC set up by the earlier background mode: its sign-in lives there


def load_config():
    cfg = Config()
    if CONFIG_PATH.exists():
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Config)}
        for k, v in data.items():
            if k in known:
                setattr(cfg, k, v)
        if "spot" not in data:                         # settings from before the bot had a list of spots
            if data.get("spot_xy"):
                cfg.spot = ""                          # a map point of the player's own: keep sailing to that
            elif (cfg.seabed_m, cfg.target_depth_m) != spot_depths(cfg, cfg.spot):
                cfg.spot_depths = {cfg.spot: [cfg.seabed_m, cfg.target_depth_m]}
        if cfg.spot not in PLACES:
            cfg.spot = ""
        cfg.technique = technique(cfg)
    else:
        save_config(cfg)
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")


def locate(cfg):
    """-> (hwnd or None, stage box) or (None, None) when the game is not on screen."""
    found = winio.find_game_window(cfg.window_title)
    if found is None:
        return None, None
    hwnd, view = found
    box = tuple(cfg.stage) if cfg.stage else winio.stage_in_viewport(view)
    return hwnd, box


class ScreenIO:
    """The game in your own Chrome: read off the screen and played with the real mouse and
    keyboard, so its window has to be the active one. (bgchrome.BackgroundIO is the other way.)"""

    background = False

    def __init__(self, cfg):
        self.cfg = cfg
        self.hwnd = self.box = None
        self.located_at = -10.0
        self.allow_launch = False

    def locate(self, now, need_front=True):
        """-> None when the game can be read (and played), else what is in the way."""
        if now - self.located_at > 1.0:                # window lookup is cached for a second
            self.hwnd, self.box = locate(self.cfg)
            self.located_at = now
        if self.box is None:
            return f'Game tab not found (looking for "{self.cfg.window_title}" in Chrome).'
        if need_front and not winio.is_foreground(self.hwnd):
            return "Waiting: click the game window (bot only acts when it is in front)."
        return None

    def grab(self):
        return winio.grab(self.box)

    def key_event(self, name, down):
        winio.key_event(name, down)

    def click(self, x, y):
        winio.click(self.box[0] + x, self.box[1] + y)

    def mouse(self, x, y, down):
        winio.mouse_button(self.box[0] + x, self.box[1] + y, down)

    def move(self, x, y):
        winio.move(self.box[0] + x, self.box[1] + y)

    def wheel(self, x, y, notches):
        winio.wheel(self.box[0] + x, self.box[1] + y, notches)

    def close(self):
        pass


def make_io(cfg):
    if cfg.background:
        import bgchrome
        return bgchrome.BackgroundIO(cfg, PROFILE_PATH)
    return ScreenIO(cfg)


class KeyActions:
    """Real input: Space to hold/tap, A/D held to pull sideways, single presses of
    F (net) and W/S (swipe up/down), mouse click for the keep button. Coordinates are stage
    pixels; io (ScreenIO / BackgroundIO) gets them to the game."""

    SIDE_KEY = {-1: "A", 1: "D"}
    sends_input = True

    def __init__(self, io):
        self.io = io
        self.held = False
        self.side_dir = 0
        self.gas = False               # W held: the throttle of a boat that is steered by hand (Kenyir)
        self.pressed = None            # stage point the left mouse button is held down at

    def hold(self, on):
        if on != self.held:
            self.io.key_event("SPACE", on)
            self.held = on

    def press(self, x, y):
        """Keep the left mouse button down at a stage point until unpress()."""
        self.unpress()
        self._mouse(x, y, True)
        self.pressed = (x, y)

    def unpress(self):
        if self.pressed is not None:
            self._mouse(*self.pressed, False)
            self.pressed = None

    def drag_to(self, x, y):
        """Pull the pointer to another stage point with the button still down (after press()), in
        a few steps so the game sees a drag; unpress() then lets go there."""
        if self.pressed is None:
            return
        x0, y0 = self.pressed
        for i in range(1, 7):
            self._move(x0 + (x - x0) * i / 6, y0 + (y - y0) * i / 6)
            time.sleep(0.02)
        self.pressed = (x, y)

    def _mouse(self, x, y, down):
        self.io.mouse(x, y, down)

    def _move(self, x, y):
        self.io.move(x, y)

    def tap(self):
        self.hold(False)
        self.io.key_event("SPACE", True)
        time.sleep(0.05)
        self.io.key_event("SPACE", False)

    def side(self, d):
        """Hold A (d=-1) or D (d=+1); 0 lets go."""
        if d != self.side_dir:
            if self.side_dir:
                self.io.key_event(self.SIDE_KEY[self.side_dir], False)
            if d:
                self.io.key_event(self.SIDE_KEY[d], True)
            self.side_dir = d

    def throttle(self, on):
        """Hold W: a boat's throttle, where the bot steers it (bot.Bot._world)."""
        if on != self.gas:
            self.io.key_event("W", on)
            self.gas = on

    def release_all(self):
        self.hold(False)
        self.side(0)
        self.throttle(False)
        self.unpress()

    def key(self, name):
        self.io.key_event(name, True)
        time.sleep(0.04)
        self.io.key_event(name, False)

    def click(self, x, y):
        self.io.click(x, y)

    @property
    def can_type(self):
        """Text can be put into a field of the game (only the bot's own Chrome window takes it)."""
        return hasattr(self.io, "type_text")

    def type_text(self, text):
        """Type into the field that has the focus (the town's search panel, see bot.Bot._search)."""
        self.io.type_text(text)

    def scroll(self, x, y, notches):
        """Mouse wheel over a stage point; notches > 0 = further down the list."""
        self.io.wheel(x, y, notches)

    def mekong_departure(self):
        select = self.sends_input
        if self.io.background:
            try:
                return self.io.mekong_departure(select)
            except (OSError, RuntimeError, TimeoutError):
                return "waiting"
        try:
            from mekong_time import read_selector
            label, point = read_selector(self.io.grab())
        except OSError:
            return "waiting"
        except ImportError as exc:
            raise Stop("Windows text recognition is unavailable. Use background mode for Mekong.") from exc
        if label in ("malam", "maghrib"):
            return label
        if not point:
            return "waiting"
        if select and winio.is_foreground(self.io.hwnd):
            self.click(*point)
            time.sleep(0.15)
            if winio.is_foreground(self.io.hwnd):
                self.key("M")        # native select: type the start of "Malam bulan penuh"
                self.key("ENTER")
        return "selecting"

    def sea_time(self, want=None):
        """The home sea's time of day, read from the game's page - and with `want`, one step of the game's
        own "Tukar waktu" towards it (see BackgroundIO.sea_time). None: not possible here (the game on
        the screen instead of the bot's own Chrome); {"s": "waiting"} when the page does not answer."""
        if not self.io.background:
            return None
        if want is not None and not self.sends_input:
            want = None                                # a dry run only looks
        try:
            return self.io.sea_time(want)
        except (OSError, RuntimeError, TimeoutError, AttributeError):
            return {"s": "waiting"}

    def seabed(self):
        """The water's depth in m as the game's depth gauge writes it ("2.5 / 5 m" -> 5.0), read from
        the page itself; None when it cannot be read (the game on the screen, no gauge up)."""
        cdp = getattr(self.io, "cdp", None)
        if cdp is None:
            return None
        try:
            res = cdp.call("Runtime.evaluate", returnByValue=True, expression=(
                "(() => { const e = document.querySelector('.pc-gauge [data-k=\"gTeks\"]');"
                " return e ? e.textContent : ''; })()"))
            text = str(res["result"].get("value") or "")
            return float(text.split("/")[1].replace("m", "").strip())
        except Exception:
            return None


class DryActions(KeyActions):
    """Same bookkeeping, no input sent."""

    sends_input = False

    def hold(self, on):
        self.held = on

    def tap(self):
        self.held = False

    def _mouse(self, x, y, down):
        pass

    def _move(self, x, y):
        pass

    def side(self, d):
        self.side_dir = d

    def throttle(self, on):
        self.gas = on

    def key(self, name):
        pass

    def click(self, x, y):
        pass

    def type_text(self, text):
        pass

    def scroll(self, x, y, notches):
        pass


class Runner(threading.Thread):
    def __init__(self, cfg, dry):
        super().__init__(daemon=True)
        self.cfg, self.dry = cfg, dry
        self.io = make_io(cfg)
        self.io.allow_launch = True
        self.act = DryActions(self.io) if dry else KeyActions(self.io)
        self.lines = []
        self.bot = Bot(cfg, self.act, self.log)
        self.commands = SimpleQueue()
        self.pause_trip = False
        self.clock_offset = 0.0
        self.running = False
        self.quit = False
        self.status = "Paused. Press Start." if cfg.background else "Paused. Press F8 with the game in front."
        self.io_note = ""                       # background, while paused: what the game window is doing
        self.reading = None
        self.fps = 0.0
        self.awake, self.nudged = False, -99.0

    NUDGE_S = 30.0                              # Windows calls the PC idle after 4 minutes without input

    def _awake(self, now):
        """While the bot runs (keep_awake): no sleep, no screen saver, and every NUDGE_S a mouse
        move of no distance, so Windows does not call the PC idle. Background mode sends the
        game its input without touching the real mouse or keyboard, so to Windows nobody is
        there - and a scheduled task that waits for an idle PC (to shut it down, say) starts."""
        want = self.running and bool(self.cfg.keep_awake) and not self.dry
        if want != self.awake:
            winio.stay_awake(want)
            self.awake = want
        if want and now - self.nudged >= self.NUDGE_S:
            winio.nudge()
            self.nudged = now

    def log(self, msg):
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        self.lines.append(line)
        del self.lines[:-200]
        try:                                           # the whole session, for looking back at a stop
            with LOG_PATH.open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d')} {line}\n")
        except OSError:
            pass

    def _toggle(self):
        self.running = not self.running
        self.act.release_all()
        if self.running:
            self._pick_io()
            self.io.allow_launch = True
            now = time.monotonic()
            if self.pause_trip and self.paused_route == (self.cfg.spot, self.io.background):
                self.clock_offset += now - self.stopped_at
            else:
                self.bot.reset(now - self.clock_offset)
            if not self.pause_trip and now - self.stopped_at > 15:    # time enough for the player to have sailed somewhere else
                self.bot.at_spot = None                    # so look at the sea map again (see Bot._here)
            self.log("started" + (" (dry run - no input sent)" if self.dry else "")
                     + (" - background mode" if self.io.background else ""))
        else:
            self.stopped_at = time.monotonic()
            self.pause_trip = self.bot.trip is not None
            self.paused_route = (self.cfg.spot, self.io.background)
            self.status = "Paused. Press Start to resume." if self.io.background else "Paused. Press F8 to resume."
            self.log("paused")

    def _pick_io(self):
        """The 'run in the background' tick box may have changed while paused."""
        if self.io.background != bool(self.cfg.background):
            self.io.close()
            self.io = self.act.io = make_io(self.cfg)
            self.io_note = ""

    stopped_at = 0.0

    def run(self):
        f8 = f9 = False
        hint = None
        try:
            while not self.quit:
                # background mode: you are working in other programs, so F8 / F9 only count in
                # the control window or the game window - elsewhere they belong to that program
                mine = not self.io.background or winio.foreground_is_ours() or self.io.in_front()
                d8, d9 = mine and winio.key_pressed("F8"), mine and winio.key_pressed("F9")
                target = not self.running if d8 and not f8 else self.running
                try:
                    while True:
                        target = self.commands.get_nowait()
                except Empty:
                    pass
                if target != self.running:
                    self._toggle()
                if d9 and not f9:
                    self.quit = True
                f8, f9 = d8, d9
                t0 = time.monotonic()
                self._awake(t0)
                if not self.running:
                    self._pick_io()
                    if self.io.background:             # open / find the game window while waiting for Start
                        self.io_note = self.io.locate(t0, need_front=False) or "The game window is ready."
                    time.sleep(0.05)
                    continue
                problem = self.io.locate(t0, need_front=not self.dry)
                if problem:
                    self.act.release_all()
                    self.status = problem
                    time.sleep(0.15)
                    continue
                try:
                    frame = self.io.grab()
                except OSError:
                    self.act.release_all()
                    self.status = "Cannot read the game window's picture."
                    time.sleep(0.3)
                    continue
                r = vision.analyze(frame, hint, travel=self.bot.trip is not None, baits=bait_order(self.cfg))
                hint = r.dial
                self.reading = r
                try:
                    self.bot.tick(r, t0 - self.clock_offset)
                    self.status = self.bot.note
                    if self.bot.snap:                  # the bot wants this frame kept, to look at later
                        name, self.bot.snap = self.bot.snap, None
                        try:
                            from PIL import Image
                            STOPS_DIR.mkdir(exist_ok=True)
                            Image.fromarray(frame).save(STOPS_DIR / time.strftime(f"{name}-%Y%m%d-%H%M%S.png"))
                            for old in sorted(STOPS_DIR.glob(f"{name}-*.png"))[:-12]:
                                old.unlink()
                        except Exception:
                            pass
                except Stop as e:
                    self.pause_trip = False
                    self.running = False
                    self.stopped_at = time.monotonic()
                    self.act.release_all()
                    self.status = f"Stopped: {e}"
                    self.log(self.status)
                    winio.beep()
                    try:
                        from PIL import Image
                        shot = Image.fromarray(self.io.grab())
                        shot.save(STOP_PATH)
                        STOPS_DIR.mkdir(exist_ok=True)
                        shot.save(STOPS_DIR / time.strftime("stop-%Y%m%d-%H%M%S.png"))
                        for old in sorted(STOPS_DIR.glob("stop-*.png"))[:-20]:
                            old.unlink()
                    except Exception:
                        pass
                dt = time.monotonic() - t0
                self.fps = 0.9 * self.fps + 0.1 / max(dt, 1e-3) if self.fps else 1 / max(dt, 1e-3)
                time.sleep(max(0.0, self.cfg.tick_ms / 1000 - dt))
        finally:
            self.running = False
            self._awake(0.0)
            self.act.release_all()
            self.io.close()


def run_gui(cfg, dry, start=False, stock=None):
    import tkinter as tk
    from tkinter import ttk

    runner = Runner(cfg, dry)
    root = tk.Tk()
    root.title("Auto-fisher" + (" (dry run)" if dry else ""))
    root.attributes("-topmost", not cfg.background)    # background mode: stay out of the way
    root.geometry("720x560+8+70")
    root.minsize(660, 490)
    root.title("Geng Pekan | Fishing console" + (" | Dry run" if dry else ""))
    header = tk.Frame(root, bg="#183a41", padx=22, pady=14)
    header.pack(fill="x")
    tk.Label(header, text="Geng Pekan", font=("Segoe UI", 19, "bold"),
             fg="white", bg="#183a41").pack(side="left")
    controls = tk.Frame(header, bg="#183a41")
    controls.pack(side="right")
    start_btn = ttk.Button(controls, text="Start", command=lambda: request_run(True))
    pause_btn = ttk.Button(controls, text="Pause", command=lambda: request_run(False))
    start_btn.pack(side="left", padx=4)
    pause_btn.pack(side="left")

    def request_run(on):
        if on != runner.running:
            if on and not cfg.background and not dry:
                game = winio.find_game_window(cfg.window_title)
                if game:
                    winio.to_front(game[0])
            runner.commands.put(on)

    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=14, pady=12)
    dashboard = ttk.Frame(tabs, padding=14)
    settings = ttk.Frame(tabs, padding=10)
    more = ttk.Frame(tabs, padding=12)
    for panel, name in ((dashboard, "Session"), (settings, "Trip settings"), (more, "Fishing controls")):
        tabs.add(panel, text=name)
    phase = tk.StringVar(value="Paused")
    status = tk.StringVar()
    destination = tk.StringVar()
    ttk.Label(dashboard, textvariable=destination, font=("Segoe UI", 10)).pack(anchor="w")
    ttk.Label(dashboard, textvariable=phase, font=("Segoe UI", 23, "bold")).pack(anchor="w")
    ttk.Label(dashboard, textvariable=status, wraplength=605).pack(fill="x")
    route = tk.Canvas(dashboard, height=64, bg="#edf3f1", highlightthickness=0)
    route.pack(fill="x", pady=9)
    stages = ("Fishing", "Going to sell", "Selling & supplies", "Returning")
    nodes = []
    def draw_route(event):
        route.delete("all")
        nodes.clear()
        points = [(i + 0.5) * event.width / len(stages) for i in range(len(stages))]
        route.create_line(points[0], 20, points[-1], 20, fill="#9cb8b3", width=2)
        for x, name in zip(points, stages):
            nodes.append(route.create_oval(x-7, 13, x+7, 27, fill="white", outline="#537571", width=2))
            route.create_text(x, 46, text=name, fill="#23494a", font=("Segoe UI", 10))
    route.bind("<Configure>", draw_route)
    metrics = ttk.Frame(dashboard)
    metrics.pack(fill="x")
    values = []
    for i, title in enumerate(("Catches", "Completed trips", "Game screen")):
        metrics.columnconfigure(i, weight=1, uniform="metrics")
        card = ttk.LabelFrame(metrics, text=title, padding=(10, 2))
        card.grid(row=0, column=i, sticky="ew", padx=3)
        value = tk.StringVar(value="-")
        ttk.Label(card, textvariable=value, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        values.append(value)
    ttk.Label(dashboard, text="Session activity", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 3))
    history = ttk.Frame(dashboard)
    history.pack(fill="both", expand=True)
    logbox = tk.Text(history, height=4, font=("Consolas", 9), relief="flat", state="disabled", wrap="word")
    scroll = ttk.Scrollbar(history, command=logbox.yview)
    logbox.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    logbox.pack(fill="both", expand=True)

    # ---- settings: applied at once (also while the bot runs) and saved to config.json
    ui = ("Segoe UI", 9)
    hint = tk.StringVar()

    def number_box(parent, name, width, lo, hi, whole=False):
        """Entry bound to one numeric setting; a value that cannot be used turns red and is ignored."""
        var = tk.StringVar(value=f"{getattr(cfg, name):g}")
        box = tk.Entry(parent, textvariable=var, width=width, font=ui, justify="right")

        def changed(*_):
            try:
                v = float(var.get().replace(",", "."))
                ok = lo <= v <= hi and (not whole or v == int(v))
            except ValueError:
                ok = False
            box.config(fg="black" if ok else "#c0392b")
            if ok:
                setattr(cfg, name, int(v) if whole else v)
                if name in ("seabed_m", "target_depth_m") and cfg.spot in PLACES and not switching:
                    # typed by the player: these are this spot's depths from now on
                    cfg.spot_depths = {**(cfg.spot_depths or {}), cfg.spot: [cfg.seabed_m, cfg.target_depth_m]}
                save_config(cfg)
            depth_hint()

        var.trace_add("write", changed)
        boxes[name] = var
        return box

    def depth_hint():
        t, sea = cfg.target_depth_m, cfg.seabed_m
        if t <= 0:
            hint.set("Depth 0 = lower until the reel stops by itself.")
        elif t > sea:
            hint.set(f"Depth is below the seabed ({sea:g} m) - the bait will just sit on the bottom.")
        elif t > sea - 2:
            hint.set("On the seabed the line can snag - 2 m or more above it is safer.")
        else:
            hint.set(f"The bait stops at about {t:g} m of {sea:g} m.")

    # ---- where to fish: each spot comes with its own two depths (the boxes below it)
    boxes, switching = {}, []
    spot_names = {**{k: v[0] for k, v in PLACES.items()}, "": "wherever the boat is"}
    spot_var = tk.StringVar(value=spot_names[cfg.spot if cfg.spot in PLACES else ""])

    def spot_changed(*_):
        cfg.spot = next(k for k, v in spot_names.items() if v == spot_var.get())
        if cfg.spot in PLACES:
            sea, stop = spot_depths(cfg, cfg.spot)
            switching.append(1)                        # the boxes are being filled in, not typed in
            boxes["seabed_m"].set(f"{sea:g}")
            boxes["target_depth_m"].set(f"{stop:g}")
            switching.clear()
        save_config(cfg)
        show_tech()
        fill_baits()

    # ---- how to fish: the technique tile the bot picks on the game's setup panel
    tech_var = tk.StringVar(value=TECHS[technique(cfg)])
    tech_hint = tk.StringVar()

    def show_tech():
        key = technique(cfg)
        if key in SPOT_NO_TECH.get(cfg.spot, ()):
            tech_hint.set(f"{TECHS[key]} is not offered at {PLACES[cfg.spot][0]} - the bot will stop at the setup panel.")
        elif cfg.spot in WORLD_SPOTS and key in WORLD_NO_PLAY.get(WORLD_SPOTS[cfg.spot][1], ()):
            tech_hint.set(f"{TECHS[key]} cannot be played by the bot in {WORLDS[WORLD_SPOTS[cfg.spot][1]][0]} yet - "
                          "it will stop at the setup panel. Pancing Dasar and Pelampung work there.")
        elif cfg.spot in WORLD_SPOTS:
            timing = " Mekong departs at Malam or Maghrib." if cfg.spot.startswith("mekong_") else ""
            # another world: the same baits under local names; sold and bought at Ah Seng's shop in town
            # (or at the home port, see Config.world_shop); no fuel there
            tech_hint.set(f"{TECHS[key]}: {TECH_HINT[key]}. {WORLDS[WORLD_SPOTS[cfg.spot][1]][0]} is reached through "
                          "Ekspedisi; catch and bait go over Ah Seng's counter in town (or the home port)." + timing)
        else:
            tech_hint.set(f"{TECHS[key]}: {TECH_HINT[key]}.")

    def tech_changed(*_):
        cfg.technique = next(k for k, v in TECHS.items() if v == tech_var.get())
        save_config(cfg)
        show_tech()

    tech_var.trace_add("write", tech_changed)
    show_tech()
    spot_var.trace_add("write", spot_changed)
    row_spot = tk.Frame(settings)
    row_spot.pack(padx=10, fill="x")
    tk.Label(row_spot, text="Fish at", font=ui).pack(side="left")
    spot_menu = ttk.Combobox(row_spot, textvariable=spot_var, values=list(spot_names.values()),
                            state="readonly", width=31, height=12)
    spot_menu.pack(side="left", padx=(4, 0))
    tk.Label(row_spot, text="   Technique", font=ui).pack(side="left")
    tech_menu = tk.OptionMenu(row_spot, tech_var, *TECHS.values())
    tech_menu.config(font=ui, width=13, pady=0)
    tech_menu.pack(side="left", padx=(4, 0))
    tk.Label(settings, wraplength=590, justify="left", textvariable=tech_hint, anchor="w", font=("Segoe UI", 8), fg="#555555").pack(padx=10, anchor="w")

    # ---- Lontar: how the lure is reeled in (each fish that follows it likes one way)
    lure_var = tk.StringVar(value=LURE_STYLES.get(cfg.lontar_style, LURE_STYLES["auto"]))

    def lure_changed(*_):
        cfg.lontar_style = next(k for k, v in LURE_STYLES.items() if v == lure_var.get())
        save_config(cfg)

    lure_var.trace_add("write", lure_changed)
    row_lure = tk.Frame(settings)
    row_lure.pack(padx=10, fill="x")
    tk.Label(row_lure, text="Lontar: reel the lure", font=ui).pack(side="left")
    lure_menu = tk.OptionMenu(row_lure, lure_var, *LURE_STYLES.values())
    lure_menu.config(font=ui, width=38, pady=0)
    lure_menu.pack(side="left", padx=(4, 0))

    # ---- home sea: the time of day to fish in (the bot sets the game's clock back to it)
    time_names = {**SEA_TIMES, "": "as it comes"}
    time_var = tk.StringVar(value=time_names.get(cfg.sea_time, time_names[""]))

    def time_changed(*_):
        cfg.sea_time = next(k for k, v in time_names.items() if v == time_var.get())
        save_config(cfg)

    time_var.trace_add("write", time_changed)
    row_time = tk.Frame(settings)
    row_time.pack(padx=10, fill="x")
    tk.Label(row_time, text="Home sea: time of day", font=ui).pack(side="left")
    time_menu = tk.OptionMenu(row_time, time_var, *time_names.values())
    time_menu.config(font=ui, width=12, pady=0)
    time_menu.pack(side="left", padx=(4, 0))
    tk.Label(row_time, text="  kept with the clock above the sea map (background mode)", font=("Segoe UI", 8),
             fg="#555555").pack(side="left")

    row1 = tk.Frame(settings)
    row1.pack(padx=10, fill="x")
    tk.Label(row1, text="Stop bait at", font=ui).pack(side="left")
    number_box(row1, "target_depth_m", 5, 0, 1000).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="m      Seabed", font=ui).pack(side="left")
    number_box(row1, "seabed_m", 5, 1, 1000).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="m      Stop after", font=ui).pack(side="left")
    number_box(row1, "max_catches", 4, 0, 9999, whole=True).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="fish", font=ui).pack(side="left")
    tk.Label(settings, textvariable=hint, anchor="w", font=("Segoe UI", 8), fg="#555555").pack(padx=10, anchor="w")
    depth_hint()

    # ---- basket full: port run
    def tick_box(parent, label, name, conv=None):
        var = tk.BooleanVar(value=bool(getattr(cfg, name)))

        def flip():
            setattr(cfg, name, conv(var.get()) if conv else var.get())
            save_config(cfg)

        return tk.Checkbutton(parent, text=label, variable=var, command=flip, font=ui, anchor="w")

    row0 = tk.Frame(settings)
    row0.pack(padx=10, fill="x")
    tick_box(row0, "Run in the background (own Chrome window, mouse and keyboard stay free)",
             "background").pack(side="left")
    tick_box(row0, "off-screen", "hide_window").pack(side="left", padx=(6, 0))

    row2 = tk.Frame(settings)
    row2.pack(padx=10, fill="x")
    tick_box(row2, "Basket full: sell at the port, sail back, fish on", "sell_when_full").pack(side="left")
    tick_box(row2, "fill the tank there", "refuel").pack(side="left", padx=(6, 0))
    row2a = tk.Frame(settings)
    row2a.pack(padx=10, fill="x")
    tick_box(row2a, "Basket full: let the new fish go and fish on (no port run for a full basket)",
             "release_when_full").pack(side="left")
    row2d = tk.Frame(settings)
    row2d.pack(padx=10, fill="x")
    tick_box(row2d, "Duel Pancing: start every duel itself with \"Cari lawan\" (off: only fish the duels you start)",
             "duel_auto").pack(side="left")
    row2b = tk.Frame(settings)
    row2b.pack(padx=10, fill="x")
    tick_box(row2b, "Other worlds: sell and buy bait at Ah Seng's shop in town (background mode only; off = home port)",
             "world_shop").pack(side="left")
    row3 = tk.Frame(settings)
    row3.pack(padx=10, fill="x")
    tk.Label(row3, text="      Bait:", font=ui).pack(side="left")
    bait_names = {**spot_baits(cfg.spot), "": "leave as it is"}     # the spot's own list, under its names
    backup_names = {**spot_baits(cfg.spot), "": "none"}
    if cfg.bait not in bait_names:                     # (a saved bait this spot does not list: the game's pick)
        cfg.bait = ""
    if cfg.bait_backup not in backup_names and cfg.bait_backup != "auto":
        cfg.bait_backup = ""
    bait_var = tk.StringVar(value=bait_names.get(cfg.bait, bait_names[""]))
    backup_var = tk.StringVar()

    def show_backup():
        """The second choice as the bot will use it ("auto" resolved; never the same as the first)."""
        order = bait_order(cfg)
        backup_var.set(backup_names.get(order[1] if len(order) > 1 else "", backup_names[""]))

    def bait_changed(*_):
        cfg.bait = next(k for k, v in bait_names.items() if v == bait_var.get())
        save_config(cfg)
        show_backup()

    def backup_changed(*_):
        picked = next(k for k, v in backup_names.items() if v == backup_var.get())
        order = bait_order(cfg)
        if picked != (order[1] if len(order) > 1 else ""):     # a real choice, not show_backup() writing it
            cfg.bait_backup = picked
            save_config(cfg)
            show_backup()

    show_backup()
    bait_var.trace_add("write", bait_changed)
    backup_var.trace_add("write", backup_changed)
    bait_menu = tk.OptionMenu(row3, bait_var, *bait_names.values())
    bait_menu.config(font=ui, width=15, pady=0)
    bait_menu.pack(side="left", padx=(4, 0))
    tk.Label(row3, text="  if there is none left:", font=ui).pack(side="left")
    backup_menu = tk.OptionMenu(row3, backup_var, *backup_names.values())
    backup_menu.config(font=ui, width=15, pady=0)
    backup_menu.pack(side="left", padx=(4, 0))

    def fill_baits():
        """Another spot: the two bait lists become that place's own (a river has fewer baits, under local
        names). A bait the place does not list is dropped from the choice."""
        names = spot_baits(cfg.spot)
        for menu, var, table, none in ((bait_menu, bait_var, bait_names, "leave as it is"),
                                       (backup_menu, backup_var, backup_names, "none")):
            table.clear()
            table.update({**names, "": none})
            menu["menu"].delete(0, "end")
            for label in table.values():
                menu["menu"].add_command(label=label, command=tk._setit(var, label))
        if cfg.bait_backup not in names and cfg.bait_backup != "auto":
            cfg.bait_backup = ""
        bait_var.set(bait_names.get(cfg.bait, bait_names[""]))     # (saves, and shows the second choice)

    row4 = tk.Frame(settings)
    row4.pack(padx=10, fill="x")
    tk.Label(row4, text="Keep fish worth", font=ui).pack(side="left")
    number_box(row4, "keep_min_dinar", 5, 0, 100000).pack(side="left", padx=(4, 2))
    tk.Label(row4, text="Dinar or more (0 = keep all)      Buy at the port", font=ui).pack(side="left")
    number_box(row4, "buy_bait_pcs", 4, 0, 600, whole=True).pack(side="left", padx=(4, 2))
    tk.Label(row4, text="bait", font=ui).pack(side="left")

    # ---- stock up: one trip that buys about this much of EVERY bait the shop sells
    row4b = tk.Frame(settings)
    row4b.pack(padx=10, fill="x")
    tk.Label(row4b, text="Stock up: about", font=ui).pack(side="left")
    number_box(row4b, "stock_pcs", 5, 1, 5000, whole=True).pack(side="left", padx=(4, 2))
    tk.Label(row4b, text="of every bait at the shop", font=ui).pack(side="left")

    def stock_now(keys=None):
        runner.bot.stock_up(keys)
        runner.log(f"stock up asked for: about {int(cfg.stock_pcs)} pcs of each of {len(runner.bot.stock)} baits - "
                   "the bot goes when it is next waiting for a bite" + ("" if runner.running else " (press Start)"))

    ttk.Button(row4b, text="Buy now", command=stock_now).pack(side="left", padx=(8, 0))
    pump_s = cfg.pump_every_s if cfg.pump_every_s > 0 else 0.8
    switches = [   # label, read, write
        ("Lower all the way to the seabed (when depth is 0)", "lower_to_bottom", None),
        ("Let go of the reel in the amber zone (off: only in the red)", "release_on_amber", None),
        ("Answer TEKAN arrows and special-move cards (A / D / W / S)", "use_prompts", None),
        ("HENTAK! with E when the energy bar is full", "use_hentak", None),
        ("Pump with W while reeling", "pump_every_s", lambda on: pump_s if on else 0.0),
        ("Press S when the needle is in the red", "ease_with_s", None),
        ("Net the fish with F (SAUK)", "use_sauk", None),
        ("Free a snagged line (Kendurkan, then Sentap)", "free_snag", None),
        ("Price not readable: let a small fish go when the game suggests it", "release_small", None),
        ("Keep the PC awake while the bot runs (Windows does not count it as idle)", "keep_awake", None),
    ]
    for label, name, conv in switches:
        tick_box(more, label, name, conv).pack(fill="x")

    shown = None
    shown_top = [not cfg.background]

    def refresh():
        nonlocal shown
        if runner.quit or not runner.is_alive():
            root.destroy()
            return
        if shown_top[0] != (not cfg.background):       # the background tick box was flipped
            shown_top[0] = not cfg.background
            root.attributes("-topmost", shown_top[0])
        note = runner.io_note if runner.io.background and not runner.running else ""
        status.set(runner.status + (f"\n{note}" if note else ""))
        start_btn.configure(state="disabled" if runner.running else "normal")
        pause_btn.configure(state="normal" if runner.running else "disabled")
        destination.set(spot_var.get() + "   /   " + tech_var.get())
        trip, reading = runner.bot.trip, runner.reading
        screen = reading.state if reading else "-"
        stage = 0
        if trip and trip["goal"] == "spot":
            stage = 3
        elif trip:
            stage = 2 if screen in ("PORT", "SHOP") else 1
        if runner.running:
            title = stages[stage]
            if runner.status != runner.bot.note:
                title = "Waiting for game"
        else:
            title = "Stopped" if runner.status.startswith("Stopped") else "Paused"
        phase.set(title)
        for i, node in enumerate(nodes):
            route.itemconfigure(node, fill="#127968" if title == stages[i] else "white")
        for var, value in zip(values, (runner.bot.catches, runner.bot.trips, screen)):
            var.set(value)
        lines = runner.lines.copy()
        if lines and lines != shown:
            follow = logbox.yview()[1] >= 0.99
            shown = lines
            logbox.config(state="normal")
            logbox.delete("1.0", "end")
            logbox.insert("end", "\n".join(lines))
            if follow:
                logbox.see("end")
            logbox.config(state="disabled")
        root.after(100, refresh)

    runner.start()
    if stock is not None:                              # --stock[=key,key]: as if "Buy now" had been pressed
        stock_now(stock)
    if start:                                          # --start: no F8 needed, and put the game in front

        def go():
            found = None if cfg.background else winio.find_game_window(cfg.window_title)
            if found:
                winio.to_front(found[0])
            if not runner.running:
                runner.commands.put(True)

        root.after(800, go)
    root.protocol("WM_DELETE_WINDOW", lambda: setattr(runner, "quit", True))
    root.after(100, refresh)
    root.mainloop()
    runner.quit = True
    runner.act.release_all()


def run_check(cfg):
    """Grab the stage once and save check.png with the regions the bot reads."""
    from PIL import Image, ImageDraw

    io = make_io(cfg)
    io.allow_launch = True
    until = time.monotonic() + (30 if io.background else 0)    # the bot's Chrome may have to start first
    while True:
        problem = io.locate(time.monotonic(), need_front=False)
        if not problem or time.monotonic() > until:
            break
        time.sleep(0.25)
    if problem:
        print(problem)
        return 1
    box = io.box
    frame = io.grab()
    io.close()
    r = vision.analyze(frame)
    H, W = frame.shape[:2]
    img = Image.fromarray(frame)
    d = ImageDraw.Draw(img)
    half = int(W * 0.155)
    d.rectangle([W // 2 - half, H // 2 - half, W // 2 + half, H // 2 + half], outline=(255, 213, 74), width=2)
    d.rectangle([int(W * 0.93), int(H * 0.18), int(W * 0.99), int(H * 0.76)], outline=(255, 228, 122), width=2)
    d.rectangle([int(W * 0.45), int(H * 0.78), W - 1, H - 1], outline=(248, 232, 200), width=2)
    d.rectangle([int(W * 0.28), 0, int(W * 0.72), int(H * 0.55)], outline=(255, 75, 58), width=2)
    if r.marker_y is not None:
        d.line([int(W * 0.92), r.marker_y * H, W, r.marker_y * H], fill=(0, 255, 0), width=2)
    if r.keep_xy:
        x, y = r.keep_xy
        d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=(0, 255, 0), width=3)
    if r.dial:
        c, s = r.dial, r.dial.s
        d.ellipse([c.cx - 77 * s, c.cy - 77 * s, c.cx + 77 * s, c.cy + 77 * s], outline=(0, 255, 0), width=1)
    out = HERE / "check.png"
    img.save(out)
    print(f"stage box (left, top, width, height): {box}")
    print(f"sees: {r.state}  marker_y={r.marker_y}  zone={r.zone}  tension={r.tension}  keep={r.keep_xy}")
    for key, v in (r.ui or {}).items():
        if isinstance(v, tuple) and len(v) == 2 and key != "size":
            d.ellipse([v[0] - 9, v[1] - 9, v[0] + 9, v[1] + 9], outline=(255, 0, 255), width=3)
            d.text((v[0] + 12, v[1] - 8), key, fill=(255, 0, 255))
        print(f"   {key}: {v}")
    print(f"saved {out} - the picture should be exactly the game, edge to edge.")
    return 0


def main():
    cfg = load_config()
    args = sys.argv[1:]
    if "--background" in args:  # the two launchers: this run's mode, whatever the tick box said last time
        cfg.background = True
    elif "--normal" in args:
        cfg.background = False
    if "check" in args:
        return run_check(cfg)
    if "login" in args:        # the bot's Chrome as a plain window, in case Google will not sign in otherwise
        import bgchrome
        if not bgchrome.launch(cfg, PROFILE_PATH, debug=False):
            print("Chrome not found - set chrome_path in config.json.")
            return 1
        print("Sign in to the game in the window that opened, then close that window and start the bot.")
        return 0
    run_gui(cfg, dry="--dry-run" in args, start="--start" in args,
            stock=next(([k for k in a[8:].split(",") if k] for a in args if a == "--stock" or a.startswith("--stock=")), None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
