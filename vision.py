"""Pixel reading for the Geng Pekan bottom-fishing ("Pancing Dasar") HUD.

Every function takes `frame`: an RGB uint8 numpy array of the 16:9 game stage
only (letterbox bars cropped away). Nothing here touches the screen or sends
input, so it can be tested offline against saved screenshots (see selftest.py).

HUD cues used (colours are the game's own CSS values):
  * depth gauge hook marker  - yellow dot on the right-hand gauge
  * SENTAP! strike ring      - gold ring + text in the centre of the stage
  * tension dial             - top centre; the inner fill arc changes colour by zone
  * "Simpan dalam peti"      - cream button, bottom right of the catch screen
  * SAUK landing-net ring    - turns teal when it is time to net the fish
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

GOLD = (255, 213, 74)        # .pc-cincin ring and SENTAP! text
MARKER = (255, 228, 122)     # .pc-g-kail
TEAL = (79, 227, 193)        # .ph-sauk-c when the net ring is "good"
ZONE_ARC = {                 # outer dial arc, radius 90 (viewBox units)
    "blue": (63, 159, 210), "green": (47, 207, 120),
    "amber": (242, 178, 52), "red": (255, 75, 58),
}
FILL = {                     # inner fill arc (.ph-isi), radius 77
    "slack": (143, 212, 255), "neutral": (217, 238, 245), "sweet": (141, 255, 188),
    "warn": (255, 215, 106), "danger": (255, 138, 122),
}
FILL_NAMES = list(FILL)
FILL_RGB = np.array([FILL[n] for n in FILL_NAMES], dtype=np.int16)

ARC_DEG = 102.0   # the dial sweeps -102 deg .. +102 deg, 0 = straight up
PIVOT_Y = 120.0   # needle pivot, in viewBox units below the dial's top edge
R_ZONE, R_FILL = 90.0, 77.0


def near(a, rgb, tol):
    """Boolean mask: every channel within `tol` (int or per-channel tuple) of rgb."""
    d = np.abs(a.astype(np.int16) - np.array(rgb, dtype=np.int16))
    return (d <= np.array(tol, dtype=np.int16)).all(axis=-1)


# ----------------------------------------------------------------- depth gauge
GAUGE_TOP = 0.2415    # marker position (share of stage height) at 0 m ...
GAUGE_SPAN = 0.4525   # ... plus this much at the seabed; the game places it at depth / seabed


def depth_to_y(depth_m, seabed_m):
    return GAUGE_TOP + GAUGE_SPAN * min(1.0, max(0.0, depth_m / seabed_m))


def y_to_depth(marker_y, seabed_m):
    return seabed_m * min(1.0, max(0.0, (marker_y - GAUGE_TOP) / GAUGE_SPAN))


def find_marker(frame):
    """Hook marker on the depth gauge -> its y as a fraction of stage height, or None."""
    H, W = frame.shape[:2]
    x0, x1 = int(W * 0.930), int(W * 0.990)
    y0, y1 = int(H * 0.18), int(H * 0.76)
    m = near(frame[y0:y1, x0:x1], MARKER, (28, 32, 42))
    rows = m.sum(axis=1)
    need = max(4, int(W * 0.007))
    hit = np.flatnonzero(rows >= need)
    if hit.size < need:
        return None
    # keep the densest run of rows (the dot), ignore strays
    splits = np.split(hit, np.flatnonzero(np.diff(hit) > 2) + 1)
    run = max(splits, key=len)
    if not (W * 0.008 <= len(run) <= W * 0.045):
        return None
    return (y0 + run.mean()) / H


# ---------------------------------------------------------------- strike ring
def find_sentap(frame):
    """True when the gold SENTAP! ring is showing in the middle of the stage."""
    H, W = frame.shape[:2]
    half = int(W * 0.155)
    cx, cy = W // 2, H // 2
    step = 2 if W >= 1200 else 1
    roi = frame[max(0, cy - half):cy + half:step, cx - half:cx + half:step]
    m = near(roi, GOLD, (35, 38, 65))
    total = int(m.sum())
    if total < m.size * 0.012:
        return False
    h2, w2 = m.shape[0] // 2, m.shape[1] // 2
    quads = [m[:h2, :w2].sum(), m[:h2, w2:].sum(), m[h2:, :w2].sum(), m[h2:, w2:].sum()]
    return min(quads) >= total * 0.08      # a ring is roughly symmetric


# --------------------------------------------------------------- tension dial
@dataclass
class Dial:
    cx: float      # pivot x, stage px
    cy: float      # pivot y, stage px
    s: float       # px per viewBox unit
    score: float   # share of the zone arc that had zone colours


def _arc_xy(cx, cy, s, r, deg):
    a = np.deg2rad(deg)
    return cx + s * r * np.sin(a), cy - s * r * np.cos(a)


DUEL_BLUE, DUEL_RED = (13, 46, 125), (112, 18, 16)   # Duel Pancing: the scoreboard's two name panels
DUEL_DROP = 0.0509           # ... which pushes the tension dial this far down (share of the stage width)


def find_duel(frame):
    """Duel Pancing (one against one, three minutes): the scoreboard across the top of the fishing
    screen - a blue panel (you), the clock, a red panel (the opponent) -> True."""
    H, W = frame.shape[:2]
    k = W / 1620.0
    y0, y1 = int(16 * k), int(66 * k)
    return bool(near(frame[y0:y1:2, int(640 * k):int(764 * k):2], DUEL_BLUE, 32).mean() >= 0.45
                and near(frame[y0:y1:2, int(856 * k):int(980 * k):2], DUEL_RED, 32).mean() >= 0.45)


def find_dial(frame, hint=None, drop=0.0):
    """Locate the tension dial (present only while fighting a fish).

    The dial is horizontally centred at the top of the stage but its size is
    clamped in CSS px, so the scale is searched rather than assumed. Pass the
    previous result as `hint` for a cheap per-frame re-check.
    drop: px the dial sits lower than usual (a duel's scoreboard is above it).
    """
    H, W = frame.shape[:2]
    x0, x1, y1 = int(W * 0.28), int(W * 0.72), int(H * 0.55)
    step = 2 if W >= 1200 else 1          # the arcs are thick; half resolution is plenty
    roi = frame[:y1:step, x0:x1:step].astype(np.int16)
    mask = np.zeros(roi.shape[:2], dtype=bool)
    for rgb in ZONE_ARC.values():
        mask |= near(roi, rgb, 55)
    if mask.sum() < 30:
        return None

    top = 0.004 * W + drop
    if hint is not None:
        scales = hint.s * np.array([0.985, 1.0, 1.015])
        dys = (hint.cy - PIVOT_Y * hint.s - top) + np.arange(-3, 4)
        dxs = (hint.cx - W / 2) + np.arange(-3, 4)
    else:
        scales = np.geomspace(0.5, 2.7, 120)
        dys = np.linspace(-0.012, 0.012, 9) * W
        dxs = np.linspace(-0.006, 0.006, 5) * W
    ang = np.deg2rad(np.arange(-100.0, 100.1, 3.0))
    S = scales[:, None, None, None]
    xs = W / 2 + dxs[None, None, :, None] + S * R_ZONE * np.sin(ang)
    ys = top + dys[None, :, None, None] + S * PIVOT_Y - S * R_ZONE * np.cos(ang)
    xi = np.rint((xs - x0) / step).astype(np.int32)
    yi = np.rint(ys / step).astype(np.int32)
    xi, yi = np.broadcast_arrays(xi, yi)
    ok = (xi >= 0) & (xi < mask.shape[1]) & (yi >= 0) & (yi < mask.shape[0])
    hits = np.zeros(xi.shape, dtype=bool)
    hits[ok] = mask[yi[ok], xi[ok]]
    score = hits.mean(axis=-1)
    best = float(score.max())
    if best < 0.5:
        return None
    # The zone arc is a thick stroke, so many candidates tie. Take the middle
    # of the plateau instead of its first edge.
    per_scale = score.max(axis=(1, 2))
    i = int(per_scale.argmax())
    lo = hi = i
    while lo > 0 and per_scale[lo - 1] >= best - 0.03:
        lo -= 1
    while hi < len(scales) - 1 and per_scale[hi + 1] >= best - 0.03:
        hi += 1
    i = (lo + hi) // 2
    jj, kk = np.nonzero(score[i] >= score[i].max() - 0.03)
    s = float(scales[i])
    d = Dial(cx=W / 2 + float(dxs[kk].mean()), cy=top + float(dys[jj].mean()) + PIVOT_Y * s,
             s=s, score=float(score[i].max()))
    # the right-hand end of the arc must be the red zone
    rx, ry = _arc_xy(d.cx, d.cy, d.s, R_ZONE, np.arange(88.0, 100.1, 2.0))
    px = _sample(frame, rx, ry)
    if near(px, ZONE_ARC["red"], 60).mean() < 0.5:
        return None
    # ... and the arc is a band, not a patch: well inside it the dial is dark. (A page that is blue
    # on the left and red on the right - the duel's result - has those colours everywhere.)
    ix, iy = _arc_xy(d.cx, d.cy, d.s, 58.0, np.arange(-90.0, 90.1, 6.0))
    px = _sample(frame, ix, iy)
    if np.any([near(px, rgb, 55) for rgb in ZONE_ARC.values()], axis=0).mean() > 0.35:
        return None
    return d


def _sample(frame, xs, ys):
    H, W = frame.shape[:2]
    xi = np.clip(np.rint(xs).astype(np.int32), 0, W - 1)
    yi = np.clip(np.rint(ys).astype(np.int32), 0, H - 1)
    return frame[yi, xi].astype(np.int16)


def read_tension(frame, dial, tol=48):
    """Read the dial's inner fill arc -> (zone, tension 0..1).

    zone is one of slack / neutral / sweet / warn / danger, or None if unreadable.
    The arc is filled from the left in proportion to line tension and the whole
    fill takes the colour of the zone the needle is in.
    """
    degs = np.arange(-ARC_DEG + 1, ARC_DEG - 0.9, 1.5)
    best = np.full(degs.shape, 999, dtype=np.int16)
    cls = np.full(degs.shape, -1, dtype=np.int16)
    for r in (R_FILL - 2.6, R_FILL - 1.3, R_FILL, R_FILL + 1.3, R_FILL + 2.6):
        xs, ys = _arc_xy(dial.cx, dial.cy, dial.s, r, degs)
        px = _sample(frame, xs, ys)                                   # (n, 3)
        dist = np.abs(px[:, None, :] - FILL_RGB[None]).max(axis=-1)   # (n, 5)
        c = dist.argmin(axis=1)
        dmin = dist.min(axis=1)
        better = dmin < best
        best[better] = dmin[better]
        cls[better] = c[better]
    cls[best > tol] = -1

    head = cls[:16]
    head = head[head >= 0]
    if head.size < 3:
        return "slack", 0.0            # nothing drawn at the start of the arc
    zone_i = int(np.bincount(head).argmax())
    filled = cls == zone_i
    end, gap = 0, 0
    for i, f in enumerate(filled):
        if f:
            end, gap = i, 0
        else:
            gap += 1
            if gap > 4:
                break
    t = (degs[end] + ARC_DEG) / (2 * ARC_DEG)
    return FILL_NAMES[zone_i], float(t)


# ------------------------------------------------------------------ SAUK ring
def find_sauk_ready(frame):
    """True when the landing-net ring has turned teal (time to press F)."""
    H, W = frame.shape[:2]
    half = int(W * 0.10)
    cx, cy = W // 2, int(H * 0.60)
    roi = frame[max(0, cy - half):min(H, cy + half), cx - half:cx + half]
    m = near(roi, TEAL, 32)
    return m.sum() >= max(60, m.size * 0.006)


# ------------------------------------------------------------- catch screen
def find_hentak(frame):
    """The orange HENTAK! button (bottom left), shown only while the energy bar is full."""
    H, W = frame.shape[:2]
    step = 2 if W >= 1200 else 1
    r = frame[int(0.80 * H):int(0.97 * H):step, int(0.015 * W):int(0.115 * W):step].astype(np.int16)
    R, G, B = r[..., 0], r[..., 1], r[..., 2]
    m = (R > 215) & (G > 60) & (G < 170) & (B < 90) & (R - G > 70)
    return int(m.sum()) >= 0.0005 * (W / step) ** 2


TEKAN_OK = (128, 228, 172)   # the TEKAN prompt while the pull is being answered


def find_tekan(frame):
    """Side-pull prompt: an arrow with the word TEKAN, left or right of centre.
    It is gold while it wants an answer and turns green while you pull the right way.

    -> -1 when the arrow points left, +1 when it points right, 0 when absent.
    """
    H, W = frame.shape[:2]
    step = 2 if W >= 1200 else 1
    band = frame[int(0.57 * H):int(0.69 * H):step, ::step]
    m = near(band, GOLD, (35, 38, 65)) | near(band, TEKAN_OK, (46, 28, 34))
    w = m.shape[1]
    for side, xa, xb in ((-1, 0.22, 0.49), (1, 0.51, 0.90)):
        part = m[:, int(xa * w):int(xb * w)]
        n = int(part.sum())
        if n < 0.0006 * w * w:
            continue
        ys, xs = np.nonzero(part)
        bw = np.percentile(xs, 98) - np.percentile(xs, 2) + 1
        bh = np.percentile(ys, 98) - np.percentile(ys, 2) + 1
        # one wide, well-filled strip (a yellow fish or the net ring is neither)
        if 0.09 * w <= bw <= 0.22 * w and 3.0 <= bw / bh <= 9.0 and n >= 0.28 * bw * bh:
            return side
    return 0


# ------------------------------------------------------- special-move card
RING_TEAL = (84, 208, 181)   # timer ring around the card's symbol
RING_R = 40.6                # ring radius, in units of the symbol's 64-unit box
_GLYPHS = None


def _glyphs():
    """Symbol shapes, rendered once from the game's own SVG (see glyphs.npz)."""
    global _GLYPHS
    if _GLYPHS is None:
        out = {}
        with np.load(Path(__file__).with_name("glyphs.npz")) as z:
            for name in z.files:
                cov = z[name].reshape(64, 2, 64, 2).mean((1, 3)) / 255.0
                solid = cov >= 0.8
                care = solid | (cov <= 0.12)          # faint strokes and edges do not count
                ys, xs = np.nonzero(solid)
                out[name] = (solid, care, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        _GLYPHS = out
    return _GLYPHS


def _match(mask, box, tpl):
    """How well the gold blob in `box` fits one symbol -> (score 0..1, px per unit)."""
    solid, care, (tx0, ty0, tx1, ty1) = tpl
    bx0, by0, bx1, by1 = box
    sx, sy = (bx1 - bx0) / (tx1 - tx0), (by1 - by0) / (ty1 - ty0)
    if not 0.72 <= sx / sy <= 1.38:
        return 0.0, 0.0
    s = (sx + sy) / 2
    u = np.arange(64) + 0.5
    xs = np.floor((bx0 + bx1) / 2 + (u - (tx0 + tx1) / 2) * s).astype(int)
    ys = np.floor((by0 + by1) / 2 + (u - (ty0 + ty1) / 2) * s).astype(int)
    okx, oky = (xs >= 0) & (xs < mask.shape[1]), (ys >= 0) & (ys < mask.shape[0])
    samp = np.zeros((64, 64), dtype=bool)
    samp[np.ix_(oky, okx)] = mask[np.ix_(ys[oky], xs[okx])]
    union = int(((samp | solid) & care).sum())
    return (int((samp & solid).sum()) / union if union else 0.0), s


@dataclass
class Card:
    signal: str    # atas / bawah / kiri / kanan / tekan / tahan / lepas / hijau
    ready: bool    # True: warning phase (timer ring still full) - get ready, do not act yet
    left: float    # share of the timer ring that is still lit
    score: float


def find_card(frame):
    """The special-move card at the bottom of the stage (symbol in a timer ring)."""
    H, W = frame.shape[:2]
    y0, x0 = int(0.815 * H), int(0.24 * W)
    roi = frame[y0:int(0.985 * H), x0:int(0.76 * W)]
    m = near(roi, GOLD, (38, 40, 70))
    cols = np.nonzero(m.sum(0) >= 2)[0]
    if len(cols) < 0.008 * W:
        return None
    # the symbol is the left-most gold blob; the yellow label sits well to its right
    breaks = np.nonzero(np.diff(cols) > max(3, int(0.009 * W)))[0]
    cx0, cx1 = int(cols[0]), int(cols[breaks[0]] if len(breaks) else cols[-1]) + 1
    rows = np.nonzero(m[:, cx0:cx1].any(1))[0]
    ry0, ry1 = int(rows[0]), int(rows[-1]) + 1
    if not (0.012 * W <= cx1 - cx0 <= 0.06 * W and 0.012 * W <= ry1 - ry0 <= 0.06 * W):
        return None
    box = (cx0, ry0, cx1, ry1)
    best, score, s = None, 0.0, 0.0
    for name, tpl in _glyphs().items():
        sc, sc_s = _match(m, box, tpl)
        if sc > score:
            best, score, s = name, sc, sc_s
    if best is None or score < 0.5:
        return None
    tx0, ty0, tx1, ty1 = _glyphs()[best][2]
    cx = (cx0 + cx1) / 2 + (32 - (tx0 + tx1) / 2) * s
    cy = (ry0 + ry1) / 2 + (32 - (ty0 + ty1) / 2) * s
    ang = np.deg2rad(np.arange(0, 360, 5))
    rr = RING_R * s * np.linspace(0.84, 1.16, 7)
    X = np.rint(cx + np.outer(np.sin(ang), rr)).astype(int)
    Y = np.rint(cy - np.outer(np.cos(ang), rr)).astype(int)
    ok = (X >= 0) & (X < roi.shape[1]) & (Y >= 0) & (Y < roi.shape[0])
    lit = near(roi[np.clip(Y, 0, roi.shape[0] - 1), np.clip(X, 0, roi.shape[1] - 1)], RING_TEAL, 50) & ok
    left = float(lit.any(1).mean())
    return Card(best, left >= 0.93, left, score)


def find_keep_button(frame):
    """Cream "Simpan dalam peti" button -> (x, y) centre in stage px, or None."""
    H, W = frame.shape[:2]
    x0, y0 = int(W * 0.45), int(H * 0.78)
    a = frame[y0:, x0:].astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # the button is a gradient, a shade darker towards its lower edge (about 229, 195, 130)
    m = (r >= 222) & (g >= 186) & (g <= 242) & (b >= 120) & (b <= 212) \
        & (r - b >= 35) & (r - b <= 110) & (r >= g)
    rows = m.sum(axis=1)
    hit = np.flatnonzero(rows >= W * 0.05)
    if hit.size < H * 0.025:
        return None
    # the rows its label is on are mostly text: do not let them cut the button in two
    splits = np.split(hit, np.flatnonzero(np.diff(hit) > max(2, H // 90)) + 1)
    run = max(splits, key=len)
    band = m[run[0]:run[-1] + 1]
    cols = np.flatnonzero(band.mean(axis=0) >= 0.5)
    if cols.size < W * 0.06:
        return None
    csplits = np.split(cols, np.flatnonzero(np.diff(cols) > W * 0.03) + 1)
    crun = max(csplits, key=len)
    w, h = crun[-1] - crun[0] + 1, len(run)
    if w < W * 0.07 or h < H * 0.025 or h > H * 0.14 or w / h < 2.0:
        return None
    return x0 + (crun[0] + crun[-1]) / 2.0, y0 + (run[0] + run[-1]) / 2.0


def find_keep_giant(frame):
    """The catch card of a giant fish ("Pari Gergasi" in the Mekong): the fish is held up in the boat,
    its card is on the right, and "Simpan dalam peti" is a dark button in the bottom right corner
    -> that button's centre, or None. The cream button bottom left there is "Panggil pasukan gergasi"
    (it calls other players in) and is not the bot's to press; the card has no "Lepaskan"."""
    H, W = frame.shape[:2]
    k = W / REF_W
    sc, x, y = find_label(frame, "simpan_g", (1380 * k, 838 * k, 1612 * k, 888 * k), dark=False)
    if sc < 0.8:
        return None
    a = frame[int(y - 16 * k):int(y + 16 * k), int(x - 118 * k):int(x - 100 * k)].reshape(-1, 3).astype(np.int16)
    r, g, b = np.median(a, axis=0)                    # the button itself: dark green-grey
    return (x - 12 * k, y) if max(r, g, b) < 110 else None


def find_giant_call(frame):
    """A giant's catch card: the cream "Panggil pasukan gergasi" bottom left -> its centre, or None.
    That is what the game calls "Lepaskan" for a giant of the Mekong: the fish goes to the team that
    tags it and lets it go (see find_giant), for a wage. On the card of a protected one ("Tangkap &
    lepas": Patin Gergasi Mekong) it is the only answer."""
    H, W = frame.shape[:2]
    k = W / REF_W
    sc, x, y = find_label(frame, "panggil_g", (60 * k, 838 * k, 320 * k, 888 * k), dark=True)
    return (x, y) if sc >= 0.8 else None


GIANT_STEPS = (("panggil", "g_telefon"), ("basahkan", "g_siram"), ("timbang", "g_timbang"), ("tag", "g_tahan"),
               ("lepas", "g_selesai"))


def find_giant(frame):
    """The dialog "Panggilan Gergasi" (Mekong: a giant is handed to the tagging team) -> ui, or None.
    step: which of its five steps the gold button belongs to - panggil ("Telefon pasukan": one click),
    basahkan ("Siram air": click again and again, the fish must stay wet until the team is there),
    timbang ("Timbang": one click), tag ("Tahan untuk pasang tag": held down until the ring is full),
    lepas ("Selesai": one click; the wage is paid) - and go, that button. Both None while the button
    is dimmed (the game is busy with the step). close: the dialog's X."""
    H, W = frame.shape[:2]
    k = W / REF_W
    sc, x, y = find_label(frame, "panggilan", (540 * k, 240 * k, 760 * k, 380 * k), dark="sand")
    if sc < 0.8:
        return None
    ui = {"step": None, "go": None, "close": (1057 * k, y)}
    for step, name in GIANT_STEPS:                     # (the dialog grows with its steps: the button moves down)
        sc, bx, by = find_label(frame, name, (600 * k, y + 120 * k, 1020 * k, y + 330 * k), dark=True)
        if sc >= 0.8:
            ui["step"], ui["go"] = step, (bx, by)
            break
    return ui


def find_snag(frame):
    """Snagged line: a gold action button with the teal "Putuskan tali" button sitting on it.

    -> (x, y, narrow) for the gold button; narrow=False while it says "Kendurkan",
    True while it says "Sentap" (the label is shorter, so the button shrinks to the
    width of the teal one).
    """
    H, W = frame.shape[:2]
    x0, y0 = int(0.45 * W), int(0.72 * H)
    a = frame[y0:, x0:int(0.85 * W)].astype(np.int16)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    boxes = []
    for m in ((R > 235) & (G > 170) & (G < 235) & (B < 130) & (R - B > 120),          # gold
              (abs(R - 45) < 40) & (abs(G - 185) < 45) & (abs(B - 168) < 45) & (G - R > 90)):   # teal
        rows = np.flatnonzero(m.sum(1) >= 0.03 * W)
        cols = np.flatnonzero(m.sum(0) >= 0.012 * W)
        if rows.size < 0.012 * W or cols.size < 0.04 * W:
            return None
        boxes.append((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))
    (gx0, gy0, gx1, gy1), (tx0, ty0, tx1, ty1) = boxes
    gw, tw = gx1 - gx0, tx1 - tx0
    stacked = 0 <= gy0 - ty1 <= 0.03 * W and abs((gx0 + gx1) - (tx0 + tx1)) <= 0.02 * W
    if not stacked or not 0.85 <= gw / tw <= 1.6 or gw > 0.2 * W or gy1 - gy0 > 0.06 * W:
        return None
    return x0 + (gx0 + gx1) / 2.0, y0 + (gy0 + gy1) / 2.0, gw / tw < 1.17


def button_sig(frame, xy):
    """Coarse fingerprint of a button's label, to tell "same button" from "another one"."""
    H, W = frame.shape[:2]
    x, y = xy
    hw, hh = max(12, int(0.09 * W)), max(3, int(0.015 * W))
    patch = frame[max(0, int(y) - hh):int(y) + hh, max(0, int(x) - hw):int(x) + hw].mean(axis=2)
    if patch.shape[0] < 6 or patch.shape[1] < 24:
        return None
    ys = np.linspace(0, patch.shape[0], 7).astype(int)
    xs = np.linspace(0, patch.shape[1], 25).astype(int)
    return tuple(int(patch[ys[i]:ys[i + 1], xs[j]:xs[j + 1]].mean()) for i in range(6) for j in range(24))


# ------------------------------------------------ away from the rod: port run
REF_W = 1620                 # stage width the label shapes in labels.npz were cut at
DARK_BTN = (35, 75, 62)      # dark buttons of the full-basket card and the setup panel
PICK = (70, 213, 195)        # outline of the chosen technique tile / bait chip
MINIMAP = (0.925, 0.180)     # sea map: the small map, top right (stage fractions)
TAB_X = {"jual": 0.2969, "minyak": 0.3410, "umpan": 0.3907}   # port panel tabs
LEAVE_X = 0.6929             # port panel: the "Belayar" button
PORT_QUICK = (0.384, 0.963)  # big map: the "Pelabuhan Kuala Pusaka" shortcut in its bottom row
LABEL_DARK = ("labuh", "memancing_s", "unjam_sel", "sambung_w", "jom2",
              "belayar_ke", "masuk", "pancing", "jual", "isi", "mula", "lepaskan", "dinar",
              "potong", "tahan", "teruskan", "sambung", "sambung0", "jom", "pergi", "turun", "sambar", "kejar", "siap",
              "teruskan2")   # brown text on gold / cream
# baits the bot knows by name: "<key>2" = chip on the setup panel's bait list, "<key>3" = card in the port's shop
BAIT_KEYS = ("udang_hidup", "udang_kecil", "sotong", "kembung", "tamban", "cacing", "kelapa", "ara", "ketam", "kepala",
             "roti")
# a bait's chip on the setup panel: "<key>2" (and the old "<key>") at home, "<key>2a" / "<key>2b" under the
# name it carries in another world (Udang Sungai, Cacing Tanah, Hati Ayam, Buah Ara Hutan / Buah Hutan,
# Ikan Riel Hidup, Doh Roti - see WORLDS.md)
BAIT_CHIPS = ("2", "", "2a", "2b")
BAIT_FIT = 0.95              # soft fit (see find_label): the right name scores 1.0, another bait at most 0.9
SESSION_BTN = (240, 199, 127)  # "Sambung pancing" on the session card: between the gold and the cream above
BACK_ARROW = (0.026, 0.046)  # fishing screen: the arrow top left that opens the session card
TACKLE = (0.109, 0.923)      # fishing screen: the tackle card bottom left (rod, bait) - it opens the setup panel
# fishing spots the bot knows by name: "spot_<key>" = the name in the sea map's header, top left, in yellow
SPOT_KEYS = ("laut_dalam", "pulau_pusaka", "unjam_tok_wan", "terumbu_pusaka", "kelong_pak_mail",
             "muara_kuala_pusaka", "sungai_pusaka", "pantai_pasir", "hutan_bakau")
SPOT_HEAD = (38, 32, 62)     # where that name starts and its rows, in px of a REF_W wide stage
# fishing techniques the bot knows: "tech_<key>" = the tackle card's caption on the fishing screen,
# "<key>2" = the tile on the setup panel
TECH_KEYS = ("dasar", "jigging", "tunda", "pelampung", "apollo", "lontar")
TECH_CAPTION = (100, 786, 345, 838)   # where that caption can sit, in px of a REF_W wide stage
TECH_TITLE = (76, 838, 240, 868)      # another world's tackle card: its title (see find_tech)
HINT_PILL = (560, 854, 1300, 890)     # ... and the hint pill at the bottom of that screen (see find_hint)
ACTION_BTN = (0.926, 0.918, 0.985, 0.966)   # the big button bottom right: its plain part, right of the icon
ACTION_RGB = {"gulung": (165, 236, 215), "lontar": (255, 215, 141), "sentap": (255, 160, 121)}
JIG_BAR = (0.370, 0.878, 0.624, 0.918)      # Jigging: the rhythm bar under the reel
RING_NOW = (157, 250, 203)   # Pelampung: the shrinking ring while it fits the dotted circle - strike now
RING_WAIT = (253, 179, 115)  # ... and while it is still too big, or already too small
AIM_GOOD = (117, 230, 132)   # Lontar: the aim ring while it sits on the fish structure (roots, poles, rocks)
AIM_FAR = (233, 212, 110)    # ... and anywhere else
HOLD_FILL = (155, 201, 169)  # "Tahan untuk lepaskan": the button turns this green from the left while it is held
PULSE = (1.0, 0.98, 1.02, 0.96, 1.04)   # the sea map's gold button breathes: try these sizes
SMALL = (0.85, 0.83, 0.87)              # the same words on a dialog button are set smaller
_LABELS = None


def _gold(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (R > 235) & (G > 175) & (G < 232) & (B < 125) & (R - B > 125)


def _teal(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (abs(R - 45) < 30) & (abs(G - 185) < 35) & (abs(B - 168) < 35) & (G - R > 100)


def _cream(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (R >= 222) & (G >= 186) & (G <= 242) & (B >= 132) & (B <= 212) & (R - B >= 35) & (R - B <= 100) & (R >= G)


def _dim_start(a):   # "Mula memancing" dimmed (no bait to fish with): the cream button, half see-through on the panel
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (abs(R - 121) < 15) & (abs(G - 125) < 15) & (abs(B - 93) < 15)


def _dark(a):
    return near(a, DARK_BTN, 4)


def _runs(v, gap):
    idx = np.flatnonzero(v)
    if idx.size == 0:
        return []
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > gap) + 1)
    return [(int(p[0]), int(p[-1]) + 1) for p in parts]


def _cut(m, gap, depth, ox, oy, rows):
    if depth == 0:
        return [(ox, oy, ox + m.shape[1], oy + m.shape[0])]
    out = []
    for a, b in _runs(m.any(1 if rows else 0), gap):
        out += _cut(m[a:b] if rows else m[:, a:b], gap, depth - 1,
                    ox if rows else ox + a, oy + a if rows else oy, not rows)
    return out


def _boxes(frame, mask, roi, min_w, min_h, min_fill):
    """Rectangular blobs of a colour inside roi (stage fractions) -> [(x0, y0, x1, y1, fill)] in stage px.
    min_w / min_h are fractions of the stage width / height."""
    H, W = frame.shape[:2]
    X0, Y0, X1, Y1 = int(roi[0] * W), int(roi[1] * H), int(roi[2] * W), int(roi[3] * H)
    if X1 <= X0 or Y1 <= Y0:
        return []
    m = mask(frame[Y0:Y1, X0:X1].astype(np.int16))
    out = []
    for x0, y0, x1, y1 in _cut(m, max(2, W // 400), 4, 0, 0, True):
        if x1 - x0 >= min_w * W and y1 - y0 >= min_h * H:
            fill = float(m[y0:y1, x0:x1].mean())
            if fill >= min_fill:
                out.append((X0 + x0, Y0 + y0, X0 + x1, Y0 + y1, fill))
    return out


def _mid(b):
    return (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0


def _labels():
    global _LABELS
    if _LABELS is None:
        with np.load(Path(__file__).with_name("labels.npz")) as z:
            _LABELS = {n: z[n].astype(np.float32) for n in z.files}
    return _LABELS


def find_label(frame, name, box, sizes=(1.0,), dark=None, soft=False):
    """Look for one known piece of text (see labels.npz) inside box (stage px).
    -> (score 0..1, x, y): how well the best place fits and its centre in stage px.
    sizes: text sizes to try, relative to the size the shape was cut at.
    dark: the text is brown on a light button (True), white (False) or the yellow of the sea map's
    header ("yellow"); None = as it was cut.
    soft: for text that is not always drawn on whole pixels (a chip in a row of chips starts
    wherever the one before it ends, so its letters come out a shade different each time): the
    right words then score 1.0 wherever they sit and other words stay below 0.9, where the plain
    score has them at 0.7 and 0.66."""
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = (int(max(0, v)) for v in box[:4])
    crop = frame[y0:min(H, y1), x0:min(W, x1)]
    best = (0.0, 0.0, 0.0)
    if crop.size:
        for size in sizes:
            got = _fit(crop, name, REF_W / W / size, name in LABEL_DARK if dark is None else dark, soft)
            if got[0] > best[0]:
                best = (got[0], x0 + got[1], y0 + got[2])
            if best[0] >= 0.9:
                break
    return best


def _fit(crop, name, k, dark, soft=False):
    """find_label for one size: the crop is scaled by k first -> (score, x, y) within the crop."""
    if abs(k - 1) > 0.01:                             # shapes were cut at REF_W: bring the crop to that scale
        from PIL import Image
        crop = np.asarray(Image.fromarray(crop).resize(
            (max(1, round(crop.shape[1] * k)), max(1, round(crop.shape[0] * k))), Image.BILINEAR))
    a = crop.astype(np.int16)
    if dark == "yellow":
        m = (a[..., 0] > 220) & (a[..., 1] > 180) & (a[..., 2] < 125) & (a[..., 0] - a[..., 2] > 125)
    elif dark == "pale":                               # the guide card of an expedition boat: grey-white on dark
        m = a.min(axis=-1) > 150
    elif dark == "bright":                             # white text that dims with its card (an expedition's tackle card)
        v = a.min(axis=-1)
        m = v > 0.75 * max(150, int(v.max()))
    elif dark == "sand":                               # the highlighted words of an expedition's hint pill
        m = (a[..., 0] > 225) & (a[..., 1] > 190) & (a[..., 2] > 120) & (a[..., 2] < 200) & (a[..., 0] - a[..., 2] > 60)
    elif dark == "mint":
        g = a[..., 1]                                  # the card dims while a strike prompt is up
        m = (g > 0.8 * max(150, int(g.max()))) & (a[..., 2] > 0.6 * g) & (g - a[..., 0] > 30)
    else:
        m = ((a[..., 0] < 150) & (a[..., 2] < 90)) if dark else (a.min(axis=-1) > 185)
    tpl = _labels()[name]
    th, tw = tpl.shape
    mh, mw = m.shape
    if mh < th or mw < tw:
        return 0.0, 0.0, 0.0
    m = m.astype(np.float32)

    def overlap(a, b):                                # at every place of b in a: how many of b's pixels fall on a's
        return np.fft.irfft2(np.fft.rfft2(a) * np.fft.rfft2(b[::-1, ::-1], s=(mh, mw)), s=(mh, mw))[th - 1:, tw - 1:]

    c = np.zeros((mh + 1, mw + 1), dtype=np.float32)
    c[1:, 1:] = m.cumsum(0).cumsum(1)
    win = c[th:, tw:] - c[:-th, tw:] - c[th:, :-tw] + c[:-th, :-tw]
    if not soft:
        inter = overlap(m, tpl)
        score = inter / (tpl.sum() + win - inter + 1e-6)
    else:
        # The same words drawn half a pixel further left or right: a pixel counts when it has a
        # partner on itself or on the one next to it, tried towards the left and towards the right.
        score = None
        for left in (True, False):
            def spread(v, to_left):
                o = v.copy()
                if to_left:
                    o[:, :-1] = np.maximum(o[:, :-1], v[:, 1:])
                else:
                    o[:, 1:] = np.maximum(o[:, 1:], v[:, :-1])
                return o
            s = (overlap(spread(m, left), tpl) + overlap(m, spread(tpl, not left))) / (tpl.sum() + win + 1e-6)
            score = s if score is None else np.maximum(score, s)
    yy, xx = divmod(int(score.argmax()), score.shape[1])
    return float(score[yy, xx]), (xx + tw / 2) / k, (yy + th / 2) / k


def find_spot(frame):
    """Sea map: the fishing spot its header names -> a key of SPOT_KEYS, or None (the port, open
    water, a spot the bot has no name for). The name always starts at the same place, so each
    one is looked for only there: "Kuala Pusaka" is also how the port's name ends."""
    H, W = frame.shape[:2]
    k = W / REF_W
    got = []
    for key in SPOT_KEYS:
        tw = _labels()["spot_" + key].shape[1]
        box = (SPOT_HEAD[0] * k, SPOT_HEAD[1] * k, (SPOT_HEAD[0] + tw + 12) * k, SPOT_HEAD[2] * k)
        got.append((find_label(frame, "spot_" + key, box, dark="yellow")[0], key))
    got.sort(reverse=True)
    # at the size the names were cut at the right one scores 1.0 and "Laut lepas" (open water) 0.57
    # as Laut Dalam; a stage of another size blurs that to 0.7 - 0.8 against 0.45
    need = 0.8 if abs(k - 1) < 0.01 else 0.62
    return got[0][1] if got[0][0] >= need and got[0][0] - got[1][0] >= 0.15 else None


def find_tech(frame):
    """Fishing screen: the technique its tackle card (bottom left) names -> a key of TECH_KEYS, or None.
    The caption is one line of small capitals above the rod's name ("JIGGING", "TUNDA (TROLLING)")."""
    k = frame.shape[1] / REF_W
    box = tuple(v * k for v in TECH_CAPTION)
    got = sorted(((find_label(frame, "tech_" + key, box, dark="mint")[0], key) for key in TECH_KEYS), reverse=True)
    need = 0.72 if abs(k - 1) < 0.01 else 0.6
    if got[0][0] >= need and got[0][0] - got[1][0] >= 0.15:
        return got[0][1]
    # the other worlds (Kenyir, the rivers): no caption, the card's title is the technique ("Pelampung")
    box = tuple(v * k for v in TECH_TITLE)
    got = sorted(((find_label(frame, "tech2_" + key, box, dark="bright")[0], key)      # (the card dims while a bite is on)
                  for key in ("dasar", "pelampung", "lontar")), reverse=True)
    return got[0][1] if got[0][0] >= 0.72 and got[0][0] - got[1][0] >= 0.15 else None


def find_hint(frame):
    """The hint pill at the bottom of another world's fishing screen -> "cast" ("Ketik untuk lontar
    pelampung": the float is in), "side" ("Pelampung bergerak ke tepi...": a prawn carries the float
    off sideways - strike a moment later), or None."""
    k = frame.shape[1] / REF_W
    box = tuple(v * k for v in HINT_PILL)
    if find_label(frame, "h_ketik", box)[0] >= 0.85:
        return "cast"
    if find_label(frame, "h_tepi", box, dark="sand")[0] >= 0.85:
        return "side"
    return None


# Abang Jo's line, top left: its first row of text, without and with the lure's little window above it
LURE_TIP = ((60, 116, 480, 150), (60, 432, 480, 466))


def find_follow(frame):
    """Lontar: the hint pill while a fish swims after the lure, "Ikan mengekor! Gaya kau: <style>" ->
    what the game takes the reeling of the last two seconds for: "laju" (Karau laju: Space held nearly
    all the time), "sentak" (Sentak-sentak: taps), "perlahan" (Karau perlahan: held part of the time),
    "diam" (Umpan diam: not reeled at all), "?" (not read). None = no fish is following.
    The pill is as wide as its words and sits in the middle, so the words start on any fraction of a
    pixel: read the tolerant way (_shop_word; over 73 recorded frames the right words scored 1.00
    soft, others 0.82 at most)."""
    k = frame.shape[1] / REF_W
    box = tuple(v * k for v in HINT_PILL)
    if _shop_word(frame, "ekor", box, False, floor=0.6) is None:
        return None
    for style in ("sentak", "diam", "perlahan"):
        if _shop_word(frame, "gaya_" + style, box, "sand", floor=0.6) is not None:
            return style
    return "laju" if _shop_word(frame, "gaya_karau", box, "sand", floor=0.6) is not None else "?"


LURE_NAME = (100, 868, 300, 890)      # the lure's name: the third line of the tackle card (Lontar)


def find_lure(frame):
    """Lontar: the lure the tackle card names -> "katak" (Katak Tiruan, the frog: the game judges it by a
    rule of its own, see bot.Bot._lure) or None (a minnow or a spoon; the popper has not been seen yet)."""
    k = frame.shape[1] / REF_W
    box = tuple(v * k for v in LURE_NAME)
    return "katak" if _shop_word(frame, "lure_katak", box, "pale", floor=0.6) is not None else None


def find_lure_tip(frame):
    """Lontar: Abang Jo's line after a fish turned away from the lure names what it wanted, "<fish> suka
    sentak-sentak, berhenti sekejap." / "... suka karau laju tanpa henti." -> "sentak", "laju" or None."""
    k = frame.shape[1] / REF_W
    for strip in LURE_TIP:
        box = tuple(v * k for v in strip)
        for style in ("sentak", "laju"):
            if _shop_word(frame, "tip_" + style, box, False, floor=0.6) is not None:
                return style
    return None


def find_action(frame):
    """The big button bottom right of the fishing screen, told by its colour -> "gulung" (reel: a
    fight, or fish on the Apollo hooks), "lontar" (Pelampung: cast), "sentap" (Pelampung: the float
    went under), or None."""
    H, W = frame.shape[:2]
    a = frame[int(ACTION_BTN[1] * H):int(ACTION_BTN[3] * H), int(ACTION_BTN[0] * W):int(ACTION_BTN[2] * W)]
    a = a.reshape(-1, 3).astype(np.int16)
    lit = a[a.max(axis=1) > 150]                      # the word on it is dark
    if len(lit) < 0.6 * len(a):
        return None
    c = np.median(lit, axis=0)
    for name, rgb in ACTION_RGB.items():
        if np.abs(c - np.array(rgb)).max() <= 26:
            return name
    return None


def find_jig(frame):
    """Jigging: the rhythm bar -> (cursor x or None, green zone left, right) in stage px, or None.
    A yellow cursor sweeps the bar from left to right about once every 1.25 s; a tap while it is
    inside the green zone is "on the beat"."""
    H, W = frame.shape[:2]
    x0, y0 = int(JIG_BAR[0] * W), int(JIG_BAR[1] * H)
    a = frame[y0:int(JIG_BAR[3] * H), x0:int(JIG_BAR[2] * W)].astype(np.int16)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    need = max(3, int(0.22 * a.shape[0]))
    green = np.flatnonzero(((R < 90) & (G > 110) & (B < 140) & (G - R > 50)).sum(0) >= need)
    if green.size < 0.02 * W or not 0.02 * W <= green[-1] - green[0] <= 0.14 * W:
        return None
    cur = np.flatnonzero(((R > 225) & (G > 180) & (B < 130)).sum(0) >= need)
    return (x0 + float(cur.mean()) if cur.size else None), x0 + int(green[0]), x0 + int(green[-1])


def find_ring(frame):
    """Pelampung: the ring that shrinks around the middle of the stage once the float goes under
    -> "now" while it fits the dotted circle (mint green: strike), "wait" before and after
    (orange), or None when there is no ring."""
    H, W = frame.shape[:2]
    r = int(0.068 * W)
    a = frame[H // 2 - r:H // 2 + r, W // 2 - r:W // 2 + r]
    k2 = (W / REF_W) ** 2
    if int(near(a, RING_NOW, 22).sum()) >= 300 * k2:
        return "now"
    return "wait" if int(near(a, RING_WAIT, 22).sum()) >= 150 * k2 else None


def find_aim(frame):
    """Lontar: the ring that shows where the lure will land while the mouse is dragged back
    -> ((x, y), "good" | "far") or None; "good" (green) = on the structure the fish hide in."""
    H, W = frame.shape[:2]
    y0 = int(0.12 * H)
    a = frame[y0:int(0.66 * H)]
    k = W / REF_W
    for kind, rgb in (("good", AIM_GOOD), ("far", AIM_FAR)):
        m = near(a, rgb, 28)
        if int(m.sum()) < 1200 * k * k:
            continue
        ys, xs = np.nonzero(m)
        x, y = float(np.median(xs)), float(np.median(ys))
        on = (np.abs(xs - x) <= 0.06 * W) & (np.abs(ys - y) <= 0.06 * W)      # the ring itself, not a stray patch
        if int(on.sum()) >= 1200 * k * k:
            return (x, y0 + y), kind
    return None


def find_grab(frame):
    """Tunda: the gold button that comes up while the boat trolls -> ((x, y), kind) or None;
    kind "sambar" = "SAMBAR JORAN!" (the reel screams: a fish took the lure), "kejar" = "Kejar
    burung!" (turn the boat towards the birds)."""
    for g in _boxes(frame, _gold, (0.45, 0.80, 0.80, 0.94), 0.09, 0.045, 0.5):
        for kind in ("sambar", "kejar"):
            if find_label(frame, kind, g)[0] >= 0.7:
                return _mid(g), kind
    return None


def find_multi(frame):
    """Apollo: the "N ekor naik serentak" list after the fight - a row per fish with a button that
    says where it goes (gold "Peti" = into the chest, the default; a click turns it into a teal
    "Lepas" = let go) and a cream "Siap" underneath that settles it.
    -> {"done": (x, y) of Siap, "peti": [(x, y) of every row still on "Peti", top first]} or None."""
    H, W = frame.shape[:2]
    for c in _boxes(frame, _cream, (0.70, 0.35, 0.90, 0.95), 0.03, 0.035, 0.5):
        if c[2] - c[0] <= 0.08 * W and find_label(frame, "siap", c)[0] >= 0.7:
            peti = _boxes(frame, _gold, (0.88, 0.25, 0.99, c[1] / H), 0.02, 0.025, 0.5)
            return {"done": _mid(c), "peti": [_mid(b) for b in sorted(peti, key=lambda b: b[1])]}
    return None


def _picked(frame, xy, half_w, half_h):
    """True when the tile / chip around xy carries the teal "chosen" outline."""
    W = frame.shape[1]
    x, y = int(xy[0]), int(xy[1])
    a = frame[max(0, y - half_h):y + half_h, max(0, x - half_w):x + half_w]
    return int(near(a, PICK, 26).sum()) >= 0.03 * W


def _lit(frame, xy, half_w, half_h):
    """True when the tile / chip around xy is the chosen one in the wide setup panel:
    its background is lit teal (about 37, 98, 86), the others stay dark green (37, 71, 62; 43, 81, 70
    under the mouse). The red of both wanders (55, 101, 90 and 46, 73, 64 on 2026-12-16, sample
    w_mekong_setup3), so it is mostly the green that tells them apart."""
    x, y = int(xy[0]), int(xy[1])
    a = frame[max(0, y - half_h):y + half_h, max(0, x - half_w):x + half_w].astype(np.int16).reshape(-1, 3)
    a = a[a.max(axis=1) < 150]                        # leave the white text out
    if len(a) < 20:
        return False
    r, g, _ = np.median(a, axis=0)
    return bool(g >= 88 and g - r >= 40)


def _starts_word(frame, name, x, y):
    """True when nothing is written right before the label found at (x, y): a short name ("Roti")
    also fits in the middle of a longer one ("Sotong Potong")."""
    k = frame.shape[1] / REF_W
    th, tw = _labels()[name].shape
    x0 = int(round(x - tw / 2 * k))
    strip = frame[max(0, int(y - th / 2 * k)):int(y + th / 2 * k) + 1, max(0, x0 - int(round(6 * k))):max(0, x0 - 1)]
    return not bool((strip.min(axis=-1) > 185).any())


def _setup_wide(frame, c, baits=None):
    """The wide "Sedia memancing" panel; c is its cream "Mula memancing" button.

    Everything sits at a fixed distance above the footer: two rows of technique tiles,
    then on the left the bait list - a few rows of chips in a box that scrolls, so a bait
    further down ("Kepala Ayam") only shows after the list is wheeled down.
    ui["list"] is where to put the mouse for that."""
    H, W = frame.shape[:2]
    top = c[1]
    ui = {"start": _mid(c), "tile": None, "tile_on": False, "bait": {}, "bait_on": None,
          "list": (0.468 * W, top - 0.105 * H)}
    # left end of the footer: "Tutup" at home; in another world "Balik ke darat" (to the town) or, in
    # Semporna, "Kembali ke bot" (to the boat view)
    for key, name in (("close", "tutup2"), ("ashore", "balik_darat"), ("toboat", "kembali_bot")):
        sc, x, y = find_label(frame, name, (0.24 * W, c[1], 0.36 * W, c[3]))
        if sc >= 0.7:
            ui[key] = (x, y)
            break
    # Kenyir: the teal "Kemudi bot" in the panel's header (elsewhere the rod's name stands there)
    drive = _boxes(frame, _teal, (0.60, top / H - 0.40, 0.76, top / H - 0.30), 0.04, 0.025, 0.6)
    if drive:
        ui["drive"] = _mid(drive[0])
    # every technique tile whose name is in white: a locked one ("260 Dinar", "Perlu bot", "Tak sesuai
    # di sini") is greyed out and so not found
    ui["tiles"] = {}
    for key in TECH_KEYS:
        sc, x, y = find_label(frame, key + "2", (0.24 * W, top - 0.36 * H, 0.76 * W, top - 0.20 * H))
        if sc >= 0.7:
            ui["tiles"][key] = (x, y)
            if _lit(frame, (x, y), int(0.012 * W), int(0.008 * H)):
                ui["tile_pick"] = key
    if "dasar" in ui["tiles"]:
        ui["tile"], ui["tile_on"] = ui["tiles"]["dasar"], ui.get("tile_pick") == "dasar"
    # (a panel with one row of tiles - the other worlds - starts its bait list higher up)
    box = (0.245 * W, top - (0.197 if len(ui["tiles"]) > 5 else 0.225) * H, 0.478 * W, top - 0.012 * H)
    for name in baits or BAIT_KEYS:
        for sc, x, y, n in sorted((find_label(frame, n, box, soft=True) + (n,)
                                   for n in (name + s for s in BAIT_CHIPS) if n in _labels()), reverse=True):
            if sc >= BAIT_FIT and _starts_word(frame, n, x, y):
                ui["bait"][name] = (x, y)
                if _lit(frame, (x, y), int(0.03 * W), int(0.01 * H)):
                    ui["bait_on"] = name
                break
    return ui


def find_keep_small(frame):
    """Catch card of a small fish: the game suggests letting it go, so "Lepaskan" (bottom left)
    is the cream button and "Simpan dalam peti" (bottom right) a dark one.
    -> ((x, y) of Simpan dalam peti, (x, y) of Lepaskan) in stage px, or None."""
    keep = [b for b in _boxes(frame, _dark, (0.78, 0.86, 1.0, 1.0), 0.08, 0.03, 0.5)
            if find_label(frame, "simpan", b)[0] >= 0.7]
    if not keep:
        return None
    free = [b for b in _boxes(frame, _cream, (0.0, 0.86, 0.22, 1.0), 0.05, 0.03, 0.6)
            if find_label(frame, "lepaskan", b)[0] >= 0.7]
    if not free:
        return None
    return _mid(keep[0]), _mid(free[0])


def find_release_only(frame):
    """Catch card of a fish that may not be kept ("Tangkap & lepas" - a protected kind): there is
    no "Simpan dalam peti" at all, only the cream "Lepaskan" bottom left (next to "Simpan gambar").
    -> (x, y) of Lepaskan in stage px, or None. Call it after the cards with a Simpan button."""
    for b in _boxes(frame, _cream, (0.0, 0.86, 0.22, 1.0), 0.05, 0.03, 0.6):
        if find_label(frame, "lepaskan", b)[0] >= 0.7:
            return _mid(b)
    return None


def _cream_or_fill(a):
    return _cream(a) | near(a, HOLD_FILL, 14)


PROTECTED_STEPS = (("cut", "potong"), ("hold", "tahan"), ("done", "teruskan"))


def find_protected(frame):
    """A protected animal on the hook (a turtle, say). The rod and the gauges are gone, the animal is
    shown in the water, and a small "Spesies dilindungi" panel on the right asks for one step at a
    time with a single cream button: "Potong tali" (click), then "Tahan untuk lepaskan" (keep the
    mouse button down until the button has filled up green). After that the game thanks you with a
    "... selamat" card, bottom right, that closes with "Teruskan".
    -> (step, (x, y)): "cut" / "hold" / "done" and that button's centre in stage px, or None."""
    for b in _boxes(frame, _cream_or_fill, (0.74, 0.30, 1.0, 1.0), 0.07, 0.03, 0.6):
        for step, name in PROTECTED_STEPS:
            if find_label(frame, name, b)[0] >= 0.7:
                return step, _mid(b)
    return None


def value_glyphs(frame):
    """The number in front of "Dinar" on the catch card ("Jual di pelabuhan lebih kurang ... 18 Dinar")
    -> its characters as bool masks, left to right (thousands commas left out), or None when the
    card's price line is not on screen."""
    H, W = frame.shape[:2]
    k = REF_W / W
    sc, x, y = find_label(frame, "dinar", (0.70 * W, 0.22 * H, W, 0.75 * H))
    if sc < 0.75:
        return None
    th, tw = _labels()["dinar"].shape
    left = x - tw / 2 / k                              # where the word "Dinar" starts
    y0, y1 = int(round(y - (th / 2 + 4) / k)), int(round(y + (th / 2 + 5) / k))
    crop = frame[max(0, y0):y1, max(0, int(left - 90 / k)):int(round(left - 2 / k))]
    if abs(k - 1) > 0.01:
        from PIL import Image
        crop = np.asarray(Image.fromarray(crop).resize(
            (max(1, round(crop.shape[1] * k)), max(1, round(crop.shape[0] * k))), Image.BILINEAR))
    a = crop.astype(np.int16)
    m = (a[..., 0] < 150) & (a[..., 2] < 90)           # the brown text; the grey coin in front is not
    out, right = [], None
    for c0, c1 in reversed(_runs(m.any(0), 1)):
        if right is not None and right - c1 > 7:       # a wide gap: that was the whole number
            break
        right = c0
        rows = np.flatnonzero(m[:, c0:c1].any(1))
        g = m[rows[0]:rows[-1] + 1, c0:c1]
        if g.shape[0] >= 7:                            # digits are 9-10 px tall; a comma is a speck
            out.append(g)
    return out[::-1] or None


def read_value(frame):
    """Catch card -> (value in Dinar or None, number of digits or 0).
    The value is None when a digit could not be told apart; the digit count still says how big it is."""
    glyphs = value_glyphs(frame)
    if not glyphs or len(glyphs) > 7:
        return None, 0
    L = _labels()
    text = ""
    for g in glyphs:
        best, score = "?", 0.6
        for d in "0123456789":
            t = L.get("d" + d)
            if t is None:
                continue
            t = t > 0.5
            h, w = max(g.shape[0], t.shape[0]), max(g.shape[1], t.shape[1])
            if abs(g.shape[0] - t.shape[0]) > 2 or abs(g.shape[1] - t.shape[1]) > 2:
                continue
            A, B = np.zeros((h, w), bool), np.zeros((h, w), bool)
            A[:g.shape[0], :g.shape[1]] = g
            B[:t.shape[0], :t.shape[1]] = t
            s = (A & B).sum() / max(1, (A | B).sum())
            if s > score:
                best, score = d, s
        text += best
    return (None if "?" in text else int(text)), len(text)


def find_release_button(frame):
    """The plain "Lepaskan" button, bottom left of an ordinary catch card -> (x, y) or None."""
    for b in _boxes(frame, _dark, (0.0, 0.86, 0.22, 1.0), 0.05, 0.03, 0.5):
        if "lepaskan2" in _labels() and find_label(frame, "lepaskan2", b)[0] >= 0.7:
            return _mid(b)
    return None


def find_full_card(frame):
    """The "Peti ais penuh" card (basket full) -> {"port": centre of its "Ke pelabuhan" button,
    "release": centre of its "Lepaskan <fish>" button, or None if that word is not read}, or None.

    The card has two dark footer buttons side by side ("Lepaskan ..." and "Ke pelabuhan")
    under a column of small "Ganti" buttons. The game lights up one answer: the cheapest fish's
    "Ganti" when the new fish is worth more than that one, otherwise "Lepaskan" - a cream button
    then (read from the game's script; that look has not been seen, so there the word must be read)."""
    H, W = frame.shape[:2]
    where = (0.55, 0.55, 1.0, 0.85)
    foot = sorted(b for b in _boxes(frame, _dark, where, 0.06, 0.045, 0.7) if b[3] - b[1] <= 0.10 * H)
    lit = False
    if len(foot) == 1:
        left = [c for c in _boxes(frame, _cream, where, 0.06, 0.045, 0.7)
                if c[3] - c[1] <= 0.10 * H and c[2] <= foot[0][0]]
        if len(left) == 1:
            foot, lit = left + foot, True
    if len(foot) != 2:
        return None
    a, b = foot
    if abs(a[1] - b[1]) > 4 or abs(a[3] - b[3]) > 4 or not 0 < b[0] - a[2] <= 0.02 * W:
        return None
    small = _boxes(frame, lambda p: _dark(p) | _cream(p), (0.55, 0.15, 1.0, a[1] / H), 0.03, 0.03, 0.7)
    small = [g for g in small if g[2] - g[0] <= 0.07 * W and g[3] - g[1] <= 0.07 * H]
    if len(small) < 2:
        return None
    # the left button names the fish ("Lepaskan Ikan Aruan Tasik", wrapped as it fits): only its first word is read
    name = "lepaskan" if lit else "lepaskan2"          # dark letters on the cream button, white ones on the dark
    word = name in _labels() and find_label(frame, name, a[:4])[0] >= 0.7
    if lit and not word:
        return None
    return {"port": _mid(b), "release": _mid(a) if word else None}


def find_scene(frame, baits=None):
    """Screens between two fishing sessions -> (state, ui) or None. ui holds click points in stage px.

    SETUP   "Nak pancing macam mana?" / "Sedia memancing" panel: start, tile (+tile_on), bait {name: xy},
            bait_on, and in the wide layout list (mouse point for scrolling the bait list)
    PORT    port panel: tab, jual_tab, minyak_tab, leave, and sell / fill when that gold button shows;
            list (mouse point for the wheel) when the panel's list has a scroll bar
    BIGMAP  the big sea map: close, port (shortcut button to the fish market), size (stage w, h)
    DIALOG  "Peti penuh" on the sea map: sail;  or "Minyak habis" (out of fuel, towed): tow=True, close
    SEA     sea map: spot (the fishing spot the header names, a key of SPOT_KEYS, or None);
            go + label ("masuk" / "pancing") when the gold button bottom right is one of those,
            sailing (the "Berhenti" button is up), map (the small map to click)
    LEAVE   session card over the fishing screen: back ("Balik ke laut"), stay ("Sambung pancing")
    In the wide SETUP layout also close ("Tutup").
    """
    H, W = frame.shape[:2]
    # ---- setup panel: cream start button with dark buttons to its right
    for c in _boxes(frame, _cream, (0.25, 0.84, 0.70, 0.97), 0.10, 0.035, 0.6):
        if not _boxes(frame, _dark, (c[2] / W, c[1] / H - 0.01, 0.75, c[3] / H + 0.01), 0.03, 0.035, 0.7):
            continue
        ui = {"start": _mid(c), "tile": None, "tile_on": False, "bait": {}, "bait_on": None}
        sc, x, y = find_label(frame, "dasar", (0.28 * W, 0.12 * H, 0.72 * W, 0.40 * H))
        if sc >= 0.7:
            ui["tile"] = (x, y)
            ui["tile_on"] = _picked(frame, (x, y), int(0.055 * W), int(0.06 * H))
        for name in ("kembung", "kepala"):
            sc, x, y = find_label(frame, name, (0.28 * W, 0.66 * H, 0.72 * W, 0.88 * H))
            if sc >= 0.7:
                ui["bait"][name] = (x, y)
                if _picked(frame, (x, y), int(0.075 * W), int(0.028 * H)):
                    ui["bait_on"] = name
        return "SETUP", ui
    # ---- the same panel in its wide layout: the start button sits at the right end of the footer
    for c in _boxes(frame, _cream, (0.25, 0.55, 0.80, 0.97), 0.10, 0.035, 0.6):
        if find_label(frame, "mula", c)[0] >= 0.7:
            return "SETUP", _setup_wide(frame, c, baits)
    # ... and with nothing in stock that the technique takes here ("Tiada umpan sesuai. Beli di kedai marin
    # atau jeti.") its start button is dimmed: the panel is then told by its footer's other end and its tiles
    for c in _boxes(frame, _dim_start, (0.25, 0.55, 0.80, 0.97), 0.10, 0.035, 0.6):
        ui = _setup_wide(frame, c, baits)
        if ui["tiles"] and any(k in ui for k in ("close", "ashore", "toboat")):
            ui["dim"] = True
            return "SETUP", ui
    # ---- session card (the back arrow on the fishing screen): "Balik ke laut" is plain white text
    #      left of the amber "Sambung pancing"; the "Belanja ... kopi RM" pill above them costs real money
    for b in _boxes(frame, lambda a: near(a, SESSION_BTN, 12), (0.40, 0.30, 0.80, 0.90), 0.08, 0.035, 0.6):
        if find_label(frame, "sambung", b)[0] >= 0.7:
            sc, x, y = find_label(frame, "balik", (b[0] - 0.12 * W, b[1], b[0], b[3]))
            if sc >= 0.7:
                return "LEAVE", {"back": (x, y), "stay": _mid(b)}
        ui = None
        if find_label(frame, "sambung_w", b)[0] >= 0.7:               # in another world: "Balik ke darat"
            sc, x, y = find_label(frame, "balik_w", (b[0] - 0.12 * W, b[1], b[0], b[3]))
            if sc >= 0.7:
                ui = {"back": (x, y), "stay": _mid(b), "ashore": True}
        if ui is None and max(find_label(frame, n, b)[0] for n in ("sambung", "sambung_w")) >= 0.7:
            sc, x, y = find_label(frame, "kembali_w", (b[0] - 0.12 * W, b[1], b[0], b[3]))   # Semporna: "Kembali ke bot"
            if sc >= 0.7:
                ui = {"back": (x, y), "stay": _mid(b), "toboat": True}
            elif "kembali_k" in _labels():             # Laut Tioman: "Kembali ke kapal"
                sc, x, y = find_label(frame, "kembali_k", (b[0] - 0.12 * W, b[1], b[0], b[3]))
                if sc >= 0.8:
                    ui = {"back": (x, y), "stay": _mid(b), "toboat": True, "ship": True}
        if ui is not None:
            # with fish in the chest (not in Kenyir) the card also has "Ke Ah Seng": straight to his counter
            sc, x, y = find_label(frame, "ahseng_s", (b[0] - 0.26 * W, b[1], b[0] - 0.07 * W, b[3]), dark=False,
                                  soft=True)           # (it starts wherever "Senarai" before it ends)
            if sc >= 0.93:
                ui["shop"] = (x, y)
            return "LEAVE", ui
    # ---- port panel: the chosen tab is teal, the port's name above it is gold text
    tabs =[t for t in _boxes(frame, _teal, (0.26, 0.10, 0.60, 0.80), 0.025, 0.036, 0.6)
            if t[2] - t[0] <= 0.07 * W and t[3] - t[1] <= 0.055 * H]
    for t in tabs:
        title = [g for g in _boxes(frame, _gold, (0.27, max(0.0, t[1] / H - 0.12), 0.56, t[1] / H), 0.02, 0.014, 0.3)
                 if g[4] < 0.7 and g[0] <= 0.30 * W]
        if not title:
            continue
        tx, ty = _mid(t)
        title_y = (title[0][1] + title[0][3]) / 2.0
        tab = min(TAB_X, key=lambda n: abs(TAB_X[n] * W - tx))
        ui = {"tab": tab if abs(TAB_X[tab] * W - tx) < 0.012 * W else "other",
              "jual_tab": (TAB_X["jual"] * W, ty), "minyak_tab": (TAB_X["minyak"] * W, ty),
              "umpan_tab": (TAB_X["umpan"] * W, ty), "leave": (LEAVE_X * W, title_y)}
        if ui["tab"] == "umpan":                       # bait shop: a card per bait, each with a gold "Beli" button
            ui["buy"], ui["shop"] = {}, (0.5 * W, min(0.9 * H, t[3] + 0.35 * H))
            for name in baits or BAIT_KEYS:
                sc, x, y = find_label(frame, name + "3", (0.27 * W, t[3], 0.72 * W, 0.97 * H), soft=True)
                if sc < BAIT_FIT or not _starts_word(frame, name + "3", x, y):
                    continue
                beli = _boxes(frame, _gold, (x / W - 0.04, y / H + 0.02, x / W + 0.09, min(1.0, y / H + 0.12)),
                              0.04, 0.03, 0.6)
                if beli:
                    ui["buy"][name] = _mid(beli[0])
            return "PORT", ui
        for g in _boxes(frame, _gold, (0.26, t[3] / H, 0.76, 0.97), 0.09, 0.035, 0.7):
            for name, key in (("jual", "sell"), ("isi", "fill")):
                if find_label(frame, name, g, PULSE)[0] >= 0.7:
                    ui[key] = _mid(g)
        # A long list (many kinds of fish in a big chest) scrolls, and "Jual semua" is at its end:
        # the white track of the scroll bar at the panel's right edge -> the point to wheel at.
        y0 = int(t[3])
        bar = frame[y0:int(0.98 * H), int(0.70 * W):int(0.745 * W)].min(axis=-1) > 225
        if bar.sum(axis=0).max(initial=0) >= 0.25 * H:
            ui["list"] = (0.5 * W, 0.57 * H)
        return "PORT", ui
    # ---- big sea map: "Tutup" top right of it, a row of quick buttons along the bottom
    close = _boxes(frame, _teal, (0.66, 0.0, 0.80, 0.08), 0.03, 0.025, 0.6)
    if close and len(_boxes(frame, _teal, (0.20, 0.93, 0.80, 0.99), 0.04, 0.02, 0.6)) >= 3:
        return "BIGMAP", {"close": _mid(close[0]), "port": (PORT_QUICK[0] * W, PORT_QUICK[1] * H), "size": (W, H)}
    # ---- "Peti penuh" dialog: gold "Belayar ke <port>"
    for g in _boxes(frame, _gold, (0.20, 0.78, 0.80, 0.96), 0.07, 0.028, 0.7):
        if find_label(frame, "belayar_ke", g, PULSE)[0] >= 0.7:
            return "DIALOG", {"sail": _mid(g)}
        if find_label(frame, "masuk", g, SMALL)[0] >= 0.7:        # "Minyak habis ... [Masuk pelabuhan] [Tutup]"
            shut = _boxes(frame, _teal, (g[2] / W, g[1] / H - 0.01, g[2] / W + 0.09, g[3] / H + 0.01), 0.025, 0.028, 0.6)
            if shut:
                return "DIALOG", {"tow": True, "close": _mid(shut[0])}
    # ---- sea map: its action buttons are stacked bottom right, flush with one right edge
    def edge(b):
        return 0.972 * W <= b[2] <= 0.995 * W and 0.03 * H <= b[3] - b[1] <= 0.055 * H

    gold = [b for b in _boxes(frame, _gold, (0.78, 0.78, 1.0, 1.0), 0.05, 0.03, 0.7) if edge(b)]
    teal = [b for b in _boxes(frame, _teal, (0.78, 0.78, 1.0, 1.0), 0.05, 0.03, 0.6) if edge(b)]
    if gold or teal:
        ui = {"go": None, "label": None, "map": (MINIMAP[0] * W, MINIMAP[1] * H),
              # by day the sea is as teal as the button, which then is no box of its own: look for the word too
              "sailing": any(find_label(frame, "berhenti", t)[0] >= 0.8 for t in teal)
              or find_label(frame, "berhenti", (0.86 * W, 0.55 * H, W, H))[0] >= 0.74}
        if gold:
            ui["go"] = _mid(gold[-1])
        # normally the gold button; on an event night ("Malam Raksasa") the event takes the gold
        # one and "Pancing di sini" is a teal button below it, white text
        for b, dark in [(g, True) for g in gold[::-1]] + [(t, False) for t in teal[::-1]]:
            for name in ("masuk", "pancing"):
                if find_label(frame, name, b, PULSE, dark)[0] >= 0.7:
                    ui["go"], ui["label"] = _mid(b), name
            if ui["label"]:
                break
        ui["spot"] = find_spot(frame)
        sc, x, y = find_label(frame, "pintu_dunia", (0.02 * W, 0.20 * H, 0.12 * W, 0.28 * H))
        if sc >= 0.7:                                  # the "Pintu Dunia" pill (at the jetty and at the port)
            ui["worlds"] = (x, y)
        return "SEA", ui
    return None


def _same_saves(frame, g):
    """"Ada dua simpanan", g = its gold "Teruskan" button: True when the line above the button
    says both saves are the same AND the two cards' lines (chapter, Dinar, stars) look alike. The
    sentence is what counts - it is the game's own word; the second check only catches lines
    that differ at a glance (the chosen card is drawn brighter, so single digits cannot be told)."""
    k = frame.shape[1] / REF_W
    x, y = g[0], g[1]
    if find_label(frame, "simpanan_sama", (x - 14 * k, y - 72 * k, x + 425 * k, y - 34 * k))[0] < 0.8:
        return False

    def text(x0, y0, x1, y1):
        c = frame[max(0, int(y + y0 * k)):int(y + y1 * k), max(0, int(x + x0 * k)):int(x + x1 * k)].min(axis=-1).astype(np.int16)
        if c.size == 0 or int(c.max()) < 150:
            return np.zeros((1, 1), bool)
        lo = float(np.median(c))
        return c > lo + 0.5 * (int(c.max()) - lo)      # the two cards differ in brightness: each by its own measure

    a = text(4, -114, 222, -82)                        # the left card's line
    rows, cols = np.flatnonzero(a.any(1)), np.flatnonzero(a.any(0))
    if rows.size < 6 or cols.size < 40:
        return False
    a = a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    b = text(276, -132, 520, -84)                      # where the right card's line can be (it has a date under it)
    h, w = a.shape
    best, n = 0.0, int(a.sum())
    for dy in range(b.shape[0] - h + 1):
        for dx in range(b.shape[1] - w + 1):
            win = b[dy:dy + h, dx:dx + w]
            both = int((a & win).sum())
            if both > 0.6 * n:
                best = max(best, both / float(n + int(win.sum()) - both))
    return best >= 0.74                                # the same line: 0.82; one of its numbers different: 0.67


def find_town_notice(frame):
    """A modal can leave the town controls visible. Match both labelled buttons."""
    k = frame.shape[1] / REF_W
    notices = (
        ("town_reload", (571, 776, 711, 827), "town_later", (715, 776, 804, 827), "Nanti"),
        ("daily_surau", (1416, 571, 1560, 624), "daily_close", (1328, 571, 1416, 624), "Tutup"),
    )
    for primary, box, dismiss, close_box, label in notices:
        x0, y0, x1, y1 = (int(v * k) for v in box)
        patch = frame[y0:y1:3, x0:x1:3]
        if not patch.size or _gold(patch).mean() < 0.18:
            continue
        if find_label(frame, primary, (x0, y0, x1, y1), dark=True)[0] < 0.88:
            continue
        score, x, y = find_label(frame, dismiss, tuple(v * k for v in close_box), dark=False)
        if score >= 0.88:
            return {"step": "notice", "go": (x, y), "say": label}
    # the same card with another tip on it ("Dah cuba 4x4 Masuk Hutan?" - gold "Tunjuk di peta"): whatever
    # the gold button offers, "Nanti" beside it closes the card
    x0, y0, x1, y1 = (int(v * k) for v in (571, 776, 711, 827))
    if _gold(frame[y0:y1:3, x0:x1:3]).mean() >= 0.4:
        score, x, y = find_label(frame, "town_later", tuple(v * k for v in (715, 776, 804, 827)), dark=False)
        if score >= 0.8:
            return {"step": "notice", "go": (x, y), "say": "Nanti"}
    # a gift or news card in the middle of the town ("Helang 135 untuk semua!"): a small teal "Nanti"
    # with the gold button of the offer right beside it - later, the bot is on its way to sea
    H, W = frame.shape[:2]
    for t in _boxes(frame, _teal, (0.25, 0.40, 0.75, 0.90), 0.03, 0.03, 0.6):
        beside = frame[int(t[1]):int(t[3]):3, int(t[2] + 0.006 * W):int(t[2] + 0.12 * W):3]
        if t[2] - t[0] > 0.08 * W or not beside.size or _gold(beside).mean() < 0.3:
            continue
        if find_label(frame, "town_nanti", t, dark=False)[0] >= 0.88:
            return {"step": "notice", "go": _mid(t), "say": "Nanti"}
    return None


def find_start(frame):
    """The screens between a (re)load of the game and the sea map -> ("START", ui) or None.
    ui: step, go (where to click to get one screen further; None = not found) and say (its name):
        title  title screen                       -> "Sambung"
        news   "what's new" notice over the title -> "Jom main"
        town   the town, nothing open             -> the round "Pergi" button, bottom right
        menu   "Pergi ke mana?"                   -> "Memancing"
        jetty  "Jeti Tok Wan" dialog              -> "Turun laut naik bot"
        search the town's search panel            -> the row "Kedai Pancing Ah Seng" (once that was typed
                                                     into its field); also field and close ("Tutup")
    The menu also names ekspedisi (the other worlds) and cari (the search panel) when it has those tiles.
        saves  "Ada dua simpanan" over the title, and the game says the two are the same -> "Teruskan"
    Anything else that is open over the town (friends, a shop, a notice) dims the "Pergi" button
    and is not read as one of these: that is for the player."""
    H, W = frame.shape[:2]
    k = W / REF_W
    # "Ada dua simpanan": the game found a save on this device and one online. "Teruskan" is only
    # the bot's to press when the game says they are the same; two different saves are for the player.
    for g in _boxes(frame, _gold, (0.28, 0.50, 0.50, 0.75), 0.06, 0.035, 0.6):
        if find_label(frame, "teruskan2", g)[0] >= 0.7 and _same_saves(frame, g):
            return "START", {"step": "saves", "go": _mid(g), "say": "Teruskan"}
    # the jetty dialog first: the town and its "Pergi" button stay bright behind it
    # (the dialog grows with the events the game adds to it, so its first button moves up)
    for g in _boxes(frame, _gold, (0.30, 0.50, 0.60, 0.85), 0.07, 0.025, 0.6):
        # (since the dialog got "Kapal persiaran" and more its buttons are drawn some 5 % bigger)
        if find_label(frame, "turun", g, sizes=(1.0, 1.05, 1.06))[0] >= 0.7:
            return "START", {"step": "jetty", "go": _mid(g), "say": "Turun laut naik bot"}
    # (2026-12-14: with "Pancing Serentak" as the dialog's gold button, "Turun laut naik bot" is a teal one)
    # Events add buttons and move the others about, so the words are looked for anywhere on the dialog.
    sc, x, y = find_label(frame, "turun_w", (540 * k, 470 * k, 1080 * k, 860 * k), dark=False, sizes=(1.0, 1.05, 0.95))
    if sc >= 0.9:
        return "START", {"step": "jetty", "go": (x, y), "say": "Turun laut naik bot"}
    if find_label(frame, "pergi_mana", (900 * k, 30 * k, 1140 * k, 85 * k))[0] >= 0.7:
        # the tiles move down a row when the menu has something under "Sekarang"
        sc, x, y = find_label(frame, "memancing", (920 * k, 90 * k, 1600 * k, 420 * k))
        ui = {"step": "menu", "go": (x, y) if sc >= 0.7 else None, "say": "Memancing"}
        sc, x, y = find_label(frame, "ekspedisi_m", (920 * k, 90 * k, 1600 * k, 480 * k))
        if sc >= 0.7:                                  # "Ekspedisi - Pancing dunia": the other worlds
            ui["ekspedisi"] = (x, y)
        sc, x, y = find_label(frame, "cari_m", (920 * k, 90 * k, 1600 * k, 600 * k), dark=False)
        if sc >= 0.8:                                  # "Cari - Tempat, orang": the search panel
            ui["cari"] = (x, y)
        return "START", ui
    # the search panel over the town: a field, "Tutup", and below them what the search found. The
    # cards under "Papan iklan dan peniaga" at its bottom are other people's adverts: never the bot's.
    sc, x, y = find_label(frame, "tutup_c", (1030 * k, 26 * k, 1105 * k, 58 * k), dark=False)
    if sc >= 0.8:
        ui = {"step": "search", "go": None, "say": "Kedai Pancing Ah Seng", "close": (x, y), "field": (770 * k, y)}
        sc, x, y = find_label(frame, "kedai_ahseng", (555 * k, 70 * k, 760 * k, 380 * k), dark=False)
        if sc >= 0.8 and abs(x - _labels()["kedai_ahseng"].shape[1] * k / 2 - 568 * k) <= 5 * k:
            ui["go"] = (x, y)                          # the row "Kedai Pancing Ah Seng ... Tempat"
        return "START", ui
    # (the button moved 80 px to the left when the map's + / - buttons came to its right)
    sc, x, y = find_label(frame, "pergi", (1440 * k, 845 * k, 1600 * k, 892 * k))
    if sc >= 0.75:
        return "START", {"step": "town", "go": (x, y - 16 * k), "say": "Pergi"}
    # the deck of the cruise ship ("Mutiara Nusantara di Pulau Tioman"; "Kembali ke kapal" on its fishing
    # screen leads here): the "< Jeti" pill top left takes the player back to Jeti Tok Wan's dialog
    if "jeti_pill" in _labels():
        sc, x, y = find_label(frame, "jeti_pill", (20 * k, 20 * k, 115 * k, 72 * k), dark=False)
        if sc >= 0.85:
            return "START", {"step": "ship", "go": (x, y), "say": "Jeti (leave the cruise ship)"}
    for g in _boxes(frame, _gold, (0.35, 0.55, 0.65, 0.75), 0.12, 0.05, 0.6):
        if find_label(frame, "sambung0", g)[0] >= 0.7:
            return "START", {"step": "title", "go": _mid(g), "say": "Sambung"}
    # (the card grows with the buttons the game adds above "Jom main", and the button moves up)
    for g in _boxes(frame, _gold, (0.40, 0.66, 0.60, 0.96), 0.05, 0.035, 0.6):
        if max(find_label(frame, n, g)[0] for n in ("jom", "jom2")) >= 0.7:
            return "START", {"step": "news", "go": _mid(g), "say": "Jom main"}
    # a news card whose gold button leads somewhere else ("Ke Butik Pekan"): "Nanti" beside it closes the card
    if "news_nanti" in _labels():
        for g in _boxes(frame, _gold, (0.40, 0.66, 0.66, 0.96), 0.05, 0.035, 0.6):
            sc, x, y = find_label(frame, "news_nanti", (g[0] - 0.08 * W, g[1], g[0], g[3]), dark=False)
            if sc >= 0.85:
                return "START", {"step": "news", "go": (x, y), "say": "Nanti"}
    return None


# -------------------------------------------------------------------- the other worlds
# "Pintu Dunia" / "Ekspedisi Pancing Dunia": Kenyir, Rajang, Semporna, Mekong (see WORLDS.md).
WORLD_CIRCLE = {"kenyir": (0.2691, 0.3513), "rajang": (0.3481, 0.3403), "semporna": (0.4272, 0.3513),
                "mekong": (0.5068, 0.3403)}            # a world's picture on the panel (stage fractions)
WORLD_NAME_DY = {"kenyir": 0.0779, "rajang": 0.0757, "semporna": 0.0779, "mekong": 0.0757}   # its name, below that
WORLD_CLOSE = (0.8432, 0.1295)                         # the panel's X
WORLD_BACK = (0.0272, 0.0439)                          # Semporna's boat view: the round arrow top left
BOAT_BACK = (0.0407, 0.0494)                           # the other boat views: "< Peta"
# rows of a boat view's list of places: the label of each row the bot knows, per kind of list
BOAT_ROWS = {"kenyir": ("ks_rumah_bot", "ks_tunggul_mati", "ks_teluk_sunyi", "ks_lubuk_dalam", "ks_tanjung_batu"),
             "river": ("rs_jeti", "rs_kuala", "rs_teduhan", "ms_tebing", "ms_bibir", "ms_hujung", "ms_tepi")}
GUIDE = ("terus", "kiri", "kanan", "lepas", "boleh", "tiba")


def _guide(frame):
    """The second line of a boat view's guide card (bottom left) -> (what it says, fingerprint).
    What: "terus" / "kiri" / "kanan" (Kenyir: keep going / turn), "lepas" (let go of the throttle),
    "boleh" (may anchor here), "tiba" (a river boat has arrived at the chosen lubuk), None = other text.
    The fingerprint changes with every other distance on the line - a boat that moves."""
    H, W = frame.shape[:2]
    k = W / REF_W
    box = (20 * k, 794 * k, 150 * k, 822 * k)
    best = (0.0, None)
    for name in GUIDE:
        best = max(best, (find_label(frame, "g_" + name, box, dark="pale")[0], name))
    line = frame[int(797 * k):int(819 * k), int(22 * k):int(330 * k)].min(axis=-1) > 150
    cols = np.flatnonzero(line.any(0))
    sig = (int(line.sum()), int(cols[-1]) if cols.size else 0)
    return (best[1] if best[0] >= 0.8 else None), sig


SHOP_BAITS = (1295, 125, 1500, 900)     # the shelves: where the cards' names can be (REF_W px); they start at ...
SHOP_NAME_X = 1312
SHOP_BODY = (1150, 130, 1610, 845)      # a panel's text, between its title and its buttons


def _shop_text(frame, box):
    """The dark text inside box (stage px) -> (how much of it, where it leans, its mask): the first two
    are a fingerprint that changes when a word of it does."""
    x0, y0, x1, y1 = (int(v) for v in box)
    a = frame[y0:y1, x0:x1].astype(np.int16)
    m = (a[..., 0] < 150) & (a[..., 2] < 110) & (a.max(axis=-1) - a.min(axis=-1) < 90)
    return int(m.sum()), int((m.sum(0) * np.arange(1, m.shape[1] + 1)).sum()), m


def _shop_word(frame, name, box, dark, plain=0.8, soft=0.93, floor=0.0):
    """find_label for the shop's panels -> (x, y) or None. A panel with a long list has a scroll bar,
    and its buttons' words then sit a fraction of a pixel off (the 192-fish receipt's "Selesai" scored
    0.79): what does not fit plainly is tried the soft way, where the right words score 0.95 and
    more, and the other buttons' words 0.87 at most."""
    sc, x, y = find_label(frame, name, box, dark=dark)
    if sc < plain:
        if sc < floor:                                 # (nothing like it there: not worth the second look)
            return None
        sc, x, y = find_label(frame, name, box, dark=dark, soft=True)
        if sc < soft:
            return None
    return x, y


def find_shop(frame, baits=None):
    """Kedai Pancing Ah Seng -> ui, or None when this is not his shop. Always: back (the arrow top
    left: one step back, the town in the end) and view:
        walk      standing in the shop, no panel open
        counter   "Kaunter Ah Seng": tab ("bakul" / "jual"), bakul_tab, jual_tab; rak ("Lihat rak");
                  sell ("Jual semua ikan"), pay ("Bayar di kaunter"), empty (the list says it is empty),
                  rows (lines of goods in the basket)
        receipt   "Resit Ah Seng": done ("Selesai")
        shelf     the shelves: umpan (the bait tab), umpan_on, cards {bait: xy}, list (mouse point for
                  scrolling)
        item      one bait's page: add ("Tambah ke bakul"), body (fingerprint of its text - the line
                  "Ada N unit - k pek dalam bakul" changes with every pack that goes in)
        workshop  "Bengkel joran" (rods are upgraded there, for Dinar): nothing for the bot but back
    Except in the workshop: pill (the basket pill top right; it opens the counter) and basket (True =
    something is in the basket, False = empty), when the pill is there.
    Only what is found by its words is named: a button the bot cannot read is not there for it."""
    H, W = frame.shape[:2]
    k = W / REF_W
    if min(find_label(frame, n, (1380 * k, 30 * k, 1535 * k, 60 * k), dark="pale")[0] for n in ("benang", "corak")) >= 0.8:
        return {"view": "workshop", "back": (33 * k, 37 * k)}
    head = find_label(frame, "kedai_pancing", (70 * k, 30 * k, 210 * k, 54 * k), dark="pale")[0] >= 0.8
    sc, x, y = find_label(frame, "bakul_pill", (1490 * k, 16 * k, 1585 * k, 46 * k), dark=False)
    if not head and sc < 0.8:                          # (either of the two says it: the shop's name, its basket pill)
        return None
    ui = {"view": "walk", "back": (35 * k, 31 * k)}
    if sc >= 0.8:
        ui["pill"] = (x, y)
        a = frame[int(y - 8 * k):int(y + 9 * k), int(x + 30 * k):int(x + 47 * k)].reshape(-1, 3).astype(np.int16)
        r, g, b = np.median(a, axis=0)                 # its count: a grey disc at 0, a gold one otherwise
        ui["basket"] = bool(r > 180 and r - b > 80)
    foot = (1150 * k, 846 * k, 1612 * k, 892 * k)

    def on(x0, y0, x1, y1):                            # a chosen tab is green
        r, g, b = np.median(frame[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)].reshape(-1, 3).astype(np.int16), axis=0)
        return bool(g > 105 and g - r > 60)

    if find_label(frame, "kaunter", (1150 * k, 70 * k, 1360 * k, 120 * k), dark="pale")[0] >= 0.8:
        ui.update(view="counter", bakul_tab=(1267 * k, 156 * k), jual_tab=(1489 * k, 156 * k),
                  tab="bakul" if on(1180, 140, 1230, 172) else "jual" if on(1400, 140, 1450, 172) else None)
        for key, name, dark in (("rak", "lihat_rak", True), ("rak", "lihat_rak_w", False), ("pay", "bayar", True),
                                ("sell", "jual_semua", True)):
            xy = _shop_word(frame, name, foot, dark)
            if xy is not None:
                ui[key] = xy
        ui["empty"] = max(find_label(frame, n, (1150 * k, 195 * k, 1430 * k, 226 * k), dark=True)[0]
                          for n in ("peti_kosong", "bakul_kosong")) >= 0.8
        m = _shop_text(frame, (1155 * k, 195 * k, 1420 * k, 780 * k))[2]
        ui["rows"] = len(_runs(m.any(1), int(14 * k)))  # a line of goods: its name and, close under it, how much
        return ui
    if find_label(frame, "resit", (1180 * k, 68 * k, 1340 * k, 110 * k), dark="pale")[0] >= 0.8:
        ui["view"] = "receipt"
        xy = _shop_word(frame, "selesai", foot, True)
        if xy is not None:
            ui["done"] = xy
        return ui
    xy = _shop_word(frame, "tambah", foot, True)
    if xy is not None and find_label(frame, "bekal", (1150 * k, 64 * k, 1280 * k, 96 * k), dark="pale")[0] >= 0.8:
        ui.update(view="item", add=xy, body=_shop_text(frame, tuple(v * k for v in SHOP_BODY))[:2])
        return ui
    sc, x, y = find_label(frame, "umpan_tab", (1150 * k, 74 * k, 1260 * k, 112 * k), dark=False)
    if sc >= 0.8:
        ui.update(view="shelf", umpan=(x, y), umpan_on=on(1163, 80, 1173, 106), cards={},
                  list=(1380 * k, 520 * k))
        for name in baits or BAIT_KEYS:                # a card's name starts at one place: "Roti" is in other words too
            xy = _shop_word(frame, name + "4", tuple(v * k for v in SHOP_BAITS), True, 0.85, BAIT_FIT)
            if xy is not None and abs(xy[0] - _labels()[name + "4"].shape[1] * k / 2 - SHOP_NAME_X * k) <= 4 * k:
                ui["cards"][name] = xy
    return ui


def find_world(frame, light=False, baits=None):
    """The screens of the other worlds -> (state, ui) or None.

    WORLDS  "Ekspedisi Pancing Dunia": circles {world: xy}, world (the one chosen, or None),
            go (the gold "Pergi memancing" / "Naik bot"), close (its X)
    BOAT    boat view of Kenyir, Rajang, Mekong: kind ("kenyir": steered by hand along the guide
            card; "river": sails by itself), pick ("Pilih destinasi" / "Lubuk"), anchor ("Labuh di
            sini") + can_anchor (it is gold), rows {label: xy} while the list of places is open,
            guide + moved (see _guide), back ("< Peta": to the town)
    SBOAT   Semporna's boat view: chart ("Carta laut"), back (the round arrow: to the world panel),
            fish (the gold "Memancing", only at the fishing spot), fast ("Lajukan", while it sails)
    CHART   Semporna's "Carta laut": unjam (the "Unjam laut dalam" stop), chosen (the strip below
            names it), go ("Bawa bot ke sini"), close
    SHOP    Kedai Ah Seng, the tackle shop in town: see find_shop
    light=True looks only for what can be mistaken for a fishing screen (the boat views).
    baits: the bait keys to look for on the shop's shelves (None = all)."""
    H, W = frame.shape[:2]
    k = W / REF_W
    # ---- boat view (Kenyir / a river): "Pilih destinasi" or "Lubuk" above "Labuh di sini", bottom right
    for name, kind in (("pilih_destinasi", "kenyir"), ("lubuk", "river")):
        sc, x, y = find_label(frame, name, (0.90 * W, 0.885 * H, W, 0.935 * H))
        if sc < 0.75:
            continue
        ui = {"kind": kind, "pick": (x, y), "anchor": (0.951 * W, 0.964 * H), "can_anchor": False,
              "back": (BOAT_BACK[0] * W, BOAT_BACK[1] * H), "rows": {}}
        for c in _boxes(frame, _cream, (0.89, 0.92, 1.0, 0.995), 0.05, 0.03, 0.5):
            if find_label(frame, "labuh", c)[0] >= 0.7:
                ui["anchor"], ui["can_anchor"] = _mid(c), True
        ui["guide"], ui["moved"] = _guide(frame)
        box = (0.82 * W, 0.56 * H, 0.98 * W, 0.87 * H) if kind == "kenyir" else (0.77 * W, 0.66 * H, 0.93 * W, 0.87 * H)
        for row in BOAT_ROWS[kind]:
            # (2026-12-12: the game draws the list a touch differently - the old cuts score 0.72-0.82
            #  at the right places; "<row>2" are the names as drawn now)
            sc, x, y = max(find_label(frame, n, box) for n in (row, row + "2") if n in _labels())
            if sc >= 0.7:
                ui["rows"][row] = (x, y)
        return "BOAT", ui
    # ---- Semporna's boat view: "Carta laut" in the row of buttons bottom right
    sc, x, y = find_label(frame, "carta_btn", (0.88 * W, 0.87 * H, 0.96 * W, 0.93 * H))
    if sc >= 0.75:
        ui = {"chart": (x, y), "back": (WORLD_BACK[0] * W, WORLD_BACK[1] * H)}
        for c in _boxes(frame, _cream, (0.78, 0.92, 0.90, 0.99), 0.05, 0.03, 0.5):
            if find_label(frame, "memancing_s", c)[0] >= 0.7:
                ui["fish"] = _mid(c)
        sc, x, y = find_label(frame, "lajukan", (0.03 * W, 0.68 * H, 0.12 * W, 0.75 * H))
        if sc >= 0.75:
            ui["fast"] = (x, y)
        # under way the guide line ("Unjam laut dalam · 2.9 km") stands above the joystick
        line = frame[int(686 * k):int(707 * k), int(84 * k):int(260 * k)].min(axis=-1) > 185
        ui["sailing"] = "fast" in ui or int(line.sum()) > 150 * k * k
        return "SBOAT", ui
    if light:
        return None
    # ---- Semporna's chart
    if find_label(frame, "carta_laut", (0.22 * W, 0.24 * H, 0.36 * W, 0.31 * H))[0] >= 0.75:
        ui = {"close": (0.7852 * W, 0.2656 * H), "chosen": False}
        sc, x, y = find_label(frame, "unjam_stop", (0.66 * W, 0.62 * H, 0.80 * W, 0.69 * H))
        if sc >= 0.75:
            ui["unjam"] = (x, y)
        sc, x, y = find_label(frame, "bawa_bot", (0.67 * W, 0.70 * H, 0.81 * W, 0.76 * H))
        if sc >= 0.75:
            ui["go"] = (x, y)
        ui["chosen"] = find_label(frame, "unjam_sel", (0.19 * W, 0.69 * H, 0.45 * W, 0.75 * H))[0] >= 0.75
        return "CHART", ui
    # ---- Ah Seng's tackle shop in the town (a world's session card and its full-chest card lead here)
    shop = find_shop(frame, baits)
    if shop is not None:
        return "SHOP", shop
    # ---- the world panel
    if find_label(frame, "ekspedisi", (0.13 * W, 0.09 * H, 0.39 * W, 0.17 * H))[0] >= 0.75:
        ui = {"circles": {w: (fx * W, fy * H) for w, (fx, fy) in WORLD_CIRCLE.items()}, "world": None,
              "close": (WORLD_CLOSE[0] * W, WORLD_CLOSE[1] * H), "go": None}
        for w, (fx, fy) in WORLD_CIRCLE.items():      # the chosen world's name is teal, the others white
            x, y = int(fx * W), int((fy + WORLD_NAME_DY[w]) * H)
            a = frame[y - int(9 * k):y + int(9 * k), x - int(40 * k):x + int(40 * k)].reshape(-1, 3).astype(np.int16)
            a = a[a.max(axis=1) > 150]
            if len(a) > 40 * k * k and np.median(a[:, 0]) < 130 and np.median(a[:, 1]) > 170:
                ui["world"] = w
        gold = _boxes(frame, _gold, (0.55, 0.78, 0.70, 0.89), 0.05, 0.03, 0.6)
        if gold:
            ui["go"] = _mid(gold[0])
        return "WORLDS", ui
    return None


# -------------------------------------------------------------------- summary
@dataclass
class Reading:
    state: str                 # FIGHT / KEEP / SENTAP / SNAG / LINE / WAIT (a fishing screen with no depth gauge) /
                               # MULTI (Apollo: several fish at once, see find_multi) / PROTECTED /
                               # GIANT (a Mekong giant's tagging dialog, see find_giant) / UNKNOWN, or away from the rod:
                               # FULL (basket-full card) / DIALOG / SEA / PORT / BIGMAP / SETUP / LEAVE /
                               # START (title screen, town: see find_start) / DUELPAGE (see find_duel_page)
    dial: Dial = None
    zone: str = None
    tension: float = None
    sauk: bool = False
    keep_xy: tuple = None
    keep_sig: tuple = None     # fingerprint of that button's label
    release_xy: tuple = None   # catch card: the "Lepaskan" button
    release_sig: tuple = None
    small: bool = False        # catch card of a small fish: the game lights up "Lepaskan" instead of "Simpan"
    must_release: bool = False  # catch card with no "Simpan dalam peti" at all (catch and release)
    value: int = None          # catch card: what the fish sells for, in Dinar (None = not read)
    value_digits: int = 0      # ... and how many digits that number has (0 = no price line on screen)
    marker_y: float = None
    tekan: int = 0             # side-pull prompt: -1 arrow left, +1 arrow right
    card: Card = None          # special-move card, when one is showing
    hentak: bool = False       # HENTAK! button is up (energy full)
    snag_xy: tuple = None      # snagged line: centre of the gold Kendurkan / Sentap button
    snag_narrow: bool = False  # ... True while that button says Sentap
    ui: dict = None            # FULL and the port-run screens: click points, see find_scene
    back_xy: tuple = None      # LINE / WAIT: the back arrow, top left (leaves the fishing screen)
    tackle_xy: tuple = None    # LINE / WAIT: the tackle card, bottom left (opens the setup panel)
    tech: str = None           # LINE / WAIT: the technique the tackle card names (a key of TECH_KEYS), None = not read
    action: str = None         # LINE / WAIT: the big button bottom right (see find_action)
    jig: tuple = None          # LINE, Jigging: the rhythm bar (see find_jig)
    ring: str = None           # WAIT, Pelampung: the strike ring (see find_ring), or "side" (see find_hint)
    grab: tuple = None         # WAIT, Tunda: the gold button that came up (see find_grab)
    aim: tuple = None          # WAIT, Lontar: the aim ring while the mouse is dragged (see find_aim)
    stage: tuple = None        # WAIT, Lontar: (width, height) of the picture, to place the drag
    follow: str = None         # WAIT, Lontar: a fish swims after the lure - the reeling style the game sees (see find_follow)
    tip: str = None            # WAIT, Lontar: the style a fish that turned away wanted (see find_lure_tip)
    lure: str = None           # WAIT, Lontar: "katak" with the frog lure on (see find_lure)
    duel: bool = False         # the duel's scoreboard is up (see find_duel): bottom fishing, no catch card, no trips


def find_duel_page(frame):
    """A page of the Arena away from the water - the duel's lobby ("Cari lawan"), its result
    ("Menang!" ... "Duel lagi"), the search for an opponent, the "VS" countdown - known by its
    backdrop, bright blue on the left and red on the right (the pill top left is no help: it says
    "< Arena" or "< Laut", after the place the duel was entered from)
    -> {"go": centre of the page's big gold button, "what": "cari" (the lobby's "Cari lawan") or
    "lagi" (the result's "Duel lagi")}, both None when no such button is read; or None."""
    H, W = frame.shape[:2]
    f = frame.astype(np.int16)
    y0, y1 = int(0.58 * H), int(0.66 * H)
    left, right = f[y0:y1:4, int(0.02 * W):int(0.25 * W):4], f[y0:y1:4, int(0.78 * W):int(0.98 * W):4]
    blue = (left[..., 2] > 130) & (left[..., 2] - left[..., 0] > 60)
    red = (right[..., 0] > 130) & (right[..., 0] - right[..., 2] > 50)
    if blue.mean() < 0.8 or red.mean() < 0.8:
        return None
    for b in _boxes(frame, _gold, (0.2, 0.7, 0.7, 1.0), 0.12, 0.05, 0.5):
        for what, name in (("cari", "cari_lawan"), ("lagi", "duel_lagi")):
            # (the button breathes: it and its words swell and shrink by a few per cent)
            if name in _labels() and find_label(frame, name, b[:4], (1.0, 0.98, 0.96, 1.02), dark=True)[0] >= 0.8:
                return {"go": _mid(b), "what": what}
    # "Keputusan belum sampai." (the server's verdict did not arrive): a small gold "Cuba lagi" mid-page
    for b in _boxes(frame, _gold, (0.35, 0.45, 0.6, 0.65), 0.06, 0.04, 0.5):
        if "cuba_lagi" in _labels() and find_label(frame, "cuba_lagi", b[:4], (1.0, 0.98, 1.02), dark=True)[0] >= 0.8:
            return {"go": _mid(b), "what": "cuba"}
    return {"go": None, "what": None}


def analyze(frame, dial_hint=None, travel=False, baits=None):
    """Classify one stage frame. Order matters: fight > full basket > catch screen > strike > line.
    travel=True (the bot is on its way to the port or back) looks for the sea-map and port
    screens first, so nothing on those can be mistaken for the fishing HUD.
    baits: the bait keys to look for on the setup panel and in the bait shop (None = all of
    BAIT_KEYS, which takes about half a second in the shop).
    In a duel (Reading.duel) only the fishing itself is read: no map, port, shop or town."""
    notice = find_town_notice(frame)
    if notice:
        return Reading("START", ui=notice)
    duel = find_duel(frame)
    r = _analyze(frame, dial_hint, travel and not duel, baits, duel)
    r.duel = duel
    return r


def _analyze(frame, dial_hint, travel, baits, duel):
    # The Arena's pages before anything else: blue on the left and red on the right, they can pass
    # for the tension dial's arc (the lobby was read as a fight) and, on a trip, for the port
    # (the lobby was read as the port's panel: "port: Jual tab").
    page = None if duel else find_duel_page(frame)
    if page is not None:
        return Reading("DUELPAGE", ui=page)
    if travel:
        scene = find_world(frame, baits=baits) or find_scene(frame, baits) or find_start(frame)
        if scene is not None:
            return Reading(scene[0], ui=scene[1])
    drop = DUEL_DROP * frame.shape[1] if duel else 0.0
    dial = find_dial(frame, dial_hint, drop) if dial_hint is not None else None
    if dial is None:
        dial = find_dial(frame, drop=drop)
    if dial is not None:
        zone, t = read_tension(frame, dial)
        return Reading("FIGHT", dial=dial, zone=zone, tension=t, sauk=find_sauk_ready(frame),
                       tekan=find_tekan(frame), card=find_card(frame), hentak=find_hentak(frame))
    full = find_full_card(frame)
    if full is not None:
        return Reading("FULL", ui=full)
    # before the gauge marker and the catch card: this panel's button sits where the gauge is
    # (it reads as a marker), and the "Teruskan" of its last card where "Simpan dalam peti" is
    prot = find_protected(frame)
    if prot is not None:
        return Reading("PROTECTED", ui={"step": prot[0], "xy": prot[1]})
    giant = find_giant(frame)                          # (the fishing screen shows through, dimmed)
    if giant is not None:
        return Reading("GIANT", ui=giant)
    # ... and before the marker as well: in the town an icon can sit where the gauge's marker does
    start = None if travel or duel else find_start(frame)
    if start is not None:
        return Reading(start[0], ui=start[1])
    marker = find_marker(frame)
    if marker is None and not travel and not duel:
        # a boat view of another world has a cream button where "Simpan dalam peti" sits
        world = find_world(frame, light=True)
        if world is not None:
            return Reading(world[0], ui=world[1])
    if marker is None:
        xy = find_keep_button(frame)
        if xy is not None:
            free = find_release_button(frame)
            value, digits = read_value(frame)
            return Reading("KEEP", keep_xy=xy, keep_sig=button_sig(frame, xy), release_xy=free,
                           release_sig=button_sig(frame, free) if free else None, value=value, value_digits=digits)
        small = find_keep_small(frame)
        if small is not None:
            value, digits = read_value(frame)
            return Reading("KEEP", keep_xy=small[0], keep_sig=button_sig(frame, small[0]),
                           release_xy=small[1], release_sig=button_sig(frame, small[1]),
                           small=True, value=value, value_digits=digits)
        only = find_release_only(frame)
        if only is not None:                           # catch and release: "Lepaskan" is the only answer
            sig = button_sig(frame, only)
            return Reading("KEEP", keep_xy=only, keep_sig=sig, release_xy=only, release_sig=sig,
                           must_release=True)
        giant = find_keep_giant(frame)
        if giant is not None:                          # a giant's card: the bot keeps what may be kept
            return Reading("KEEP", keep_xy=giant, keep_sig=button_sig(frame, giant))
        call = find_giant_call(frame)
        if call is not None:                           # ... and one that may not: the tagging team is the only answer
            sig = button_sig(frame, call)
            return Reading("KEEP", keep_xy=call, keep_sig=sig, release_xy=call, release_sig=sig, must_release=True)
    # The strike ring only shows while the line is down, so the depth gauge is there too. Without
    # it, something else is gold and centred - the bait shop's rows of "Beli" buttons read as a ring.
    if marker is not None and find_sentap(frame):
        return Reading("SENTAP", marker_y=marker)
    snag = find_snag(frame) if marker is not None else None
    if snag is not None:
        return Reading("SNAG", marker_y=marker, snag_xy=snag[:2], snag_narrow=snag[2])
    H, W = frame.shape[:2]
    spots = dict(back_xy=(BACK_ARROW[0] * W, BACK_ARROW[1] * H), tackle_xy=(TACKLE[0] * W, TACKLE[1] * H))
    if marker is not None:
        tech = find_tech(frame)
        return Reading("LINE", marker_y=marker, tech=tech, action=find_action(frame),
                       jig=find_jig(frame) if tech in ("jigging", None) else None, **spots)
    multi = find_multi(frame)
    if multi is not None:
        return Reading("MULTI", ui=multi)
    # Tunda, Pelampung and Lontar have no depth gauge: the tackle card tells that this is the fishing screen
    tech = find_tech(frame)
    if tech in ("tunda", "pelampung", "lontar"):
        action, ring = find_action(frame), find_ring(frame) if tech == "pelampung" else None
        if tech == "pelampung" and action is None and ring is None:
            hint = find_hint(frame)                    # another world's screen: no button, a hint pill
            action, ring = ("lontar", None) if hint == "cast" else (None, hint)
        return Reading("WAIT", tech=tech, action=action,
                       aim=find_aim(frame) if tech == "lontar" else None,
                       stage=(W, H) if tech == "lontar" else None,
                       follow=find_follow(frame) if tech == "lontar" and action == "gulung" else None,
                       tip=find_lure_tip(frame) if tech == "lontar" else None,
                       lure=find_lure(frame) if tech == "lontar" else None,
                       ring=ring,
                       grab=find_grab(frame) if tech == "tunda" else None, **spots)
    scene = None
    if not travel and not duel:                        # (the shop first: its rod workshop has a gold button where the sea map's is)
        shop = find_shop(frame, baits)
        scene = ("SHOP", shop) if shop is not None else find_scene(frame, baits) or find_world(frame, baits=baits)
    if scene is not None:
        return Reading(scene[0], ui=scene[1])
    return Reading("UNKNOWN")
