"""Spiral aura (blue energy) around the body, built as a glowing item of the Clothing collection.

    python run_render_headless.py ../model/UO_Body_0x190.blend OUT --pre uo_aura.py ONLY='["04_stand"]' LAYER='"clothing"'
    (or exec this file in the .blend and call build_aura(); uo_make_item.py is not needed: the aura is procedural)

What it makes: AURA_STRANDS helical ribbons that wind round the body (radius AURA_R, height 0..AURA_H, AURA_TURNS turns over the height) plus
small sparks on them. The helix is a rigid object at the world origin (it does not follow the pose). Because it is real 3D, the renderer
puts the front half of the spiral over the body and hides the back half behind the body (EXACT_BODY uses the original outline).

Animation: a frame handler turns the object about Z by 360 deg x SPIN_TURNS / uo_frames of the current action per UO frame, so every
action loops seamlessly (an integer number of turns, or of strand periods, per action). The phase is a function of the UO frame index
(scene frame = 1 + i x STEP), not of time.

UO frames have a 1-bit mask (no soft alpha): the glow is made of opaque pixels, brightness falls to the ends of a ribbon (colour only), and
the scene gets "uo_outline" 1.0 (no dark 1-px rim, which would turn a light ribbon into a dark line).
"""
import bpy, bmesh, math
from mathutils import Vector

AURA_STRANDS = 2           # ribbons wound round the body (phase shifted by 360/N deg)
AURA_R = 0.40              # m, radius of the spiral (the body is ~0.25 m wide at the chest, the arms hang out to 0.3)
AURA_H = 1.9               # m, height of the spiral
AURA_TURNS = 1.6           # turns of one ribbon over AURA_H
AURA_W = 0.10              # m, width of a ribbon along Z (3.6 px)
SEG = 96                   # segments along a ribbon
SPARKS = 9                 # sparks per strand (small blobs beside the ribbon)
SPIN_TURNS = 1.0           # turns of the whole spiral per action; with N strands the loop is seamless for any integer
COLOR_CORE = (0.55, 0.85, 1.0)       # brightest part (centre of the ribbon)
COLOR_EDGE = (0.05, 0.25, 0.95)      # the fade towards both ends
NAME = "UO_Aura"


def build_aura():
    me = bpy.data.meshes.new(NAME)
    bm = bmesh.new()
    cl = bm.loops.layers.color.new("Col")
    rng = [(i * 7919) % 1000 / 1000.0 for i in range(AURA_STRANDS * SPARKS * 3)]
    for s in range(AURA_STRANDS):
        ph = 2 * math.pi * s / AURA_STRANDS
        rows = []
        for k in range(SEG + 1):
            t = k / SEG
            ang = ph + 2 * math.pi * AURA_TURNS * t
            z = AURA_H * t
            r = AURA_R * (0.75 + 0.25 * math.sin(math.pi * t))        # slightly narrower at both ends
            w = AURA_W * (0.25 + 0.75 * math.sin(math.pi * t) ** 0.5)  # ribbon tapers to the ends
            c = Vector((r * math.cos(ang), r * math.sin(ang), z))
            rows.append((bm.verts.new(c + Vector((0, 0, w / 2))), bm.verts.new(c - Vector((0, 0, w / 2))), t))
        for a, b in zip(rows, rows[1:]):
            f = bm.faces.new((a[0], a[1], b[1], b[0]))
            for lp in f.loops:
                tt = (a[2] if lp.vert in (a[0], a[1]) else b[2])
                lp[cl] = _col(tt) + (1.0,)
        for j in range(SPARKS):                                       # sparks: tiny diamonds beside the ribbon
            t = (j + rng[(s * SPARKS + j) * 3 % len(rng)]) / SPARKS
            ang = ph + 2 * math.pi * AURA_TURNS * t + (rng[(s * SPARKS + j) * 3 % len(rng) - 1] - 0.5) * 0.9
            z = AURA_H * t + (rng[(s * SPARKS + j) * 3 % len(rng) - 2] - 0.5) * 0.25
            r = AURA_R * (1.05 + 0.25 * rng[(s * SPARKS + j) * 3 % len(rng)])
            c = Vector((r * math.cos(ang), r * math.sin(ang), z)); u = Vector((-math.sin(ang), math.cos(ang), 0))
            d = 0.035
            vs = [bm.verts.new(c + v) for v in (Vector((0, 0, d)), u * d, Vector((0, 0, -d)), -u * d)]
            f = bm.faces.new(vs)
            for lp in f.loops:
                lp[cl] = (1.0, 1.0, 1.0, 1.0)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(NAME, me)
    o["uo_aura"] = 1
    o["uo_skip_fit"] = 1                                              # not an item that is bound / fitted to the body
    mat = bpy.data.materials.new(NAME); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(vc.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    me.materials.append(mat)
    col = bpy.data.collections["Clothing"]; col.objects.link(o)
    rig = bpy.data.objects.get("UO_Rig")
    if rig is not None:
        o.parent = rig
    bpy.context.scene["uo_outline"] = 1.0                              # no dark rim round the glow
    return o


def _col(t):
    """colour along the ribbon: dark blue at the ends, light blue in the middle (as linear rgb)"""
    k = math.sin(math.pi * t) ** 0.8
    return tuple(COLOR_EDGE[i] + (COLOR_CORE[i] - COLOR_EDGE[i]) * k for i in range(3))


def spin(scene, *_):
    o = bpy.data.objects.get(NAME)
    rig = bpy.data.objects.get("UO_Rig")
    if o is None or rig is None or rig.animation_data is None or rig.animation_data.action is None:
        return
    n = max(1, int(rig.animation_data.action.get("uo_frames", 1)))
    i = (scene.frame_current - 1) / 3.0                                # STEP of render_uo_layer.py
    o.rotation_euler = (0.0, 0.0, 2 * math.pi * SPIN_TURNS * i / n)


def install():
    o = bpy.data.objects.get(NAME) or build_aura()
    bpy.app.handlers.frame_change_post[:] = [h for h in bpy.app.handlers.frame_change_post if h.__name__ != "spin"] + [spin]
    return o


install()
