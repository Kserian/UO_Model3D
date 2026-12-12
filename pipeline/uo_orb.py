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
import bpy, bmesh, math
from mathutils import Vector, Matrix

ORB_R = 0.10               # m, core sphere
ORB_TONGUES = 7            # flame tongues
FLAME_H = 0.36             # m, mean tongue height above the core centre
FLAME_W = 0.15             # m, tongue width at the root
SPARKS = 4
SPARK_RISE = 0.55          # m, a spark climbs this high before it starts again
ORB_OFFSET = (0.09, -0.03, 0.03)   # m, the core centre from the middle of the hand bone, in bone rest-space (x out / y back / z up of the armature)
IDLE_FRAMES = 24
BONE = "hand.L"
COLOR_CORE = (0.25, 0.80, 1.0)      # linear: displays as a light cyan
COLOR_MID = (0.02, 0.15, 1.0)
COLOR_TIP = (0.0, 0.02, 0.70)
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


def _local(i, n):
    """vertex positions in the world-up frame (origin = core centre, +z = up) for UO frame i of an action of n frames"""
    P = [p * ORB_R for p in SPH]
    k1 = max(1, round(n / 4.0)); k2 = max(1, round(n / 3.0)) + 1                       # whole cycles per action
    for j in range(ORB_TONGUES):
        az = 2 * math.pi * j / ORB_TONGUES + 0.3
        ph = j * 2.399                                                                # golden-angle phases: the tongues do not move together
        h = FLAME_H * (0.75 + 0.35 * ((j * 37) % 7) / 6.0) * (1 + 0.22 * math.sin(2 * math.pi * k1 * i / n + ph) + 0.12 * math.sin(2 * math.pi * k2 * i / n + 2 * ph))
        sway = 0.025 * math.sin(2 * math.pi * k1 * i / n + 1.7 * ph) + 0.012 * math.sin(2 * math.pi * k2 * i / n + ph)
        rr = ORB_R * 0.85 * ((j * 53) % 5) / 4.0                                       # tongues start on the upper half of the core: the middle one on the axis, the others on a ring
        lean = 0.0 if rr == 0 else 0.10 + 0.22 * rr / (ORB_R * 0.85)                    # the outer tongues lean outward: a fan, not a spike
        ca, sa = math.cos(az), math.sin(az)
        radial, tang = Vector((ca, sa, 0)), Vector((-sa, ca, 0))
        base = radial * rr + Vector((0, 0, ORB_R * 0.55))
        w = FLAME_W * (0.7 + 0.3 * math.cos(ph))
        P.append(base - tang * w / 2); P.append(base + tang * w / 2)
        mid = base + Vector((0, 0, h * 0.5)) + radial * (sway * 0.5 + lean * h * 0.35)
        P.append(mid - tang * w * 0.32); P.append(mid + tang * w * 0.32)
        P.append(base + Vector((0, 0, h)) + radial * (sway + lean * h) + tang * sway * 0.4)
    for s in range(SPARKS):
        u = ((s / SPARKS) + (i / n) * 1.0) % 1.0                                      # climbs once per action
        az = 2 * math.pi * s / SPARKS + 1.1 + 0.8 * u
        r = ORB_R * (0.9 + 0.9 * u)
        c = Vector((r * math.cos(az), r * math.sin(az), ORB_R * 0.5 + SPARK_RISE * u))
        d = 0.013 * math.sin(math.pi * u) ** 0.5 + 0.002
        P += [c + Vector((0, 0, d)), c + Vector((d, 0, 0)), c - Vector((0, 0, d)), c - Vector((d, 0, 0))]
    return P


def _colors():
    """per vertex colour (static): bright core, tongues blue towards the tip, sparks white-cyan"""
    C = [COLOR_CORE + (1.0,)] * len(SPH)
    mix = lambda a, b, t: tuple(a[c] + (b[c] - a[c]) * t for c in range(3)) + (1.0,)
    for j in range(ORB_TONGUES):
        C += [mix(COLOR_CORE, COLOR_MID, 0.55)] * 2 + [mix(COLOR_MID, COLOR_TIP, 0.35)] * 2 + [COLOR_TIP + (1.0,)]
    C += [COLOR_CORE + (1.0,)] * (4 * SPARKS)
    return C


def build_orb():
    me = bpy.data.meshes.new(NAME)
    bm = bmesh.new()
    cl = bm.loops.layers.color.new("Col")
    vs = [bm.verts.new(p) for p in _local(0, 12)]
    n0 = len(SPH)
    for a, b, c in SPH_F:
        bm.faces.new((vs[a], vs[b], vs[c]))
    i = n0
    for j in range(ORB_TONGUES):
        a, b, c, d, e = vs[i:i + 5]
        bm.faces.new((a, b, d, c)); bm.faces.new((c, d, e))
        i += 5
    for s in range(SPARKS):
        bm.faces.new(vs[i:i + 4]); i += 4
    cols = _colors()
    for f in bm.faces:
        for lp in f.loops:
            lp[cl] = cols[lp.vert.index]
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(NAME, me)
    o["uo_orb"] = 1
    o["uo_no_body_gap"] = 1
    vg = o.vertex_groups.new(name=BONE)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    mat = bpy.data.materials.new(NAME); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(vc.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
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
    return o


def _centre(rig):
    """core centre in the rest space of the armature: the middle of the hand bone + ORB_OFFSET"""
    b = rig.data.bones[BONE]
    return (b.head_local + b.tail_local) / 2 + Vector(ORB_OFFSET)


def frame(scene, *_):
    o = bpy.data.objects.get(NAME)
    rig = bpy.data.objects.get("UO_Rig")
    if o is None or rig is None or rig.animation_data is None or rig.animation_data.action is None:
        return
    n = int(rig.animation_data.action.get("uo_frames", 1))
    if n == 1:
        n = max(1, IDLE_FRAMES)
    i = (scene.frame_current - 1) / 3.0                                # STEP of render_uo_layer.py
    dg = bpy.context.evaluated_depsgraph_get()
    rig_e = rig.evaluated_get(dg)
    b = rig.data.bones[BONE]
    M = rig_e.pose.bones[BONE].matrix @ b.matrix_local.inverted()      # what the armature does to a point of the hand (armature space)
    R = M.to_3x3()
    up = rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, 1))      # world up in armature space
    Rn = R.normalized() if hasattr(R, "normalized") else R
    inv = Rn.inverted()
    # local frame: +z = world up. Build the rotation that maps local z to the armature-space up, then the inverse of the skinning rotation
    z = up.normalized(); x = Vector((1, 0, 0)) if abs(z.x) < 0.9 else Vector((0, 1, 0))
    x = (x - z * x.dot(z)).normalized(); y = z.cross(x)
    Lw = Matrix((x, y, z)).transposed()                                # columns x y z: local -> armature-space axes (world directions)
    C = _centre(rig)
    P = [C + inv @ (Lw @ p) for p in _local(i, n)]
    me = o.data
    me.vertices.foreach_set("co", [c for p in P for c in p])
    me.update(); o.update_tag()


def install():
    o = bpy.data.objects.get(NAME) or build_orb()
    bpy.app.handlers.frame_change_post[:] = [h for h in bpy.app.handlers.frame_change_post if h.__name__ != "frame"] + [frame]
    return o


install()
