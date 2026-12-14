# Pintu Dunia - working notes

Notes for teaching the bot to fish in the other worlds ("Ekspedisi Pancing Dunia").
Written while exploring the game, so that the work can be picked up again after a break.
Coordinates are for the bot's own Chrome (background mode), stage 1620 x 911.

## What the user asked for (2026-12-05)

- Fish at Kenyir, Rajang, Semporna and Mekong as well as at home (Kuala Pusaka).
- Same goal as at home: fish -> buy bait -> fish again.
- Each world has its own spots, depths and baits; some need no fuel.
- User's description of how spots are reached:
  - Kenyir: button "Pilih destinasi"; "Kemudi bot" on the technique panel leads to it.
  - Rajang: button "Lubuk"; "Kemudi perahu" on the technique panel (scroll down a bit to see it).
  - Semporna: "Carta laut"; only "Unjam laut dalam" can be fished.
  - Mekong: button "Lubuk"; "Kemudi perahu" on the technique panel.

## Status

- [x] explore Kenyir
- [x] explore Rajang
- [x] explore Semporna (fishing screen still to see)
- [x] explore Mekong
- [x] where bait for the worlds is bought, where the catch is sold (home port)
- [x] vision: `find_world` (WORLDS / BOAT / SBOAT / CHART), world buttons on SETUP / SEA / LEAVE / START,
      local bait names, labels in mklabels.py (samples `samples/w_*.png`), price digits 0 1 2 3 4 5 8 9
- [x] bot.py: `WORLDS`, `WORLD_SPOTS`, `PLACES`, `Bot._world`, world routing in `_trip` / `_setup`;
      `act.throttle()` (W held) in autofish.py; world spots in the control window's dropdown
- [x] LIVE (harness, 2026-12-05 evening): Rajang Kuala (also the full loop: leave -> town -> jetty -> port:
      sell, fuel, 4 packs Cacing -> Pintu Dunia -> back, 65 s), Mekong Bibir Lubuk, Semporna Unjam,
      Kenyir Tunggul mati (steered there in 6 s). One catch each.
- [x] Semporna session card after a catch ("Ke Ah Seng | Kembali ke bot | Sambung pancing"): LEAVE with
      `toboat` (sample `w_semporna_leave`); without a catch the back arrow goes straight to the boat view
- [x] a one-frame false FIGHT while a world loads ended the trip -> a bite ends a trip after 3 frames
- [x] Kedai Ah Seng: state SHOP (`w_ahseng_*`, `vision.find_shop`); the errands of a world trip are run
      there (`Bot._shop`, `Bot._search`, `Config.world_shop`) - see "Kedai Pancing Ah Seng" below.
      LIVE 2026-12-05 night: Rajang via "Ke Ah Seng" (2 fish sold, 2 packs Cacing, back fishing in 44 s),
      Kenyir and Mekong over the town's search panel (36 s / 55 s, Kepala Ayam found 4 notches down)
- [x] offline: `shop_script` (FakeWorld's shop: 7 cases) and "shop pictures" (11 checks) in selftest.py
- [x] Kenyir: all five spots steered to live (5-12 s from the houseboat); depths: Rumah bot 8, Tunggul
      mati 8, Teluk sunyi 6, Lubuk dalam 15, Tanjung batu 9 m
- [x] Pelampung on the expedition skin (Kenyir, rivers): `find_tech` reads the card's title
      (`tech2_*`, mask "bright": the card dims during a bite), `find_hint` reads the pill at the bottom
      ("cast" / "side"); played live in Kenyir (prawns: "Pelampung bergerak ke tepi..." -> strike 1 s later)
- [x] offline tests: `world_cases` (54 pictures) and `world_script` (FakeWorld) in selftest.py; README
- [ ] Lontar on the expedition skin: aim ring never green with LONTAR_PULLS, then "no aim ring" (no reel
      button there; hint pill "Tarik ke bawah, lepas untuk lontar. Bidik ke tunggul atau tebing.").
      `WORLD_NO_PLAY` makes the bot stop at the setup panel. Sample `w_kenyir_lontar_idle`.
- [ ] Pelampung: a FISH bite on that skin not seen yet (game text "Pelampung tenggelam! SENTAP!";
      probably the same shrinking ring as at home -> `find_ring`). After a missed prawn the hint
      stays up, so the next prawn is not noticed until something else changes the pill.
- [x] giant's catch card (Mekong Bibir Lubuk, "Pari Gergasi" 179 kg, 1,435 Dinar; the bot had stopped
      with "screen not recognised"): fish held up in the boat, card on the right, dark "Simpan dalam
      peti" bottom right (1483,863), cream "Panggil pasukan gergasi" bottom left (calls other players -
      never click), "Simpan gambar", no "Lepaskan" and so no price rule. `vision.find_keep_giant`
      (label `simpan_g`), sample `w_mekong_giant`; one click and the fishing screen is back in 1 s.
- [x] a giant that must go back (Mekong, "Patin Gergasi Mekong", "Tangkap & lepas"): the card has NO keep
      button, only the cream "Panggil pasukan gergasi" (183,863) - which, says the game's script
      (`d(H)`: `H.zon==="mekong"&&Qu.has(H.sp.id)`), is its "Lepaskan" for a Mekong giant, not a call to
      other players. It opens the dialog "Panggilan Gergasi" (title sand-coloured at (552..715, ~342),
      X at (1057, same y); the dialog grows, so the gold button moves: y 560..600, x 810):
        Panggil   "Telefon pasukan"         one click (then dimmed: "Berdering... pasukan dalam perjalanan")
        Basahkan  "Siram air"               click again and again ~5 s (bar drains: "Kulitnya mula kering")
        Timbang   "Timbang"                 one click (three scales count up, dimmed meanwhile)
        Tag       "Tahan untuk pasang tag"  HOLD the mouse button ~1.5 s until the ring is full
        Lepas     "Selesai"                 one click: "Upah harga pasaran 1,053 Dinar, Mata Pemulihara +8,
                                            Buku Gergasi Tag MK-..." -> fishing screen
      `vision.find_giant_call` (card -> KEEP with must_release), `vision.find_giant` (state GIANT: step,
      go), `Bot._giant`; samples `w_mekong_giant_lepas`, `w_mekong_panggil1..5` (1b, 3b dimmed; 4b held:
      the held button is not read, the bot keeps holding while step is tag or None). Played through BY
      HAND live (2026-12-05 21:2x); the bot's own run of it is only tested offline (`giant_script`).
      USER'S DECISION (2026-12-05): a giant that may be kept is KEPT ("Simpan dalam peti"), not handed
      to the team. Do not change this without asking.
      On a giant that may be kept (Pari Gergasi) the same button is there too: the bot keeps the fish;
      the team would pay about the market price as a wage instead, plus points, and no chest slot.
- [x] full-chest card in a world, LIVE in the Mekong (2026-12-06, the user's own night run, chest 192):
      the card's last button (the bot logs it as "Ke pelabuhan / Ke kedai Ah Seng") leads STRAIGHT to
      Ah Seng's counter on the "Jual ikan" tab, 3 s later the bot pressed "Jual semua ikan": 192 fish
      for 40,579 Dinar. Then it got stuck on the receipt: with 192 lines the receipt has a scroll bar
      and the words of "✓ Selesai" sit a fraction of a pixel off (label 0.79, needed 0.80). FIXED:
      the shop's buttons are now also tried the soft way (`vision._shop_word`: plain >= 0.8 or soft
      >= 0.93; the right words score 0.95+, other buttons' words 0.87 at most), sample
      `w_ahseng_resit192.png`. With the fix the bot closed that very receipt and was fishing at Bibir
      Lubuk again 38 s later. Not seen: the same card in Kenyir, Rajang, Semporna.
- [ ] UNEXPLAINED, same night (00:36): after the full-chest card's button nothing was logged for 65 s,
      then the bot pressed "open the sea map" four times and stopped ("the game does not react"). No
      picture of it was kept (stop.png was overwritten by the next stop). The retry two minutes later
      went as above. Since then: the shop also counts as recognised by its "Bakul" pill alone, and every
      stop's picture is kept in `stops/` (the last 20) - look there if it happens again.
- [x] Semporna, LIVE: card "Ke Ah Seng | Kembali ke bot" -> 1 fish sold, 1 pack Sotong Potong, back at
      the unjam fishing in 82 s (42 of them the sail from the boat's start to the unjam)
- [x] real out-of-bait in a world, SEEN (Mekong, 2026-12-06 06:57, the user's night run): right after the
      catch card the game puts the setup panel up over the fishing screen - "UMPAN: Tiada umpan sesuai.
      Beli di kedai marin atau jeti.", "Tutup" at the footer's left end (NOT "Balik ke darat"), and the
      start button DIMMED (about RGB 121,125,93 instead of cream). The bot did not know the panel and
      stopped ("the catch was not stored and the screen is not one the bot knows"). FIXED: `find_scene`
      takes a dimmed start button for the panel when its footer and tiles are there (ui["dim"]); `_setup`
      then goes straight to `_bait_run` ("no bait left for Pancing Dasar") -> Tutup -> back arrow ->
      session card -> "Ke Ah Seng". Sample `w_mekong_nobait.png`; offline in `shop_script`. NOT yet
      watched live from the Tutup click on (what the fishing screen and the card look like then).
- [ ] typing needs the bot's own Chrome (CDP `Input.insertText`); with the game in the player's browser
      (`background` off) the bot goes to the home port as before
- [ ] Pelampung / other techniques in the rivers and Semporna: not run live (Dasar is, in all four)

### How to test (scratchpad harness, may be gone - rewrite from this)
`liverun_bg.py <outdir> <seconds> <catches> [port] spot=KEY tech=KEY bait=KEY [until=ATSPOT]`:
`autofish.load_config()`, `autofish.make_io(cfg)`, `KeyActions(io)`, loop `io.locate` / `io.grab` /
`vision.analyze(frame, hint, travel=bot.trip is not None, baits=bait_order(cfg))` / `bot.tick(r, now)`,
logging state changes; `port` forces the first trip to `goal="port", sold=False, bait=False`
(`fuel=True` when `bot._shop_run()`); `pcs=N` sets `buy_bait_pcs` (cheap tests), `noshop` = `world_shop` off.
Close or pause `AutoFisher.exe` first - both would send input to the same Chrome.
## Game version

- v0.6.381 since 2026-12-05 about 17:00 ("Versi baharu sedia" card in the town: "Muat semula" / "Nanti").
- Its news card is NOT recognised by vision.find_start (reads UNKNOWN): two teal buttons now sit above
  "Jom main" (gold, about 778,656). Sample to add: scratchpad world/k10b.png.
- News text: "Kedai: Beli kini minta pengesahan dulu" - buying in the shop now asks for confirmation.
  Check the port's Umpan tab: the bot buys bait with one click per pack.

## Getting into a world

1. Sea map with the boat at Jeti Tok Wan: teal pill "Pintu Dunia" top left, about (92,217).
   (Not yet checked whether the pill shows anywhere else on the sea map.)
2. Panel "Ekspedisi Pancing Dunia": circles in a row - Kuala Pusaka (Rumah) 307,310; Kenyir 436,320;
   Rajang 564,310; Semporna 692,320; Mekong 821,310; second row Amazon 821,632 (open), Pinang,
   Tioman, Lofoten, Hokkaido (locked). Right side: picture, name, "Waktu bertolak" dropdown,
   gold "Pergi memancing" (1007,763), "Trip geng", "Apa menanti?". X at (1366,118).
   The panel opens with a world already chosen (Kenyir both times seen - last visited?).
3. "Pergi memancing" -> a few seconds -> the world's setup panel.

## Leaving a world

- "‹ Peta" (top left, 66,45) on the world screens -> the TOWN at Jeti Tok Wan (not a map).
- "Balik ke darat" on the setup panel -> the town at Jeti Tok Wan as well.
- From the town the bot's START steps lead to the sea map: Pergi -> Memancing -> Turun laut naik bot.
- The chest is shared with home ("Peti 3/192" in Kenyir = 3/192 on the sea map).

## Kenyir (Tasik Kenyir)

- Arrives at "Rumah bot", setup panel header "Sedia memancing · dalam 8 m / Tasik Kenyir".
- Setup panel is the same layout as at home (vision reads SETUP), but:
  - tiles: Dasar (473,353), Lontar (635,360), Pelampung (810,361) only;
  - teal "Kemudi bot" top right of the panel (1141,301);
  - bottom: "Balik ke darat" (489,637), "Santuari Kelah" (653,637), gold "Mula memancing" (1086,637).
- Baits: Dasar - Udang Sungai, Cacing Tanah, Hati Ayam, Buah Ara Hutan, Isi Kelapa;
  Pelampung - Udang Sungai, Cacing Tanah, Roti, Isi Kelapa; Lontar - the four lures (kekal).
- "Kemudi bot" -> boat view: header "Tasik Kenyir / Malam · Air tenang | Peti 3/192" top left,
  bottom right "Pilih destinasi" (1540,830) and "Labuh di sini" (1540,878),
  bottom left a guide card (two lines) and a joystick.
  - vision reads this screen as KEEP (wrong) - the cream "Labuh di sini" button. Must be fixed.
- "Pilih destinasi" opens a list above it (x 1478): Rumah bot 549, Tunggul mati 594, Teluk sunyi 639,
  Lubuk dalam 684, Tanjung batu 729, Jeti Santuari Kelah 774 (distance in m on the right).
- Choosing one does NOT move the boat. The guide card then reads e.g.
  "Tunggul mati" (line 1: the area the boat is in) / "Belok kiri · 28 m ke Tunggul mati"
  (line 2: Belok kiri / Belok kanan / Terus, distance, target).
- Driving: W = forward, A / D = turn (only while moving). W+A for 2 s swung the guide from
  "Belok kiri" to "Belok kanan" - turn in short bursts.
- Arriving: line 2 becomes "Lepaskan pendikit" (let go of W - holding on overshoots), then
  "Boleh labuh di sini"; "Labuh di sini" is GOLD only at a spot (teal = cannot anchor, click does nothing).
- "Labuh di sini" -> setup panel titled with the spot ("Sedia memancing · dalam 8 m / Tunggul mati").
- Probe autopilot that worked (scratchpad drive.py): hold W; while line 2 says Belok kiri / kanan hold
  A / D (0.3 s on, 0.02 s off); stop at "Lepaskan pendikit". Rumah bot -> Tunggul mati took 3.8 s.
  Word widths in line 2 (x from 24): word 1 > 40 px = "Lepaskan"; word 2 < 7 px (the dot) = Terus,
  < 30 = kiri, else kanan. The bot should use labels instead.
- A alone (boat still) does not turn. S = reverse.
- The sunken trees are obstacles: after overshooting Teluk sunyi the boat got wedged (distance stuck
  at 42 m / 49 m whatever was tried). Way out that works: "‹ Peta" -> town -> Ekspedisi -> back at
  Rumah bot. PLAN: always drive from Rumah bot; guide text unchanged for some seconds = stuck = re-enter.
- Line 1 of the guide card is an area name (not reliable for knowing where the boat is).
- Menu icon (1449,45) opens "Rehat sekejap" (pause menu, no map); "Sambung main" (970,738) closes it.
- Fishing at Tunggul mati with the existing bot code works unchanged (Pancing Dasar, Cacing Tanah,
  seabed 8, bait at 5 m): LINE / SENTAP / FIGHT / KEEP all read. 6 fights in 150 s.
  - fishing screen: "‹ Peta" top left instead of the back arrow; header "Tunggul mati · 8 m | Peti 4/192".
  - "‹ Peta" on the fishing screen opens the session card: "Senarai | Balik ke darat (916,602) |
    Sambung pancing" - vision reads UNKNOWN (it looks for "Balik ke laut"). Sample: world/leave_kenyir.png.
  - catch card: same as home. Fish here are cheap (5 - 31 Dinar). Releasing pays ("Lepaskan (+1 mata)",
    once "+102 Dinar": the balance went 159,645 -> 159,747).
  - BUG seen: the price on the card is misread here: "5 Dinar" -> 8, "31 Dinar" -> 81 (3 and 5 read as 8).
    The coin icon is a different one (blue). Check vision's price reading (samples: world/k25.png,
    world/run1/card010.png).
- Depth: Rumah bot 8 m, Tunggul mati 8 m. Others not seen yet.

## Town shortcut

- Town -> "Pergi" (1564,854) -> menu "Pergi ke mana?" has "Ekspedisi / Pancing dunia" at (1033,318)
  (next to Memancing 1044,235) -> opens the same "Ekspedisi Pancing Dunia" panel. No sea map needed.

## Rajang (Sungai Rajang)

- "Pergi memancing" lands in the BOAT VIEW (not the setup panel): header "Jeti Rumah Panjang /
  Malam · Arus perlahan | Peti 4/192", guide card "Kemudi manual / 0 m dari jeti · 4.0 m dalam",
  bottom right: camera (1496,828), "Lubuk" (1564,828), gold "Labuh di sini" (1540,878).
- "Lubuk" opens "SUNGAI RAJANG / Pilih lubuk" (x 1332): Jeti Rumah Panjang 4 m (y 676),
  Kuala Anak Sungai 9 m (y 729), Teduhan Buah 6 m (y 772). The number is the DEPTH.
- Clicking a row sails there BY ITSELF: guide "Ke Kuala Anak Sungai / 42 m lagi · 4.3 m dalam" ...
  "Kuala Anak Sungai / Tiba di lubuk · 9.0 m dalam" (about 8 s). The header top left then names the lubuk.
- "Labuh di sini" (gold all the time here) -> setup panel "Sedia memancing · dalam 9 m / Sungai Rajang"
  (title is the world, not the lubuk). Tiles Dasar (473,341) Lontar (635,348) Pelampung (810,349) -
  about 12 px higher than at Kenyir; vision reads them.
- Baits: Dasar - Udang Sungai, Cacing Tanah, Buah Hutan; Pelampung - Udang Sungai, Cacing Tanah, Roti;
  Lontar - the four lures.
- "Kemudi perahu": on a cream card in the RIGHT column of the setup panel, below the fish list -
  wheel the right column (1000,520) down; then at about (976,501) for Kuala Anak Sungai; at Teduhan
  Buah the card shows it to the right of its title. Position is not fixed - find it by its label.
- "Balik ke darat" (489,637 at Kenyir; same button here) -> town.
## Semporna (Laut Semporna) - a diving world; the user says only "Unjam laut dalam" can be fished

- The panel's gold button reads "Naik bot" here (same place, 1007,763); no "Waktu bertolak" box.
- Lands in a boat view of its own style: "SEMPORNA · SABAH / Jeti Semporna / Bot berhenti", round back
  arrow top left (44,40), joystick (146,786), bottom right "Log selam" (1354,818), "Carta laut"
  (1482,818), camera (1570,818), "Terjun selam" (1514,868).
- "Carta laut": panel with a chart and stops 1-6 (dive sites), "J Jeti Semporna" (953,599) and
  "P Unjam laut dalam" (1183,599); bottom strip names the chosen stop, "JARAK 3.1 km" and the button
  "Bawa bot ke sini" (1200,665); X at (1272,242).
- "Bawa bot ke sini" -> the boat sails BY ITSELF ("Ke Unjam laut dalam / Gerakkan kemudi untuk ambil
  alih"); guide line "Unjam laut dalam · 3.1 km" above the joystick; pill "Lajukan" (120,650) ->
  "Laju ×4" (teal). With ×4 the 3.1 km took about 45 s (without: minutes).
- Arrived: title "Unjam laut dalam / Bot berhenti" and a GOLD "Memancing" button (1370,869) left of
  "Terjun selam" (which is then dark).
- "Memancing" -> setup panel "Sedia memancing · dalam 18 m / Laut Semporna": tiles Dasar (473,348),
  Lontar (635,348), Jigging (796,349), Pelampung (970,349), Apollo (1114,342) - no Tunda.
  Bottom left "Kembali ke bot" (493,636) -> boat view. Back arrow top left of the panel screen (43,41).
- Baits: the HOME names - Dasar: Udang Kecil, Sotong Potong, Kembung Hidup, Tamban Hidup;
  Pelampung: Udang Kecil, Tamban Hidup.
- Back arrow (44,40) in the boat view -> straight to the "Ekspedisi Pancing Dunia" panel.
- Not seen yet: its fishing screen and session card.

## Mekong (Sungai Mekong)

- Same as Rajang. Lands in the boat view: "Tebing Pulau Koh Preah / Petang · Arus perlahan", guide
  "Kemudi manual / 0 m dari pangkalan · 6.0 m dalam", "Lubuk" (1564,828), "Labuh di sini" (1540,878).
  ("Waktu bertolak" on the world panel defaults to "Petang keemasan" here.)
- "Pilih lubuk" (x 1330): Tebing Pulau Koh Preah 6 m (y 638), Bibir Lubuk 28 m (684),
  Hujung Beting 4 m (729), Tepi Lubuk Kampi 14 m (774). Rows are 45 px apart, the LAST row sits at
  about y 773 in both rivers (Rajang's three rows: 676 / 729 / 772).
- Sails by itself: "Ke Bibir Lubuk / 67 m lagi · 6.5 m dalam" ... "1 m lagi · 27.9 m dalam"; ~12 s.
- Setup panel "Sedia memancing · dalam 28 m / Sungai Mekong": tiles Dasar, Lontar, Pelampung.
- Baits: Dasar - Udang Sungai, Ikan Riel Hidup, Cacing Tanah, Kepala Ayam, Buah Hutan, Doh Roti;
  Pelampung - Udang Sungai, Cacing Tanah, Doh Roti, Buah Hutan.

## Bait: the worlds use the HOME baits under local names

From the game's own script (pancing-data-*.js), bait id -> name per world:

    rajang:  cacing "Cacing Tanah", udang "Udang Sungai", buah "Buah Hutan"
    mekong:  cacing "Cacing Tanah", udang "Udang Sungai", buah "Buah Hutan",
             tamban "Ikan Riel Hidup", roti "Doh Roti", ayam "Kepala Ayam"
    kenyir:  cacing "Cacing Tanah", udang "Udang Sungai", ayam "Hati Ayam", buah "Buah Ara Hutan"
    amazon:  cacing, udang, buah as above; tamban "Ikan Umpan Hidup", kembung "Potongan Ikan"
    (anything not listed keeps its home name: Roti, Isi Kelapa, ...; Semporna uses home names)

In the bot's keys: udang = udang_hidup (Udang Hidup), cacing = cacing (Cacing Laut), ayam = kepala
(Kepala Ayam), buah = ara (Buah Ara), tamban = tamban, kembung = kembung, kelapa = kelapa;
"roti" (Roti, pack of 20, 3 Dinar) is NOT in BAIT_INFO yet.
Counts on a world's setup panel = the home stock plus a little extra (the "Kit Ekspedisi").
So bait for the worlds is bought at the HOME port's Umpan tab, as the home bait behind the name.

- Home port, Umpan tab (v0.6.381): Udang Hidup, Udang Kecil, Sotong Potong / Kembung Hidup, Tamban
  Hidup, Cacing Laut / Roti, Isi Kelapa, Buah Ara / Ketam Kecil, Kepala Ayam, then lures.
- "Beli" at the port still buys with ONE click (checked: Kepala Ayam, 6 Dinar) - the confirmation the
  news card talks about is another shop. After a purchase the shop list jumps back to the top.

## Game update of 2026-12-12 (cruise ship "Mutiara Nusantara", Laut Tioman)

The user fished at Laut Tioman (from the cruise ship) with the spot set to Mekong: Bibir Lubuk; the
bot pressed the back arrow and was stuck. Four things had changed, all fixed and seen live 10:02-10:10:
- Tioman's session card: "Senarai | Kembali ke kapal (906,605) | Sambung pancing" -> LEAVE with
  `toboat` + `ship` (label "kembali_k"; sample w_tioman_leave).
- "Kembali ke kapal" leads to the ship's deck (title "Mutiara Nusantara / di Pulau Tioman", pills
  "Memancing", "Luar kapal", "Laluan", "Hon" bottom right). The "< Jeti" pill top left (70,45) goes back
  to Jeti Tok Wan's dialog -> START step "ship" (label "jeti_pill"; sample start_ship).
  The bot does not fish from the ship and does not know Tioman as a spot.
- Jeti Tok Wan's dialog has more buttons ("Kapal persiaran", "Bot Pelancong", ...) and they are drawn
  about 5 % bigger: "Turun laut naik bot" is matched at sizes 1.0 / 1.05 / 1.06 (sample start_jeti3).
- The town's round "Pergi" button moved 80 px left (1484,854; the map's + / - are right of it now).
- Mekong's "Pilih lubuk" list is drawn a touch differently: the old name cuts scored 0.72-0.82, so only
  "Hujung Beting" was read and the bot looped "this is not Sungai Mekong - back to the town". New cuts
  "ms_*2" (sample w_mekong_list2), threshold 0.7. [ ] Rajang's and Kenyir's lists not looked at since.

## Full cycle at Mekong: Bibir Lubuk (user asked 2026-12-12: watch a whole loop, fix every stop)

- Stop 11:17 "the catch was not stored and the screen is not one the bot knows": the full-chest card was
  up, but the game window had been resized (page 1680x945 instead of 1620x911; the same on 12-10 22:11),
  so no label was read. bgchrome now puts the page back to 1620x911 whenever its size changes
  (`size_tries`: twice per odd size), not only once per run.
- Seen live 11:21:28-11:22:11: "Ke pelabuhan / Ke kedai Ah Seng" -> "Jual semua ikan" -> "Selesai" ->
  town -> Ekspedisi -> Mekong -> Lubuk -> Bibir Lubuk -> "Mula memancing" (43 s).
- User: "if bait finish find way to continue ... buying baits". With no bait chosen in the control
  window (bait "", the game picks) nothing was bought and the bot stopped at the dimmed start button.
  Now `spare_bait(cfg)` is bought then: Buah Ara ("Buah Hutan") in the worlds, Kepala Ayam / Udang
  Hidup at home (`t["buykey"]`, `Bot._bk()`). Self-test only - [ ] not seen live (142 Buah Hutan left).
  [ ] Rajang's Pelampung list has no Buah Hutan - the spare would not help there.
  Changing the technique when buying fails is NOT done.
- Stop 12:40 "no bite for 300s" at 76/192: after "catch #72 stored" both presses of the lowering ended
  with the line at 0.5 m of 28 ("line is down at about 1 m"; the same at 11:24:42) - the game had not
  taken the key. `_lower` now presses again (up to 8 passes) while the line is above 1.5 m, and `_bide`
  lowers the line once more before it gives up on a silent line (Pancing Dasar). Seen live 12:46:02
  ("the line did not go down - pressing again" -> 17 m, bite 7 s later).
- FULL CYCLE seen live, no stop: started 12:43 at 76/192 -> 14:51:03 "catch #114 - and the basket is
  full" -> Ah Seng, "Jual semua ikan" -> 14:51:43 "fishing again" at Bibir Lubuk (40 s), fishing on after.
- Also seen 11:36:49: a giant was handed to the tagging team ("Panggilan Gergasi") - no stop.

## Fuel, selling, full chest

- The worlds have no fuel (the word "minyak" appears only in the home sea-map script).
  Fuel is only needed for the sail from Jeti Tok Wan to the port and back.
- "Pintu Dunia" pill (92,217) is on the sea map at the PORT too (and at the jetty). So after the
  port: sea map -> Pintu Dunia -> world. Also a "Balik jeti" button there (about 1535,762), not needed.
- Full chest (192 slots now; could not be tried): the game's script shows the same card as at home
  ("Ganti" per fish / "Lepaskan <fish>" / one more button). That last button reads "Ke pelabuhan"
  in Kenyir and Mekong but "Ke kedai Ah Seng" in Rajang and Semporna.
- Full-chest card, from the script (2026-12-06): the game lights up ONE answer. New fish worth more
  than the cheapest in the chest -> that fish's "Ganti" is cream, "Lepaskan <fish>" dark (the only
  look seen so far, samples/trip_full.png). Otherwise "Lepaskan" is the cream button and every
  "Ganti" dark - never seen; the bot now reads it (word required). The last button ("Ke pelabuhan")
  itself swaps the new fish in when it is worth more, else lets it go, then leaves.
- New option 2026-12-06 (user asked): "Basket full: let the new fish go and fish on"
  (`release_when_full`, default off) clicks "Lepaskan <fish>" on that card; no trip for a full chest.
  [ ] not yet seen live (the chest holds 192, it was at 49).
- Fixed 2026-12-06: a full chest (192 fish, 25 kinds) was not sold at the port - the bot said
  "port: basket is empty" and sailed back with 192/192. The Jual list scrolls when it is long and
  the gold "Jual semua · <total>" is at its END (about 9 wheel notches down), out of sight.
  Now: white scroll-bar track at the panel's right edge (x about 1179-1187) -> `ui["list"]` ->
  `_port` wheels 6 notches at a time (12 tries at most) until the button is read.
  [x] seen live 23:45: two scrolls, "Jual semua", then the list was empty.
- Fixed 2026-12-06: Lontar stopped with "no bite for 300s" exactly 5 minutes after every start
  (08:17 and 09:09) although fish kept coming - the no-bite clock was only restarted by lowering
  the line, which Lontar does not do. A finished fight restarts it now.
- "Kedai Ah Seng" = the tackle shop in the home town ("kedai pancing"): sells the catch and all eleven
  baits without a boat ride. Since 2026-12-05 the bot runs a world trip's errands there (next section).

## Kedai Pancing Ah Seng (explored 2026-12-05; 1620x911 px)

How to get in
- Session card of a world's fishing screen (back arrow): "Ke Ah Seng" - only in Rajang, Mekong, Semporna
  and only with fish in the chest (Kenyir never). Rajang: "Senarai | Ke Ah Seng (790,604) | Balik ke
  darat (918,603) | Sambung pancing"; Semporna: "Ke Ah Seng (779,604) | Kembali ke bot (914,604) | ...".
  The words start wherever the button before them ends -> label `ahseng_s` is matched soft. It opens
  the counter on the "Jual ikan" tab. The town shows for about a second while the shop loads.
- With an empty chest the back arrow has no card at all: straight to the town (rivers, Kenyir).
- From the town: "Pergi" (1564,854) -> tile "Cari / Tempat, orang" (1236,510) -> search panel: field
  (770,42), "Tutup" (1067,42). Type "Ah Seng" (CDP `Input.insertText` after a click on the field; the
  field is empty each time the panel opens) -> rows: "Ah Seng ... Orang" (y 97) and **"Kedai Pancing
  Ah Seng - Umpan · joran · jual ikan ... Tempat" (name at 568..718, y 148)** -> click -> the shop's
  walk view at the door after ~1.5 s. No menu tile leads there. The cards under "Papan iklan dan
  peniaga" at the panel's bottom are other people's adverts: never click.

Inside (header top left "AH SENG / KEDAI PANCING", back arrow (35,31): one step back, town in the end)
- Top right: wallet and the pill "Bakul N" (1544,30); the disc is grey at 0, gold otherwise and counts
  PACKS. The pill opens the counter on the "Bakul" tab from any view.
- Walk view: bottom right "Senarai pantas", **"Bengkel joran"**, gold "Lihat rak" (at the door) or "Ke
  kaunter" (near the counter) - their places shift with the view, so the bot never clicks down there.
  "Bengkel joran" = rod workshop with a gold "Buat gred Kemas · 160" (an upgrade for Dinar): view
  "workshop" (its tabs "Benang", "Corak" top right), back arrow (33,37) goes straight to the town.
- Counter "Kaunter Ah Seng": tabs "Bakul (N)" (1267,156) / "Jual ikan" (1489,156), the chosen one green.
  Jual ikan: "Peti ikan masih kosong." + wide gold "Lihat rak" (1380,868); or a list (name, kg, Dinar),
  "Jumlah", dark "Lihat rak" (1245,869), gold "Jual semua ikan" (1467,870) -> sells at once -> receipt.
  Bakul: "Bakul masih kosong." + "Lihat rak"; or one line per bait "<name> / N pek · M unit / price"
  with - (1524,247) and + (1569,247), "Jumlah", "Baki selepas bayar", dark "Lihat rak", gold "Bayar di
  kaunter" (1473,868) -> pays at once -> receipt.
- Receipt "Resit Ah Seng" ("N ekor dijual dengan harga X Dinar" / "Pembelian selesai.") with gold
  "✓ Selesai" (1401,870) -> the walk view near the counter. A long receipt (192 fish) scrolls; its
  button stays where it is, but its words are drawn half a pixel off (see `_shop_word`).
- Shelves ("Lihat rak"): tabs "Umpan" (1201,95, first and default) / Joran / Kekili / Tali / Akuarium...
  Bait cards, name at x 1312, pitch 102 px, seven show, one wheel notch = about one card:
  Udang Hidup 12 Dinar/10, Udang Kecil 6/20, Sotong Potong 10/10, Kembung Hidup 14/6, Tamban Hidup
  10/8, Cacing Laut 8/15, Roti 3/20, Isi Kelapa 5/10, Buah Ara 8/10, Ketam Kecil 9/6, Kepala Ayam 6/6
  (the same packs as at the port); below them lures.
- A card opens the bait's page ("BEKAL JETI / <name> / price / N unit sepek / ... / Ada N unit") with
  gold "Tambah ke bakul" (1380,868): one pack per click; the last line becomes "Ada N unit · k pek
  dalam bakul". Back arrow -> the shelves.

What the bot does (`Bot._shop`): pill -> "Jual ikan" -> "Jual semua ikan" (or the list says empty) ->
"Selesai" -> pill -> "Lihat rak" -> wheel to the bait's card -> its page -> "Tambah ke bakul" once per
pack (a pack counts when the page's text changes) -> pill -> "Bayar di kaunter" -> "Selesai" -> back
arrow -> town -> "Pergi" -> "Ekspedisi" -> the spot. Safety: it clicks only buttons it has read the
words of (`find_shop` names nothing else), refuses a basket that is not empty before it starts, pays
only for a basket with exactly one line, leaves the workshop by its arrow. A search that finds nothing
(6 s) or a menu without "Cari" sends that trip to the home port instead (`t["noshop"]`).
Labels: `ahseng_s`, `cari_m`, `tutup_c`, `kedai_ahseng`, `bakul_pill`, `kaunter`, `lihat_rak`(`_w`),
`bayar`, `jual_semua`, `peti_kosong`, `bakul_kosong`, `resit`, `selesai`, `umpan_tab`, `bekal`,
`tambah`, `benang`, `corak`, and the cards `<bait>4`. Samples `w_ahseng_*`, `start_cari`, `w_rajang_leave`.

## PLAN (design decided 2026-12-05)

One loop for every world, reusing the home port run:

    fish in the world
      -> out of bait (or chest full): leave to the town
         (Kenyir/Rajang/Mekong: "Balik ke darat" on the setup panel or the session card;
          Semporna: "Kembali ke bot", then the back arrow)
      -> town: Pergi -> Memancing -> Turun laut -> sea map -> big map -> port
      -> port: Jual semua, Isi penuh, buy the bait (home name)        [existing code]
      -> sea map at the port: "Pintu Dunia" -> world circle -> "Pergi memancing" / "Naik bot"
      -> get to the spot:
           Kenyir   setup panel at Rumah bot -> "Kemudi bot" -> "Pilih destinasi" -> row ->
                    autopilot (W + A/D by the guide card) -> "Labuh di sini" when gold
           Rajang   boat view -> "Lubuk" -> row -> wait for "Tiba di lubuk" -> "Labuh di sini"
           Mekong   same as Rajang
           Semporna boat view -> "Carta laut" -> "Unjam laut dalam" -> "Bawa bot ke sini" ->
                    "Lajukan" -> wait for the gold "Memancing" -> click it
      -> setup panel: technique, bait (local name), "Mula memancing"

- Starting the bot with a world spot chosen and the place not known: go via the town (Ekspedisi on
  the "Pergi ke mana?" menu) so the boat starts from the world's landing point. No port visit then.
- Kenyir autopilot gets stuck in the trees -> leave to the town and come in again.
- New vision pieces: world panel (WORLDS), boat views (BOAT: buttons, guide card, gold/teal anchor),
  destination lists, Semporna chart, "Balik ke darat" session card, "Ekspedisi" tile on the town
  menu, "Pintu Dunia" pill on the sea map, local bait names on the setup panel, the v0.6.381 news card.
- New tables in bot.py: WORLDS (key -> name, circle on the panel, how to travel, spots with depths),
  bait names per world, techniques per world.

## Sample pictures (scratchpad .../scratchpad/world/, copy the useful ones into samples/)

    w00 sea map at the jetty (Pintu Dunia)    p03 sea map at the port (Pintu Dunia)
    w01 world panel, Kenyir chosen            r00b Rajang chosen   s00b Semporna ("Naik bot")   m00a Mekong
    t01 town menu with Ekspedisi              k10b news card v0.6.381
    k01 Kenyir setup at Rumah bot             k23 setup at Tunggul mati      k02a/k02 bait lists
    k03 Kenyir boat view (gold anchor, Terus) k04 destination list           k06 teal anchor, Belok kiri
    k07c Belok kanan                          d8 arrived ("Boleh labuh di sini", gold)
    d1_strip / d8_strip guide-card crops incl. "Lepaskan pendikit" (rows 770-822, x 0-420 of a frame)
    k24 Kenyir fishing screen                 leave_kenyir session card ("Balik ke darat")
    r00 Rajang boat view   r01 list   r02a/b sailing   r02 arrived   r03 setup   r04 "Kemudi perahu"
    s00 Semporna boat view s01 chart  s02a chart, Unjam chosen   s02b sailing ("Lajukan")
    s03a "Laju ×4"         s04 arrived (gold "Memancing")        s05 setup
    m00 Mekong boat view   m01 list   m02a/b sailing              m02c/m02d/m02 setup
    p05a home bait shop
## Lontar: how the game judges the lure (read from its script, 2026-12-06)

Home spots only so far (Sungai Pusaka tested); the worlds' Lontar screen is still `WORLD_NO_PLAY`.

- While the lure is out (`sub "karau"`) the game logs every frame whether Space is held, and every tap,
  and keeps the last 2.2 s. Style (`qb`): 2+ taps and held < 55 % = "Sentak-sentak"; held > 78 % =
  "Karau laju"; held > 15 % = "Karau perlahan"; else "Umpan diam". Held reels 2.4 m/s, a tap pulls
  0.7 m (frog 0.35, popper 0.5). Lure home at 2.2 m.
- A follower appears by chance per second (more after a cast that landed on structure - that bonus
  lasts the whole retrieve), whatever the style. It starts with interest 0.55.
- Minnow (`tiruan`) and spoon (`sesudu`): interest +0.42/s when the style is the one the species likes,
  -0.28/s otherwise (-0.2 for "diam"). Above 0.6 it strikes at about interest x 1.2 per second; at 0
  it turns away ("Ikan berpaling...") and Abang Jo says "<fish> suka <style>".
  Likes: sentak = siakap, toman, haruan, gt, bawal_emas; perlahan = jenahak; laju = todak, talang,
  alu_alu, sebarau, belitong, parang and EVERY species not listed (Haruan Kedak, for one).
- Frog (`katak_tiruan`): same for every fish. +0.42/s unless style is "laju" (-0.28) or the last tap
  is more than 2.8 s ago (-0.25); strike odds x1.8 while 0.45..2.2 s after a tap, x0.25 before, x0.5
  after; taps less than 0.45 s apart for 1.8 s = "kalut" (-0.3, x0.15).
- Popper: tap rate over 1.5 s builds interest (needs about 2-3 taps a second), the strike comes in a
  pause of 0.35..1.1 s after the burst; a burst of 1.8 s = "kalut"; silence over 1.4 s loses it.
  NOT implemented (no picture of its screen yet; the user owns one: "Popper Permukaan").
- Strike: with Space held the fish hooks itself. Otherwise "SAMBAR! Sentap!" and a tap within 0.75 s
  (plus a rod bonus) sets the hook, else "Tak lekat!".
- Hint pill while a fish follows (minnow/spoon): "Ikan mengekor! Gaya kau: <style in gold>" - the bot
  reads it (`find_follow`). Frog pills are other texts ("Ketik untuk lompat, rehat sekejap.", "Katak
  diam terlalu lama. Ketik untuk lompat", ...) and are not read. The lure's name is the third line of
  the tackle card (`find_lure`: "Katak" only).
- What the bot does (`Bot._lure`): minnow/spoon "auto" = hold; follower seen and no strike after 0.6 s
  -> a tap every 0.5 s. (Letting go takes about 1 s to show as "Sentak-sentak", so the twitch fish is
  down to about 0.1 interest by then - a longer try of fast reeling loses it.) Frog = a tap every
  0.65 s. When the follow pill goes off, taps every 0.15 s for a second (the strike).
  LIVE Sungai Pusaka (Maghrib): minnow 8 followers -> 7 hooked; frog 6 hooked in 160 s.
- A mouse click on the game's window makes it let Space go (stop of 07:41: "the lure will not come
  back in", pill "Umpan diam"). The bot now presses again: at once on "Umpan diam", else every 3 s.
- Ideas not done: tell the species from the little underwater window (top left) while it follows and
  pick the style at once; the popper; the big fish's catch card is clicked before its price shows
  (value None -> kept), so a keep limit does not apply to those.
## Duel Pancing (the Arena; user asked 2026-12-06: "bot doesnt detect this", "always start with cari lawan")

- Lobby page "DUEL PANCING" (1 lawan 1 - 3 minit): gold "CARI LAWAN" (609,816; it breathes, 416-432 px
  wide), teal "Cabar kawan" and "Duel Pro" next to it (NOT the bot's), "< Arena" pill top left (24..124).
- Search page: "Mencari lawan..." with a "Batal" button; after a while the game pairs a BAYANG
  (a recording of a real player's duel, trophies count half) or its AI.
- Duel = the ordinary fishing screen plus a scoreboard at the top (blue panel 580..768 = you, clock,
  red panel 852..1040 = opponent, y 12..68). From the script: always technique "dasar" with a bait
  per zone, no bait is used up, no tackle card, no catch card ("cepat": the fish is scored and goes
  into the chest - "MASUK PETI 45/192"; a full chest swaps or lets go by itself, no card).
  The tension dial sits 82 px lower (pivot y 205 instead of 123) - that is why the bot was blind.
- Time up: "Masa tamat!", a fish still on the hook has 40 s more; then the result page
  ("MENANG!" ..., gold "DUEL LAGI" 683,753, teal "Papan Duel", "Balik").
- The lobby and the result page are blue on the left, red on the right: the old dial finder took
  them for a fight. The pill is now checked first (state DUELPAGE).
- Fixed 2026-12-07: the pill top left says "< Laut" when the duel was entered from the sea
  ("< Arena" only from the Arena) - the bot knew the pages by that word, so "Duel lagi" was never
  pressed (00:00 duel over, 00:10 "no duel for 10 minutes") and the "VS 3-2-1" page stopped it with
  "screen not recognised". Pages are now known by the backdrop (bright blue left, red right, at
  y 58-66 %), and are checked before the port/sea-map scenes (the lobby had read as the port).
  [x] seen live 00:25 "Cari lawan" and 00:29 "Duel lagi".
- 2026-12-10 (user's wish): in a duel the bait must not go to the bottom, at least 1 m above it.
  Every duel has another water and depth, so the depth is read from the page: the gauge's text
  `.pc-gauge [data-k="gTeks"]` = "8.0 / 12 m" (`KeyActions.seabed`, CDP). `duel_off_bottom_m` = 1.0.
  [x] live 20:31: "line stopped at about 10.9 m of 12". The digital reel also stops by itself at its
  memory depth ("MEM 8.0 m", where the last fish bit): then "line is down at about 8.0 m of 12".
- 2026-12-10: after a duel the page can say "Keputusan belum sampai. Piala kamu tetap dikira bila
  pelayan siap." with a small gold "Cuba lagi" (746,499) and teal "Lobi duel" - the bot waited 10
  minutes there and stopped. `duel_auto` now presses "Cuba lagi" too (label "cuba_lagi").
  [x] live 22:16: "Cuba lagi" -> the result page -> "Duel lagi" -> duel on.
- Bot: `duel_auto` (tick box, on) presses "Cari lawan" / "Duel lagi", nothing else; `duel_wait_s`.

## Home sea: keeping one time of day (user asked 2026-12-13: "setting time ... laut dalam ... always that time")

- The game (read from its script, v of 2026-12-13): `BK.masa` = the town/sea clock (`jam`, `fasa()`, `teks()`).
  Phases: subuh 5:30-7, pagi 7-12, tengahari 12-2, petang 2-6:45, maghrib 6:45-8, malam 8-5:30.
  "Tukar waktu" (changelog 0.6.265: "Di Laut Pusaka, ketik jam di atas") jumps to Subuh 6:00, Pagi 8:00,
  Tengah hari 12:30, Petang 4:30, Maghrib 6:45, Malam 8:30; the list leaves out the time it is now.
  The clock pill is top left of the sea map ("10:35 pg v", about (95,121)); in town it is `el.jam`
  (title "Tukar waktu") and the list is a `.tanya` question with `.tq-b button`s ("Subuh · 6:00 pg esok").
- While the fishing screen is up the clock stands still (6.2786 for 12 minutes, seen 23:43-23:55); it
  runs on the sea map / at the port / in town. A home-sea session takes its phase from the clock at its start.
- Bot: `Config.sea_time` ("" = as it comes; key of `SEA_TIMES`), control window "Home sea: time of day".
  `BackgroundIO.sea_time(want)` reads `BK.masa.fasa()` and clicks (real mouse clicks) the clock, then the
  time in the list; `Bot._sea_time` runs it on the sea map right before "Pancing di sini";
  `Bot._time_off` looks every 20 s on the fishing screen and leaves for the sea map when the time is
  another one. Background mode only; never in the other worlds. Self-test: "time of day" cases.
  [ ] NOT seen live yet: the sea map's clock element and its list are found by text (the clock's own
  text, a dialog with "waktu" in it) - first built on 12-13 23:56; part of AutoFisher.exe since 12-14.
- Fight hung 23:43-23:54 (Jenahak, "PENAT", 3 m, needle under the green, only HENTAK now and then): the
  page had lost the held Space - it began when a helper script attached to the bot's Chrome (DevTools).
  One Space-down from outside landed the fish in 2 s. `_fight` now lets go and presses again when it
  reels for 6 s with the needle still slack/neutral ("reeling but the line stays slack - ...").
  Helper scripts: do not attach during a fight when an OLD build is playing.

### Time of day: seen live 2026-12-14

- 07:33 the bot read Pagi, clicked the clock (`span.lt-jam-tukar`, title "Tukar waktu"), picked "Subuh" and fished on - 3 s in all.
- The sea's list is a `.lt-nota` holding a `.tq-b` row of buttons (not the town's `.tanya`); the first build did not see it.
- If the wanted time arrives by itself while the list is up, the bot presses "Tutup".
- Not seen live: the check while fishing (`_time_off`) - the clock stands still on the fishing screen.
- At the title a "Ada dua simpanan" (phone save / Google save) question can come up. The bot stops there; which save to keep is the player's choice.

### Control window: the bait list follows the spot (2026-12-14)

- `bot.WORLD_BAITS` / `spot_baits(spot)`: Kenyir, Rajang and Mekong list only their own baits, under the local names
  (Mekong: Udang Sungai, Ikan Riel Hidup, Cacing Tanah, Kepala Ayam, Buah Hutan, Doh Roti).
- Choosing a spot refills both bait menus; a bait the place does not list falls back to "leave as it is".
- The names come from the setup panel as recorded on 2026-12-05/06; not read again from the game today.

### Stock up: about 1000 pieces of every bait in one trip (2026-12-14)

- Control window, Trip settings: "Stock up: about [1000] of every bait at the shop" + "Buy now" (`Config.stock_pcs`, `Bot.stock_up`).
- The bot goes when it is next waiting for a bite: Ah Seng's shop from another world, the home port from the home sea.
  It sells the catch, then buys the 11 baits one after the other, each paid for by itself, and returns to the spot.
- 1000 of each is 1193 packs, about 10,600 Dinar at the prices recorded above, and roughly 20-30 minutes of clicking.
- If the shop takes no more of a bait, the bot pays for what is in the basket and goes on to the next one.
- Self-test only (three baits, 50 pcs). NOT seen in the real game yet.

### Stock up: seen live 2026-12-14 (21:23 - 22:03)

- From Mekong the bot went to the HOME PORT (not Ah Seng's shop) and bought with "Beli", one click a pack, about 1.4 s each.
  All 11 baits, about 1000 pcs of each, then back to Bibir Lubuk and fishing. The Ah Seng path is self-test only.
- First run stopped after 6 baits on "port run is taking more than 15 minutes": that limit no longer applies to a stock trip.
- `--stock` / `--stock=key,key` on the command line does what "Buy now" does.
- Jetty card during an event ("Pancing Serentak" is the gold button): "Turun laut naik bot" is teal. New label `turun_w`
  (sample `start_jeti4.png`), looked for anywhere on the card. Seen live twice.

### Mekong bait names, 2026-12-15

- The game now calls Mekong's live bait "Ikan Umpan Hidup" (it was "Ikan Riel Hidup"); the bot did not find the chip and
  stopped at the setup panel ("no Tamban Hidup on the bait list"). New chip label `tamban2b`, sample `w_mekong_setup2.png`.
- Mekong's Dasar list as seen: Udang Sungai, Ikan Umpan Hidup, Cacing Tanah, Kepala Ayam, Buah Hutan, Isi Kelapa, Doh Roti.
  `WORLD_BAITS["mekong"]` follows it (Isi Kelapa added).
