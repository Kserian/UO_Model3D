"""Recolour a rendered orb / aura layer instead of rendering it again (seconds instead of minutes).

    python uo_recolor.py orb  <blue frames dir> <colour> <out.vd>      frames dir = <render>/clothing/frames of a BLUE render (the default palette)
    python uo_recolor.py aura <blue frames dir> <colour> <out.vd>
    python uo_recolor.py compare <recoloured frames dir> <rendered frames dir>   (only with --png: see below)
    add  --png <dir>  to also save the recoloured PNG frames there (the comparison needs them)

The effects are pure emission and the pixel colour is the palette colour as is, so every pixel sits on the blue ramp of the effect: its position on the ramp
(the green channel: tip -> mid -> core for the orb, tail -> head for the aura) is looked up on the ramp of the other palette. Colours: PALETTES of uo_orb.py / uo_aura.py."""
import ast, os, re, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uo_vd_writer as W

HERE = os.path.dirname(os.path.abspath(__file__))


def palettes(script):
    src = open(os.path.join(HERE, script)).read()
    i = src.index("PALETTES = "); j = src.index("COLOR_NAME")
    return ast.literal_eval(src[i + len("PALETTES = "):j].strip())


def _orb_lut(pal, dim=False):
    """every colour the orb shader can make with this palette: ramp position s (tip -> mid -> core) x facing f (1 = facing the camera, 0 = edge-on, darkened by the palette's edge colour) x tongue brightness k"""
    c, m, t, e = [np.array(x, np.float32) for x in pal]
    s = np.linspace(0, 1, 129)[:, None, None, None]; f = np.linspace(0, 1, 25)[None, :, None, None]; k = np.array([0.88, 1.0])[None, None, :, None]
    base = np.where(s < 0.5, t + (m - t) * (s / 0.5), m + (c - m) * ((s - 0.5) / 0.5))
    q = 0.3 ** (1 / 2.2) if dim else 1.0                                 # last frame of a death: emission strength 0.3 (the display curve makes it 0.58 in pixel colour)
    o = np.linspace(0.55, 1.0, 10)[None, None, None, :, None]               # darkening of the outline pixels (pixel space)
    return np.clip(base[..., None, :] * k[..., None, :] * (f + (1 - f) * e)[..., None, :] * q * o, 0, 1).reshape(-1, 3)


def _aura_lut(pal):
    """colours the aura can have: dash position e (tail -> head) on the palette ramp (linear, shown through the sRGB curve) x the darkening of the outline pixels k (pixel space)"""
    c, e = [np.array(x, np.float32) for x in pal]
    s = np.linspace(0, 1, 129)[:, None, None]; k = np.linspace(0.3, 1.0, 29)[None, :, None]
    lin = e + (c - e) * s
    return np.clip(np.power(lin, 1 / 2.2) * k, 0, 1).reshape(-1, 3)


def recolor(px, kind, pal, src, dim=False):
    """px: HxWx4 uint8 of the blue render -> the same pixels on the ramp of the palette `pal`.
    orb: per pixel the (ramp position, facing, brightness) of the blue shader that gives that colour is searched, and the same triple is evaluated with the new palette;
    aura: the same with (position tail -> head, outline darkening)"""
    out = px.copy(); m = px[..., 3] > 0
    c = px[..., :3].astype(np.float32) / 255.0
    if kind == "orb":
        from scipy.spatial import cKDTree
        key = (id(src), dim)
        if key not in _CACHE:
            _CACHE[key] = cKDTree(_orb_lut(src, dim))
        cols, inv = np.unique(px[..., :3][m], axis=0, return_inverse=True)
        _, ix = _CACHE[key].query(cols.astype(np.float32) / 255.0)
        new = _orb_lut(pal, dim)[ix][inv.reshape(-1)]
    else:
        from scipy.spatial import cKDTree
        key = (id(src), "aura")
        if key not in _CACHE:
            _CACHE[key] = cKDTree(_aura_lut(src))
        cols, inv = np.unique(px[..., :3][m], axis=0, return_inverse=True)
        _, ix = _CACHE[key].query(cols.astype(np.float32) / 255.0)
        new = _aura_lut(pal)[ix][inv.reshape(-1)]
    out[..., :3][m] = np.clip(new * 255 + 0.5, 0, 255).astype(np.uint8)
    return out


_CACHE = {}


def main():
    a = [x for x in sys.argv[1:]]
    png = None
    if "--png" in a:
        i = a.index("--png"); png = a[i + 1]; del a[i:i + 2]
    kind, frames, color, out = a
    pals = palettes("uo_orb.py" if kind == "orb" else "uo_aura.py"); pal, src = pals[color], pals["blue"]
    blocks = {}
    for adir in sorted(os.listdir(frames)):
        act = int(adir[:2])
        for d in range(5):
            fs = sorted(os.listdir(os.path.join(frames, adir, "dir%d" % d)))
            fr = []
            for n, f in enumerate(fs):
                dim = kind == "orb" and act in (21, 22) and n == len(fs) - 1
                px = recolor(np.array(Image.open(os.path.join(frames, adir, "dir%d" % d, f)).convert("RGBA")), kind, pal, src, dim)
                fr.append(px)
                if png:
                    os.makedirs(os.path.join(png, adir, "dir%d" % d), exist_ok=True)
                    Image.fromarray(px).save(os.path.join(png, adir, "dir%d" % d, f))
            blocks[(act, d)] = fr
    W.write_vd(out, blocks, anim_type=2, anchor=(128, 192))
    print("wrote", out, sum(len(v) for v in blocks.values()), "frames")


def compare(a_dir, b_dir):
    dm = []; mism = 0; tot = 0
    for adir in sorted(os.listdir(a_dir)):
        for d in range(5):
            for f in sorted(os.listdir(os.path.join(a_dir, adir, "dir%d" % d))):
                A = np.array(Image.open(os.path.join(a_dir, adir, "dir%d" % d, f)).convert("RGBA")).astype(int)
                B = np.array(Image.open(os.path.join(b_dir, adir, "dir%d" % d, f)).convert("RGBA")).astype(int)
                ma, mb = A[..., 3] > 0, B[..., 3] > 0
                mism += int((ma ^ mb).sum()); tot += int((ma | mb).sum())
                both = ma & mb
                if both.any(): dm.append(np.abs(A[..., :3][both] - B[..., :3][both]).mean(1))
    dm = np.concatenate(dm)
    print("pixels in either mask %d, mask mismatch %.2f%%; colour |diff| (0-255): mean %.1f, median %.1f, p90 %.1f, p99 %.1f" % (tot, 100 * mism / tot, dm.mean(), np.median(dm), np.percentile(dm, 90), np.percentile(dm, 99)))


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        main()
