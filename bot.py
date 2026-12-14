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
    protected animal on the hook (turtle) -> "Potong tali", hold "Tahan untuk lepaskan",
                   then "Teruskan" on the card after it (see _protected)
    basket full -> "Ke pelabuhan", sail to the fish market, sell, fill the tank, sail back
                   to the spot, pick Pancing Dasar + bait, start again (see _trip)
`act` is any object with hold(bool), tap(), side(-1/0/1), key(name), click(x, y),
press(x, y) / unpress() (mouse button kept down) - see
autofish.py for the real one and the dry-run one.
"""
from dataclasses import dataclass

from vision import GAUGE_TOP, depth_to_y, y_to_depth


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
    release_small: bool = True         # small fish (the game lights up "Lepaskan"): let it go; False: keep it anyway
    keep_min_dinar: float = 100.0      # keep only fish the card prices at this many Dinar or more, let the rest go
                                       # (0 = off: keep everything, apart from release_small)
    buy_bait_pcs: int = 60             # at the port, after selling and fuel: buy this much of the chosen bait (0 = none)
    stock_pcs: int = 1000              # "stock up" (Bot.stock_up): about this many pieces of every bait in one go
    sell_when_full: bool = True        # basket full: sail to the port, sell, come back (False: stop and beep)
    release_when_full: bool = False    # basket full: let the new fish go instead (the card's "Lepaskan <fish>") and
                                       # fish on - no port run for a full basket; the chest stays as it is
    refuel: bool = True                # ... and fill the tank while there ("Isi penuh")
    bait: str = "kepala"               # bait to pick when fishing starts again (a key of BAIT_INFO), "" = leave as is
    bait_backup: str = "auto"          # second choice when the first is not on the list; "" = none, "auto" = see bait_order
    technique: str = "dasar"           # how to fish: a key of TECHS (the tile on the setup panel)
    apollo_wait_s: float = 8.0         # Apollo: once the first fish is on, give the other hooks this long, then reel in
    chase_birds: bool = True           # Tunda: click "Kejar burung!" when the game offers it
    lontar_style: str = "auto"         # Lontar: how the lure is reeled in, a key of LURE_STYLES
    spot: str = "laut_dalam"           # where to fish: a key of SPOTS; "" = wherever the boat is (see spot_xy)
    spot_depths: dict = None           # {spot: [seabed_m, target_depth_m]} as last set for each spot
    spot_xy: list = None               # with spot "": the map point to sail back to after the port (None = Laut Dalam)
                                       # (None = Laut Dalam)
    sea_time: str = ""                 # home sea: the time of day to fish in, a key of SEA_TIMES ("" = as it comes);
                                       # whenever the game's clock has moved on, the bot sets it back ("Tukar waktu":
                                       # the clock above the sea map). Background mode only.
    world_shop: bool = True            # a spot in another world: sell and buy bait at Ah Seng's shop in town
                                       # (False: at the home port, as for the spots at home)
    trip_timeout_s: float = 90.0       # stop if the port run makes no progress for this long
    max_catches: int = 0               # stop after this many fish (0 = until the chest is full)
    wait_timeout_s: float = 300.0      # stop if no bite for this long (out of bait?)
    unknown_timeout_s: float = 30.0    # stop if the screen is unrecognised for this long
    duel_auto: bool = True             # Duel Pancing: start the next duel itself - "Cari lawan" in the lobby,
                                       # "Duel lagi" on the result page (False: wait for the player to do it)
    duel_off_bottom_m: float = 1.0     # in a duel stop the bait this far above the bottom (0 = down to the bottom)
    duel_wait_s: float = 600.0        # ... and wait this long for a duel to start before stopping
                                       # (0 = stop as soon as a duel is over)
    tick_ms: int = 30
    # background mode (bgchrome.py): the game in the bot's own Chrome window, played without the
    # real mouse / keyboard and without that window being in front
    background: bool = False
    hide_window: bool = False          # keep that window off the screen (it still draws there)
    keep_awake: bool = True            # while the bot runs, Windows is not to call the PC idle (see Runner._awake)
    mute_game: bool = True             # start that Chrome muted
    debug_port: int = 9333             # its DevTools port (this PC only)
    chrome_path: str = ""              # chrome.exe; "" = find it
    game_url: str = "https://gengpekan.appcademy.app"


# Times of day of the home sea (Config.sea_time): key (the game's own "fasa") -> name in the game.
# The clock above the sea map opens "Tukar waktu", which jumps to one of them: Subuh 6:00, Pagi 8:00,
# Tengah hari 12:30, Petang 4:30, Maghrib 6:45, Malam 8:30. A time lasts: subuh 5:30-7, pagi 7-12,
# tengahari 12-2, petang 2-6:45, maghrib 6:45-8, malam 8-5:30 (read from the game's script).
SEA_TIMES = {"subuh": "Subuh", "pagi": "Pagi", "tengahari": "Tengah hari", "petang": "Petang",
             "maghrib": "Maghrib", "malam": "Malam"}
LAUT_DALAM = (0.4996, 0.200)           # its circle on the "Peta Laut Pusaka" map
# Fishing spots: key -> (name in the game, where to click on the "Peta Laut Pusaka" map as fractions of the
# stage, depth in m, depth to stop the bait at). The depths are what the sea map showed at low tide - the
# game adds a metre or so at high tide - and about two thirds of that; both can be changed per spot in the
# control window (Config.spot_depths).
SPOTS = {
    "laut_dalam": ("Laut Dalam", LAUT_DALAM, 60, 41),
    "pulau_pusaka": ("Pulau Pusaka", (0.3407, 0.3578), 12, 8),
    "unjam_tok_wan": ("Unjam Tok Wan", (0.6309, 0.4347), 23, 16),
    "terumbu_pusaka": ("Terumbu Pusaka", (0.5630, 0.5796), 10, 7),
    "kelong_pak_mail": ("Kelong Pak Mail", (0.4753, 0.6026), 9, 6),
    "muara_kuala_pusaka": ("Muara Kuala Pusaka", (0.3790, 0.6926), 3, 2),
    # Boat marker on the mini-map in spot_hutan_bakau.png, projected onto trip_map.png.
    "hutan_bakau": ("Hutan Bakau", (0.3695, 0.7105), 2, 1),
    "sungai_pusaka": ("Sungai Pusaka", (0.3889, 0.7958), 4, 3),
    "pantai_pasir": ("Pantai Pasir", (0.6457, 0.7036), 3, 2),
}


# ---- the other worlds: "Pintu Dunia" on the sea map (at the jetty and at the port), "Ekspedisi" on the
# town's menu. WORLDS.md has what the bot knows about them. world -> (name, how its boat gets to a spot:
# "steer" = driven by hand along the guide card, "river" = pick a lubuk and the perahu goes there by
# itself, "chart" = Semporna's sea chart)
WORLDS = {"kenyir": ("Tasik Kenyir", "steer"), "rajang": ("Sungai Rajang", "river"),
          "semporna": ("Laut Semporna", "chart"), "mekong": ("Sungai Mekong", "river")}
# their fishing spots: key -> (name, world, the spot's row on the boat view's list of places (a label of
# vision.BOAT_ROWS; None = the one stop on Semporna's chart), depth in m, depth to stop the bait at)
WORLD_SPOTS = {
    "kenyir_rumah_bot": ("Kenyir: Rumah bot", "kenyir", "ks_rumah_bot", 8, 5),
    "kenyir_tunggul_mati": ("Kenyir: Tunggul mati", "kenyir", "ks_tunggul_mati", 8, 5),
    "kenyir_teluk_sunyi": ("Kenyir: Teluk sunyi", "kenyir", "ks_teluk_sunyi", 6, 4),
    "kenyir_lubuk_dalam": ("Kenyir: Lubuk dalam", "kenyir", "ks_lubuk_dalam", 15, 10),
    "kenyir_tanjung_batu": ("Kenyir: Tanjung batu", "kenyir", "ks_tanjung_batu", 9, 6),
    "rajang_jeti": ("Rajang: Jeti Rumah Panjang", "rajang", "rs_jeti", 4, 3),
    "rajang_kuala": ("Rajang: Kuala Anak Sungai", "rajang", "rs_kuala", 9, 6),
    "rajang_teduhan": ("Rajang: Teduhan Buah", "rajang", "rs_teduhan", 6, 4),
    "semporna_unjam": ("Semporna: Unjam laut dalam", "semporna", None, 18, 12),
    "mekong_tebing": ("Mekong: Tebing Pulau Koh Preah", "mekong", "ms_tebing", 6, 4),
    "mekong_bibir": ("Mekong: Bibir Lubuk", "mekong", "ms_bibir", 28, 19),
    "mekong_hujung": ("Mekong: Hujung Beting", "mekong", "ms_hujung", 4, 3),
    "mekong_tepi": ("Mekong: Tepi Lubuk Kampi", "mekong", "ms_tepi", 14, 9),
}
# world -> techniques its setup panel offers but the bot cannot play there: the fishing screen of Kenyir and
# the rivers has no aim ring / reel button the way the home sea's has (see WORLDS.md)
WORLD_NO_PLAY = {"kenyir": ("lontar",), "rajang": ("lontar",), "mekong": ("lontar",)}
# Lontar: how the lure is reeled in (Config.lontar_style), see Bot._lure
LURE_STYLES = {"auto": "Auto: fast, then twitch when a fish follows",
               "laju": "Always fast (karau laju)",
               "sentak": "Always twitch (sentak-sentak)",
               "perlahan": "Always slow (karau perlahan)"}
LURE_SAY = {"laju": "fast reeling (karau laju)", "sentak": "twitching (sentak-sentak)",
            "perlahan": "slow reeling (karau perlahan)"}
WORLD_LAND = {"kenyir": "kenyir_rumah_bot"}   # the spot a world's "Pergi memancing" opens the setup panel at
# every place the bot can be told to fish at: key -> (name, depth in m, depth to stop the bait at)
PLACES = {**{k: (v[0], v[2], v[3]) for k, v in SPOTS.items()},
          **{k: (v[0], v[3], v[4]) for k, v in WORLD_SPOTS.items()}}


def spot_point(cfg):
    """Where the bot clicks on the big map to sail to the fishing spot."""
    return SPOTS[cfg.spot][1] if cfg.spot in SPOTS else tuple(cfg.spot_xy or LAUT_DALAM)


def spot_world(cfg):
    """The world the chosen spot lies in (a key of WORLDS); None = the home sea."""
    return WORLD_SPOTS[cfg.spot][1] if cfg.spot in WORLD_SPOTS else None


def spot_depths(cfg, key):
    """(seabed m, bait depth m) for a spot: what was last set for it in the control window, else its defaults."""
    saved = (cfg.spot_depths or {}).get(key)
    return (float(saved[0]), float(saved[1])) if saved else (float(PLACES[key][1]), float(PLACES[key][2]))
# bait: key -> (name in the game, pieces in one pack at the port's bait shop - one click on "Beli" buys a pack)
BAIT_INFO = {"kepala": ("Kepala Ayam", 6), "kembung": ("Kembung Hidup", 6), "udang_hidup": ("Udang Hidup", 10),
             "udang_kecil": ("Udang Kecil", 20), "sotong": ("Sotong Potong", 10), "tamban": ("Tamban Hidup", 8),
             "cacing": ("Cacing Laut", 15), "ketam": ("Ketam Kecil", 6), "kelapa": ("Isi Kelapa", 10),
             "ara": ("Buah Ara", 10), "roti": ("Roti", 20)}
# (the other worlds fish with the same baits under their own names - "Udang Sungai" is Udang Hidup,
# "Cacing Tanah" Cacing Laut, "Hati Ayam" Kepala Ayam, "Buah Hutan" Buah Ara, "Ikan Umpan Hidup" (once "Ikan Riel Hidup") Tamban
# Hidup, "Doh Roti" Roti - and they are bought at the home port like any other: see WORLDS.md)
BAITS = {k: v[0] for k, v in BAIT_INFO.items()}
BAIT_PACK = {k: v[1] for k, v in BAIT_INFO.items()}
# world -> the baits its setup panel lists, under the names they carry there (in the panel's order).
# A world that is not here (the home sea, Semporna) lists the home baits under the home names.
WORLD_BAITS = {
    "kenyir": {"udang_hidup": "Udang Sungai", "cacing": "Cacing Tanah", "kepala": "Hati Ayam",
               "ara": "Buah Ara Hutan", "kelapa": "Isi Kelapa"},
    "rajang": {"udang_hidup": "Udang Sungai", "cacing": "Cacing Tanah", "ara": "Buah Hutan", "roti": "Roti"},
    "mekong": {"udang_hidup": "Udang Sungai", "tamban": "Ikan Umpan Hidup", "cacing": "Cacing Tanah",
               "kepala": "Kepala Ayam", "ara": "Buah Hutan", "kelapa": "Isi Kelapa", "roti": "Doh Roti"},
}


def spot_baits(spot):
    """The baits the control window offers for a fishing spot: key -> the name the game shows there."""
    world = WORLD_SPOTS[spot][1] if spot in WORLD_SPOTS else None
    return dict(WORLD_BAITS.get(world, BAITS))


# Fishing techniques (the tiles on the setup panel) the bot can play: key -> name in the game.
#   dasar      hold Space: the line drops; wait; SENTAP! ring -> tap                    (see the top of this file)
#   jigging    hold Space: the jig drops to the seabed; then tap on the beat - while the cursor
#              crosses the green part of the rhythm bar; the jig climbs a little with every tap,
#              S sends it down again; SENTAP! ring -> tap                               (see _jig)
#   apollo     hold Space: the rig drops; fish hook themselves one by one (a "GULUNG" button
#              shows); after a while hold Space to reel them in                         (see _apollo)
#   tunda      the boat trolls by itself; "SAMBAR JORAN!" button -> click it            (see _troll)
#   pelampung  tap Space: cast; the float goes under, a ring shrinks -> tap while it is
#              green                                                                    (see _float)
#   lontar     drag the mouse back and let go: cast (the aim ring turns green on the fish
#              structure); hold Space: reel the lure back; a fish that follows it strikes    (see _lontar)
# Every one of them ends in the same fight (tension dial) and the same catch card.
TECHS = {"dasar": "Pancing Dasar", "jigging": "Jigging", "tunda": "Tunda", "pelampung": "Pelampung",
         "apollo": "Apollo", "lontar": "Lontar"}
# the baits (of those the bot knows) each technique's list on the setup panel can hold; lures that never
# run out ("kekal": Jig Logam, Umpan Tiruan, Sesudu Berkilat, the Apollo rig) are left as the game picks them
TECH_BAITS = {"dasar": tuple(BAITS), "jigging": (), "tunda": ("tamban",),
              "pelampung": ("udang_kecil", "udang_hidup", "cacing", "kelapa", "roti", "ara", "tamban"),
              "apollo": (), "lontar": ()}


# what the control window says about each technique
TECH_HINT = {
    "dasar": "bottom line: the bait stops at the depth below",
    "jigging": "a lure, dropped to the seabed and tapped on the beat - no bait needed, depth not used",
    "tunda": "trolling: the boat drags a lure (Tamban Hidup if that is the bait) - depth not used",
    "pelampung": "float: cast, strike when it goes under - bait: Udang, Cacing Laut, Isi Kelapa, else the game's pick",
    "apollo": "several hooks at the depth below - no bait needed; every fish that comes up is kept",
    "lontar": "casting: a lure thrown at the fish structure and reeled back - needs the Casting rod; no bait, depth not used",
}
# spot -> techniques the game does not offer there (the tile is locked): Pantai Pasir is fished from the beach
SPOT_NO_TECH = {"pantai_pasir": ("tunda",),
                **{k: ("tunda",) if v[1] == "semporna" else ("jigging", "tunda", "apollo") for k, v in WORLD_SPOTS.items()}}


def technique(cfg):
    return cfg.technique if cfg.technique in TECHS else "dasar"


def tech_baits(cfg):
    """bait_order, less the baits the chosen technique has no use for ([] = it fishes with a lure)."""
    return [b for b in bait_order(cfg) if b in TECH_BAITS[technique(cfg)]]


def spare_bait(cfg):
    """With no bait chosen in the control window the game fishes with what is in stock; when that is
    all gone, this is the bait the bot buys so the fishing goes on (None = the technique takes none):
    Buah Ara in the other worlds ("Buah Hutan" there), Kepala Ayam / Udang Hidup at home."""
    takes = TECH_BAITS[technique(cfg)]
    first = ("ara",) if spot_world(cfg) else ("kepala", "udang_hidup")
    return next((b for b in first + ("tamban",) if b in takes), None)


def bait_order(cfg):
    """The baits to look for on the setup panel, first choice first: cfg.bait, then cfg.bait_backup.
    "auto" as the backup is the other one of Kepala Ayam / Kembung Hidup (what the bot always did)."""
    if cfg.bait not in BAITS:
        return []
    second = {"kepala": "kembung", "kembung": "kepala"}.get(cfg.bait) if cfg.bait_backup == "auto" else cfg.bait_backup
    return [cfg.bait] + ([second] if second in BAITS and second != cfg.bait else [])
SCENES = ("DIALOG", "SEA", "PORT", "BIGMAP", "SETUP", "LEAVE", "START", "WORLDS", "BOAT", "SBOAT", "CHART", "SHOP")


class Stop(Exception):
    """Raised when the bot should pause and hand back to the player."""


class Bot:
    def __init__(self, cfg, act, log=print):
        self.cfg, self.act, self.log = cfg, act, log
        # watch-only run: nothing is sent, so a screen that stays put after a "click" says
        # nothing about the game - name the click instead of counting it and giving up
        self.dry = not getattr(act, "sends_input", True)
        self.catches = 0
        self.released = 0
        self.fights = 0
        self.trips = 0
        self.saved = 0                 # protected animals set free
        self.bait_fetched = False      # a silent line already sent the bot for bait; cleared by the next bite
        self.stock = None              # baits a stock-up trip is still to be started for (see stock_up)
        self.at_spot = None            # the spot the sea map last named (see vision.find_spot); None = not known
        self.bait_cfg = None           # cfg.bait when the bait was last chosen on the setup panel; None = not looked yet
        self.reset(0.0)

    def _here(self):
        """True when the boat is where the bot is meant to fish, as far as it knows."""
        return self.cfg.spot not in PLACES or self.at_spot == self.cfg.spot

    def _shop_run(self, t=None):
        """True when a trip's errands (selling, bait) are for Ah Seng's shop in town and not for the
        home port: a spot in another world is chosen, the setting allows it, the bot can type the
        shop's name into the town's search panel (only its own Chrome window takes text), and the
        shop has not let it down on this trip."""
        t = self.trip if t is None else t
        return bool(spot_world(self.cfg) and self.cfg.world_shop and getattr(self.act, "can_type", False)
                    and not (t or {}).get("noshop"))

    def _helm(self, turn, go):
        """A boat that is steered by hand: A / D held to turn (-1 / +1), W held to move."""
        self.act.side(turn)
        self.act.throttle(go)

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
        self.releasing = self.keep_released = False   # this catch card: answer with "Lepaskan" / did so
        self.keep_wait = False         # ... its price is not read yet
        self.keep_read, self.keep_read_t, self.keep_price = None, 0.0, ""
        self.may_keep = False         # a fight was seen, so a catch screen is ours to answer
        self.full = None               # the full-basket card while it is answered with "Lepaskan" (release_when_full)
        self.snag = None
        self.snags = 0
        self.side, self.side_dir, self.side_seen = 0, 0, -9.0
        self.card = None
        self.last_hentak = self.last_pump = self.last_ease = -9.0
        self.hentaks = self.pumps = 0
        self.held = None               # since when a technique's own code keeps Space down (jig going down, Apollo coming up)
        self.jig = None                # Jigging: see _jig
        self.apollo = None             # Apollo: fish are on the hooks, see _apollo
        self.multi = None              # Apollo: the list of fish that came up together is open, see _multi
        self.lon = None                # Lontar: see _lontar
        self.float_side = None         # Pelampung: [since when the float moves sideways, struck], see _float
        self.last_grab = self.last_cast = -9.0
        self.trip = None               # port run in progress (see _trip)
        self.trip_bite = 0             # frames in a row that showed a bite or a fight during one
        self.prot = None               # a protected animal is being set free (see _protected)
        self.giant = None              # a Mekong giant is being handed to the tagging team (see _giant)
        self.snap = None               # a name: the runner keeps the frame just read as stops/<name>-<time>.png
        self.duel = None               # Duel Pancing: a duel is on, or the bot waits for the next one (see _duel)
        self.act.hold(False)
        self._helm(0, False)
        self.act.unpress()

    # ------------------------------------------------------------------ tick
    def tick(self, r, now):
        cfg = self.cfg
        if (r.duel or r.state == "DUELPAGE" or self.duel is not None) and self._duel(r, now):
            return
        if r.state == "KEEP":
            # Two buttons, "Simpan dalam peti" and "Lepaskan"; pick the one the settings ask for.
            self.releasing, self.keep_wait = self._judge(r, now)
            if self.releasing:
                r.keep_xy, r.keep_sig = r.release_xy, r.release_sig
        if self.trip is not None and r.state in ("FIGHT", "SENTAP"):
            self.trip_bite += 1
            if self.trip_bite < 3:                     # a screen that fades in can look like a dial for a frame
                return
            if self.trip.get("rebait"):
                self.bait_cfg = "?"                    # a bite got in the way of the new bait: after this fish, then
            self._trip_end(now)
        if r.state not in ("FIGHT", "SENTAP"):
            self.trip_bite = 0
        if r.state != "LINE":
            self.held = None                           # every other screen lets go of Space itself, or holds it its own way
        if self.lon is not None and (r.state != "WAIT" or r.tech != "lontar"):
            if self.lon["step"] is not None:           # half-way through aiming: letting go casts wherever it points
                self.act.unpress()
                self.lon.update(step=None, cast=now)
            if r.state not in ("FIGHT", "UNKNOWN"):
                self.act.hold(False)
        if r.state == "FIGHT":
            if self.mode != "FIGHT":
                self.mode, self.reel, self.lowering, self.release_t = "FIGHT", True, None, 1.0
                self.apollo = None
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
            self.wait_since = now                      # that was a bite (Lontar has no lowering that would restart the clock)
            self.log(f"fight over ({self.hentaks} hentak, {self.pumps} pumps)")

        if (r.state == "PROTECTED" or self.prot is not None) and self._protected(r, now):
            return
        if (r.state == "GIANT" or self.giant is not None) and self._giant(r, now):
            return
        if self.trip is not None:
            self._trip(r, now)
            return
        if self.full is not None and r.state not in ("FULL", "UNKNOWN"):
            f, self.full = self.full, None             # the full-basket card is gone
            if f["clicks"] and r.state in ("LINE", "SENTAP", "WAIT"):   # ... and the fishing screen is back
                self.mode, self.need_lower, self.line_since, self.may_keep = "IDLE", True, None, False
                self.keep_clicked, self.wait_since = None, now
                self.released += 1
                self.log(f"fish let go{f['price'] and ' - ' + f['price']} - the basket is full ({self.released} so far)")
        if r.state == "FULL" and cfg.release_when_full and self._full_release(r, now):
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
            elif r.state == "START":
                self.log("the game was restarted - back out to sea")
            else:
                self.log("not on the fishing screen - carrying on from here")
            goal = "port" if r.state in ("FULL", "DIALOG", "PORT") or (
                r.state == "SEA" and r.ui["label"] == "masuk") else "spot"
            # picked up half-way out at sea: the port is not on the way, so nothing to sell or fill
            self._trip_start(now, goal, away=goal == "spot")
            self._trip(r, now)
            return

        if self.mode == "KEEP" and self.keep_clicked is not None and r.state in ("LINE", "SENTAP", "WAIT"):
            self.mode, self.need_lower, self.line_since, self.may_keep = "IDLE", True, None, False
            if self.keep_released:                    # back on the fishing screen without it
                self.released += 1
                self.log(f"fish let go{self.keep_price and ' - ' + self.keep_price} ({self.released} so far)")
            else:
                self.catches += 1                     # back on the fishing screen: it went in
                self.log(f"catch #{self.catches} stored{self.keep_price and ' - ' + self.keep_price}")
                if cfg.max_catches and self.catches >= cfg.max_catches:
                    raise Stop(f"reached {self.catches} catches")
        elif r.state == "KEEP" or self.mode == "KEEP":
            if self._keep(r, now):
                return

        if r.state == "MULTI":
            self._multi(r, now)
            return
        if self.multi is not None and r.state in ("LINE", "WAIT", "SENTAP"):
            n, self.multi = self.multi["fish"], None
            self.catches += n
            self.need_lower, self.line_since, self.may_keep = True, None, False
            self.log(f"{n} fish stored (catch #{self.catches})")
            if cfg.max_catches and self.catches >= cfg.max_catches:
                raise Stop(f"reached {self.catches} catches")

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
                self.bait_fetched = False
                self.log("strike")
            return
        self.sentap_frames = 0

        if r.state in ("LINE", "WAIT"):
            self.unknown_since = None
            tech = technique(cfg)
            if r.duel:
                # A duel: the game sets bottom fishing with a bait of its own and shows no tackle
                # card; the spot, the technique and the bait of the control window do not apply.
                if self.line_since is None:
                    self.line_since = now
                if self.need_lower or self.lowering:
                    self._lower(r, now)
                else:
                    self._bide(r, now, "duel: waiting for a bite")
                return
            if not self._here() and r.back_xy is not None and not self.dry:
                # Another spot is chosen, or the bot was just started: the fishing screen does not
                # tell it where the boat is, the sea map does. Back arrow, "Balik ke laut", then
                # either straight back in (right spot) or over the big map to the chosen one.
                name = PLACES[cfg.spot][0]
                self.log(f"off to {name}" if self.at_spot else f"leaving the fishing screen, to see if this is {name}"
                         if cfg.spot in WORLD_SPOTS else f"to the sea map, to see if this is {name}")
                self._trip_start(now, "spot", away=True)
                self.trip.update(why="changing spot" if self.at_spot else "checking the spot", leave=Stop(
                    f"cannot leave the fishing screen for {name} - sail there yourself, then press F8"))
                return
            if self.stock and r.back_xy is not None and not self.dry:
                # "Stock up" was pressed in the control window: one trip to the shop (Ah Seng's from
                # another world, else the home port) that buys every bait, one after the other
                todo, self.stock = self.stock, None
                self.log(f"stock up: off to {'Ah Seng' + chr(39) + 's shop' if self._shop_run({}) else 'the port'} "
                         f"for about {int(cfg.stock_pcs)} pcs of each of {len(todo)} baits")
                self._trip_start(now, "port", away=False)
                self.trip.update(stock=todo, buykey=todo[0], bait=False,
                                 leave=Stop("stock up: cannot leave the fishing screen - press F8 to go on fishing"))
                return
            if self._time_off(r, now):
                return
            if r.tech is not None and r.tech != tech and r.tackle_xy is not None and not self.dry:
                # The tackle card names another technique than the one chosen in the control window
                # (it was changed there, or the game was left on another one): the card opens the
                # setup panel - the right tile, the bait, "Mula memancing".
                self.log(f"the game is on {TECHS[r.tech]}, not {TECHS[tech]} - opening the setup panel")
                self._trip_start(now, "spot", away=True)
                self.trip.update(why="changing technique", rebait=True)
                return
            if self.bait_cfg is None or cfg.bait not in TECH_BAITS[tech]:
                self.bait_cfg = cfg.bait               # nothing to compare with yet / the bait is left to the player or the game
            elif cfg.bait != self.bait_cfg and r.tackle_xy is not None and not self.dry:
                # Another bait is chosen in the control window: the tackle card (bottom left) opens
                # the setup panel right here - new bait, "Mula memancing", and on with it.
                self.log(f"bait changed to {BAITS[cfg.bait]} - opening the setup panel")
                self._trip_start(now, "spot", away=True)
                self.trip.update(why="changing bait", rebait=True)
                return
            if self.line_since is None:
                self.line_since = now
            play = r.tech or tech                      # what the screen is, whatever the bot was asked for (watch-only run)
            if r.state == "WAIT":
                {"tunda": self._troll, "lontar": self._lontar}.get(play, self._float)(r, now)
            elif play == "jigging":
                self._jig(r, now)
            elif play == "apollo":
                self._apollo(r, now)
            elif self.need_lower or self.lowering:
                self._lower(r, now)
            else:
                self._bide(r, now, "waiting for a bite")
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
    def _bide(self, r, now, what):
        """Nothing to do but wait for a fish. Too long without one: stop - or, with a bait that
        can run out, fetch some first."""
        cfg = self.cfg
        self.note = f"{what} ({now - self.wait_since:.0f}s)"
        if now - self.wait_since <= cfg.wait_timeout_s or self.duel is not None:    # (a duel is over long before)
            return
        key = (self.catches, self.released)
        if technique(cfg) == "dasar" and getattr(self, "relowered", None) != key and not self.dry:
            self.relowered = key                       # once per fish: the bait may hang too high (or the hook is bare)
            self.need_lower, self.line_since, self.wait_since, self.lowering = True, now, now, None
            self.log(f"no bite for {cfg.wait_timeout_s:.0f}s - lowering the line again")
            return
        bait = cfg.bait in TECH_BAITS[technique(cfg)]
        none = Stop(f"no bite for {cfg.wait_timeout_s:.0f}s" + (" - out of bait?" if bait else ""))
        # most likely the hook is bare (the setup panel was closed without a bait): fetch
        # some, once - a second silence with no bite in between is for the player
        if self.dry or self.bait_fetched or r.back_xy is None or not cfg.sell_when_full \
                or cfg.buy_bait_pcs <= 0 or not bait:
            raise none
        self.log(f"no bite for {cfg.wait_timeout_s:.0f}s - probably out of bait: off to "
                 f"{'Ah Seng' + chr(39) + 's shop' if self._shop_run({}) else 'the port'} to buy {BAITS[cfg.bait]}")
        self.bait_fetched = True
        self._trip_start(now, "port", away=False)
        self.trip["leave"] = none

    def _jig(self, r, now):
        """Jigging. No rhythm bar: the jig is up (a new start, after a fish) - hold Space and it
        runs down to the seabed by itself; let go the moment the bar shows, because holding on
        then reels it up. Bar up: one tap each time the cursor crosses the green zone ("Rentak"
        counts the good ones, and that is what brings the fish). Every tap lifts the jig a
        little; once it has climbed a quarter of the way, S ("leret bawah") drops it again.
        The bite is the same SENTAP! ring as in bottom fishing."""
        cfg = self.cfg
        j = self.jig
        if j is None:
            j = self.jig = {"bar": None, "tap": -9.0, "taps": 0, "floor": 0.0, "s": -9.0, "px": None,
                            "tries": 0, "resume": 0.0}
        if r.jig is None:
            self.note = "jigging: sending the jig down"
            if now - j["s"] < 6.0 or (j["bar"] is not None and now - j["bar"] < 2.0) or now - self.line_since < 0.4:
                return                                 # S is at work / the bar goes away just before a bite / the scene settles
            if self.held is None:
                if now >= j["resume"]:
                    self.act.hold(True)
                    self.held = now
                    self.log("lowering the jig")
            elif now - self.held > cfg.max_lower_s:
                self.act.hold(False)
                self.held, j["resume"] = None, now + 0.6
                j["tries"] += 1
                if j["tries"] >= 3 and not self.dry:
                    raise Stop("jigging: the rhythm bar does not come up - take over, then press F8")
            return
        if self.held is not None:
            self.act.hold(False)
            self.held = None
        if j["bar"] is None or now - j["bar"] > 2.0:   # down again
            j.update(floor=0.0, tries=0, px=None)
            self.wait_since = now
            self.log("the jig is down - tapping the rhythm")
        j["bar"] = now
        self.need_lower = False
        cx, g0, g1 = r.jig
        j["floor"] = max(j["floor"], r.marker_y)
        if r.marker_y < j["floor"] - max(0.03, 0.25 * (j["floor"] - GAUGE_TOP)) and now - j["s"] > 6.0:
            self.act.key("S")
            j["s"], j["floor"] = now, 0.0
            self.log("the jig has come up - sending it down again (S)")
            return
        if cx is not None:
            v = 0.0
            if j["px"] is not None and 0 < now - j["px"][0] < 0.2 and cx > j["px"][1]:
                v = (cx - j["px"][1]) / (now - j["px"][0])
            j["px"] = (now, cx)
            ahead = cx + v * 0.04                      # where it will be when the tap lands
            if g0 + 3 <= ahead <= g1 - 8 and now - j["tap"] >= 0.6:
                self.act.tap()
                j["tap"] = now
                j["taps"] += 1
        self._bide(r, now, f"jigging: {j['taps']} taps on the beat, waiting for a bite")

    def _apollo(self, r, now):
        """Apollo (a rig with several hooks). Lower it like a bottom line and wait: fish hook
        themselves one after the other, and the game shows its "GULUNG" button from the first
        one on. Give the other hooks apollo_wait_s, then hold Space - that starts the fight."""
        cfg = self.cfg
        a = self.apollo
        if self.need_lower or self.lowering:
            self.apollo = None
            self._lower(r, now)
            return
        if r.action != "gulung":
            if self.held is not None:
                self.act.hold(False)
                self.held = None
            if a is not None and now - a["seen"] > 1.5:
                self.apollo = None
                self.wait_since = now
                self.log("the fish came off the Apollo hooks")
            self._bide(r, now, "apollo: waiting for fish on the hooks")
            return
        if a is None:
            a = self.apollo = {"on": now, "seen": now}
            self.bait_fetched = False
            self.log(f"fish on the Apollo hooks - giving the others {cfg.apollo_wait_s:.0f}s")
        a["seen"] = now
        left = cfg.apollo_wait_s - (now - a["on"])
        if left > 0:
            self.note = f"apollo: fish on, reeling in {left:.0f}s from now"
            return
        self.note = "apollo: reeling in"
        if self.held is None:
            self.act.hold(True)
            self.held = now
            self.log("reeling the Apollo rig in")
        elif now - self.held > 4.0:                    # no fight came of it: let go, press again
            self.act.hold(False)
            self.held, a["on"] = None, now - cfg.apollo_wait_s + 1.0

    def _multi(self, r, now):
        """Apollo: "N ekor naik serentak" - every fish that came up is on a list, each set to go
        into the chest ("Peti") unless its button is clicked. No prices here, so nothing to
        judge by: "Siap" stores them all."""
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        m = self.multi
        if m is None:
            m = self.multi = {"t0": now, "click": -9.0, "clicks": 0, "fish": len(r.ui["peti"])}
            self.log(f"{m['fish']} fish came up together")
        m["fish"] = len(r.ui["peti"])
        self.note = f"apollo: storing {m['fish']} fish"
        if self.dry:
            self.note = "dry run: would click 'Siap' - do it yourself"
        elif now - m["t0"] >= max(1.0, self.cfg.keep_delay_s) and now - m["click"] >= 2.0:
            if m["clicks"] >= 3:
                raise Stop("the list of fish will not close - a popup needs you")
            self.act.click(*r.ui["done"])
            m["click"] = now
            m["clicks"] += 1

    def _troll(self, r, now):
        """Tunda (trolling): the boat drags the lure by itself. "SAMBAR JORAN!" comes up when a fish
        takes it - click it at once and the fight starts. "Kejar burung!" (birds over a shoal) turns
        the boat towards them."""
        self.need_lower = False
        if r.grab is not None and now - self.last_grab >= 0.6:
            xy, kind = r.grab
            if kind == "sambar":
                self.act.click(*xy)
                self.last_grab, self.bait_fetched = now, False
                self.log("the reel screams - grabbing the rod (SAMBAR JORAN)")
            elif self.cfg.chase_birds:
                self.act.click(*xy)
                self.last_grab = now
                self.log("birds - turning the boat towards them (Kejar burung)")
        self._bide(r, now, "trolling: waiting for the reel to scream")

    def _float(self, r, now):
        """Pelampung (float): "LONTAR" bottom right -> tap Space to cast. When the float goes
        under, a ring shrinks around the middle of the screen: orange while too big, green for
        about half a second while it fits the dotted circle - tap then - and orange again (too
        late: "LAMBAT!", the bait is gone but the float stays out)."""
        self.need_lower = False
        if r.ring == "now":
            self.note = "float: under - strike"
            if now - self.last_tap >= 0.35:
                self.act.tap()
                self.last_tap, self.bait_fetched = now, False
                self.log("the float went under - strike")
            return
        if r.ring == "wait":
            self.note = "float: under - waiting for the ring"
            return
        if r.ring == "side":
            # another world: a prawn carries the float off sideways ("Pelampung bergerak ke tepi...").
            # Too early scares it; a second later it has the bait. The hint stays up afterwards, so
            # one strike per hint.
            if self.float_side is None:
                self.float_side = [now, False]
            self.note = "float: moving sideways"
            if self.float_side[1]:
                self._bide(r, now, "float: watching it")
            elif now - self.float_side[0] >= 1.0:
                self.act.tap()
                self.last_tap, self.bait_fetched, self.float_side[1] = now, False, True
                self.log("the float moves sideways - strike")
            return
        self.float_side = None
        if r.action == "lontar":
            self.note = "float: casting"
            if now - self.line_since >= 0.6 and now - self.last_cast >= 2.0:
                self.act.tap()
                self.last_cast = self.wait_since = now
                self.log("casting the float")
            return
        self._bide(r, now, "float: watching it")

    # Lontar: how far the mouse is pulled from where it went down, in px of a 1620 wide stage, tried in
    # this order until the aim ring is green. Down = further out, sideways = to that side.
    LONTAR_PULLS = ((0, 150), (200, 200), (150, 120), (0, 200), (-150, 150), (300, 200), (0, 100),
                    (-250, 150), (300, 120), (-300, 220), (0, 280))
    LONTAR_REEL_S = 60.0           # reeled this long and the lure is still out: something is wrong
    # Reeling the lure in. A fish that swims after it ("Ada ikan mengekor!") takes it only when the lure
    # moves the way that fish likes. The game's script goes by the last 2.2 s: Space held more than 78 %
    # of the time = "Karau laju", two taps or more and held less than 55 % = "Sentak-sentak", held 15 to
    # 78 % = "Karau perlahan", else "Umpan diam". The follower comes with an interest of 0.55, which
    # grows by 0.42 a second under its own style and shrinks by 0.28 under another: above 0.6 it strikes
    # (about once a second), at 0 it turns away - two seconds of the wrong style and it is gone. Which
    # fish it is the game does not say. So "auto" gives a follower fast reeling first (which was on
    # anyway) and, when it has not struck after LONTAR_TRY_S, twitching: a fast-reel fish has had its
    # second by then and goes on striking for a while, a twitch fish is still there. Longer, and the
    # twitch fish is gone before the game sees twitching (letting go takes a second to show in the 2.2 s).
    LONTAR_TRY_S = 0.6
    LONTAR_TAP_S = 0.5             # twitching: a tap of Space this often ("SAMBAR! Sentap!" waits 0.75 s for one)
    LONTAR_SLOW = (0.7, 0.5)       # slow reeling: Space held / let go, seconds (held 58 % of the time)
    LONTAR_HOP_S = 0.65            # the frog lure: a hop (tap) this often - it comes in at half a metre a second

    def _lure_tap(self, now, L, every):
        if now - L["tap"] >= every:
            self.act.tap()
            L["tap"] = now
        else:
            self.act.hold(False)

    def _lure(self, r, now, L):
        """Lontar: one tick of reeling the lure in, in the style of Config.lontar_style -> the note."""
        if r.lure == "katak":
            # The frog (Katak Tiruan) has a rule of its own, the same for every fish: a tap makes it hop,
            # and the fish that is after it pounces while it rests - most readily 0.45 to 2.2 s after a
            # hop. It loses interest when the frog is reeled fast, lies still for 2.8 s, or hops without
            # a rest for 1.8 s (hops less than 0.45 s apart). A hop every LONTAR_HOP_S keeps all of that
            # in hand, and is also the tap that sets the hook: "SAMBAR! Sentap!" waits 0.75 s for one.
            self._lure_tap(now, L, self.LONTAR_HOP_S)
            return "lontar: the frog hops, rests, hops"
        style = self.cfg.lontar_style if self.cfg.lontar_style in LURE_STYLES else "auto"
        f = r.follow
        if f is not None:
            if L["f"] is None:
                L.update(f=now, turned=None)
                self.log("a fish is following the lure")
            L["seen"] = now
        elif L["f"] is not None and now - L["seen"] > 1.2:     # gone and no fight came up: it turned away
            L.update(f=None, turned=now)
        following = L["f"] is not None
        if following and f is None:                    # the hint changed: "SAMBAR! Sentap!", maybe - a tap sets the hook
            self._lure_tap(now, L, 0.15)               # (a fish that takes the lure while Space is held hooks itself)
            return "lontar: strike?"
        mode = style
        if style == "auto":
            mode = "sentak" if following and now - L["f"] >= self.LONTAR_TRY_S else "laju"
        if mode == "laju":
            # held, but the game is not reeling (a click on the window lets its key go)? Press again -
            # at once when the hint says so ("Umpan diam"), and every few seconds without a hint
            if now - L["re"] > (0.8 if f == "diam" else 3.0):
                self.act.hold(False)
                L["re"] = now
            self.act.hold(True)
        elif mode == "sentak":
            self._lure_tap(now, L, self.LONTAR_TAP_S)
        else:
            on, off = self.LONTAR_SLOW
            self.act.hold((now - L["out"]) % (on + off) < on)
        return "lontar: a fish follows - " + LURE_SAY[mode] if following else "lontar: reeling the lure in"

    def _lontar(self, r, now):
        """Lontar (casting): press the mouse on the water, pull it back - a ring shows where the
        lure will land, green when that is on the structure the fish hide in - and let go. Then
        "GULUNG" is up bottom right: Space held reels the lure back, a fish that follows it
        ("Ada ikan mengekor!") takes it and the fight starts by itself. Lure back at the boat
        (the button is gone): cast again."""
        cfg = self.cfg
        self.need_lower = False
        L = self.lon
        if L is None:
            L = self.lon = {"step": None, "i": 0, "t": -9.0, "cast": -9.0, "best": None, "out": None,
                            "ring": False, "blind": 0, "casts": 0,
                            "f": None, "seen": -9.0, "tap": -9.0, "re": 0.0, "turned": None}
        if L["turned"] is not None:                    # a follower left: Abang Jo says what it wanted
            if r.tip in LURE_SAY:
                self.log(f"the fish turned away - that one wanted {LURE_SAY[r.tip]}")
                L["turned"] = None
            elif now - L["turned"] > 2.5:
                self.log("the fish turned away")
                L["turned"] = None
        if r.action == "gulung":                       # the lure is in the water
            if L["step"] is not None:
                self.act.unpress()
                L["step"] = None
            if L["out"] is None:
                L.update(out=now, re=now)
            # (fast reeling has it back at the boat in about 7 s; the frog takes a minute and more)
            if now - L["out"] > self.LONTAR_REEL_S * (3 if r.lure == "katak" else 1):
                raise Stop("lontar: the lure will not come back in - reel it in yourself, then press F8")
            self._bide(r, now, self._lure(r, now, L))
            return
        if L["f"] is not None:                         # a fish was after the lure and the button went with the hint:
            if now - L["seen"] < 1.0:                  # taken, maybe ("SAMBAR! Sentap!") - a tap sets the hook
                self._lure_tap(now, L, 0.15)
                self.note = "lontar: strike?"
                return
            L["f"] = None
        self.act.hold(False)
        L["out"] = None
        if self.dry:
            self.note = "dry run: would cast (drag the mouse back and let go)"
            return
        if L["step"] is None:
            if now - L["cast"] < 3.0 or now - self.line_since < 0.6:    # the cast is still flying / screen just came up
                self._bide(r, now, "lontar: casting")
                return
            W, H = r.stage
            k = W / 1620.0
            pulls = list(self.LONTAR_PULLS)
            if L["best"] in pulls:                     # what was green last time, first
                pulls.remove(L["best"])
                pulls.insert(0, L["best"])
            L.update(step="aim", i=0, t=None, pulls=pulls, k=k, at=(0.5 * W, 0.44 * H), ring=False)
            self.act.press(*L["at"])
            self.note = "lontar: aiming"
            return
        # aiming: one pull after the other, each given a moment for the ring to follow
        self.note = "lontar: aiming"
        pulls, x0, y0, k = L["pulls"], *L["at"], L["k"]
        if L["t"] is None:
            dx, dy = pulls[min(L["i"], len(pulls) - 1)]
            self.act.drag_to(x0 + dx * k, y0 + dy * k)
            L["t"] = now
            return
        if now - L["t"] < 0.3:
            return
        L["ring"] = L["ring"] or r.aim is not None
        if L["i"] == 0 and not L["ring"] and now - L["t"] > 1.0:
            # no ring at all: the game did not take the press (a message was still on the water).
            # Back to where the mouse went down - letting go there casts nothing - and once more.
            self.act.drag_to(x0, y0)
            self.act.unpress()
            L.update(step=None, cast=now - 2.0, blind=L["blind"] + 1)
            if L["blind"] >= 5:
                raise Stop("lontar: no aim ring when the mouse is dragged - cast by hand, then press F8")
            return
        last = L["i"] >= len(pulls)                    # went through them all: the first one it is
        if (r.aim is not None and r.aim[1] == "good") or last or now - L["t"] > 1.5:
            good = r.aim is not None and r.aim[1] == "good"
            self.act.unpress()
            L.update(step=None, cast=now, casts=L["casts"] + 1)
            if good:
                L["best"] = pulls[min(L["i"], len(pulls) - 1)]
            L["blind"] = 0
            self.log("cast at the fish structure" if good else "cast (no spot found where the ring turns green)")
            return
        if r.aim is None and now - L["t"] < (1.1 if L["i"] == 0 else 0.8):       # ring not drawn yet
            return
        L["i"] += 1
        if L["i"] >= len(pulls):
            self.act.drag_to(x0 + pulls[0][0] * k, y0 + pulls[0][1] * k)
            L["t"] = now
        else:
            L["t"] = None

    PROTECTED_SAY = {"cut": "Potong tali", "hold": "Tahan untuk lepaskan", "done": "Teruskan"}
    HOLD_MAX_S = 8.0               # the button fills in about 1.5 s; let go after this much whatever happens

    def _protected(self, r, now):
        """A protected animal (a turtle) took the bait. The game asks for one step at a time:
        click "Potong tali", keep "Tahan untuk lepaskan" pressed until it has filled up and the
        panel goes away, then close the "... selamat" card with "Teruskan". There is nothing to
        choose, so this runs whatever the keep / release settings say.
        -> True while it is busy; False once the fishing screen is back."""
        p, cfg = self.prot, self.cfg
        if p is None:
            p = self.prot = {"step": None, "since": now, "click": -9.0, "clicks": 0, "down": None,
                             "lost": None, "gone": None, "would": None}
            self.act.hold(False)
            self.act.side(0)
            self.mode, self.lowering, self.line_since, self.may_keep = "PROTECTED", None, None, False
            self.unknown_since = None
            self.log("a protected animal is on the line - setting it free")
        step, xy = (r.ui["step"], r.ui["xy"]) if r.state == "PROTECTED" else (None, None)

        if p["down"] is not None:                      # the release button is being held
            self.note = "protected animal: holding the release button"
            if step == "hold":
                p["lost"] = None
            elif p["lost"] is None:
                p["lost"] = now
            done = step != "hold" and now - p["lost"] >= 0.3       # the panel has gone: it worked
            if done or now - p["down"] >= self.HOLD_MAX_S:
                self.act.unpress()
                p["down"], p["click"] = None, now
                if done:
                    self.log("the animal swims free")
            return True

        if step is not None:
            p["gone"] = None
            if step != p["step"]:
                p.update(step=step, since=now, clicks=0)
            say = self.PROTECTED_SAY[step]
            self.note = f"protected animal: {say}"
            if self.dry:                               # nothing is sent: say it once, wait for the player
                if p["would"] != step:
                    p["would"] = step
                    self.log(f"would {'hold' if step == 'hold' else 'click'}: {say}")
                return True
            if now - p["since"] < 0.8 or now - p["click"] < 2.0:    # let the panel settle / the game answer
                return True
            p["clicks"] += 1
            if p["clicks"] > 3:
                raise Stop(f"protected animal on the line: the game does not react to '{say}' - "
                           "finish it in the game, then press F8")
            if step == "hold":
                self.act.press(*xy)
                p["down"], p["lost"] = now, None
                self.log(f"holding '{say}'")
            else:
                self.act.click(*xy)
                p["click"] = now
                self.log(say)
            return True

        # no panel on screen: the animal is swimming off, or the fishing screen is back
        if p["gone"] is None:
            p["gone"] = now
        if r.state not in ("UNKNOWN", "KEEP") and now - p["gone"] >= 1.0:
            self.prot = None
            self.saved += 1
            self.mode, self.need_lower, self.line_since, self.wait_since = "IDLE", True, None, now
            self.log(f"protected animal set free ({self.saved} so far) - back to fishing")
            return False
        self.note = "protected animal: waiting for the game"
        if now - p["gone"] > cfg.unknown_timeout_s:
            raise Stop("protected animal: the fishing screen did not come back - a popup or menu needs you")
        return True
    GIANT_SAY = {"panggil": "Telefon pasukan", "basahkan": "Siram air (keeping it wet until the team is there)",
                 "timbang": "Timbang", "tag": "Tahan untuk pasang tag (holding the button)", "lepas": "Selesai"}

    def _giant(self, r, now):
        """Mekong: "Panggilan Gergasi", the dialog behind a giant's "Panggil pasukan gergasi" (the
        only answer on the card of a protected one). -> True while it is being handled.
        Five steps, a gold button each: "Telefon pasukan" (once), "Siram air" (again and again - the
        fish dries out while the team is on its way), "Timbang" (once), "Tahan untuk pasang tag"
        (the mouse button held down until the ring is full and the dialog moves on), "Selesai"
        (once: the wage is paid, the fish swims off, the fishing screen is back). A button the
        game has dimmed is left alone."""
        g = self.giant
        if r.state != "GIANT":
            if g is not None and r.state == "UNKNOWN" and now - g["seen"] < 0.6:
                return True                            # (one odd frame between two steps)
            self.act.unpress()
            self.giant = None
            return False
        ui = r.ui
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        if g is None:
            g = self.giant = {"step": None, "t": now, "last": -9.0, "since": now, "press": None}
            self.log("giant fish: handing it to the tagging team (Panggilan Gergasi)")
        g["seen"] = now
        step = ui["step"]
        if now - g["since"] > 120.0 and not self.dry:
            self.act.unpress()
            raise Stop("the giant's dialog (Panggilan Gergasi) does not get done - finish it in the game, then press F8")
        if step is not None and step != g["step"]:
            g.update(step=step, t=now)
            self.log(f"giant fish: {self.GIANT_SAY[step]}")
        if g["press"] is not None and (step not in ("tag", None) or now - g["press"] > 8.0):
            self.act.unpress()                         # the tag is on (or the grip slipped: once more)
            g["press"], g["last"] = None, now
        self.note = "giant fish: " + (self.GIANT_SAY.get(g["step"]) or "waiting for the dialog")
        if self.dry:
            self.note = "dry run: a giant's dialog is up - play it yourself (its gold button, step by step)"
        elif step is None or ui["go"] is None:
            pass
        elif step == "tag":
            if g["press"] is None and now - g["t"] >= 0.6 and now - g["last"] >= 1.0:
                self.act.press(*ui["go"])
                g["press"] = now
        elif now - g["t"] >= 0.5 and now - g["last"] >= (0.45 if step == "basahkan" else 1.5):
            self.act.click(*ui["go"])
            g["last"] = now
        return True

    def _judge(self, r, now):
        """Catch card -> (let the fish go?, still waiting for its price?).

        With keep_min_dinar set, the price on the card decides: at or above it the fish is
        kept, below it let go. The card slides in, so a price counts once it has read the
        same for a moment. When a digit cannot be told apart the number of digits still
        settles most cases (two digits is below 100, three is not). No price at all: do as
        the game suggests (it lights up "Lepaskan" for a small fish)."""
        cfg = self.cfg
        if r.must_release:                             # "Tangkap & lepas": the card has no keep button
            self.keep_price = "catch and release"
            return True, False
        can = r.release_xy is not None
        suggested = can and r.small and cfg.release_small
        if cfg.keep_min_dinar <= 0:
            self.keep_price = ""
            return suggested, False
        if not can:
            # the measuring-board screen (most catches): no price card and no "Lepaskan" the bot
            # answers - nothing to decide, so do not wait for a price either
            self.keep_price = ""
            return False, False
        read = (r.value, r.value_digits)
        if read != self.keep_read:
            self.keep_read, self.keep_read_t = read, now
        low = None
        if r.value is not None:
            low = r.value < cfg.keep_min_dinar
            self.keep_price = f"{r.value} Dinar"
        elif r.value_digits:
            if 10 ** (r.value_digits - 1) >= cfg.keep_min_dinar:
                low = False
            elif 10 ** r.value_digits - 1 < cfg.keep_min_dinar:
                low = True
            self.keep_price = f"a {r.value_digits}-digit price"
        if low is None or now - self.keep_read_t < 0.25:
            if low is None:
                self.keep_price = "price not read"
            return suggested, True
        return low and can, False

    def _keep(self, r, now):
        """Catch screen. -> True while it is being handled.

        "Simpan dalam peti" is clicked once. When the basket is full the game answers
        with a "Peti ais penuh" card (replace a fish / release the new one / go to port)
        whose buttons look the same - the bot must not click there, so after the click it
        only waits for the fishing screen and stops if that does not come back. (That card
        is read as FULL and answered in tick: port run, or _full_release.)
        """
        cfg = self.cfg
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        if self.mode != "KEEP":
            if not self.may_keep and not r.must_release:      # a card with one answer needs no guessing
                raise Stop("a catch card is already open - finish it in the game, then press F8")
            self.mode, self.keep_first, self.keep_seen = "KEEP", now, now
            self.keep_clicked, self.keep_clicks = None, 0
            self.keep_released = False               # the last card's answer is not this one's
            self.log("catch screen")
        self.note = ("letting the fish go" if self.releasing or self.keep_released else "storing the catch") \
            + (self.keep_price and f" ({self.keep_price})")
        if self.keep_clicked is None:
            if r.state == "KEEP":
                self.keep_seen = now
                waited = now - self.keep_first
                # a card with only "Lepaskan" gets a longer look first: while an ordinary card
                # slides in, its "Simpan dalam peti" may not be on screen yet
                if waited >= max(cfg.keep_delay_s, 1.5 if r.must_release else 0.0) \
                        and (not self.keep_wait or waited >= 3.0):
                    if self.dry:                     # the player stores the catch; see the LINE branch below
                        self.note = "dry run: would click 'Simpan dalam peti' - do it yourself"
                    else:
                        self._keep_click(r, now)
            elif r.state in ("LINE", "WAIT") and now - self.keep_seen > 1.0:    # closed by the player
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

    def _duel(self, r, now):
        """Duel Pancing (the Arena: one against one for three minutes, most points wins).

        While the duel's scoreboard is up the bot fishes as always - strike, fight, net - with
        what a duel changes: bottom fishing whatever the control window says, the line all the
        way down, no catch card (a landed fish is scored and stored by the game), no trips.
        Away from the water - the result, the lobby, the search for an opponent - the bot waits for
        the next duel to start, Config.duel_wait_s at most, and presses one thing only: the gold
        button that starts it ("Cari lawan" / "Duel lagi"), unless Config.duel_auto is off.
        F8 twice (pause, start) on the fishing screen takes it back to ordinary fishing.
        -> True: this frame is done with (between duels)."""
        cfg, d = self.cfg, self.duel
        if r.duel:
            if d is None or d["over"] is not None:
                self.duel = {"seen": now, "over": None, "fights": self.fights}
                self.trip = self.full = self.lon = self.jig = self.apollo = None
                self.mode, self.need_lower, self.lowering, self.line_since = "IDLE", True, None, None
                self.keep_clicked, self.may_keep, self.wait_since, self.unknown_since = None, False, now, None
                self.log("duel on - bottom fishing, every fish counts")
            else:
                d["seen"] = now
            return False
        if d is None:                                  # started on one of the duel's pages
            d = self.duel = {"seen": now, "over": now, "fights": self.fights}
            self.log("the duel's page - waiting for the duel to start")
        if d["over"] is None:
            if r.state != "DUELPAGE" and now - d["seen"] <= 3.0:
                return True                            # the scoreboard is hidden for a moment, or the page is changing
            d["over"] = now
            self.log(f"the duel is over ({self.fights - d['fights']} fish fought) - waiting for the next one")
        if self.mode != "IDLE" or self.lowering is not None:
            self.mode, self.lowering, self.need_lower, self.line_since = "IDLE", None, True, None
        self.act.hold(False)
        self.act.side(0)
        self.unknown_since = None
        wait = now - d["over"]
        if wait > cfg.duel_wait_s:
            raise Stop("the duel is over - press F8 when the next one has started" if cfg.duel_wait_s <= 0 else
                       f"no duel for {cfg.duel_wait_s / 60:.0f} minutes - press F8 when one has started")
        self.note = f"duel: waiting for the next one to start ({wait:.0f}s)"
        # The next duel: the lobby's "Cari lawan" (on the result page "Duel lagi" leads there). Only
        # that one gold button, known by its words, once it has been up for a moment - and with
        # patience: the search for an opponent takes a while.
        ui = (r.ui or {}) if r.state == "DUELPAGE" else {}
        what = ui.get("what") if ui.get("go") else None
        if what is not None:
            d["read"] = now
        elif d.get("page") is not None and now - d.get("read", -99.0) < 0.6:
            return True                                # the button was not read for a frame or two: it is still there
        if what != d.get("page"):
            d.update(page=what, since=now)
            if what is not None:                       # (in the log, to tell a late button from a button read late)
                self.log(f"duel page: '{self.DUEL_SAY[what]}' is up ({wait:.0f}s after the duel)")
        if what is None and wait >= 45.0 and now - d.get("snap", -99.0) >= 60.0:
            # a long wait with nothing to press: keep the picture the bot is looking at (stops/duelwait-*.png)
            d["snap"], self.snap = now, "duelwait"
            self.log(f"duel page: no button read {wait:.0f}s after the duel - picture kept")
        if what is None or not cfg.duel_auto:
            return True
        say = self.DUEL_SAY[what]
        if self.dry:
            self.note = f"dry run: would click '{say}' - do it yourself"
        elif now - d["since"] >= 1.5 and now - d.get("click", -99.0) >= 8.0:
            if d.get("clicks", 0) >= 4:
                raise Stop(f"duel: the game does not react to '{say}' - start the duel yourself, then press F8")
            self.act.click(*ui["go"])
            d.update(click=now, clicks=d.get("clicks", 0) + 1)
            self.log(say)
        return True

    DUEL_SAY = {"cari": "Cari lawan", "lagi": "Duel lagi", "cuba": "Cuba lagi"}

    def _full_release(self, r, now):
        """Basket full, and the settings say to let the new fish go rather than sail to the port:
        the card's "Lepaskan <fish>" button, then on with the fishing (the chest stays full, so
        every later catch that would be kept ends here too). -> True while that is being done;
        False = the button is not read, the card is answered the usual way (port run, or stop)."""
        f = self.full
        if f is None:
            kept = self.mode == "KEEP" and self.keep_clicked is not None      # came here from "Simpan dalam peti"
            f = self.full = {"t0": now, "click": None, "clicks": 0, "kept": kept,
                             "price": self.keep_price if kept else ""}
            self.log("basket full - letting the new fish go")
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        self.note = "basket full: letting the new fish go"
        xy = r.ui.get("release")
        if self.dry:
            self.note = "dry run: would click 'Lepaskan' on the full-basket card - do it yourself"
        elif xy is None:
            if now - f["t0"] > 4.0:
                self.full = None
                self.log("the card's 'Lepaskan' button is not read - the usual way instead")
                return False
        elif now - f["t0"] >= 0.8 and (f["click"] is None or now - f["click"] >= 2.5):
            if f["clicks"] >= 3:
                raise Stop("basket full: the card does not react to 'Lepaskan' - choose on it yourself, then press F8")
            self.act.click(*xy)
            f["click"] = now
            f["clicks"] += 1
            if f["kept"]:
                self.keep_clicked = now                # the catch card's own patience starts again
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
                    stopped at the chosen spot -> "Pancing di sini" (the header top left names the
                                                  spot; with no spot chosen any fishing spot will do)
                    stopped anywhere else      -> open the map
            PORT    port panel                 -> Jual semua, then Minyak > Isi penuh, then Belayar
            BIGMAP  big sea map                -> click the fishing spot (or the port shortcut)
            SETUP   "Nak pancing macam mana?"  -> Pancing Dasar, the bait, "Mula memancing"
            START   the game was reloaded      -> "Sambung" / "Jom main", "Pergi", "Memancing",
                                                  "Turun laut naik bot" (then SEA as above)
        A spot in another world (WORLD_SPOTS) is fished the same way; only the road is longer. Out:
        the session card's "Balik ke darat" (the town), "Pergi", "Memancing", "Turun laut naik bot",
        the big map, the port. Back: "Pintu Dunia" on the sea map at the port, the world, and its own
        way to the spot (see _world). No port on the trip (the bot was just started, another spot was
        chosen): from the town's menu straight to "Ekspedisi".
        With cfg.world_shop (and the bot's own Chrome window) such a trip does not go to the port at
        all: the session card's "Ke Ah Seng", or from the town "Pergi", "Cari", the shop's name typed
        into the search panel (see _search), lead to Ah Seng's tackle shop, where the catch is sold
        and the bait bought (see _shop); then "Pergi", "Ekspedisi" and back to the spot.
        Out of bait (the game opens SETUP and neither bait is on its list) is a port run too, it
        only starts differently: "Tutup" on the panel, the back arrow of the fishing screen (LINE),
        "Balik ke laut" on the session card (LEAVE), and from the sea map on as above. So is a
        change of spot (or the first look at where the boat is): back arrow, "Balik ke laut", and
        from the sea map to the chosen spot without calling at the port.
        """
        cfg, t, ui, st = self.cfg, self.trip, r.ui or {}, r.state
        world = spot_world(cfg)
        self.act.hold(False)
        if st == "WAIT":                               # a fishing screen without a depth gauge (Tunda, Pelampung)
            st = "LINE"
        if st in SCENES or st in ("FULL", "LINE"):
            t["known"] = now
            if st != "SETUP":
                t.pop("hunt", None)                    # the bait search starts afresh on each setup panel
        elif now - t["known"] < 0.4:                   # the map redraws its buttons: one odd frame is nothing
            return
        if st != "BOAT":
            self._helm(0, False)                       # (only a boat view steers, see _world)
        if now - t["t0"] > (900 if world else 600) and not self.dry and not t.get("stock"):   # (stocking up takes long)
            raise Stop(f"port run is taking more than {15 if world else 10} minutes - take over, then press F8")
        key = (st, ui.get("label"), ui.get("sailing"), ui.get("tab"), "sell" in ui, "fill" in ui,
               ui.get("tile_on"), ui.get("bait_on"), ui.get("spot"), ui.get("step"), ui.get("tile_pick"),
               ui.get("world"), ui.get("chosen"), "fish" in ui, "fast" in ui, bool(ui.get("rows")),
               ui.get("can_anchor"), ui.get("view"), "pay" in ui, "done" in ui, "add" in ui, "rak" in ui,
               ui.get("basket"), ui.get("umpan_on"), ui.get("empty"), "shop" in ui, "cari" in ui,
               st == "START" and ui.get("go") is None,
               tuple(round(v / 4) for v in (ui.get("cards") or {}).get(self._bk(), ())))
        why = t.get("why", "out of bait")
        if key != t["key"]:
            t.update(key=key, since=now, progress=now, clicks=0, would=None)
        age = now - t["since"]
        ready = age >= 0.8 and now - t["click"] >= 1.5

        def click(xy, what):
            if self.dry:                               # nothing is sent: say it once, wait for the player
                if t.get("would") != what:
                    t["would"] = what
                    self.log(f"would click: {what}")
                return
            t["clicks"] += 1
            if t["clicks"] > 4:                        # same screen, same answer, nothing happens
                raise Stop(f"port run: the game does not react to '{what}' - take over, then press F8")
            self.act.click(*xy)
            t["click"] = now
            self.log(what)

        if now - t["progress"] > cfg.trip_timeout_s and not self.dry:
            raise Stop(f"port run is stuck ({self.note}) - take over, then press F8")

        if t.get("timing") and st != "LINE" and self._sea_time(t, now):
            return
        if st == "LINE" and t.get("leave"):            # out of bait: this screen is on the way out
            self.note, t["line"] = f"{why}: leaving the fishing screen", None
            if ready and r.back_xy:
                click(r.back_xy, "back arrow (leave the fishing screen)")
            return
        if st == "LINE" and t.get("rebait"):           # another bait: the tackle card opens the setup panel
            self.note, t["line"] = f"{why}: opening the setup panel", None
            if ready and r.tackle_xy:
                click(r.tackle_xy, "tackle card (open the setup panel)")
            return
        if st == "LINE":                               # back at the rod
            if t["line"] is None:
                t["line"] = now
            if now - t["line"] >= 1.0:
                self._trip_end(now)
            return
        t["line"] = None

        if st == "FULL":
            # (in another world the card's last button leads to Ah Seng's counter: seen in the Mekong)
            self.note = "basket full: leaving for " + ("Ah Seng's shop" if self._shop_run(t) else "the port")
            if ready:
                click(ui["port"], "Ke pelabuhan" if not world else "Ke pelabuhan / Ke kedai Ah Seng (full-chest card)")
                if world:
                    t["to_shop"] = now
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
        elif st == "LEAVE":
            if t.get("leave") and "shop" in ui and t["goal"] == "port" and self._shop_run(t):
                self.note = f"{why}: to Ah Seng's shop"
                if ready:
                    click(ui["shop"], "Ke Ah Seng")
                    t["to_shop"] = now
            elif t.get("leave"):
                self.note = f"{why}: back to the " + ("town" if ui.get("ashore") else "boat" if ui.get("toboat")
                                                      else "sea map")
                if ready:
                    click(ui["back"], "Balik ke darat" if ui.get("ashore") else "Kembali ke kapal" if ui.get("ship")
                          else "Kembali ke bot" if ui.get("toboat") else "Balik ke laut")
            else:                                      # opened by the player, or by a stray click
                self.note = "session card: back to the rod"
                if ready:
                    click(ui["stay"], "Sambung pancing")
        elif st == "START" and ui["step"] == "notice":
            self.note = f"town notice: {ui['say']}"
            if ready:
                click(ui["go"], self.note)
        elif st == "START":
            # The game was (re)loaded - an update, a new Chrome window: title screen, the town, the
            # "Pergi ke mana?" menu, the jetty; one button on each leads on, the last to the sea map.
            for k in ("leave", "row", "wrong"):
                t.pop(k, None)
            if now - t.get("landed_t", -99.0) > 5.0:   # (the town shows for a moment while a world loads)
                t.pop("landed", None)
            self.at_spot = None
            t["reload"] = True                         # the boat starts at the jetty: that is not the spot it fished at
            go, say = ui["go"], ui["say"]
            if ui["step"] == "menu" and world and t["goal"] == "spot":
                go, say = ui.get("ekspedisi"), "Ekspedisi"     # nothing to do at the port: straight to the worlds
            elif ui["step"] == "menu" and t["goal"] == "port" and self._shop_run(t):
                go, say = ui.get("cari"), "Cari"               # the search panel finds Ah Seng's shop
                if go is None and age >= 3.0:
                    self.log("no Cari on the town's menu - to the port instead of Ah Seng's shop")
                    t["noshop"] = True
            self.note = f"game restarted: {say}" if not world else f"in town: {say}"
            if ui["step"] == "search":
                self._search(t, ui, age, ready, click, now)
            elif now - t.get("to_shop", -99.0) < 6.0:  # (the town shows for a moment while the shop loads)
                self.note = "on the way into Ah Seng's shop"
            elif go is None:
                self.note = f"game restarted: looking for {say}"
            elif ready and age >= 1.2:
                click(go, f"{say} ({ui['step']})")
        elif st == "SEA":
            t.pop("leave", None)
            done = t["sold"] and t["fuel"] and t["bait"]
            # Where the boat is: under way or at the port it is at no spot; lying still it is where
            # the header says. A header that cannot be read changes nothing - the sea map fades in
            # and out around "Pancing di sini", and for those few frames there is no name on it.
            if ui["sailing"] or ui["label"] == "masuk" or self.at_spot in WORLD_SPOTS:
                self.at_spot = None
            if ui["sailing"] or ui["label"] == "masuk":
                pass
            elif ui.get("spot"):
                self.at_spot = ui["spot"]
            if ui["sailing"]:
                self.note = "sailing to the " + ("port" if t["goal"] == "port" else "fishing spot")
            elif ui["label"] == "masuk" and not done:
                self.note, t["goal"] = "at the port: going in", "port"
                if ready and age >= 1.2:
                    click(ui["go"], "Masuk pelabuhan")
            elif ui["label"] == "pancing" and t["goal"] == "spot" and self._here() and not (
                    t.get("reload") and cfg.spot not in SPOTS):
                self.note = "at the fishing spot" + (f": {SPOTS[cfg.spot][0]}" if cfg.spot in SPOTS else "")
                if ready and age >= 1.2 and not self._sea_time(t, now):
                    click(ui["go"], "Pancing di sini")
            elif world and t["goal"] == "spot" and "worlds" in ui:
                # at the jetty or at the port: the door to the other worlds
                self.note = f"sea map: Pintu Dunia, for {WORLDS[world][0]}"
                if ready and age >= 1.2:
                    click(ui["worlds"], "Pintu Dunia")
            else:                                      # not where we want to be: use the big map
                self.note = "opening the sea map"
                # after a click on the map the boat needs a moment to get going; and when it stops,
                # or the fishing screen has just been left, the header needs one to name the place
                unnamed = cfg.spot in SPOTS and not ui.get("spot")
                wait = 5.0 if t["goal"] == "port" else 3.0 if t.get("picks") or unnamed else 1.2
                if ready and age >= wait and now - t["picked"] >= 5.0:
                    click(ui["map"], "open the sea map")
        elif st == "BIGMAP":
            self.note = "sea map: choosing where to go"
            if ready and now - t["picked"] >= 4.0:
                if t["goal"] == "port" or world:       # (a spot in another world: "Pintu Dunia" is at the port)
                    click(ui["port"], "map: Pelabuhan Kuala Pusaka")
                    self.at_spot = None
                else:
                    name = SPOTS[cfg.spot][0] if cfg.spot in SPOTS else "the fishing spot"
                    t["picks"] = t.get("picks", 0) + 1
                    if t["picks"] > 3 and cfg.spot in SPOTS and not self.dry:
                        at = SPOTS[self.at_spot][0] if self.at_spot in SPOTS else "somewhere else"
                        raise Stop(f"the boat does not get to {name} (it is at {at}) - sail there "
                                   "yourself, then press F8")
                    fx, fy = spot_point(cfg)
                    click((fx * ui["size"][0], fy * ui["size"][1]), f"map: {name}")
                    t["reload"] = self.dry and t.get("reload")
                t["picked"] = now
        elif st == "PORT":
            self._port(t, ui, age, ready, click, now)
        elif st == "SETUP":
            self._setup(t, ui, age, ready, click, now)
        elif st in ("WORLDS", "BOAT", "SBOAT", "CHART", "SHOP"):
            self._world(st, t, ui, age, ready, click, now)
        else:
            self.note = "port run: waiting for the next screen"
        if self.dry and t.get("would"):
            self.note = f"dry run: would click '{t['would']}' here - no input is sent, click it yourself"

    def _time_off(self, r, now):
        """Fishing screen, home sea, a time of day chosen (Config.sea_time): look at the game's clock
        every 20 s; when it has moved on to another time, leave for the sea map, where _sea_time
        sets it back, and come straight back in. -> True when that trip was started."""
        cfg = self.cfg
        if cfg.sea_time not in SEA_TIMES or spot_world(cfg) or self.dry or r.back_xy is None \
                or self.need_lower or self.lowering or now - getattr(self, "time_look", -99.0) < 20.0 \
                or now < getattr(self, "time_rest", -99.0):
            return False
        self.time_look = now
        read = getattr(self.act, "sea_time", None)
        res = read() if read else None
        if not res or res.get("s") != "read" or res.get("fasa") in (None, cfg.sea_time):
            return False
        self.log(f"it is {SEA_TIMES.get(res['fasa'], res['fasa'])} now, not {SEA_TIMES[cfg.sea_time]} - "
                 "to the sea map, to change the time")
        self._trip_start(now, "spot", away=True)
        self.trip.update(why="changing the time of day", leave=Stop(
            "cannot leave the fishing screen to change the time of day - do it yourself, then press F8"))
        return True

    def _sea_time(self, t, now):
        """Sea map, at the spot, about to fish: is it the chosen time of day (Config.sea_time)? If not,
        the game's own "Tukar waktu" - the clock above the map, then that time in its list. -> True
        while that is being done (no other click meanwhile); False = go on (done, not wanted, or it
        cannot be done - then the bot says so once and fishes at the time there is)."""
        cfg = self.cfg
        want = cfg.sea_time
        if want not in SEA_TIMES or spot_world(cfg) or self.dry or t.get("timed"):
            t.pop("timing", None)
            return False
        step = getattr(self.act, "sea_time", None)

        def give_up(why):
            self.log(f"time of day: {why} - fishing on at the time it is")
            t["timed"] = True
            t.pop("timing", None)
            self.time_rest = now + 600.0               # the fishing screen does not ask again for ten minutes
            return False

        T = t.setdefault("time", {"t0": now, "at": -9.0, "clicks": 0, "said": None})
        if now - T["at"] < 1.6:                        # the list slides in / the clock jumps
            return True
        res = step(want) if step else None
        if res is None:
            return give_up("cannot be changed with the game on the screen (background mode only)")
        s = res.get("s")
        self.note = f"sea map: changing the time of day to {SEA_TIMES[want]}"
        if s == "ok":
            if T["clicks"]:
                self.log(f"time of day: {SEA_TIMES[want]} now")
                self.time_rest = now + 60.0            # (not straight out again, should the fishing screen disagree)
            t["timed"] = True
            t.pop("timing", None)
            return False
        if s in ("clock", "pick", "close"):
            T["clicks"] += 1
            if T["clicks"] > 8:
                return give_up("the game does not change it")
            what = (f"clock (Tukar waktu; it is {SEA_TIMES.get(res.get('fasa'), '?')})" if s == "clock"
                    else "Tukar waktu: Tutup" if s == "close" else f"Tukar waktu: {SEA_TIMES[want]}")
            if what != T["said"]:
                T["said"] = what
                self.log(what)
            T["at"] = t["click"] = t["progress"] = now
            t["timing"] = True
            return True
        if now - T["t0"] > 12.0 and now - T["at"] > 6.0:
            return give_up({"noclock": "no clock found on the sea map", "nochoice": "Tukar waktu does not offer "
                            + SEA_TIMES[want], "dialog": "another question is in the way"}.get(s, "the page does not answer"))
        t["progress"] = now
        return True

    def _trip_start(self, now, goal, away):
        """away: no port on this trip (picked up out at sea), so nothing to sell, fill or buy."""
        cfg = self.cfg
        self.act.hold(False)
        self.unknown_since, self.lowering = None, None
        self.trip = {"t0": now, "goal": goal, "sold": away, "fuel": away or not cfg.refuel or self._shop_run({}),
                     "bait": away or not (cfg.buy_bait_pcs > 0 and tech_baits(cfg)), "key": None,
                     "since": now, "click": -9.0, "progress": now, "clicks": 0, "started": None,
                     "line": None, "picked": -9.0, "known": now}
        self.mode, self.may_keep = "TRIP", False

    def _world(self, st, t, ui, age, ready, click, now):
        """The screens of the other worlds, on the way to the chosen spot - or out again, when the
        trip goes to the port or a spot at home is chosen:
            WORLDS  "Ekspedisi Pancing Dunia"  -> the world's picture, then "Pergi memancing" / "Naik bot"
                                                  (out: its X, to the town)
            BOAT    boat view, a river         -> "Lubuk", the spot's row; the perahu goes there by itself
                                                  ("Tiba di lubuk" on the guide card), then "Labuh di sini"
                    boat view, Kenyir          -> "Pilih destinasi", the spot's row, then the bot steers:
                                                  W held, A / D as the guide card says ("Belok kiri /
                                                  kanan"), hands off at "Lepaskan pendikit", and "Labuh
                                                  di sini" once the card says the boat may anchor
                                                  (out: "< Peta", to the town)
            SBOAT   boat view, Semporna        -> "Carta laut"; under way "Lajukan"; at the unjam the
                                                  gold "Memancing" (out: the round arrow, to WORLDS)
            CHART   Semporna's chart           -> "Unjam laut dalam", "Bawa bot ke sini"
            SHOP    Ah Seng's tackle shop      -> see _shop
        A Kenyir boat that stops getting closer is stuck on a sunken tree: back to the town and in
        again puts it at the houseboat, for another go."""
        cfg = self.cfg
        t.pop("leave", None)                           # the fishing screen is behind us
        want = WORLD_SPOTS.get(cfg.spot)
        world = want[1] if want else None
        out = t["goal"] == "port" or want is None      # this trip leads out of the worlds
        if st == "SHOP":
            self._shop(t, ui, age, ready, click, now)
            return
        if st == "WORLDS":
            if out:
                self.note = "world panel: closing it"
                if ready:
                    click(ui["close"], "world panel: close")
            elif ui["world"] != world:
                self.note = f"world panel: choosing {WORLDS[world][0]}"
                if ready:
                    click(ui["circles"][world], f"world: {WORLDS[world][0]}")
            elif ui["go"] is not None:
                self.note = f"world panel: off to {WORLDS[world][0]}"
                if ready and age >= 1.2:
                    if world == "mekong":
                        departure = self.act.mekong_departure()
                        if departure not in ("malam", "maghrib"):
                            self.note = "Mekong: waiting for Malam or Maghrib in Waktu bertolak"
                            if departure == "unavailable":
                                raise Stop("Mekong offers neither Malam nor Maghrib")
                            t["click"] = now
                            if departure == "selecting":
                                self.note = ("Choose Malam in Waktu bertolak (dry run)" if self.dry
                                             else "Mekong: selecting departure time")
                                self.log(self.note)
                            return
                        self.log(f"Mekong departure confirmed: {departure.title()}")
                    click(ui["go"], f"Pergi memancing ({WORLDS[world][0]})")
                    self.at_spot = None
                    t.pop("row", None)
                    t["landed"], t["landed_t"] = world, now
            return
        if st == "CHART":
            if out or world != "semporna":
                self.note = "sea chart: closing it"
                if ready:
                    click(ui["close"], "sea chart: close")
            elif not ui["chosen"]:
                self.note = "sea chart: choosing Unjam laut dalam"
                if ready and "unjam" in ui:
                    click(ui["unjam"], "chart: Unjam laut dalam")
            elif "go" in ui:
                self.note = "sea chart: sending the boat"
                if ready:
                    click(ui["go"], "Bawa bot ke sini")
                    t["picked"] = now
            elif ready and age >= 3.0:
                click(ui["close"], "sea chart: close")
            return
        if st == "SBOAT":
            if out or world != "semporna":
                self.note = "boat view: back to the world panel"
                if ready:
                    click(ui["back"], "back arrow (leave Semporna)")
            elif "fish" in ui:
                self.at_spot = cfg.spot
                self.note = f"at the fishing spot: {want[0]}"
                if ready and age >= 1.0:
                    click(ui["fish"], "Memancing")
            elif ui["sailing"]:
                t["progress"] = now
                self.note = f"sailing to {want[0]}"
                if "fast" in ui and ready:
                    click(ui["fast"], "Lajukan")
            else:
                self.note = "boat view: opening the sea chart"
                if ready and age >= 1.5 and now - t["picked"] >= 6.0:
                    click(ui["chart"], "Carta laut")
            return
        # ---- BOAT: Kenyir or a river
        kind = "steer" if ui["kind"] == "kenyir" else "river"
        if out or WORLDS[world][1] != kind or t.get("wrong"):
            self._helm(0, False)
            self.note = "boat view: back to the town"
            if ready:
                click(ui["back"], "Peta (leave for the town)")
            return
        name, row, rows = want[0], want[2], ui["rows"]
        if rows:                                       # the list of places is open
            self._helm(0, False)
            if row in rows:
                self.note = f"boat view: choosing {name}"
                if ready:
                    click(rows[row], f"destination: {name}")
                    t["row"], t["still"] = now, (ui["moved"], now)
                    t.pop("landed", None)
            elif age >= 1.5:                           # another river's places
                self.log(f"this is not {WORLDS[world][0]} - back to the town")
                t["wrong"] = True
            return
        if t.get("row") is None:
            self._helm(0, False)
            self.note = "boat view: opening the list of places"
            if ready:
                click(ui["pick"], "Pilih destinasi" if kind == "steer" else "Lubuk")
            return
        if ui["moved"] != t["still"][0]:               # the distance on the guide card changes: the boat moves
            t["still"], t["progress"] = (ui["moved"], now), now
        g = ui["guide"]
        if kind == "river":
            if g == "tiba" and now - t["row"] >= 3.0 and now - t["still"][1] >= 1.0:
                self.at_spot = cfg.spot
                self.note = f"at the fishing spot: {name}"
                if ready:
                    click(ui["anchor"], "Labuh di sini")
            else:
                self.note = f"on the way to {name}"
                if now - t["row"] > 60.0:              # it never said so: choose the place once more
                    t["row"] = None
            return
        if g == "boleh" and ui["can_anchor"]:
            self._helm(0, False)
            self.at_spot = cfg.spot
            self.note = f"at the fishing spot: {name}"
            if age >= 0.8 and now - t["click"] >= 1.5:
                click(ui["anchor"], "Labuh di sini")
            return
        if g in ("terus", "kiri", "kanan"):
            self._helm({"kiri": -1, "kanan": 1}.get(g, 0), True)
            self.note = f"steering to {name}" + {"kiri": " (left)", "kanan": " (right)"}.get(g, "")
        else:                                          # "Lepaskan pendikit" - or a card the bot cannot read
            self._helm(0, False)
            self.note = f"steering to {name}: hands off"
        if (now - t["still"][1] > 10.0 or now - t["row"] > 150.0) and not self.dry:
            self._helm(0, False)
            t["stuck"] = t.get("stuck", 0) + 1
            if t["stuck"] > 2:
                raise Stop(f"the boat does not get to {name} (stuck on the way) - steer it there, anchor "
                           "(\"Labuh di sini\"), start fishing, then press F8")
            self.log(f"the boat is stuck on the way to {name} - back to the town and in again")
            t["wrong"] = True

    def _search(self, t, ui, age, ready, click, now):
        """The town's search panel ("Pergi" > "Cari"): the road to Ah Seng's shop when the session card
        has no "Ke Ah Seng" (Kenyir; an empty chest). Click the field, type the shop's name, click the
        row "Kedai Pancing Ah Seng" it finds. Nothing else on the panel is the bot's - least of all the
        advert cards at its bottom."""
        if not (t["goal"] == "port" and self._shop_run(t)):
            self.note = "search panel: closing it"
            if ready:
                click(ui["close"], "Tutup (search panel)")
            return
        s = t.get("search")
        if s is None or now - s["seen"] > 2.0:         # the panel was opened anew: its field is empty
            s = t["search"] = {"field": None, "typed": None}
        s["seen"] = now
        if ui["go"] is not None:
            self.note = "search: Kedai Pancing Ah Seng"
            if ready:
                click(ui["go"], "search: Kedai Pancing Ah Seng")
                t["to_shop"] = now
        elif self.dry:
            click(ui["field"], "the search field, then type Ah Seng")
        elif s["field"] is None:
            self.note = "search: looking for Ah Seng's shop"
            if ready:
                click(ui["field"], "search field")
                s["field"] = now
        elif s["typed"] is None:
            if now - s["field"] >= 0.7:
                self.act.type_text("Ah Seng")
                s["typed"] = t["click"] = t["progress"] = now
                self.log("typed: Ah Seng")
        elif now - s["typed"] > 6.0:
            self.log("the search does not find Kedai Pancing Ah Seng - to the port instead")
            t["noshop"] = True

    def _shop(self, t, ui, age, ready, click, now):
        """Kedai Pancing Ah Seng, the tackle shop in town: where a trip from another world sells the
        catch and buys bait (the home port does the same, but lies a boat ride away):
            any view     the basket pill top right        -> the counter
            counter      "Jual ikan" tab                  -> "Jual semua ikan" (or the list says the chest is empty)
            receipt      "Resit Ah Seng"                  -> "Selesai"
            counter      "Bakul" tab, basket empty        -> "Lihat rak"
            shelves      "Umpan" tab                      -> the wanted bait's card (wheel down to find it)
            bait's page                                   -> "Tambah ke bakul", once for every pack; a pack
                                                             counts when the page says it is in the basket
            counter      "Bakul" tab, one line of goods   -> "Bayar di kaunter", then the receipt's "Selesai"
            done, or nothing to do here                   -> the arrow top left, until the town is back
        The bot only clicks what it has read the words of. It does not put bait into a basket that
        already holds something, does not pay for a basket with more than its one line in it, and has
        no business in the rod workshop ("Bengkel joran": upgrades for Dinar) but to leave it."""
        cfg, view = self.cfg, ui["view"]
        if view == "workshop":
            self.note = "tackle shop: out of the rod workshop"
            if ready:
                click(ui["back"], "back arrow (leave the rod workshop)")
            return
        b = t.get("buy") or {}
        if view == "receipt":                          # what was being done is done
            if t.pop("selling", None):
                t["sold"] = True
                self.log("shop: catch sold")
            if b.get("paying"):
                b["paying"] = False
                t["bait"] = True
                self.log(f"shop: bought {b['n']} pack{'s' * (b['n'] != 1)} of {BAITS[self._bk()]} "
                         f"({b['n'] * BAIT_PACK[self._bk()]} pcs)")
                self._stock_next(t)
        errands = t["goal"] == "port" and self._shop_run(t)
        if errands and t["sold"] and t["bait"]:
            t["goal"], errands = "spot", False
        if view == "receipt":
            self.note = "tackle shop: closing the receipt"
            if ready and "done" in ui:
                click(ui["done"], "Selesai")
            return
        if not errands:
            self.note = "tackle shop: back to the town"
            if ready:
                click(ui["back"], "back arrow (leave the shop)")
            return
        t["port"] = True                               # (this trip has been to where the errands are done)
        counter = view == "counter"
        if not t["sold"]:
            self.note = "shop: selling the catch"
            if not counter:
                if ready and "pill" in ui:
                    click(ui["pill"], "basket pill (to the counter)")
            elif ui["tab"] != "jual":
                if ready:
                    click(ui["jual_tab"], "shop: Jual ikan tab")
            elif "sell" in ui:
                if ready:
                    click(ui["sell"], "Jual semua ikan")
                    t["selling"] = not self.dry
            elif ui["empty"]:                          # the counter confirms the chest is empty
                t["sold"] = True
                self.log("shop: chest is empty")
            return
        # ---- bait
        if self._bk() not in BAITS:                      # none chosen: nothing to buy
            t["bait"] = True
            return
        name, pack = BAITS[self._bk()], BAIT_PACK[self._bk()]
        b = t.setdefault("buy", {"n": 0, "last": -9.0, "down": -1, "pending": None, "card": False, "paying": False})
        packs = b.get("want") or -(-self._pcs(t) // pack)
        self.note = f"shop: buying {name} ({b['n']}/{packs} packs)"
        if b["n"] == 0 and b["pending"] is None:
            if ui.get("basket") is None:               # the pill is not there to read: wait for it
                return
            if ui["basket"] and not self.dry:
                raise Stop("Ah Seng's basket already holds something the bot did not put there - pay for it or "
                           "take it out, then press F8")
        if b["n"] < packs:
            if view == "item":
                if not b["card"]:                      # a page the bot did not open
                    if ready:
                        click(ui["back"], "back arrow (to the shelves)")
                elif b["pending"] is not None:
                    if ui["body"] != b["pending"]:     # "... k pek dalam bakul": it went in
                        b["n"] += 1
                        b["pending"], t["progress"] = None, now
                    elif now - b["last"] > 5.0 and t.get("stock"):
                        # stocking up: the shop takes no more of this one - pay for what is in the
                        # basket (or, with nothing in it, leave this bait out) and go on
                        self.log(f"shop: no more {name} goes into the basket after {b['n']} packs")
                        b["pending"] = None
                        if b["n"]:
                            b["want"] = b["n"]
                        else:
                            self._stock_next(t)
                    elif now - b["last"] > 5.0:
                        raise Stop(f"Ah Seng's shop does not put {name} into the basket (not enough Dinar?) - "
                                   "buy bait yourself, go back to the spot, then press F8")
                elif self.dry:
                    click(ui["add"], f"Tambah ke bakul, {packs} times")
                elif age >= 0.8 and now - b["last"] >= 0.6:
                    if b["n"] == 0:
                        self.log(f"shop: {packs} pack{'s' * (packs != 1)} of {name} into the basket")
                    self.act.click(*ui["add"])
                    b["pending"] = ui["body"]
                    b["last"] = t["click"] = t["progress"] = now
            elif view == "shelf":
                xy = ui["cards"].get(self._bk())
                if not ui["umpan_on"]:
                    if ready:
                        click(ui["umpan"], "shelves: Umpan")
                elif xy is not None:
                    if ready:
                        click(xy, f"shelf: {name}")
                        b["card"] = True
                elif ready and age >= 1.2:             # further up or down the shelves, or not sold here
                    if b["down"] < 0:
                        b["down"] = 0
                        self._scroll(t, ui["list"], -15, f"shelves: to the top, looking for {name}", now)
                    elif b["down"] < 14:
                        b["down"] += 1
                        self._scroll(t, ui["list"], 1, f"shelves: down, looking for {name}", now)
                    else:
                        t["bait"] = True
                        self.log(f"shop: no {name} on Ah Seng's shelves - going on without buying")
                        self._stock_next(t)
            elif counter:
                if ready and "rak" in ui:
                    click(ui["rak"], "Lihat rak")
            elif ready and "pill" in ui:
                click(ui["pill"], "basket pill (to the counter)")
            return
        # ---- the packs are in the basket: pay
        self.note = f"shop: paying for {b['n']} packs of {name}"
        if not counter:
            if ready and "pill" in ui:
                click(ui["pill"], "basket pill (to the counter)")
        elif ui["tab"] != "bakul":
            if ready:
                click(ui["bakul_tab"], "shop: Bakul tab")
        elif "pay" in ui:
            if ui["rows"] != 1:
                if age >= 2.0:
                    raise Stop("Ah Seng's basket holds more than the bait the bot put in - pay or take it out "
                               "yourself, go back to the spot, then press F8")
            elif ready:
                click(ui["pay"], "Bayar di kaunter")
                b["paying"] = True
        elif age >= 4.0:
            raise Stop("Ah Seng's basket is empty though the bot put bait in - buy bait yourself, go back to "
                       "the spot, then press F8")

    def _trip_end(self, now):
        t = self.trip
        self._helm(0, False)
        self.trips += bool(t.get("port") and t["started"])   # counts only when the port was really visited
        self.log("fishing again" if t["started"] else "back on the fishing screen")
        self.trip = None
        self.mode, self.need_lower, self.line_since, self.wait_since = "IDLE", True, None, now
        self.keep_clicked, self.snag, self.may_keep = None, None, False
        self.jig = self.apollo = self.lon = None

    def _buy_bait(self, t, ui, age, ready, click, now):
        """Port panel, Umpan tab: one click on the bait's "Beli" button buys one pack (6 to 20 pieces)."""
        cfg = self.cfg
        name, pack = BAITS[self._bk()], BAIT_PACK[self._bk()]
        packs = -(-self._pcs(t) // pack)
        b = t.setdefault("buy", {"n": 0, "last": -9.0, "down": 0})
        self.note = f"port: buying {name} ({b['n']}/{packs} packs)"
        if ui["tab"] != "umpan":
            if ready:
                click(ui["umpan_tab"], "port: Umpan tab")
            return
        if b["n"] >= packs:
            t["bait"] = True
            self.log(f"port: bought {packs} packs of {name} ({packs * pack} pcs)")
            self._stock_next(t)
            return
        xy = ui.get("buy", {}).get(self._bk())
        if xy is None:                                 # its card is further down the shop, or not sold here
            if ready and age >= 1.5:
                if b["down"] < 4:
                    b["down"] += 1
                    self._scroll(t, ui["shop"], 1, f"bait shop: down, looking for {name}", now)
                else:
                    t["bait"] = True
                    self.log(f"port: no {name} in the bait shop - going on without buying")
                    self._stock_next(t)
            return
        if self.dry:
            click(xy, f"Beli {name}, {packs} times")
        elif age >= 0.8 and now - b["last"] >= 0.6:
            if b["n"] == 0:
                self.log(f"port: buying {packs} packs of {name}")
            self.act.click(*xy)
            b["n"] += 1
            b["last"] = t["click"] = t["progress"] = now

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
            elif "list" in ui and t.get("sell_rolls", 0) < 12:
                # a long list of fish (a big chest holds many kinds): "Jual semua" is at its end
                self.note = "port: scrolling down to 'Jual semua'"
                if ready:
                    t["sell_rolls"] = t.get("sell_rolls", 0) + 1
                    self._scroll(t, ui["list"], 6, "port: down the list of fish, to 'Jual semua'", now)
            elif age >= 1.5:                           # nothing (left) to sell
                t["sold"] = True
                self.log("port: no 'Jual semua' at the end of the list - nothing sold" if "list" in ui
                         else "port: basket is empty")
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
            self._buy_bait(t, ui, age, ready, click, now)
        else:
            self.note, t["goal"] = "port: done, casting off", "spot"
            if ready:
                click(ui["leave"], "Belayar (leave the port)")

    def _setup(self, t, ui, age, ready, click, now):
        """The setup panel ("Sedia memancing"): the chosen technique's tile, the wanted bait, then start."""
        cfg = self.cfg
        t.pop("rebait", None)                          # the panel is open: from here on as at any start
        # the way out of the panel: "Tutup" at home (back to the rod); in another world "Balik ke darat"
        # (the town) or, in Semporna, "Kembali ke bot" (its boat view)
        way = next(((ui[k], say) for k, say in (("close", "Tutup (setup panel)"), ("ashore", "Balik ke darat"),
                                                ("toboat", "Kembali ke bot")) if k in ui), None)
        want, away = WORLD_SPOTS.get(cfg.spot), "ashore" in ui or "toboat" in ui
        if not t.get("leave") and self.at_spot != cfg.spot and (want or (away and cfg.spot in SPOTS)):
            # the panel of a place the bot does not know to be the chosen spot
            if want and want[1] == "kenyir" and "drive" in ui:
                if t.get("landed") == "kenyir" and cfg.spot == WORLD_LAND["kenyir"]:
                    self.at_spot = cfg.spot            # "Pergi memancing" puts the boat at the houseboat
                else:
                    self.note = f"setup panel: to the boat, for {want[0]}"
                    if ready:
                        click(ui["drive"], "Kemudi bot")
                        t.pop("landed", None)
                    return
            else:
                t["leave"] = Stop(f"cannot leave this place for {PLACES[cfg.spot][0]} - go there yourself, "
                                  "start fishing, then press F8")
                t.setdefault("why", "changing spot")
        if t.get("leave"):                             # out of bait: nothing to start with here
            self.note = f"{t.get('why', 'out of bait')}: closing the setup panel"
            if way is None:
                raise t["leave"]
            if ready:
                click(*way)
            return
        tech = technique(cfg)
        if tech in WORLD_NO_PLAY.get(want[1] if want else None, ()) and not self.dry:
            raise Stop(f"{TECHS[tech]} is not something the bot can play in {WORLDS[want[1]][0]} yet (the screen there "
                       "works differently) - choose Pancing Dasar or Pelampung in the control window, then press F8")
        name, order = TECHS[tech], tech_baits(cfg)
        self.note = f"setting up: {name}" + (f", {BAITS[order[0]]}" if order else "")
        # the wide panel names every tile that can be chosen; the old narrow one only has Pancing Dasar looked for
        tiles = ui["tiles"] if "tiles" in ui else {"dasar": ui["tile"]} if ui["tile"] else {}
        pick = ui.get("tile_pick") if "tiles" in ui else "dasar" if ui["tile_on"] else None
        if tech not in tiles:
            if age >= 3.0:
                raise Stop(f"setup panel: {name} cannot be chosen here (locked, or not offered at this spot) - "
                           "choose a technique yourself, start fishing, then press F8")
            return
        if pick != tech:
            if ready:
                click(tiles[tech], f"technique: {name}")
            return
        if ui.get("dim"):
            # the start button is dimmed - "Tiada umpan sesuai. Beli di kedai marin atau jeti.": nothing in
            # stock that this technique takes here (seen in the Mekong when the last bait was gone)
            none = Stop(f"setup panel: nothing to fish {name} with here (no bait in stock, or the game will not "
                        "start) - sort it out in the game, start fishing, then press F8")
            if age < 1.5:                              # (the panel is still being drawn)
                return
            if not order and spare_bait(cfg) is None:
                raise none
            self.log(f"no bait left for {name}")
            self._bait_run(t, ui, none)
            return
        if order and tech != "dasar":
            # a short list with nothing to scroll: take the wanted bait when it is there, else what the game picked
            have = [b for b in order if b in ui["bait"]]
            if not have and age < 1.5:                 # the list is still being drawn
                return
            if have and ui["bait_on"] != have[0]:
                if ready:
                    click(ui["bait"][have[0]], f"bait: {BAITS[have[0]]}")
                return
        elif order:
            none = Stop(f"setup panel: no {' or '.join(BAITS[b] for b in order)} on the bait list - "
                        "choose a bait yourself, start fishing, then press F8")
            if "list" in ui:
                # the bait list scrolls: wheel down a notch at a time until the wanted bait shows;
                # at the end of the list go back to the top and look for the second choice instead
                h = t.setdefault("hunt", {"i": 0, "down": -1})
                if h["i"] >= len(order):               # the choice was changed in the control window meanwhile
                    h.update(i=0, down=-1)
                want = order[h["i"]]
                if want not in ui["bait"]:
                    if ready:
                        if h["down"] < 0:              # the list may have been left half-way down
                            h["down"] = 0
                            self._scroll(t, ui["list"], -8, f"bait list: to the top, looking for {BAITS[want]}", now)
                        elif h["down"] < 6:
                            h["down"] += 1
                            self._scroll(t, ui["list"], 1, f"bait list: down, looking for {BAITS[want]}", now)
                        elif h["i"] + 1 < len(order):
                            self.log(f"bait list: no {BAITS[want]}")
                            h.update(i=h["i"] + 1, down=-1)
                        else:
                            self.log(f"bait list: no {BAITS[want]}")
                            self._bait_run(t, ui, none)
                    return
                have = [want]
            else:
                have = [b for b in order if b in ui["bait"]]
                if not have:
                    if age >= 3.0:
                        raise none
                    return
            if ui["bait_on"] != have[0]:
                if ready:
                    click(ui["bait"][have[0]], f"bait: {BAITS[have[0]]}")
                return
        if ready:
            click(ui["start"], "Mula memancing")
            t["started"] = now
            if not self.dry:
                self.bait_cfg = cfg.bait               # the choice in the control window is the one on the hook

    def stock_up(self, keys=None):
        """Asked for in the control window: on the next quiet moment at the rod, go and buy about
        cfg.stock_pcs pieces of every bait the shop sells (`keys`: only those)."""
        self.stock = [k for k in (keys or BAITS) if k in BAITS] or None

    def _pcs(self, t):
        """How many pieces of the bait in hand this trip buys."""
        return int(self.cfg.stock_pcs if t.get("stock") else self.cfg.buy_bait_pcs)

    def _stock_next(self, t):
        """A stock-up trip is through with one bait: on to the next one. -> True while there is one."""
        todo = t.get("stock")
        if not todo:
            return False
        todo.pop(0)
        t.pop("buy", None)
        if not todo:
            t.pop("stock")
            t["t0"] = t["progress"]                 # the way back gets the usual time
            self.log("stock up: done")
            return False
        t["buykey"], t["bait"] = todo[0], False
        return True

    def _bk(self):
        """The bait a port run buys: the one chosen in the control window; with none chosen there
        ("as the game picks"), the one _bait_run picked when the stock ran out."""
        return (self.trip or {}).get("buykey") or self.cfg.bait

    def _bait_run(self, t, ui, none):
        """Setup panel with neither bait left: turn this into a port run that buys some (and sells
        and fills up while there). `none` is the Stop to raise when that is not possible: bait
        buying or port runs are switched off, the panel has no "Tutup", or the port was just visited
        and there is still no bait (not sold there, or no money)."""
        cfg = self.cfg
        if self.dry or not cfg.sell_when_full or cfg.buy_bait_pcs <= 0 or t.get("port") \
                or not any(k in ui for k in ("close", "ashore", "toboat")):
            raise none
        if cfg.bait not in BAITS:                      # no bait chosen in the control window: buy the spare
            t["buykey"] = spare_bait(cfg)
            if t["buykey"] is None:
                raise none
        shop = self._shop_run(t)                       # (no boat on the way there: no fuel either)
        t.update(goal="port", sold=False, fuel=shop or not cfg.refuel, bait=False, leave=none)
        self.log(f"out of bait - off to {'Ah Seng' + chr(39) + 's shop' if shop else 'the port'} to buy {BAITS[self._bk()]}")

    def _scroll(self, t, xy, notches, what, now):
        """Wheel a list on a port-run screen. Not a click: the screen may look the same after it."""
        if self.dry:
            if t.get("would") != what:
                t["would"] = what
                self.log(f"would scroll: {what}")
            return
        self.act.scroll(xy[0], xy[1], notches)
        t["click"] = t["progress"] = now
        self.log(what)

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
        self.keep_released = self.releasing
        self.keep_clicks += 1

    def _same_sig(self, sig):
        a = self.keep_sig
        if a is None or sig is None or len(a) != len(sig):
            return a is None and sig is None
        return sum(abs(p - q) for p, q in zip(a, sig)) / len(a) <= 10

    def _lower(self, r, now):
        L = self.lowering
        cfg = self.cfg
        duel = self.duel is not None                   # another water than the settings are for, a new one every duel
        seabed, target = cfg.seabed_m, cfg.target_depth_m
        if duel:
            # the depth is read off the game's gauge; the bait stops Config.duel_off_bottom_m above
            # the bottom (unread, or switched off: to the bottom, as the game says)
            if L is None and now - self.line_since >= 0.4 and cfg.duel_off_bottom_m > 0:
                read = getattr(self.act, "seabed", None)
                self.duel["seabed"] = read() if read else None
            seabed = self.duel.get("seabed") or 0.0
            # (0.2 m more: the line runs on a little after the key is let go)
            target = max(seabed - cfg.duel_off_bottom_m - 0.2, 0.5 * seabed) if cfg.duel_off_bottom_m > 0 else 0.0
        target_y = depth_to_y(target, seabed) if target > 0 and seabed > 0 else None
        where = (lambda y: f" at about {y_to_depth(y, seabed):.1f} m of {seabed:g}" if duel else
                 f" at about {y_to_depth(y, seabed):.0f} m") if target_y else (lambda y: "")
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
            if (cfg.lower_to_bottom or short or duel) and L["pass"] == 1:    # the reel stopped by itself: press again
                L.update({"pass": 2, "resume": now + 0.25})
                return
            # the line never left the surface: the game did not take the key (seen in the Mekong right after
            # a catch card, 2026-12-12 - the bait hung at 0.5 m and nothing bit for five minutes). Press again.
            if seabed > 0 and r.marker_y < depth_to_y(1.5, seabed) and L["pass"] < 8:
                if L["pass"] == 2:
                    self.log("the line did not go down - pressing again")
                L.update({"pass": L["pass"] + 1, "resume": now + 0.7})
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
        # Reeling, yet the needle stays under the green: the game no longer has the key down (seen
        # 2026-12-13 - a tired fish hung at 3 m for eleven minutes; one fresh press landed it). Press again.
        if hold and zone in ("slack", "neutral"):
            since = getattr(self, "low_since", None)
            if since is None:
                self.low_since = now
            elif now - since > 6.0:
                self.act.hold(False)
                self.act.hold(True)
                self.low_since = now
                if now - getattr(self, "low_said", -99.0) > 60.0:
                    self.low_said = now
                    self.log("reeling but the line stays slack - pressing Space again")
        else:
            self.low_since = None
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
