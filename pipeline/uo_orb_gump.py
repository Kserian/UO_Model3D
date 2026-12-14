"""Paperdoll gump of the blue flame orb (left hand = right side of the image), same canvas as docs/paperdoll/paperdoll_male_0xc.png (260x237)
so it lays over the body 1:1. Binary alpha only (a 1555 gump has no soft alpha): the glow is dithered.

    python uo_orb_gump.py OUT_DIR      -> OUT_DIR/UO_Orb_gump.png (the gump) and OUT_DIR/UO_Orb_gump_preview.png (on the body, x3)
"""
import math, os, sys, random
import numpy as np
from PIL import Image

W, H = 260, 237
FIST = (133.0, 124.0)      # centre of the left fist on the male 0xc paperdoll (measured on docs/paperdoll/paperdoll_male_0xc.png)
R = 7.2                    # px, orb core
SS = 6                     # supersampling


def _noise(shape, cy, cx, seed):
    """smooth value noise 0..1 with its own cell size along y and x (sub-pixels): tall thin cells give the streaks of a flame"""
    rng = np.random.RandomState(seed)
    g = rng.rand(shape[0] // cy + 3, shape[1] // cx + 3)
    ys = np.arange(shape[0]) / cy; xs = np.arange(shape[1]) / cx
    y0 = ys.astype(int); x0 = xs.astype(int); fy = ys - y0; fx = xs - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    top = g[y0][:, x0] * (1 - fx) + g[y0][:, x0 + 1] * fx
    bot = g[y0 + 1][:, x0] * (1 - fx) + g[y0 + 1][:, x0 + 1] * fx
    return top * (1 - fy)[:, None] + bot * fy[:, None]


def _fbm(shape, seed, cy=36, cx=36, oct=4):
    s, amp, tot = 0.0, 1.0, 0.0
    for o in range(oct):
        s = s + amp * _noise(shape, max(2, int(cy / 2 ** o)), max(2, int(cx / 2 ** o)), seed + o); tot += amp; amp *= 0.55
    return s / tot


# colour ramp by flame intensity (1 = hottest)
RAMP = [(0.0, (4, 10, 96)), (0.18, (8, 30, 190)), (0.38, (16, 78, 250)), (0.58, (40, 160, 255)), (0.78, (140, 228, 255)), (1.0, (245, 254, 255))]


def ramp(v):
    v = np.clip(v, 0, 1); out = np.zeros(v.shape + (3,))
    for (p0, c0), (p1, c1) in zip(RAMP, RAMP[1:]):
        m = (v >= p0) & (v <= p1); k = ((v - p0) / (p1 - p0))[m][:, None]
        out[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    return out


def q5(c):
    """a 1555 gump keeps 5 bits per channel: show it as it will look"""
    return (np.clip(c, 0, 255).astype(np.uint8) >> 3) * 8 + 4


def render():
    shape = (H * SS, W * SS)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = (xx + 0.5) / SS - FIST[0]; y = FIST[1] - (yy + 0.5) / SS          # px from the fist, y up
    top = 46.0
    t = np.clip((y - R * 0.1) / top, 0, 1.3)                             # 0 at the core, 1 at the tip
    # domain warp: the flame is shaken sideways by slow noise that grows with height (+ a swirl)
    wx = (_fbm(shape, 3, 150, 90, 3) - 0.5) * 22.0 * t ** 1.1 + 2.0 * np.sin(t * 6.5) * t
    wy = (_fbm(shape, 20, 90, 150, 3) - 0.5) * 9.0 * t
    xs = x - wx; ys = y + wy
    # streaks: tall thin noise cells (the flame is made of vertical filaments)
    st = _fbm(shape, 40, 70, 7, 4)
    st2 = _fbm(shape, 60, 150, 14, 3)
    width = 9.5 * np.sin(np.pi * np.clip(0.06 + 0.94 * np.clip(t, 0, 1), 0, 1) ** 0.7) * (1 - 0.45 * np.clip(t, 0, 1))
    e = 1 - np.abs(xs) / np.maximum(width, 0.25)                         # 1 on the axis, 0 at the edge
    dens = e * 0.85 + (st - 0.5) * 1.3 * (0.35 + t) + (st2 - 0.5) * 0.6 - t * 0.55   # filaments break the edge into licking tongues, higher = thinner
    inflame = (dens > 0.06) & (y > -R * 0.25) & (t < 1.0)
    heat = np.clip(dens * 1.25 - 0.1 * t + 0.25 * (1 - np.clip(t * 1.5, 0, 1)), 0, 1)
    heat = np.clip(heat + (st - 0.5) * 0.35, 0, 1)
    rgb = np.zeros(shape + (3,)); a = np.zeros(shape)
    rgb[inflame] = ramp(heat)[inflame]; a[inflame] = 1
    # detached licks: short extra tongues on both sides (same recipe, other seeds)
    for ox, hh, sd, lean in [(-7.5, 20, 71, -1), (8.0, 26, 83, 1), (-3.0, 14, 97, -1)]:
        tt = np.clip((y - R * 0.4) / hh, 0, 1.2); cx = ox + lean * 5 * tt + (_fbm(shape, sd, 80, 60, 3) - 0.5) * 9 * tt
        w2 = 3.8 * np.sin(np.pi * np.clip(0.08 + 0.92 * np.clip(tt, 0, 1), 0, 1) ** 0.8) * (1 - 0.45 * np.clip(tt, 0, 1))
        e2 = 1 - np.abs(x - cx) / np.maximum(w2, 0.25) + (_fbm(shape, sd + 7, 50, 8, 3) - 0.5) * 0.9 * tt
        m2 = (e2 > 0.08) & (y > R * 0.1) & (tt < 1) & ~inflame
        rgb[m2] = ramp(np.clip(0.18 + 0.5 * e2 - 0.25 * tt, 0, 1))[m2]; a[m2] = 1
    # the core: a plasma ball: swirling veins inside, bright centre, blue rim, specular
    r = np.hypot(x, y); m = r < R
    nz = np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1))
    ang = np.arctan2(y, x)
    veins = _fbm(shape, 130, 14, 14, 3)
    swirl = 0.5 + 0.5 * np.sin(6 * ang + r * 1.6 + veins * 9)
    lit = np.clip(0.25 + 0.65 * nz ** 0.9 + 0.12 * ((-x * 0.5 + y * 0.6) / R) + 0.14 * (swirl - 0.5) * nz, 0, 1)
    core = ramp(lit * 0.95 + 0.05)
    rim = np.clip((r - R * 0.78) / (R * 0.22), 0, 1)
    core = core * (1 - 0.55 * rim)[..., None] + np.array([10, 60, 230]) * (0.55 * rim)[..., None]   # edge: a darker saturated blue
    core[np.hypot(x + R * 0.32, y - R * 0.36) < R * 0.16] = (255, 255, 255)
    rgb[m] = core[m]; a[m] = 1
    A = a.reshape(H, SS, W, SS).mean((1, 3)); cnt = np.maximum(a.reshape(H, SS, W, SS).sum((1, 3)), 1)
    C = (rgb * a[..., None]).reshape(H, SS, W, SS, 3).sum((1, 3)) / cnt[..., None]
    out = np.zeros((H, W, 4), np.uint8); on = A >= 0.5
    out[on, :3] = q5(C[on]); out[on, 3] = 255
    # glow: random dither, density falls with distance (stronger around the orb and the bottom of the flame), colour darkens outwards
    rng = np.random.RandomState(5)
    py, px = np.mgrid[0:H, 0:W]
    ddx = px + 0.5 - FIST[0]; ddy = FIST[1] - (py + 0.5)
    dist = np.hypot(ddx * 0.9, np.where(ddy > 0, ddy * 0.5, ddy * 0.95))
    dens = np.clip(1 - (dist - R * 0.9) / 15.0, 0, 1) ** 2.6 * 0.20
    halo = (~on) & (dens > rng.rand(H, W))
    shade = np.clip(1 - dist / 22.0, 0, 1)[halo][:, None] ** 1.5
    out[halo, :3] = q5(np.array([4, 14, 100]) * (1 - shade) + np.array([22, 80, 215]) * shade); out[halo, 3] = 255
    # embers: a stream of pixels drifting up; the brightest have a short fading trail below them
    for k in range(46):
        u = rng.rand() ** 1.25
        sx = FIST[0] + rng.normal(0, 2.5 + 8 * u) + 5 * math.sin(u * 5.5 + k); sy = FIST[1] - R - 6 - u * 54 + rng.uniform(-3, 3)
        ix, iy = int(sx), int(sy); bright = 0.9 - 0.55 * u + rng.uniform(-0.1, 0.1)
        for tr in range(3 if (k % 5 == 0) else 1):
            px_, py_ = ix, iy + tr
            if 0 <= px_ < W and 0 <= py_ < H and out[py_, px_, 3] == 0:
                out[py_, px_, :3] = q5(ramp(np.array([bright - 0.3 * tr]))[0]); out[py_, px_, 3] = 255
    return Image.fromarray(out, "RGBA")


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# "velvet" style: smooth flowing tongues (S-curves), a soft luminous core that melts into the flame, shading across every tongue (hot lit middle -> deep rim), no hard outline.
# Binary alpha: the coverage of a pixel is turned into colour instead (an edge pixel is mixed with the deep blue of the rim), so the edge reads as soft on a dark ground.
VR = 7.0                    # px, radius of the luminous core


def _smooth(a, b, x):
    x = np.clip((x - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


VELVET = [(0.0, (3, 8, 70)), (0.15, (6, 22, 150)), (0.35, (12, 60, 225)), (0.55, (34, 130, 255)), (0.75, (110, 210, 255)), (0.90, (190, 240, 255)), (1.0, (240, 252, 255))]


def vramp(v):
    v = np.clip(v, 0, 1); out = np.zeros(v.shape + (3,))
    for (p0, c0), (p1, c1) in zip(VELVET, VELVET[1:]):
        m = (v >= p0) & (v <= p1); k = ((v - p0) / (p1 - p0))[m][:, None]
        out[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    return out


def render_velvet():
    SSv = 8
    shape = (H * SSv, W * SSv)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = (xx + 0.5) / SSv - FIST[0]; y = FIST[1] - (yy + 0.5) / SSv
    # flowing tongues: (axis x as a function of t, height, width at the belly, tip sharpness). A main teardrop with an S-curve and two slender wisps that bow outwards and come back in
    sin = np.sin; pi = math.pi
    tongues = [(lambda t: 3.2 * sin(2.0 * pi * t * 0.85 + 0.4) * _smooth(0, 0.7, t) - 0.6 * t, 42, 7.8, 1.25),
               (lambda t: -5.6 - 4.2 * sin(pi * np.clip(t, 0, 1) * 0.95) + 6.5 * t ** 2, 30, 3.9, 1.5),
               (lambda t: 6.0 + 4.6 * sin(pi * np.clip(t, 0, 1) * 0.95) - 7.5 * t ** 2, 34, 4.2, 1.5),
               (lambda t: -2.8 + 2.5 * sin(2.4 * pi * np.clip(t, 0, 1)) , 22, 3.0, 1.6)]
    heat = np.zeros(shape); cov = np.zeros(shape)
    for axf, top, wb, tip in tongues:
        t = (y + 4.5) / top                                              # 0 at the root (a little below the fist centre), 1 at the tip
        tc = np.clip(t, 0, 1)
        axis = axf(tc)
        w = wb * _smooth(0.0, 0.26, tc) * (1 - tc) ** tip + 1e-3          # round belly, a long needle tip
        u = np.abs(x - axis) / w                                          # 0 on the axis, 1 at the edge
        ins = (u < 1) & (t > 0) & (t < 1)
        uc = np.clip(u, 0, 1)
        # shading across the tongue: lit in the middle, falling smoothly to a deep rim; hotter near the root, cooler to the tip; a soft bright ridge on the lit (left) side
        lit = (1 - uc ** 1.5) * (1 - 0.70 * tc ** 0.85)
        ridge = np.exp(-(((x - axis) / w + 0.30) / 0.24) ** 2) * 0.24 * (1 - tc) ** 1.1
        h = np.clip(lit + ridge, 0, 1)
        upd = ins & (h > heat)
        heat = np.where(upd, h, heat); cov = np.maximum(cov, ins.astype(float))
    # luminous core: a soft sphere that melts into the flame: bright top (merges with the flame), the lower rim a little darker = the volume; no ring, no dot
    r = np.hypot(x, y); core = r < VR
    nz = np.sqrt(np.clip(1 - (r / VR) ** 2, 0, 1))
    ch = np.clip(0.34 + 0.52 * nz ** 1.0 + 0.30 * np.clip(y / VR + 0.2, 0, 1) * (1 - nz) + 0.10 * ((-x * 0.5 + y * 0.6) / VR), 0, 1)
    heat = np.where(core, np.maximum(heat, ch), heat); cov = np.maximum(cov, core.astype(float))
    rgb = vramp(heat)
    # supersampled coverage and premultiplied colour
    A = cov.reshape(H, SSv, W, SSv).mean((1, 3)); cnt = np.maximum(cov.reshape(H, SSv, W, SSv).sum((1, 3)), 1)
    C = (rgb * cov[..., None]).reshape(H, SSv, W, SSv, 3).sum((1, 3)) / cnt[..., None]
    out = np.zeros((H, W, 4), np.uint8); on = A >= 0.34
    rim = np.array([4, 14, 96])
    edge = np.clip((A - 0.34) / 0.5, 0, 1)[..., None]                    # a pixel covered only partly is mixed with the deep rim colour: a soft edge without alpha
    Cm = C * edge + rim * (1 - edge) * 0.9 + C * (1 - edge) * 0.1
    out[on, :3] = q5(Cm[on]); out[on, 3] = 255
    # delicate halo: only close to the flame, a fine low-density dither of the deep blue, fading with the distance
    rng = np.random.RandomState(11)
    py, px = np.mgrid[0:H, 0:W]
    ddx = px + 0.5 - FIST[0]; ddy = FIST[1] - (py + 0.5)
    dist = np.hypot(ddx * 0.85, np.where(ddy > 0, (ddy - 6) * 0.45, ddy * 1.0))
    dens = np.clip(1 - (dist - 5.5) / 13.0, 0, 1) ** 2.4 * 0.20
    halo = (~on) & (dens > rng.rand(H, W))
    sh = np.clip(1 - dist / 16.0, 0, 1)[halo][:, None] ** 1.3
    out[halo, :3] = q5(np.array([3, 12, 85]) * (1 - sh) + np.array([18, 70, 200]) * sh); out[halo, 3] = 255
    # a few sparks drifting up on a gentle curve
    for k in range(14):
        u = rng.rand() ** 1.1
        sx = FIST[0] + 3.0 * math.sin(u * 5 + k) + rng.normal(0, 1.5 + 4 * u); sy = FIST[1] - 6 - u * 52 + rng.uniform(-2, 2)
        ix, iy = int(sx), int(sy); c = q5(vramp(np.array([0.82 - 0.45 * u]))[0])
        if 0 <= ix < W and 0 <= iy < H and out[iy, ix, 3] == 0:
            out[iy, ix, :3] = c; out[iy, ix, 3] = 255
    return Image.fromarray(out, "RGBA")


if __name__ == "__main__":
    od = [a for a in sys.argv[1:] if not a.startswith("--")][0]; os.makedirs(od, exist_ok=True)
    g = (render() if "--filament" in sys.argv else render_velvet()); g.save(os.path.join(od, "UO_Orb_gump.png"))
    body = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "paperdoll", "paperdoll_male_0xc.png")).convert("RGBA")
    bg = Image.new("RGBA", body.size, (30, 30, 40, 255)); bg.alpha_composite(body); bg.alpha_composite(g)
    bg.resize((W * 3, H * 3), Image.NEAREST).save(os.path.join(od, "UO_Orb_gump_preview.png"))
