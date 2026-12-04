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
    edge = max(2, m.shape[0] // 8)
    if total - int(m[edge:-edge, edge:-edge].sum()) > total * 0.15:
        return False                       # the ring stands free in the middle; gold that runs out of the
                                           # box is something else (the logo on the game's title screen)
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


def find_dial(frame, hint=None):
    """Locate the tension dial (present only while fighting a fish).

    The dial is horizontally centred at the top of the stage but its size is
    clamped in CSS px, so the scale is searched rather than assumed. Pass the
    previous result as `hint` for a cheap per-frame re-check.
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

    top = 0.004 * W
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
    # the button is shaded: pale cream on the left, nearly gold at its bottom right corner
    m = (r >= 222) & (g >= 186) & (g <= 242) & (b >= 116) & (b <= 212) \
        & (r - b >= 35) & (r - b <= 112) & (r >= g)
    rows = m.sum(axis=1)
    hit = np.flatnonzero(rows >= W * 0.06)
    if hit.size < H * 0.025:
        return _keep_dark(frame)
    # the rows its label is written on can fall short: they do not split the button in two
    splits = np.split(hit, np.flatnonzero(np.diff(hit) > max(2, H * 0.016)) + 1)
    run = max(splits, key=len)
    band = m[run[0]:run[-1] + 1]
    cols = np.flatnonzero(band.mean(axis=0) >= 0.5)
    if cols.size < W * 0.06:
        return _keep_dark(frame)
    csplits = np.split(cols, np.flatnonzero(np.diff(cols) > W * 0.03) + 1)
    crun = max(csplits, key=len)
    w, h = crun[-1] - crun[0] + 1, len(run)
    if w < W * 0.07 or h < H * 0.025 or h > H * 0.14 or w / h < 2.0:
        return None
    return x0 + (crun[0] + crun[-1]) / 2.0, y0 + (run[0] + run[-1]) / 2.0


def _keep_dark(frame):
    """The catch card of a small fish: the game lights up "Lepaskan" (bottom left, cream) instead,
    and "Simpan dalam peti" is a dark button in the same corner as always -> its centre, or None."""
    if not _boxes(frame, _cream, (0.0, 0.88, 0.25, 0.995), 0.05, 0.03, 0.6):
        return None
    dark = _boxes(frame, _dark, (0.78, 0.88, 1.0, 0.995), 0.09, 0.03, 0.5)
    return _mid(dark[-1]) if dark else None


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
TAB_X = {"jual": 0.2969, "minyak": 0.3410, "umpan": 0.3909}   # port panel tabs
LEAVE_X = 0.6929             # port panel: the "Belayar" button
PORT_QUICK = (0.384, 0.963)  # big map: the "Pelabuhan Kuala Pusaka" shortcut in its bottom row
LABEL_DARK = ("belayar_ke", "masuk", "pancing", "jual", "isi")   # brown text on a gold button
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


def find_label(frame, name, box, sizes=(1.0,)):
    """Look for one known piece of text (see labels.npz) inside box (stage px).
    -> (score 0..1, x, y): how well the best place fits and its centre in stage px.
    sizes: text sizes to try, relative to the size the shape was cut at."""
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = (int(max(0, v)) for v in box[:4])
    crop = frame[y0:min(H, y1), x0:min(W, x1)]
    best = (0.0, 0.0, 0.0)
    if crop.size:
        for size in sizes:
            got = _fit(crop, name, REF_W / W / size)
            if got[0] > best[0]:
                best = (got[0], x0 + got[1], y0 + got[2])
            if best[0] >= 0.9:
                break
    return best


def _fit(crop, name, k):
    """find_label for one size: the crop is scaled by k first -> (score, x, y) within the crop."""
    if abs(k - 1) > 0.01:                             # shapes were cut at REF_W: bring the crop to that scale
        from PIL import Image
        crop = np.asarray(Image.fromarray(crop).resize(
            (max(1, round(crop.shape[1] * k)), max(1, round(crop.shape[0] * k))), Image.BILINEAR))
    a = crop.astype(np.int16)
    m = ((a[..., 0] < 150) & (a[..., 2] < 90)) if name in LABEL_DARK else (a.min(axis=-1) > 185)
    tpl = _labels()[name]
    th, tw = tpl.shape
    mh, mw = m.shape
    if mh < th or mw < tw:
        return 0.0, 0.0, 0.0
    m = m.astype(np.float32)
    inter = np.fft.irfft2(np.fft.rfft2(m) * np.fft.rfft2(tpl[::-1, ::-1], s=(mh, mw)), s=(mh, mw))[th - 1:, tw - 1:]
    c = np.zeros((mh + 1, mw + 1), dtype=np.float32)
    c[1:, 1:] = m.cumsum(0).cumsum(1)
    win = c[th:, tw:] - c[:-th, tw:] - c[th:, :-tw] + c[:-th, :-tw]
    score = inter / (tpl.sum() + win - inter + 1e-6)
    yy, xx = divmod(int(score.argmax()), score.shape[1])
    return float(score[yy, xx]), (xx + tw / 2) / k, (yy + th / 2) / k


def _picked(frame, xy, half_w, half_h):
    """True when the tile / chip around xy carries the teal "chosen" outline."""
    W = frame.shape[1]
    x, y = int(xy[0]), int(xy[1])
    a = frame[max(0, y - half_h):y + half_h, max(0, x - half_w):x + half_w]
    return int(near(a, PICK, 26).sum()) >= 0.03 * W


def _filled(frame, xy, half_w, half_h):
    """True when the tile / chip around xy has the brighter green fill of the chosen one (new setup panel)."""
    x, y = int(xy[0]), int(xy[1])
    a = frame[max(0, y - half_h):y + half_h, max(0, x - half_w):x + half_w].astype(np.int16).reshape(-1, 3)
    a = a[a.max(axis=1) < 150]                         # leave the white text out
    if len(a) < 20:
        return False
    r, g, _ = np.median(a, axis=0)
    return bool(g >= 88 and g - r >= 50)               # chosen ~(40, 102, 89), others ~(37, 71, 62)


def find_full_card(frame):
    """The "Peti ais penuh" card (basket full) -> centre of its "Ke pelabuhan" button, or None.

    The card has two dark footer buttons side by side ("Lepaskan ..." and "Ke pelabuhan")
    under a column of small "Ganti" buttons."""
    H, W = frame.shape[:2]
    foot = [b for b in _boxes(frame, _dark, (0.55, 0.55, 1.0, 0.85), 0.06, 0.045, 0.7) if b[3] - b[1] <= 0.10 * H]
    if len(foot) != 2:
        return None
    foot.sort()
    a, b = foot
    if abs(a[1] - b[1]) > 4 or abs(a[3] - b[3]) > 4 or not 0 < b[0] - a[2] <= 0.02 * W:
        return None
    small = _boxes(frame, lambda p: _dark(p) | _cream(p), (0.55, 0.15, 1.0, a[1] / H), 0.03, 0.03, 0.7)
    small = [g for g in small if g[2] - g[0] <= 0.07 * W and g[3] - g[1] <= 0.07 * H]
    if len(small) < 2:
        return None
    return _mid(b)


def find_scene(frame):
    """Screens between two fishing sessions -> (state, ui) or None. ui holds click points in stage px.

    SETUP   "Nak pancing macam mana?" / "Sedia memancing" panel: start, tile (+tile_on), bait {name: xy}
            (the baits in view), bait_on, and scroll (a point on the bait list) when that list scrolls
    PORT    port panel: tab, jual_tab, minyak_tab, umpan_tab, leave, and sell / fill when that gold button
            shows; on the Umpan tab: buy {bait: xy of its "Beli" button}
    BIGMAP  the big sea map: close, port (shortcut button to the fish market), size (stage w, h)
    DIALOG  "Peti penuh" on the sea map: sail;  or "Minyak habis" (out of fuel, towed): tow=True, close
    SEA     sea map: go + label ("masuk" / "pancing") when the gold button bottom right is one of those,
            sailing (the "Berhenti" button is up), map (the small map to click)
    """
    H, W = frame.shape[:2]
    # ---- setup panel as the game draws it since 2026-12-04 ("Sedia memancing"): cream start button
    #      at the right end of the panel's bottom bar, technique tiles in rows, baits in a scrolling list
    for c in _boxes(frame, _cream, (0.45, 0.35, 0.86, 0.97), 0.10, 0.035, 0.6):
        if c[3] - c[1] > 0.075 * H or c[2] - c[0] < 3 * (c[3] - c[1]):
            continue                                   # a button is wide and flat (the catch card is cream too)
        bar = frame[int((c[1] + c[3]) / 2), int(0.27 * W):max(int(0.27 * W) + 1, int(c[0] - 0.01 * W))].astype(np.int16)
        green = (bar[:, 0] < 50) & (bar[:, 1] > 35) & (bar[:, 1] < 80) & (bar[:, 1] - bar[:, 0] > 18)             & (bar[:, 2] < bar[:, 1])                  # green, not the blue of the sea
        if green.mean() < 0.6:
            continue                                   # not on that panel's dark green bar
        ui = {"start": _mid(c), "tile": None, "tile_on": False, "bait": {}, "bait_on": None,
              "scroll": (0.36 * W, c[1] - 0.09 * H)}
        sc, x, y = find_label(frame, "dasar2", (0.24 * W, c[1] - 0.40 * H, 0.42 * W, c[1] - 0.20 * H))
        if sc >= 0.7:
            ui["tile"] = (x, y)
            ui["tile_on"] = _filled(frame, (x, y), int(0.04 * W), int(0.02 * H))
        for name in ("kembung", "kepala"):
            sc, x, y = find_label(frame, name + "2", (0.24 * W, c[1] - 0.19 * H, 0.50 * W, c[1] - 0.005 * H))
            if sc >= 0.7:
                ui["bait"][name] = (x, y)
                if _filled(frame, (x, y), int(0.045 * W), int(0.012 * H)):
                    ui["bait_on"] = name
        return "SETUP", ui
    # ---- setup panel, older design: cream start button with dark buttons to its right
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
    # ---- port panel: the chosen tab is teal, the port's name above it is gold text
    tabs = [t for t in _boxes(frame, _teal, (0.26, 0.10, 0.60, 0.80), 0.025, 0.036, 0.6)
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
        if ui["tab"] == "umpan":                       # bait shop: one card per bait, gold "Beli" under its name
            ui["buy"] = {}
            beli = _boxes(frame, _gold, (0.26, t[3] / H, 0.76, 0.99), 0.04, 0.03, 0.6)
            for name in ("kepala", "kembung"):
                sc, x, y = find_label(frame, name + "_shop", (0.26 * W, t[3], 0.76 * W, 0.99 * H))
                under = [b for b in beli if b[0] - 0.02 * W <= x <= b[2] + 0.06 * W and 0.03 * H <= b[1] - y <= 0.09 * H]
                if sc >= 0.7 and under:
                    ui["buy"][name] = _mid(under[0])
            return "PORT", ui
        for g in _boxes(frame, _gold, (0.26, t[3] / H, 0.76, 0.97), 0.09, 0.035, 0.7):
            for name, key in (("jual", "sell"), ("isi", "fill")):
                if find_label(frame, name, g, PULSE)[0] >= 0.7:
                    ui[key] = _mid(g)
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
              "sailing": any(find_label(frame, "berhenti", t)[0] >= 0.8 for t in teal)
              # by day the sea has the buttons' own teal and no button outline can be cut out of it:
              # then the word itself, anywhere in that corner (other words score 0.5-0.6, this one 0.84)
              or find_label(frame, "berhenti", (0.86 * W, 0.55 * H, W, H))[0] >= 0.74}
        if gold:
            g = gold[-1]
            ui["go"] = _mid(g)
            for name in ("masuk", "pancing"):
                if find_label(frame, name, g, PULSE)[0] >= 0.7:
                    ui["label"] = name
        return "SEA", ui
    return None


# -------------------------------------------------------------------- summary
@dataclass
class Reading:
    state: str                 # FIGHT / KEEP / SENTAP / SNAG / LINE / UNKNOWN, or away from the rod:
                               # FULL (basket-full card) / DIALOG / SEA / PORT / BIGMAP / SETUP
    dial: Dial = None
    zone: str = None
    tension: float = None
    sauk: bool = False
    keep_xy: tuple = None
    keep_sig: tuple = None     # fingerprint of that button's label
    marker_y: float = None
    tekan: int = 0             # side-pull prompt: -1 arrow left, +1 arrow right
    card: Card = None          # special-move card, when one is showing
    hentak: bool = False       # HENTAK! button is up (energy full)
    snag_xy: tuple = None      # snagged line: centre of the gold Kendurkan / Sentap button
    snag_narrow: bool = False  # ... True while that button says Sentap
    ui: dict = None            # FULL and the port-run screens: click points, see find_scene


def analyze(frame, dial_hint=None, travel=False):
    """Classify one stage frame. Order matters: fight > full basket > catch screen > strike > line.
    travel=True (the bot is on its way to the port or back) looks for the sea-map and port
    screens first, so nothing on those can be mistaken for the fishing HUD."""
    if travel:
        scene = find_scene(frame)
        if scene is not None:
            return Reading(scene[0], ui=scene[1])
    dial = find_dial(frame, dial_hint) if dial_hint is not None else None
    if dial is None:
        dial = find_dial(frame)
    if dial is not None:
        zone, t = read_tension(frame, dial)
        return Reading("FIGHT", dial=dial, zone=zone, tension=t, sauk=find_sauk_ready(frame),
                       tekan=find_tekan(frame), card=find_card(frame), hentak=find_hentak(frame))
    full = find_full_card(frame)
    if full is not None:
        return Reading("FULL", ui={"port": full})
    marker = find_marker(frame)
    if marker is None:
        xy = find_keep_button(frame)
        if xy is not None:
            return Reading("KEEP", keep_xy=xy, keep_sig=button_sig(frame, xy))
    if find_sentap(frame):
        return Reading("SENTAP", marker_y=marker)
    snag = find_snag(frame) if marker is not None else None
    if snag is not None:
        return Reading("SNAG", marker_y=marker, snag_xy=snag[:2], snag_narrow=snag[2])
    if marker is not None:
        return Reading("LINE", marker_y=marker)
    scene = None if travel else find_scene(frame)
    if scene is not None:
        return Reading(scene[0], ui=scene[1])
    return Reading("UNKNOWN")
