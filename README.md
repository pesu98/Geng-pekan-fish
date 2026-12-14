# Auto-fisher for Geng Pekan

A small Windows desktop app that watches the game in Chrome, reads the HUD from
screen pixels, and plays the fishing loop - bottom fishing, or one of four other
techniques (see "Fishing techniques") - with normal keyboard/mouse input
(Space, F, W, S, A, D, E and mouse clicks on the game's own buttons). When the basket
is full it sails to the port, sells the catch, fills the tank, sails back and carries on.

It can also run **in the background**: the game then lives in a Chrome window of the bot's
own, which it reads and plays without your mouse, your keyboard or the active window - you
keep using the PC. See "Background mode" below.

## Install

Windows, Python 3.10 or newer, Chrome.

    pip install -r requirements.txt

`config.json` (your settings) is created on first run and is not part of the repo.

### As one program file

    pip install pyinstaller
    build.bat

makes `AutoFisher.exe` in this folder: the same app in one file, no Python needed to run
it. It takes the same options (`AutoFisher.exe --dry-run`, `--start`, `check`) and keeps
`config.json`, `autofish.log`, `check.png`, `stop.png` and `chrome-profile/` next to itself. It has no console
window, so `check` only writes `check.png`. Build it again after changing the code or
`labels.npz`.

The side-by-side build is `AutoFisher-Console.exe`. Run `build.bat console` to rebuild that edition.
The Mekong time update can be built alongside the running console with `build.bat mekong`
(`AutoFisher-Mekong.exe`). At each Mekong departure the bot confirms Malam or Maghrib
before pressing Pergi memancing. The recorded Mekong form offers Malam bulan penuh.
The Session tab shows the destination, fishing and travel stages, completed trips and recent actions.
Start and Pause control the session. Trip settings holds the destination, tackle and full-basket policy.

## Run

    python autofish.py --dry-run    # watch only: shows what it sees, sends nothing
    python autofish.py              # real run
    python autofish.py --start      # real run that brings the game to the front and starts at once
    python autofish.py check        # save check.png = exactly what the bot is looking at
    python autofish.py login        # background mode: the bot's Chrome as a plain window, to sign in
    python autofish.py --background # start in background mode (--normal: in normal mode), whatever the tick box said
    python selftest.py              # offline tests against saved frames in samples/

With `--dry-run` no click is sent, so on the port-run screens and the catch card the bot
only names the button it would click ("would click: open the sea map") and waits for you
to click it; it does not stop because the screen stays the same.

1. Open the game in Chrome, go fishing, pick **Pancing Dasar**, reach the
   "Tahan untuk turunkan tali ke dasar" prompt.
2. Start the app. Keep its small window off the game picture.
3. Click the game once, press **F8** to start / pause. **F9** quits.

The bot only sends input while the Chrome window titled "Geng Pekan" is the
active window, and it releases Space the moment you pause or switch away.

## Background mode

Tick **Run in the background** in the control window (`"background": true`). The steps
above then become:

1. Start the app. It opens the game in a Chrome window of its own (a separate Chrome with
   its profile in `chrome-profile/` next to the program - your normal Chrome is not touched).
2. The first time: sign in to the game in that window ("Dah ada akaun?"), the same account
   as always. The sign-in is remembered. Close the game in your normal Chrome - one account
   in two windows at once is asking for trouble.
3. In that window go to where the bot can take over (the fishing screen, the sea map, the
   port or the setup panel) and press **Start** in the control window.
4. Use the PC for anything else. The game window may sit behind your other windows; tick
   **off-screen** to park it beyond the edge of the screen (untick to get it back - quitting
   the app also brings it back).

How it works: the picture is read from the window itself (`PrintWindow`), so it does not
matter what covers it, and keys, clicks and wheel go to the page through Chrome's DevTools
connection - your pointer does not move and the window you are typing in keeps the focus.
That Chrome is started with the switches that keep a covered window drawing at full speed,
and muted (`mute_game`).

Good to know:

- Do not minimise the game window: a minimised window is not drawn. If you do, the bot puts
  it back behind your other windows.
- **F8 / F9** only count while the control window or the game window is the active one, so
  they stay free for the program you are working in. The Start / Pause button always works.
- Keep the game as the tab showing in that window; the bot waits if another tab is in front.
- You can click in the game window yourself at any time (pause first, or the bot plays on).
- Chrome only allows this kind of control on a profile folder of its own, which is why the
  game cannot stay in your everyday Chrome window for this mode. The control port
  (`debug_port`, 9333) listens on this PC only; programs on this PC could use it to drive
  that one Chrome window, which holds nothing but the game sign-in.
- If Google refuses to sign in there ("this browser may not be secure"): quit the app,
  close that Chrome window, run `python autofish.py login` (`AutoFisher.exe login`), sign in
  in the plain window it opens, close it, start the app again.
- Reading the window costs a little more than reading the screen (about 22 ms a picture
  against 10), so the bot looks at the game a few times a second less often.
- Input is sent without waiting for the page to answer, so a moment where the game is busy
  (the 3D measuring board loading, say) does not hold the bot up.
- Checked on the live game, with the game window covered and never the active window: sea
  map, big map, "Pancing di sini", setup panel with the bait list scrolled, lowering, strike,
  fights with special moves, HENTAK and the net, catch cards (kept, and let go at 8 and 10
  Dinar), and a whole port visit - sell, fill up, buy bait, sail back, fish on.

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
| Catch card, "Jual di pelabuhan lebih kurang N Dinar" | N at or above `keep_min_dinar` (100): click **Simpan dalam peti**; below it: click **Lepaskan**. Once, then wait for the fishing screen |
| Catch card whose price cannot be read   | Simpan dalam peti - or Lepaskan when the game lights that button up for a small fish (`release_small`) |
| Catch card with no "Simpan dalam peti" at all ("Tangkap & lepas" - a protected fish that may not be kept or sold) | **Lepaskan**, after a 1.5 s look, whatever the settings say; counted as a fish let go |
| "Spesies dilindungi" panel (a protected animal on the hook, a turtle say; the rod and gauges are gone) | Click **Potong tali**, keep **Tahan untuk lepaskan** pressed until it has filled (about 1.5 s), then click **Teruskan** on the "... selamat" card; whatever the settings say. Logged as "protected animal set free" |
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

### Fishing spots

**Fish at** in the control window chooses where the bot fishes. Each spot brings its own two
depths, which fill the **Stop bait at** and **Seabed** boxes when you choose it:

| `spot`               | In the game        | Seabed | Stop bait at |
|----------------------|--------------------|--------|--------------|
| `laut_dalam`         | Laut Dalam         | 60 m   | 41 m |
| `pulau_pusaka`       | Pulau Pusaka       | 12 m   | 8 m  |
| `unjam_tok_wan`      | Unjam Tok Wan      | 23 m   | 16 m |
| `terumbu_pusaka`     | Terumbu Pusaka     | 10 m   | 7 m  |
| `kelong_pak_mail`    | Kelong Pak Mail    | 9 m    | 6 m  |
| `muara_kuala_pusaka` | Muara Kuala Pusaka | 3 m    | 2 m  |
| `sungai_pusaka`      | Sungai Pusaka      | 4 m    | 3 m  |
| `pantai_pasir`       | Pantai Pasir       | 3 m    | 2 m  |

- The seabed figures are what the sea map showed ("Dalam 23 m"); the tide moves them by a
  metre or two, which does not matter: the bot stops the bait at the same share of the gauge.
  Only Laut Dalam's 41 m is a tried depth - the others are simply two thirds of the way down.
  Type your own into the two boxes: they are remembered for that spot (`spot_depths`).
- The bot knows where the boat is from the sea map's header (top left: the spot's name). It
  fishes ("Pancing di sini") only where the header names the chosen spot; anywhere else it
  opens the big map and clicks the spot. If the boat still is not there after three tries it
  stops with a beep.
- The fishing screen does not tell it the spot. So after Start (also after a pause of more
  than 15 s - you may have moved the boat), and when you choose another spot while it
  fishes, it first steps out to the sea map - back arrow, and **Balik ke laut** if the game
  asks - and from there either goes straight back in (right spot, about 10 s) or sails to
  the chosen one. A bait that is down at that moment is pulled up with it.
- Changing the spot does not go by the port. Sailing uses fuel; the tank is filled on the
  next port run.
- The bot fishes with the technique chosen under **Technique** (next section), also where
  the game marks another one as "Sesuai di sini" for the spot.
- **wherever the boat is** switches all this off: the bot fishes where it finds itself and
  after a port run sails back to `spot_xy` (Laut Dalam if that is not set) and takes
  whatever fishing spot is there. Choose a named destination for a checked return.
  Hutan Bakau uses the boat position from its recorded mini-map and still needs a live landing test.

### The other worlds (Pintu Dunia)

The **Spot** list also holds the fishing spots of four of the game's other worlds
("Pintu Dunia" on the sea map, "Ekspedisi" on the town's menu). Choose one and the bot goes
there by itself and keeps the same round as at home: fish, and when the bait is gone go and
sell the catch and buy bait - at Ah Seng's tackle shop in town, which is much nearer than the
home port - then back.

| World | Spots (depth) | How the bot gets to the spot |
| --- | --- | --- |
| Kenyir | Rumah bot 8 m, Tunggul mati 8 m, Teluk sunyi 6 m, Lubuk dalam 15 m, Tanjung batu 9 m | "Kemudi bot", "Pilih destinasi", the spot's row - then it **steers the boat itself** (W held, A / D as the guide card says "Belok kiri / kanan", hands off at "Lepaskan pendikit") and clicks "Labuh di sini" |
| Rajang | Jeti Rumah Panjang 4 m, Kuala Anak Sungai 9 m, Teduhan Buah 6 m | "Lubuk", the spot's row; the perahu sails there by itself; "Labuh di sini" |
| Mekong | Tebing Pulau Koh Preah 6 m, Bibir Lubuk 28 m, Hujung Beting 4 m, Tepi Lubuk Kampi 14 m | as Rajang |
| Semporna | Unjam laut dalam 18 m (the only place to fish there) | "Carta laut", "Unjam laut dalam", "Bawa bot ke sini", "Lajukan", then the gold "Memancing" |

- **The errands: Ah Seng's shop.** Kedai Pancing Ah Seng in town buys the catch and sells
  every bait, with no boat ride. Out: the fishing screen's back arrow and, when the chest has
  fish in it (Rajang, Mekong, Semporna), the session card's "Ke Ah Seng"; otherwise "Balik ke
  darat" (the town), "Pergi", "Cari", and the bot types `Ah Seng` into the search panel and
  clicks the row "Kedai Pancing Ah Seng". In the shop: the "Bakul" pill top right (the
  counter), "Jual ikan", "Jual semua ikan", "Selesai"; then "Lihat rak", the bait's card (the
  shelves are wheeled down until it shows), "Tambah ke bakul" once for every pack, the pill
  again, "Bayar di kaunter", "Selesai"; the arrow top left, "Pergi", "Ekspedisi", and the
  world's own way to the spot. A whole round from Rajang - two fish sold, bait bought, back at
  the rod - took 44 seconds; from Kenyir over the search panel 36.
  The bot is careful in there: it clicks only buttons whose words it has read, it does not
  add bait to a basket that already holds something (it stops and says so), it pays only for
  a basket with its own one line in it, and from the rod workshop ("Bengkel joran", where
  upgrades cost Dinar) it only walks out.
- **... or the home port.** Typing into the search panel only works in the bot's own Chrome
  window (**Run in the background**). With the game in your own browser, or with **Other
  worlds: sell and buy bait at Ah Seng's shop** unticked, the errands go the long way as
  before: "Balik ke darat", "Pergi", "Memancing", "Turun laut naik bot", the big map, the
  port (sell, fuel, bait), then "Pintu Dunia" on the sea map there and back into the world -
  65 seconds from Rajang. The same happens on a trip where the search does not find the shop.
  When no errand is needed - the bot was just started, or another spot was chosen - it goes
  from the town's menu straight to "Ekspedisi".
- **Where the boat is.** A world's fishing screen does not say which spot this is the way
  the home sea map does, so a bot that was just started leaves for the town and comes back
  in (about 40 seconds) to be sure. From then on it knows.
- **Bait.** The worlds fish with the home baits under their own names - "Udang Sungai" is
  Udang Hidup, "Cacing Tanah" Cacing Laut, "Hati Ayam" Kepala Ayam, "Buah Hutan" / "Buah Ara
  Hutan" Buah Ara, "Ikan Riel Hidup" Tamban Hidup, "Doh Roti" Roti - so **Bait** is chosen as
  always and bought under its home name (the packs are the same at Ah Seng's as at the port:
  **Buy bait** pieces, rounded up to whole packs). Not every world takes every bait: Rajang's bottom line
  takes Udang Hidup, Cacing Laut and Buah Ara; Kenyir's also Kepala Ayam and Isi Kelapa;
  Mekong's also Tamban Hidup, Kepala Ayam and Roti; Semporna's Udang Kecil, Sotong Potong,
  Kembung Hidup and Tamban Hidup. A bait the world does not take is not on its list: the bot
  goes to buy some once and, when it is still not there, stops and says so.
- **Fuel.** The worlds use none, and a trip to Ah Seng's shop none either; only the leg
  between the jetty and the port does.
- **Techniques.** Kenyir and the rivers offer Pancing Dasar, Pelampung and Lontar; Semporna
  all but Tunda. Pancing Dasar is tested in all four, Pelampung in Kenyir (there a prawn
  carries the float off sideways - "Pelampung bergerak ke tepi..." - and the bot strikes a
  second later). **Lontar is not played in Kenyir and the rivers yet**: the fishing screen
  there has no aim ring the way the home sea's has, so the bot stops at the setup panel and
  says so.
- **Stuck in Kenyir.** The lake is full of sunken trees. A boat whose distance on the guide
  card stops changing for 10 seconds is taken back to the town and in again (that puts it at
  the houseboat); after three tries the bot stops and asks for a hand.
- **Giants of the Mekong.** A giant comes with its own catch card: the fish held up in the
  boat, "Simpan dalam peti" as a dark button bottom right and a cream "Panggil pasukan
  gergasi" bottom left. That second one is the game's "Lepaskan" for a giant: the fish is
  handed to a team that tags it and lets it go, for a wage of about its market price. The bot
  keeps a giant that may be kept (Pari Gergasi). A protected one (Patin Gergasi Mekong,
  "Tangkap & lepas") has no keep button, so the bot presses "Panggil pasukan gergasi" and plays
  the dialog behind it: "Telefon pasukan", "Siram air" again and again until the team is
  there, "Timbang", "Tahan untuk pasang tag" held down until the ring is full, "Selesai".
  That dialog was worked out by hand on a real fish; the bot's own run of it is tested
  offline only, until the next protected giant bites.
- **A full chest in another world.** The chest has 192 places. In the Mekong the full-chest
  card's last button leads straight to Ah Seng's counter: the bot sells everything there (seen:
  192 fish, 40,579 Dinar), closes the receipt, buys bait if that is due and sails back. Not
  seen yet: the same card in Kenyir, Rajang and Semporna (the game's script gives it the same
  shape there). Notes for all of this: `WORLDS.md`.

### Fishing techniques

**Technique** in the control window chooses how the bot fishes - the tile it picks on the
game's "Sedia memancing" panel. All of them end in the same fight (the tension dial) and the
same catch card; what differs is how the fish gets on the hook:

| `technique` | In the game   | What the bot does until the fight |
|-------------|---------------|-----------------------------------|
| `dasar`     | Pancing Dasar | holds Space until the bait is at **Stop bait at**, waits, taps Space on the gold SENTAP! ring |
| `jigging`   | Jigging       | holds Space until the jig is on the seabed and the rhythm bar shows; then one tap of Space each time the yellow cursor crosses the green part of the bar ("Rentak"). Every tap lifts the jig a little: when it has climbed a quarter of the way, **S** drops it again. The bite is the same SENTAP! ring |
| `tunda`     | Tunda (trolling) | nothing - the boat drags the lure. Clicks **SAMBAR JORAN!** the moment it comes up, and **Kejar burung!** (birds over a shoal; `chase_birds: false` leaves that one alone) |
| `pelampung` | Pelampung     | taps Space to cast (**LONTAR**). When the float goes under, a ring shrinks around the middle of the screen: orange while it is too big, green for about half a second, orange again. The bot taps Space while it is green |
| `apollo`    | Apollo        | lowers the rig to **Stop bait at** and waits. Fish hook themselves one by one (the game shows **GULUNG** from the first one on); `apollo_wait_s` (8 s) after the first, the bot holds Space, which starts the fight. Afterwards the game lists every fish that came up ("3 ekor naik serentak"); the bot presses **Siap**, which puts them all in the chest |
| `lontar`    | Lontar (casting) | presses the mouse on the water and pulls it back: a ring shows where the lure will land, yellow on open water, green on the structure the fish hide in (the unjam, roots, poles, rocks). The bot tries a handful of pulls until the ring is green, lets go (the cast), then reels the lure back with Space in the way the fish wants it (see "Lontar: reeling the lure" below). A lure that comes back empty is cast again, straight at the place that was green last time |

#### Lontar: reeling the lure

A fish that swims after the lure ("Ada ikan mengekor!") takes it only when the lure moves the
way that fish likes, and turns away after about two seconds of anything else. The game does not
say which fish it is, only (in the hint at the bottom) which style it takes your reeling for.

- **Minnow and spoon** (Umpan Tiruan, Sesudu Berkilat). The fish want either fast reeling
  (Space held, "Karau laju": Haruan Kedak, Sebarau, most others), twitching (taps,
  "Sentak-sentak": Haruan, Toman, Siakap) or, the Jenahak alone, slow reeling. The bot reels
  fast; when a fish follows and has not struck after 0.6 s it changes to a tap every half
  second. A fast-reel fish has had its chance by then and still strikes for a while, a twitch
  fish is still there. Live at Sungai Pusaka: 8 followers, 7 hooked. **Lontar: reel the lure**
  in the control window (`lontar_style`) can pin one style instead: always fast, always
  twitch, always slow.
- **The frog** (Katak Tiruan, fresh water only) is the same for every fish: a tap makes it
  hop and the fish pounces while it rests. The bot taps every 0.65 s whatever the style
  setting. Live: 6 fish hooked in under three minutes.
- **The popper** (Popper Permukaan) has a third rule (fast pops, then a pause). The bot does
  not know it yet and reels it like a minnow.
- The lure itself is yours to choose on the game's setup panel; the bot reads it off the
  tackle card and never changes it.
- A click on the game's window makes the game let go of Space. The bot presses it again
  (at once when the hint says "Umpan diam", otherwise every three seconds), so a click of
  yours no longer ends in "the lure will not come back in".
- When a follower turns away the log says so, with the style Abang Jo names for it.

- **Where:** every spot on the list offers all six, except **Tunda at Pantai Pasir** (fished
  from the beach: the tile says "Perlu bot"). A tile the game has greyed out is not clicked:
  the bot stops at the setup panel and says so. Bubu Ketam (crab pots) is not on the list.
- **Lontar needs the Casting rod** (port, **Kelengkapan**, 260 Dinar - the only rod marked
  "Lontar"); until it is bought the tile stays locked. The game changes rod by itself with
  the technique, so Pancing Dasar keeps the rod it had.
- **Bait:** Jigging, Apollo and Lontar use a lure that never runs out, so nothing is chosen and
  nothing is bought for them at the port. Tunda takes Tamban Hidup when that is the **Bait**
  in the control window, otherwise the lure the game picks (Umpan Tiruan). Pelampung takes
  Udang Kecil, Udang Hidup, Cacing Laut or Isi Kelapa when one of them is the **Bait**,
  otherwise what the game picks; its bait list holds nothing else the bot knows.
- **Depth:** only Pancing Dasar and Apollo use the two depth boxes. A jig always runs to the
  seabed; Tunda, Pelampung and Lontar have no depth gauge at all.
- **Keep fish worth ... Dinar:** Apollo's list of fish shows no prices, so everything on it
  is kept. The other techniques end in the usual catch card.
- **Changing it while the bot fishes:** the fishing screen names its technique on the tackle
  card (bottom left). When that is not the one chosen, the bot clicks the card, picks the
  tile on the setup panel and starts again - also right after Start, if the game was left on
  another technique. A fish that bites in between is landed first.
- The technique is read off the tackle card and the float's ring and buttons by colour and
  shape at the game picture's own size (1620 x 911, as in background mode). In a window of
  another size Tunda, Pelampung and Lontar may not be recognised; the other three still work.
- Lontar is the one technique played with a mouse drag. In background mode that goes to the
  game's own Chrome like every other input; in the foreground mode the real pointer is
  dragged across the game window for each cast.
- "No bite for 300 s" stops the bot with the lure techniques as well (there is no bait to
  fetch then).

### Duel Pancing (the Arena)

A duel is three minutes of fishing against one opponent - another player, a recording of
one ("BAYANG"), or the game's AI - with a scoreboard across the top of the screen. The bot
knows a duel by that scoreboard and then fishes it by the duel's own rules, whatever the
control window says:

- always bottom fishing (the game sets it, with a bait of its own): line to the bottom,
  strike, fight, net. The tension dial sits lower than usual there, under the scoreboard.
- no catch card: the game scores and stores a landed fish by itself. No trips, no bait,
  no spot check, no "no bite" stop.
- when the scoreboard is gone the duel is over. On the Arena's pages (known by the
  "‹ Arena" pill) the bot presses one thing only: the gold button that starts the next
  duel - **Cari lawan** in the lobby, **Duel lagi** on the result page - and then waits
  for the fishing to begin. It never presses "Cabar kawan", "Duel Pro" or anything else.
- untick **Duel Pancing: start every duel itself** (`duel_auto`) and it presses nothing
  there: it fishes the duels you start and waits in between.
- no duel for 10 minutes (`duel_wait_s`): it stops. To go back to ordinary fishing, press
  F8 twice (pause, start) once you are on a fishing screen again.

Start it with F8 in the duel's lobby or during a duel. Duels are played for trophies on a
league table against other people; a bot there is your own call and your account's risk.

### Leaving the PC alone with the bot

In background mode the game gets its input straight from the bot; the real mouse and keyboard
are not touched. To Windows that looks as if nobody is there: after four minutes it calls the
PC idle, and whatever waits for that starts - sleep, the screen saver, a scheduled task with
an "on idle" trigger (one that shuts the PC down an hour later, for instance).

With **Keep the PC awake while the bot runs** (`keep_awake`, on by default) the bot asks
Windows not to sleep and, every 30 s, sends a mouse "move" of no distance: the pointer stays
where it is and no program receives a click or a key, but Windows counts it as input. This
only happens while the bot is running - paused, stopped with a beep or closed, the PC goes
idle as usual. The screen stays on as well; switch the monitor off by hand if you want it dark.

### The game reloads: back out to sea

When the game page is loaded afresh - the game updated itself, the window was reopened -
the boat is back at the jetty and the game shows its title screen. The bot clicks its way
back to the sea map, one screen at a time, and from there sails to the chosen spot as above:

| Screen                                  | What the bot does           |
|-----------------------------------------|-----------------------------|
| Title screen                            | **Sambung**                 |
| "Apa baru" notice over the title screen | **Jom main**                |
| "Ada dua simpanan" notice, saves the same | **Teruskan**              |
| The town, nothing open                  | the round **Pergi** button  |
| "Pergi ke mana?" menu                   | **Memancing** (Naik bot)    |
| "Jeti Tok Wan" dialog                   | **Turun laut naik bot**     |

- The basket and the money survive a reload; a fish that was on the hook is lost.
- "Ada dua simpanan" (the game found a save on this device and one online, e.g. after the PC
  went down while it ran) is only passed when the game itself writes "Dua-dua simpanan sama"
  under the two cards and their lines look alike. Two different saves are yours to choose
  between: the bot leaves the notice alone and stops with a beep.
- Anything else that is open over the town - the friends list with a request, a shop, a
  reward - is not touched: the bot waits and stops with a beep (`unknown_timeout_s`, or
  `trip_timeout_s` when it was already on its way).
- With **wherever the boat is** the bot does not stay at the jetty's own fishing spot: it
  sails to `spot_xy` (Laut Dalam if that is not set).
- Like every trip this needs "Basket full: sell at the port..." ticked.
- **Start the program yourself** (double-click `AutoFisher.exe`). A program started by
  another one - a terminal, an assistant - is closed with it, game window included.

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
| Port panel                                     | Jual tab > **Jual semua**, Minyak tab > **Isi penuh**, Umpan tab > **Beli** on the chosen bait (as many packs as make `buy_bait_pcs`), then **Belayar** |
| Sea map again                                  | clicks the small map (top right)            |
| "Peta Laut Pusaka" big map                     | clicks the chosen fishing spot (see above)  |
| Sea map, stopped at the chosen fishing spot    | **Pancing di sini**                         |
| "Sedia memancing" panel (older: "Nak pancing macam mana?") | Dasar, the bait you chose (scrolling the bait list to find it), **Mula memancing** |
| "Minyak habis" dialog (tank ran dry, the game towed the boat) | **Tutup**, then to the port for fuel first |

A whole run takes about a minute. It also picks up half-way: press F8 on the sea map,
in the port or on the setup panel and it carries on from that screen.

Good to know:

- "Jual semua" sells **everything** in the basket, rare fish included.
- With many kinds of fish in the chest the port's list scrolls and "Jual semua" sits at its
  end. The bot wheels the list down until it sees the button (log: "port: down the list of
  fish, to 'Jual semua'"). If there is none at the end it says so: "port: no 'Jual semua' at
  the end of the list - nothing sold".
- "Isi penuh" costs a few Dinar each visit (14 Dinar for 90 L when it was tested).
  Without it the tank runs dry after a trip or two and the game tows the boat for a fee.
- The bait list on the setup panel scrolls. The bot wheels it to the top, then down a
  notch at a time until the bait you chose shows, clicks it (the game then redraws the
  list from the top) and scrolls to it once more to see that it is chosen.
- **Another bait while it fishes:** choose it under **Bait** and the bot changes over at the
  next quiet moment on the fishing screen (not in the middle of a fight): it clicks the
  tackle card bottom left, which opens the setup panel right there, picks the new bait and
  presses **Mula memancing** - no sailing. If none of it is on board it closes the panel
  and goes to the port to buy it, as under "Out of bait" below. Changing only the second
  choice, or choosing "leave as it is", does nothing until the panel next comes up.
- If the bait you chose is not on the list it takes your second choice (`bait_backup`;
  by default Kepala Ayam and Kembung Hidup stand in for each other).
- **Out of bait:** when the last bait is used the game opens the setup panel by itself. If
  neither bait is on its list the bot goes to the port for more: **Tutup** on the panel,
  the back arrow of the fishing screen, **Balik ke laut** on the session card (never the
  "Belanja ... kopi RM" pill on that card - it costs real money), then the port run as
  above: sell, fill up, buy `buy_bait_pcs` of the chosen bait, back to the spot. It stops
  with a beep instead when `buy_bait_pcs` is 0, when port runs are unticked, or when the
  panel is still empty right after a port visit (the shop had none, or no Dinar).
  The spot it returns to is the one chosen under **Fish at**.
  With no bait chosen in the control window the game fishes with whatever is in stock; when
  all of it is gone the bot buys a spare so the fishing goes on: Buah Ara (called "Buah
  Hutan" in the other worlds) there, Kepala Ayam (Pelampung: Udang Hidup) at home.
- The game window is kept at the size the bot reads (page 1620 x 911): resize or maximise
  it and the bot puts it back within a second or two.
- If that panel was closed without a bait (by you, say) the bare hook just hangs in the water.
  The bot notices only by the silence: after `wait_timeout_s` (5 minutes) without a bite it
  makes the same trip for bait, once. Silent again afterwards with no bite in between: it stops.
- On an event night the sea map's gold button belongs to the event ("Malam Raksasa") and
  "Pancing di sini" is a teal button under it; the bot reads the button by its text either way.
- Pressing F8 on the sea map away from any spot ("Laut lepas") starts with the trip to
  the fishing spot: big map, the chosen spot, "Pancing di sini", setup panel, fishing.
- The buttons are recognised by their text (`labels.npz`), so the wrong button is not
  pressed when the game shows something else - the bot waits, and stops with a beep
  after 90 s without progress (`trip_timeout_s`) or after four clicks that change nothing.
- **Stop after N fish** still applies: with N = 59 on a 59-fish basket the bot stops
  just before the basket is full. Use 0 for an endless loop.
- Checked on the live game: tow dialog, sail to the port, empty-basket panel, fill-up,
  sail back, setup panel, fishing again. Read from saved frames only (basket was not
  full during the test): the first two clicks, "Ke pelabuhan" and "Belayar ke ...", and
  the "Jual semua" button.

Untick "Basket full: sell at the port..." to get the old behaviour: stop with a beep and
leave the card to you.

**Basket full: let the new fish go and fish on** (`release_when_full`, off by default) answers
the card the other way: the bot clicks its **Lepaskan &lt;fish&gt;** button and casts again. No
port run is made for a full basket then, the chest stays as it is, and every later catch
the bot would have kept is let go the same way (logged as "fish let go ... - the basket is
full"), whatever it is worth - a giant too. A trip for bait still sells the chest on the way.
If the button's word cannot be read, the card is answered as without this option. Checked
on the saved card picture and in the test script, not yet on the live game. The card has a
second look, known from the game's script only: when the new fish is worth no more than
the cheapest one in the chest, "Lepaskan" is the lit (cream) button; the bot reads that
look too, but has never met it.

Everything the control window logs also goes to `autofish.log`, and when the bot stops by
itself it saves the game picture of that moment as `stop.png` (and keeps the last 20 of
those, named by date and time, in the folder `stops/`).

It stops by itself (with a beep):

- A catch card is already open when you press F8 (it did not see the fight, so
  it will not guess which button to press) - except a catch-and-release card, which has
  only the one answer.
- After its one click on "Simpan dalam peti" a screen it does not know stays up for
  5 s (`keep_timeout_s`).
- No bite for 5 minutes a second time (the first time it fetches bait, see above), or
  the screen is not recognised for 30 seconds (a popup or menu needs you).

## Settings

The control window has the everyday ones: **Fish at** (the spot, see "Fishing spots"),
**Stop bait at** (depth in metres, 0 = off),
**Seabed** (the second number on the game's depth gauge), **Stop after** N fish, the
port run (**Basket full: sell at the port...**, **fill the tank there**, and the **bait**
to pick when fishing starts again), and under **Fishing controls** a tick box for each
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
  cannot read that number; choosing a spot under **Fish at** sets it (and `target_depth_m`).
- `spot` - where to fish: a key from the table under "Fishing spots", or `""` for wherever
  the boat is.
- `spot_depths` - `{"<spot>": [seabed_m, target_depth_m]}`: the depths you typed for a spot,
  used in place of the table's when that spot is chosen again.
- `lower_to_bottom` - (used when `target_depth_m` is 0) `false` stops where the reel stops (digital stop or seabed);
  `true` presses a second time to go all the way down.
- `release_on_amber` - `true` lets go in the amber zone, `false` only in the red.
- `resume_tension` - how far the needle must fall before reeling again (0-1).
- `free_snag` - free a snagged line with Kendurkan + Sentap (`true`).
- `use_prompts` - answer TEKAN arrows and special-move cards (`true`).
- `use_hentak` - press E when the HENTAK! button shows (`true`).
- `pump_every_s` - seconds between W presses while reeling (`0.8`; `0` = never).
- `ease_with_s` - press S when the needle is in the red (`true`).
- `keep_min_dinar` - keep only fish the catch card prices at this many Dinar or more and let
  the others go (`100`; `0` = keep everything). The bot waits for the card's price line (up
  to 3 s) before it clicks. A fish let go is not counted as a catch.
- `release_small` - used when the price cannot be read, or with `keep_min_dinar: 0`: on the
  card of a small fish the game lights up "Lepaskan" - let it go (`true`), or keep it with
  the dark "Simpan dalam peti" button (`false`).
- `sea_time` - home sea only: the time of day to fish in (`subuh`, `pagi`, `tengahari`, `petang`,
  `maghrib`, `malam`; empty = as it comes). In the control window: **Home sea: time of day**. The bot
  reads the game's clock; when it has moved on to another time it goes to the sea map, clicks the
  clock above it and picks that time in the game's own **Tukar waktu** list, then fishes on.
  It checks before every **Pancing di sini** and every 20 s while fishing. Background mode only.
- `buy_bait_pcs` - at the port, after selling and filling the tank: buy this much of the
  chosen bait on the Umpan tab, in whole packs, one click on "Beli" each (`60` = ten packs
  of Kepala Ayam, four of Cacing Laut; `0` = none). Nothing is bought when `bait` is `""`.
- `max_catches` - stop after N fish (0 = no limit).
- `sell_when_full` - basket full: do the port run (`true`); `false` = stop and beep.
- `release_when_full` - basket full: let the new fish go and fish on instead (`false` by default).
- `duel_auto` - Duel Pancing: start every duel itself with "Cari lawan" / "Duel lagi" (`true`).
- `duel_off_bottom_m` - in a duel the bait stops this far above the bottom (1.0; 0 = down to
  the bottom). The duel's water is different every time, so the depth is read from the game's
  own gauge ("8.0 / 12 m"); background mode only.
- `duel_wait_s` - ... and stop when no duel has started for this long (600).
- `refuel` - fill the tank at the port during that run (`true`).
- `world_shop` - a spot in another world: sell and buy bait at Ah Seng's shop in town (`true`, needs
  `background`); `false` = at the home port.
- `bait` - bait to pick on the setup panel ("Bait" in the control window), or `""` to
  leave the game's choice alone:

  | `bait`        | In the game   | One pack at the port |
  |---------------|---------------|----------------------|
  | `kepala`      | Kepala Ayam   | 6  |
  | `kembung`     | Kembung Hidup | 6  |
  | `udang_hidup` | Udang Hidup   | 10 |
  | `udang_kecil` | Udang Kecil   | 20 |
  | `sotong`      | Sotong Potong | 10 |
  | `tamban`      | Tamban Hidup  | 8  |
  | `cacing`      | Cacing Laut   | 15 |
  | `ketam`       | Ketam Kecil   | 6  |
  | `kelapa`      | Isi Kelapa    | 10 |
  | `ara`         | Buah Ara      | 10 |

  Roti is not on the list: the bot has no picture of it on the setup panel yet. The lures
  ("Dah ada" in the shop) are not baits.
- `technique` - how to fish: `dasar` (the default), `jigging`, `tunda`, `pelampung`,
  `apollo` or `lontar`; **Technique** in the control window. See "Fishing techniques".
- `apollo_wait_s` - Apollo: seconds between the first fish on the hooks and reeling in (`8`).
  Longer brings more fish per haul (five at most), but one may come off again.
- `chase_birds` - Tunda: click "Kejar burung!" when the game offers it (`true`).
- `lontar_style` - Lontar: how the lure is reeled in: `auto` (fast, then twitching when a fish
  follows without biting), `laju`, `sentak` or `perlahan`; **Lontar: reel the lure** in the
  control window. The frog lure is always hopped.
- `bait_backup` - second choice when the first is not on the setup panel's list ("if there
  is none left" in the control window): one of the keys above, `""` for none, or `"auto"`
  (the default: Kembung Hidup for Kepala Ayam and the other way round, none for the rest).
  The bot never takes a bait you did not name. Only the first choice is bought at the port.
- `spot_xy` - used only with `spot: ""`: the point on the "Peta Laut Pusaka" map the bot
  sails back to after the port, as fractions of the game picture `[x, y]`; `null` = Laut
  Dalam `[0.4996, 0.2]`. Only in `config.json`: for a place that is not on the list, open
  that map, run `python autofish.py check`, and read its position off `check.png`
  (x / width, y / height).
- `stage` - `[left, top, width, height]` in screen pixels, only if `check.png`
  shows the auto-detected game box is off. (In background mode: pixels of the game
  window's own picture, title bar included.)
- `background` - play in the bot's own Chrome window without mouse, keyboard or focus
  (`false`). Changing it takes effect at the next Start.
- `hide_window` - background mode: keep that window off the screen (`false`).
- `keep_awake` - while the bot runs, Windows is not to call the PC idle (`true`; "Keep the PC
  awake while the bot runs" under Fishing controls). See "Leaving the PC alone with the bot".
- `mute_game` - background mode: start that Chrome muted (`true`; applies when it is opened).
- `debug_port` - background mode: that Chrome's DevTools port (`9333`).
- `chrome_path` - background mode: `chrome.exe` to use; `""` = find it.
- `game_url` - background mode: the address opened in that window.

## Files

- `vision.py` - pixel detectors (pure functions on a numpy frame)
- `glyphs.npz` - the eight card symbols, rendered from the game's SVG shapes
- `labels.npz` - the button, bait, spot and technique names the bot recognises; `mklabels.py`
  cuts them out of the `samples/trip_*.png`, `samples/spot_*.png` and `samples/tech_*.png` frames
- `bot.py` - the decision logic
- `winio.py` - window lookup, screen grab, key/mouse input (ctypes)
- `bgchrome.py` - background mode: the bot's own Chrome, window picture, DevTools input
- `autofish.py` - control window and main loop
