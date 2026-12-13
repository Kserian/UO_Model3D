"""Animated blue flame orb in the LEFT hand (bone hand.L), built as a glowing item of the Clothing collection.

    python run_render_headless.py ../model/UO_Body_0x190.blend OUT --pre uo_orb.py LAYER='"all"' ONLY='["04_stand"]' SAMPLES=32      (preview with the body)
    python run_render_headless.py ../model/UO_Body_0x190.blend OUT --pre uo_orb.py LAYER='"clothing"' SAMPLES=64                     (the .vd layer)

What it makes: a small bright core sphere with ORB_TONGUES flame tongues above it and a few sparks that rise from it. Every vertex is rigid on hand.L (weight 1), so the orb
goes where the left hand goes. The flame always points UP in the world, not along the hand: the handler turns the rest-pose vertices by the inverse of the rotation the
armature gives the hand in this frame (the skin then turns them back). The shirt of the base .blend is removed from the scene.

Animation: a frame handler rewrites the rest-pose vertices per UO frame. Tongue heights and sway are sums of sines with a whole number of cycles per action (the action
loops without a jump); sparks climb a whole number of times per action. One-frame actions (stand, combat idle, mounted stand) get IDLE_FRAMES frames (scene uo_idle_frames).
UO frames have a 1-bit mask: the glow is opaque pixels, the fade is colour only; scene uo_outline 1.0 (no dark rim), uo_min_piece 0 (sparks are tiny pieces).
"""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix

ORB_R = 0.10               # m, core sphere
ORB_TONGUES = 7            # flame tongues
FLAME_H = 0.22             # m, mean tongue height above the core centre
FLAME_W = 0.12             # m, tongue width at the root
SPARKS = 12                # flickering sparks (twice as many as v1)
DEAD_ACTIONS = (21, 22)    # die forward / backward: in the LAST frame the orb is a dim dark ball without flames and sparks
DEAD_STRENGTH = 0.3        # emission strength of the dimmed ball
DEAD_R = 0.75              # radius of the dimmed ball relative to ORB_R
ROWS = 4                   # rows of vertices along a tongue (smooth colour gradient, teardrop outline)
SPARK_RISE = 0.35          # m, a spark climbs this high during its life
SPARK_LIFE = 8.0           # frames a spark lives (the real value is n / a whole number: the action loops); it is born at the fist and then stays where it was left: a moving hand leaves a trail
SPARK_D = 0.02             # m, half size of a spark (about 1 px)
IDLE_FRAMES = 24
BONE = "hand.L"
# colour variants (linear rgb): core (light), mid, tip (deep) of the flame, and the colour a surface seen edge-on is multiplied by; pick with the environment variable UO_COLOR
PALETTES = {"blue": ((0.25, 0.80, 1.0), (0.02, 0.15, 1.0), (0.0, 0.02, 0.70), (0.10, 0.40, 0.90)),
            "yellow": ((1.0, 1.0, 0.55), (1.0, 0.70, 0.02), (0.55, 0.20, 0.0), (0.90, 0.45, 0.05)),
            "green": ((0.60, 1.0, 0.50), (0.05, 0.80, 0.05), (0.0, 0.30, 0.04), (0.10, 0.65, 0.10)),
            "orange": ((1.0, 0.80, 0.30), (1.0, 0.30, 0.0), (0.50, 0.05, 0.0), (0.90, 0.30, 0.02)),
            "purple": ((0.90, 0.60, 1.0), (0.45, 0.05, 0.90), (0.18, 0.0, 0.42), (0.50, 0.12, 0.90)),
            "red": ((1.0, 0.60, 0.50), (0.90, 0.02, 0.02), (0.38, 0.0, 0.0), (0.85, 0.10, 0.08)),
            "pink": ((1.0, 0.75, 0.92), (0.90, 0.10, 0.50), (0.38, 0.0, 0.18), (0.85, 0.15, 0.55)),
            "cyan": ((0.80, 1.0, 1.0), (0.05, 0.70, 0.90), (0.0, 0.25, 0.50), (0.10, 0.60, 0.85)),
            "white": ((1.0, 1.0, 1.0), (0.60, 0.65, 0.78), (0.20, 0.22, 0.32), (0.55, 0.60, 0.75)),
            # dark variants (a deeper, less bright flame)
            "dark_gold": ((0.85, 0.60, 0.10), (0.65, 0.32, 0.0), (0.28, 0.10, 0.0), (0.60, 0.28, 0.02)),
            "dark_blue": ((0.10, 0.35, 0.75), (0.02, 0.08, 0.55), (0.0, 0.01, 0.28), (0.05, 0.20, 0.60)),
            "dark_green": ((0.25, 0.65, 0.18), (0.03, 0.42, 0.05), (0.0, 0.16, 0.03), (0.05, 0.40, 0.08)),
            "dark_red": ((0.75, 0.20, 0.15), (0.50, 0.02, 0.02), (0.20, 0.0, 0.0), (0.50, 0.05, 0.04)),
            "dark_purple": ((0.55, 0.25, 0.75), (0.28, 0.03, 0.55), (0.11, 0.0, 0.25), (0.30, 0.08, 0.55)),
            "dark_orange": ((0.90, 0.45, 0.10), (0.70, 0.20, 0.0), (0.30, 0.05, 0.0), (0.65, 0.18, 0.02))}
COLOR_NAME = os.environ.get("UO_COLOR", "blue")
COLOR_CORE, COLOR_MID, COLOR_TIP, COLOR_EDGE = PALETTES[COLOR_NAME]
NAME = "UO_Orb"


def _sphere_dirs():
    """unit vectors of an icosphere (subdivided once): 42 points"""
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
         (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    pts = [Vector(p).normalized() for p in v]
    cache = {}

    def mid(a, b):
        k = (min(a, b), max(a, b))
        if k not in cache:
            pts.append(((pts[a] + pts[b]) / 2).normalized()); cache[k] = len(pts) - 1
        return cache[k]
    faces = []
    for a, b, c in f:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return pts, faces


SPH, SPH_F = _sphere_dirs()


def _local(i, n, dead=False):
    """core and tongues in the world-up frame (origin = core centre = middle of the fist, +z = up) for UO frame i of an action of n frames; the sparks are _sparks()"""
    if dead:                                                                       # last frame of a death: only the small ball, tongues collapse into its centre
        return [p * ORB_R * DEAD_R for p in SPH] + [Vector((0, 0, 0))] * (ORB_TONGUES * (2 * ROWS + 1))
    P = [p * ORB_R for p in SPH]
    k1 = max(1, round(n / 4.0)); k2 = max(1, round(n / 3.0)) + 1                       # whole cycles per action
    for j in range(ORB_TONGUES):
        az = 2 * math.pi * j / ORB_TONGUES + 0.3
        ph = j * 2.399                                                                # golden-angle phases: the tongues do not move together
        h = FLAME_H * (0.75 + 0.35 * ((j * 37) % 7) / 6.0) * (1 + 0.22 * math.sin(2 * math.pi * k1 * i / n + ph) + 0.12 * math.sin(2 * math.pi * k2 * i / n + 2 * ph))
        sway = 0.035 * math.sin(2 * math.pi * k1 * i / n + 1.7 * ph) + 0.018 * math.sin(2 * math.pi * k2 * i / n + ph)
        rr = ORB_R * 0.85 * ((j * 53) % 5) / 4.0                                       # tongues start on the upper half of the core: the middle one on the axis, the others on a ring
        lean = 0.0 if rr == 0 else 0.10 + 0.22 * rr / (ORB_R * 0.85)                    # the outer tongues lean outward: a fan, not a spike
        ca, sa = math.cos(az), math.sin(az)
        radial, tang = Vector((ca, sa, 0)), Vector((-sa, ca, 0))
        base = radial * rr + Vector((0, 0, ORB_R * 0.55))
        w = FLAME_W * (0.7 + 0.3 * math.cos(ph))
        for r in range(ROWS):
            t = r / ROWS
            c = base + Vector((0, 0, h * t)) + radial * (lean * h * t * 0.9 + sway * t * t * 2.0)       # the tongue bends: the tip moves most
            wt = w * (math.sin(math.pi * (0.18 + 0.82 * t) ** 0.9) if t > 0 else 0.55) * (1 - 0.25 * t)   # teardrop: widest low, thin at the top
            P.append(c - tang * wt / 2); P.append(c + tang * wt / 2)
        P.append(base + Vector((0, 0, h)) + radial * (lean * h + sway * 2.0) + tang * sway * 0.5)
    return P


def _colors():
    """per vertex colour (static): light cyan core, every tongue goes light -> blue -> deep blue along its height (alternate tongues a little different),
    sparks light. The material darkens the edges of every surface (facing the camera = full colour), which separates overlapping tongues"""
    C = [COLOR_CORE + (1.0,)] * len(SPH)
    mix = lambda a, b, t: tuple(a[c] + (b[c] - a[c]) * t for c in range(3))
    for j in range(ORB_TONGUES):
        k = 0.88 + 0.12 * (j % 2)
        for r in range(ROWS):
            t = r / ROWS
            col = mix(COLOR_CORE, COLOR_MID, min(1.0, t * 1.6)) if t < 0.625 else mix(COLOR_MID, COLOR_TIP, (t - 0.625) / 0.375)
            C += [tuple(x * k for x in col) + (1.0,)] * 2
        C += [COLOR_TIP + (1.0,)]
    C += [COLOR_CORE + (1.0,)] * (8 * SPARKS)
    return C


def build_orb():
    me = bpy.data.meshes.new(NAME)
    bm = bmesh.new()
    cl = bm.loops.layers.color.new("Col")
    vs = [bm.verts.new(p) for p in _local(0, 12) + [Vector((0, 0, 0.001 * k)) for k in range(8 * SPARKS)]]   # the sparks are placed by frame()
    n0 = len(SPH)
    for a, b, c in SPH_F:
        bm.faces.new((vs[a], vs[b], vs[c]))
    i = n0
    for j in range(ORB_TONGUES):
        for r in range(ROWS - 1):
            a0, a1, b0, b1 = vs[i + 2 * r], vs[i + 2 * r + 1], vs[i + 2 * r + 2], vs[i + 2 * r + 3]
            bm.faces.new((a0, a1, b1, b0))
        bm.faces.new((vs[i + 2 * (ROWS - 1)], vs[i + 2 * (ROWS - 1) + 1], vs[i + 2 * ROWS]))
        i += 2 * ROWS + 1
    for s in range(SPARKS):
        bm.faces.new(vs[i:i + 4]); bm.faces.new(vs[i + 4:i + 8]); i += 8      # two crossed quads: a spark is seen from every direction (one quad is edge-on from the side)
    bm.verts.index_update(); cols = _colors()                           # (without index_update every vertex index is -1: one colour for all)
    for f in bm.faces:
        for lp in f.loops:
            lp[cl] = cols[lp.vert.index]
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(NAME, me)
    o["uo_orb"] = 1
    o["uo_no_body_gap"] = 1
    o["uo_behind_torso"] = 1                                          # the torso hides the orb where the orb is behind it (a hand behind the back / hip)
    vg = o.vertex_groups.new(name=BONE)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    mat = bpy.data.materials.new(NAME); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    ab = nt.nodes.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"
    pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 0.6
    nt.links.new(geo.outputs["Normal"], dot.inputs[0]); nt.links.new(geo.outputs["Incoming"], dot.inputs[1])
    nt.links.new(dot.outputs["Value"], ab.inputs[0]); nt.links.new(ab.outputs["Value"], pw.inputs[0])
    edge = nt.nodes.new("ShaderNodeMix"); edge.data_type = "RGBA"; edge.blend_type = "MULTIPLY"; edge.inputs[0].default_value = 1.0
    edge.inputs[7].default_value = COLOR_EDGE + (1.0,)                      # colour of a surface seen edge-on: vertex colour x this (a darker, saturated version of the palette)
    nt.links.new(vc.outputs["Color"], edge.inputs[6])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
    nt.links.new(pw.outputs["Value"], mx.inputs[0])
    nt.links.new(edge.outputs[2], mx.inputs[6]); nt.links.new(vc.outputs["Color"], mx.inputs[7])
    em = nt.nodes.new("ShaderNodeEmission"); em.name = "Emission"; em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mx.outputs[2], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    me.materials.append(mat)
    col = bpy.data.collections["Clothing"]
    for x in list(col.objects):                                       # the example shirt of the base .blend is not part of this layer (hide_render is reset by render_uo_layer.py)
        if x.get("uo_orb") is None:
            bpy.data.objects.remove(x, do_unlink=True)
    col.objects.link(o)
    rig = bpy.data.objects.get("UO_Rig")
    o.parent = rig
    o.modifiers.new("Armature", "ARMATURE").object = rig
    sc = bpy.context.scene
    sc["uo_idle_frames"] = IDLE_FRAMES
    sc["uo_outline"] = 1.0
    sc["uo_min_piece"] = 0
    sc["uo_torso_hide_margin"] = 0.02                                 # the torso hides the orb where it is 2 cm or more behind it (default for a sword on the back: 12 cm)
    sc["uo_no_horse_holdout"] = 1                                     # mounted: the orb in the hand stays visible when the horse is nearer to the camera (the rider is drawn over the mount)
    sc["uo_orig_depth"] = 3                                           # the original outline hides the orb also where the 3D body stands off it (3 px reach)
    return o


FINGERS = ["finger%d-%d.L" % (f, k) for f in range(1, 6) for k in (1, 2, 3)]
CACHE = {}                                                             # action name -> [(M, fist centre)] per UO frame (armature space)
BUSY = [False]


def _pose(rig):
    """skinning matrix of the hand and the middle of the fist (armature space) for the frame that is set now: the fist = the hand bone and the first segments of the fingers"""
    rig_e = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pb = rig_e.pose.bones
    M = pb[BONE].matrix @ rig.data.bones[BONE].matrix_local.inverted()
    pts = [(pb[BONE].head + pb[BONE].tail) / 2]
    for f in range(1, 6):
        pts += [(pb["finger%d-1.L" % f].head + pb["finger%d-1.L" % f].tail) / 2, pb["finger%d-2.L" % f].head.copy()]
    c = Vector((0, 0, 0))
    for q in pts:
        c += q
    return M.copy(), c / len(pts)


def _cache(scene, rig, n):
    """hand poses of every UO frame of the action (the sparks need where the hand was a few frames ago); filled once per action by stepping the scene"""
    name = rig.animation_data.action.name
    if name not in CACHE:
        cur = scene.frame_current
        BUSY[0] = True
        try:
            L = []
            for k in range(n):
                scene.frame_set(1 + 3 * k)
                L.append(_pose(rig))
            scene.frame_set(cur)
        finally:
            BUSY[0] = False
        CACHE[name] = L
    return CACHE[name]


def _sparks(i, n, L, Lw, up, dead=False):
    """armature-space vertices of the sparks: born at the fist, then they rise along world up and are left behind by the moving hand"""
    k = max(1, round(n / SPARK_LIFE)); T = n / k
    P = []
    if dead:
        return [L[int(round(i)) % n][1]] * (8 * SPARKS)
    for s in range(SPARKS):
        u = ((i / T) + s / SPARKS) % 1.0
        f = (i - u * T) % n                                           # the frame in which this spark was born
        f0 = int(math.floor(f)) % n; f1 = (f0 + 1) % n; w = f - math.floor(f)
        born = L[f0][1] * (1 - w) + L[f1][1] * w
        az = 2 * math.pi * ((s * 0.618) % 1.0) + 2.0 * u
        out = Lw @ Vector((math.cos(az), math.sin(az), 0))
        c = born + out * ORB_R * (0.7 + 0.8 * u) + up * (ORB_R * 0.5 + SPARK_RISE * u ** 0.8)
        d = SPARK_D * (math.sin(math.pi * u) ** 0.5) + 0.004
        e1 = Lw @ Vector((1, 0, 0)); e2 = Lw @ Vector((0, 1, 0)); e3 = up
        P += [c + e3 * d, c + e1 * d, c - e3 * d, c - e1 * d, c + e3 * d, c + e2 * d, c - e3 * d, c - e2 * d]
    return P


def frame(scene, *_):
    if BUSY[0]:
        return
    o = bpy.data.objects.get(NAME)
    rig = bpy.data.objects.get("UO_Rig")
    if o is None or rig is None or rig.animation_data is None or rig.animation_data.action is None:
        return
    n = int(rig.animation_data.action.get("uo_frames", 1))
    if n == 1:
        n = max(1, IDLE_FRAMES)
    i = (scene.frame_current - 1) / 3.0                                # STEP of render_uo_layer.py
    L = _cache(scene, rig, n)
    M, F = _pose(rig)
    up = (rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, 1))).normalized()   # world up in armature space
    x = Vector((1, 0, 0)) if abs(up.x) < 0.9 else Vector((0, 1, 0))
    x = (x - up * x.dot(up)).normalized(); y = up.cross(x)
    Lw = Matrix((x, y, up)).transposed()                               # local frame (z = world up) -> armature-space axes
    dead = rig.animation_data.action.get("uo_action") in DEAD_ACTIONS and int(round(i)) == n - 1
    mat = o.data.materials[0]
    mat.node_tree.nodes["Emission"].inputs["Strength"].default_value = DEAD_STRENGTH if dead else 1.0
    D = [F + Lw @ p for p in _local(i, n, dead)] + _sparks(i, n, L, Lw, up, dead)  # where every vertex should appear (armature space) ...
    Mi = M.inverted()
    P = [Mi @ d for d in D]                                            # ... and where it must be in the rest pose: the armature skins it with M, so a point lands on D
    me = o.data
    me.vertices.foreach_set("co", [c for p in P for c in p])
    me.update(); o.update_tag()


def install():
    o = bpy.data.objects.get(NAME) or build_orb()
    bpy.app.handlers.frame_change_post[:] = [h for h in bpy.app.handlers.frame_change_post if h.__name__ != "frame"] + [frame]
    return o


install()
