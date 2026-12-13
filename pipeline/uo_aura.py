"""Spiral aura (blue energy) around the body, built as a glowing item of the Clothing collection.

    python run_render_headless.py ../model/UO_Body_0x190.blend OUT --pre uo_aura.py ONLY='["04_stand"]' LAYER='"clothing"'
    (or exec this file in the .blend and call build_aura(); uo_make_item.py is not needed: the aura is procedural)

What it makes: a thin helical ribbon that winds round the body (radius AURA_R, height 0..AURA_H, AURA_TURNS turns over the height), with PULSES bright dashes that
run up it from the bottom to the top (between them the ribbon has no width). The shirt of the base .blend is removed from the scene. The helix is skinned to the spine chain (pelvis, spine, chest, neck, head by height), so it follows the pose: it leans, crouches and falls with the body. Because it is real 3D, the renderer
puts the front half of the spiral over the body and hides the back half behind the body (EXACT_BODY uses the original outline).

Animation: a frame handler rewrites the rest-pose vertices and colours: the spiral turns about the body axis (a whole number of turns per action) and the dashes run up
(a whole number of periods per action), so every action loops seamlessly. One-frame actions (stand, combat idle) get IDLE_FRAMES frames (scene uo_idle_frames, render_uo_layer.py) so the spiral never stops. The phase is a function of the UO frame index
(scene frame = 1 + i x STEP), not of time.

UO frames have a 1-bit mask (no soft alpha): the glow is made of opaque pixels, brightness falls to the ends of a ribbon (colour only), and
the scene gets "uo_outline" 1.0 (no dark 1-px rim, which would turn a light ribbon into a dark line).
"""
import bpy, bmesh, math, os
from mathutils import Vector

AURA_STRANDS = 1           # ribbons wound round the body
AURA_R = 0.62              # m, radius of the spiral: wide, well off the body (the chest is ~0.25 m wide, the hanging arms reach 0.3, weapons more)
AURA_H = 1.95              # m, height of the spiral
AURA_TURNS = 1.25          # turns of the ribbon over AURA_H
AURA_W = 0.045             # m, width of the ribbon along Z at its fullest (1.6 px): thin, subtle (0.030 was too thin)
SEG = 120                  # segments along the ribbon
PULSES = 3                 # bright dashes on the ribbon; they travel from the bottom to the top (outside the dashes the ribbon has no width)
RISE = 0.04                # dash periods per UO frame (the real value is a whole number of periods per action: seamless loop)
SPIN_DEG = 10.0            # deg per UO frame the whole spiral turns (a whole number of turns per action, at least one)
SLOW_DEG = 10.0            # deg per UO frame in actions that are played once (attacks, spells, hits, falls, fidgets, bow...): slow, no loop to close
SLOW_RISE = 0.025          # dash periods per UO frame in those actions
LOOPING = {0, 1, 2, 3, 4, 7, 8, 15, 23, 24, 25}   # actions that repeat (walk, run, stand, combat idle, advance, mounted): a whole number of turns per action, so no jump at the repeat
IDLE_FRAMES = 24           # one-frame actions (stand, combat idle, mounted stand) are rendered with this many frames, pose held, so the aura keeps moving while the character stands
COLOR_CORE = (0.45, 0.75, 1.0)       # brightest part of a dash
COLOR_EDGE = (0.04, 0.2, 0.8)        # its tail
# colour variants (linear rgb): (brightest part of a dash, its tail); pick with the environment variable UO_COLOR, e.g. UO_COLOR=green
PALETTES = {"blue": ((0.45, 0.75, 1.0), (0.04, 0.2, 0.8)), "yellow": ((1.0, 0.95, 0.45), (0.8, 0.45, 0.0)), "green": ((0.55, 1.0, 0.5), (0.05, 0.55, 0.1)),
            "orange": ((1.0, 0.7, 0.25), (0.8, 0.2, 0.0)), "purple": ((0.85, 0.55, 1.0), (0.4, 0.05, 0.8)), "red": ((1.0, 0.55, 0.45), (0.7, 0.02, 0.05)),
            "pink": ((1.0, 0.65, 0.9), (0.75, 0.1, 0.5)), "cyan": ((0.7, 1.0, 1.0), (0.0, 0.5, 0.7)), "white": ((1.0, 1.0, 1.0), (0.45, 0.5, 0.6)),
            # dark variants
            "dark_gold": ((0.55, 0.30, 0.02), (0.28, 0.10, 0.0)), "dark_blue": ((0.04, 0.14, 0.45), (0.0, 0.03, 0.20)), "dark_green": ((0.10, 0.35, 0.06), (0.0, 0.12, 0.02)),
            "dark_red": ((0.45, 0.05, 0.04), (0.18, 0.0, 0.0)), "dark_purple": ((0.25, 0.08, 0.45), (0.10, 0.0, 0.20)), "dark_orange": ((0.60, 0.18, 0.02), (0.28, 0.05, 0.0))}
COLOR_NAME = os.environ.get("UO_COLOR", "blue")
COLOR_CORE, COLOR_EDGE = PALETTES[COLOR_NAME]
NAME = "UO_Aura"


def _intensity(t, r):
    """0..1 along the ribbon (t = 0 bottom, 1 top) for the dash phase r (periods): PULSES dashes with a bright head and a fading tail, peaks move up as r grows"""
    u = (t * PULSES - r) % 1.0                                            # 0 = head of a dash, the tail follows below it (u grows downwards)
    tail = max(0.0, 1.0 - u / 0.9)
    return (tail ** 1.2) * math.sin(math.pi * t) ** 0.6


def _geometry(phase, r=0.0):
    """vertex positions (rest pose) of the ribbon for a spin phase (rad) and a dash phase r; the topology never changes. Width goes to 0 between the dashes"""
    P = []
    for s in range(AURA_STRANDS):
        ph = phase + 2 * math.pi * s / AURA_STRANDS
        for k in range(SEG + 1):
            t = k / SEG
            ang = ph + 2 * math.pi * AURA_TURNS * t
            rad = AURA_R * (0.9 + 0.1 * math.sin(math.pi * t))
            w = AURA_W * min(1.0, _intensity(t, r) / 0.25)
            c = Vector((rad * math.cos(ang), rad * math.sin(ang), AURA_H * t))
            P += [c + Vector((0, 0, w / 2)), c - Vector((0, 0, w / 2))]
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
    vs = [bm.verts.new(p) for p in _geometry(0.0)]
    i = 0
    for s in range(AURA_STRANDS):
        for k in range(SEG):
            a = i + 2 * k
            bm.faces.new((vs[a], vs[a + 1], vs[a + 3], vs[a + 2]))
        i += 2 * (SEG + 1)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(NAME, me)
    o["uo_aura"] = 1
    o["uo_no_body_gap"] = 1                                           # not pushed out of the limbs: the push is cached per UO frame (it would freeze a held pose) and the aura needs none
    for v in me.vertices:                                             # skin weights by height (the z of a vertex stays within a width of its row, so they stay valid while the ribbon moves)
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
    col = bpy.data.collections["Clothing"]
    for x in list(col.objects):                                       # the example shirt of the base .blend is not part of the aura layer: removed (hide_render is reset by render_uo_layer.py)
        if x.get("uo_aura") is None:
            bpy.data.objects.remove(x, do_unlink=True)
    col.objects.link(o)
    rig = bpy.data.objects.get("UO_Rig")
    if rig is not None:
        o.parent = rig
        o.modifiers.new("Armature", "ARMATURE").object = rig
    sc = bpy.context.scene
    sc["uo_idle_frames"] = IDLE_FRAMES
    sc["uo_outline"] = 1.0                                             # no dark rim round the glow
    sc["uo_min_piece"] = 0                                             # thin dashes are small detached pieces: the renderer must not drop them
    return o


def _colors(r):
    """colour of every vertex row of the ribbon for the dash phase r (as linear rgb)"""
    out = []
    for k in range(SEG + 1):
        e = _intensity(k / SEG, r)
        out.append(tuple(COLOR_EDGE[c] + (COLOR_CORE[c] - COLOR_EDGE[c]) * e for c in range(3)) + (1.0,))
    return out


def spin(scene, *_):
    """one UO frame of the animation: the rest-pose vertices are rewritten (spin turns the spiral about the body axis, the dashes run up it), the armature then bends them with the pose"""
    o = bpy.data.objects.get(NAME)
    rig = bpy.data.objects.get("UO_Rig")
    if o is None or rig is None or rig.animation_data is None or rig.animation_data.action is None:
        return
    n = int(rig.animation_data.action.get("uo_frames", 1))
    if n == 1:
        n = max(1, IDLE_FRAMES)
    period = 360.0 / AURA_STRANDS
    i = (scene.frame_current - 1) / 3.0                                # STEP of render_uo_layer.py
    if int(rig.animation_data.action.get("uo_action", -1)) in LOOPING:
        k = max(1, round(n * SPIN_DEG / period))                       # whole turns per action: seamless loop
        kp = max(1, round(n * RISE))                                   # whole dash periods per action
        deg, rise = k * period * i / n, kp * i / n
    else:                                                              # played once: constant slow speed, no repeat to close
        deg, rise = SLOW_DEG * i, SLOW_RISE * i
    P = _geometry(-math.radians(deg), rise)                            # the spiral turns so that its pattern climbs
    me = o.data
    me.vertices.foreach_set("co", [c for p in P for c in p])
    cols = _colors(rise)
    vi = [0] * len(me.loops); me.loops.foreach_get("vertex_index", vi)
    flat = []
    for v in vi:
        flat += cols[(v % (2 * (SEG + 1))) // 2]
    me.color_attributes["Col"].data.foreach_set("color", flat)
    me.update(); o.update_tag()


def install():
    o = bpy.data.objects.get(NAME) or build_aura()
    bpy.app.handlers.frame_change_post[:] = [h for h in bpy.app.handlers.frame_change_post if h.__name__ != "spin"] + [spin]
    return o


install()
