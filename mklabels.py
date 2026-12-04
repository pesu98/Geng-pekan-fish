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


def runs(v, gap):
    idx = np.flatnonzero(v)
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > gap) + 1)
    return [(int(p[0]), int(p[-1]) + 1) for p in parts]


# name: (frame, x0, y0, x1, y1 search box in px, mask kind, number of words to keep)
SPEC = {
    "belayar_ke": ("trip_dialog", 585, 792, 779, 816, dark, 2),
    "masuk": ("trip_sea_port", 1411, 853, 1588, 881, dark, 2),
    "pancing": ("trip_sea_spot", 1440, 853, 1587, 881, dark, 3),
    "jual": ("trip_port_sell", 921, 718, 1154, 755, dark, 2),
    "isi": ("trip_port_fuel", 910, 636, 1110, 666, dark, 2),
    "berhenti": ("trip_sea_sailing", 1491, 852, 1587, 880, white, 1),
    "dasar": ("trip_setup", 515, 190, 650, 218, white, 2),
    "kembung": ("trip_setup", 515, 716, 640, 744, white, 2),
    "kepala": ("trip_setup", 650, 766, 760, 794, white, 2),
    # the setup panel as redesigned by the game on 2026-12-04 (smaller text, chips in a scrolling list)
    "dasar2": ("trip_setup2", 445, 335, 500, 365, white, 1),
    "kembung2": ("trip_setup2", 585, 522, 710, 550, white, 2),
    "kepala2": ("trip_setup2_scrolled", 560, 520, 665, 552, white, 2),
    # bait names on the cards of the port's Umpan tab
    "kepala_shop": ("trip_port_bait", 700, 610, 800, 638, white, 2),
    "kembung_shop": ("trip_port_bait", 465, 336, 590, 362, white, 2),
}
out = {}
for name, (frame, x0, y0, x1, y1, kind, words) in SPEC.items():
    a = np.asarray(Image.open(HERE / f"{frame}.png").convert("RGB")).astype(np.int16)[y0:y1, x0:x1]
    m = kind(a)
    cols = runs(m.any(0), 1)                       # letters
    gaps = [cols[i + 1][0] - cols[i][1] for i in range(len(cols) - 1)]
    wordgap = [i for i, g in enumerate(gaps) if g >= 4]      # letters sit 1-3 px apart
    end = cols[wordgap[words - 1]][1] if len(wordgap) >= words else cols[-1][1]
    m = m[:, cols[0][0]:end]
    rows = np.flatnonzero(m.any(1))
    m = m[rows[0]:rows[-1] + 1]
    out[name] = m
    print(name, m.shape, "gaps", gaps)
    for row in m[::2]:
        print("   " + "".join("#" if v else "." for v in row[::2]))
np.savez_compressed(OUT, **out)
print("saved", OUT)
