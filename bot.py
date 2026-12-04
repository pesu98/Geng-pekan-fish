"""Decision logic: turns what vision.py sees into key presses.

The game loop for bottom fishing is:
    hold Space  -> line drops           (depth marker slides down the gauge)
    wait        -> fish nibbles         (do NOT tap early, the bait gets stolen)
    SENTAP! ring-> tap Space once       (strike)
    tension dial-> hold Space to reel, let go when the dial leaves the green
    TEKAN arrow -> hold A / D (the way the arrow points) while it shows
    move card   -> do what its symbol says (swipe up = W, ...), see _card
    HENTAK!     -> press E (hard snap, when the energy bar is full)
    while reeling, W now and then pumps the rod and brings the fish up faster
    line snagged-> click Kendurkan, wait a second, click Sentap; repeat until free
    catch screen-> click "Simpan dalam peti" once, then make sure fishing resumes
    basket full -> "Ke pelabuhan", sail to the fish market, sell, fill the tank, sail back
                   to the spot, pick Pancing Dasar + bait, start again (see _trip)
`act` is any object with hold(bool), tap(), side(-1/0/1), key(name), click(x, y) - see
autofish.py for the real one and the dry-run one.
"""
from dataclasses import dataclass

from vision import depth_to_y, y_to_depth


@dataclass
class Config:
    window_title: str = "Geng Pekan"   # text in the game's browser tab title
    stage: list = None                 # [left, top, width, height] to override auto-detect
    lower_to_bottom: bool = False      # False: stop where the reel stops; True: press again to reach the seabed
    target_depth_m: float = 0.0        # stop the bait at this depth (0 = off, use lower_to_bottom)
    seabed_m: float = 60.0             # the second number on the depth gauge ("12 / 60 m")
    max_lower_s: float = 15.0
    release_on_amber: bool = True      # let go in the amber zone (False: only in the red)
    resume_tension: float = 0.50       # after letting go, reel again once tension falls to this
    use_sauk: bool = True              # press F when the landing-net ring turns teal
    use_prompts: bool = True           # answer TEKAN arrows and special-move cards
    use_hentak: bool = True            # press E when the HENTAK! button shows
    pump_every_s: float = 0.8          # press W this often while reeling (0 = never)
    ease_with_s: bool = True           # press S when the needle is in the red
    free_snag: bool = True             # snagged line: Kendurkan then Sentap (False: stop and beep)
    keep_delay_s: float = 0.8          # pause before clicking "Simpan dalam peti"
    keep_timeout_s: float = 5.0        # no fishing screen this long after the click = something is in the way, stop
    sell_when_full: bool = True        # basket full: sail to the port, sell, come back (False: stop and beep)
    refuel: bool = True                # ... and fill the tank while there ("Isi penuh")
    bait: str = "kepala"               # bait to pick when fishing starts again: kepala / kembung / "" = leave as is
    buy_bait: bool = True              # ... and buy that bait at the port (Umpan tab)
    bait_packs: int = 0                # packs per port visit; 0 = as many as were used since the last time
    spot_xy: list = None               # the fishing spot on the big sea map, as fractions of the stage
                                       # (None = Laut Dalam)
    trip_timeout_s: float = 90.0       # stop if the port run makes no progress for this long
    max_catches: int = 0               # stop after this many fish (0 = until the chest is full)
    wait_timeout_s: float = 300.0      # stop if no bite for this long (out of bait?)
    unknown_timeout_s: float = 30.0    # stop if the screen is unrecognised for this long
    tick_ms: int = 30


LAUT_DALAM = (0.4996, 0.200)           # its circle on the "Peta Laut Pusaka" map
BAITS = {"kepala": "Kepala Ayam", "kembung": "Kembung Hidup"}
BAIT_PACK = 6                          # baits in one pack of either, at the port's Umpan tab
SCENES = ("DIALOG", "SEA", "PORT", "BIGMAP", "SETUP")


class Stop(Exception):
    """Raised when the bot should pause and hand back to the player."""


class Bot:
    def __init__(self, cfg, act, log=print):
        self.cfg, self.act, self.log = cfg, act, log
        self.catches = 0
        self.fights = 0
        self.trips = 0
        self.bait_used = 0            # strikes since bait was last bought
        self.reset(0.0)

    def reset(self, now):
        self.mode = "IDLE"
        self.note = "starting"
        self.need_lower = True
        self.lowering = None
        self.reel = True
        self.release_t = 1.0
        self.line_since = None
        self.wait_since = now
        self.unknown_since = None
        self.last_fight_seen = 0.0
        self.sentap_frames = 0
        self.last_tap = 0.0
        self.last_sauk = 0.0
        self.keep_first = None
        self.keep_clicks = 0
        self.keep_clicked = None       # when "Simpan dalam peti" was last clicked
        self.keep_seen = 0.0
        self.keep_xy = self.keep_sig = None
        self.may_keep = False          # a fight was seen, so a catch screen is ours to answer
        self.snag = None
        self.snags = 0
        self.side, self.side_dir, self.side_seen = 0, 0, -9.0
        self.card = None
        self.last_hentak = self.last_pump = self.last_ease = -9.0
        self.hentaks = self.pumps = 0
        self.trip = None               # port run in progress (see _trip)
        self.act.hold(False)
        self.act.side(0)

    # ------------------------------------------------------------------ tick
    def tick(self, r, now):
        cfg = self.cfg
        if self.trip is not None and r.state in ("FIGHT", "SENTAP"):
            self._trip_end(now)
        if r.state == "FIGHT":
            if self.mode != "FIGHT":
                self.mode, self.reel, self.lowering, self.release_t = "FIGHT", True, None, 1.0
                self.hentaks = self.pumps = 0
                self.fights += 1
                self.log("fish on - fighting")
            self.last_fight_seen = now
            self.unknown_since = None
            self._fight(r, now)
            return
        if self.mode == "FIGHT":
            if now - self.last_fight_seen < 0.6:      # dial can blink for a frame
                return
            self.act.hold(False)
            self.act.side(0)
            self.side, self.card = 0, None
            self.mode, self.need_lower, self.line_since = "IDLE", True, None
            self.may_keep = True
            self.log(f"fight over ({self.hentaks} hentak, {self.pumps} pumps)")

        if self.trip is not None:
            self._trip(r, now)
            return
        if r.state == "FULL" or (r.state in SCENES and cfg.sell_when_full):
            self.act.hold(False)
            self.unknown_since, self.lowering = None, None
            if r.state == "FULL":
                if self.mode == "KEEP" and self.keep_clicked is not None:
                    self.catches += 1
                    self.log(f"catch #{self.catches} - and the basket is full")
                    if cfg.max_catches and self.catches >= cfg.max_catches:
                        raise Stop(f"reached {self.catches} catches (the basket-full card is still open)")
                if not cfg.sell_when_full:
                    raise Stop("basket full - choose on the game's card (replace a fish, release, "
                               "or go to port), then press F8")
                self.log("basket full - off to the port to sell")
            else:
                self.log("not on the fishing screen - carrying on from here")
            goal = "port" if r.state in ("FULL", "DIALOG", "PORT") or (
                r.state == "SEA" and r.ui["label"] == "masuk") else "spot"
            # picked up half-way out at sea: the port is not on the way, so nothing to sell or fill
            away = goal == "spot"
            self.trip = {"t0": now, "goal": goal, "sold": away, "fuel": away or not cfg.refuel,
                         "bait": away or not cfg.buy_bait or cfg.bait not in BAITS, "packs": None, "bought": 0,
                         "buy_at": -9.0, "key": None,
                         "since": now, "click": -9.0, "progress": now, "clicks": 0, "started": None,
                         "line": None, "picked": -9.0, "known": now}
            self.mode, self.may_keep = "TRIP", False
            self._trip(r, now)
            return

        if self.mode == "KEEP" and self.keep_clicked is not None and r.state in ("LINE", "SENTAP"):
            self.catches += 1                         # back on the fishing screen: it went in
            self.mode, self.need_lower, self.line_since, self.may_keep = "IDLE", True, None, False
            self.log(f"catch #{self.catches} stored")
            if cfg.max_catches and self.catches >= cfg.max_catches:
                raise Stop(f"reached {self.catches} catches")
        elif r.state == "KEEP" or self.mode == "KEEP":
            if self._keep(r, now):
                return

        if r.state == "SNAG":
            self.unknown_since, self.lowering, self.need_lower = None, None, False
            self._snag(r, now)
            return
        if self.snag is not None:                     # the two buttons are gone
            self.log(f"snag over after {self.snag['tries']} snap(s)")
            self.snag, self.wait_since = None, now

        if r.state == "SENTAP":
            self.unknown_since, self.lowering = None, None
            self.sentap_frames += 1
            self.note = "SENTAP!"
            # two frames in a row, so a single odd frame cannot waste the bait
            if self.sentap_frames >= 2 and now - self.last_tap >= 0.35:
                self.act.tap()
                self.last_tap = now
                self.need_lower = False
                self.bait_used += 1
                self.log("strike")
            return
        self.sentap_frames = 0

        if r.state == "LINE":
            self.unknown_since = None
            if self.line_since is None:
                self.line_since = now
            if self.need_lower or self.lowering:
                self._lower(r, now)
            else:
                self.note = f"waiting for a bite ({now - self.wait_since:.0f}s)"
                if now - self.wait_since > cfg.wait_timeout_s:
                    raise Stop(f"no bite for {cfg.wait_timeout_s:.0f}s - out of bait?")
            return

        # nothing recognisable: cut-scene, popup, menu ...
        self.act.hold(False)
        self.lowering, self.line_since = None, None
        self.note = "screen not recognised (animation or popup)"
        if self.unknown_since is None:
            self.unknown_since = now
        elif now - self.unknown_since > cfg.unknown_timeout_s:
            raise Stop("screen not recognised - a popup or menu needs you")

    # ----------------------------------------------------------------- parts
    def _keep(self, r, now):
        """Catch screen. -> True while it is being handled.

        "Simpan dalam peti" is clicked once. When the basket is full the game answers
        with a "Peti ais penuh" card (replace a fish / release the new one / go to port)
        whose buttons look the same - the bot must not click there, so after the click it
        only waits for the fishing screen and stops if that does not come back.
        """
        cfg = self.cfg
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        if self.mode != "KEEP":
            if not self.may_keep:
                raise Stop("a catch card is already open - finish it in the game, then press F8")
            self.mode, self.keep_first, self.keep_seen = "KEEP", now, now
            self.keep_clicked, self.keep_clicks = None, 0
            self.log("catch screen")
        self.note = "storing the catch"
        if self.keep_clicked is None:
            if r.state == "KEEP":
                self.keep_seen = now
                if now - self.keep_first >= cfg.keep_delay_s:
                    self._keep_click(r, now)
            elif r.state == "LINE" and now - self.keep_seen > 1.0:    # closed by the player
                self.mode, self.need_lower, self.line_since, self.may_keep = "IDLE", True, None, False
                return False
            return True
        waited = now - self.keep_clicked
        same = (r.state == "KEEP" and abs(r.keep_xy[0] - self.keep_xy[0]) <= 15
                and abs(r.keep_xy[1] - self.keep_xy[1]) <= 15 and self._same_sig(r.keep_sig))
        if same and waited > 2.5 and self.keep_clicks < 3:            # the click did not land: once more
            self._keep_click(r, now)
        elif waited > cfg.keep_timeout_s:
            if same:
                raise Stop("catch screen will not close - a popup needs you")
            raise Stop("the catch was not stored and the screen is not one the bot knows - "
                       "sort it out in the game, then press F8")
        return True

    # ------------------------------------------------------------- port run
    def _trip(self, r, now):
        """Basket full: go and sell, then come back and start fishing again.

        The bot does not follow a script; on every frame it looks at which screen is up
        and does the next thing for that screen, so it can also pick up half-way (F8
        pressed on the sea map or in the port):
            FULL    full-basket card           -> "Ke pelabuhan"
            DIALOG  "Peti penuh" on the map    -> "Belayar ke <port>"
                    "Minyak habis" (towed)     -> "Tutup", then to the port for fuel first
            SEA     sea map, boat moving       -> wait
                    stopped at the port        -> "Masuk pelabuhan" (or, once done there, open the map)
                    stopped at a fishing spot  -> "Pancing di sini"
                    stopped anywhere else      -> open the map
            PORT    port panel                 -> Jual semua, then Minyak > Isi penuh, then Belayar
            BIGMAP  big sea map                -> click the fishing spot (or the port shortcut)
            SETUP   "Nak pancing macam mana?"  -> Pancing Dasar, the bait, "Mula memancing"
        """
        cfg, t, ui, st = self.cfg, self.trip, r.ui or {}, r.state
        self.act.hold(False)
        self.act.side(0)
        if st in SCENES or st in ("FULL", "LINE"):
            t["known"] = now
        elif now - t["known"] < 0.4:                   # the map redraws its buttons: one odd frame is nothing
            return
        if now - t["t0"] > 600:
            raise Stop("port run is taking more than 10 minutes - take over, then press F8")
        key = (st, ui.get("label"), ui.get("sailing"), ui.get("tab"), "sell" in ui, "fill" in ui,
               ui.get("tile_on"), ui.get("bait_on"))
        if key != t["key"]:
            t.update(key=key, since=now, progress=now, clicks=0)
        age = now - t["since"]
        ready = age >= 0.8 and now - t["click"] >= 1.5

        def click(xy, what):
            t["clicks"] += 1
            if t["clicks"] > 4:                        # same screen, same answer, nothing happens
                raise Stop(f"port run: the game does not react to '{what}' - take over, then press F8")
            self.act.click(*xy)
            t["click"] = now
            self.log(what)

        if now - t["progress"] > cfg.trip_timeout_s:
            raise Stop(f"port run is stuck ({self.note}) - take over, then press F8")

        if st == "LINE":                               # back at the rod
            if t["line"] is None:
                t["line"] = now
            if now - t["line"] >= 1.0:
                self._trip_end(now)
            return
        t["line"] = None

        if st == "FULL":
            self.note = "basket full: leaving for the port"
            if ready:
                click(ui["port"], "Ke pelabuhan")
        elif st == "DIALOG" and ui.get("tow"):        # ran dry: the game towed the boat to the nearest pump
            self.note = "out of fuel: towed - heading for the port to fill up"
            if not cfg.refuel:
                raise Stop("out of fuel (the game towed the boat) - fill the tank, go back to the spot, then press F8")
            if t["fuel"]:
                self.log("ran out of fuel - towed by the game; to the port for fuel")
            t["fuel"], t["goal"] = False, "port"
            if ready:
                click(ui["close"], "Tutup")
        elif st == "DIALOG":
            self.note = "basket full: setting course for the port"
            t["goal"] = "port"
            if ready:
                click(ui["sail"], "Belayar ke pelabuhan")
        elif st == "SEA":
            done = t["sold"] and t["fuel"] and t["bait"]
            if ui["sailing"]:
                self.note = "sailing to the " + ("port" if t["goal"] == "port" else "fishing spot")
            elif ui["label"] == "masuk" and not done:
                self.note, t["goal"] = "at the port: going in", "port"
                if ready and age >= 1.2:
                    click(ui["go"], "Masuk pelabuhan")
            elif ui["label"] == "pancing" and t["goal"] == "spot":
                self.note = "at the fishing spot"
                if ready and age >= 1.2:
                    click(ui["go"], "Pancing di sini")
            else:                                      # not where we want to be: use the big map
                self.note = "opening the sea map"
                # after a click on the map the boat needs a moment to get going
                if ready and age >= (5.0 if t["goal"] == "port" else 1.2) and now - t["picked"] >= 5.0:
                    click(ui["map"], "open the sea map")
        elif st == "BIGMAP":
            self.note = "sea map: choosing where to go"
            if ready and now - t["picked"] >= 4.0:
                if t["goal"] == "port":
                    click(ui["port"], "map: Pelabuhan Kuala Pusaka")
                else:
                    fx, fy = cfg.spot_xy or LAUT_DALAM
                    click((fx * ui["size"][0], fy * ui["size"][1]), "map: the fishing spot")
                t["picked"] = now
        elif st == "PORT":
            self._port(t, ui, age, ready, click, now)
        elif st == "SETUP":
            self._setup(t, ui, age, ready, click, now)
        else:
            self.note = "port run: waiting for the next screen"

    def _trip_end(self, now):
        t = self.trip
        self.trips += bool(t.get("port") and t["started"])   # counts only when the port was really visited
        self.log("fishing again" if t["started"] else "back on the fishing screen")
        self.trip = None
        self.mode, self.need_lower, self.line_since, self.wait_since = "IDLE", True, None, now
        self.keep_clicked, self.snag, self.may_keep = None, None, False

    def _port(self, t, ui, age, ready, click, now):
        """Port panel: sell everything, fill the tank, buy bait, leave."""
        t["port"] = True
        if not t["sold"]:
            self.note = "port: selling the catch"
            if ui["tab"] != "jual":
                if ready:
                    click(ui["jual_tab"], "port: Jual tab")
            elif "sell" in ui:
                if ready:
                    click(ui["sell"], "Jual semua")
            elif age >= 1.5:                           # nothing (left) to sell
                t["sold"] = True
                self.log("port: basket is empty")
        elif not t["fuel"]:
            self.note = "port: filling the tank"
            if ui["tab"] != "minyak":
                if ready:
                    click(ui["minyak_tab"], "port: Minyak tab")
            elif "fill" in ui:
                if ready:
                    click(ui["fill"], "Isi penuh")
            elif age >= 3.0:                           # no "Isi penuh" button (any more): the tank is full
                t["fuel"] = True
                self.log("port: tank is full")
        elif not t["bait"]:
            if t["packs"] is None:                     # replace what the strikes used up (or the fixed number)
                t["packs"] = self.cfg.bait_packs if self.cfg.bait_packs > 0 else -(-self.bait_used // BAIT_PACK)
            name, packs = BAITS[self.cfg.bait], t["packs"]
            self.note = f"port: buying {name} ({t['bought']}/{packs} packs)"
            if packs <= 0:
                t["bait"] = True
            elif ui["tab"] != "umpan":
                if ready:
                    click(ui["umpan_tab"], "port: Umpan tab")
            elif self.cfg.bait in ui.get("buy", {}):
                t["buy_seen"] = now
                if age >= 0.8 and now - t["buy_at"] >= 0.6:
                    self.act.click(*ui["buy"][self.cfg.bait])
                    t.update(bought=t["bought"] + 1, buy_at=now, progress=now)
                    if t["bought"] >= packs:
                        t["bait"], self.bait_used = True, 0
                        self.log(f"port: bought {packs} pack(s) of {name}")
            elif age >= 3.0 and now - t.get("buy_seen", -9.0) >= 3.0:
                # no card or no gold button for it, 3 s long (the button blinks when pressed): not enough
                # Dinar, or no room for more - what is still owed is bought at the next visit
                t["bait"] = True
                self.bait_used = max(0, self.bait_used - t["bought"] * BAIT_PACK)
                self.log(f"port: cannot buy {name} here - bought {t['bought']} of {packs} pack(s)")
        else:
            self.note, t["goal"] = "port: done, casting off", "spot"
            if ready:
                click(ui["leave"], "Belayar (leave the port)")

    def _setup(self, t, ui, age, ready, click, now):
        """"Nak pancing macam mana?": Pancing Dasar, the wanted bait, then start."""
        cfg = self.cfg
        self.note = "setting up: Pancing Dasar" + (f", {BAITS[cfg.bait]}" if cfg.bait in BAITS else "")
        if ui["tile"] is None:
            if age >= 3.0:
                raise Stop("setup panel: cannot find Pancing Dasar - choose it yourself, start fishing, then press F8")
            return
        if not ui["tile_on"]:
            if ready:
                click(ui["tile"], "technique: Pancing Dasar")
            return
        if cfg.bait in BAITS:
            order = [cfg.bait] + [b for b in BAITS if b != cfg.bait]
            want = order[min(t.get("bait_i", 0), len(order) - 1)]
            if want not in ui["bait"]:
                # not in view. The list scrolls (panel since 2026-12): look 5 steps down, then 5 back
                # up; not there at all -> the other bait; neither -> stop
                if age < 1.0 or now - t.get("scroll_at", 0.0) < 0.7:
                    return
                n = t.get("scrolls", 0)
                if ui.get("scroll") is not None and n < 10:
                    if n == 0:
                        self.log(f"bait list: looking for {BAITS[want]}")
                    self.act.scroll(ui["scroll"][0], ui["scroll"][1], 1 if n < 5 else -1)
                    t.update(scrolls=n + 1, scroll_at=now, progress=now)
                elif want != order[-1]:
                    t.update(bait_i=order.index(want) + 1, scrolls=0)
                elif age >= 3.0:
                    raise Stop("setup panel: no Kepala Ayam or Kembung Hidup on the bait list - "
                               "choose a bait yourself, start fishing, then press F8")
                return
            if ui["bait_on"] != want:
                if ready:
                    click(ui["bait"][want], f"bait: {BAITS[want]}")
                return
        if ready:
            click(ui["start"], "Mula memancing")
            t["started"] = now

    def _snag(self, r, now):
        """Line caught on the seabed. The game wants: Kendurkan (slacken), let the hook
        drop for 0.7-1.7 s, then Sentap. A snap outside that window, or pulling on the
        line, only strains it - so Space stays up and the snap is timed off the moment
        the button changes to "Sentap"."""
        self.act.hold(False)
        s = self.snag
        if s is None:
            if not self.cfg.free_snag:
                raise Stop("line snagged - free it in the game (Kendurkan, then Sentap), then press F8")
            s = self.snag = {"t0": now, "tries": 0, "click": -9.0, "narrow": None, "sent": False}
            self.snags += 1
            self.log("line snagged - slacken, then snap")
        self.note = f"snagged: freeing the line (snap {s['tries'] + (0 if s['sent'] else 1)})"
        if not r.snag_narrow:                         # button says Kendurkan
            s["narrow"], s["sent"] = None, False
            if now - s["t0"] > 0.5 and now - s["click"] > 0.8:
                self.act.click(*r.snag_xy)
                s["click"] = now
        else:                                         # button says Sentap
            if s["narrow"] is None:
                s["narrow"] = now
            if not s["sent"] and now - s["narrow"] >= 1.05:
                self.act.click(*r.snag_xy)
                s["click"], s["sent"] = now, True
                s["tries"] += 1
                self.log(f"snap #{s['tries']}")

    def _keep_click(self, r, now):
        self.act.click(*r.keep_xy)
        self.keep_clicked, self.keep_xy, self.keep_sig = now, r.keep_xy, r.keep_sig
        self.keep_clicks += 1

    def _same_sig(self, sig):
        a = self.keep_sig
        if a is None or sig is None or len(a) != len(sig):
            return a is None and sig is None
        return sum(abs(p - q) for p, q in zip(a, sig)) / len(a) <= 10

    def _lower(self, r, now):
        L = self.lowering
        cfg = self.cfg
        target_y = depth_to_y(cfg.target_depth_m, cfg.seabed_m) if cfg.target_depth_m > 0 and cfg.seabed_m > 0 else None
        where = (lambda y: f" at about {y_to_depth(y, cfg.seabed_m):.0f} m") if target_y else (lambda y: "")
        if L is None:
            if now - self.line_since < 0.4:           # let the scene settle
                return
            if target_y is not None and r.marker_y >= target_y - 0.004:
                self.need_lower, self.wait_since = False, now
                self.log(f"line already{where(r.marker_y)} - waiting for a bite")
                return
            self.lowering = {"t0": now, "y": r.marker_y, "moved": now, "pass": 1, "resume": None,
                             "prev": (now, r.marker_y)}
            self.act.hold(True)
            self.note = "lowering the line"
            self.log("lowering the line")
            return
        if L["resume"] is not None:                   # short gap between two presses
            if now >= L["resume"]:
                L.update(t0=now, moved=now, resume=None, prev=(now, r.marker_y))
                self.act.hold(True)
            return
        if r.marker_y > L["y"] + 0.002:
            L["y"], L["moved"] = r.marker_y, now
        pt, py = L["prev"]
        speed = max(0.0, (r.marker_y - py) / (now - pt)) if now > pt else 0.0
        L["prev"] = (now, r.marker_y)
        # let go one frame early: the line keeps running until the key-up lands
        if target_y is not None and r.marker_y + speed * 0.035 >= target_y:
            self.act.hold(False)
            self.lowering, self.need_lower, self.wait_since = None, False, now
            self.log(f"line stopped{where(r.marker_y)} - waiting for a bite")
            return
        held = now - L["t0"]
        if (held > 0.8 and now - L["moved"] > 0.5) or held > cfg.max_lower_s:
            self.act.hold(False)
            short = target_y is not None and r.marker_y < target_y - 0.008
            # the reel stopped by itself (it does so part-way, sometimes more than once): press again,
            # as long as the last press still took the bait deeper
            if (cfg.lower_to_bottom or short) and L["pass"] < 5 and r.marker_y > L.get("pass_y", -1.0) + 0.004:
                L.update({"pass": L["pass"] + 1, "resume": now + 0.25, "pass_y": r.marker_y})
                return
            self.lowering, self.need_lower, self.wait_since = None, False, now
            self.log(f"line is down{where(r.marker_y)} - waiting for a bite")

    def _fight(self, r, now):
        zone, t = r.zone, r.tension
        reel = self.reel
        # After letting go, wait for the needle to drop well back into the green
        # (zone borders move with the fish and the brake, so this is relative).
        resume_at = min(self.cfg.resume_tension, self.release_t - 0.12)
        if zone == "danger" or (zone == "warn" and self.cfg.release_on_amber):
            reel = False
        elif zone in ("slack", "neutral"):
            reel = True
        elif zone in ("sweet", "warn") and not reel and t <= resume_at:
            reel = True
        if self.reel and not reel:
            self.release_t = t
        self.reel = reel
        hold, side, extra = reel, 0, ""
        if self.cfg.use_prompts:
            # TEKAN arrow: pull the rod the way it points for as long as it shows
            if r.tekan:
                self.side_dir, self.side_seen = r.tekan, now
            if now - self.side_seen < 0.25:           # bridges a blink of the prompt
                side = self.side_dir
            c_hold, c_side, extra = self._card(r.card, now)
            if c_hold is not None:
                hold = c_hold
            if c_side is not None:
                side = c_side
            if zone == "danger":                      # never hold into the red, whatever the card says
                hold = False
        self.act.hold(hold)
        if side != self.side:
            self.act.side(side)
            self.side = side
        calm = zone in ("slack", "neutral", "sweet")
        if self.cfg.use_hentak and r.hentak and calm and now - self.last_hentak > 0.5:
            self.act.key("E")                         # hard snap: takes a chunk off the fish
            self.last_hentak = now
            self.hentaks += 1
            self.log("HENTAK (E)")
        if self.card is None:                         # W / S mean something else during a move
            if (self.cfg.pump_every_s > 0 and hold and calm and t <= resume_at
                    and now - self.last_pump >= self.cfg.pump_every_s):
                self.act.key("W")                     # pump: lifts the fish faster
                self.last_pump = now
                self.pumps += 1
            elif self.cfg.ease_with_s and zone == "danger" and now - self.last_ease > 0.6:
                self.act.key("S")                     # bow the rod: sheds tension
                self.last_ease = now
        self.note = (f"fighting: {zone} {t * 100:.0f}% -> {'REEL' if hold else 'let go'}"
                     + ("", " + pull right (D)", " + pull left (A)")[side] + extra)
        if r.sauk and self.cfg.use_sauk and now - self.last_sauk > 0.6:
            self.act.key("F")
            self.last_sauk = now
            self.log("net (SAUK)")

    def _card(self, card, now):
        """Special-move card -> (Space override or None, side override or None, note).

        The card first shows a warning (timer ring full), then the move runs and
        the ring drains; its symbol says what to do:
            atas  swipe up   -> W, repeatedly      bawah swipe down -> S, on the beat
            kiri / kanan     -> hold A / D         tekan            -> one fresh tap of Space
            tahan / lepas    -> hold / let go      hijau            -> keep the needle in the green
        """
        c = self.card
        if card is None:
            if c is not None and now - c["seen"] > 0.4:
                self.log(f"special move over ({c['presses']} presses)")
                self.card = None
            return None, None, ""
        if c is None:
            c = self.card = {"t0": now, "seen": now, "armed": False, "key": None, "since": now,
                             "presses": 0, "last": -9.0, "next": 0.0, "tapped": False,
                             "went": False, "done": False}
        c["seen"] = now
        if card.ready and c["went"]:                  # ring full again = the game shows the result
            if not c["done"]:
                c["done"] = True
                self.log("special move answered")
            return None, None, " | move done"
        if card.ready:
            c["armed"] = True
        # the card slides in over a few frames: trust "go" only after the warning was seen
        go = not card.ready and (c["armed"] or now - c["t0"] > 0.6)
        sig = card.signal
        if (sig, go) != c["key"]:
            c.update(key=(sig, go), since=now, tapped=False, next=now + 0.55)
            self.log(f"special move: {sig}" + ("" if go else " (get ready)"))
        if not go:
            return (False if sig == "tekan" else None), None, f" | get ready: {sig}"
        c["went"] = True
        note = f" | move: {sig}"
        age = now - c["since"]
        if age < 0.05:                                # one more frame to be sure
            return (False if sig == "tekan" else None), None, note
        if sig == "atas":
            if now - c["last"] >= 0.22:
                self.act.key("W")
                c["last"] = now
                c["presses"] += 1
        elif sig == "bawah":                          # jumps come about every 1.3 s
            if now >= c["next"]:
                self.act.key("S")
                c["next"] = now + 1.3
                c["presses"] += 1
        elif sig == "kiri":
            return None, -1, note
        elif sig == "kanan":
            return None, 1, note
        elif sig == "tekan":
            if not c["tapped"] and age >= 0.2:
                self.act.tap()
                c["tapped"] = True
                c["presses"] += 1
            return False, None, note                  # Space stays up so the tap is a single press
        elif sig == "tahan":
            return True, None, note
        elif sig == "lepas":
            return False, None, note
        return None, None, note
