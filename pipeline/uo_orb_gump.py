"""Paperdoll gump of the blue flame orb (left hand = right side of the image), same canvas as docs/paperdoll/paperdoll_male_0xc.png (260x237)
so it lays over the body 1:1. Binary alpha only (a 1555 gump has no soft alpha): the glow is dithered.

    python uo_orb_gump.py OUT_DIR      -> OUT_DIR/UO_Orb_gump.png (the gump) and OUT_DIR/UO_Orb_gump_preview.png (on the body, x3)
"""
import math, os, sys, random
import numpy as np
from PIL import Image

W, H = 260, 237
FIST = (133.0, 124.0)      # centre of the left fist on the male 0xc paperdoll (measured on docs/paperdoll/paperdoll_male_0xc.png)
R = 6.2                    # px, orb core
SS = 8                     # supersampling of the flame
CORE, MID, TIP = np.array([200, 245, 255]), np.array([30, 120, 255]), np.array([10, 30, 190])


def flame_field(x, y):
    """x, y in px relative to the fist, y up. Returns (density 0..1, height 0..1 along the flame): a few teardrop tongues, higher in the middle"""
    d = np.zeros_like(x); hh = np.zeros_like(x)
    for az, h, lean, w in [(0, 26, 0.0, 5.4), (-3.4, 18, -0.35, 4.2), (3.6, 20, 0.30, 4.4), (-5.8, 11, -0.6, 3.2), (6.0, 13, 0.55, 3.4), (0.8, 33, 0.12, 2.6)]:
        t = np.clip((y - R * 0.3) / h, -0.2, 1.2)
        cx = az + lean * (y - R * 0.3) * 0.5 + 1.2 * np.sin(t * 5 + az)               # the tongue bends
        wid = w * np.sin(np.pi * np.clip(0.12 + 0.88 * t, 0, 1) ** 0.85) * (1 - 0.3 * t) + 0.01   # teardrop: widest low, a point at the top
        inside = (t >= 0) & (t <= 1) & (np.abs(x - cx) < wid)
        v = np.where(inside, 1 - np.abs(x - cx) / np.maximum(wid, 1e-3) * 0.5, 0)
        hh = np.where(v > d, t, hh); d = np.maximum(d, v)
    return d, hh


def render():
    yy, xx = np.mgrid[0:H * SS, 0:W * SS]
    x = (xx + 0.5) / SS - FIST[0]; y = FIST[1] - (yy + 0.5) / SS
    rgb = np.zeros((H * SS, W * SS, 3)); a = np.zeros((H * SS, W * SS))
    d, hh = flame_field(x, y)
    mix = lambda c0, c1, t: c0 + (c1 - c0) * np.clip(t, 0, 1)[..., None]
    fl = np.where((hh < 0.5)[..., None], mix(CORE, MID, hh * 2.0), mix(MID, TIP, (hh - 0.5) * 2.0))
    fl = fl * (0.72 + 0.28 * d)[..., None]                                             # darker towards the edge of a tongue: separates overlapping tongues
    m = d > 0.02
    rgb[m] = fl[m]; a[m] = 1
    r = np.hypot(x, y)                                                                  # the core: a sphere, light from upper left
    m = r < R
    nz = np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1)); lt = np.clip(0.55 + 0.45 * ((-x * 0.4 + y * 0.5) / R + nz * 0.8), 0, 1)
    core = mix(MID * 0.9, CORE, lt) * 1.0
    core = np.where((r > R * 0.82)[..., None], core * np.array([0.55, 0.75, 0.95]), core)          # rim ring: the ball reads as a ball against the flame
    rgb[m] = core[m]; a[m] = 1
    # downsample: a pixel is set when at least half of its sub-pixels are; colour = mean of the set ones
    A = a.reshape(H, SS, W, SS).mean((1, 3)); C = (rgb * a[..., None]).reshape(H, SS, W, SS, 3).sum((1, 3)) / np.maximum(a.reshape(H, SS, W, SS).sum((1, 3)), 1)[..., None]
    out = np.zeros((H, W, 4), np.uint8)
    on = A >= 0.5
    out[on, :3] = np.clip(C[on], 0, 255).astype(np.uint8); out[on, 3] = 255
    # dithered halo: 4x4 Bayer, density falls with the distance to the orb, drawn only where nothing else is
    bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
    py, px = np.mgrid[0:H, 0:W]
    dist = np.hypot(px + 0.5 - FIST[0], (py + 0.5 - FIST[1]) * 0.9)
    dens = np.clip(1 - (dist - R) / 14.0, 0, 1) ** 1.8 * 0.30
    halo = (~on) & (dens > bayer[py % 4, px % 4])
    out[halo] = (25, 70, 220, 255)
    # sparks: single pixels rising from the orb, brighter near the orb
    rnd = random.Random(7)
    for k in range(16):
        t = rnd.random(); sx = FIST[0] + rnd.uniform(-13, 13) * (0.5 + t); sy = FIST[1] - R - 4 - t * 38 + rnd.uniform(-3, 3)
        ix, iy = int(sx), int(sy)
        if 0 <= ix < W and 0 <= iy < H and out[iy, ix, 3] == 0:
            out[iy, ix] = (*(CORE * (1 - t * 0.55) + MID * t * 0.55).astype(np.uint8), 255)
    return Image.fromarray(out, "RGBA")


if __name__ == "__main__":
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    g = render(); g.save(os.path.join(od, "UO_Orb_gump.png"))
    body = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "paperdoll", "paperdoll_male_0xc.png")).convert("RGBA")
    bg = Image.new("RGBA", body.size, (30, 30, 40, 255)); bg.alpha_composite(body); bg.alpha_composite(g)
    bg.resize((W * 3, H * 3), Image.NEAREST).save(os.path.join(od, "UO_Orb_gump_preview.png"))
