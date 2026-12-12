"""Spiral aura (blue energy) around the body, built as a glowing item of the Clothing collection.

    python run_render_headless.py ../model/UO_Body_0x190.blend OUT --pre uo_aura.py ONLY='["04_stand"]' LAYER='"clothing"'
    (or exec this file in the .blend and call build_aura(); uo_make_item.py is not needed: the aura is procedural)

What it makes: AURA_STRANDS helical ribbons that wind round the body (radius AURA_R, height 0..AURA_H, AURA_TURNS turns over the height) plus
small sparks on them. The helix is skinned to the spine chain (pelvis, spine, chest, neck, head by height), so it follows the pose: it leans, crouches and falls with the body. Because it is real 3D, the renderer
puts the front half of the spiral over the body and hides the back half behind the body (EXACT_BODY uses the original outline).

Animation: a frame handler rewrites the rest-pose vertices turned about the body axis by about SPIN_DEG per UO frame (constant speed, a whole number of strand periods per
action, so every action loops seamlessly). One-frame actions (stand, combat idle) get IDLE_FRAMES frames (scene uo_idle_frames, render_uo_layer.py) so the spiral never stops. The phase is a function of the UO frame index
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
SPIN_DEG = 30.0            # deg per UO frame: constant speed in every action (the loop closes on a whole number of strand periods, so the real speed is 25-36 deg)
IDLE_FRAMES = 12           # one-frame actions (stand, combat idle, mounted stand) are rendered with this many frames, pose held, so the spiral spins while the character stands
COLOR_CORE = (0.55, 0.85, 1.0)       # brightest part (centre of the ribbon)
COLOR_EDGE = (0.05, 0.25, 0.95)      # the fade towards both ends
NAME = "UO_Aura"


def _geometry(phase):
    """vertex positions (rest pose) of the ribbons and sparks for a spin phase in rad; the topology never changes"""
    P = []
    rng = [(i * 7919) % 1000 / 1000.0 for i in range(AURA_STRANDS * SPARKS * 3)]
    for s in range(AURA_STRANDS):
        ph = phase + 2 * math.pi * s / AURA_STRANDS
        for k in range(SEG + 1):
            t = k / SEG
            ang = ph + 2 * math.pi * AURA_TURNS * t
            r = AURA_R * (0.75 + 0.25 * math.sin(math.pi * t))        # slightly narrower at both ends
            w = AURA_W * (0.25 + 0.75 * math.sin(math.pi * t) ** 0.5)  # ribbon tapers to the ends
            c = Vector((r * math.cos(ang), r * math.sin(ang), AURA_H * t))
            P += [c + Vector((0, 0, w / 2)), c - Vector((0, 0, w / 2))]
        for j in range(SPARKS):                                       # sparks: tiny diamonds beside the ribbon
            q = j * 3                                                 # the same sparks on every strand: the picture repeats every 360/N deg
            t = (j + rng[q % len(rng)]) / SPARKS
            ang = ph + 2 * math.pi * AURA_TURNS * t + (rng[(q - 1) % len(rng)] - 0.5) * 0.9
            z = AURA_H * t + (rng[(q - 2) % len(rng)] - 0.5) * 0.25
            r = AURA_R * (1.05 + 0.25 * rng[q % len(rng)])
            c = Vector((r * math.cos(ang), r * math.sin(ang), z)); u = Vector((-math.sin(ang), math.cos(ang), 0))
            d = 0.035
            P += [c + Vector((0, 0, d)), c + u * d, c - Vector((0, 0, d)), c - u * d]
    return P


def _weights(z):
    """skin weights by height: the spiral rides the spine chain (pelvis below the hips, then spine, chest, neck, head), so it leans, crouches and falls with the body"""
    chain = [(0.98, "pelvis"), (1.11, "spine"), (1.30, "chest"), (1.47, "neck"), (1.69, "head")]
    if z <= chain[0][0]:
        return {"pelvis": 1.0}
    if z >= chain[-1][0]:
        return {"head": 1.0}
    for (z0, b0), (z1, b1) in zip(chain, chain[1:]):
        if z0 <= z <= z1:
            k = (z - z0) / (z1 - z0)
            return {b0: 1 - k, b1: k}


def build_aura():
    me = bpy.data.meshes.new(NAME)
    bm = bmesh.new()
    cl = bm.loops.layers.color.new("Col")
    P = _geometry(0.0)
    vs = [bm.verts.new(p) for p in P]
    i = 0
    for s in range(AURA_STRANDS):
        for k in range(SEG):
            a = i + 2 * k
            f = bm.faces.new((vs[a], vs[a + 1], vs[a + 3], vs[a + 2]))
            for lp in f.loops:
                lp[cl] = _col((k + (lp.vert in (vs[a + 2], vs[a + 3]))) / SEG) + (1.0,)
        i += 2 * (SEG + 1)
        for j in range(SPARKS):
            f = bm.faces.new(vs[i:i + 4])
            for lp in f.loops:
                lp[cl] = (1.0, 1.0, 1.0, 1.0)
            i += 4
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(NAME, me)
    o["uo_aura"] = 1
    o["uo_no_body_gap"] = 1                                           # not pushed out of the limbs: the push is cached per UO frame (it would freeze the spin of a held pose) and the aura needs none
    for v in me.vertices:                                             # skin weights by height
        for bone, w in _weights(v.co.z).items():
            vg = o.vertex_groups.get(bone) or o.vertex_groups.new(name=bone)
            vg.add([v.index], w, "REPLACE")
    mat = bpy.data.materials.new(NAME); mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(vc.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    me.materials.append(mat)
    bpy.data.collections["Clothing"].objects.link(o)
    rig = bpy.data.objects.get("UO_Rig")
    if rig is not None:
        o.parent = rig
        o.modifiers.new("Armature", "ARMATURE").object = rig
    bpy.context.scene["uo_idle_frames"] = IDLE_FRAMES
    bpy.context.scene["uo_outline"] = 1.0                              # no dark rim round the glow
    return o


def _col(t):
    """colour along the ribbon: dark blue at the ends, light blue in the middle (as linear rgb)"""
    k = math.sin(math.pi * t) ** 0.8
    return tuple(COLOR_EDGE[i] + (COLOR_CORE[i] - COLOR_EDGE[i]) * k for i in range(3))


def spin(scene, *_):
    """turn the spiral about the body axis: the rest-pose vertices are rewritten for the phase of this UO frame, the armature then bends them with the pose"""
    o = bpy.data.objects.get(NAME)
    rig = bpy.data.objects.get("UO_Rig")
    if o is None or rig is None or rig.animation_data is None or rig.animation_data.action is None:
        return
    n = int(rig.animation_data.action.get("uo_frames", 1))
    if n == 1:
        n = max(1, IDLE_FRAMES)
    period = 360.0 / AURA_STRANDS
    k = max(1, round(n * SPIN_DEG / period))                           # whole periods per action: seamless loop
    step = k * period / n
    i = (scene.frame_current - 1) / 3.0                                # STEP of render_uo_layer.py
    P = _geometry(math.radians(step * i))
    o.data.vertices.foreach_set("co", [c for p in P for c in p])
    o.data.update(); o.update_tag()


def install():
    o = bpy.data.objects.get(NAME) or build_aura()
    bpy.app.handlers.frame_change_post[:] = [h for h in bpy.app.handlers.frame_change_post if h.__name__ != "spin"] + [spin]
    return o


install()
