"""Offline check of vision.py against saved game frames.

    python selftest.py                 # run the bundled samples
    python selftest.py shot.png l t w h   # analyse any screenshot; l t w h = stage box in it
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

import vision

HERE = Path(__file__).parent
# sample name -> (stage box inside the image, expected state, extra check)
BOX_785 = (0, 168, 800, 450)      # 800x785 captures
BOX_600 = (0, 75, 800, 450)       # 800x600 capture
CASES = [
    ("idle_top", BOX_785, "LINE", None),
    ("waiting_800x600", BOX_600, "LINE", None),
    ("sentap", BOX_785, "SENTAP", None),
    ("fight_red", BOX_785, "FIGHT", ("danger", 0.90, 1.00)),
    ("fight_green_a", BOX_785, "FIGHT", ("sweet", 0.45, 0.62)),
    ("fight_green_b", BOX_785, "FIGHT", ("sweet", 0.40, 0.58)),
    ("fight_sauk", BOX_785, "FIGHT", (None, 0.15, 0.35)),
    ("trophy_measure", BOX_785, "KEEP", None),
    ("trophy_card", BOX_785, "KEEP", None),
]
HENTAK = [("hentak_ready", True), ("card_ready", False), ("tekan_left", False), ("fight_green_a", False)]
PROMPTS = [                       # frames recorded from live fights: name, TEKAN side, card (symbol, ring full?)
    ("tekan_left", -1, None),
    ("tekan_right", 1, None),
    ("tekan_left_ok", -1, None),              # green: already pulling the right way
    ("card_done", 0, ("atas", True)),         # "Padu!" result: ring full again
    ("card_ready", 0, ("atas", True)),
    ("card_go", 0, ("atas", False)),
    ("fight_green_a", 1, None),
    ("fight_red", 0, None),
]


def load(path, box):
    img = np.asarray(Image.open(path).convert("RGB"))
    l, t, w, h = box
    return img[t:t + h, l:l + w]


def describe(r):
    bits = [r.state]
    if r.dial:
        bits.append(f"dial s={r.dial.s:.3f} pivot=({r.dial.cx:.0f},{r.dial.cy:.0f}) score={r.dial.score:.2f}")
        bits.append(f"zone={r.zone} tension={r.tension:.2f} sauk={r.sauk}")
    if r.marker_y is not None:
        bits.append(f"marker_y={r.marker_y:.3f}")
    if r.keep_xy:
        bits.append(f"keep_button=({r.keep_xy[0]:.0f},{r.keep_xy[1]:.0f})")
    if r.tekan:
        bits.append("TEKAN " + ("left" if r.tekan < 0 else "right"))
    if r.hentak:
        bits.append("HENTAK")
    if r.card:
        c = r.card
        bits.append(f"card={c.signal} {'warning' if c.ready else 'go'} ring={c.left:.2f} score={c.score:.2f}")
    return "  ".join(bits)


class FakeActions:
    def __init__(self):
        self.held, self.side_dir, self.events, self.clicks = False, 0, [], []

    def hold(self, on):
        if on != self.held:
            self.held = on
            self.events.append("hold" if on else "release")

    def tap(self):
        self.hold(False)
        self.events.append("tap")

    def side(self, d):
        if d != self.side_dir:
            self.side_dir = d
            self.events.append(("side:0", "side:D", "side:A")[d])

    def key(self, name):
        self.events.append("key:" + name)

    def click(self, x, y):
        self.events.append("click")
        self.clicks.append((x, y))

    def scroll(self, x, y, notches):
        self.events.append("scroll")
        self.scrolls = getattr(self, "scrolls", []) + [notches]


def bot_script():
    """Feed the bot a scripted catch and compare the inputs it would send."""
    from bot import Bot, Config
    from vision import Reading

    act = FakeActions()
    bot = Bot(Config(pump_every_s=0), act, log=lambda m: None)
    t = [0.0]

    def feed(reading_fn, seconds):
        end = t[0] + seconds
        while t[0] < end:
            bot.tick(reading_fn(t[0]), t[0])
            t[0] += 0.03

    bot.reset(0.0)
    feed(lambda now: Reading("LINE", marker_y=min(0.60, 0.244 + 0.2 * max(0, now - 0.4))), 4.0)  # drop, then stop
    feed(lambda now: Reading("LINE", marker_y=0.60), 2.0)                                       # waiting
    feed(lambda now: Reading("SENTAP", marker_y=0.60), 0.2)
    feed(lambda now: Reading("FIGHT", zone="sweet", tension=0.30), 0.3)
    feed(lambda now: Reading("FIGHT", zone="warn", tension=0.66), 0.3)
    feed(lambda now: Reading("FIGHT", zone="sweet", tension=0.58), 0.3)      # still above resume level
    feed(lambda now: Reading("FIGHT", zone="sweet", tension=0.45), 0.3)
    feed(lambda now: Reading("FIGHT", zone="danger", tension=0.95), 0.2)
    feed(lambda now: Reading("FIGHT", zone="slack", tension=0.05, sauk=True), 0.2)
    feed(lambda now: Reading("UNKNOWN"), 2.0)                                # landing cut-scene
    feed(lambda now: Reading("KEEP", keep_xy=(690, 412)), 1.2)
    feed(lambda now: Reading("LINE", marker_y=0.244), 1.0)                   # back to the top: drop again
    want = ["hold", "release", "tap", "hold", "release", "hold", "release", "key:S", "hold", "key:F",
            "release", "click", "hold"]
    ok = act.events == want and bot.catches == 1
    print(f"{'ok  ' if ok else 'FAIL'} bot script          inputs: {' '.join(act.events)}  catches={bot.catches}")
    if not ok:
        print(f"     wanted:                  {' '.join(want)}")
    return not ok


def prompt_cases():
    """TEKAN arrow and move card on recorded frames, then every card symbol drawn synthetically."""
    bad = 0
    for name, side, card in PROMPTS:
        frame = np.asarray(Image.open(HERE / "samples" / f"{name}.jpg").convert("RGB"))
        if name.startswith("fight"):
            frame = load(HERE / "samples" / f"{name}.jpg", BOX_785)
        r = vision.Reading("FIGHT", tekan=vision.find_tekan(frame), card=vision.find_card(frame))
        if name.startswith("card"):                  # full-size frames: the whole pipeline must agree
            full = vision.analyze(frame)
            r = full if full.state == "FIGHT" else vision.Reading("UNKNOWN")
        got = (r.card.signal, r.card.ready) if r.card else None
        ok = r.tekan == side and got == card
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} prompts          got: {describe(r)}")
    for name, want in HENTAK:
        frame = np.asarray(Image.open(HERE / "samples" / f"{name}.jpg").convert("RGB"))
        if name.startswith("fight"):
            frame = load(HERE / "samples" / f"{name}.jpg", BOX_785)
        got = vision.find_hentak(frame)
        bad += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} {name:18s} hentak button    got: {got}")
    drawn = 0
    W, H = 1620, 911
    for sig, (solid, _, _) in vision._glyphs().items():
        for ring in (1.0, 0.4):
            frame = np.full((H, W, 3), (12, 30, 46), dtype=np.uint8)
            cx, cy, k = 0.43 * W, 0.895 * H, 0.886                 # symbol box centre, px per unit
            ys, xs = np.nonzero(solid)
            for dy in (0, 1):
                for dx in (0, 1):
                    frame[(cy + (ys - 32) * k).astype(int) + dy, (cx + (xs - 32) * k).astype(int) + dx] = (252, 212, 80)
            for deg in np.arange(0, 360 * ring, 0.5):
                a = np.deg2rad(deg)
                for rr in (-1, 0, 1):
                    frame[int(cy - np.cos(a) * (vision.RING_R * k + rr)), int(cx + np.sin(a) * (vision.RING_R * k + rr))] = vision.RING_TEAL
            c = vision.find_card(frame)
            ok = c is not None and c.signal == sig and c.ready == (ring == 1.0) and abs(c.left - ring) < 0.08
            drawn += not ok
            if not ok:
                print(f"FAIL drawn card {sig} ring={ring}: {c}")
    print(f"{'ok  ' if not drawn else 'FAIL'} drawn cards        all 8 symbols, warning + running")
    return bad + drawn


def basket_script():
    """After the one click on "Simpan dalam peti" an unknown card shows - no second click, stop."""
    from bot import Bot, Config, Stop
    from vision import Reading

    def run(after_click):
        act = FakeActions()
        bot = Bot(Config(pump_every_s=0), act, log=lambda m: None)
        bot.reset(0.0)
        t, why = 0.0, None
        try:
            while t < 16.0:
                if t < 0.5:
                    r = Reading("FIGHT", zone="sweet", tension=0.3)
                elif t < 2.0:
                    r = Reading("UNKNOWN")
                elif "click" not in act.events:
                    r = Reading("KEEP", keep_xy=(1397, 834), keep_sig=(200,) * 144)
                else:
                    r = after_click
                bot.tick(r, t)
                t += 0.03
        except Stop as e:
            why = str(e)
        return act.events.count("click"), why, bot.catches

    cases = [
        ("card with a look-alike button", Reading("KEEP", keep_xy=(1180, 800), keep_sig=(120,) * 144)),
        ("card, button in the same place", Reading("KEEP", keep_xy=(1397, 834), keep_sig=(150,) * 144)),
        ("card with no such button", Reading("UNKNOWN")),
    ]
    bad = 0
    for name, after in cases:
        clicks, why, catches = run(after)
        ok = clicks == 1 and why is not None and why.startswith("the catch was not stored") and catches == 0
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} unknown card        {name}: clicks={clicks} stop={why and why[:34]!r}")
    clicks, why, catches = run(Reading("KEEP", keep_xy=(1397, 834), keep_sig=(200,) * 144))   # click never lands
    ok = clicks == 3 and why is not None and why.startswith("catch screen will not close")
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} basket full         same screen stays: clicks={clicks} stop={why and why[:34]!r}")
    act = FakeActions()                                    # started with a card already open: hands off
    bot = Bot(Config(), act, log=lambda m: None)
    bot.reset(0.0)
    try:
        bot.tick(Reading("KEEP", keep_xy=(1397, 834)), 0.0)
        ok = False
    except Stop:
        ok = "click" not in act.events
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} basket full         card open at start: no click, stop")
    return bad


TRIP_FRAMES = [   # sample, state, checks on the click points (key, x, y as stage fractions) and flags
    ("trip_full", "FULL", [("port", 0.926, 0.710)], {}),
    ("trip_dialog", "DIALOG", [("sail", 0.421, 0.883)], {}),
    ("trip_tow", "DIALOG", [("close", 0.487, 0.881)], {"tow": True}),                         # "Minyak habis"
    ("trip_sea_leaving", "SEA", [("go", 0.934, 0.952)], {"label": "pancing", "sailing": True}),
    ("trip_sea_sailing", "SEA", [], {"label": None, "sailing": True, "go": None}),
    ("trip_sea_port", "SEA", [("go", 0.926, 0.952), ("map", 0.925, 0.180)], {"label": "masuk", "sailing": False}),
    ("trip_sea_port_b", "SEA", [("go", 0.926, 0.952)], {"label": "masuk", "sailing": False}),   # button mid-pulse
    ("trip_port_sell", "PORT", [("sell", 0.640, 0.808), ("leave", 0.693, 0.193), ("minyak_tab", 0.341, 0.269)],
     {"tab": "jual"}),
    ("trip_port_empty", "PORT", [("leave", 0.693, 0.380), ("minyak_tab", 0.341, 0.456)], {"tab": "jual", "sell": None}),
    ("trip_port_fuel", "PORT", [("fill", 0.623, 0.715), ("leave", 0.693, 0.289), ("jual_tab", 0.297, 0.348)],
     {"tab": "minyak", "sell": None}),
    ("trip_map", "BIGMAP", [("close", 0.731, 0.039), ("port", 0.384, 0.963)], {}),
    ("trip_sea_spot", "SEA", [("go", 0.934, 0.952)], {"label": "pancing", "sailing": False}),
    ("trip_setup", "SETUP", [("start", 0.391, 0.911), ("tile", 0.359, 0.225)], {"tile_on": True, "bait_on": "kepala"}),
    ("trip_line", "LINE", [], {}),
    # daylight: the sea is as teal as the buttons
    ("trip_sea_day_sailing", "SEA", [], {"label": "pancing", "sailing": True}),               # passing another spot
    ("trip_sea_day_jetty", "SEA", [("go", 0.934, 0.894)], {"label": "pancing", "sailing": False}),
    ("trip_port_bait", "PORT", [("leave", 0.693, 0.084), ("umpan_tab", 0.391, 0.163)], {"tab": "umpan"}),
    ("title", "UNKNOWN", [], {}),          # the game's title screen: the gold logo is not a strike ring
    # the setup panel as redesigned by the game on 2026-12-04
    ("trip_setup2", "SETUP", [("start", 0.671, 0.700), ("tile", 0.291, 0.383), ("scroll", 0.360, 0.587)],
     {"tile_on": True, "bait_on": None}),                                      # Sotong Potong is the chosen bait
    ("trip_setup2_jig", "SETUP", [("start", 0.671, 0.700), ("tile", 0.291, 0.383)], {"tile_on": False}),
    ("trip_setup2_scrolled", "SETUP", [("start", 0.671, 0.700)], {"tile_on": True, "bait_on": None}),
]


def trip_cases():
    """The port-run screens, read from frames saved on the live game."""
    bad = 0
    for name, want, points, flags in TRIP_FRAMES:
        frame = np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB"))
        H, W = frame.shape[:2]
        got = []
        for travel in (False, True):
            r = vision.analyze(frame, travel=travel)
            ui = r.ui or {}
            ok = r.state == want
            for key, fx, fy in points:
                xy = ui.get(key)
                ok = ok and xy is not None and abs(xy[0] / W - fx) < 0.006 and abs(xy[1] / H - fy) < 0.006
            for key, val in flags.items():
                ok = ok and ui.get(key) == val
            got.append(ok)
        if name.startswith("trip_setup2"):                 # which of the two baits are in view
            b = (vision.analyze(frame).ui or {}).get("bait", {})
            got.append(set(b) == {"trip_setup2": {"kembung"}, "trip_setup2_jig": set(), "trip_setup2_scrolled": {"kepala"}}[name])
        if name == "trip_port_bait":                       # the "Beli" buttons of the two baits
            b = (vision.analyze(frame, travel=True).ui or {}).get("buy", {})
            got.append(set(b) == {"kembung", "kepala"} and abs(b["kepala"][0] / W - 0.467) < 0.006
                       and abs(b["kepala"][1] / H - 0.753) < 0.006 and abs(b["kembung"][0] / W - 0.323) < 0.006
                       and abs(b["kembung"][1] / H - 0.453) < 0.006)
        if name == "trip_setup":
            b = (vision.analyze(frame).ui or {}).get("bait", {})
            got.append(set(b) == {"kembung", "kepala"} and abs(b["kembung"][0] / W - 0.356) < 0.006
                       and abs(b["kepala"][1] / H - 0.857) < 0.006)
        bad += not all(got)
        print(f"{'ok  ' if all(got) else 'FAIL'} {name:18s} want={want:7s} got: {r.state} "
              f"{ {k: v for k, v in (r.ui or {}).items() if not isinstance(v, (tuple, dict))} }")
    # catch card of a small fish: "Lepaskan" is the lit button, "Simpan dalam peti" a dark one
    frame = np.asarray(Image.open(HERE / "samples" / "keep_release_card.png").convert("RGB"))
    H, W = frame.shape[:2]
    for travel in (False, True):
        r = vision.analyze(frame, travel=travel)
        ok = r.state == "KEEP" and abs(r.keep_xy[0] / W - 0.915) < 0.01 and abs(r.keep_xy[1] / H - 0.947) < 0.01
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} keep_release_card  want=KEEP    got: {r.state} {r.keep_xy}")
    # catch card whose cream button is shaded towards gold on the right (seen on a Gred A fish)
    frame = np.asarray(Image.open(HERE / "samples" / "keep_card_shaded.png").convert("RGB"))
    H, W = frame.shape[:2]
    for travel in (False, True):
        r = vision.analyze(frame, travel=travel)
        ok = r.state == "KEEP" and abs(r.keep_xy[0] / W - 0.913) < 0.01 and abs(r.keep_xy[1] / H - 0.947) < 0.01
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} keep_card_shaded   want=KEEP    got: {r.state} {r.keep_xy}")
    for name, box, want, _ in CASES:                       # fishing frames must not look like a port screen
        frame = load(HERE / "samples" / f"{name}.jpg", box)
        ok = vision.find_scene(frame) is None and vision.find_full_card(frame) is None
        bad += not ok
        if not ok:
            print(f"FAIL {name}: read as a port-run screen")
    return bad


class FakeTrip:
    """The game between a full basket and the next cast, as the bot sees it: one screen at a
    time, moving on when the right spot is clicked (or after a while, when the boat is sailing)."""

    P = {"port": (1500, 647), "sail": (682, 804), "go": (1500, 867), "map": (1498, 164), "sell": (1037, 736),
         "fill": (1010, 651), "leave": (1123, 176), "jual_tab": (481, 245), "minyak_tab": (552, 245),
         "spot": (0.4996 * 1620, 0.200 * 911), "quick": (622, 877), "start": (634, 830), "tile": (582, 205),
         "kepala": (706, 780), "kembung": (576, 730), "umpan_tab": (633, 245), "buy": (757, 687)}

    def __init__(self, screen="full", bait_on="kembung", tile_on=False, rows=None, stock=999):
        self.rows, self.row = rows, 0                      # rows: baits in view at each scroll position
        self.bought, self.stock, self.bought_at = 0, stock, -9.0   # stock: packs the shop will sell
        self.screen, self.t0 = screen, 0.0
        self.sold = self.fuel = False
        self.tab, self.tile_on, self.bait_on = "jual", tile_on, bait_on
        self.dest = None
        self.wrong = []

    def go(self, screen, t):
        self.screen, self.t0 = screen, t

    def reading(self, t):
        from vision import Reading
        P, age, s = self.P, t - self.t0, self.screen
        if s == "full":
            return Reading("FULL", ui={"port": P["port"]})
        if s == "dialog":
            return Reading("DIALOG", ui={"sail": P["sail"]})
        if s == "sailing":                                 # leaves one place, crosses open water, arrives
            if age > 6.0:
                self.go("at_" + self.dest, t)
                return self.reading(t)
            label = self.leaving if age < 1.5 else ("pancing" if 3.0 < age < 4.0 else None)   # passes a spot on the way
            return Reading("SEA", ui={"go": P["go"] if label else None, "label": label, "map": P["map"], "sailing": True})
        if s in ("at_port", "at_spot"):
            return Reading("SEA", ui={"go": P["go"], "label": "masuk" if s == "at_port" else "pancing",
                                      "map": P["map"], "sailing": False})
        if s == "port":
            ui = {"tab": self.tab, "jual_tab": P["jual_tab"], "minyak_tab": P["minyak_tab"], "leave": P["leave"],
                  "umpan_tab": P["umpan_tab"]}
            if self.tab == "umpan":                        # the button blinks after a press, and goes when sold out
                ui["buy"] = {"kepala": P["buy"]} if self.bought < self.stock and t - self.bought_at > 0.25 else {}
            if self.tab == "jual" and not self.sold:
                ui["sell"] = P["sell"]
            if self.tab == "minyak" and not self.fuel:
                ui["fill"] = P["fill"]
            return Reading("PORT", ui=ui)
        if s == "bigmap":
            return Reading("BIGMAP", ui={"close": (1184, 36), "port": P["quick"], "size": (1620, 911)})
        if s == "setup":
            ui = {"start": P["start"], "tile": P["tile"], "tile_on": self.tile_on,
                  "bait": {"kepala": P["kepala"], "kembung": P["kembung"]}, "bait_on": self.bait_on}
            if self.rows is not None:
                ui["bait"] = {b: P[b] for b in self.rows[self.row]}
                ui["bait_on"] = self.bait_on if self.bait_on in ui["bait"] else None
                ui["scroll"] = (583, 535)
            return Reading("SETUP", ui=ui)
        if s == "loading":
            if age > 1.0:
                self.go("line", t)
            return Reading("UNKNOWN")
        return Reading("LINE", marker_y=min(0.60, 0.245 + 0.2 * max(0.0, age - 0.5)))

    def click(self, xy, t):
        P, s = self.P, self.screen
        hit = [k for k, p in P.items() if abs(p[0] - xy[0]) < 6 and abs(p[1] - xy[1]) < 6]
        k = hit[0] if hit else None
        if k == "go" and s in ("at_port", "at_spot"):
            self.tab = "jual"
            self.go("port" if s == "at_port" else "setup", t)
        elif (s, k) == ("full", "port"):
            self.go("dialog", t)
        elif (s, k) == ("dialog", "sail"):
            self.dest, self.leaving = "port", "pancing"
            self.go("sailing", t)
        elif s == "port" and k in ("jual_tab", "minyak_tab", "umpan_tab"):
            self.tab = k[:-4]
        elif (s, k, self.tab) == ("port", "buy", "umpan") and self.bought < self.stock:
            self.bought, self.bought_at = self.bought + 1, t
        elif (s, k, self.tab) == ("port", "sell", "jual"):
            self.sold = True
        elif (s, k, self.tab) == ("port", "fill", "minyak"):
            self.fuel = True
        elif (s, k) == ("port", "leave"):
            self.go("at_port", t)
        elif k == "map" and s in ("at_port", "at_spot"):
            self.back = s
            self.go("bigmap", t)
        elif s == "bigmap" and k in ("spot", "quick"):
            self.dest, self.leaving = ("spot" if k == "spot" else "port"), ("masuk" if self.back == "at_port" else "pancing")
            self.go("sailing", t)
        elif (s, k) == ("setup", "tile"):
            self.tile_on = True
        elif s == "setup" and k in ("kepala", "kembung"):
            self.bait_on = k
        elif (s, k) == ("setup", "start"):
            self.go("loading", t)
        else:
            self.wrong.append((s, k or xy))


def run_trip(game, cfg, seconds=80.0, used=0):
    from bot import Bot, Stop
    act, logs = FakeActions(), []
    bot = Bot(cfg, act, log=logs.append)
    bot.bait_used = used
    bot.reset(0.0)
    t, why, seen = 0.0, None, 0
    try:
        while t < seconds:
            bot.tick(game.reading(t), t)
            for xy in act.clicks[seen:]:
                game.click(xy, t)
            seen = len(act.clicks)
            for n in getattr(act, "scrolls", []):
                game.row = max(0, min(len(game.rows) - 1, game.row + n))
            act.scrolls = []
            t += 0.03
    except Stop as e:
        why = str(e)
    return bot, act, logs, why


def trip_script():
    """Full basket -> port -> sell -> fuel -> back to the spot -> technique + bait -> fishing."""
    from bot import Config
    bad = 0
    game = FakeTrip()
    bot, act, logs, why = run_trip(game, Config(pump_every_s=0))
    want = ["basket full - off to the port to sell", "Ke pelabuhan", "Belayar ke pelabuhan", "Masuk pelabuhan",
            "Jual semua", "port: basket is empty", "port: Minyak tab", "Isi penuh", "port: tank is full",
            "Belayar (leave the port)", "open the sea map", "map: the fishing spot", "Pancing di sini",
            "technique: Pancing Dasar", "bait: Kepala Ayam", "Mula memancing", "fishing again", "lowering the line"]
    got = [m for m in logs if not m.startswith("line ")]
    ok = (got == want and why is None and not game.wrong and bot.trips == 1 and bot.trip is None
          and game.sold and game.fuel and game.bait_on == "kepala" and act.events[-2:] == ["hold", "release"])
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         {len(act.clicks)} clicks, stop={why!r}, wrong clicks={game.wrong}")
    if not ok:
        print("     log:    " + " | ".join(got))
        print("     wanted: " + " | ".join(want))

    game = FakeTrip(tile_on=True, bait_on="kembung")       # no refuel, other bait, already set up right
    bot, act, logs, why = run_trip(game, Config(refuel=False, bait="kembung"))
    ok = (why is None and not game.wrong and game.sold and not game.fuel and bot.trips == 1
          and not any(m.startswith(("bait:", "technique:", "port: Minyak")) for m in logs))
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         no refuel, bait already right: {len(act.clicks)} clicks, stop={why!r}")

    game = FakeTrip("at_spot", tile_on=True, bait_on="kepala")   # F8 pressed on the sea map at the spot
    bot, act, logs, why = run_trip(game, Config(), 12.0)
    ok = why is None and not game.wrong and "fishing again" in logs and "lowering the line" in logs \
        and len(act.clicks) == 2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         started on the sea map at the spot: {len(act.clicks)} clicks")

    game = FakeTrip("at_port", tile_on=True, bait_on="kepala")   # F8 pressed while moored at the port
    bot, act, logs, why = run_trip(game, Config(), 60.0)
    ok = why is None and not game.wrong and game.sold and game.fuel and bot.trip is None and game.screen == "line"
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         started at the port: {len(act.clicks)} clicks, stop={why!r}")

    # the redesigned panel: the bait list scrolls, the wanted bait is one step down
    game = FakeTrip("at_spot", tile_on=True, bait_on="sotong", rows=[("kembung",), ("kepala",), ()])
    bot, act, logs, why = run_trip(game, Config(), 20.0)
    ok = why is None and not game.wrong and game.bait_on == "kepala" and game.screen == "line" \
        and act.events.count("scroll") == 1 and "bait: Kepala Ayam" in logs
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         scrolling bait list: {act.events.count('scroll')} scroll(s), stop={why!r}")

    game = FakeTrip("at_spot", tile_on=True, bait_on="sotong", rows=[("kembung",), (), ()])   # no Kepala Ayam at all
    bot, act, logs, why = run_trip(game, Config(), 40.0)
    ok = why is None and not game.wrong and game.bait_on == "kembung" and game.screen == "line" \
        and "bait: Kembung Hidup" in logs
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         wanted bait missing -> the other one: {act.events.count('scroll')} scrolls, stop={why!r}")

    game = FakeTrip("at_spot", tile_on=True, bait_on="sotong", rows=[(), ()])                 # neither bait
    bot, act, logs, why = run_trip(game, Config(), 60.0)
    ok = why is not None and "no Kepala Ayam or Kembung Hidup" in why
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         neither bait on the list: stop={why and why[:40]!r}")

    game = FakeTrip()                                      # 13 baits used since the last visit: 3 packs of 6
    bot, act, logs, why = run_trip(game, Config(), used=13)
    ok = why is None and not game.wrong and game.bought == 3 and bot.bait_used == 0 and game.screen == "line" \
        and "port: bought 3 pack(s) of Kepala Ayam" in logs and logs.index("port: Umpan tab") > logs.index("port: tank is full")
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         buys bait: {game.bought} packs, stop={why!r}, wrong clicks={game.wrong}")

    game = FakeTrip()                                      # many packs: the blinking button is no reason to give up
    bot, act, logs, why = run_trip(game, Config(), used=110)
    game2 = FakeTrip(stock=4)                              # the shop stops selling: the rest is owed next time
    bot2, act2, logs2, why2 = run_trip(game2, Config(), used=60)
    ok = why is None and game.bought == 19 and bot.bait_used == 0 and not game.wrong         and why2 is None and game2.bought == 4 and bot2.bait_used == 36 and game2.screen == "line"         and "port: cannot buy Kepala Ayam here - bought 4 of 10 pack(s)" in logs2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         19 packs through a blinking button: {game.bought}; "
          f"sold out after 4: {game2.bought}, still owed {bot2.bait_used} baits")

    game = FakeTrip()                                      # a fixed number of packs; buying switched off
    bot, act, logs, why = run_trip(game, Config(bait_packs=5))
    bot2, act2, logs2, why2 = run_trip(FakeTrip(), Config(buy_bait=False), used=40)
    ok = why is None and game.bought == 5 and why2 is None and "port: Umpan tab" not in logs2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         fixed 5 packs: {game.bought}; switched off: no Umpan tab")

    game = FakeTrip()                                      # feature switched off: stop on the card, no click
    bot, act, logs, why = run_trip(game, Config(sell_when_full=False), 5.0)
    ok = why is not None and why.startswith("basket full") and not act.clicks
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         switched off: stop={why and why[:40]!r}")

    game = FakeTrip()                                      # the game ignores the click: give up, do not hammer
    game.click = lambda xy, t: None
    bot, act, logs, why = run_trip(game, Config(), 60.0)
    ok = why is not None and "does not react" in why and len(act.clicks) == 4
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         dead button: {len(act.clicks)} clicks, stop={why and why[:44]!r}")
    return bad


def websocket_script():
    """cdpio's WebSocket against a tiny local server: handshake, masking, split / long messages, ping."""
    import socket
    import struct
    import threading

    import cdpio

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {}
    long_text = "x" * 70000 + "\u00e9"

    def frame(op, data, fin=True):
        n = len(data)
        head = bytes([(0x80 if fin else 0) | op])
        head += bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536 else bytes([127]) + struct.pack(">Q", n)
        return head + data

    def serve():
        c, _ = srv.accept()
        req = b""
        while b"\r\n\r\n" not in req:
            req += c.recv(4096)
        got["upgrade"] = b"Upgrade: websocket" in req and b"Origin:" not in req
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
        c.sendall(frame(1, b'{"a":', fin=False) + frame(9, b"hi") + frame(0, b"1}"))     # split message, ping inside
        c.sendall(frame(1, long_text.encode()))
        data = b""
        while len(data) < 2 or len(data) < 6 + (data[1] & 0x7F):
            data += c.recv(4096)
        n = data[1] & 0x7F
        mask, body = data[2:6], data[6:6 + n]
        got["pong"] = (data[0] & 0x0F, bytes(b ^ mask[i % 4] for i, b in enumerate(body)))
        rest = data[6 + n:]
        while len(rest) < 2 or len(rest) < 6 + (rest[1] & 0x7F):
            rest += c.recv(4096)
        n = rest[1] & 0x7F
        mask, body = rest[2:6], rest[6:6 + n]
        got["text"] = bytes(b ^ mask[i % 4] for i, b in enumerate(body)).decode()
        c.sendall(frame(8, b""))
        c.close()

    threading.Thread(target=serve, daemon=True).start()
    ws = cdpio.WebSocket(f"ws://127.0.0.1:{srv.getsockname()[1]}/devtools/browser/x")
    first = ws.recv(2.0)
    second = ws.recv(2.0)
    ws.send('{"id":1}')
    try:                                                   # the server answers the send with a close
        ws.recv(2.0)
        closed = False
    except cdpio.Lost:
        closed = True
    ws.close()
    srv.close()
    ok = (first == '{"a":1}' and second == long_text and got.get("upgrade") and got.get("pong") == (10, b"hi")
          and got.get("text") == '{"id":1}' and closed)
    print(f"{'ok  ' if ok else 'FAIL'} websocket           split + long message, ping answered, masked send, close seen")
    return not ok


def snag_script():
    """Snagged line: Kendurkan, then Sentap about a second after the button changes."""
    from bot import Bot, Config
    from vision import Reading

    bad = 0
    for name, narrow in (("snag_kendurkan", False), ("snag_sentap", True)):
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.jpg").convert("RGB")))
        ok = r.state == "SNAG" and r.snag_narrow == narrow and abs(r.snag_xy[0] - 1016) < 8 and abs(r.snag_xy[1] - 800) < 8
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} snag             got: {r.state} xy={r.snag_xy} narrow={r.snag_narrow}")
    for name in ("card_ready", "hentak_ready", "trophy_card"):
        f = np.asarray(Image.open(HERE / "samples" / f"{name}.jpg").convert("RGB"))
        ok = vision.find_snag(f) is None
        bad += not ok
        if not ok:
            print(f"FAIL {name}: snag seen where there is none")
    act = FakeActions()
    bot = Bot(Config(), act, log=lambda m: None)
    bot.reset(0.0)
    bot.need_lower = False
    t, clicks, slack_at, fails = 0.0, [], None, 0
    while t < 12.0:
        n = act.events.count("click")
        if n > len(clicks):                               # the game reacts to a click
            clicks.append(round(t, 2))
            if slack_at is None:
                slack_at = t                              # Kendurkan
            else:
                fails += 1                                # Sentap: miss twice, then free
                slack_at = None
        if slack_at is not None and t - slack_at > 1.7:
            slack_at = None                               # too late: button says Kendurkan again
        if fails >= 3:
            r = Reading("LINE", marker_y=0.68)
        else:
            r = Reading("SNAG", marker_y=0.69, snag_xy=(1016, 800), snag_narrow=slack_at is not None)
        bot.tick(r, t)
        t += 0.03
    gaps = [round(b - a, 2) for a, b in zip(clicks[::2], clicks[1::2])]
    ok = len(clicks) == 6 and all(0.9 <= g <= 1.4 for g in gaps) and "hold" not in act.events and bot.snag is None
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} snag script         clicks at {clicks}, slacken-to-snap gaps {gaps}")
    return bad


def depth_script():
    """target_depth_m: let go of Space when the marker reaches the asked depth."""
    from bot import Bot, Config
    from vision import Reading, depth_to_y, y_to_depth

    act, logs = FakeActions(), []
    bot = Bot(Config(target_depth_m=30, seabed_m=60), act, log=logs.append)
    bot.reset(0.0)
    y, t, stopped = depth_to_y(0.5, 60), 0.0, None
    while t < 6.0:
        if act.held:
            y = min(depth_to_y(60, 60), y + 0.15 * 0.03)        # about 20 m per second, like the game
        elif stopped is None and "hold" in act.events:
            stopped = y_to_depth(y, 60)
        bot.tick(Reading("LINE", marker_y=y), t)
        t += 0.03
    ok = act.events == ["hold", "release"] and stopped is not None and abs(stopped - 30) <= 1.0
    again = Bot(Config(target_depth_m=30, seabed_m=60), FakeActions(), log=logs.append)   # already deep: no press
    again.reset(0.0)
    for i in range(40):
        again.tick(Reading("LINE", marker_y=depth_to_y(45, 60)), i * 0.03)
    ok = ok and again.act.events == []
    print(f"{'ok  ' if ok else 'FAIL'} depth script        asked 30 m, stopped at {stopped if stopped is None else round(stopped, 1)} m; "
          f"inputs: {' '.join(act.events)}")
    return not ok


def prompt_script():
    """A fight with a TEKAN arrow, then a 'swipe up' card and a 'tap' card."""
    from bot import Bot, Config
    from vision import Card, Reading

    act = FakeActions()
    bot = Bot(Config(pump_every_s=0), act, log=lambda m: None)
    t = [0.0]

    def feed(seconds, **kw):
        end = t[0] + seconds
        while t[0] < end - 1e-9:
            bot.tick(Reading("FIGHT", zone="sweet", tension=0.30, **kw), t[0])
            t[0] += 0.03

    bot.reset(0.0)
    feed(0.2)
    feed(0.5, tekan=-1)                                    # arrow left -> hold A
    feed(0.5, tekan=1)                                     # arrow right -> D
    feed(0.5)
    feed(0.5, card=Card("atas", True, 1.0, 0.7))           # warning: no presses yet
    feed(0.7, card=Card("atas", False, 0.6, 0.7))          # running: W, W, W
    feed(0.5, card=Card("atas", True, 1.0, 0.7))           # result shown: nothing more to press
    feed(0.6)
    feed(0.5, card=Card("tekan", True, 1.0, 0.7))          # warning: let go of Space
    feed(0.5, card=Card("tekan", False, 0.8, 0.7))         # one tap
    feed(0.6)
    feed(0.3, hentak=True)                                 # energy full -> E, once
    bot.cfg.pump_every_s = 0.8
    feed(1.0)                                              # plain reeling: W now and then
    bot.tick(Reading("FIGHT", zone="danger", tension=0.95), t[0])   # red: let go and S
    bot.tick(Reading("UNKNOWN"), t[0] + 1.0)
    want = ["hold", "side:A", "side:D", "side:0", "key:W", "key:W", "key:W", "release", "tap", "hold",
            "key:E", "key:W", "key:W", "release", "key:S"]
    got = act.events
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} prompt script       inputs: {' '.join(got)}")
    if not ok:
        print(f"     wanted:                  {' '.join(want)}")
    return not ok


def main():
    if len(sys.argv) > 1:
        box = tuple(int(v) for v in sys.argv[2:6]) if len(sys.argv) >= 6 else None
        img = np.asarray(Image.open(sys.argv[1]).convert("RGB"))
        frame = img if box is None else img[box[1]:box[1] + box[3], box[0]:box[0] + box[2]]
        t0 = time.perf_counter()
        r = vision.analyze(frame)
        print(describe(r), f"  [{(time.perf_counter() - t0) * 1000:.1f} ms, frame {frame.shape[1]}x{frame.shape[0]}]")
        return 0
    bad = 0
    for name, box, want, extra in CASES:
        frame = load(HERE / "samples" / f"{name}.jpg", box)
        t0 = time.perf_counter()
        r = vision.analyze(frame)
        ms = (time.perf_counter() - t0) * 1000
        ok = r.state == want
        if ok and extra:
            zone, lo, hi = extra
            ok = (zone is None or r.zone == zone) and lo <= r.tension <= hi
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} want={want:7s} got: {describe(r)}  [{ms:.1f} ms]")
    bad += prompt_cases()
    bad += bot_script()
    bad += prompt_script()
    bad += depth_script()
    bad += basket_script()
    bad += snag_script()
    bad += trip_cases()
    bad += trip_script()
    bad += websocket_script()
    print("all good" if not bad else f"{bad} failing")
    return bad


if __name__ == "__main__":
    sys.exit(main())
