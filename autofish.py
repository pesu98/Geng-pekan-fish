"""Geng Pekan auto-fisher: reads the game off the screen, plays bottom fishing.

    python autofish.py            control window (F8 start/pause, F9 quit)
    python autofish.py --dry-run  same, but only watches - sends no keys or clicks
    python autofish.py check      one-off: save check.png showing what the bot sees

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


class KeyActions:
    """Real input: Space to hold/tap, A/D held to pull sideways, single presses of
    F (net) and W/S (swipe up/down), mouse click for the keep button."""

    SIDE_KEY = {-1: "A", 1: "D"}

    def __init__(self):
        self.held = False
        self.side_dir = 0
        self.origin = (0, 0)

    def hold(self, on):
        if on != self.held:
            winio.key_event("SPACE", on)
            self.held = on

    def tap(self):
        self.hold(False)
        winio.key_event("SPACE", True)
        time.sleep(0.05)
        winio.key_event("SPACE", False)

    def side(self, d):
        """Hold A (d=-1) or D (d=+1); 0 lets go."""
        if d != self.side_dir:
            if self.side_dir:
                winio.key_event(self.SIDE_KEY[self.side_dir], False)
            if d:
                winio.key_event(self.SIDE_KEY[d], True)
            self.side_dir = d

    def release_all(self):
        self.hold(False)
        self.side(0)

    def key(self, name):
        winio.key_event(name, True)
        time.sleep(0.04)
        winio.key_event(name, False)

    def click(self, x, y):
        winio.click(self.origin[0] + x, self.origin[1] + y)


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


class Runner(threading.Thread):
    def __init__(self, cfg, dry):
        super().__init__(daemon=True)
        self.cfg, self.dry = cfg, dry
        self.act = DryActions() if dry else KeyActions()
        self.lines = []
        self.bot = Bot(cfg, self.act, self.log)
        self.running = False
        self.quit = False
        self.status = "Paused. Press F8 with the game in front."
        self.reading = None
        self.fps = 0.0

    def log(self, msg):
        self.lines.append(f"{time.strftime('%H:%M:%S')}  {msg}")
        del self.lines[:-200]

    def toggle(self):
        self.running = not self.running
        self.act.release_all()
        if self.running:
            self.bot.reset(time.monotonic())
            self.log("started" + (" (dry run - no input sent)" if self.dry else ""))
        else:
            self.status = "Paused. Press F8 to resume."
            self.log("paused")

    def run(self):
        f8 = f9 = False
        hint = None
        hwnd = box = None
        located_at = -10.0
        try:
            while not self.quit:
                d8, d9 = winio.key_pressed("F8"), winio.key_pressed("F9")
                if d8 and not f8:
                    self.toggle()
                if d9 and not f9:
                    self.quit = True
                f8, f9 = d8, d9
                if not self.running:
                    time.sleep(0.05)
                    continue
                t0 = time.monotonic()
                if t0 - located_at > 1.0:              # window lookup is cached for a second
                    hwnd, box = locate(self.cfg)
                    located_at = t0
                if box is None:
                    self.act.release_all()
                    self.status = f'Game tab not found (looking for "{self.cfg.window_title}" in Chrome).'
                    time.sleep(0.3)
                    continue
                if not self.dry and not winio.is_foreground(hwnd):
                    self.act.release_all()
                    self.status = "Waiting: click the game window (bot only acts when it is in front)."
                    time.sleep(0.15)
                    continue
                self.act.origin = box[:2]
                r = vision.analyze(winio.grab(box), hint, travel=self.bot.trip is not None)
                hint = r.dial
                self.reading = r
                try:
                    self.bot.tick(r, t0)
                    self.status = self.bot.note
                except Stop as e:
                    self.running = False
                    self.act.release_all()
                    self.status = f"Stopped: {e}"
                    self.log(self.status)
                    winio.beep()
                dt = time.monotonic() - t0
                self.fps = 0.9 * self.fps + 0.1 / max(dt, 1e-3) if self.fps else 1 / max(dt, 1e-3)
                time.sleep(max(0.0, self.cfg.tick_ms / 1000 - dt))
        finally:
            self.act.release_all()


def run_gui(cfg, dry):
    import tkinter as tk

    runner = Runner(cfg, dry)
    root = tk.Tk()
    root.title("Auto-fisher" + (" (dry run)" if dry else ""))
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
    btn = tk.Button(row, text="Start (F8)", width=14, command=runner.toggle)
    btn.pack(side="left")

    def toggle_more():
        if more.winfo_ismapped():
            more.pack_forget()
            more_btn.config(text="More settings \u25be")
        else:
            more.pack(padx=10, fill="x", before=row)
            more_btn.config(text="Fewer settings \u25b4")

    more_btn = tk.Button(row, text="More settings \u25be", width=16, command=toggle_more)
    more_btn.pack(side="left", padx=8)
    tk.Button(row, text="Quit (F9)", width=10, command=lambda: setattr(runner, "quit", True)).pack(side="right")
    shown = [0]

    def refresh():
        if runner.quit or not runner.is_alive():
            root.destroy()
            return
        status.set(runner.status)
        btn.config(text="Pause (F8)" if runner.running else "Start (F8)")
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
    root.protocol("WM_DELETE_WINDOW", lambda: setattr(runner, "quit", True))
    root.after(100, refresh)
    root.mainloop()
    runner.quit = True
    runner.act.release_all()


def run_check(cfg):
    """Grab the stage once and save check.png with the regions the bot reads."""
    from PIL import Image, ImageDraw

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
    if "check" in args:
        return run_check(cfg)
    run_gui(cfg, dry="--dry-run" in args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
