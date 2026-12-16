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
        self.gas = False                               # W held (a boat's throttle)
        self.pressed, self.presses = None, []          # mouse button held at / (x, y, from, to) of each hold
        self.now = 0.0                                 # set by a script that wants the holds timed
        self.at, self.drops = None, []                 # where the pointer is while the button is down / was let go

    def press(self, x, y):
        self.unpress()
        self.pressed = (x, y, self.now)
        self.at = (x, y)
        self.events.append("press")

    def drag_to(self, x, y):
        if self.pressed is not None:
            self.at = (x, y)
            self.events.append("drag")

    def unpress(self):
        if self.pressed is not None:
            self.presses.append((*self.pressed, self.now))
            self.drops.append(self.at)
            self.pressed = None
            self.events.append("unpress")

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

    def throttle(self, on):
        if on != self.gas:
            self.gas = on
            self.events.append("gas" if on else "coast")

    def key(self, name):
        self.events.append("key:" + name)

    def click(self, x, y):
        self.events.append("click")
        self.clicks.append((x, y))

    can_type = False                                   # (only the bot's own Chrome window takes text)

    def mekong_departure(self):
        self.events.append("mekong time")
        if getattr(self, "departure", "petang") == "petang":
            self.departure = "malam"
            return "selecting"
        return self.departure

    def type_text(self, text):
        self.events.append("type:" + text)
        self.__dict__.setdefault("typed", []).append(text)

    def scroll(self, x, y, notches):
        self.events.append(f"scroll:{notches}")
        self.__dict__.setdefault("scrolls", []).append(notches)


def bot_script():
    """Feed the bot a scripted catch and compare the inputs it would send."""
    from bot import Bot, Config
    from vision import Reading

    act = FakeActions()
    bot = Bot(Config(pump_every_s=0, keep_min_dinar=0), act, log=lambda m: None)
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
        bot = Bot(Config(pump_every_s=0, keep_min_dinar=0), act, log=lambda m: None)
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
    # small fish: the game lights up "Lepaskan" and "Simpan dalam peti" is a dark button
    frame = np.asarray(Image.open(HERE / "samples" / "keep_release.png").convert("RGB"))
    seen = vision.analyze(frame)
    ok = (seen.state == "KEEP" and seen.release_xy is not None and abs(seen.keep_xy[0] - 1483) < 8
          and abs(seen.keep_xy[1] - 863) < 8 and abs(seen.release_xy[0] - 102) < 8 and abs(seen.release_xy[1] - 863) < 8)
    bad += not ok
    ok = ok and seen.small and (seen.value, seen.value_digits) == (18, 2)
    print(f"{'ok  ' if ok else 'FAIL'} keep_release       got: {seen.state} keep={seen.keep_xy} release={seen.release_xy} "
          f"price={seen.value}")
    # an ordinary card in daylight: cream "Simpan dalam peti", plain "Lepaskan", 40 Dinar
    seen = vision.analyze(np.asarray(Image.open(HERE / "samples" / "keep_day.png").convert("RGB")))
    ok = (seen.state == "KEEP" and not seen.small and abs(seen.keep_xy[0] - 1480) < 8 and abs(seen.keep_xy[1] - 863) < 8
          and seen.release_xy is not None and abs(seen.release_xy[0] - 98) < 8 and (seen.value, seen.value_digits) == (40, 2))
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} keep_day           got: {seen.state} keep={seen.keep_xy} release={seen.release_xy} "
          f"price={seen.value}")
    for let_go, want_xy in ((True, (102, 863)), (False, (1483, 863))):
        act = FakeActions()
        bot = Bot(Config(pump_every_s=0, release_small=let_go, keep_min_dinar=0), act, log=lambda m: None)
        bot.reset(0.0)
        t = 0.0
        while t < 8.0:
            if t < 0.5:
                r = Reading("FIGHT", zone="sweet", tension=0.3)
            elif t < 2.0:
                r = Reading("UNKNOWN")
            elif not act.clicks:
                r = Reading("KEEP", keep_xy=(1483, 863), keep_sig=(60,) * 144, release_xy=(102, 863), release_sig=(220,) * 144,
                            small=True)
            else:
                r = Reading("LINE", marker_y=0.25)
            bot.tick(r, t)
            t += 0.03
        ok = act.clicks == [want_xy] and (bot.released, bot.catches) == ((1, 0) if let_go else (0, 1))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} small fish         release_small={let_go}: clicked {act.clicks}, "
              f"released={bot.released} catches={bot.catches}")
    # catch and release ("Tangkap & lepas"): the card has no "Simpan dalam peti", only "Lepaskan"
    seen = vision.analyze(np.asarray(Image.open(HERE / "samples" / "keep_release_only.png").convert("RGB")))
    ok = (seen.state == "KEEP" and seen.must_release and abs(seen.keep_xy[0] - 102) < 8 and abs(seen.keep_xy[1] - 862) < 8
          and seen.release_xy == seen.keep_xy)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} keep_release_only  got: {seen.state} must_release={seen.must_release} keep={seen.keep_xy}")
    for name in ("keep_release", "keep_day"):          # the cards that do have a keep button are not taken for it
        seen = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")))
        ok = seen.state == "KEEP" and not seen.must_release
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} keep_release_only  {name} is not one: must_release={seen.must_release}")
    for settings in (dict(keep_min_dinar=100), dict(keep_min_dinar=0, release_small=False)):
        act = FakeActions()
        bot = Bot(Config(pump_every_s=0, **settings), act, log=lambda m: None)
        bot.reset(0.0)
        t, clicked_at = 0.0, None
        while t < 8.0:
            if t < 0.5:
                r = Reading("FIGHT", zone="sweet", tension=0.3)
            elif t < 2.0:
                r = Reading("UNKNOWN")
            elif not act.clicks:
                r = Reading("KEEP", keep_xy=(102, 862), keep_sig=(220,) * 144, release_xy=(102, 862),
                            release_sig=(220,) * 144, must_release=True)
            else:
                clicked_at = clicked_at or t
                r = Reading("LINE", marker_y=0.25)
            bot.tick(r, t)
            t += 0.03
        ok = (act.clicks == [(102, 862)] and (bot.released, bot.catches) == (1, 0)
              and clicked_at is not None and 3.4 < clicked_at < 4.0)
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} catch and release   {settings}: clicked {act.clicks} at {clicked_at and round(clicked_at, 2)}, "
              f"released={bot.released} catches={bot.catches}")
    # price rule: keep a fish the card prices at 100 Dinar or more, let the others go
    KEEP_XY, FREE_XY = (1483, 863), (102, 863)
    cases = [   # what the card shows -> which button, and after how long at the most
        ("250 Dinar", dict(value=250, value_digits=3), KEEP_XY, 1.5),
        ("100 Dinar", dict(value=100, value_digits=3), KEEP_XY, 1.5),
        ("99 Dinar", dict(value=99, value_digits=2), FREE_XY, 1.5),
        ("18 Dinar, small fish", dict(value=18, value_digits=2, small=True), FREE_XY, 1.5),
        ("3 digits, one unread", dict(value=None, value_digits=3), KEEP_XY, 1.5),
        ("2 digits, one unread", dict(value=None, value_digits=2), FREE_XY, 1.5),
        ("no price, small fish", dict(small=True), FREE_XY, 3.6),
        ("no price", dict(), KEEP_XY, 3.6),
        ("12 Dinar, no Lepaskan button", dict(value=12, value_digits=2, release_xy=None), KEEP_XY, 1.5),
        ("measuring board: no card, no Lepaskan", dict(release_xy=None), KEEP_XY, 1.5),
    ]
    for name, card, want_xy, limit in cases:
        act = FakeActions()
        bot = Bot(Config(pump_every_s=0), act, log=lambda m: None)
        bot.reset(0.0)
        t, at = 0.0, None
        while t < 9.0:
            if t < 0.5:
                r = Reading("FIGHT", zone="sweet", tension=0.3)
            elif t < 2.0:
                r = Reading("UNKNOWN")
            elif not act.clicks:
                r = Reading("KEEP", **{"keep_xy": KEEP_XY, "keep_sig": (60,) * 144, "release_xy": FREE_XY,
                                       "release_sig": (220,) * 144, **card})
            else:
                at = at or t - 2.0
                r = Reading("LINE", marker_y=0.25)
            bot.tick(r, t)
            t += 0.03
        ok = act.clicks == [want_xy] and at is not None and at <= limit
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} price rule         {name}: clicked {act.clicks} after {at and round(at, 1)} s")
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
    ("trip_full", "FULL", [("port", 0.926, 0.710), ("release", 0.801, 0.710)], {}),
    ("trip_dialog", "DIALOG", [("sail", 0.421, 0.883)], {}),
    ("trip_tow", "DIALOG", [("close", 0.487, 0.881)], {"tow": True}),                         # "Minyak habis"
    ("trip_sea_leaving", "SEA", [("go", 0.934, 0.952)], {"label": "pancing", "sailing": True}),
    ("trip_sea_sailing", "SEA", [], {"label": None, "sailing": True, "go": None}),
    ("trip_sea_port", "SEA", [("go", 0.926, 0.952), ("map", 0.925, 0.180)], {"label": "masuk", "sailing": False}),
    ("trip_sea_port_b", "SEA", [("go", 0.926, 0.952)], {"label": "masuk", "sailing": False}),   # button mid-pulse
    ("trip_port_sell", "PORT", [("sell", 0.640, 0.808), ("leave", 0.693, 0.193), ("minyak_tab", 0.341, 0.269)],
     {"tab": "jual", "list": None}),
    # 192 fish of 25 kinds: the list scrolls and "Jual semua" is at its end
    ("trip_port_sell_long", "PORT", [("list", 0.500, 0.570)], {"tab": "jual", "sell": None}),
    ("trip_port_sell_long_end", "PORT", [("sell", 0.631, 0.914), ("list", 0.500, 0.570)], {"tab": "jual"}),
    ("trip_port_empty", "PORT", [("leave", 0.693, 0.380), ("minyak_tab", 0.341, 0.456)], {"tab": "jual", "sell": None}),
    ("trip_port_fuel", "PORT", [("fill", 0.623, 0.715), ("leave", 0.693, 0.289), ("jual_tab", 0.297, 0.348)],
     {"tab": "minyak", "sell": None}),
    # bait shop: the rows of gold "Beli" buttons must not read as the strike ring
    ("trip_port_bait", "PORT", [("umpan_tab", 0.391, 0.164), ("leave", 0.693, 0.086)], {"tab": "umpan"}),
    ("trip_map", "BIGMAP", [("close", 0.731, 0.039), ("port", 0.384, 0.963)], {}),
    ("trip_sea_spot", "SEA", [("go", 0.934, 0.952)], {"label": "pancing", "sailing": False}),
    # event night: gold "Malam Raksasa" on top, "Pancing di sini" is the teal button at the bottom
    ("trip_sea_spot_night", "SEA", [("go", 0.934, 0.951)], {"label": "pancing", "sailing": False}),
    # by day the sea is as teal as the "Berhenti" button: under way must still read as sailing
    ("trip_sea_day_sailing", "SEA", [], {"sailing": True}),
    ("trip_sea_day_jetty", "SEA", [], {"sailing": False}),
    ("trip_setup", "SETUP", [("start", 0.391, 0.911), ("tile", 0.359, 0.225)], {"tile_on": True, "bait_on": "kepala"}),
    # the wide "Sedia memancing" panel: Sotong Potong chosen, Kepala Ayam only after scrolling the bait list
    ("trip_setup2", "SETUP", [("start", 0.671, 0.699), ("tile", 0.292, 0.375), ("list", 0.468, 0.570)],
     {"tile_on": True, "bait_on": "sotong"}),
    ("trip_setup2_scrolled", "SETUP", [("start", 0.671, 0.699), ("tile", 0.292, 0.375)], {"tile_on": True, "bait_on": None}),
    ("trip_line", "LINE", [], {}),
    ("trip_setup_nobait", "SETUP", [("start", 0.671, 0.699), ("close", 0.281, 0.701)], {"tile_on": True, "bait_on": None}),
]
TRIP_FRAMES += [   # two days on: no Kembung Hidup, so every chip after it sits somewhere else (and half a pixel off)
    ("trip_setup3", "SETUP", [("start", 0.671, 0.699), ("close", 0.281, 0.701)], {"tile_on": True, "bait_on": None}),
    ("trip_setup3_scrolled", "SETUP", [("start", 0.671, 0.699)], {"tile_on": True, "bait_on": "kepala"}),
]
TRIP_FRAMES += [   # 2026-12-16: the same panel drawn with more red in it; Dasar and Udang Sungai are the chosen ones
    ("w_mekong_setup3", "SETUP", [("start", 0.671, 0.699), ("ashore", 0.302, 0.699)], {"tile_on": True, "bait_on": "udang_hidup"}),
]
WIDE_BAITS = {"trip_setup2": {"udang_hidup", "udang_kecil", "sotong", "kembung", "tamban", "cacing"},
              "trip_setup2_scrolled": {"tamban", "cacing", "ketam", "kepala", "ara", "kelapa"},
              "trip_setup_nobait": {"ara", "kelapa"},
              "trip_setup3": {"udang_hidup", "udang_kecil", "sotong", "tamban", "cacing", "ketam"},
              "trip_setup3_scrolled": {"cacing", "ketam", "kepala", "ara", "kelapa"}}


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
        if name == "trip_setup":
            b = (vision.analyze(frame).ui or {}).get("bait", {})
            got.append(set(b) == {"kembung", "kepala"} and abs(b["kembung"][0] / W - 0.356) < 0.006
                       and abs(b["kepala"][1] / H - 0.857) < 0.006)
        if name == "trip_port_bait":                       # every bait card of the shop, each with its own "Beli"
            b = (vision.analyze(frame).ui or {}).get("buy", {})
            got.append(set(b) == set(vision.BAIT_KEYS) and len({(round(x), round(y)) for x, y in b.values()}) == 11
                       and abs(b["kepala"][0] / W - 0.467) < 0.006
                       and abs(b["kepala"][1] / H - 0.754) < 0.006 and abs(b["kembung"][1] / H - 0.453) < 0.006
                       and abs(b["sotong"][0] / W - 0.615) < 0.006 and abs(b["sotong"][1] / H - 0.304) < 0.006)
            b = (vision.analyze(frame, baits=["tamban"]).ui or {}).get("buy", {})     # asked for one: only that one
            got.append(set(b) == {"tamban"} and abs(b["tamban"][0] / W - 0.469) < 0.006)
        if name in WIDE_BAITS:                             # the chips showing on the wide panel's bait list
            b = (vision.analyze(frame).ui or {}).get("bait", {})
            got.append(set(b) == WIDE_BAITS[name])
            b = (vision.analyze(frame, baits=["kepala", "kembung"]).ui or {}).get("bait", {})
            got.append(set(b) == WIDE_BAITS[name] & {"kepala", "kembung"})
        bad += not all(got)
        print(f"{'ok  ' if all(got) else 'FAIL'} {name:18s} want={want:7s} got: {r.state} "
              f"{ {k: v for k, v in (r.ui or {}).items() if not isinstance(v, (tuple, dict))} }")
    # The full-basket card's other look, known from the game's script only: the new fish is worth no
    # more than the cheapest one in the chest, so "Lepaskan" is the lit (cream) button. Painted here
    # from the sample, with the colours of the cream "Lepaskan" of a small fish's catch card.
    frame = np.asarray(Image.open(HERE / "samples" / "trip_full.png").convert("RGB"))
    card = np.asarray(Image.open(HERE / "samples" / "keep_release.png").convert("RGB"))
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = vision._boxes(card, vision._cream, (0.0, 0.86, 0.22, 1.0), 0.05, 0.03, 0.5)[0][:4]
    px = card[y0:y1, x0:x1].reshape(-1, 3).astype(float)
    cream, ink = np.median(px[px.sum(1) > np.percentile(px.sum(1), 60)], 0), np.median(px[px.sum(1) < np.percentile(px.sum(1), 3)], 0)
    x0, y0, x1, y1 = min(b for b in vision._boxes(frame, vision._dark, (0.55, 0.55, 1.0, 0.85), 0.06, 0.045, 0.7)
                         if b[3] - b[1] <= 0.10 * H)[:4]
    lit, dark = frame.astype(float), np.array(vision.DARK_BTN, float)
    t = np.clip((lit[y0:y1, x0:x1].sum(2) - dark.sum()) / (735.0 - dark.sum()), 0, 1)[..., None]
    lit[y0:y1, x0:x1] = cream * (1 - t) + ink * t
    plain = lit.copy()
    plain[y0:y1, x0:x1] = cream                            # a cream button there without the word: not this card
    r, p = vision.analyze(lit.round().astype(np.uint8)), vision.analyze(plain.round().astype(np.uint8))
    xy = (r.ui or {}).get("release")
    ok = r.state == "FULL" and xy is not None and abs(xy[0] / W - 0.801) < 0.006 and abs(xy[1] / H - 0.710) < 0.006 \
        and abs(r.ui["port"][0] / W - 0.926) < 0.006 and p.state != "FULL"
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip_full (painted) lit 'Lepaskan': {r.state} {r.ui}; no word on it: {p.state}")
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

    P = {"port": (1500, 647), "release": (1297, 647), "sail": (682, 804), "go": (1500, 867), "map": (1498, 164), "sell": (1037, 736),
         "fill": (1010, 651), "leave": (1123, 176), "jual_tab": (481, 245), "minyak_tab": (552, 245),
         "quick": (622, 877), "start": (634, 830), "tile": (582, 205),
         "kepala": (706, 780), "kembung": (576, 730),
         "umpan_tab": (633, 245), "beli_kepala": (757, 687), "beli_kembung": (524, 413),
         "cacing": (700, 730), "beli_cacing": (993, 413),
         "title": (810, 598), "news": (780, 818), "town": (1564, 854), "menu": (1044, 236), "jetty": (668, 710),
         "saves": (598, 570)}
    AFTER = {"title": "town", "news": "town", "town": "menu", "menu": "jetty", "jetty": "at_spot", "saves": "title"}   # the game reloaded

    def __init__(self, screen="full", bait_on="kembung", tile_on=False, where="laut_dalam"):
        self.screen, self.t0 = screen, 0.0
        self.where = where             # the fishing spot the boat is at (or was at last)
        self.lands = None              # set: wherever the map is clicked, the boat ends up at this spot
        self.sold = self.fuel = False
        self.bought = {"kepala": 0, "kembung": 0}
        self.tab, self.tile_on, self.bait_on = "jual", tile_on, bait_on
        self.dest = None
        self.wrong = []

    def go(self, screen, t):
        self.screen, self.t0 = screen, t

    @staticmethod
    def map_spot(xy):
        """The fishing spot at a point of the big map (1620 x 911), or None."""
        from bot import SPOTS
        return next((k for k, v in SPOTS.items() if abs(v[1][0] * 1620 - xy[0]) < 6 and abs(v[1][1] * 911 - xy[1]) < 6), None)

    def reading(self, t):
        from vision import Reading
        P, age, s = self.P, t - self.t0, self.screen
        if s == "full":
            return Reading("FULL", ui={"port": P["port"], "release": None if getattr(self, "unread", False) else P["release"]})
        if s == "dialog":
            return Reading("DIALOG", ui={"sail": P["sail"]})
        if s == "sailing":                                 # leaves one place, crosses open water, arrives
            if age > 6.0:
                if self.dest == "spot":
                    self.where = self.lands or self.going
                self.go("at_" + self.dest, t)
                return self.reading(t)
            label = self.leaving if age < 1.5 else ("pancing" if 3.0 < age < 4.0 else None)   # passes a spot on the way
            return Reading("SEA", ui={"go": P["go"] if label else None, "label": label, "map": P["map"], "sailing": True,
                                      "spot": None})
        if s in self.AFTER:                                # title screen ... jetty dialog: one button leads on
            go = None if s == getattr(self, "hidden", None) else P[s]
            return Reading("START", ui={"step": s, "go": go, "say": s})
        if s == "to_setup":                                # "Pancing di sini" clicked: the sea map fades out, no texts on it
            if age > 0.3:
                self.go("setup", t)
                return self.reading(t)
            return Reading("SEA", ui={"go": None, "label": None, "map": P["map"], "sailing": False, "spot": None})
        if s in ("at_port", "at_spot"):
            if s == "at_spot" and age < 0.3:               # ... and fades in: the button is there before the header
                return Reading("SEA", ui={"go": P["go"], "label": "pancing", "map": P["map"], "sailing": False, "spot": None})
            return Reading("SEA", ui={"go": P["go"], "label": "masuk" if s == "at_port" else "pancing",
                                      "map": P["map"], "sailing": False, "spot": self.where if s == "at_spot" else None})
        if s == "port":
            ui = {"tab": self.tab, "jual_tab": P["jual_tab"], "minyak_tab": P["minyak_tab"], "leave": P["leave"],
                  "umpan_tab": P["umpan_tab"]}
            if self.tab == "umpan":
                ui.update(buy={k[5:]: p for k, p in P.items() if k.startswith("beli_")}, shop=(810, 488))
            if self.tab == "jual" and not self.sold:
                if getattr(self, "below", None) is not None:   # a long list: the button is that many notches down
                    ui["list"] = (810, 519)
                if not getattr(self, "below", 0):
                    ui["sell"] = P["sell"]
            if self.tab == "minyak" and not self.fuel:
                ui["fill"] = P["fill"]
            return Reading("PORT", ui=ui)
        if s == "bigmap":
            return Reading("BIGMAP", ui={"close": (1184, 36), "port": P["quick"], "size": (1620, 911)})
        if s == "setup":
            return Reading("SETUP", ui={"start": P["start"], "tile": P["tile"], "tile_on": self.tile_on,
                                        "bait": {b: P[b] for b in ("kepala", "kembung", "cacing")}, "bait_on": self.bait_on})
        if s == "loading":
            if age > 1.0:
                self.go("line", t)
            return Reading("UNKNOWN")
        return Reading("LINE", marker_y=min(0.60, 0.245 + 0.2 * max(0.0, age - 0.5)))

    def click(self, xy, t):
        P, s = self.P, self.screen
        hit = [k for k, p in P.items() if abs(p[0] - xy[0]) < 6 and abs(p[1] - xy[1]) < 6]
        k = hit[0] if hit else None
        if s in self.AFTER and k == s:
            if s == "jetty":
                self.where = None                          # the boat lies at the jetty: a fishing spot the bot has no name for
            self.go(self.AFTER[s], t)
        elif k == "go" and s in ("at_port", "at_spot"):
            self.tab = "jual"
            self.go("port" if s == "at_port" else "to_setup", t)
        elif (s, k) == ("full", "port"):
            self.go("dialog", t)
        elif (s, k) == ("full", "release"):                # the new fish goes back, the rod is up again
            self.let_go = getattr(self, "let_go", 0) + 1
            self.go("line", t)
        elif (s, k) == ("dialog", "sail"):
            self.dest, self.leaving = "port", "pancing"
            self.go("sailing", t)
        elif s == "port" and k in ("jual_tab", "minyak_tab", "umpan_tab"):
            self.tab = k[:-4]
        elif s == "port" and self.tab == "umpan" and k and k.startswith("beli_"):
            self.bought[k[5:]] = self.bought.get(k[5:], 0) + 1
        elif (s, k, self.tab) == ("port", "sell", "jual"):
            self.sold = True
        elif (s, k, self.tab) == ("port", "fill", "minyak"):
            self.fuel = True
        elif (s, k) == ("port", "leave"):
            self.go("at_port", t)
        elif k == "map" and s in ("at_port", "at_spot"):
            self.back = s
            self.go("bigmap", t)
        elif s == "bigmap" and (k == "quick" or self.map_spot(xy)):
            self.going = self.map_spot(xy)
            self.dest, self.leaving = ("port" if k == "quick" else "spot"), ("masuk" if self.back == "at_port" else "pancing")
            self.go("sailing", t)
        elif (s, k) == ("setup", "tile"):
            self.tile_on = True
        elif s == "setup" and k in ("kepala", "kembung", "cacing"):
            self.bait_on = k
        elif (s, k) == ("setup", "start"):
            self.go("loading", t)
        else:
            self.wrong.append((s, k or xy))


def run_trip(game, cfg, seconds=80.0, prep=None):
    from bot import Bot, Stop
    act, logs = FakeActions(), []
    bot = Bot(cfg, act, log=logs.append)
    bot.reset(0.0)
    if prep:
        prep(bot)
    t, why, seen, rolled = 0.0, None, 0, 0
    try:
        while t < seconds:
            bot.tick(game.reading(t), t)
            for xy in act.clicks[seen:]:
                game.click(xy, t)
            seen = len(act.clicks)
            rolls = getattr(act, "scrolls", [])
            if getattr(game, "below", None) and game.screen == "port" and game.tab == "jual":
                game.below = max(0, game.below - sum(rolls[rolled:]))
            rolled = len(rolls)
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
            "port: Umpan tab", "port: buying 10 packs of Kepala Ayam", "port: bought 10 packs of Kepala Ayam (60 pcs)",
            "Belayar (leave the port)", "open the sea map", "map: Laut Dalam", "Pancing di sini",
            "technique: Pancing Dasar", "bait: Kepala Ayam", "Mula memancing", "fishing again", "lowering the line"]
    got = [m for m in logs if not m.startswith("line ")]
    ok = (got == want and why is None and not game.wrong and bot.trips == 1 and bot.trip is None
          and game.sold and game.fuel and game.bait_on == "kepala" and act.events[-2:] == ["hold", "release"]
          and game.bought == {"kepala": 10, "kembung": 0})
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         {len(act.clicks)} clicks, stop={why!r}, wrong clicks={game.wrong}")
    if not ok:
        print("     log:    " + " | ".join(got))
        print("     wanted: " + " | ".join(want))

    game = FakeTrip(tile_on=True, bait_on="kembung")       # no refuel, other bait, already set up right
    bot, act, logs, why = run_trip(game, Config(refuel=False, bait="kembung"))
    ok = (why is None and not game.wrong and game.sold and not game.fuel and bot.trips == 1
          and game.bought == {"kepala": 0, "kembung": 10}
          and not any(m.startswith(("bait:", "technique:", "port: Minyak")) for m in logs))
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         no refuel, bait already right: {len(act.clicks)} clicks, stop={why!r}")

    game = FakeTrip(tile_on=True, bait_on="kembung")       # one of the other baits: sold 15 to a pack, so 4 packs for 60
    bot, act, logs, why = run_trip(game, Config(bait="cacing", buy_bait_pcs=60))
    ok = (why is None and not game.wrong and bot.trips == 1 and game.bought == {"kepala": 0, "kembung": 0, "cacing": 4}
          and game.bait_on == "cacing" and "port: bought 4 packs of Cacing Laut (60 pcs)" in logs)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         bait Cacing Laut: bought {game.bought}, chose {game.bait_on}, stop={why!r}")

    game = FakeTrip("at_spot", tile_on=True, bait_on="kepala")   # F8 pressed on the sea map at the spot
    bot, act, logs, why = run_trip(game, Config(), 12.0)
    ok = why is None and not game.wrong and "fishing again" in logs and "lowering the line" in logs \
        and len(act.clicks) == 2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         started on the sea map at the spot: {len(act.clicks)} clicks")

    # a time of day is chosen (Config.sea_time) and the game's clock has moved on: before "Pancing di sini"
    # the clock above the sea map, then that time in "Tukar waktu" - and only then into the fishing screen
    def clock(state):
        def step(want=None):
            if want is None:
                return {"s": "read", "fasa": state["fasa"], "cur": "laut"}
            if state.get("dead"):
                return {"s": "noclock", "fasa": state["fasa"]}
            if state["open"]:
                state.update(open=False, fasa=want)
                return {"s": "pick", "fasa": "petang"}
            if state["fasa"] == want:
                return {"s": "ok", "fasa": want}
            state["open"] = True
            return {"s": "clock", "fasa": state["fasa"]}
        return step

    for dead, label in ((False, "the clock is set back before fishing"), (True, "no clock: fishes at the time it is")):
        state = {"fasa": "petang", "open": False, "dead": dead}
        game = FakeTrip("at_spot", tile_on=True, bait_on="kepala")
        bot, act, logs, why = run_trip(game, Config(sea_time="subuh"), 40.0,
                                       prep=lambda b: setattr(b.act, "sea_time", clock(state)))
        want = (["time of day: no clock found on the sea map - fishing on at the time it is"] if dead else
                ["clock (Tukar waktu; it is Petang)", "Tukar waktu: Subuh", "time of day: Subuh now"]) + ["Pancing di sini"]
        it = iter(logs)
        ok = (why is None and not game.wrong and all(any(m == got for got in it) for m in want)
              and "fishing again" in logs and state["fasa"] == ("petang" if dead else "subuh"))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} trip script         time of day, {label}: stop={why!r}")
        if not ok:
            print("     log:", logs)

    game = FakeTrip("at_port", tile_on=True, bait_on="kepala")   # F8 pressed while moored at the port
    bot, act, logs, why = run_trip(game, Config(), 60.0)
    ok = why is None and not game.wrong and game.sold and game.fuel and bot.trip is None and game.screen == "line"
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         started at the port: {len(act.clicks)} clicks, stop={why!r}")

    game = FakeTrip()                                      # feature switched off: stop on the card, no click
    bot, act, logs, why = run_trip(game, Config(sell_when_full=False), 5.0)
    ok = why is not None and why.startswith("basket full") and not act.clicks
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         switched off: stop={why and why[:40]!r}")

    game = FakeTrip()                                      # a big chest: "Jual semua" is 14 notches down the list
    game.below = 14
    bot, act, logs, why = run_trip(game, Config(pump_every_s=0))
    rolls = getattr(act, "scrolls", [])
    ok = why is None and not game.wrong and game.sold and game.fuel and bot.trips == 1 and rolls[:3] == [6, 6, 6] \
        and logs.index("Jual semua") < logs.index("port: basket is empty") \
        and logs.count("port: down the list of fish, to 'Jual semua'") == 3
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         long list of fish: scrolled {rolls}, sold={game.sold}, stop={why!r}")

    # "let the new fish go" switched on: the card's "Lepaskan <fish>", and on with the fishing - no trip
    def stored(bot):                                       # the card came up after "Simpan dalam peti" on a 120 Dinar fish
        bot.mode, bot.keep_clicked, bot.keep_xy, bot.keep_price = "KEEP", 0.0, (1420, 860), "120 Dinar"

    game = FakeTrip()
    bot, act, logs, why = run_trip(game, Config(release_when_full=True, pump_every_s=0), 12.0, prep=stored)
    ok = (why is None and act.clicks == [FakeTrip.P["release"]] and game.screen == "line" and not game.wrong
          and bot.released == 1 and bot.catches == 0 and bot.trips == 0 and bot.trip is None and bot.full is None
          and logs[:2] == ["basket full - letting the new fish go", "fish let go - 120 Dinar - the basket is full (1 so far)"]
          and "lowering the line" in logs)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         full basket, release switched on: clicks={act.clicks}, stop={why!r}, "
          f"log={logs[:3]}")

    game = FakeTrip()                                      # ... and the button's word is not read: the port, as before
    game.unread = True
    bot, act, logs, why = run_trip(game, Config(release_when_full=True, pump_every_s=0))
    ok = why is None and not game.wrong and game.sold and bot.trips == 1 and bot.released == 0 \
        and "the card's 'Lepaskan' button is not read - the usual way instead" in logs and "Ke pelabuhan" in logs
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         release on, button not read: port run, trips={bot.trips}, stop={why!r}")

    game = FakeTrip()                                      # ... and the game ignores the click: three tries, then stop
    game.click = lambda xy, t: None
    bot, act, logs, why = run_trip(game, Config(release_when_full=True), 30.0)
    ok = why is not None and "does not react to 'Lepaskan'" in why and act.clicks == [FakeTrip.P["release"]] * 3
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         release on, dead button: {len(act.clicks)} clicks, stop={why and why[:50]!r}")

    game = FakeTrip()                                      # the game ignores the click: give up, do not hammer
    game.click = lambda xy, t: None
    bot, act, logs, why = run_trip(game, Config(), 60.0)
    ok = why is not None and "does not react" in why and len(act.clicks) == 4
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         dead button: {len(act.clicks)} clicks, stop={why and why[:44]!r}")

    # watch-only run on the sea map, away from any spot: no click is sent, so the bot must
    # not count clicks and stop with "the game does not react" - it names the click and waits
    from bot import Bot, Stop
    from vision import Reading
    act, logs, why = FakeActions(), [], None
    act.sends_input = False
    bot = Bot(Config(), act, log=logs.append)
    bot.reset(0.0)
    sea = Reading("SEA", ui={"go": (1516, 867), "label": None, "map": (1498, 164), "sailing": False})
    try:
        for i in range(int(200 / 0.03)):
            bot.tick(sea, i * 0.03)
    except Stop as e:
        why = str(e)
    ok = why is None and not act.clicks and logs.count("would click: open the sea map") == 1 \
        and "open the sea map" in bot.note
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip script         dry run on the sea map: {len(act.clicks)} clicks, stop={why!r}")
    return bad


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


def bait_scroll_script():
    """Wide setup panel: the bait list scrolls and jumps back to the top when a bait is clicked."""
    from bot import Bot, Config, Stop
    from vision import Reading
    P = {"start": (1086, 637), "tile": (473, 341), "kembung": (646, 535), "kepala": (612, 535), "list": (758, 519)}

    P.update(sotong=(477, 485), udang_hidup=(471, 535), tamban=(475, 585))

    def run(rows, pos, bait_on="cacing", bait="kepala", backup="auto"):
        """rows: bait name -> list position (wheel notches from the top) at which it shows."""
        act, logs, why, state, started = FakeActions(), [], None, {"pos": pos, "on": bait_on}, False
        bot = Bot(Config(bait=bait, bait_backup=backup), act, log=logs.append)
        bot.reset(0.0)
        seen, t = 0, 0.0
        try:
            while t < 60.0 and not started:
                shown = {b: P[b] for b, at in rows.items() if at == state["pos"]}
                ui = {"start": P["start"], "tile": P["tile"], "tile_on": True, "bait": shown,
                      "bait_on": state["on"] if state["on"] in shown else None, "list": P["list"]}
                bot.tick(Reading("SETUP", ui=ui), t)
                for e in act.events[seen:]:
                    if e.startswith("scroll:"):
                        state["pos"] = min(2, max(0, state["pos"] + int(e[7:])))
                    elif e == "click":
                        hit = [k for k, p in P.items() if p == act.clicks[-1]]
                        if hit and hit[0] in rows:
                            state.update(on=hit[0], pos=0)             # the game redraws the list from the top
                        started = bool(hit) and hit[0] == "start"
                seen = len(act.events)
                t += 0.03
        except Stop as e:
            why = str(e)
        return [e for e in act.events if e != "release"], state["on"], started, why

    bad = 0
    ev, on, started, why = run({"kembung": 0, "kepala": 1}, pos=2)        # list left at the bottom
    ok = ev == ["scroll:-8", "scroll:1", "click", "scroll:1", "click"] and on == "kepala" and started
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait scroll         Kepala Ayam one notch down: {' '.join(ev)}")
    ev, on, started, why = run({"kembung": 0}, pos=0)                      # none left: take the other bait
    ok = ev == ["scroll:-8"] + ["scroll:1"] * 6 + ["scroll:-8", "click", "click"] and on == "kembung" and started
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait scroll         no Kepala Ayam, falls back: chose {on}, started={started}")
    ev, on, started, why = run({}, pos=0)
    ok = why is not None and "no Kepala Ayam or Kembung Hidup" in why and "click" not in ev
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait scroll         neither bait: stop={why and why[:40]!r}")
    # the other baits: first choice, a second choice of your own, and no second choice at all
    rows = {"sotong": 0, "udang_hidup": 0, "kembung": 0, "tamban": 1, "kepala": 2}
    ev, on, started, why = run(rows, pos=0, bait="tamban")
    ok = on == "tamban" and started and ev == ["scroll:-8", "scroll:1", "click", "scroll:1", "click"]
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait choice         Tamban Hidup: chose {on}, started={started}")
    ev, on, started, why = run({"udang_hidup": 0, "kepala": 2, "kembung": 0}, pos=0, bait="sotong", backup="udang_hidup")
    ok = on == "udang_hidup" and started
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait choice         no Sotong Potong, second choice Udang Hidup: chose {on}, started={started}")
    for backup, text in (("", "no Sotong Potong on"), ("auto", "no Sotong Potong on"), ("sotong", "no Sotong Potong on"),
                         ("tamban", "no Sotong Potong or Tamban Hidup on")):
        ev, on, started, why = run({"kepala": 0, "kembung": 0}, pos=0, bait="sotong", backup=backup)
        ok = why is not None and text in why and "click" not in ev      # never a bait that was not asked for
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} bait choice         Sotong Potong gone, second choice {backup!r}: stop={why and why[13:52]!r}")
    return bad


class FakeNoBait(FakeTrip):
    """Both baits used up while fishing: the game opens the wide setup panel with neither on its
    list. "Tutup" -> the fishing screen, its back arrow -> the session card, "Balik ke laut" ->
    the sea map at the spot; from there the port run as in FakeTrip. sells=False: the bait shop
    has none either, so the panel is still empty on the way back."""

    P = dict(FakeTrip.P, close=(455, 638), back=(42, 42), leave_back=(923, 630), stay=(1083, 631), list=(758, 519),
             tackle=(177, 841))

    def __init__(self, sells=True, screen="setup"):
        super().__init__(screen=screen, bait_on=None, tile_on=True)
        self.sells = sells

    def reading(self, t):
        from vision import Reading
        P, s = self.P, self.screen
        if s == "setup":
            have = {b: P[b] for b, n in self.bought.items() if n and self.sells}
            return Reading("SETUP", ui={"start": P["start"], "tile": P["tile"], "tile_on": True, "bait": have,
                                        "bait_on": self.bait_on if self.bait_on in have else None,
                                        "list": P["list"], "close": P["close"]})
        if s == "line_empty":
            return Reading("LINE", marker_y=0.245, back_xy=P["back"], tackle_xy=P["tackle"])
        if s == "leave":
            return Reading("LEAVE", ui={"back": P["leave_back"], "stay": P["stay"]})
        return super().reading(t)

    def click(self, xy, t):
        P, s = self.P, self.screen
        k = next((k for k in ("close", "back", "leave_back", "stay", "tackle") if P[k] == tuple(xy)), None)
        if (s, k) == ("setup", "close"):
            self.go("line_empty", t)
        elif (s, k) == ("line_empty", "tackle"):           # the tackle card opens the setup panel on the spot
            self.go("setup", t)
        elif (s, k) == ("line_empty", "back"):
            self.go("leave", t)
        elif (s, k) == ("leave", "leave_back"):
            self.go("at_spot", t)
        elif (s, k) == ("leave", "stay"):
            self.go("line_empty", t)
        else:
            super().click(xy, t)


def bait_run_script():
    """Out of bait at the spot -> port (sell, fuel, bait) -> back to the spot -> fishing."""
    from bot import Config
    bad = 0
    for name, want in (("trip_leave", ("LEAVE", {"back": (923, 630), "stay": (1083, 631)})),
                       ("trip_setup_nobait", ("SETUP", {"close": (455, 638)}))):
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")))
        ok = r.state == want[0] and all(k in r.ui and abs(r.ui[k][0] - x) < 6 and abs(r.ui[k][1] - y) < 6
                                        for k, (x, y) in want[1].items())
        if name == "trip_setup_nobait":                    # Buah Ara and Isi Kelapa are left, the two wanted ones are not
            ok = ok and vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")),
                                       baits=["kepala", "kembung"]).ui["bait"] == {}
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} want={want[0]}  got: {r.state} {r.ui}")
    r = vision.analyze(np.asarray(Image.open(HERE / "samples" / "trip_line_nobait.png").convert("RGB")))
    ok = r.state == "LINE" and abs(r.back_xy[0] - 42) < 4 and abs(r.back_xy[1] - 42) < 4
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip_line_nobait   want=LINE with the back arrow  got: {r.state} {r.back_xy}")

    game = FakeNoBait()
    bot, act, logs, why = run_trip(game, Config(buy_bait_pcs=60), seconds=150.0)
    order = [m for m in logs if m in ("Tutup (setup panel)", "back arrow (leave the fishing screen)", "Balik ke laut",
                                      "map: Pelabuhan Kuala Pusaka", "Masuk pelabuhan", "Jual semua", "Isi penuh",
                                      "Belayar (leave the port)", "map: Laut Dalam", "Pancing di sini",
                                      "bait: Kepala Ayam", "Mula memancing", "fishing again")]
    want = ["Tutup (setup panel)", "back arrow (leave the fishing screen)", "Balik ke laut", "map: Pelabuhan Kuala Pusaka",
            "Masuk pelabuhan", "Jual semua", "Isi penuh", "Belayar (leave the port)", "map: Laut Dalam",
            "Pancing di sini", "bait: Kepala Ayam", "Mula memancing", "fishing again"]
    ok = (why is None and order == want and not game.wrong and game.screen == "line" and game.bought["kepala"] == 10
          and game.sold and game.fuel and bot.trips == 1)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait run            out of bait -> port -> back: bought {game.bought}, trips={bot.trips}, "
          f"wrong={game.wrong}, stop={why}")
    if not ok:
        print("     steps:", order)
    game = FakeNoBait(sells=False)                         # still no bait after the port: hand over, do not go round again
    bot, act, logs, why = run_trip(game, Config(buy_bait_pcs=60), seconds=200.0)
    ok = why is not None and "no Kepala Ayam or Kembung Hidup" in why and logs.count("Masuk pelabuhan") == 1
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait run            no bait at the port either: one visit, stop={why and why[:40]!r}")
    # the panel was closed without a bait, so the bare hook just hangs there: a silent line sends
    # the bot for bait once; silent again afterwards (no bite in between) is for the player
    game = FakeNoBait(screen="line_empty")
    # (no spot chosen, so the bot does not first go and look at the sea map where it is)
    bot, act, logs, why = run_trip(game, Config(buy_bait_pcs=60, wait_timeout_s=6.0, spot=""), seconds=200.0)
    ok = (why is not None and "no bite" in why and not game.wrong and game.bought["kepala"] == 10 and bot.trips == 1
          and logs.count("back arrow (leave the fishing screen)") == 1 and logs.count("fishing again") == 1)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait run            silent line -> port once: bought {game.bought}, trips={bot.trips}, "
          f"wrong={game.wrong}, stop={why and why[:30]!r}")
    for cfg in (Config(buy_bait_pcs=0), Config(buy_bait_pcs=60, sell_when_full=False)):   # switched off: as before
        game = FakeNoBait()
        bot, act, logs, why = run_trip(game, cfg, seconds=60.0)
        ok = why is not None and "Tutup (setup panel)" not in logs
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} bait run            buy_bait_pcs={cfg.buy_bait_pcs} sell_when_full={cfg.sell_when_full}: "
              f"no trip, stop={why and why[:40]!r}")
    return bad


def spot_script():
    """The chosen fishing spot: the sea map's header names where the boat is, the big map takes it there."""
    import json
    import tempfile
    import autofish
    from bot import SPOTS, Config, spot_depths, spot_point
    bad = 0
    names = {}                                             # sea map picture -> the spot its header names
    for key in vision.SPOT_KEYS:
        names["spot_" + key] = key
    names.update(trip_sea_spot="laut_dalam", trip_sea_spot_night="laut_dalam", trip_sea_port=None, trip_sea_sailing=None)
    got = {n: (vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{n}.png").convert("RGB"))).ui or {}).get("spot", "-")
           for n in names}
    ok = got == names and set(SPOTS) <= set(vision.SPOT_KEYS)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot names          {len(names)} sea map pictures"
          + ("" if ok else f": {[(n, got[n]) for n in names if got[n] != names[n]]}"))

    def game_at(where, screen="line_empty"):
        game = FakeNoBait(screen=screen)
        game.where, game.bought["kepala"] = where, 1       # there is bait: the setup panel lists Kepala Ayam
        return game

    steps = ("back arrow (leave the fishing screen)", "Balik ke laut", "open the sea map", "Pancing di sini",
             "Mula memancing", "fishing again", "Masuk pelabuhan")
    # just started on the fishing screen: a look at the sea map, the header names the chosen spot, straight back in
    game = game_at("laut_dalam")
    bot, act, logs, why = run_trip(game, Config(), 40.0)
    order = [m for m in logs if m in steps or m.startswith("map:")]
    ok = (why is None and not game.wrong and bot.at_spot == "laut_dalam" and bot.trips == 0 and game.screen == "line"
          and order == ["back arrow (leave the fishing screen)", "Balik ke laut", "Pancing di sini", "Mula memancing",
                        "fishing again"])
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                started at the chosen spot: {order}, stop={why!r}")
    # another spot is chosen: over the big map to that one, not by way of the port
    for key in SPOTS:
        if key == "laut_dalam":
            continue
        game = game_at("laut_dalam")
        bot, act, logs, why = run_trip(game, Config(spot=key), 60.0)
        order = [m for m in logs if m in steps or m.startswith("map:")]
        ok = (why is None and not game.wrong and game.where == key and bot.at_spot == key and game.screen == "line"
              and order == ["back arrow (leave the fishing screen)", "Balik ke laut", "open the sea map",
                            f"map: {SPOTS[key][0]}", "Pancing di sini", "Mula memancing", "fishing again"])
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} spot                Laut Dalam -> {SPOTS[key][0]}: boat at {game.where}, stop={why!r}")
        if not ok:
            print("     steps:", order, game.wrong)
    # the dropdown is changed while the bot fishes: the same move, from where it knows it is
    game = game_at("pulau_pusaka")
    cfg = Config(spot="pulau_pusaka")
    bot, act, logs, why = run_trip(game, cfg, 40.0)
    ok = why is None and game.screen == "line" and bot.at_spot == "pulau_pusaka" and "open the sea map" not in logs
    game.go("line_empty", 0.0)
    cfg.spot, t, seen = "kelong_pak_mail", 100.0, len(act.clicks)
    while t < 160.0:
        bot.tick(game.reading(t), t)
        for xy in act.clicks[seen:]:
            game.click(xy, t)
        seen = len(act.clicks)
        t += 0.03
    ok = ok and game.where == "kelong_pak_mail" and game.screen == "line" and "off to Kelong Pak Mail" in logs \
        and "map: Kelong Pak Mail" in logs and not game.wrong
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                changed while fishing: boat at {game.where}")
    # full basket at another spot than Laut Dalam: the way back from the port ends at that spot
    game = FakeTrip(where="pantai_pasir")
    bot, act, logs, why = run_trip(game, Config(spot="pantai_pasir"))
    ok = why is None and not game.wrong and game.where == "pantai_pasir" and bot.trips == 1 and "map: Pantai Pasir" in logs \
        and game.screen == "line"
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                port run from Pantai Pasir and back: boat at {game.where}, stop={why!r}")
    # the boat ends up next door every time (Hutan Bakau lies between two of the spots): three tries, then the player
    game = game_at("laut_dalam")
    game.lands = "hutan_bakau"
    bot, act, logs, why = run_trip(game, Config(spot="muara_kuala_pusaka"), 200.0)
    ok = why is not None and "does not get to Muara Kuala Pusaka" in why and logs.count("map: Muara Kuala Pusaka") == 3 \
        and "Pancing di sini" not in logs
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                never arrives: {logs.count('map: Muara Kuala Pusaka')} tries, stop={why and why[:44]!r}")
    # no spot chosen ("wherever the boat is"): the bot stays on the fishing screen it finds, and after
    # the port it sails to the player's own map point - or to Laut Dalam - and fishes at whatever is there
    game = game_at("sungai_pusaka")
    bot, act, logs, why = run_trip(game, Config(spot="", wait_timeout_s=900), 20.0)
    ok = why is None and not act.clicks and game.screen == "line_empty"
    game = FakeTrip(where="sungai_pusaka")
    bot, act, logs, why = run_trip(game, Config(spot="", spot_xy=list(SPOTS["sungai_pusaka"][1])))
    ok = ok and why is None and not game.wrong and "map: the fishing spot" in logs and game.where == "sungai_pusaka" \
        and game.screen == "line" and spot_point(Config(spot="")) == SPOTS["laut_dalam"][1]
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                none chosen: stays put, sails back to its own map point, stop={why!r}")
    # each spot has its depths; what the player typed for one wins over the defaults; old settings files
    cfg = Config(spot_depths={"unjam_tok_wan": [24, 20]})
    ok = spot_depths(cfg, "laut_dalam") == (60.0, 41.0) and spot_depths(cfg, "unjam_tok_wan") == (24.0, 20.0) \
        and all(0 < v[3] < v[2] for v in SPOTS.values())
    keep = autofish.CONFIG_PATH
    try:
        with tempfile.TemporaryDirectory() as d:
            autofish.CONFIG_PATH = Path(d) / "config.json"
            for old, want in (({"seabed_m": 60.0, "target_depth_m": 41.0}, ("laut_dalam", None)),
                              ({"seabed_m": 60.0, "target_depth_m": 35.0}, ("laut_dalam", {"laut_dalam": [60.0, 35.0]})),
                              ({"spot_xy": [0.3, 0.4], "seabed_m": 20.0}, ("", None)),
                              ({"spot": "kelong_pak_mail", "seabed_m": 9.0}, ("kelong_pak_mail", None)),
                              ({"spot": "atlantis"}, ("", None))):
                autofish.CONFIG_PATH.write_text(json.dumps(old), encoding="utf-8")
                c = autofish.load_config()
                ok = ok and (c.spot, c.spot_depths) == want
    finally:
        autofish.CONFIG_PATH = keep
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} spot                depths per spot, settings from older versions")
    return bad


def bait_change_script():
    """Another bait is chosen in the control window while the bot fishes: tackle card -> setup panel -> that bait."""
    from bot import Bot, Config, Stop
    from vision import Reading
    bad = 0
    r = vision.analyze(np.asarray(Image.open(HERE / "samples" / "trip_line_nobait.png").convert("RGB")))
    ok = r.state == "LINE" and abs(r.tackle_xy[0] - 177) < 6 and abs(r.tackle_xy[1] - 841) < 6
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} trip_line_nobait   want=LINE with the tackle card  got: {r.state} {r.tackle_xy}")

    def play(game, cfg, change, seconds=60.0, first=10.0):
        """The bot fishes for a while, then the control window changes something (change(cfg))."""
        act, logs, why, t, seen = FakeActions(), [], None, 0.0, 0
        bot = Bot(cfg, act, log=logs.append)
        bot.reset(0.0)
        try:
            while t < first + seconds:
                if change and t >= first:
                    change(cfg)
                    change, mark = None, len(act.clicks)
                bot.tick(game.reading(t), t)
                for xy in act.clicks[seen:]:
                    game.click(xy, t)
                seen = len(act.clicks)
                t += 0.03
        except Stop as e:
            why = str(e)
        return bot, act, logs, why, mark

    steps = ("tackle card (open the setup panel)", "Tutup (setup panel)", "back arrow (leave the fishing screen)",
             "Masuk pelabuhan", "Mula memancing", "fishing again")
    # the new bait is on the list: no sailing, three clicks
    game = FakeNoBait(screen="line_empty")
    game.bought.update(kepala=1, cacing=1)
    bot, act, logs, why, mark = play(game, Config(spot="", bait="kepala", wait_timeout_s=900),
                                     lambda c: setattr(c, "bait", "cacing"))
    order = [m for m in logs if m in steps or m.startswith(("bait:", "bait changed"))]
    ok = (why is None and not game.wrong and mark == 0 and game.bait_on == "cacing" and game.screen == "line"
          and order == ["bait changed to Cacing Laut - opening the setup panel", "tackle card (open the setup panel)",
                        "bait: Cacing Laut", "Mula memancing", "fishing again"] and bot.bait_cfg == "cacing")
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait change         Kepala Ayam -> Cacing Laut while fishing: on the hook {game.bait_on}, stop={why!r}")
    if not ok:
        print("     steps:", order, game.wrong)
    # the same bait again, the second choice, "leave as it is": nothing to do
    for change in (lambda c: setattr(c, "bait", "kepala"), lambda c: setattr(c, "bait_backup", "cacing"),
                   lambda c: setattr(c, "bait", "")):
        game = FakeNoBait(screen="line_empty")
        game.bought.update(kepala=1, cacing=1)
        bot, act, logs, why, mark = play(game, Config(spot="", bait="kepala", wait_timeout_s=900), change, 20.0)
        ok = why is None and not act.clicks and game.screen == "line_empty"
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} bait change         nothing to change: {len(act.clicks)} clicks")
    # none of the new bait on board: the panel is closed again and the bot goes and buys it
    game = FakeNoBait(screen="line_empty")
    game.bought.update(kepala=1)
    bot, act, logs, why, mark = play(game, Config(spot="", bait="kepala", bait_backup="", buy_bait_pcs=60, wait_timeout_s=900),
                                     lambda c: setattr(c, "bait", "cacing"), 200.0)
    order = [m for m in logs if m in steps or m.startswith(("bait:", "bait changed"))]
    ok = (why is None and not game.wrong and game.bait_on == "cacing" and game.bought.get("cacing") == 4 and bot.trips == 1
          and game.screen == "line" and order[:4] == ["bait changed to Cacing Laut - opening the setup panel",
                                                      "tackle card (open the setup panel)", "Tutup (setup panel)",
                                                      "back arrow (leave the fishing screen)"])
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait change         new bait not on board -> bought at the port: {game.bought}, stop={why!r}")
    if not ok:
        print("     steps:", order, game.wrong)
    # a bite just as the bot reaches for the tackle card: the fish first, the bait after it
    act, logs = FakeActions(), []
    cfg = Config(spot="", bait="kepala", wait_timeout_s=900)
    bot = Bot(cfg, act, log=logs.append)
    bot.reset(0.0)
    line = Reading("LINE", marker_y=0.5, back_xy=(42, 42), tackle_xy=(177, 841))
    t = 0.0
    for reading, n in ((line, 100), (None, 0), (line, 5), (Reading("SENTAP", marker_y=0.5), 5), (line, 100)):
        if reading is None:
            cfg.bait = "cacing"
        for _ in range(n):
            bot.tick(reading, t)
            t += 0.03
    ok = act.clicks[-1:] == [(177, 841)] and logs.count("bait changed to Cacing Laut - opening the setup panel") == 2 \
        and "strike" in logs
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} bait change         a bite in between: {logs.count('strike')} strike, {len(act.clicks)} click(s) on the tackle card")
    return bad


START_FRAMES = [   # sample -> step and the button to click, in px (1620 x 911); None = not one of the start screens
    ("start_title", ("title", (810, 598))),
    ("start_news", ("news", (780, 818))),
    ("start_news2", ("news", (780, 658))),
    ("start_news3", ("news", (745, 825))),           # 2026-12-15: the gold button sells ("Ke Butik Pekan"): "Nanti" beside it
    ("start_pergi2", ("menu", (1044, 236))),
    ("start_town", ("town", (1564, 854))),
    ("start_town2", ("town", (1564, 854))),          # another corner of the town: an icon sits where the depth gauge's marker does
    ("start_pergi", ("menu", (1044, 236))),
    ("start_jeti", ("jetty", (668, 710))),
    ("start_memancing", ("jetty", (668, 710))),
    ("start_jeti2", ("jetty", (668, 615))),           # v0.6.380: more events on the dialog, its first button sits higher
    ("start_jeti3", ("jetty", (672, 640))),           # 2026-12-12: "Kapal persiaran" added, the buttons some 5 % bigger
    ("start_jeti4", ("jetty", (672, 638))),           # 2026-12-14: an event has the gold button, "Turun laut naik bot" is teal
    ("start_ship", ("ship", (70, 45))),               # the cruise ship's deck: "< Jeti" leads back to the jetty
    ("start_saves", ("saves", (598, 570))),         # "Ada dua simpanan", and the game says the two are the same
    ("start_cari", ("search", (643, 148))),          # the search panel, "Ah Seng" typed: the row of his shop
]


def restart_script():
    """The game reloads (an update, a new window): title screen -> town -> menu -> jetty -> sea -> the spot."""
    from bot import Config
    bad = 0
    for name, (step, (x, y)) in START_FRAMES:
        frame = np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB"))
        got = [vision.analyze(frame, travel=travel) for travel in (False, True)]
        ok = all(r.state == "START" and r.ui["step"] == step and abs(r.ui["go"][0] - x) < 6 and abs(r.ui["go"][1] - y) < 6
                 for r in got)
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} want=START {step}  got: {got[0].state} {got[0].ui}")
    n = 0
    for p in sorted((HERE / "samples").glob("*.*")):       # nothing else may look like one of them
        # (town_tip is the town itself, Pergi in sight behind a tip card - the notice is read first)
        if p.suffix in (".png", ".jpg") and not p.name.startswith(("start_", "town_tip")):
            n += 1
            if vision.find_start(np.asarray(Image.open(p).convert("RGB"))) is not None:
                bad += 1
                print(f"FAIL {p.name}: read as a start screen")
    print(f"ok   start screens       none among the {n} other pictures")
    # "Ada dua simpanan" is only passed when the game says the saves are the same and their lines look alike
    f0 = np.asarray(Image.open(HERE / "samples" / "start_saves.png").convert("RGB"))
    for what, (y0, y1, x0, x1), (sy, sx) in (("the online save shows another amount", (427, 443, 880, 930), (427, 1000)),
                                             ("no sentence that they are the same", (481, 502, 526, 700), (505, 526))):
        f = f0.copy()
        f[y0:y1, x0:x1] = f0[sy:sy + y1 - y0, sx:sx + x1 - x0]
        got = vision.find_start(f)
        bad += got is not None
        print(f"{'ok  ' if got is None else 'FAIL'} two saves           {what}: left to the player ({got})")

    clicks = ["saves (saves)", "title (title)", "news (news)", "town (town)", "menu (menu)", "jetty (jetty)", "open the sea map",
              "Pancing di sini", "Mula memancing", "fishing again"]
    for first in ("title", "news", "saves"):               # with and without the "what's new" / "two saves" notice
        game = FakeTrip(first, tile_on=True, bait_on="kepala")
        bot, act, logs, why = run_trip(game, Config(), 80.0)
        order = [m for m in logs if m in clicks or m.startswith("map:")]
        want = [f"{first} ({first})"] + ["title (title)"] * (first == "saves") + ["town (town)", "menu (menu)", "jetty (jetty)", "open the sea map", "map: Laut Dalam",
                "Pancing di sini", "Mula memancing", "fishing again"]
        ok = why is None and not game.wrong and order == want and game.where == "laut_dalam" and game.screen == "line" \
            and bot.trips == 0 and "the game was restarted - back out to sea" in logs
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} restart             from the {first} screen to Laut Dalam: {len(act.clicks)} clicks, stop={why!r}")
        if not ok:
            print("     steps:", order, game.wrong)
    # in the middle of fishing: the page reloads, the bot finds its way back to the spot it was told
    game = FakeTrip("at_spot", tile_on=True, bait_on="kepala", where="unjam_tok_wan")
    cfg = Config(spot="unjam_tok_wan")
    bot, act, logs, why = run_trip(game, cfg, 20.0)
    ok = why is None and game.screen == "line"
    game.go("title", 0.0)
    t, seen = 100.0, len(act.clicks)
    while t < 180.0:
        bot.tick(game.reading(t), t)
        for xy in act.clicks[seen:]:
            game.click(xy, t)
        seen = len(act.clicks)
        t += 0.03
    ok = ok and game.screen == "line" and game.where == "unjam_tok_wan" and "map: Unjam Tok Wan" in logs and not game.wrong
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} restart             reload while fishing at Unjam Tok Wan: boat at {game.where}")
    # no spot chosen: not the jetty the boat starts from, but the map point of old (Laut Dalam)
    game = FakeTrip("title", tile_on=True, bait_on="kepala")
    bot, act, logs, why = run_trip(game, Config(spot=""), 80.0)
    ok = why is None and not game.wrong and "map: the fishing spot" in logs and game.where == "laut_dalam" and game.screen == "line"
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} restart             no spot chosen: boat at {game.where}, stop={why!r}")
    # the menu has no "Memancing" on it (the game changed it): wait, then hand over - no blind click
    game = FakeTrip("title", tile_on=True, bait_on="kepala")
    game.hidden = "menu"
    bot, act, logs, why = run_trip(game, Config(trip_timeout_s=20.0), 80.0)
    ok = why is not None and "stuck" in why and game.screen == "menu" and len(act.clicks) == 2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} restart             no Memancing on the menu: {len(act.clicks)} clicks, stop={why and why[:50]!r}")
    # port runs switched off: the bot does not travel at all, so it does not click here either
    game = FakeTrip("title")
    bot, act, logs, why = run_trip(game, Config(sell_when_full=False, unknown_timeout_s=5.0), 20.0)
    ok = why is not None and not act.clicks
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} restart             port runs off: no click, stop={why and why[:40]!r}")
    return bad


PROTECTED_FRAMES = [   # sample -> step, button centre in px (1620 x 911)
    ("protected_step1", "cut", (1411, 549)),
    ("protected_step2", "hold", (1411, 549)),
    ("protected_holding", "hold", (1411, 549)),      # three quarters filled: still the same button
    ("protected_saved", "done", (1488, 858)),
]


def protected_script():
    """A protected animal (turtle) on the hook: cut the line, hold the release button, close the card."""
    from bot import Bot, Config, Stop
    from vision import Reading

    bad = 0
    for name, step, (x, y) in PROTECTED_FRAMES:
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")))
        ok = r.state == "PROTECTED" and r.ui["step"] == step and abs(r.ui["xy"][0] - x) < 6 and abs(r.ui["xy"][1] - y) < 6
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} want=PROTECTED {step}  got: {r.state} {r.ui}")
    r = vision.analyze(np.asarray(Image.open(HERE / "samples" / "protected_swim.png").convert("RGB")))
    ok = r.state == "UNKNOWN"                          # the animal swimming off: nothing to press
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} protected_swim     want=UNKNOWN  got: {r.state}")
    for f in sorted((HERE / "samples").glob("*.*")):   # no other screen has such a button
        if f.stem.startswith("protected") or f.suffix not in (".png", ".jpg"):
            continue
        img = np.asarray(Image.open(f).convert("RGB"))
        got = vision.find_protected(img) if img.shape[1] >= 1000 else None
        if got is not None:
            bad += 1
            print(f"FAIL {f.stem:18s} read as a protected-animal panel: {got}")

    CUT, DONE = (1411, 549), (1488, 858)

    def run(fill_s, settings=None, seconds=30.0):
        """The game: a fight ends with the turtle panel; the hold button takes fill_s to fill."""
        act, logs = FakeActions(), []
        bot = Bot(Config(pump_every_s=0, **(settings or {})), act, log=logs.append)
        bot.reset(0.0)
        t, why, screen, since = 0.0, None, "fight", 0.0
        try:
            while t < seconds:
                act.now = t
                if screen == "fight" and t >= 0.5:
                    screen, since = "cut", t
                elif screen == "cut" and CUT in act.clicks:
                    screen, since = "hold", t
                elif screen == "hold" and act.pressed and t - act.pressed[2] >= fill_s:
                    screen, since = "swim", t
                elif screen == "swim" and t - since >= 3.0:
                    screen, since = "done", t
                elif screen == "done" and DONE in act.clicks:
                    screen, since = "line", t
                r = {"fight": lambda: Reading("FIGHT", zone="sweet", tension=0.3),
                     "cut": lambda: Reading("PROTECTED", ui={"step": "cut", "xy": CUT}),
                     "hold": lambda: Reading("PROTECTED", ui={"step": "hold", "xy": CUT}),
                     "swim": lambda: Reading("UNKNOWN"),
                     "done": lambda: Reading("PROTECTED", ui={"step": "done", "xy": DONE}),
                     "line": lambda: Reading("LINE", marker_y=0.25)}[screen]()
                bot.tick(r, t)
                t += 0.03
        except Stop as e:
            why = str(e)
        return bot, act, logs, why, screen

    for settings in ({}, dict(keep_min_dinar=0, release_small=False)):
        bot, act, logs, why, screen = run(1.5, settings)
        held = [round(b - a, 1) for _, _, a, b in act.presses]
        ok = (why is None and screen == "line" and act.clicks == [CUT, DONE] and len(act.presses) == 1
              and act.presses[0][:2] == CUT and 1.5 <= held[0] <= 2.2 and act.pressed is None
              and (bot.saved, bot.catches, bot.released) == (1, 0, 0)
              and act.events[-1] in ("hold", "release") and act.events[-2:] != ["unpress", "release"])   # the line goes down again
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} protected animal   {settings}: clicks {act.clicks}, held {held} s, "
              f"saved={bot.saved} catches={bot.catches} end={screen} stop={why}")
    bot, act, logs, why, screen = run(99.0, seconds=60.0)   # a button that never fills: let go, try again, then hand over
    held = [round(b - a, 1) for _, _, a, b in act.presses]
    ok = why is not None and "Tahan untuk lepaskan" in why and len(held) == 3 and all(7.9 <= h <= 8.2 for h in held) \
        and act.pressed is None
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} protected animal   button never fills: held {held} s, stop={why and why[:60]!r}")
    return bad


def technique_script():
    """The fishing techniques: what vision makes of their screens, and what the bot does on them."""
    from bot import Bot, Config, Stop
    from vision import Reading

    bad = 0

    def check(what, ok, got):
        nonlocal bad
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} technique           {what}: {got}")

    # ---- vision: the fishing screen of each technique, and the tiles on the setup panel
    frames = {
        "trip_line_nobait": ("LINE", dict(tech="dasar", action=None)),
        "tech_jigging": ("LINE", dict(tech="jigging", jig=None)),
        "tech_jig_bar": ("LINE", dict(tech="jigging", jig=(823.5, 766, 857))),
        "tech_apollo": ("LINE", dict(tech="apollo", action=None)),
        "tech_apollo_hooked": ("LINE", dict(tech="apollo", action="gulung")),
        "tech_tunda": ("WAIT", dict(tech="tunda", grab=None)),
        "tech_tunda_sambar": ("WAIT", dict(tech="tunda", grab=((1016.5, 798.0), "sambar"))),
        "tech_tunda_burung": ("WAIT", dict(tech="tunda", grab=((1016.5, 798.0), "kejar"))),
        "tech_pelampung": ("WAIT", dict(tech="pelampung", action="lontar", ring=None)),
        "tech_pel_ring_wait": ("WAIT", dict(tech="pelampung", action="sentap", ring="wait")),
        "tech_pel_ring_now": ("WAIT", dict(tech="pelampung", action="sentap", ring="now")),
        "tech_lontar": ("WAIT", dict(tech="lontar", action=None, aim=None, stage=(1620, 911))),
        "tech_lontar_reel": ("WAIT", dict(tech="lontar", action="gulung", aim=None)),
        "tech_lontar_aim_good": ("WAIT", dict(tech="lontar", aim=((805.0, 331.0), "good"))),
        "tech_lontar_aim_far": ("WAIT", dict(tech="lontar", aim=((805.0, 271.0), "far"))),
        # a fish swims after the lure: the hint pill names the style the game sees; Abang Jo's line after
        # it turned away names the one it wanted
        "tech_lontar_ekor_diam": ("WAIT", dict(tech="lontar", action="gulung", follow="diam", tip=None)),
        "tech_lontar_ekor_sentak": ("WAIT", dict(tech="lontar", action="gulung", follow="sentak", tip=None)),
        "tech_lontar_ekor_perlahan": ("WAIT", dict(tech="lontar", action="gulung", follow="perlahan", tip=None)),
        "tech_lontar_ekor_inset": ("WAIT", dict(tech="lontar", action="gulung", follow="diam", tip=None)),
        "tech_lontar_tip_sentak": ("WAIT", dict(tech="lontar", action="gulung", follow=None, tip="sentak")),
        "tech_lontar_tip_laju": ("WAIT", dict(tech="lontar", action="gulung", follow=None, tip="laju", lure=None)),
        # the frog lure on the tackle card (its hints and Abang Jo's lines are other ones)
        "tech_lontar_katak": ("WAIT", dict(tech="lontar", action="gulung", follow=None, tip=None, lure="katak")),
        "tech_lontar_katak_idle": ("WAIT", dict(tech="lontar", action="gulung", follow=None, tip=None, lure="katak")),
    }
    for name, (state, want) in frames.items():
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")))
        got = {k: getattr(r, k) for k in want}
        check(f"{name} is {state} {want}", r.state == state and got == want, f"{r.state} {got}")
    r = vision.analyze(np.asarray(Image.open(HERE / "samples" / "tech_apollo_multi.png").convert("RGB")))
    check("the list of fish that came up together", r.state == "MULTI" and len(r.ui["peti"]) == 3
          and abs(r.ui["done"][0] - 1213) < 4, f"{r.state} {r.ui}")
    for name, pick, baits in (("tech_setup_tunda", "tunda", ["tamban"]), ("tech_setup_apollo", "apollo", []),
                              ("tech_setup_pelampung", "pelampung", ["cacing", "kelapa", "roti", "udang_hidup", "udang_kecil"]),
                              ("tech_setup_lontar", "lontar", [])):
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")), travel=True)
        ui = r.ui or {}
        # Lontar is greyed out ("260 Dinar") in the pictures taken before the Casting rod was bought
        tiles = sorted(k for k in vision.TECH_KEYS if k != "lontar" or pick == "lontar")
        ok = r.state == "SETUP" and sorted(ui["tiles"]) == tiles and ui.get("tile_pick") == pick \
            and sorted(ui["bait"]) == baits
        check(f"{name}: {len(tiles)} tiles, {pick} chosen, baits {baits}", ok,
              f"{r.state} tiles={sorted(ui.get('tiles', {}))} pick={ui.get('tile_pick')} baits={sorted(ui.get('bait', {}))}")

    # ---- bot: one technique at a time, fed with readings
    def play(cfg_kw, steps):
        """steps: [(seconds, reading_fn(now))]  ->  (events, bot, stop)"""
        act = FakeActions()
        logs = []
        bot = Bot(Config(spot="", pump_every_s=0, keep_min_dinar=0, **cfg_kw), act, log=logs.append)
        bot.reset(0.0)
        now, stop = 0.0, None
        try:
            for seconds, fn in steps:
                end = now + seconds
                while now < end:
                    act.now = now
                    bot.tick(fn(now), now)
                    now += 0.03
        except Stop as e:
            stop = str(e)
        return act, bot, stop, logs

    XY = dict(back_xy=(42, 42), tackle_xy=(177, 841))

    def bar(now):                                      # the cursor crosses the bar every 1.25 s, as in the game
        return (632 + 283.0 * (now % 1.25), 766, 857)

    # Jigging: hold until the bar shows, one tap per sweep inside the green, S when the jig has climbed
    act, bot, stop, logs = play(dict(technique="jigging"), [
        (2.0, lambda now: Reading("LINE", marker_y=0.25 + 0.2 * now, tech="jigging", **XY)),
        (5.0, lambda now: Reading("LINE", marker_y=0.69, tech="jigging", jig=bar(now), **XY)),
        (0.3, lambda now: Reading("LINE", marker_y=0.55, tech="jigging", jig=bar(now), **XY)),
        (2.0, lambda now: Reading("LINE", marker_y=0.69, tech="jigging", **XY)),      # going down again: hands off
        (0.3, lambda now: Reading("SENTAP", marker_y=0.69)),
    ])
    ev = act.events
    ok = ev[:2] == ["hold", "release"] and ev[2:-2] in (["tap"] * 4, ["tap"] * 5) and ev[-2:] == ["key:S", "tap"] \
        and stop is None
    check("jigging: lower, a tap per sweep for 5 s, S, strike", ok, " ".join(ev))
    # ... and every one of those taps fell inside the green zone
    act = FakeActions()
    bot = Bot(Config(spot="", technique="jigging"), act, log=lambda m: None)
    bot.reset(0.0)
    hits, now = [], 0.0
    while now < 8.0:
        n = len(act.events)
        bot.tick(Reading("LINE", marker_y=0.69, tech="jigging", jig=bar(now), **XY), now)
        if act.events[n:] == ["tap"]:
            hits.append(632 + 283.0 * ((now + 0.04) % 1.25))      # where the cursor is when the key lands
        now += 0.045
    check("jigging: taps land in the green", len(hits) >= 5 and all(766 <= x <= 857 for x in hits),
          " ".join(f"{x:.0f}" for x in hits))

    # Apollo: lower to the depth, wait apollo_wait_s after the first fish, hold to reel, "Siap" on the list
    ui = {"done": (1213, 552), "peti": [(1539, 381), (1539, 436), (1539, 491)]}
    act, bot, stop, logs = play(dict(technique="apollo", target_depth_m=16, seabed_m=25, apollo_wait_s=3.0), [
        (3.0, lambda now: Reading("LINE", marker_y=min(0.531, 0.25 + 0.2 * now), tech="apollo", **XY)),
        (2.0, lambda now: Reading("LINE", marker_y=0.531, tech="apollo", **XY)),
        (2.9, lambda now: Reading("LINE", marker_y=0.531, tech="apollo", action="gulung", **XY)),
        (0.5, lambda now: Reading("LINE", marker_y=0.531, tech="apollo", action="gulung", **XY)),
        (1.0, lambda now: Reading("FIGHT", zone="sweet", tension=0.3)),
        (1.5, lambda now: Reading("UNKNOWN")),
        (1.5, lambda now: Reading("MULTI", ui=ui)),
        (0.5, lambda now: Reading("LINE", marker_y=0.25, tech="apollo", **XY)),
    ])
    ev = [e for e in act.events]
    ok = ev[:3] == ["hold", "release", "hold"] and ev.count("click") == 1 and act.clicks[0] == (1213, 552) \
        and bot.catches == 3 and stop is None and "reeling the Apollo rig in" in logs
    check("apollo: lower, wait for more fish, reel, Siap -> 3 catches", ok, f"{' '.join(ev)} catches={bot.catches} stop={stop}")

    # Tunda: "Kejar burung!" and "SAMBAR JORAN!" are clicked; with chase_birds off only the second
    for birds in (True, False):
        act, bot, stop, logs = play(dict(technique="tunda", chase_birds=birds), [
            (2.0, lambda now: Reading("WAIT", tech="tunda", **XY)),
            (0.3, lambda now: Reading("WAIT", tech="tunda", grab=((1016, 798), "kejar"), **XY)),
            (2.0, lambda now: Reading("WAIT", tech="tunda", **XY)),
            (0.3, lambda now: Reading("WAIT", tech="tunda", grab=((1016, 798), "sambar"), **XY)),
            (0.5, lambda now: Reading("FIGHT", zone="sweet", tension=0.3)),
        ])
        ok = act.events == ["click"] * (1 + birds) + ["hold"] and stop is None
        check(f"tunda: {'birds, then ' if birds else 'no birds, only '}the rod", ok, " ".join(act.events))

    # Pelampung: cast on "LONTAR", hands off while the ring is orange, one tap when it is green
    act, bot, stop, logs = play(dict(technique="pelampung"), [
        (1.5, lambda now: Reading("WAIT", tech="pelampung", action="lontar", **XY)),
        (3.0, lambda now: Reading("WAIT", tech="pelampung", **XY)),
        (0.6, lambda now: Reading("WAIT", tech="pelampung", action="sentap", ring="wait", **XY)),
        (0.3, lambda now: Reading("WAIT", tech="pelampung", action="sentap", ring="now", **XY)),
        (0.5, lambda now: Reading("FIGHT", zone="sweet", tension=0.3)),
    ])
    check("pelampung: cast, strike on the green ring", act.events == ["tap", "tap", "hold"] and stop is None
          and logs.count("casting the float") == 1, " ".join(act.events))

    # Lontar: the mouse is pulled back until the aim ring is green, let go, Space held to reel the lure
    # in; back at the boat without a fish: cast again, straight at what was green last time
    AT = (810.0, 0.44 * 911)

    def casting(green, takes=True):
        """A little game of Lontar. green: the pull (dx, dy) whose ring is green, or None;
        takes: False = the press is ignored (no ring ever)."""
        st = {"phase": "ready", "t": 0.0, "reel": 0.0, "casts": 0}

        def game(now, act):
            pulled = None if act.at is None else (round(act.at[0] - AT[0]), round(act.at[1] - AT[1]))
            if st["phase"] == "ready" and act.pressed is not None:
                st["phase"] = "aim"
            if st["phase"] == "aim":
                if act.pressed is None:
                    st.update(phase="fly" if takes and act.drops[-1] != AT else "ready", t=now)
                    return Reading("WAIT", tech="lontar", stage=(1620, 911), **XY)
                aim = None
                if takes and pulled != (0, 0):
                    aim = ((AT[0] + 0.7 * pulled[0], 330.0), "good" if pulled == green else "far")
                return Reading("WAIT", tech="lontar", aim=aim, stage=(1620, 911), **XY)
            if st["phase"] == "fly":
                if now - st["t"] > 1.4:
                    st.update(phase="out", reel=0.0, casts=st["casts"] + 1)
                return Reading("WAIT", tech="lontar", stage=(1620, 911), **XY)
            if st["phase"] == "out":
                st["reel"] += 0.03 if act.held else 0.0
                if st["casts"] >= 2 and st["reel"] > 2.0:
                    st["phase"] = "fight"
                elif st["reel"] > 6.5:
                    st["phase"] = "ready"
                return Reading("WAIT", tech="lontar", action="gulung", stage=(1620, 911), **XY)
            if st["phase"] == "fight":
                return Reading("FIGHT", zone="sweet", tension=0.3)
            return Reading("WAIT", tech="lontar", stage=(1620, 911), **XY)

        act, logs = FakeActions(), []
        bot = Bot(Config(spot="", technique="lontar", pump_every_s=0), act, log=logs.append)
        bot.reset(0.0)
        now, stop = 0.0, None
        try:
            while now < 40.0 and st["phase"] != "fight":
                act.now = now
                bot.tick(game(now, act), now)
                now += 0.03
            for _ in range(10):
                now += 0.03
                bot.tick(game(now, act), now)
        except Stop as e:
            stop = str(e)
        return act, bot, stop, logs, st

    act, bot, stop, logs, st = casting((200, 200))
    spot = (AT[0] + 200, AT[1] + 200)
    drags = [seg.count("drag") for seg in " ".join(e for e in act.events if e in ("press", "drag")).split("press")[1:]]
    ok = stop is None and st["phase"] == "fight" and act.drops == [spot, spot] and drags == [2, 1] \
        and logs.count("cast at the fish structure") == 2 and bot.fights == 1 and act.pressed is None
    check("lontar: pull until the ring is green, cast, reel, cast again at the same place, fight", ok,
          f"drops={act.drops} drags per cast={drags} fights={bot.fights} stop={stop}")
    act, bot, stop, logs, st = casting(None)
    first = (AT[0] + Bot.LONTAR_PULLS[0][0], AT[1] + Bot.LONTAR_PULLS[0][1])
    ok = stop is None and act.drops[:1] == [first] and logs[:1] == ["cast (no spot found where the ring turns green)"]
    check("lontar: no green anywhere -> cast with the first pull", ok, f"drops={act.drops[:2]} logs={logs[:2]} stop={stop}")
    act, bot, stop, logs, st = casting((200, 200), takes=False)
    ok = stop is not None and "no aim ring" in stop and all(d == AT for d in act.drops) and len(act.drops) == 5 \
        and act.pressed is None
    check("lontar: the press is not taken -> back to the start, let go, again; stop after 5", ok,
          f"drops={len(act.drops)} stop={stop and stop[:50]!r}")

    # Lontar, reeling the lure in: the game's own rule for a fish that swims after it (see Bot._lure)
    def luring(style, likes, at=3.0, dist=24.0, drop_at=None, lure=None):
        """The lure is out and Space reels it in; `at` seconds on a fish that likes `likes` follows it
        (None: no fish). drop_at: the game lets the key go by itself then (a click on its window).
        lure="katak": the frog, judged by its hops and rests whatever the fish likes.
        -> (how it went: "fight" / "turned" / "missed" / "home", stop, logs)"""
        st = {"log": [], "d": dist, "fish": None, "end": None, "strike": None, "seen": 0, "key": False,
              "tip": None, "haz": 0.0, "done": False, "hops": []}

        def game(now, act):
            dt, taps = 0.03, 0
            for e in act.events[st["seen"]:]:
                if e in ("hold", "release"):
                    st["key"] = e == "hold"
                elif e == "tap":
                    taps, st["key"] = taps + 1, False
            st["seen"] = len(act.events)
            if drop_at is not None and abs(now - drop_at) < 0.016:
                st["key"] = False
            if st["end"] == "fight":
                return Reading("FIGHT", zone="sweet", tension=0.3)
            st["log"] = [e for e in st["log"] + [(now, st["key"], False)] + [(now, False, True)] * taps if now - e[0] < 2.2]
            held = sum(1 for e in st["log"] if e[1]) / len(st["log"])
            gaya = "sentak" if sum(1 for e in st["log"] if e[2]) >= 2 and held < 0.55 else \
                "laju" if held > 0.78 else "perlahan" if held > 0.15 else "diam"
            if st["strike"] is not None:               # "SAMBAR! Sentap!": a tap within 0.75 s sets the hook
                if taps:
                    st["end"] = "fight"
                    return Reading("FIGHT", zone="sweet", tension=0.3)
                if now - st["strike"] > 0.75:
                    st.update(strike=None, fish=None, end="missed")
                return Reading("WAIT", tech="lontar", action="gulung", lure=lure, stage=(1620, 911), **XY)
            st["d"] -= (2.4 * dt if st["key"] else 0.0) + (0.35 if lure else 0.7) * taps
            st["hops"] += [now] * taps
            if st["d"] <= 2.2:
                st.update(done=True, end=st["end"] or "home")
                return Reading("WAIT", tech="lontar", lure=lure, stage=(1620, 911), **XY)
            if likes and st["fish"] is None and st["end"] is None and now >= at:
                st["fish"] = 0.55
            follow = None
            if st["fish"] is not None:
                grow, odds = (0.42 if gaya == likes else -0.2 if gaya == "diam" else -0.28), 1.0
                if lure == "katak":
                    rest = now - st["hops"][-1] if st["hops"] else 9.0
                    first = st["hops"][-1] if st["hops"] else now
                    for h in reversed(st["hops"][:-1]):    # the hops without a rest between them
                        if first - h >= 0.45:
                            break
                        first = h
                    if rest < 0.45 and now - first >= 1.8:
                        grow, odds = -0.3, 0.15
                    else:
                        grow = -0.28 if gaya == "laju" else -0.25 if rest > 2.8 else 0.42
                        odds = 1.8 if 0.45 <= rest <= 2.2 else 0.25 if rest < 0.45 else 0.5
                st["fish"] += grow * dt
                follow = None if lure else gaya
                if st["fish"] <= 0:
                    st.update(fish=None, end="turned", tip=None if lure else likes)
                    follow = None
                elif st["fish"] > 0.6:
                    st["haz"] += dt * st["fish"] * 1.2 * odds
                    if st["haz"] >= 1.0:
                        if st["key"]:
                            st["end"] = "fight"
                            return Reading("FIGHT", zone="sweet", tension=0.3)
                        st["strike"], follow = now, None
            return Reading("WAIT", tech="lontar", action="gulung", follow=follow, tip=st["tip"], lure=lure,
                           stage=(1620, 911), **XY)

        act, logs = FakeActions(), []
        bot = Bot(Config(spot="", technique="lontar", lontar_style=style, pump_every_s=0), act, log=logs.append)
        bot.reset(0.0)
        now, stop = 0.0, None
        try:
            while now < 70.0 and st["end"] != "fight" and not st["done"]:
                act.now = now
                bot.tick(game(now, act), now)
                now += 0.03
            for _ in range(10):
                now += 0.03
                bot.tick(game(now, act), now)
        except Stop as e:
            stop = str(e)
        return st["end"], stop, logs

    got = {(style, likes): luring(style, likes) for style, likes in
           (("auto", "laju"), ("auto", "sentak"), ("laju", "laju"), ("laju", "sentak"), ("sentak", "sentak"),
            ("sentak", "laju"), ("perlahan", "perlahan"))}
    want = {("auto", "laju"): "fight", ("auto", "sentak"): "fight", ("laju", "laju"): "fight", ("laju", "sentak"): "turned",
            ("sentak", "sentak"): "fight", ("sentak", "laju"): "turned", ("perlahan", "perlahan"): "fight"}
    ok = all(got[k][0] == want[k] and got[k][1] is None for k in want) \
        and "the fish turned away - that one wanted twitching (sentak-sentak)" in got[("laju", "sentak")][2] \
        and got[("auto", "sentak")][2].count("a fish is following the lure") == 1
    check("lontar: a following fish gets the reeling it likes (auto: fast, then twitching); a set style is kept", ok,
          " ".join(f"{k[0]}/{k[1]}={v[0]}{'!' + v[1][:30] if v[1] else ''}" for k, v in got.items()))
    got = [luring(style, likes, lure="katak")[:2] for style, likes in (("auto", "sentak"), ("laju", "laju"))]
    check("lontar: the frog lure hops and rests whatever the style, and the hop sets the hook",
          got == [("fight", None)] * 2 and luring("auto", None, lure="katak", dist=30.0)[:2] == ("home", None), f"{got}")
    end, stop, logs = luring("laju", None, drop_at=1.0)
    check("lontar: the game let the key go (a click on its window) -> pressed again, the lure comes home",
          end == "home" and stop is None, f"{end} stop={stop}")
    end, stop, logs = luring("auto", "sentak", at=2.0, drop_at=2.1)
    check("lontar: ... and with a fish following, at once (the hint says \"Umpan diam\")", end == "fight" and stop is None,
          f"{end} stop={stop} {logs[-3:]}")

    # six minutes of Lontar with a fish every half minute: a fight is a bite, so "no bite for 300s" must not come
    act, logs = FakeActions(), []
    bot = Bot(Config(spot="", technique="lontar", pump_every_s=0), act, log=logs.append)
    bot.reset(0.0)
    now, stop = 0.0, None
    try:
        while now < 360.0:
            act.now = now
            bot.tick(Reading("FIGHT", zone="sweet", tension=0.3) if now % 30.0 >= 27.0 else     # (the lure is back at
                     Reading("WAIT", tech="lontar", action="gulung" if now % 30.0 >= 1.0 else None,     # the boat after a fight)
                             lure="katak", stage=(1620, 911), **XY), now)
            now += 0.03
    except Stop as e:
        stop = str(e)
    check("lontar: fish keep coming -> the no-bite clock starts again after every fight", stop is None and bot.fights == 12,
          f"fights={bot.fights} stop={stop}")

    # another technique chosen than the game is on: tackle card, the tile, "Mula memancing"
    def setup(pick, tiles=("dasar", "jigging", "tunda", "pelampung", "apollo")):
        pos = {"dasar": (473, 348), "jigging": (796, 349), "tunda": (953, 348), "pelampung": (1130, 349), "apollo": (474, 396)}
        return Reading("SETUP", ui={"start": (1086, 637), "tile": pos["dasar"], "tile_on": pick == "dasar", "bait": {},
                                    "bait_on": None, "list": (758, 519), "close": (455, 638),
                                    "tiles": {k: pos[k] for k in tiles}, "tile_pick": pick})

    state = {"screen": "line", "pick": "dasar", "tech": "dasar"}

    def game(now, act, tiles=("dasar", "jigging", "tunda", "pelampung", "apollo")):
        for xy in act.clicks[state.get("seen", 0):]:
            if state["screen"] == "line" and xy == (177, 841):
                state["screen"] = "setup"
            elif state["screen"] == "setup" and xy == (796, 349):
                state["pick"] = "jigging"
            elif state["screen"] == "setup" and xy == (1086, 637):
                state.update(screen="line", tech=state["pick"])
        state["seen"] = len(act.clicks)
        if state["screen"] == "setup":
            return setup(state["pick"], tiles)
        return Reading("LINE", marker_y=0.25, tech=state["tech"], **XY)

    for tiles, want_stop in ((("dasar", "jigging", "tunda", "pelampung", "apollo"), None), (("dasar", "pelampung"), "cannot be chosen")):
        state.update(screen="line", pick="dasar", tech="dasar", seen=0)
        act = FakeActions()
        logs = []
        bot = Bot(Config(spot="", technique="jigging", bait="tamban"), act, log=logs.append)
        bot.reset(0.0)
        now, stop = 0.0, None
        try:
            while now < 20.0:
                bot.tick(game(now, act, tiles), now)
                now += 0.03
        except Stop as e:
            stop = str(e)
        if want_stop is None:
            ok = stop is None and state["tech"] == "jigging" and act.clicks[:3] == [(177, 841), (796, 349), (1086, 637)]
            check("technique changed in the control window: tackle card, Jigging tile, start", ok,
                  f"game on {state['tech']}, clicks {act.clicks[:4]}, stop={stop}")
        else:
            ok = stop is not None and want_stop in stop and state["tech"] == "dasar"
            check("a technique the spot does not offer: stop and say so", ok, f"stop={stop and stop[:60]!r}")
    return bad


def awake_script():
    """Keep-awake: on while the bot runs, a nudge every 30 s, off again when it pauses - nothing in a dry run."""
    import autofish
    import winio
    from bot import Config
    calls = []
    real = winio.stay_awake, winio.nudge
    winio.stay_awake, winio.nudge = (lambda on: calls.append("awake" if on else "sleep")), (lambda: calls.append("nudge"))
    bad = 0
    try:
        for dry, keep, want in ((False, True, ["awake", "nudge", "nudge", "nudge", "sleep"]), (False, False, []), (True, True, [])):
            del calls[:]
            run = autofish.Runner(Config(background=False, keep_awake=keep), dry)
            for now, running in ((0.0, False), (1.0, True), (10.0, True), (31.5, True), (61.6, True), (70.0, False), (120.0, False)):
                run.running = running
                run._awake(now)
            ok = calls == want
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} keep awake          dry={dry} keep_awake={keep}: {' '.join(calls) or 'nothing'}")
    finally:
        winio.stay_awake, winio.nudge = real
    return bad

# ---------------------------------------------------------------------- the other worlds
# what each picture of the other worlds is read as: state, and one telling detail of its ui
WORLD_FRAMES = {
    "ahseng_rak": "SHOP:shelf", "ahseng_sell": "SHOP:counter", "ahseng_walk": "SHOP:walk",
    "ahseng_bakul0": "SHOP:counter", "ahseng_bakul1": "SHOP:counter", "ahseng_bengkel": "SHOP:workshop",
    "ahseng_door": "SHOP:walk", "ahseng_item": "SHOP:item", "ahseng_item1": "SHOP:item",
    "ahseng_kaunter_view": "SHOP:walk", "ahseng_resit": "SHOP:receipt", "ahseng_resit_jual": "SHOP:receipt",
    "ahseng_resit192": "SHOP:receipt",
    "ahseng_sell0": "SHOP:counter", "ahseng_sell2": "SHOP:counter", "ahseng_umpan": "SHOP:shelf",
    "ahseng_umpan2": "SHOP:shelf", "ahseng_umpan3": "SHOP:shelf", "ahseng_umpan4": "SHOP:shelf",
    "rajang_leave": "LEAVE:ashore", "mekong_giant": "KEEP", "mekong_giant_lepas": "KEEP",
    "mekong_panggil1": "GIANT", "mekong_panggil1b": "GIANT", "mekong_panggil2": "GIANT", "mekong_panggil3": "GIANT",
    "mekong_panggil3b": "GIANT", "mekong_panggil4": "GIANT", "mekong_panggil4b": "GIANT", "mekong_panggil5": "GIANT",
    "card_13": "KEEP", "card_19": "KEEP",
    "card_23": "KEEP", "card_28": "KEEP", "kenyir_arrived": "BOAT:boleh", "kenyir_boat": "BOAT:terus",
    "kenyir_card": "KEEP", "kenyir_dasar": "SETUP:ashore", "kenyir_kanan": "BOAT:kanan", "kenyir_kiri": "BOAT:kiri",
    "kenyir_lepas": "BOAT:lepas", "kenyir_line": "LINE:dasar", "kenyir_list": "BOAT:terus",
    "kenyir_lontar_idle": "WAIT:lontar", "kenyir_pel_idle": "WAIT:pelampung", "kenyir_pel_tepi": "WAIT:pelampung",
    "kenyir_pel_wait": "WAIT:pelampung", "kenyir_pelampung": "SETUP:ashore", "kenyir_setup": "SETUP:ashore",
    "kenyir_setup_spot": "SETUP:ashore", "leave": "LEAVE:ashore", "mekong_boat": "BOAT", "mekong_list": "BOAT",
    "mekong_nobait": "SETUP", "mekong_pelampung": "SETUP:ashore", "mekong_sailing": "BOAT", "mekong_setup": "SETUP:ashore",
    "panel_day": "WORLDS:kenyir", "panel_kenyir": "WORLDS:kenyir", "panel_mekong": "WORLDS:mekong",
    "panel_rajang": "WORLDS:rajang", "panel_semporna": "WORLDS:semporna", "port_bait": "PORT",
    "rajang_arrived": "BOAT:tiba", "rajang_boat": "BOAT", "rajang_list": "BOAT", "rajang_pelampung": "SETUP:ashore",
    "rajang_sailing": "BOAT", "rajang_setup": "SETUP:ashore", "sea_jetty": "SEA:pancing", "sea_port": "SEA:masuk",
    "semporna_arrived": "SBOAT:fish", "semporna_arrived_day": "SBOAT:fish", "semporna_boat": "SBOAT",
    "semporna_chart": "CHART", "semporna_chart_unjam": "CHART", "semporna_dasar": "SETUP:toboat",
    "semporna_fast": "SBOAT", "semporna_leave": "LEAVE:toboat", "semporna_line": "LINE:dasar",
    "semporna_sailing": "SBOAT", "semporna_setup": "SETUP:toboat",
}


def world_cases():
    """The pictures of the other worlds: the same reading whether the bot is on a trip or not."""
    bad, slow = 0, 0.0
    for name, want in WORLD_FRAMES.items():
        frame = np.asarray(Image.open(HERE / "samples" / f"w_{name}.png").convert("RGB"))
        got = []
        for travel in (True, False):
            t0 = time.perf_counter()
            r = vision.analyze(frame, travel=travel)
            slow = max(slow, time.perf_counter() - t0)
            u = r.ui or {}
            tell = (u.get("guide") or u.get("world") or (r.tech if r.state in ("LINE", "WAIT") else None)
                    or ("fish" if "fish" in u else None)
                    or next((k for k in ("ashore", "toboat") if k in u), None) or u.get("label") or u.get("view"))
            got.append(r.state + (f":{tell}" if tell else ""))
        ok = got == [want, want]
        bad += not ok
        if not ok:
            print(f"FAIL world picture      w_{name}: want {want}, got {got}")
    frame = np.asarray(Image.open(HERE / "samples" / "w_kenyir_pel_idle.png").convert("RGB"))
    side = np.asarray(Image.open(HERE / "samples" / "w_kenyir_pel_tepi.png").convert("RGB"))
    r1, r2 = vision.analyze(frame), vision.analyze(side)
    ok = (r1.action, r1.ring, r2.action, r2.ring) == ("lontar", None, None, "side")
    bad += not ok
    prices = {n: vision.read_value(np.asarray(Image.open(HERE / "samples" / f"w_{n}.png").convert("RGB")))[0]
              for n in ("card_13", "card_19", "card_23", "card_28", "kenyir_card")}
    ok2 = prices == {"card_13": 13, "card_19": 19, "card_23": 23, "card_28": 28, "kenyir_card": 5}
    bad += not ok2
    print(f"{'ok  ' if not bad else 'FAIL'} world pictures      {len(WORLD_FRAMES)} read the same on a trip and off it; "
          f"float hints {'ok' if ok else (r1.action, r1.ring, r2.action, r2.ring)}; prices {'ok' if ok2 else prices} "
          f"[slowest {slow * 1000:.0f} ms]")
    # Ah Seng's shop: what the bot acts on, picture by picture
    def ui(name):
        return vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")), travel=True).ui

    def keys(name, *names):
        return sorted(k for k in names if k in ui(name))

    every = ("rak", "sell", "pay", "done", "add", "pill")
    got = {
        "session card": [keys(n, "shop") for n in ("w_leave", "w_rajang_leave", "w_semporna_leave")],
        "menu": keys("start_pergi2", "cari", "ekspedisi"),
        "empty basket": (keys("w_ahseng_bakul0", *every), ui("w_ahseng_bakul0")["tab"], ui("w_ahseng_bakul0")["basket"],
                         ui("w_ahseng_bakul0")["empty"]),
        "basket": (keys("w_ahseng_bakul1", *every), ui("w_ahseng_bakul1")["tab"], ui("w_ahseng_bakul1")["basket"],
                   ui("w_ahseng_bakul1")["rows"]),
        "empty chest": (keys("w_ahseng_sell0", *every), ui("w_ahseng_sell0")["tab"], ui("w_ahseng_sell0")["empty"]),
        "chest": (keys("w_ahseng_sell2", *every), ui("w_ahseng_sell2")["tab"], ui("w_ahseng_sell2")["rows"]),
        "receipts": [keys(n, *every) for n in ("w_ahseng_resit", "w_ahseng_resit_jual", "w_ahseng_resit192")],
        "page": (keys("w_ahseng_item1", *every), ui("w_ahseng_item")["body"] != ui("w_ahseng_item1")["body"]),
        "shelves": [sorted(ui(n)["cards"]) for n in ("w_ahseng_umpan", "w_ahseng_umpan3", "w_ahseng_umpan4")],
        "workshop": sorted(ui("w_ahseng_bengkel")),
        "walk": [keys(n, *every) for n in ("w_ahseng_door", "w_ahseng_kaunter_view")],
    }
    want = {
        "session card": [[], ["shop"], ["shop"]],
        "menu": ["cari", "ekspedisi"],
        "empty basket": (["pill", "rak"], "bakul", False, True),
        "basket": (["pay", "pill", "rak"], "bakul", True, 1),
        "empty chest": (["pill", "rak"], "jual", True),
        "chest": (["pill", "rak", "sell"], "jual", 2),
        "receipts": [["done", "pill"], ["done", "pill"], ["done", "pill"]],   # (the last: 192 fish, a scroll bar)
        "page": (["add", "pill"], True),
        "shelves": [["cacing", "kembung", "roti", "sotong", "tamban", "udang_hidup", "udang_kecil"],
                    ["ara", "kelapa", "kepala", "ketam"], []],
        "workshop": ["back", "view"],                  # nothing there for the bot to click but the way out
        "walk": [["pill"], ["pill"]],                  # ... and the room's own buttons (one opens the workshop) are not read
    }
    # a giant's catch card: the dark "Simpan dalam peti" bottom right, and no other answer
    g = vision.analyze(np.asarray(Image.open(HERE / "samples" / "w_mekong_giant.png").convert("RGB")))
    got["giant"] = (g.state, g.keep_xy is not None and abs(g.keep_xy[0] - 1483) < 30 and abs(g.keep_xy[1] - 863) < 8,
                    g.release_xy, g.must_release)
    want["giant"] = ("KEEP", True, None, False)
    # ... and one that must go back: "Panggil pasukan gergasi" is the only answer; then its dialog, step by step
    g = vision.analyze(np.asarray(Image.open(HERE / "samples" / "w_mekong_giant_lepas.png").convert("RGB")))
    got["giant, protected"] = (g.state, g.must_release, g.keep_xy == g.release_xy,
                               g.keep_xy is not None and abs(g.keep_xy[0] - 183) < 40 and abs(g.keep_xy[1] - 863) < 8)
    want["giant, protected"] = ("KEEP", True, True, True)
    got["giant dialog"] = [(ui(f"w_mekong_panggil{n}")["step"], ui(f"w_mekong_panggil{n}")["go"] is not None)
                           for n in ("1", "1b", "2", "3", "3b", "4", "4b", "5")]
    want["giant dialog"] = [("panggil", True), (None, False), ("basahkan", True), ("timbang", True), (None, False),
                            ("tag", True), (None, False), ("lepas", True)]   # (4b: the button while it is held down is not read)
    off = [k for k in want if got[k] != want[k]]
    bad += bool(off)
    print(f"{'ok  ' if not off else 'FAIL'} shop pictures       {len(want)} checks" + "".join(
        f"\n     {k}: got {got[k]}, want {want[k]}" for k in off))
    return bad


class FakeWorld:
    """The other worlds as a trip without the port sees them: fishing screen, session card, town, menu,
    world panel, boat views, Semporna's chart, setup panel. Clicks are told apart by where they land."""

    P = dict(back=(42, 42), leave=(916, 602), stay=(1083, 604), pergi=(1564, 854), eksp=(1036, 311),
             memancing=(1044, 236), go=(1007, 763), close=(1366, 118), pick=(1551, 829), anchor=(1540, 879),
             peta=(66, 45), drive=(1141, 301), start=(1086, 637), tile=(473, 353), exit=(489, 637),
             chart=(1494, 819), unjam=(1166, 600), bawa=(1190, 665), fast=(120, 652), fish=(1372, 870),
             sback=(44, 40), cclose=(1272, 242), bait=(627, 443),
             ahseng=(790, 605), cari=(1236, 510), field=(770, 44), sclose=(1068, 44), result=(643, 148),
             shopback=(35, 31), pill=(1544, 30), btab=(1267, 156), jtab=(1489, 156), rak=(1253, 870),
             sell=(1467, 870), pay=(1468, 871), done=(1401, 870), umpan=(1201, 95), add=(1378, 870),
             wback=(33, 37))
    SHELF = ("udang_hidup", "udang_kecil", "sotong", "kembung", "tamban", "cacing", "roti", "kelapa", "ara", "ketam",
             "kepala")                                 # Ah Seng's bait cards, top to bottom; seven show at a time
    CIRCLE = {"kenyir": (436, 320), "rajang": (564, 310), "semporna": (692, 320), "mekong": (821, 310)}
    LAND = {"kenyir": "kenyir_rumah_bot", "rajang": "rajang_jeti", "mekong": "mekong_tebing", "semporna": None}

    def __init__(self, world, place, stuck=0, fish=0, bait=None, other=0, shelf=0):
        """fish: fish in the chest; bait: the one bait the setup panel can list, with no piece of it
        left (None = cacing, plenty); other: packs someone else left in Ah Seng's basket; shelf: how
        far down his shelves were left."""
        from bot import WORLD_SPOTS
        self.spots = WORLD_SPOTS
        self.fish, self.bait, self.bait_left, self.other = fish, bait or "cacing", bait is None, other
        self.view, self.tab, self.shelf, self.item, self.basket = "walk", "bakul", shelf, None, {}
        self.bought, self.sold, self.query, self.focus = {}, 0, "", False
        self.screen, self.world, self.place = "line", world, place
        self.sel, self.rows_open, self.target, self.arrive = "kenyir", False, None, None
        self.dist, self.turned, self.coast, self.over = 0.0, 0.0, 0.0, 0.0
        self.stuck, self.fast, self.chosen, self.landed = stuck, False, False, False
        self.wrong, self.act, self.last, self.swerve = [], None, 0.0, 0.0

    def rows(self):
        return {v[2]: (1400, 549 + 45 * i) for i, (k, v) in enumerate(
            (k, v) for k, v in self.spots.items() if v[1] == self.world)}

    def reading(self, t):
        R, P = vision.Reading, self.P
        dt, self.last = t - self.last, t
        s = self.screen
        if s == "line":
            return R("LINE", marker_y=300.0, back_xy=P["back"], tackle_xy=(177, 841), tech="dasar")
        if s == "leave":
            ui = {"back": P["leave"], "stay": P["stay"], "toboat" if self.world == "semporna" else "ashore": True}
            if self.fish and self.world != "kenyir":
                ui["shop"] = P["ahseng"]
            return R("LEAVE", ui=ui)
        if s == "town":
            return R("START", ui={"step": "town", "go": P["pergi"], "say": "Pergi"})
        if s == "menu":
            return R("START", ui={"step": "menu", "go": P["memancing"], "say": "Memancing", "ekspedisi": P["eksp"],
                                  "cari": P["cari"]})
        if s == "search":
            return R("START", ui={"step": "search", "say": "Kedai Pancing Ah Seng", "close": P["sclose"],
                                  "field": P["field"], "go": P["result"] if self.query == "Ah Seng" else None})
        if s == "shop":
            v, n = self.view, sum(self.basket.values()) + self.other
            if v == "workshop":
                return R("SHOP", ui={"view": v, "back": P["wback"]})
            ui = {"view": v, "back": P["shopback"], "pill": P["pill"], "basket": n > 0}
            if v == "counter":
                goods = self.fish if self.tab == "jual" else n
                ui.update(tab=self.tab, bakul_tab=P["btab"], jual_tab=P["jtab"], rak=P["rak"], empty=not goods,
                          rows=self.fish if self.tab == "jual" else max(1, len(self.basket) + bool(self.other)))
                if goods:
                    ui["sell" if self.tab == "jual" else "pay"] = P["sell" if self.tab == "jual" else "pay"]
            elif v == "receipt":
                ui["done"] = P["done"]
            elif v == "shelf":
                ui.update(umpan=P["umpan"], umpan_on=True, list=(1380, 520), cards={
                    b: (1349, 168 + 102 * (i - self.shelf)) for i, b in enumerate(self.SHELF) if 0 <= i - self.shelf <= 6})
            elif v == "item":
                ui.update(add=P["add"], body=(7000 + 31 * self.basket.get(self.item, 0), 459))
            return R("SHOP", ui=ui)
        if s == "worlds":
            return R("WORLDS", ui={"circles": dict(self.CIRCLE), "world": self.sel, "close": P["close"], "go": P["go"]})
        if s == "setup":
            have = self.bait_left or self.bought.get(self.bait)
            ui = {"start": P["start"], "tile": P["tile"], "tile_on": True, "bait": {self.bait: P["bait"]} if have else {},
                  "bait_on": self.bait if have else None, "list": (758, 519), "tiles": {"dasar": P["tile"]},
                  "tile_pick": "dasar",
                  "toboat" if self.world == "semporna" else "ashore": P["exit"]}
            if self.world == "kenyir":
                ui["drive"] = P["drive"]
            if getattr(self, "dim", False) and not have:
                # the last bait went on the hook: the game puts the panel up itself, over the fishing
                # screen - "Tutup" at its left end, the start button dimmed ("Tiada umpan sesuai")
                ui.pop("ashore", None)
                ui.update(close=(455, 638), dim=True)
            return R("SETUP", ui=ui)
        if s == "chart":
            return R("CHART", ui={"close": P["cclose"], "chosen": self.chosen, "unjam": P["unjam"], "go": P["bawa"]})
        if s == "sboat":
            sailing = self.arrive is not None and t < self.arrive
            if self.arrive is not None and not sailing:
                self.place, self.arrive = "semporna_unjam", None
            ui = {"chart": P["chart"], "back": P["sback"], "sailing": sailing}
            if sailing and not self.fast:
                ui["fast"] = P["fast"]
            if self.place == "semporna_unjam":
                ui["fish"] = P["fish"]
            return R("SBOAT", ui=ui)
        # ---- boat view of Kenyir / a river
        ui = {"kind": "kenyir" if self.world == "kenyir" else "river", "pick": P["pick"], "anchor": P["anchor"],
              "can_anchor": self.world != "kenyir", "back": P["peta"], "rows": self.rows() if self.rows_open else {},
              "guide": None, "moved": (300, 130)}
        if self.world != "kenyir":
            if self.arrive is not None:
                if t < self.arrive:
                    ui["moved"] = (int(t * 50), 120)
                else:
                    ui["guide"] = "tiba"
        elif self.target is None:
            ui["guide"], ui["can_anchor"] = "boleh", True          # lying at a spot
        else:
            gas, side = self.act.gas, self.act.side_dir
            if self.turned < 0.6:                                   # the bow points away: turn left first
                ui["guide"] = "kiri"
                self.turned += dt if gas and side == -1 else 0.0
            elif self.dist > 6:
                ui["guide"] = "terus"
                self.swerve += dt if side else 0.0                  # (one frame late is how fast the bot can be)
                if self.swerve > 0.3 and ("steers on a straight", side) not in self.wrong:
                    self.wrong.append(("steers on a straight", side))
                self.dist -= 8 * dt if gas and not self.stuck else 0.0
            elif self.coast < 0.6:
                ui["guide"] = "lepas"
                self.over += dt if gas else 0.0
                self.coast += 0.0 if gas else dt
            else:
                ui["guide"], ui["can_anchor"] = "boleh", True
            ui["moved"] = (400 + int(self.dist * 10), 150)
        return R("BOAT", ui=ui)

    def click(self, xy, t):
        P, s = self.P, self.screen

        def at(name):
            p = P[name] if isinstance(name, str) else name
            return abs(xy[0] - p[0]) <= 12 and abs(xy[1] - p[1]) <= 12

        if s == "shop":
            return self.shop_click(at, xy)
        if s == "line" and at("back"):
            self.screen = "leave"
        elif s == "leave" and at("leave"):
            self.screen = "sboat" if self.world == "semporna" else "town"
        elif s == "leave" and at("ahseng") and self.fish and self.world != "kenyir":
            self.screen, self.view, self.tab = "shop", "counter", "jual"
        elif s == "town" and at("pergi"):
            self.screen = "menu"
        elif s == "menu" and at("cari"):
            self.screen, self.query, self.focus = "search", "", False
        elif s == "search" and at("field"):
            self.focus = True
        elif s == "search" and at("sclose"):
            self.screen = "town"
        elif s == "search" and at("result") and self.query == "Ah Seng":
            self.screen, self.view = "shop", "walk"
        elif s == "menu" and at("eksp"):
            self.screen, self.sel = "worlds", "kenyir"
        elif s == "menu" and at("memancing"):
            self.screen = "home"                                   # the jetty: the home sea from here on
        elif s == "worlds" and at("close"):
            self.screen = "town"
        elif s == "worlds" and at("go"):
            self.world, self.place = self.sel, self.LAND[self.sel]
            self.target = self.arrive = None
            self.rows_open = self.fast = self.chosen = False
            self.stuck = max(0, self.stuck - 1) if self.landed else self.stuck
            self.landed = True
            self.screen = {"kenyir": "setup", "semporna": "sboat"}.get(self.world, "boat")
        elif s == "worlds" and any(at(p) for p in self.CIRCLE.values()):
            self.sel = next(w for w, p in self.CIRCLE.items() if at(p))
        elif s == "setup" and at("drive") and self.world == "kenyir":
            self.screen, self.target = "boat", None
        elif s == "setup" and getattr(self, "dim", False) and at((455, 638)) and not self.bought:
            self.screen = "line"
        elif s == "setup" and at("exit"):
            self.screen = "sboat" if self.world == "semporna" else "town"
        elif s == "setup" and at("start"):
            self.screen = "line"
        elif s == "setup" and (at("tile") or at("bait")):
            pass
        elif s == "chart" and at("unjam"):
            self.chosen = True
        elif s == "chart" and at("bawa") and self.chosen:
            self.screen, self.arrive = "sboat", t + 12.0
        elif s == "chart" and at("cclose"):
            self.screen = "sboat"
        elif s == "sboat" and at("chart"):
            self.screen = "chart"
        elif s == "sboat" and at("fast"):
            self.fast = True
        elif s == "sboat" and at("fish") and self.place == "semporna_unjam":
            self.screen = "setup"
        elif s == "sboat" and at("sback"):
            self.screen = "worlds"
        elif s == "boat" and at("pick"):
            self.rows_open = not self.rows_open
        elif s == "boat" and self.rows_open and any(at(p) for p in self.rows().values()):
            label = next(k for k, p in self.rows().items() if at(p))
            self.target = next(k for k, v in self.spots.items() if v[2] == label)
            self.rows_open = False
            if self.world == "kenyir":
                at_it = self.target == self.place
                self.dist, self.turned, self.coast = (0.0, 9.0, 9.0) if at_it else (40.0, 0.0, 0.0)
            else:
                self.arrive = t + 8.0
        elif s == "boat" and at("anchor"):
            there = (self.world != "kenyir" and self.arrive is not None and t >= self.arrive) or (
                self.world == "kenyir" and self.target is not None and self.coast >= 0.6)
            if self.target is not None and not there:
                self.wrong.append(("anchors on the way", self.target))
            self.place = self.target or self.place
            self.screen = "setup"
        elif s == "boat" and at("peta"):
            self.screen = "town"
        else:
            self.wrong.append((s, tuple(round(v) for v in xy)))


    def shop_click(self, at, xy):
        """Ah Seng's shop. What is not one of the buttons of the view that is up counts as a wrong click."""
        v = self.view
        if v == "workshop":
            if at("wback"):
                self.view = "walk"
            else:
                self.wrong.append(("workshop", tuple(round(q) for q in xy)))
        elif at("shopback"):
            if v == "walk":
                self.screen = "town"
            else:
                self.view = "shelf" if v == "item" else "walk"
        elif at("pill"):
            self.view, self.tab = "counter", "bakul"
        elif v == "counter" and at("btab"):
            self.tab = "bakul"
        elif v == "counter" and at("jtab"):
            self.tab = "jual"
        elif v == "counter" and at("rak"):
            self.view = "shelf"
        elif v == "counter" and self.tab == "jual" and at("sell") and self.fish:
            self.sold, self.fish, self.view = self.sold + self.fish, 0, "receipt"
        elif v == "counter" and self.tab == "bakul" and at("pay") and (self.basket or self.other):
            for b, n in self.basket.items():
                self.bought[b] = self.bought.get(b, 0) + n
            self.paid_other = self.other
            self.basket, self.other, self.view = {}, 0, "receipt"
        elif v == "receipt" and at("done"):
            self.view = "walk"
        elif v == "shelf" and any(at((1349, 168 + 102 * (i - self.shelf))) for i in range(len(self.SHELF))
                                  if 0 <= i - self.shelf <= 6):
            self.item = next(b for i, b in enumerate(self.SHELF) if at((1349, 168 + 102 * (i - self.shelf))))
            self.view = "item"
        elif v == "item" and at("add"):
            self.basket[self.item] = self.basket.get(self.item, 0) + 1
        else:
            self.wrong.append(("shop " + v, tuple(round(q) for q in xy)))

    def wheel(self, notches):
        if self.screen == "shop" and self.view == "shelf":
            self.shelf = min(7, max(0, self.shelf + notches))

    def type(self, text):
        if self.screen == "search" and self.focus:
            self.query += text
        else:
            self.wrong.append(("typed with no field", text))


def run_world(game, cfg, seconds=120.0, typing=False, at=None, until=None, prep=None):
    """typing: the bot can put text into the game (its own Chrome window); at: the spot it knows the
    boat to be at; until(bot, game): when to end (default: fishing at the chosen spot)."""
    from bot import Bot, Stop
    act, logs = FakeActions(), []
    act.can_type, act.typed, act.scrolls = typing, [], []
    game.act = act
    bot = Bot(cfg, act, log=logs.append)
    bot.reset(0.0)
    bot.at_spot = at
    if prep:
        prep(bot)
    until = until or (lambda bot, game: game.screen == "line" and bot.trip is None and bot.at_spot == cfg.spot)
    t, why, seen, typed, wheeled = 0.0, None, 0, 0, 0
    try:
        while t < seconds and game.screen != "home" and not (t > 3 and until(bot, game)):
            bot.tick(game.reading(t), t)
            for xy in act.clicks[seen:]:
                game.click(xy, t)
            for text in act.typed[typed:]:
                game.type(text)
            for n in act.scrolls[wheeled:]:
                game.wheel(n)
            seen, typed, wheeled = len(act.clicks), len(act.typed), len(act.scrolls)
            t += 0.05
    except Stop as e:
        why = str(e)
    return bot, act, logs, why


def world_script():
    """A spot in another world: out of the fishing screen, through the town and "Ekspedisi", and each
    world's own way to the spot - picked from a list (rivers), steered by hand (Kenyir), over the sea
    chart (Semporna)."""
    from bot import WORLD_SPOTS, WORLDS, Config
    bad = 0
    out = ["back arrow (leave the fishing screen)", "Balik ke darat", "Pergi (town)", "Ekspedisi (menu)"]

    def into(world):
        name = WORLDS[world][0]
        steps = [] if world == "kenyir" else [f"world: {name}"]
        if world == "mekong":
            steps.extend(["Mekong: selecting departure time", "Mekong departure confirmed: Malam"])
        return steps + [f"Pergi memancing ({name})"]

    def check(label, game, spot, want, extra=True, cfg=None):
        nonlocal bad
        cfg = cfg or Config(spot=spot, bait="cacing", pump_every_s=0)
        bot, act, logs, why = run_world(game, cfg)
        got = [m for m in logs if not m.startswith(("line ", "lowering", "leaving the fishing", "off to ", "to the sea map"))]
        ok = (got == want and why is None and not game.wrong and extra and act.side_dir == 0 and not act.gas
              and (game.screen == "home" or (game.place == spot and bot.at_spot == spot)))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} world               {label}: {len(got)} steps, stop={why!r}")
        if not ok:
            print("     got: ", got, "\n     want:", want, "\n     wrong:", game.wrong[:4], game.screen, game.place)
        return bot, act, logs

    end = ["Mula memancing", "fishing again"]
    # a river: the list of lubuk, the perahu sails there by itself
    for spot, start in (("rajang_kuala", ("rajang", "rajang_kuala")), ("mekong_bibir", ("rajang", "rajang_kuala")),
                        ("rajang_jeti", ("kenyir", "kenyir_tunggul_mati"))):
        world, name = WORLD_SPOTS[spot][1], WORLD_SPOTS[spot][0]
        check(f"{start[1]} -> {spot}", FakeWorld(*start), spot,
              out + into(world) + ["Lubuk", f"destination: {name}", "Labuh di sini"] + end)
    # Kenyir: "Pergi memancing" opens the setup panel at the houseboat; from there the bot steers
    game = FakeWorld("rajang", "rajang_kuala")
    name = WORLD_SPOTS["kenyir_lubuk_dalam"][0]
    bot, act, logs = check("rajang_kuala -> kenyir_lubuk_dalam", game, "kenyir_lubuk_dalam",
                           out + into("kenyir") + ["Kemudi bot", "Pilih destinasi", f"destination: {name}",
                                                   "Labuh di sini"] + end)
    ok = game.over < 0.3 and [e for e in act.events if e in ("gas", "coast", "side:A", "side:0")][:4] == [
        "side:A", "gas", "side:0", "coast"]
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} world               Kenyir: A while the card says left, W until it says let go "
          f"(throttle held {game.over:.2f}s too long)")
    check("rajang_kuala -> kenyir_rumah_bot", FakeWorld("rajang", "rajang_kuala"), "kenyir_rumah_bot",
          out + into("kenyir") + end)
    # ... and a boat that stops getting closer is taken back to the town and in again
    game = FakeWorld("kenyir", "kenyir_rumah_bot", stuck=1)
    name = WORLD_SPOTS["kenyir_teluk_sunyi"][0]
    drive = ["Kemudi bot", "Pilih destinasi", f"destination: {name}"]
    check("Kenyir, stuck on a tree once", game, "kenyir_teluk_sunyi",
          out + into("kenyir") + drive + [f"the boat is stuck on the way to {name} - back to the town and in again",
                                          "Peta (leave for the town)", "Pergi (town)", "Ekspedisi (menu)"]
          + into("kenyir") + drive + ["Labuh di sini"] + end)
    game = FakeWorld("kenyir", "kenyir_rumah_bot", stuck=9)
    bot, act, logs, why = run_world(game, Config(spot="kenyir_teluk_sunyi", bait="cacing"), 200.0)
    ok = why is not None and "stuck" in why and not act.gas and act.side_dir == 0
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} world               Kenyir, stuck every time: stop={why!r}")
    # Semporna: the session card leads to the boat view; the chart, "Lajukan", the gold "Memancing"
    name = WORLD_SPOTS["semporna_unjam"][0]
    check("rajang_kuala -> semporna_unjam", FakeWorld("rajang", "rajang_kuala"), "semporna_unjam",
          out + into("semporna") + ["Carta laut", "chart: Unjam laut dalam", "Bawa bot ke sini", "Lajukan",
                                    "Memancing"] + end)
    check("started at semporna_unjam", FakeWorld("semporna", "semporna_unjam"), "semporna_unjam",
          [out[0], "Kembali ke bot", "Memancing"] + end)
    check("semporna_unjam -> mekong_tepi", FakeWorld("semporna", "semporna_unjam"), "mekong_tepi",
          [out[0], "Kembali ke bot", "back arrow (leave Semporna)"] + into("mekong")
          + ["Lubuk", f"destination: {WORLD_SPOTS['mekong_tepi'][0]}", "Labuh di sini"] + end)
    # a spot at home is chosen while the boat is in another world: to the town, and "Memancing" from its menu
    check("mekong_bibir -> Laut Dalam (home)", FakeWorld("mekong", "mekong_bibir"), "laut_dalam",
          out[:3] + ["Memancing (menu)"])
    return bad


def full_return_routes():
    """Exercise the named destination after a full basket, including the two town interruptions."""
    from bot import Config, SPOTS, WORLD_SPOTS
    bad = 0
    notices = {}
    # a gift card over the town (teal "Nanti" beside the gold offer) and a tip card at the bottom
    # (gold "Tunjuk di peta", "Nanti" beside it): later, and on to the sea
    for name, button in (("town_gift", (649, 592)), ("town_tip", (764, 800))):
        frame = np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB"))
        for travel in (False, True):
            r = vision.analyze(frame, travel=travel)
            ok = r.state == "START" and r.ui["step"] == "notice" and r.ui["say"] == "Nanti" \
                and np.linalg.norm(np.subtract(r.ui["go"], button)) <= 4
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name:19s} want=START   got: {r.state} {r.ui}")
    for name, label, button in (("town_update", "Nanti", (756, 800)), ("town_daily", "Tutup", (1375, 598))):
        frame = np.asarray(Image.open(HERE / "samples" / (name + ".png")).convert("RGB"))
        r = vision.analyze(frame, travel=True)
        if r.state != "START" or r.ui["say"] != label or np.linalg.norm(np.subtract(r.ui["go"], button)) > 4:
            print("FAIL town notice", name, r)
            return 1
        notices[name] = r

    class TownTrip(FakeWorld):
        def reading(self, t):
            if self.screen == "full":
                return vision.Reading("FULL", ui={"port": (1500, 647)})
            if self.screen in notices:
                return notices[self.screen]
            return super().reading(t)

        def click(self, xy, t):
            if self.screen == "full" and xy == (1500, 647):
                self.screen, self.view, self.tab = "town_daily", "counter", "jual"
            elif self.screen in notices and xy == notices[self.screen].ui["go"]:
                self.screen = "shop" if self.screen == "town_daily" else "town"
            else:
                was_shop = self.screen == "shop"
                super().click(xy, t)
                if was_shop and self.screen == "town":
                    self.screen = "town_update"

    for spot in SPOTS:
        game = FakeTrip(where=spot)
        bot, act, logs, why = run_trip(game, Config(spot=spot))
        ok = (not why and not game.wrong and game.sold and bot.trips == 1 and game.where == spot
              and game.screen == "line" and "lowering the line" in logs)
        bad += not ok
        print("ok  " if ok else "FAIL", "full basket and return", spot, why or "")
    for spot, (_, world, _, _, _) in WORLD_SPOTS.items():
        game = TownTrip(world, spot, fish=192)
        game.screen = "full"
        cfg = Config(spot=spot, bait="cacing", buy_bait_pcs=0)
        bot, act, logs, why = run_world(game, cfg, typing=True, at=spot,
                                        until=lambda b, g: b.trips == 1 and b.lowering is not None)
        ok = (not why and not game.wrong and game.sold == 192 and game.screen == "line" and game.place == spot
              and bot.at_spot == spot and bot.trips == 1 and "lowering the line" in logs)
        bad += not ok
        print("ok  " if ok else "FAIL", "full basket and return", spot, why or "")
        if not ok:
            print(game.screen, game.place, logs, game.wrong)
    return bad


def mekong_time_cases():
    from bot import Bot, Config, Stop
    bad = 0
    for initial, expected, clicks in (("petang", "malam", 1), ("maghrib", "maghrib", 1),
                                      ("malam", "malam", 1), ("waiting", None, 0), ("unavailable", None, 0)):
        act, logs = FakeActions(), []
        act.departure = initial
        bot = Bot(Config(spot="mekong_bibir"), act, log=logs.append)
        bot._trip_start(0., "spot", True)
        game = FakeWorld("mekong", "mekong_bibir")
        game.screen, game.sel = "worlds", "mekong"
        stopped = False
        for now in (0., 1.6, 3.3):
            try:
                bot.tick(game.reading(now), now)
            except Stop:
                stopped = True
                break
            if act.clicks:
                break
        ok = (len(act.clicks) == clicks and stopped == (initial == "unavailable") and
              (not clicks or (act.departure == expected and act.clicks == [game.P["go"]]
                              and f"Mekong departure confirmed: {expected.title()}" in logs)))
        print("ok  " if ok else "FAIL", "Mekong departure", initial, logs)
        bad += not ok
    return bad


def giant_script():
    """Mekong, a protected giant on the hook: its card has one answer, "Panggil pasukan gergasi", and the
    dialog behind it five steps - click, keep clicking, click, hold, click."""
    from bot import Bot, Config, Stop
    R = vision.Reading
    act, logs = FakeActions(), []
    bot = Bot(Config(spot="", bait="", pump_every_s=0), act, log=logs.append)
    bot.reset(0.0)
    bot.may_keep = True                                # (a fight came before)
    CARD, GO = (183.0, 863.0), (810.0, 560.0)
    # what the game shows: card until clicked; then each step until its button was used the right way
    step, t, since, wet, held_at, clicks, why = "card", 0.0, 0.0, 0, None, 0, None
    seen, order = 0, []
    try:
        while t < 60.0 and step != "line2":
            if step == "card":
                r = R("KEEP", keep_xy=CARD, keep_sig=(1,), release_xy=CARD, release_sig=(1,), must_release=True)
            elif step in ("ring", "weigh"):             # the button is dimmed: the game is busy
                r = R("GIANT", ui={"step": None, "go": None, "close": (1057, 340)})
                if t - since > 1.5:
                    step, since = {"ring": "basahkan", "weigh": "tag"}[step], t
            elif step == "line":
                r = R("LINE", marker_y=300.0, back_xy=(42, 42), tackle_xy=(177, 841), tech="dasar")
                if t - since > 1.5:
                    step = "line2"
            else:
                r = R("GIANT", ui={"step": step, "go": GO, "close": (1057, 340)})
            bot.tick(r, t)
            new, seen = act.clicks[seen:], len(act.clicks)
            for xy in new:
                order.append(step)
                if step == "card" and xy == CARD:
                    step, since = "panggil", t
                elif step == "panggil" and xy == GO:
                    step, since = "ring", t
                elif step == "basahkan" and xy == GO:
                    wet += 1
                elif step == "timbang" and xy == GO:
                    step, since = "weigh", t
                elif step == "lepas" and xy == GO:
                    step, since = "line", t
                else:
                    order.append(("wrong", step, xy))
            if step == "basahkan" and t - since > 5.0:  # the team is there
                step, since = "timbang", t
            if step == "tag":
                if act.pressed is not None and held_at is None:
                    held_at = t
                elif act.pressed is None:
                    held_at = None
                if held_at is not None and t - held_at > 1.5:   # the ring is full
                    step, since = "lepas", t
            t += 0.05
    except Stop as e:
        why = str(e)
    wrong = [o for o in order if isinstance(o, tuple)]
    ok = (why is None and step == "line2" and not wrong and wet >= 8 and act.pressed is None and bot.giant is None
          and [o for i, o in enumerate(order) if o != "basahkan" and (i == 0 or order[i - 1] != o)] == [
              "card", "panggil", "timbang", "lepas"]
          and bot.released == 1 and act.events.count("press") == 1 and any("fish let go" in m for m in logs))
    print(f"{'ok  ' if ok else 'FAIL'} giant               card -> team -> wet x{wet} -> weighed -> tagged (held) -> done: "
          f"released={bot.released}, stop={why!r}" + ("" if ok else f"\n     {order}\n     {logs}"))
    return not ok


def shop_script():
    """A spot in another world, out of bait: the errands are run at Ah Seng's shop in town - there by the
    session card's "Ke Ah Seng" or over the town's search panel, sell, buy, and back to the spot."""
    from bot import WORLD_SPOTS, Config
    bad = 0

    def run(label, game, spot, want, bought, typing=True, cfg=None, sold=0, stop=None, never=(), seconds=240.0, prep=None):
        nonlocal bad
        cfg = cfg or Config(spot=spot, bait=game.bait, pump_every_s=0)
        done = lambda bot, g: g.screen == "line" and bot.trip is None and (g.bought or stop is not None)   # noqa: E731
        bot, act, logs, why = run_world(game, cfg, seconds, typing=typing, at=spot, until=done, prep=prep)
        it = iter(logs)
        missing = [m for m in want if not any(m == got for got in it)]      # in this order, other lines between
        ok = (not missing and not game.wrong and game.bought == bought and game.sold == sold
              and not [m for m in logs if m in never]
              and ((why is None and (game.screen == "home" or bot.at_spot == spot)) if stop is None
                   else (why is not None and stop in why)))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} shop                {label}: bought {game.bought}, sold {game.sold}, stop={why!r}")
        if not ok:
            print("     missing:", missing, "\n     wrong:", game.wrong[:4], game.screen, game.view, "\n     log:", logs)
        return bot, act, logs

    search = ["Pergi (town)", "Cari (menu)", "search field", "typed: Ah Seng", "search: Kedai Pancing Ah Seng"]
    buy = ["Lihat rak", "shelf: Cacing Laut", "shop: 4 packs of Cacing Laut into the basket", "basket pill (to the counter)",
           "Bayar di kaunter", "shop: bought 4 packs of Cacing Laut (60 pcs)", "Selesai"]
    home = ["back arrow (leave the shop)", "Pergi (town)", "Ekspedisi (menu)"]
    # the setup panel comes up with no bait left on its list: "Balik ke darat", and over the search panel
    game = FakeWorld("rajang", "rajang_kuala", bait="cacing", shelf=3)
    game.screen = "setup"
    run("Rajang, out of bait: the town's search panel", game, "rajang_kuala",
        ["out of bait - off to Ah Seng's shop to buy Cacing Laut", "Balik ke darat"] + search
        + ["basket pill (to the counter)", "shop: Jual ikan tab", "shop: chest is empty"] + buy + home
        + ["Pergi memancing (Sungai Rajang)", "Labuh di sini", "Mula memancing", "fishing again"],
        {"cacing": 4}, never=("Memancing (menu)", "Ke Ah Seng"))
    # the last bait went on the hook (the Mekong, 2026-12-06): the game puts the setup panel up over the
    # fishing screen, "Tutup" at its left end and the start button dimmed - close it, leave by the session card
    game = FakeWorld("mekong", "mekong_bibir", fish=5, bait="cacing")
    game.screen, game.dim = "setup", True
    run("Mekong, the last bait gone (dimmed start button): Tutup, Ke Ah Seng", game, "mekong_bibir",
        ["no bait left for Pancing Dasar", "out of bait - off to Ah Seng's shop to buy Cacing Laut", "Tutup (setup panel)",
         "back arrow (leave the fishing screen)", "Ke Ah Seng", "Jual semua ikan", "shop: catch sold", "Selesai"]
        + buy + home + ["Pergi memancing (Sungai Mekong)", "Labuh di sini", "Mula memancing", "fishing again"],
        {"cacing": 4}, sold=5, never=("Cari (menu)", "Balik ke darat"))
    # the same with no bait chosen in the control window ("as the game picks"): the spare bait is bought
    game = FakeWorld("mekong", "mekong_bibir", fish=5, bait="ara")
    game.screen, game.dim = "setup", True
    run("Mekong, the last bait gone, none chosen in the window: buys Buah Ara", game, "mekong_bibir",
        ["no bait left for Pancing Dasar", "out of bait - off to Ah Seng's shop to buy Buah Ara", "Tutup (setup panel)",
         "Ke Ah Seng", "shop: catch sold", "shelf: Buah Ara", "shop: bought 6 packs of Buah Ara (60 pcs)",
         "Pergi memancing (Sungai Mekong)", "Mula memancing", "fishing again"],
        {"ara": 6}, sold=5, cfg=Config(spot="mekong_bibir", bait="", pump_every_s=0))
    # "stock up" from the control window: one trip, every bait asked for, each paid for by itself
    game = FakeWorld("mekong", "mekong_bibir", fish=5, bait="cacing")
    run("Mekong, stock up: three baits, about 50 pcs of each", game, "mekong_bibir",
        ["stock up: off to Ah Seng's shop for about 50 pcs of each of 3 baits", "Ke Ah Seng", "shop: catch sold",
         "shelf: Kepala Ayam", "shop: bought 9 packs of Kepala Ayam (54 pcs)",
         "shelf: Cacing Laut", "shop: bought 4 packs of Cacing Laut (60 pcs)",
         "shelf: Buah Ara", "shop: bought 5 packs of Buah Ara (50 pcs)", "stock up: done",
         "Pergi memancing (Sungai Mekong)", "Mula memancing", "fishing again"],
        {"kepala": 9, "cacing": 4, "ara": 5}, sold=5, seconds=600.0,
        cfg=Config(spot="mekong_bibir", bait="cacing", pump_every_s=0, stock_pcs=50),
        prep=lambda b: b.stock_up(("kepala", "cacing", "ara")))
    # a line that stays silent, fish in the chest: the session card's "Ke Ah Seng" opens his counter
    game = FakeWorld("semporna", "semporna_unjam", fish=3, bait="cacing")
    run("Semporna, no bite, 3 fish: Ke Ah Seng", game, "semporna_unjam",
        ["no bite for 5s - probably out of bait: off to Ah Seng's shop to buy Cacing Laut",
         "back arrow (leave the fishing screen)", "Ke Ah Seng", "Jual semua ikan", "shop: catch sold", "Selesai",
         "basket pill (to the counter)"] + buy + home + ["Pergi memancing (Laut Semporna)", "Memancing",
                                                         "Mula memancing", "fishing again"],
        {"cacing": 4}, sold=3, never=("Cari (menu)", "Kembali ke bot"),
        cfg=Config(spot="semporna_unjam", bait="cacing", pump_every_s=0, wait_timeout_s=5.0, max_lower_s=2.0))
    # Kenyir's card never has "Ke Ah Seng"; a bait at the bottom of the shelves, six pieces to the pack
    game = FakeWorld("mekong", "mekong_tebing", bait="kepala", shelf=2)
    game.screen = "setup"
    run("Mekong, Kepala Ayam: down the shelves", game, "mekong_tebing",
        ["out of bait - off to Ah Seng's shop to buy Kepala Ayam", "Balik ke darat"] + search
        + ["shelves: to the top, looking for Kepala Ayam"] + ["shelves: down, looking for Kepala Ayam"] * 4
        + ["shelf: Kepala Ayam", "shop: 10 packs of Kepala Ayam into the basket", "Bayar di kaunter",
           "shop: bought 10 packs of Kepala Ayam (60 pcs)", "Selesai"] + home + ["fishing again"],
        {"kepala": 10})
    # somebody's goods are in the basket already: the bot does not add to them and does not pay for them
    game = FakeWorld("rajang", "rajang_kuala", bait="cacing", other=2)
    game.screen = "setup"
    bot, act, logs = run("a basket that is not empty", game, "rajang_kuala", ["shop: chest is empty"], {},
                         stop="already holds", never=("Bayar di kaunter", "shelf: Cacing Laut"))
    # no way to type (the game in the player's own browser), or the setting is off: the home port, as before
    for label, typing, cfg in (("no typing: the port instead", False, None),
                               ("world_shop off: the port instead", True,
                                Config(spot="rajang_kuala", bait="cacing", pump_every_s=0, world_shop=False))):
        game = FakeWorld("rajang", "rajang_kuala", bait="cacing")
        game.screen = "setup"
        run(label, game, "rajang_kuala", ["out of bait - off to the port to buy Cacing Laut", "Balik ke darat",
                                          "Pergi (town)", "Memancing (menu)"], {}, typing=typing, cfg=cfg,
            never=("Cari (menu)",))
    # found in the rod workshop (a stray click): out by its arrow, and nothing else is touched in the shop
    game = FakeWorld("rajang", "rajang_kuala")
    game.screen, game.view = "shop", "workshop"
    bot, act, logs, why = run_world(game, Config(spot="rajang_kuala", bait="cacing", pump_every_s=0), typing=True)
    ok = (why is None and not game.wrong and not game.bought and bot.at_spot == "rajang_kuala"
          and logs[1:3] == ["back arrow (leave the rod workshop)", "back arrow (leave the shop)"])
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} shop                the rod workshop: only the way out ({logs[1:3]}, wrong={game.wrong[:3]})")
    return bad


DUEL_FRAMES = {   # sample -> (state, scoreboard up, the page's gold button)
    "duel_fight": ("FIGHT", True, None), "duel_line": ("LINE", True, None), "duel_sentap": ("SENTAP", True, None),
    "duel_landed": ("UNKNOWN", True, None),                # the fish swings in: "Kamu naik ... +11"
    "duel_lobby": ("DUELPAGE", False, ("cari", 609, 816)), "duel_result": ("DUELPAGE", False, ("lagi", 683, 753)),
    # entered from the sea the pill top left says "< Laut", not "< Arena"
    "duel_result_laut": ("DUELPAGE", False, ("lagi", 683, 753)), "duel_lobby_laut": ("DUELPAGE", False, ("cari", 609, 816)),
    "duel_cuba": ("DUELPAGE", False, ("cuba", 746, 499)),  # "Keputusan belum sampai." - "Cuba lagi"
    "duel_vs": ("DUELPAGE", False, None),                 # "VS" and the 3-2-1 before the duel
}


def duel_script():
    """Duel Pancing: the scoreboard pushes the dial down; no card, no trips; "Cari lawan" starts the next one."""
    from bot import Bot, Config, Stop
    from vision import Reading
    bad = 0
    for name, (want, board, btn) in DUEL_FRAMES.items():
        r = vision.analyze(np.asarray(Image.open(HERE / "samples" / f"{name}.png").convert("RGB")))
        ui = r.ui or {}
        ok = r.state == want and r.duel == board and (want != "FIGHT" or (r.zone == "sweet" and 0.3 < r.tension < 0.6)) \
            and (btn is None or (ui.get("what") == btn[0] and abs(ui["go"][0] - btn[1]) < 6 and abs(ui["go"][1] - btn[2]) < 6))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:18s} want={want:8s} got: {r.state} duel={r.duel} {ui if btn else ''}")
    wrong = []
    for path in sorted((HERE / "samples").glob("*.png")):  # no other screen has the scoreboard or is a duel page
        if path.stem in DUEL_FRAMES:
            continue
        frame = np.asarray(Image.open(path).convert("RGB"))
        if frame.shape[1] >= 1200 and (vision.find_duel(frame) or vision.find_duel_page(frame) is not None):
            wrong.append(path.stem)
    bad += bool(wrong)
    print(f"{'ok  ' if not wrong else 'FAIL'} duel                no other sample reads as a duel{': ' + ', '.join(wrong) if wrong else ''}")

    CARI, LAGI, XY = (609, 816), (683, 753), dict(back_xy=(40, 40), tackle_xy=(177, 841))

    def play(cfg, seconds, script, dead=False, seabed=None):
        """script: [(screen, seconds)] played in turn - lobby / result wait for their button instead.
        seabed: the depth the game's gauge gives (None: it cannot be read); act.deepest = how far the line went."""
        act, logs = FakeActions(), []
        act.deepest = 0.0
        if seabed:
            act.seabed = lambda: seabed
        bot = Bot(cfg, act, log=logs.append)
        bot.reset(0.0)
        st = {"i": 0, "t0": 0.0, "y": 0.25, "seen": 0, "hits": 0}
        now, stop = 0.0, None
        try:
            while now < seconds and st["i"] < len(script):
                screen, length = script[st["i"]]
                clicks = act.clicks[st["seen"]:]
                st["seen"] = len(act.clicks)
                go = {"lobby": CARI, "result": LAGI}.get(screen)
                if (go in clicks and not dead) if go else now - st["t0"] >= length:
                    st.update(i=st["i"] + 1, t0=now, y=0.25 if screen in ("fight", "search") else st["y"])
                    continue
                if screen in ("lobby", "result"):
                    r = Reading("DUELPAGE", ui={"go": go, "what": "cari" if screen == "lobby" else "lagi"})
                elif screen == "search":
                    r = Reading("DUELPAGE", ui={"go": None, "what": None})
                elif screen == "town":                     # the player walked off: nothing of this is the bot's
                    r = Reading("START", ui={"step": "town", "go": (1564, 854), "say": "town"})
                elif screen == "line":
                    st["y"] = min(0.694 if seabed else 0.60, st["y"] + (0.3 * 0.03 if act.held else 0.0))
                    act.deepest = max(act.deepest, st["y"])
                    r = Reading("LINE", marker_y=st["y"], duel=True, **XY)
                elif screen == "bite":
                    r = Reading("SENTAP", marker_y=st["y"], duel=True)
                elif screen == "fight":
                    r = Reading("FIGHT", zone="sweet", tension=0.3, duel=True)
                else:                                      # "landed": the fish swings in, no card
                    r = Reading("UNKNOWN", duel=True)
                bot.tick(r, now)
                now += 0.03
        except Stop as e:
            stop = str(e)
        return bot, act, logs, stop

    duel = [("line", 4.0), ("bite", 0.3), ("fight", 3.0), ("landed", 1.0), ("line", 4.0), ("bite", 0.3), ("fight", 3.0),
            ("landed", 1.0), ("line", 2.0)]
    cfg = Config(technique="lontar", spot="laut_dalam", target_depth_m=30.0, seabed_m=60.0, pump_every_s=0)
    bot, act, logs, stop = play(cfg, 120.0, [("lobby", 0), ("search", 4.0)] + duel + [("result", 0), ("search", 4.0)] + duel
                                + [("result", 0), ("search", 1.0)])
    want = ["the duel's page - waiting for the duel to start", "Cari lawan", "duel on - bottom fishing, every fish counts",
            "the duel is over (2 fish fought) - waiting for the next one", "Duel lagi",
            "duel on - bottom fishing, every fish counts", "the duel is over (2 fish fought) - waiting for the next one",
            "Duel lagi"]
    got = [m for m in logs if m in want]
    ok = (stop is None and got == want and act.clicks == [CARI, LAGI, LAGI] and bot.trip is None and bot.fights == 4
          and logs.count("lowering the line") == 6 and logs.count("strike") == 4
          and not any("line stopped" in m or "setup panel" in m or "sea map" in m for m in logs))
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} duel script         lobby -> Cari lawan -> duel -> result -> Duel lagi -> duel: "
          f"clicks={act.clicks}, fights={bot.fights}, stop={stop!r}")
    if not ok:
        print("     log: " + " | ".join(logs))

    # the bot is not to start duels: it fishes the one that is on, then waits, touching nothing - also
    # not when the player walks off into town - and stops when no duel comes
    bot, act, logs, stop = play(Config(duel_auto=False, duel_wait_s=20.0, pump_every_s=0), 120.0,
                                duel + [("result", 5.0), ("town", 5.0), ("lobby", 60.0)])
    ok = stop is not None and stop.startswith("no duel for") and not act.clicks and bot.trip is None and bot.fights == 2
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} duel script         duel_auto off: clicks={act.clicks}, fights={bot.fights}, stop={stop and stop[:40]!r}")

    # the duel's water is 5 m deep (read off the gauge): the bait stops at least 1 m above the bottom;
    # switched off, or the depth unread: down to the bottom as before
    for off, deep, lo, hi, say in ((1.0, 5.0, 3.4, 4.0, "1 m off the bottom"), (0.0, 5.0, 4.99, 5.0, "switched off: to the bottom"),
                                   (1.0, 30.0, 28.0, 29.0, "30 m of water")):
        bot, act, logs, stop = play(Config(duel_off_bottom_m=off, pump_every_s=0), 60.0, duel, seabed=deep)
        got = vision.y_to_depth(act.deepest, deep)
        ok = stop is None and lo <= got <= hi and bot.fights == 2 and (off == 0) == (not any("line stopped" in m for m in logs))
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} duel script         {say}: the line went to {got:.2f} m of {deep:g}")
        if not ok:
            print("     log: " + " | ".join(logs))

    bot, act, logs, stop = play(Config(), 120.0, [("lobby", 0)], dead=True)    # the button does nothing: four tries
    ok = stop is not None and "does not react to 'Cari lawan'" in stop and act.clicks == [CARI] * 4
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} duel script         dead button: {len(act.clicks)} clicks, stop={stop and stop[:44]!r}")
    return bad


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
    bad += protected_script()
    bad += trip_cases()
    bad += trip_script()
    bad += bait_scroll_script()
    bad += bait_run_script()
    bad += spot_script()
    bad += restart_script()
    bad += bait_change_script()
    bad += technique_script()
    bad += awake_script()
    bad += world_cases()
    bad += mekong_time_cases()
    bad += full_return_routes()
    bad += world_script()
    bad += shop_script()
    bad += giant_script()
    bad += duel_script()
    print("all good" if not bad else f"{bad} failing")
    return bad


if __name__ == "__main__":
    sys.exit(main())
