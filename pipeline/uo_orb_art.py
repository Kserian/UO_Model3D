"""Backpack art (item art, 34x34) of the orb: a glass-like ball with swirling patterns inside, no flames, in every colour of uo_orb.py.

    python uo_orb_art.py OUT_DIR [--color=<name>]      -> OUT_DIR/<colour>/UO_Orb_art_<colour>.png for every colour (or one)
Binary alpha (a 1555 art has no soft alpha): the rim is a darker version of the ramp. The colour ramp is the one of the gump (uo_orb_gump.colour_stops)."""
import math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uo_orb_gump as G

SIZE = 34
R = 15.0                   # px, radius of the ball (34 px canvas; 44 / R 19.5 was too big in the backpack)
CX, CY = 17.0, 17.3        # centre (a little low: the highlight and the rim light need room above)
SS = 12


def render(color="blue"):
    G.STOPS[0], rim_c = G.colour_stops(color)
    n = SIZE * SS
    yy, xx = np.mgrid[0:n, 0:n]
    x = ((xx + 0.5) / SS - CX) / R; y = (CY - (yy + 0.5) / SS) / R          # unit disk, y up
    r2 = x * x + y * y; cov = (r2 < 1.0).astype(float)
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    # the patterns live on the sphere: the plane coordinates are stretched towards the rim so the veins wrap round the ball
    k = 1.0 / (0.45 + 0.55 * z)
    px, py = x * k, y * k
    ph = 3.3 * px + 1.9 * np.sin(1.7 * py + 1.1) + 0.7 * np.sin(2.6 * px - 2.1 * py + 0.4)      # a few wide, smooth ribbons
    v1 = np.exp(-(np.sin(ph) / 0.17) ** 2)                                   # thin glowing veins
    ph2 = 2.7 * py - 1.6 * np.sin(1.9 * px + 0.7) + 0.6 * np.sin(3.2 * (px + py) + 2.0)
    v2 = np.exp(-(np.sin(ph2) / 0.20) ** 2) * 0.7
    ang = np.arctan2(y - 0.14, x + 0.12); rad = np.hypot(x + 0.12, y - 0.14)
    v3 = np.exp(-(np.sin(2.0 * ang + 5.2 * rad + 0.9 * np.sin(3 * px)) / 0.26) ** 2) * 0.8 * np.exp(-rad * 0.9)   # a soft spiral arm round an off-centre eye
    veins = np.clip(np.maximum(np.maximum(v1, v2), v3), 0, 1)
    heat = 0.10 + 0.30 * z ** 1.2 + 0.58 * veins * (0.35 + 0.65 * z) + 0.10 * np.exp(-rad * 3.0) - 0.08 * np.clip(-y, 0, 1)   # a deep ball lit from inside: dark body, glowing veins and a bright eye
    heat *= 0.55 + 0.45 * (1 - np.clip((np.sqrt(r2) - 0.78) / 0.22, 0, 1) ** 1.1)                  # a darker rim
    # rim light low right (refraction) and a glassy highlight top left
    rl = np.exp(-(((np.sqrt(r2) - 0.90) / 0.07) ** 2)) * np.clip(0.5 * x - 0.8 * y, 0, 1)
    heat = np.maximum(heat, 0.62 * rl)
    hi = (((x + 0.40) / 0.22) ** 2 + ((y - 0.46) / 0.12) ** 2) < 1
    hi2 = np.hypot(x - 0.52, y + 0.50) < 0.06
    heat = np.where(hi | hi2, 1.0, heat)
    # motes: small bright specks inside
    rng = np.random.RandomState(4)
    for _ in range(9):
        a = rng.uniform(0, 6.283); d = rng.uniform(0.1, 0.78)
        mx, my = d * math.cos(a), d * math.sin(a)
        heat = np.where(np.hypot(x - mx, y - my) < 0.045, np.maximum(heat, 0.92), heat)
    rgb = G.vramp(np.clip(heat, 0, 1))
    A = cov.reshape(SIZE, SS, SIZE, SS).mean((1, 3)); cnt = np.maximum(cov.reshape(SIZE, SS, SIZE, SS).sum((1, 3)), 1)
    C = (rgb * cov[..., None]).reshape(SIZE, SS, SIZE, SS, 3).sum((1, 3)) / cnt[..., None]
    out = np.zeros((SIZE, SIZE, 4), np.uint8); on = A >= 0.4
    edge = np.clip((A - 0.4) / 0.5, 0, 1)[..., None]
    rim = np.array(rim_c) * 0.8                                              # the outline: the deepest colour of the ramp, a little darker
    Cm = C * edge + rim * (1 - edge)
    out[on, :3] = G.q5(Cm[on]); out[on, 3] = 255
    return Image.fromarray(out, "RGBA")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    od = args[0]
    import uo_recolor
    colors = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--color=")] or list(uo_recolor.palettes("uo_orb.py"))
    for c in colors:
        os.makedirs(os.path.join(od, c), exist_ok=True)
        render(c).save(os.path.join(od, c, "UO_Orb_art_%s.png" % c))
