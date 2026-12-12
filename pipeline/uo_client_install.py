"""Install a wearable item made of a .vd layer into the (Nelderim ClassicUO) client folder: animation, item, art, paperdoll gump.

    python uo_client_install.py <client_dir> <layer.vd> [--dry-run] [--local 590] [--anim-id 1900] [--tile 44521] [--layer 2] [--name "UO Aura"]

What it writes (every changed file is first copied to <file>.bak-aura, once; running it again does nothing):
  anim2.mul / anim2.idx   the 35 x 5 animation blocks of the .vd appended, idx entries of local id --local (people range, 400..600)
  Bodyconv.def            "<anim-id>  <local>  -1 -1 -1 -1": the item animation id -> anim2 local id
  mobtypes.txt            "<anim-id> EQUIPMENT 0"
  tiledata.mul            item <tile>: name, flags Wearable, Layer, Animation <anim-id>, weight 1
  art.mul / artidx.mul    item art of <tile> = one frame of the animation (the one with the most pixels, direction 0)
  Gumpart.mul / Gumpidx.mul and gumpartLegacyMUL.uop
                          paperdoll gumps 50000 + anim-id (male) and 60000 + anim-id (female): the same frame, scaled, thick enough to click
                          (ClassicUO reads the .uop when it is there, the .mul only without it, so both are written)
No other file is touched. Layer 2 (TwoHanded) is drawn on top in 7 of 8 directions (Cloak, layer 20, only when the back is to the camera: ClassicUO
Game/Data/LayerOrder.cs); a shield or two-handed weapon cannot be worn together with it (same layer).
"""
import argparse, os, shutil, struct, sys, zlib
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "vdtool"))
from uo_vd_writer import rgb_to_c15, c15_to_rgb      # noqa: E402

WEARABLE = 0x00400000
PEOPLE_BASE = 35000                                    # idx entry of local id 400; 175 entries (35 actions x 5 directions) per id
GUMP_W, GUMP_H = 260, 237


# ---------------------------------------------------------------- .vd
def read_vd(path):
    d = open(path, "rb").read()
    magic, typ = struct.unpack_from("<hh", d, 0)
    assert magic == 6 and typ == 2, "not a people / equipment .vd (35 actions)"
    blobs = []
    for i in range(175):
        look, ln, extra = struct.unpack_from("<iii", d, 4 + 12 * i)
        blobs.append((d[look:look + ln] if look >= 0 and ln > 0 else None, extra))
    return blobs


def best_frame(vd_path):
    """RGBA image of the frame with the most pixels in direction 0 (facing the camera) of the stand action (falls back to walk, combat idle)"""
    import vdtool
    _, blocks = vdtool.read_vd(vd_path)
    best = None
    for act in (4, 0, 7):
        blk = blocks[act * 5]
        for fr in blk["frames"]:
            im = vdtool.frame_rgba(fr, blk["palette"])
            n = int((im[..., 3] > 0).sum())
            if n and (best is None or n > best[0]):
                best = (n, im, (fr["cx"], fr["cy"] + fr["h"]))        # the anchor (the character's ground point) in the picture
        if best:
            break
    return best[1], best[2]


def crop_alpha(im):
    ys, xs = np.nonzero(im[..., 3] > 0)
    return im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


# ---------------------------------------------------------------- art.mul item entry
def art_entry(im):
    h, w = im.shape[:2]
    rows, lookup, pos = [], [], 0
    for y in range(h):
        lookup.append(pos)
        row = []
        x = 0
        while x < w:
            if im[y, x, 3] == 0:
                x += 1
                continue
            s = x
            while x < w and im[y, x, 3] > 0:
                x += 1
            px = rgb_to_c15(im[y, s:x, :3]).astype("<u2")
            row.append((s, x - s, px))
        out, last = [], 0
        for s, n, px in row:
            out.append(struct.pack("<HH", s - last, n) + px.tobytes()); last = s + n
        out.append(struct.pack("<HH", 0, 0))
        rows.append(b"".join(out)); pos += sum(len(r) for r in out) // 2
    return struct.pack("<ihh", 0, w, h) + struct.pack("<%dH" % h, *lookup) + b"".join(rows)


def decode_art(d):
    flag, w, h = struct.unpack_from("<ihh", d, 0)
    look = struct.unpack_from("<%dH" % h, d, 8)
    base = 8 + 2 * h
    im = np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        p = base + 2 * look[y]; x = 0
        while True:
            xo, n = struct.unpack_from("<HH", d, p); p += 4
            if xo + n == 0:
                break
            x += xo
            c = np.frombuffer(d[p:p + 2 * n], "<u2"); p += 2 * n
            im[y, x:x + n, :3] = c15_to_rgb(c & 0x7FFF); im[y, x:x + n, 3] = 255; x += n
    return im


# ---------------------------------------------------------------- gump
def body_metrics(client):
    """centre x and feet y of the male body gump 12 and its height in px (the 1.83 m body of the model stands there)"""
    gi = open(os.path.join(client, "Gumpidx.mul"), "rb").read()
    lk, ln, ex = struct.unpack_from("<iii", gi, 12 * 12)
    with open(os.path.join(client, "Gumpart.mul"), "rb") as f:
        f.seek(lk); body = decode_gump(f.read(ln), ex >> 16, ex & 0xFFFF)
    ys, xs = np.nonzero(body[..., 3] > 0)
    return float(xs.mean()), int(ys.max()), int(ys.max() - ys.min())


def gump_payload(im, anchor, metrics):
    """paperdoll gump (260 x 237): the frame scaled to the size of the body gump and put round it by the anchor (like the layer in the game), one pixel thicker
    (a thin line cannot be clicked in the paperdoll); returns (payload, rgba)"""
    cx_body, feet_y, body_h = metrics
    s = body_h / 1.83 / 36.0                                   # the render is 36 px per m
    sh, sw = int(round(im.shape[0] * s)), int(round(im.shape[1] * s))
    big = np.asarray(Image.fromarray(im).resize((sw, sh), Image.NEAREST))
    ox, oy = int(round(cx_body - anchor[0] * s)), int(round(feet_y - anchor[1] * s))
    canvas = np.zeros((GUMP_H, GUMP_W, 4), np.uint8)
    y0, x0 = max(oy, 0), max(ox, 0); y1, x1 = min(oy + sh, GUMP_H), min(ox + sw, GUMP_W)
    canvas[y0:y1, x0:x1] = big[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    m = canvas[..., 3] > 0
    from scipy import ndimage
    near = ndimage.distance_transform_edt(~m, return_indices=True)
    idx = near[1]
    thick = near[0] <= 1.0
    canvas = canvas[idx[0], idx[1]]
    canvas[..., 3] = np.where(thick, 255, 0)
    canvas[~thick, :3] = 0
    offs, rows, pos = [], [], GUMP_H
    for y in range(GUMP_H):
        offs.append(pos)
        runs, x = [], 0
        while x < GUMP_W:
            a = canvas[y, x, 3] > 0; s0 = x
            while x < GUMP_W and (canvas[y, x, 3] > 0) == a:
                x += 1
            if a:
                col = rgb_to_c15(canvas[y, s0:x, :3]); prev, cnt = None, 0
                for c in list(col) + [None]:                   # runs of one colour
                    if c == prev:
                        cnt += 1; continue
                    if prev is not None:
                        runs.append(struct.pack("<HH", int(prev), cnt))
                    prev, cnt = c, 1
            else:
                runs.append(struct.pack("<HH", 0, x - s0))
        rows.append(b"".join(runs)); pos += len(rows[-1]) // 4
    return struct.pack("<%di" % GUMP_H, *offs) + b"".join(rows), canvas


def decode_gump(payload, w=GUMP_W, h=GUMP_H):
    rows = struct.unpack_from("<%di" % h, payload, 0)
    im = np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        p = rows[y] * 4; x = 0
        while x < w:
            c, n = struct.unpack_from("<HH", payload, p); p += 4
            if c:
                im[y, x:x + n, :3] = c15_to_rgb(c & 0x7FFF); im[y, x:x + n, 3] = 255
            x += n
    return im


# ---------------------------------------------------------------- UOP (gumpartLegacyMUL.uop)
def jenkins(s):
    """UOP file name hash (Bob Jenkins lookup3 hashlittle2, both words)"""
    s = s.encode(); M = 0xffffffff
    rot = lambda x, k: ((x << k) | (x >> (32 - k))) & M
    n = len(s); a = b = c = (0xDEADBEEF + n) & M; i = 0
    while n - i > 12:
        a = (a + int.from_bytes(s[i:i + 4], "little")) & M; b = (b + int.from_bytes(s[i + 4:i + 8], "little")) & M; c = (c + int.from_bytes(s[i + 8:i + 12], "little")) & M
        a = (a - c) & M; a ^= rot(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= rot(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= rot(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= rot(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= rot(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= rot(b, 4); b = (b + a) & M
        i += 12
    if n - i > 0:
        r = s[i:] + b"\0" * (12 - (n - i))
        a = (a + int.from_bytes(r[0:4], "little")) & M; b = (b + int.from_bytes(r[4:8], "little")) & M; c = (c + int.from_bytes(r[8:12], "little")) & M
        c ^= b; c = (c - rot(b, 14)) & M
        a ^= c; a = (a - rot(c, 11)) & M
        b ^= a; b = (b - rot(a, 25)) & M
        c ^= b; c = (c - rot(b, 16)) & M
        a ^= c; a = (a - rot(c, 4)) & M
        b ^= a; b = (b - rot(a, 14)) & M
        c ^= b; c = (c - rot(b, 24)) & M
    return (b << 32) | c


def uop_gump_name(i):
    return "build/gumpartlegacymul/%08d.tga" % i


def uop_blocks(data):
    ver, sig, nxt, cap, cnt = struct.unpack_from("<IIQII", data, 4)
    off, out = nxt, []
    while off:
        nc, nn = struct.unpack_from("<IQ", data, off)
        out.append((off, nc, nn))
        off = nn
    return cap, cnt, out


def uop_find(data, gid):
    h = jenkins(uop_gump_name(gid)); cap, cnt, blocks = uop_blocks(data)
    for off, nc, nn in blocks:
        for k in range(nc):
            e = struct.unpack_from("<QIIIQIH", data, off + 12 + 34 * k)
            if e[0] and e[4] == h:
                return e
    return None


def uop_read_gump(data, gid):
    e = uop_find(data, gid)
    if e is None:
        return None
    o, hl = e[0], e[1]
    w, h = struct.unpack_from("<II", data, o + hl)
    return w, h, data[o + hl + 8:o + hl + e[3]]


def uop_add_gumps(path, gumps, template_id):
    """append gumps {id: (w, h, payload)} to the .uop: data at the end of the file, entries in free slots of the last block"""
    data = bytearray(open(path, "rb").read())
    cap, cnt, blocks = uop_blocks(data)
    tpl = uop_find(data, template_id)
    header = bytes(data[tpl[0]:tpl[0] + tpl[1]])                  # the 12 bytes in front of every gump: copied from an existing one
    off, nc, nn = blocks[-1]
    assert nc + len(gumps) <= cap, "the last block of the .uop is full (not handled)"
    for gid, (w, h, payload) in sorted(gumps.items()):
        if uop_find(bytes(data), gid):
            continue
        body = struct.pack("<II", w, h) + payload
        pos = len(data)
        data += header + body
        ent = struct.pack("<QIIIQIH", pos, len(header), len(body) + 0, len(body), jenkins(uop_gump_name(gid)),
                          zlib.adler32(header + body) & 0xffffffff, 0)
        struct.pack_into("<I", data, off, nc + 1)
        data[off + 12 + 34 * nc:off + 12 + 34 * (nc + 1)] = ent
        nc += 1; cnt += 1
        struct.pack_into("<I", data, 24, cnt)
    open(path, "wb").write(bytes(data))


# ---------------------------------------------------------------- tiledata
def tiledata_set(path, tile, name, layer, anim):
    d = bytearray(open(path, "rb").read())
    off = 512 * (4 + 32 * 30) + (tile // 32 + 1) * 4 + tile * 41
    flags, = struct.unpack_from("<Q", d, off)
    assert flags == 0 and d[off + 21] == 0 and struct.unpack_from("<H", d, off + 12)[0] == 0, "tile %d is not free" % tile
    nm = name.encode("latin-1")[:19]
    rec = struct.pack("<QBBHBBHBBBBB", WEARABLE, 1, layer, 0, 0, 0, anim, 0, 0, 0, 0, 1) + nm + b"\0" * (20 - len(nm))
    d[off:off + 41] = rec
    open(path, "wb").write(bytes(d))


def tiledata_get(path, tile):
    d = open(path, "rb").read()
    off = 512 * (4 + 32 * 30) + (tile // 32 + 1) * 4 + tile * 41
    flags, weight, quality, misc, unk2, qty, anim, unk3, hue, stack, value, height = struct.unpack_from("<QBBHBBHBBBBB", d, off)
    return dict(flags=flags, layer=quality, anim=anim, name=d[off + 21:off + 41].split(b"\0")[0].decode("latin-1"))


# ---------------------------------------------------------------- the installer
def backup(path):
    if not os.path.exists(path + ".bak-aura"):
        shutil.copy2(path, path + ".bak-aura")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("client"); ap.add_argument("vd")
    ap.add_argument("--local", type=int, default=590, help="free local id in anim2 (people range 400..600)")
    ap.add_argument("--anim-id", type=int, default=1900, help="animation id of the item (tiledata Animation, Bodyconv object)")
    ap.add_argument("--tile", type=int, default=44521, help="item tile id (free in tiledata and art)")
    ap.add_argument("--layer", type=int, default=2, help="2 = TwoHanded (on top in 7 of 8 directions), 20 = Cloak (on top with the back to the camera)")
    ap.add_argument("--name", default="UO Aura")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    C = lambda n: os.path.join(a.client, n)
    blobs = read_vd(a.vd)
    frame, anchor = best_frame(a.vd)
    payload, gump_rgba = gump_payload(frame, anchor, body_metrics(a.client))
    art = art_entry(crop_alpha(frame))

    # --- checks first (nothing is written on a failure)
    idx = open(C("anim2.idx"), "rb").read()
    base = PEOPLE_BASE + (a.local - 400) * 175
    assert 400 <= a.local <= 600 and (base + 175) * 12 <= len(idx)
    assert all(struct.unpack_from("<iii", idx, 12 * (base + i))[0] < 0 for i in range(175)) or os.path.exists(C("anim2.mul.bak-aura")), "anim2 local id %d is not free" % a.local
    bc = open(C("Bodyconv.def"), encoding="latin-1").read()
    if os.path.exists(C("anim2.mul.bak-aura")):
        print("already installed (anim2.mul.bak-aura exists): nothing to do"); return
    for line in bc.split("\n"):
        t = line.split("#")[0].split()
        if len(t) >= 2 and t[0].lstrip("-").isdigit() and (int(t[0]) == a.anim_id or (len(t) > 1 and t[1] == str(a.local))):
            sys.exit("Bodyconv.def already uses object %d or anim2 id %d: %s" % (a.anim_id, a.local, line))
    ti = tiledata_get(C("tiledata.mul"), a.tile)
    assert ti["flags"] == 0 and not ti["name"], "tile %d is not free" % a.tile
    aidx = open(C("artidx.mul"), "rb").read()
    assert struct.unpack_from("<iii", aidx, 12 * (0x4000 + a.tile))[0] < 0, "art of tile %d exists" % a.tile
    gidx = open(C("Gumpidx.mul"), "rb").read()
    gids = {50000 + a.anim_id: None, 60000 + a.anim_id: None}
    for g in gids:
        assert struct.unpack_from("<iii", gidx, 12 * g)[0] < 0, "gump %d exists" % g
    print("anim2 local %d, object %d, tile %d (0x%X), layer %d, gumps %s, art %dx%d, gump pixels %d" % (
        a.local, a.anim_id, a.tile, a.tile, a.layer, sorted(gids), art and struct.unpack_from("<hh", art, 4)[0], struct.unpack_from("<hh", art, 4)[1],
        int((gump_rgba[..., 3] > 0).sum())))
    if a.dry_run:
        return

    # --- animation
    for n in ("anim2.mul", "anim2.idx", "Bodyconv.def", "mobtypes.txt", "tiledata.mul", "art.mul", "artidx.mul", "Gumpart.mul", "Gumpidx.mul", "gumpartLegacyMUL.uop"):
        if os.path.exists(C(n)):
            backup(C(n))
    idx = bytearray(idx)
    with open(C("anim2.mul"), "ab") as f:
        for i, (b, extra) in enumerate(blobs):
            if b is None:
                continue
            pos = f.tell()
            f.write(b)
            struct.pack_into("<iii", idx, 12 * (base + i), pos, len(b), extra)
    open(C("anim2.idx"), "wb").write(bytes(idx))
    with open(C("Bodyconv.def"), "ab") as f:
        f.write(("\r\n%d\t%d\t-1\t-1\t-1\t-1\t# %s" % (a.anim_id, a.local, a.name)).encode())
    with open(C("mobtypes.txt"), "ab") as f:
        f.write(("\r\n%d\tEQUIPMENT\t0\t# %s" % (a.anim_id, a.name)).encode())
    # --- item, art
    tiledata_set(C("tiledata.mul"), a.tile, a.name, a.layer, a.anim_id)
    aidx = bytearray(aidx)
    with open(C("art.mul"), "ab") as f:
        pos = f.tell(); f.write(art)
    struct.pack_into("<iii", aidx, 12 * (0x4000 + a.tile), pos, len(art), 0)
    open(C("artidx.mul"), "wb").write(bytes(aidx))
    # --- gumps (male 50000 + id, female 60000 + id: the same picture)
    gidx = bytearray(gidx)
    with open(C("Gumpart.mul"), "ab") as f:
        for g in gids:
            pos = f.tell(); f.write(payload)
            struct.pack_into("<iii", gidx, 12 * g, pos, len(payload), (GUMP_W << 16) | GUMP_H)
    open(C("Gumpidx.mul"), "wb").write(bytes(gidx))
    if os.path.exists(C("gumpartLegacyMUL.uop")):
        uop_add_gumps(C("gumpartLegacyMUL.uop"), {g: (GUMP_W, GUMP_H, payload) for g in gids}, 12)
    print("installed; backups: *.bak-aura")


if __name__ == "__main__":
    main()
