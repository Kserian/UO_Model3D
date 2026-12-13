"""Paperdoll gump of the blue flame orb (left hand = right side of the image), same canvas as docs/paperdoll/paperdoll_male_0xc.png (260x237)
so it lays over the body 1:1. Binary alpha only (a 1555 gump has no soft alpha): the glow is dithered.

    python uo_orb_gump.py OUT_DIR      -> OUT_DIR/UO_Orb_gump.png (the gump) and OUT_DIR/UO_Orb_gump_preview.png (on the body, x3)
"""
import math, os, sys, random
import numpy as np
from PIL import Image

W, H = 260, 237
FIST = (133.0, 124.0)      # centre of the left fist on the male 0xc paperdoll (measured on docs/paperdoll/paperdoll_male_0xc.png)
R = 6.8                    # px, orb core
SS = 6                     # supersampling


def _noise(shape, cell, seed):
    """smooth value noise 0..1: random grid of `cell` sub-pixels, bilinear (smoothstep) interpolation"""
    rng = np.random.RandomState(seed)
    gh, gw = shape[0] // cell + 3, shape[1] // cell + 3
    g = rng.rand(gh, gw)
    ys = np.arange(shape[0]) / cell; xs = np.arange(shape[1]) / cell
    y0 = ys.astype(int); x0 = xs.astype(int); fy = ys - y0; fx = xs - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    G = lambda yy, xx: g[yy][:, xx]
    top = G(y0, x0) * (1 - fx) + G(y0, x0 + 1) * fx
    bot = G(y0 + 1, x0) * (1 - fx) + G(y0 + 1, x0 + 1) * fx
    return top * (1 - fy)[:, None] + bot * fy[:, None]


def _fbm(shape, seed):
    return 0.5 * _noise(shape, 40, seed) + 0.3 * _noise(shape, 20, seed + 1) + 0.2 * _noise(shape, 9, seed + 2)


# colour ramp by flame intensity (1 = hottest): white-cyan -> cyan -> bright blue -> blue -> deep blue
RAMP = [(0.0, (6, 18, 140)), (0.25, (14, 50, 230)), (0.5, (30, 120, 255)), (0.75, (110, 215, 255)), (1.0, (235, 252, 255))]


def ramp(v):
    v = np.clip(v, 0, 1); out = np.zeros(v.shape + (3,))
    for (p0, c0), (p1, c1) in zip(RAMP, RAMP[1:]):
        m = (v >= p0) & (v <= p1); k = ((v - p0) / (p1 - p0))[m][:, None]
        out[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    return out


def render():
    shape = (H * SS, W * SS)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = (xx + 0.5) / SS - FIST[0]; y = FIST[1] - (yy + 0.5) / SS          # px from the fist, y up
    n1 = _fbm(shape, 3); n2 = _fbm(shape, 11)
    top = 36.0                                                           # flame height above the fist centre
    t = np.clip((y - R * 0.2) / top, 0, 1)                               # 0 at the core, 1 at the tip
    sway = (n1 - 0.5) * 9.0 * t ** 1.2 + 2.2 * np.sin(t * 7 + 1.0) * t   # the flame wanders: more at the top
    dx = x - sway
    width = 8.2 * np.sin(np.pi * np.clip(0.10 + 0.9 * t, 0, 1) ** 0.75) * (1 - 0.35 * t)   # teardrop envelope
    wisp = (n2 - 0.5) * 8.0 * t                                          # ragged, licking edges
    e = 1 - (np.abs(dx) + wisp) / np.maximum(width, 0.3)                 # 1 on the axis, 0 at the edge
    inflame = (e > 0) & (y > -R * 0.3) & (t < 1)
    heat = np.clip(e, 0, 1) * (1 - 0.8 * t) + 0.25 * (1 - t)             # hot at the root and in the middle, cold at the edge and the tip
    heat = np.clip(heat + (n1 - 0.5) * 0.25, 0, 1)
    rgb = np.zeros(shape + (3,)); a = np.zeros(shape)
    rgb[inflame] = ramp(heat)[inflame]; a[inflame] = 1
    # two small detached tongues leaning aside (a second layer of the same recipe, shorter)
    for ox, hh, sd in [(-5.5, 17, 5), (6.0, 21, 8)]:
        tt = np.clip((y - R * 0.5) / hh, 0, 1); cx = ox + (_fbm(shape, sd) - 0.5) * 7 * tt + np.sign(ox) * 3 * tt
        w2 = 3.6 * np.sin(np.pi * np.clip(0.10 + 0.9 * tt, 0, 1) ** 0.8) * (1 - 0.4 * tt)
        e2 = 1 - np.abs(x - cx) / np.maximum(w2, 0.3)
        m2 = (e2 > 0) & (y > R * 0.2) & (tt < 1) & ~inflame
        h2 = np.clip(0.2 + 0.45 * e2 - 0.35 * tt, 0, 1)
        rgb[m2] = ramp(h2)[m2]; a[m2] = 1
    # the core: a glowing sphere, white-cyan in the middle, blue rim, specular dot
    r = np.hypot(x, y); m = r < R
    nz = np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1))
    lit = np.clip(0.35 + 0.65 * nz ** 0.8 + 0.18 * ((-x * 0.5 + y * 0.6) / R), 0, 1)
    core = ramp(lit * 0.92 + 0.08)
    core[(r > R * 0.88)] *= np.array([0.5, 0.7, 1.0])                    # thin dark-blue edge
    sp = np.hypot(x + R * 0.30, y - R * 0.34) < R * 0.17
    core[sp] = (255, 255, 255)
    rgb[m] = core[m]; a[m] = 1
    A = a.reshape(H, SS, W, SS).mean((1, 3)); cnt = np.maximum(a.reshape(H, SS, W, SS).sum((1, 3)), 1)
    C = (rgb * a[..., None]).reshape(H, SS, W, SS, 3).sum((1, 3)) / cnt[..., None]
    out = np.zeros((H, W, 4), np.uint8); on = A >= 0.5
    out[on, :3] = np.clip(C[on], 0, 255).astype(np.uint8); out[on, 3] = 255
    # glow: random (not a grid) dither, density falls with distance and fades up the flame; darker blue farther out
    rng = np.random.RandomState(5)
    py, px = np.mgrid[0:H, 0:W]
    ddx = px + 0.5 - FIST[0]; ddy = FIST[1] - (py + 0.5)
    dist = np.hypot(ddx * 0.9, np.where(ddy > 0, ddy * 0.55, ddy * 1.0))
    dens = np.clip(1 - (dist - R * 0.9) / 17.0, 0, 1) ** 2.0 * 0.42
    halo = (~on) & (dens > rng.rand(H, W))
    shade = np.clip(1 - dist / 24.0, 0, 1)[halo][:, None]
    out[halo, :3] = (np.array([10, 40, 190]) * (1 - shade) + np.array([40, 130, 255]) * shade).astype(np.uint8); out[halo, 3] = 255
    # sparks: a stream of single pixels (a few 2 px) drifting up, brighter and denser near the flame
    for k in range(34):
        u = rng.rand() ** 1.3
        sx = FIST[0] + rng.normal(0, 3 + 7 * u) + 4 * math.sin(u * 6 + k); sy = FIST[1] - R - 8 - u * 46 + rng.uniform(-3, 3)
        ix, iy = int(sx), int(sy); c = np.array(ramp(np.array([0.85 - 0.5 * u]))[0], np.uint8)
        for ox, oy in ([(0, 0), (1, 0)] if (k % 7 == 0) else [(0, 0)]):
            if 0 <= ix + ox < W and 0 <= iy + oy < H and out[iy + oy, ix + ox, 3] == 0:
                out[iy + oy, ix + ox] = (*c, 255)
    return Image.fromarray(out, "RGBA")


if __name__ == "__main__":
    od = sys.argv[1]; os.makedirs(od, exist_ok=True)
    g = render(); g.save(os.path.join(od, "UO_Orb_gump.png"))
    body = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "paperdoll", "paperdoll_male_0xc.png")).convert("RGBA")
    bg = Image.new("RGBA", body.size, (30, 30, 40, 255)); bg.alpha_composite(body); bg.alpha_composite(g)
    bg.resize((W * 3, H * 3), Image.NEAREST).save(os.path.join(od, "UO_Orb_gump_preview.png"))
