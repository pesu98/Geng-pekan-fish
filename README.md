# Auto-fisher for Geng Pekan (Pancing Dasar)

A small Windows desktop app that watches the game in Chrome, reads the HUD from
screen pixels, and plays the bottom-fishing loop with normal keyboard/mouse input
(Space, F, W, S, A, D, E and mouse clicks on the game's own buttons). When the basket
is full it sails to the port, sells the catch, fills the tank, sails back and carries on.

## Install

Windows, Python 3.10 or newer, Chrome.

    pip install -r requirements.txt

`config.json` (your settings) is created on first run and is not part of the repo.

## Two modes

|                      | Normal mode                              | Background mode                          |
|----------------------|------------------------------------------|------------------------------------------|
| Start                | `Start normal mode.bat` / `python autofish.py` | `Start background mode.bat` / `python autofish.py --background` |
| Where the game runs  | your own Chrome, as you play it          | a second Chrome window that belongs to the bot |
| How the bot sees it  | reads the screen                         | gets pictures straight from that tab     |
| How it presses keys  | your real keyboard and mouse             | sends them into that tab only            |
| While it runs        | the game must be the window in front; the PC is busy | use the PC for anything else; the game window can be covered |
| Start / pause        | F8 (F9 quits) or the buttons             | the buttons only (no hotkeys, you are typing elsewhere) |

Everything else - what the bot does, the settings, the port run - is the same in both.

### Background mode, first time

1. Start it and press **Open game window**. A separate Chrome window opens with the game
   (its profile lives in `%LOCALAPPDATA%\GengPekanAutofish\chrome-profile`; your normal
   Chrome is not touched).
2. That window is a fresh browser, so the game starts as a new player. Bring your own
   progress in yourself: on the title screen use **Dah ada akaun? Masuk dengan Google atau
   Kod Pulih**, or in your normal Chrome copy the backup code (Tetapan > Simpan kemajuan >
   Salin kod sandaran) and paste it there (Tetapan > Masukkan kod > Pulihkan).
   The game keeps its save inside each browser: from then on the progress made by the bot
   is in the bot's window. Play in one of the two only, or carry the code across again.
3. Go to the fishing screen (or the sea map) in that window and press **Start**.

Good to know:

- Do not minimise the bot's window. Behind other windows or on another screen is fine.
- When it starts, the bot sizes that window so the game's page is 1620 x 911 - the layout
  the detectors were tuned at - whatever your screen is. A screen set to 125 % or 150 % in
  Windows is fine.
- If you want to play by hand in that window, press Pause first.
- **Open game window** also brings that window to the front when it is already running
  (it is an ordinary Chrome window named "Geng Pekan"; it may sit behind your other windows).
- Checked on a live game (2026-12-04, another program in front the whole time, screen at
  150 %): start of a session from the sea map ("Pancing di sini", Dasar, Kepala Ayam from
  the scrolling bait list, "Mula memancing"), lowering to the set depth, strikes, fights
  with special moves and HENTAK, the net, storing the catch - 9 fish in 5 minutes, about
  26 pictures a second. And the port run, twice, from "Masuk pelabuhan" on: Jual semua
  (21 fish, +4,913 Dinar), Minyak > Isi penuh, Belayar, the map, back to the spot, setup,
  fishing again - about 50 s. Not yet checked in this mode: a snagged line.
- If the pictures stop coming (seen once, for a few seconds; a minimised window does it),
  the bot reconnects by itself and carries on.

## Run

    python autofish.py --dry-run    # watch only: shows what it sees, sends nothing
    python autofish.py              # real run, normal mode
    python autofish.py --background # real run, background mode
    python autofish.py --background --start   # ... and begin at once, without pressing Start
    python autofish.py check        # save check.png = exactly what the bot is looking at
    python selftest.py              # offline tests against saved frames in samples/

A real run writes everything its log box shows to `autofish.log`. Writing the word `start`
or `pause` into a file `control.txt` in this folder does the same as pressing the button
(for a script, or a helper, watching the bot while you are away).

The steps below are for normal mode.

1. Open the game in Chrome, go fishing, pick **Pancing Dasar**, reach the
   "Tahan untuk turunkan tali ke dasar" prompt.
2. Start the app. Keep its small window off the game picture.
3. Click the game once, press **F8** to start / pause. **F9** quits.

The bot only sends input while the Chrome window titled "Geng Pekan" is the
active window, and it releases Space the moment you pause or switch away.

## What it reads and does

| On screen                               | Action                                        |
|-----------------------------------------|-----------------------------------------------|
| Yellow hook marker on the depth gauge   | Hold Space until the marker stops moving, or until `target_depth_m` |
| Gold **SENTAP!** ring                   | Tap Space once                                |
| Tension dial, fill arc green/blue/white | Hold Space (reel)                             |
| Tension dial, fill arc amber/red        | Release until the needle drops back           |
| Gold **TEKAN** arrow, left or right     | Hold A (arrow left) / D (arrow right) while it shows |
| Special-move card (symbol in a ring)    | Do what the symbol says once its timer starts - see below |
| Orange **HENTAK!** button (energy full) | Press E (hard snap)                           |
| Reeling with the needle low in the green | Press W every 0.8 s (pumps the fish up faster) |
| Needle in the red                       | Let go and press S (not seen live yet)        |
| Teal landing-net ring (SAUK)            | Press F                                       |
| Line snagged (gold **Kendurkan** under teal **Putuskan tali**) | Click Kendurkan, wait ~1.1 s, click Sentap; repeat until free |
| Cream "Simpan dalam peti" button        | Click it once, then wait for the fishing screen |
| "Peti ais penuh" card (basket full)     | Port run: sell, refuel, sail back - see below  |

### Special-move cards

The card at the bottom first shows a warning (ring full), then the move runs
(ring drains). The bot reads the symbol and answers once the ring starts to drain:

| Symbol / label            | Answer                                  | Checked on the live game |
|---------------------------|-----------------------------------------|--------------------------|
| LERET ATAS (swipe up)     | W every 0.22 s                          | yes - "Cabut dari Lubang", 3 presses, result "Padu!" |
| LERET BAWAH (swipe down)  | S about every 1.3 s                     | no  |
| TARIK KIRI / TARIK KANAN  | hold A / D                              | no  |
| TEKAN!                    | let go, then one tap of Space           | no  |
| TAHAN / LEPAS             | hold / release Space                    | no  |
| CANTIK, KEKALKAN          | normal tension control                  | no  |

The "no" rows are recognised from the game's own symbol shapes (`glyphs.npz`)
and answered the way the game describes them, but no fish has shown them to the
bot yet - watch the first time one appears. Set `use_prompts` to `false` to
turn all of this (arrows and cards) off.

### Snagged line ("Tersangkut")

The line can only snag while the bait rests within 0.5 m of the seabed. The game
wants the line slackened (Kendurkan), the hook left to drop for 0.7-1.7 s, then a
snap (Sentap); each snap frees it with roughly a 1-in-3 chance and a miss strains
the line, so about three misses in a row break it. The bot never uses "Putuskan
tali". If the line does break, the game opens its re-rig panel, which the bot does
not play - it stops after 30 s of not recognising the screen.

To avoid snags altogether set `target_depth_m` a couple of metres above the seabed
(e.g. `57` on a 60 m spot). `free_snag: false` makes the bot stop and beep instead
of freeing the line itself.

### Basket full: the port run

When the "Peti ais penuh" card comes up the bot leaves the rod and works through the
game's own screens. It does not follow a fixed script: on every frame it recognises
which screen is up and does the next thing for that screen.

| Screen                                         | What the bot does                           |
|------------------------------------------------|---------------------------------------------|
| "Peti ais penuh" card                          | **Ke pelabuhan** (the game swaps the new fish in if it is worth more than the cheapest one, otherwise lets it go) |
| "Peti penuh" dialog on the sea map             | **Belayar ke Kuala Pusaka**                 |
| Sea map, boat moving ("Berhenti" button is up) | waits                                       |
| Sea map, stopped at the port                   | **Masuk pelabuhan**                         |
| Port panel                                     | Jual tab > **Jual semua**, Minyak tab > **Isi penuh**, then **Belayar** |
| Sea map again                                  | clicks the small map (top right)            |
| "Peta Laut Pusaka" big map                     | clicks the fishing spot (`spot_xy`, Laut Dalam by default) |
| Sea map, stopped at a fishing spot             | **Pancing di sini**                         |
| Port panel, after the tank is full            | **Umpan** tab: buys your bait, as many packs as the strikes used up |
| "Sedia memancing" panel (how to fish)          | Dasar, the bait you chose (scrolls the bait list to find it), **Mula memancing** |
| "Minyak habis" dialog (tank ran dry, the game towed the boat) | **Tutup**, then to the port for fuel first |

A whole run takes about a minute. It also picks up half-way: press F8 on the sea map,
in the port or on the setup panel and it carries on from that screen.

Good to know:

- "Jual semua" sells **everything** in the basket, rare fish included.
- "Isi penuh" costs a few Dinar each visit (14 Dinar for 90 L when it was tested).
  Without it the tank runs dry after a trip or two and the game tows the boat for a fee.
- If the bait you chose is not on the list it takes the other one (Kepala Ayam /
  Kembung Hidup); if neither is there it stops and beeps.
- The buttons are recognised by their text (`labels.npz`), so the wrong button is not
  pressed when the game shows something else - the bot waits, and stops with a beep
  after 90 s without progress (`trip_timeout_s`) or after four clicks that change nothing.
- **Stop after N fish** still applies: with N = 59 on a 59-fish basket the bot stops
  just before the basket is full. Use 0 for an endless loop.
- Checked on the live game: tow dialog, sail to the port, empty-basket panel, fill-up,
  sail back, setup panel, fishing again. Read from saved frames only (basket was not
  full during the test): the first two clicks, "Ke pelabuhan" and "Belayar ke ...", and
  the "Jual semua" button.
- The game changes: its update of 2026-12-04 redrew the setup panel (handled, both
  designs are recognised) and the reel now stops part-way while lowering (the bot presses
  again). The port panel and the sea map were checked again after that update. Still only
  read from saved frames: the full-basket card and its "Belayar ke ..." dialog - if they
  were redrawn, the bot stops there with a message instead of clicking blindly.

Untick "Basket full: sell at the port..." to get the old behaviour: stop with a beep and
leave the card to you.

It stops by itself (with a beep):

- A catch card is already open when you press F8 (it did not see the fight, so
  it will not guess which button to press).
- After its one click on "Simpan dalam peti" a screen it does not know stays up for
  5 s (`keep_timeout_s`).
- No bite for 5 minutes, or the screen is not recognised for 30 seconds (a popup
  or menu needs you).

## Settings

The control window has the everyday ones: **Stop bait at** (depth in metres, 0 = off),
**Seabed** (the second number on the game's depth gauge), **Stop after** N fish, the
port run (**Basket full: sell at the port...**, **fill the tank there**, and the **bait**
to pick when fishing starts again), and under **More settings** a tick box for each
other behaviour. A change takes effect at once,
also while the bot is running, and is saved to `config.json`; a value that cannot be
used turns red and is ignored. Clicking the window takes focus away from the game, so
the bot waits until you click the game again.

The same settings by their `config.json` names (the file also holds the rarely
changed timings):

- `target_depth_m` - stop the bait at this depth, e.g. `30` (`0` = off). The bot
  lets go of Space when the hook marker reaches that depth; on the live game it
  landed within 1 m. If the reel stops by itself before the target it presses once more.
- `seabed_m` - the second number on the depth gauge ("30 / 60 m" -> `60`). The bot
  cannot read that number, so change it when you fish a spot with a different depth.
- `lower_to_bottom` - (used when `target_depth_m` is 0) `false` stops where the reel stops (digital stop or seabed);
  `true` presses a second time to go all the way down.
- `release_on_amber` - `true` lets go in the amber zone, `false` only in the red.
- `resume_tension` - how far the needle must fall before reeling again (0-1).
- `free_snag` - free a snagged line with Kendurkan + Sentap (`true`).
- `use_prompts` - answer TEKAN arrows and special-move cards (`true`).
- `use_hentak` - press E when the HENTAK! button shows (`true`).
- `pump_every_s` - seconds between W presses while reeling (`0.8`; `0` = never).
- `ease_with_s` - press S when the needle is in the red (`true`).
- `max_catches` - stop after N fish (0 = no limit).
- `sell_when_full` - basket full: do the port run (`true`); `false` = stop and beep.
- `refuel` - fill the tank at the port during that run (`true`).
- `buy_bait` - buy that bait at the port (Umpan tab > **Beli**): as many packs of 6 as there
  were strikes since the last time, or `bait_packs` packs every visit when that is above 0.
  The game takes the price in Dinar at once, without asking.
- `bait` - bait to pick on the setup panel: `"kepala"` (Kepala Ayam), `"kembung"`
  (Kembung Hidup) or `""` to leave the game's choice alone.
- `spot_xy` - where the fishing spot is on the "Peta Laut Pusaka" map, as fractions of
  the game picture `[x, y]`; `null` = Laut Dalam `[0.4996, 0.2]`. Only in `config.json`:
  to fish another spot, open that map, run `python autofish.py check`, and read the
  spot's position off `check.png` (x / width, y / height).
- `stage` - `[left, top, width, height]` in screen pixels, only if `check.png`
  shows the auto-detected game box is off.

## Files

- `vision.py` - pixel detectors (pure functions on a numpy frame)
- `glyphs.npz` - the eight card symbols, rendered from the game's SVG shapes
- `labels.npz` - the button / bait names the port run recognises; `mklabels.py` cuts
  them out of the `samples/trip_*.png` frames
- `bot.py` - the decision logic
- `winio.py` - normal mode: window lookup, screen grab, key/mouse input (ctypes)
- `cdpio.py` - background mode: the bot's own Chrome window, pictures and input through
  Chrome's remote-debugging connection (standard library only)
- `autofish.py` - control window and main loop
