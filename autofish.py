"""Geng Pekan auto-fisher: reads the game off the screen, plays bottom fishing.

    python autofish.py               normal mode: control window (F8 start/pause, F9 quit)
    python autofish.py --background  background mode: the bot's own Chrome window, your
                                     keyboard and mouse stay free (see cdpio.py)
    python autofish.py --dry-run     only watches - sends no keys or clicks (either mode)
    python autofish.py check         one-off: save check.png showing what the bot sees

Have the game open in Chrome on the fishing screen with "Pancing Dasar" ready,
then press F8 while the game has focus. The bot only acts while the game's
browser window is the active window. When the basket is full it sails to the
port, sells, fills the tank, sails back and carries on (see bot.py, _trip).
"""
import json
import sys
import threading
import time
from dataclasses import asdict, fields
from pathlib import Path

import vision
import winio
from bot import Bot, Config, Stop

HERE = Path(__file__).parent
CONFIG_PATH = HERE / "config.json"
STOPS_DIR = HERE / "stops"                # pictures of screens the bot could not read (newest 40 kept)
STATE_PATH = HERE / "state.json"          # what must outlive a restart: baits used since the last purchase
LOG_PATH = HERE / "autofish.log"          # everything the log box shows, with the date (for a look afterwards)
CONTROL_PATH = HERE / "control.txt"       # write "start" or "pause" into it: same as pressing the button


def load_config():
    cfg = Config()
    if CONFIG_PATH.exists():
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Config)}
        for k, v in data.items():
            if k in known:
                setattr(cfg, k, v)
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


class Screen:
    """Normal mode: the game as it shows on the screen, the real keyboard and mouse."""

    background = False

    def __init__(self, cfg, dry, log):
        self.cfg, self.dry = cfg, dry
        self.hwnd = self.box = None
        self.located_at = -10.0

    def frame(self, now):
        """-> (stage picture, None), or (None, why not)."""
        if now - self.located_at > 1.0:                # window lookup is cached for a second
            self.hwnd, self.box = locate(self.cfg)
            self.located_at = now
        if self.box is None:
            return None, f'Game tab not found (looking for "{self.cfg.window_title}" in Chrome).'
        if not self.dry and not winio.is_foreground(self.hwnd):
            return None, "Waiting: click the game window (bot only acts when it is in front)."
        return winio.grab(self.box), None

    def key_event(self, name, down):
        winio.key_event(name, down)

    def click(self, x, y):
        winio.click(self.box[0] + x, self.box[1] + y)

    def scroll(self, x, y, notches):
        winio.scroll(self.box[0] + x, self.box[1] + y, notches)

    def idle(self):
        pass

    def close(self):
        pass


class Background:
    """Background mode: the bot's own Chrome window, driven directly (cdpio.py). The window
    may sit behind others; nothing is sent through the real keyboard or mouse."""

    background = True

    def __init__(self, cfg, dry, log):
        import cdpio
        self.cdpio, self.log = cdpio, log
        self.game = cdpio.Game(log=log)
        self.origin = (0, 0)
        self.retry_at = 0.0
        self.opened = False            # the window was reached since Start: do not reopen it by itself
        self.why = "Connecting to the bot's Chrome window..."

    def open_window(self):
        """Show the bot's Chrome window: start it, or bring it in front when it is already running."""
        pid = self.cdpio.running_pid(self.game.profile)
        if pid is None:
            self.cdpio.launch(self.game.profile)
            return "opened"
        if pid and winio.show_windows(pid):
            return "already open - brought to the front"
        return "already open - look for the Chrome window named 'Geng Pekan' in the taskbar"

    def frame(self, now):
        try:
            if self.game.ws is None:
                if now < self.retry_at:
                    return None, self.why
                self.game.connect(start=not self.opened)
                self.opened = True
                pid = self.game.browser_pid()
                if pid:
                    winio.mark_windows(pid)
                self.log("connected to the bot's Chrome window")
            f = self.game.grab()
        except (self.cdpio.Lost, OSError) as e:
            self._lost(now, e)
            return None, self.why
        l, t, w, h = winio.stage_in_viewport((0, 0, f.shape[1], f.shape[0]))
        self.origin = (l, t)
        return f[t:t + h, l:l + w], None

    def _lost(self, now, e):
        if self.game.ws is not None:
            self.log(f"lost the bot's Chrome window: {e}")
        self.game.ws = None
        self.game.casting = False
        self.retry_at = now + 3.0
        self.why = f"Bot's Chrome window: {e}. Press 'Open game window', or Pause and Start."

    def key_event(self, name, down):
        try:
            self.game.key_event(name, down)
        except (self.cdpio.Lost, OSError, TypeError, AttributeError):
            pass                                         # nothing to press in: the tab is gone

    def click(self, x, y):
        try:
            self.game.click(self.origin[0] + x, self.origin[1] + y)
        except (self.cdpio.Lost, OSError, TypeError, AttributeError):
            pass

    def scroll(self, x, y, notches):
        try:
            self.game.scroll(self.origin[0] + x, self.origin[1] + y, notches)
        except (self.cdpio.Lost, OSError, TypeError, AttributeError):
            pass

    def idle(self):
        """Paused: let go of the keys and hand the tab back (stops the picture stream)."""
        self.opened = False
        try:
            self.game.release()
        except (self.cdpio.Lost, OSError, AttributeError):
            pass

    def close(self):
        self.idle()
        try:
            self.game.close()
        except (self.cdpio.Lost, OSError):
            pass


class KeyActions:
    """Real input: Space to hold/tap, A/D held to pull sideways, single presses of
    F (net) and W/S (swipe up/down), mouse click for the game's buttons. `io` is where
    it goes: the real keyboard and mouse (Screen) or one Chrome tab (Background)."""

    SIDE_KEY = {-1: "A", 1: "D"}

    def __init__(self, io):
        self.io = io
        self.held = False
        self.side_dir = 0

    def hold(self, on):
        if on != self.held:
            self.io.key_event("SPACE", on)
            self.held = on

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

    def release_all(self):
        self.hold(False)
        self.side(0)

    def key(self, name):
        self.io.key_event(name, True)
        time.sleep(0.04)
        self.io.key_event(name, False)

    def click(self, x, y):
        self.io.click(x, y)

    def scroll(self, x, y, notches):
        self.io.scroll(x, y, notches)


class DryActions(KeyActions):
    """Same bookkeeping, no input sent."""

    def hold(self, on):
        self.held = on

    def tap(self):
        self.held = False

    def side(self, d):
        self.side_dir = d

    def key(self, name):
        pass

    def click(self, x, y):
        pass

    def scroll(self, x, y, notches):
        pass


class Runner(threading.Thread):
    def __init__(self, cfg, dry, background=False):
        super().__init__(daemon=True)
        self.cfg, self.dry = cfg, dry
        self.lines = []
        self.game = (Background if background else Screen)(cfg, dry, self.log)
        self.act = DryActions(self.game) if dry else KeyActions(self.game)
        self.bot = Bot(cfg, self.act, self.log)
        self.control_at = 0.0
        self.bait_saved = 0
        if not dry:
            try:
                self.bait_saved = self.bot.bait_used = max(0, int(json.loads(STATE_PATH.read_text())["bait_used"]))
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.unknown_shot = 0          # pictures kept of the screen it cannot read right now
        self.running = False
        self.quit = False
        self.status = ("Paused. Press Start - the game runs in the bot's own Chrome window." if background
                       else "Paused. Press F8 with the game in front.")
        self.reading = None
        self.fps = 0.0

    def keep_picture(self, frame, tag):
        """Save what the bot was looking at (stops/<tag>_<time>.png), for finding out afterwards why."""
        if self.dry:
            return
        try:
            from PIL import Image
            STOPS_DIR.mkdir(exist_ok=True)
            Image.fromarray(frame).save(STOPS_DIR / f"{tag}_{time.strftime('%m%d_%H%M%S')}.png")
            for old in sorted(STOPS_DIR.glob("*.png"), key=lambda p: p.stat().st_mtime)[:-40]:
                old.unlink()
        except OSError:
            pass

    def log(self, msg):
        self.lines.append(f"{time.strftime('%H:%M:%S')}  {msg}")
        del self.lines[:-200]
        if not self.dry:
            try:
                with open(LOG_PATH, "a", encoding="utf-8") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
            except OSError:
                pass

    def _control(self):
        """A word left in control.txt by something else on this PC: "start" / "pause"."""
        try:
            word = CONTROL_PATH.read_text(encoding="utf-8").strip().lower()
            CONTROL_PATH.unlink()
        except (OSError, UnicodeDecodeError):
            return
        if (word == "start" and not self.running) or (word == "pause" and self.running):
            self.log(f"control.txt: {word}")
            self.toggle()

    def toggle(self):
        self.running = not self.running
        self.act.release_all()
        if self.running:
            self.bot.reset(time.monotonic())
            self.log("started" + (" (dry run - no input sent)" if self.dry else ""))
        else:
            self.status = "Paused. Press Start to resume." if self.game.background else "Paused. Press F8 to resume."
            self.log("paused")

    def run(self):
        f8 = f9 = False
        hint = None
        was_running = False
        try:
            while not self.quit:
                if not self.game.background:           # in background mode you are typing elsewhere: no hotkeys
                    d8, d9 = winio.key_pressed("F8"), winio.key_pressed("F9")
                    if d8 and not f8:
                        self.toggle()
                    if d9 and not f9:
                        self.quit = True
                    f8, f9 = d8, d9
                if time.monotonic() >= self.control_at:
                    self.control_at = time.monotonic() + 1.0
                    self._control()
                if not self.running:
                    if was_running:
                        self.game.idle()
                        was_running = False
                    time.sleep(0.05)
                    continue
                was_running = True
                t0 = time.monotonic()
                frame, why = self.game.frame(t0)
                if frame is None:
                    self.act.release_all()
                    self.status = why
                    time.sleep(0.15)
                    continue
                r = vision.analyze(frame, hint, travel=self.bot.trip is not None)
                hint = r.dial
                self.reading = r
                try:
                    self.bot.tick(r, t0)
                    self.status = self.bot.note
                    if self.bot.bait_used != self.bait_saved and not self.dry:
                        self.bait_saved = self.bot.bait_used
                        try:
                            STATE_PATH.write_text(json.dumps({"bait_used": self.bait_saved}))
                        except OSError:
                            pass
                    since = self.bot.unknown_since     # unreadable for a while: keep a picture of it
                    if since is None:
                        self.unknown_shot = 0
                    elif t0 - since >= (3.0, 12.0, 25.0, 1e9)[self.unknown_shot]:
                        self.unknown_shot += 1
                        self.keep_picture(frame, "unknown")
                except Stop as e:
                    self.running = False
                    self.act.release_all()
                    self.status = f"Stopped: {e}"
                    self.log(self.status)
                    self.keep_picture(frame, "stop")
                    winio.beep()
                dt = time.monotonic() - t0
                self.fps = 0.9 * self.fps + 0.1 / max(dt, 1e-3) if self.fps else 1 / max(dt, 1e-3)
                time.sleep(max(0.0, self.cfg.tick_ms / 1000 - dt))
        finally:
            self.act.release_all()
            self.game.close()


def run_gui(cfg, dry, background=False, autostart=False):
    import tkinter as tk

    runner = Runner(cfg, dry, background)
    keys = ("", "") if background else (" (F8)", " (F9)")
    root = tk.Tk()
    root.title("Auto-fisher" + (" - background mode" if background else "") + (" (dry run)" if dry else ""))
    root.attributes("-topmost", True)
    root.geometry("+8+120")
    root.resizable(False, False)
    status = tk.StringVar()
    counts = tk.StringVar()
    tk.Label(root, textvariable=status, width=52, anchor="w", justify="left",
             font=("Segoe UI", 10, "bold"), wraplength=400).pack(padx=10, pady=(10, 2), anchor="w")
    tk.Label(root, textvariable=counts, anchor="w", font=("Consolas", 9)).pack(padx=10, anchor="w")
    logbox = tk.Text(root, width=58, height=6, font=("Consolas", 9), state="disabled")
    logbox.pack(padx=10, pady=6)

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
                save_config(cfg)
            depth_hint()

        var.trace_add("write", changed)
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

    row1 = tk.Frame(root)
    row1.pack(padx=10, fill="x")
    tk.Label(row1, text="Stop bait at", font=ui).pack(side="left")
    number_box(row1, "target_depth_m", 5, 0, 1000).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="m      Seabed", font=ui).pack(side="left")
    number_box(row1, "seabed_m", 5, 1, 1000).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="m      Stop after", font=ui).pack(side="left")
    number_box(row1, "max_catches", 4, 0, 9999, whole=True).pack(side="left", padx=(4, 2))
    tk.Label(row1, text="fish", font=ui).pack(side="left")
    tk.Label(root, textvariable=hint, anchor="w", font=("Segoe UI", 8), fg="#555555").pack(padx=10, anchor="w")
    depth_hint()

    # ---- basket full: port run
    def tick_box(parent, label, name, conv=None):
        var = tk.BooleanVar(value=bool(getattr(cfg, name)))

        def flip():
            setattr(cfg, name, conv(var.get()) if conv else var.get())
            save_config(cfg)

        return tk.Checkbutton(parent, text=label, variable=var, command=flip, font=ui, anchor="w")

    row2 = tk.Frame(root)
    row2.pack(padx=10, fill="x")
    tick_box(row2, "Basket full: sell at the port, sail back, fish on", "sell_when_full").pack(side="left")
    tick_box(row2, "fill the tank there", "refuel").pack(side="left", padx=(6, 0))
    row3 = tk.Frame(root)
    row3.pack(padx=10, fill="x")
    tk.Label(row3, text="      Bait when fishing starts again:", font=ui).pack(side="left")
    bait_names = {"kepala": "Kepala Ayam", "kembung": "Kembung Hidup", "": "leave as it is"}
    bait_var = tk.StringVar(value=bait_names.get(cfg.bait, bait_names[""]))

    def bait_changed(*_):
        cfg.bait = next(k for k, v in bait_names.items() if v == bait_var.get())
        save_config(cfg)

    bait_var.trace_add("write", bait_changed)
    bait_menu = tk.OptionMenu(row3, bait_var, *bait_names.values())
    bait_menu.config(font=ui, width=14, pady=0)
    bait_menu.pack(side="left", padx=(4, 0))
    tick_box(row3, "buy it at the port (what was used)", "buy_bait").pack(side="left", padx=(8, 0))

    more = tk.Frame(root)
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
    ]
    for label, name, conv in switches:
        tick_box(more, label, name, conv).pack(fill="x")

    row = tk.Frame(root)
    row.pack(padx=10, pady=(4, 10), fill="x")
    btn = tk.Button(row, text="Start" + keys[0], width=14, command=runner.toggle)
    btn.pack(side="left")
    if background:
        def open_window():
            def work():
                try:
                    runner.log("bot's Chrome window: " + runner.game.open_window())
                except Exception as e:                   # no Chrome, no profile folder ...
                    runner.log(f"could not open the bot's Chrome window: {e}")

            threading.Thread(target=work, daemon=True).start()

        tk.Button(row, text="Open game window", width=16, command=open_window).pack(side="left", padx=(8, 0))

    def toggle_more():
        if more.winfo_ismapped():
            more.pack_forget()
            more_btn.config(text="More settings \u25be")
        else:
            more.pack(padx=10, fill="x", before=row)
            more_btn.config(text="Fewer settings \u25b4")

    more_btn = tk.Button(row, text="More settings \u25be", width=16, command=toggle_more)
    more_btn.pack(side="left", padx=8)
    tk.Button(row, text="Quit" + keys[1], width=10, command=lambda: setattr(runner, "quit", True)).pack(side="right")
    shown = [0]

    def refresh():
        if runner.quit or not runner.is_alive():
            root.destroy()
            return
        status.set(runner.status)
        btn.config(text=("Pause" if runner.running else "Start") + keys[0])
        r = runner.reading
        seen = r.state if r else "-"
        counts.set(f"sees: {seen:7s} catches: {runner.bot.catches}  port runs: {runner.bot.trips}  "
                   f"{runner.fps:4.0f} fps  key: {'HELD' if runner.act.held else 'up'}"
                   f"{' +' + runner.act.SIDE_KEY[runner.act.side_dir] if runner.act.side_dir else ''}")
        if len(runner.lines) != shown[0] or (runner.lines and shown[0] == 200):
            shown[0] = len(runner.lines)
            logbox.config(state="normal")
            logbox.delete("1.0", "end")
            logbox.insert("end", "\n".join(runner.lines[-6:]))
            logbox.config(state="disabled")
        root.after(100, refresh)

    runner.start()
    if autostart:                                        # --start: as if Start was pressed right away
        root.after(800, lambda: runner.running or runner.toggle())
    root.protocol("WM_DELETE_WINDOW", lambda: setattr(runner, "quit", True))
    root.after(100, refresh)
    root.mainloop()
    runner.quit = True
    runner.join(timeout=3.0)                             # lets it hand the tab back (background mode)
    runner.act.release_all()


def run_check(cfg, background=False):
    """Grab the stage once and save check.png with the regions the bot reads."""
    from PIL import Image, ImageDraw

    if background:
        game = Background(cfg, True, print)
        frame, why = game.frame(time.monotonic())
        game.close()
        if frame is None:
            print(why)
            return 1
        box = (0, 0, frame.shape[1], frame.shape[0])
    else:
        hwnd, box = locate(cfg)
        if box is None:
            print(f'Game tab not found: no visible Chrome window titled "...{cfg.window_title}...".')
            return 1
        frame = winio.grab(box)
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
    background = "--background" in args
    if "check" in args:
        return run_check(cfg, background)
    run_gui(cfg, dry="--dry-run" in args, background=background, autostart="--start" in args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
