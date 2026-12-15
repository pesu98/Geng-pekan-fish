"""Cut the button / chip label shapes the bot recognises (vision.find_label) out of the
1620x911 stage frames in samples/  ->  labels.npz  (bool masks, text = True).

    python mklabels.py

Run it again after adding a label to SPEC (a new bait, say): name, the sample frame, a box
in px around the text, dark text on gold or white text on dark, and how many words to keep.
"""
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent / "samples"
OUT = Path(__file__).with_name("labels.npz")


def dark(a):     # brown text on a gold button
    return (a[..., 0] < 150) & (a[..., 2] < 90)


def white(a):    # white text on a dark chip / tile
    return a.min(axis=-1) > 185


def yellow(a):   # the spot's name in the sea map's header
    return (a[..., 0] > 220) & (a[..., 1] > 180) & (a[..., 2] < 125) & (a[..., 0] - a[..., 2] > 125)


def mint(a):     # the technique's name on the fishing screen's tackle card (bottom left), in small capitals
    return (a[..., 1] > 170) & (a[..., 2] > 140) & (a[..., 0] < 200) & (a[..., 1] - a[..., 0] > 30)


def pale(a):     # the grey-white lines of the expedition boat's guide card (bottom left)
    return a.min(axis=-1) > 150


def sand(a):     # the highlighted words of the hint pill at the bottom of an expedition's fishing screen
    return (a[..., 0] > 225) & (a[..., 1] > 190) & (a[..., 2] > 120) & (a[..., 2] < 200) & (a[..., 0] - a[..., 2] > 60)


def runs(v, gap):
    idx = np.flatnonzero(v)
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > gap) + 1)
    return [(int(p[0]), int(p[-1]) + 1) for p in parts]


# name: (frame, x0, y0, x1, y1 search box in px, mask kind, number of words to keep)
SPEC = {
    "town_reload": ("town_update", 584, 790, 704, 810, dark, 2),
    "town_later": ("town_update", 729, 789, 785, 810, white, 1),
    "town_nanti": ("town_gift", 622, 578, 680, 606, white, 1),               # "Nanti" on a gift notice's teal button
    "daily_surau": ("town_daily", 1433, 586, 1541, 606, dark, 3),
    "daily_close": ("town_daily", 1347, 587, 1400, 608, white, 1),
    "belayar_ke": ("trip_dialog", 585, 792, 779, 816, dark, 2),
    "masuk": ("trip_sea_port", 1411, 853, 1588, 881, dark, 2),
    "pancing": ("trip_sea_spot", 1440, 853, 1587, 881, dark, 3),
    "jual": ("trip_port_sell", 921, 718, 1154, 755, dark, 2),
    "isi": ("trip_port_fuel", 910, 636, 1110, 666, dark, 2),
    "berhenti": ("trip_sea_sailing", 1491, 852, 1587, 880, white, 1),
    "dasar": ("trip_setup", 515, 190, 650, 218, white, 2),
    "kembung": ("trip_setup", 515, 716, 640, 744, white, 2),
    "kepala": ("trip_setup", 650, 766, 760, 794, white, 2),
    # the wide "Sedia memancing" panel (newer game version): short tile names, bait list scrolls
    "mula": ("trip_setup2", 978, 622, 1136, 652, dark, 2),
    "dasar2": ("trip_setup2", 448, 330, 500, 352, white, 1),
    "kembung2": ("trip_setup2", 588, 524, 702, 548, white, 2),
    "kepala2": ("trip_setup2_scrolled", 563, 524, 660, 548, white, 2),
    # catch card of a small fish: the game lights up "Lepaskan" and "Simpan dalam peti" is a dark button
    "simpan": ("keep_release", 1412, 850, 1582, 876, white, 3),
    "lepaskan": ("keep_release", 72, 850, 176, 876, dark, 1),
    "dinar": ("keep_release", 1540, 488, 1582, 506, dark, 1),      # the word after the fish's price
    "lepaskan2": ("keep_day", 64, 850, 156, 876, white, 1),        # the plain "Lepaskan" of an ordinary catch card
    "arena": ("duel_lobby", 52, 34, 110, 58, white, 1),            # the "< Arena" pill, top left of the duel's pages
    "cari_lawan": ("duel_lobby", 470, 792, 746, 840, dark, 2, 11),     # the lobby's big gold button
    "duel_lagi": ("duel_result", 570, 728, 796, 776, dark, 2, 11),     # ... and the result page's
    "cuba_lagi": ("duel_cuba", 692, 484, 802, 514, dark, 2),          # "Keputusan belum sampai.": the small gold button
    # port panel, Umpan tab: the bait cards
    "kepala3": ("trip_port_bait", 700, 610, 800, 636, white, 2),
    "kembung3": ("trip_port_bait", 464, 336, 586, 362, white, 2),
    # the other baits: "...2" = chip on the wide setup panel's bait list, "...3" = card in the port's bait shop
    "udang_hidup2": ("trip_setup2", 422, 472, 518, 498, white, 2),
    "udang_kecil2": ("trip_setup2", 570, 472, 658, 498, white, 2),
    "sotong2": ("trip_setup2", 422, 522, 530, 548, white, 2),
    "tamban2": ("trip_setup2_scrolled", 422, 472, 527, 498, white, 2),
    "cacing2": ("trip_setup2_scrolled", 580, 472, 667, 498, white, 2),
    "ketam2": ("trip_setup2_scrolled", 422, 522, 509, 548, white, 2),
    "ara2": ("trip_setup_nobait", 422, 462, 492, 490, white, 2),
    "kelapa2": ("trip_setup_nobait", 545, 462, 617, 490, white, 2),
    "udang_hidup3": ("trip_port_bait", 464, 200, 580, 226, white, 2),
    "udang_kecil3": ("trip_port_bait", 700, 200, 800, 226, white, 2),
    "sotong3": ("trip_port_bait", 937, 200, 1060, 226, white, 2),
    "tamban3": ("trip_port_bait", 700, 336, 815, 362, white, 2),
    "cacing3": ("trip_port_bait", 937, 336, 1035, 362, white, 2),
    "kelapa3": ("trip_port_bait", 700, 473, 785, 499, white, 2),
    "ara3": ("trip_port_bait", 937, 473, 1015, 499, white, 2),
    "ketam3": ("trip_port_bait", 464, 610, 560, 636, white, 2),
    # a protected animal on the hook (turtle): the panel's button at each step, then the card after it
    "potong": ("protected_step1", 1372, 536, 1480, 564, dark, 2),
    "tahan": ("protected_step2", 1324, 536, 1530, 564, dark, 3),
    "teruskan": ("protected_saved", 1440, 846, 1536, 872, dark, 1),
    # out of bait: "Tutup" on the setup panel, then the session card the back arrow opens
    "tutup2": ("trip_setup_nobait", 425, 626, 485, 650, white, 1),
    "sambung": ("trip_leave", 1000, 620, 1140, 642, dark, 2),
    "balik": ("trip_leave", 875, 620, 972, 640, white, 3),
}
# after a reload of the game: title screen, "what's new" notice, town, "Pergi ke mana?" menu, jetty dialog
SPEC.update({
    "sambung0": ("start_title", 700, 570, 920, 625, dark, 1, 12),
    "jom": ("start_news", 725, 800, 835, 836, dark, 2),
    "pergi": ("start_town", 1544, 859, 1585, 880, dark, 1),        # navy on the round teal button
    "pergi_mana": ("start_pergi", 918, 40, 1115, 75, white, 3),
    "memancing": ("start_pergi", 995, 222, 1095, 248, white, 1),
    "turun": ("start_jeti", 590, 696, 745, 722, dark, 4),
    "turun_w": ("start_jeti4", 588, 624, 756, 654, white, 4),               # the same words, white on teal (2026-12-14)
    # "Ada dua simpanan" (a save on this device and one online): its gold button, and the line under the
    # two cards when they are the same: "Dua-dua simpanan sama. Teruskan main dengan simpanan ni."
    "teruskan2": ("start_saves", 545, 555, 650, 585, dark, 1),
    "simpanan_sama": ("start_saves", 526, 481, 932, 502, white, 8),
})
# the fishing spots: their names as the sea map's header (top left) shows them when the boat lies there
for spot in ("laut_dalam", "pulau_pusaka", "unjam_tok_wan", "terumbu_pusaka", "kelong_pak_mail",
             "muara_kuala_pusaka", "sungai_pusaka", "pantai_pasir", "hutan_bakau"):
    SPEC["spot_" + spot] = ("spot_" + spot, 36, 32, 300, 60, yellow, 3)
# the fishing techniques: "tech_<key>" = the caption of the tackle card on the fishing screen (it sits a
# line lower when the rod's name fits on one line), "<key>2" = the tile on the setup panel
SPEC.update({
    "tech_dasar": ("trip_line_nobait", 104, 793, 340, 804, mint, 9, 9),
    "tech_jigging": ("tech_jigging", 104, 793, 340, 804, mint, 9, 9),
    "tech_tunda": ("tech_tunda", 104, 793, 340, 804, mint, 9, 9),
    "tech_pelampung": ("tech_pelampung", 104, 823, 340, 834, mint, 9, 9),
    "tech_apollo": ("tech_apollo", 104, 823, 340, 834, mint, 9, 9),
    "tech_lontar": ("tech_lontar", 104, 823, 340, 834, mint, 9, 9),
    "jigging2": ("tech_setup_tunda", 768, 336, 825, 362, white, 1),
    "tunda2": ("tech_setup_tunda", 928, 336, 980, 362, white, 1),
    "pelampung2": ("tech_setup_tunda", 1088, 336, 1172, 362, white, 1),
    "apollo2": ("tech_setup_tunda", 448, 386, 500, 406, white, 1),
    "lontar2": ("tech_setup_lontar", 608, 336, 662, 362, white, 1),
    # Tunda: the gold buttons that come up while the boat trolls
    "sambar": ("tech_tunda_sambar", 893, 772, 1140, 824, dark, 2, 9),
    "kejar": ("tech_tunda_burung", 912, 772, 1121, 824, dark, 2, 9),
    # Apollo: "Siap" under the list of fish that came up together
    "siap": ("tech_apollo_multi", 1185, 538, 1242, 566, dark, 1),
    # the other worlds' fishing screen (Kenyir, the rivers): the tackle card's title is the technique, and
    # a hint pill at the bottom says what to do ("Ketik untuk lontar pelampung", "Pelampung bergerak ke tepi...")
    # Semporna's session card ("Ke Ah Seng | Kembali ke bot | Sambung pancing"); Ah Seng's tackle shop in town
    "kembali_w": ("w_semporna_leave", 850, 588, 985, 620, white, 3),
    "jeti_pill": ("start_ship", 52, 34, 90, 58, white, 1),             # the cruise ship's deck: the "< Jeti" pill, top left
    "kembali_k": ("w_tioman_leave", 838, 590, 974, 618, white, 3),   # Laut Tioman's card: "Kembali ke kapal"
    "kedai_pancing": ("w_ahseng_sell", 74, 34, 200, 50, pale, 2),
    "tech2_dasar": ("w_kenyir_line", 78, 840, 230, 866, white, 2),
    "tech2_pelampung": ("w_kenyir_pel_idle", 78, 840, 230, 866, white, 1),
    "tech2_lontar": ("w_kenyir_lontar_idle", 78, 840, 146, 866, white, 1),
    "h_ketik": ("w_kenyir_pel_idle", 940, 858, 1140, 886, white, 3),
    "h_tepi": ("w_kenyir_pel_tepi", 986, 858, 1140, 886, sand, 3),
})
# Lontar: the hint pill while a fish swims after the lure - "Ikan mengekor! Gaya kau: <style>", the style in
# gold - and Abang Jo's line (top left) after a fish turned away: "<fish> suka <the style it wanted>."
SPEC.update({
    "ekor": ("tech_lontar_ekor_diam", 857, 862, 982, 885, white, 2),                 # "Ikan mengekor!"
    "gaya_diam": ("tech_lontar_ekor_diam", 1061, 862, 1166, 885, sand, 2),           # "Umpan diam"
    "gaya_sentak": ("tech_lontar_ekor_sentak", 1051, 862, 1176, 885, sand, 1, 9),    # "Sentak-sentak"
    "gaya_perlahan": ("tech_lontar_ekor_perlahan", 1049, 862, 1178, 885, sand, 2),   # "Karau perlahan"
    "gaya_karau": ("tech_lontar_ekor_perlahan", 1049, 862, 1102, 885, sand, 1),      # "Karau" (... laju)
    "tip_sentak": ("tech_lontar_tip_sentak", 193, 120, 304, 143, white, 1, 9),       # "sentak-sentak,"
    "tip_laju": ("tech_lontar_tip_laju", 208, 121, 281, 145, white, 2),              # "karau laju"
    "lure_katak": ("tech_lontar_katak", 108, 872, 148, 885, pale, 1),                # tackle card: "Katak" (Tiruan)
})
# ---- the other worlds ("Pintu Dunia" / "Ekspedisi Pancing Dunia"), see WORLDS.md
SPEC.update({
    "pintu_dunia": ("w_sea_jetty", 58, 204, 150, 230, white, 2),             # the pill on the sea map
    "ekspedisi_m": ("start_pergi2", 990, 298, 1110, 324, white, 1),           # its tile on "Pergi ke mana?"
    "ekspedisi": ("w_panel_kenyir", 225, 96, 610, 142, white, 3, 9),         # the panel's title
    "jom2": ("start_news2", 720, 640, 840, 672, dark, 2),                    # "Jom main" on the taller news card
    "news_nanti": ("start_news3", 722, 820, 768, 830, white, 1),             # "Nanti" on a news card that sells something
    # setup panel: the way back out, and the baits under the names they carry in the worlds
    "balik_darat": ("w_kenyir_setup", 420, 622, 560, 652, white, 3),
    "kembali_bot": ("w_semporna_setup", 420, 622, 575, 652, white, 3),
    "udang_hidup2a": ("w_kenyir_dasar", 422, 430, 522, 456, white, 2),       # Udang Sungai
    "cacing2a": ("w_kenyir_dasar", 578, 430, 676, 456, white, 2),            # Cacing Tanah
    "kepala2a": ("w_kenyir_dasar", 422, 480, 500, 506, white, 2),            # Hati Ayam
    "ara2a": ("w_kenyir_dasar", 547, 480, 660, 506, white, 3),               # Buah Ara Hutan
    "ara2b": ("w_mekong_setup", 422, 518, 510, 544, white, 2),               # Buah Hutan
    "tamban2a": ("w_mekong_setup", 578, 416, 690, 442, white, 3),            # Ikan Riel Hidup
    "tamban2b": ("w_mekong_setup2", 583, 418, 714, 444, white, 3),           # Ikan Umpan Hidup (its name since 2026-12-15)
    "roti2": ("w_kenyir_pelampung", 422, 480, 458, 506, white, 1),           # Roti
    "roti2a": ("w_mekong_setup", 563, 518, 632, 544, white, 2),              # Doh Roti
    "roti3": ("w_port_bait", 464, 473, 505, 499, white, 1),                  # ... and its card in the port's shop
    # session card of a world's fishing screen
    "sambung_w": ("w_leave", 1002, 592, 1140, 612, dark, 2),
    "balik_w": ("w_leave", 860, 588, 975, 616, white, 3),
    # boat view of Kenyir and the two rivers: buttons bottom right, guide card bottom left (its second line)
    "labuh": ("w_kenyir_boat", 1508, 866, 1596, 892, dark, 3),
    "pilih_destinasi": ("w_kenyir_boat", 1500, 818, 1600, 842, white, 2),
    "lubuk": ("w_rajang_boat", 1570, 816, 1612, 842, white, 1),
    "g_terus": ("w_kenyir_boat", 22, 797, 240, 819, pale, 1),
    "g_kiri": ("w_kenyir_kiri", 22, 797, 240, 819, pale, 2),
    "g_kanan": ("w_kenyir_kanan", 22, 797, 240, 819, pale, 2),
    "g_lepas": ("w_kenyir_lepas", 22, 797, 240, 819, pale, 2),
    "g_boleh": ("w_kenyir_arrived", 22, 797, 240, 819, pale, 2),
    "g_tiba": ("w_rajang_arrived", 22, 797, 240, 819, pale, 3),
    # the rows of "Pilih destinasi" (Kenyir) and "Pilih lubuk" (Rajang, Mekong)
    "ks_rumah_bot": ("w_kenyir_list", 1362, 537, 1560, 561, white, 2),
    "ks_tunggul_mati": ("w_kenyir_list", 1362, 582, 1560, 606, white, 2),
    "ks_teluk_sunyi": ("w_kenyir_list", 1362, 627, 1560, 651, white, 2),
    "ks_lubuk_dalam": ("w_kenyir_list", 1362, 672, 1560, 696, white, 2),
    "ks_tanjung_batu": ("w_kenyir_list", 1362, 717, 1560, 741, white, 2),
    "rs_jeti": ("w_rajang_list", 1268, 663, 1480, 687, white, 3),
    "rs_kuala": ("w_rajang_list", 1268, 708, 1480, 732, white, 3),
    "rs_teduhan": ("w_rajang_list", 1268, 753, 1480, 777, white, 2),
    "ms_tebing": ("w_mekong_list", 1268, 620, 1480, 644, white, 4),
    "ms_bibir": ("w_mekong_list", 1268, 665, 1480, 689, white, 2),
    "ms_hujung": ("w_mekong_list", 1268, 710, 1480, 734, white, 2),
    "ms_tepi": ("w_mekong_list", 1268, 755, 1480, 779, white, 3),
    "ms_tebing2": ("w_mekong_list2", 1268, 620, 1480, 644, white, 4),     # the same list as drawn since 2026-12-12
    "ms_bibir2": ("w_mekong_list2", 1268, 665, 1480, 689, white, 2),
    "ms_hujung2": ("w_mekong_list2", 1268, 710, 1480, 734, white, 2),
    "ms_tepi2": ("w_mekong_list2", 1268, 755, 1480, 779, white, 3),
    # Semporna: its own boat view and the "Carta laut" panel
    "carta_btn": ("w_semporna_boat", 1454, 806, 1536, 832, white, 2),
    "memancing_s": ("w_semporna_arrived", 1338, 856, 1432, 882, dark, 1),
    "lajukan": ("w_semporna_sailing", 88, 638, 152, 662, white, 1),
    "carta_laut": ("w_semporna_chart", 378, 232, 540, 274, white, 2, 9),
    "unjam_stop": ("w_semporna_chart", 1100, 588, 1240, 612, white, 3),
    "bawa_bot": ("w_semporna_chart", 1120, 652, 1262, 680, white, 4),
    "unjam_sel": ("w_semporna_chart_unjam", 318, 638, 700, 676, dark, 3, 9),
})
# Kedai Pancing Ah Seng, the tackle shop in town: where a world's catch is sold and its bait bought
SPEC.update({
    # the catch card of a giant ("Pari Gergasi", Mekong): "Simpan dalam peti" is a dark button bottom right
    "simpan_g": ("w_mekong_giant", 1412, 848, 1590, 878, white, 3),
    # ... its other answer, bottom left: "Panggil pasukan gergasi" - the game's "Lepaskan" for a Mekong giant;
    # it opens the dialog "Panggilan Gergasi", five steps with a gold button each
    "panggil_g": ("w_mekong_giant_lepas", 70, 848, 300, 878, dark, 4),
    "panggilan": ("w_mekong_panggil1", 545, 326, 730, 356, sand, 2, 6),
    "g_telefon": ("w_mekong_panggil1", 700, 545, 920, 576, dark, 2),          # "Telefon pasukan"
    "g_siram": ("w_mekong_panggil2", 700, 545, 920, 576, dark, 2),            # "Siram air"
    "g_timbang": ("w_mekong_panggil3", 700, 558, 920, 590, dark, 1),          # "Timbang"
    "g_tahan": ("w_mekong_panggil4", 700, 552, 920, 583, dark, 4),            # "Tahan untuk pasang tag"
    "g_selesai": ("w_mekong_panggil5", 700, 584, 920, 615, dark, 1),          # "Selesai"
    "ahseng_s": ("w_semporna_leave", 725, 588, 835, 620, white, 3),            # session card: "Ke Ah Seng"
    "cari_m": ("start_pergi2", 1215, 498, 1262, 522, white, 1),                # "Pergi ke mana?": the "Cari" tile
    "tutup_c": ("start_cari", 1040, 30, 1096, 54, white, 1),                # the search panel's "Tutup"
    "kedai_ahseng": ("start_cari", 560, 136, 730, 160, white, 4),           # ... and the shop's row in its results
    "bakul_pill": ("w_ahseng_bakul0", 1518, 20, 1572, 42, white, 1),           # the basket pill, top right
    "kaunter": ("w_ahseng_bakul0", 1158, 78, 1340, 114, pale, 3),              # "Kaunter Ah Seng"
    "lihat_rak": ("w_ahseng_bakul0", 1330, 854, 1430, 884, dark, 2),           # "Lihat rak" as the only (gold) button
    "lihat_rak_w": ("w_ahseng_bakul1", 1230, 854, 1325, 884, white, 2),        # ... and as the dark one of two
    "bayar": ("w_ahseng_bakul1", 1395, 854, 1545, 884, dark, 3),               # "Bayar di kaunter"
    "jual_semua": ("w_ahseng_sell2", 1395, 854, 1540, 884, dark, 3),           # "Jual semua ikan"
    "peti_kosong": ("w_ahseng_sell0", 1150, 198, 1420, 222, dark, 4),          # "Peti ikan masih kosong."
    "bakul_kosong": ("w_ahseng_bakul0", 1150, 198, 1420, 222, dark, 3),        # "Bakul masih kosong."
    "resit": ("w_ahseng_resit", 1188, 74, 1330, 104, pale, 3),                 # "Resit Ah Seng"
    "selesai": ("w_ahseng_resit", 1385, 854, 1450, 884, dark, 1),
    "umpan_tab": ("w_ahseng_umpan", 1170, 80, 1232, 106, white, 1),            # the shelves: their first tab
    "bekal": ("w_ahseng_item", 1158, 70, 1260, 90, pale, 2),                   # a bait's page: "BEKAL JETI"
    "tambah": ("w_ahseng_item", 1300, 854, 1460, 884, dark, 3),                # ... and "Tambah ke bakul"
    "benang": ("w_ahseng_bengkel", 1385, 36, 1450, 54, pale, 1),               # the rod workshop's tabs (not for the bot)
    "corak": ("w_ahseng_bengkel", 1465, 36, 1525, 54, pale, 1),
    # the bait cards on the shelves ("...4")
    "udang_hidup4": ("w_ahseng_umpan", 1305, 154, 1480, 180, dark, 2),
    "udang_kecil4": ("w_ahseng_umpan", 1305, 255, 1480, 281, dark, 2),
    "sotong4": ("w_ahseng_umpan", 1305, 358, 1480, 384, dark, 2),
    "kembung4": ("w_ahseng_umpan", 1305, 459, 1480, 485, dark, 2),
    "tamban4": ("w_ahseng_umpan", 1305, 562, 1480, 588, dark, 2),
    "cacing4": ("w_ahseng_umpan", 1305, 664, 1480, 690, dark, 2),
    "roti4": ("w_ahseng_umpan", 1305, 766, 1480, 792, dark, 1),
    "kelapa4": ("w_ahseng_umpan3", 1305, 170, 1480, 196, dark, 2),
    "ara4": ("w_ahseng_umpan3", 1305, 271, 1480, 297, dark, 2),
    "ketam4": ("w_ahseng_umpan3", 1305, 374, 1480, 400, dark, 2),
    "kepala4": ("w_ahseng_umpan3", 1305, 476, 1480, 502, dark, 2),
})
VERBOSE = "-q" not in __import__("sys").argv
out = {}
for name, (frame, x0, y0, x1, y1, kind, words, *wide) in SPEC.items():
    a = np.asarray(Image.open(HERE / f"{frame}.png").convert("RGB")).astype(np.int16)[y0:y1, x0:x1]
    m = kind(a)
    cols = runs(m.any(0), 1)                       # letters
    gaps = [cols[i + 1][0] - cols[i][1] for i in range(len(cols) - 1)]
    wordgap = [i for i, g in enumerate(gaps) if g >= (wide[0] if wide else 4)]   # letters sit 1-3 px apart (big text: say so)
    end = cols[wordgap[words - 1]][1] if len(wordgap) >= words else cols[-1][1]
    m = m[:, cols[0][0]:end]
    rows = np.flatnonzero(m.any(1))
    m = m[rows[0]:rows[-1] + 1]
    out[name] = m
    if VERBOSE:
        print(name, m.shape, "gaps", gaps)
        for row in m[::2]:
            print("   " + "".join("#" if v else "." for v in row[::2]))
np.savez_compressed(OUT, **out)

# The digits of the price on the catch card ("... 18 Dinar"), cut the way vision.value_glyphs
# does it: sample frame -> the number it shows. Add a frame here to teach a digit that is
# still missing; until then vision.read_value reports only how many digits a price has.
PRICES = {"keep_release": "18", "keep_day": "40", "w_kenyir_card": "5", "w_card_19": "19", "w_card_13": "13",
          "w_card_23": "23", "w_card_28": "28"}
import vision  # noqa: E402  (needs the "dinar" label saved above)

vision._LABELS = None
for frame, text in PRICES.items():
    glyphs = vision.value_glyphs(np.asarray(Image.open(HERE / f"{frame}.png").convert("RGB")))
    assert glyphs is not None and len(glyphs) == len(text), (frame, text, glyphs and len(glyphs))
    for ch, g in zip(text, glyphs):
        out.setdefault("d" + ch, g)
print("digits:", " ".join(sorted(k[1] for k in out if len(k) == 2 and k[0] == "d")))
np.savez_compressed(OUT, **out)
print("saved", OUT)
