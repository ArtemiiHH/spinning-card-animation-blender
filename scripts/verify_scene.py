"""Verify the saved scene: keyframes, start off-screen, full-viewport cover at end, GLB contents.

    python scripts/verify_scene.py [--render]     # --render writes key-frame stills to renders/
"""
import json
import math
import os
import struct
import sys

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "blender", "card_animation.blend"))
sc = bpy.context.scene
cam, root = sc.camera, bpy.data.objects["Card_Root"]
drawings = sorted([o for o in root.children if o.name.startswith("Card_Drawing_")], key=lambda o: o.name)
ok = True


def check(cond, msg):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + msg)


# 1. scene settings
check(sc.render.fps == 30 and sc.frame_start == 0 and sc.frame_end == 300, "30 fps, frames 0-300 (10.0 s)")
check((sc.render.resolution_x, sc.render.resolution_y) == (1920, 1080), "16:9 1920x1080")

# 2. keyframes
act = root.animation_data.nla_tracks["CardFlight"].strips[0].action
fcs = [fc for l in act.layers for s in l.strips for b in s.channelbags for fc in b.fcurves]
print("action:", act.name, [f"{fc.data_path}[{fc.array_index}]" for fc in fcs])
check(len(fcs) == 9 and all(len(fc.keyframe_points) == 301 for fc in fcs), "9 channels (loc/rot/scale) x 301 keys on Card_Root")
# smoothness: no jumps between consecutive frames
jumps = []
for fc in fcs:
    ys = [k.co.y for k in fc.keyframe_points]
    d = [abs(b - a) for a, b in zip(ys, ys[1:])]
    dd = [abs(b - a) for a, b in zip(d, d[1:])]
    jumps.append((fc.data_path, fc.array_index, round(max(dd), 3)))
print("  max frame-to-frame velocity change:", jumps)
check(len(drawings) == 4 and all(len(d.children) == 6 for d in drawings), "4 hand-drawn versions, 6 parts each")
check(all(m.animation_data is None for d in drawings for m in d.children), "card parts static (only root + drawing swap animated)")
shown = []
for f in range(sc.frame_start, sc.frame_end + 1):
    sc.frame_set(f)
    vis = [d.name[-1] for d in drawings if d.scale.x > 0.5]
    shown.append(vis)
check(all(len(v) == 1 for v in shown), "exactly one drawing visible on every frame")
swaps = sum(1 for a, b in zip(shown, shown[1:]) if a != b)
print("  drawing per frame (first 30):", "".join(v[0] for v in shown[:30]), " swaps:", swaps)
check(swaps >= 95, "drawings keep swapping for the whole animation")
wind_anchor = bpy.data.objects["Wind_Anchor"]
winds = sorted([o for o in wind_anchor.children if o.name.startswith("Wind_Drawing_")], key=lambda o: o.name)
check(len(winds) == 4 and all(3 <= len(w.children) <= 4 for w in winds), "4 drawn wind sets, 3-4 lines each")
wind_amt, wind_sync = [], True
for f in range(sc.frame_start, sc.frame_end + 1):
    sc.frame_set(f)
    wind_amt.append(wind_anchor.scale.x)
    wind_sync &= [w.name[-1] for w in winds if w.scale.x > 0.5] == shown[f - sc.frame_start]
check(wind_sync, "wind lines boil in step with the card drawing")
print("  wind length by second:", [round(wind_amt[i], 2) for i in range(0, 301, 30)])
check(max(wind_amt[:180]) > 1.0 and all(w < 1e-6 for w in wind_amt[200:]), "wind stretches when fast, gone from frame 200")
cam_static = cam.animation_data is None
check(cam_static, "camera has no animation")

# 3. per-frame screen coverage
deps = bpy.context.evaluated_depsgraph_get()
cd = cam.data
tan_h = (cd.sensor_width / 2) / cd.lens
aspect = sc.render.resolution_y / sc.render.resolution_x


def body_hit(origin, d, mw_inv, poly2d):
    """Ray vs card face plane (local y = +-T/2) then point-in-polygon on body outline."""
    o, dv = mw_inv @ origin, (mw_inv.to_3x3() @ d)
    if abs(dv.y) < 1e-9:
        return False
    for yp in (-0.015, 0.015):
        t = (yp - o.y) / dv.y
        if t > 0:
            p = o + dv * t
            x, z, inside = p.x, p.z, False
            n = len(poly2d)
            for i in range(n):
                (x1, z1), (x2, z2) = poly2d[i], poly2d[(i + 1) % n]
                if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1:
                    inside = not inside
            if inside:
                return True
    return False


polys = {d.name[-1]: [(v.co.x, v.co.z) for v in bpy.data.objects["Card_Body_" + d.name[-1]].data.vertices
                     if v.co.y < 0][1:] for d in drawings}               # front ring, skip fan centre
min_frac = []
for f in range(sc.frame_start, sc.frame_end + 1):
    sc.frame_set(f)
    tag = shown[f - sc.frame_start][0]
    body, poly = bpy.data.objects["Card_Body_" + tag], polys[tag]
    mw = body.matrix_world
    corners = [world_to_camera_view(sc, cam, mw @ v.co) for v in body.data.vertices]
    xs, ys = [c.x for c in corners], [c.y for c in corners]
    vis = max(0, min(max(xs), 1) - max(min(xs), 0)) * max(0, min(max(ys), 1) - max(min(ys), 0))
    # sample a 9x9 grid incl. the 4 viewport corners
    inv, origin = mw.inverted(), cam.matrix_world.translation
    rot = cam.matrix_world.to_3x3()
    hits = 0
    for i in range(9):
        for j in range(9):
            u, v = i / 8 * 2 - 1, j / 8 * 2 - 1
            d = rot @ Vector((u * tan_h, v * tan_h * aspect, -1))
            hits += body_hit(origin, d, inv, poly)
    min_frac.append((f, round(vis, 3), hits / 81, round(min(c.z for c in corners), 2)))

for f, vis, cov, near in min_frac:
    if f % 20 == 0 or f >= 296:
        print(f"  frame {f:3d}: bbox-on-screen {vis:.3f}  viewport-covered {cov:.2f}  nearest depth {near}")
check(min_frac[0][1] == 0, "frame 0: card fully outside the frame (left)")
check(all(c[2] == 1.0 for c in min_frac if c[0] >= 290), "frames 290-300: blue surface covers whole viewport incl. corners")
check(min(c[3] for c in min_frac) > cd.clip_start, "card never crosses camera near clip")
sc.frame_set(300)
check(abs((math.degrees(root.rotation_euler.z) - 180 + 180) % 360 - 180) < 0.01 and abs(math.degrees(root.rotation_euler.x)) < 0.01
      and min(math.degrees(root.rotation_euler.y) % 360, -math.degrees(root.rotation_euler.y) % 360) < 0.01 and max(abs(c - 1) for c in root.scale) < 1e-4,
      "frame 300: blue back to camera (flips end on 180 mod 360), square, unscaled")
sc.frame_set(0)
check(root.scale.x > 1.0, "squash & stretch active while flying")

# 4. GLB contents
with open(os.path.join(ROOT, "export", "card_animation.glb"), "rb") as fh:
    data = fh.read()
jlen = struct.unpack_from("<I", data, 12)[0]
g = json.loads(data[20:20 + jlen])
names = [n.get("name") for n in g["nodes"]]
print("GLB nodes:", names)
anim = g["animations"][0]
check(anim["name"] == "CardFlight", "GLB: clip named CardFlight")
times = g["accessors"][anim["samplers"][anim["channels"][0]["sampler"]]["input"]]
print("GLB animation:", anim["name"], "channels:",
      [(g["nodes"][c["target"]["node"]]["name"], c["target"]["path"]) for c in anim["channels"]],
      "time", times["min"], "->", times["max"], "keys", times["count"])
rootnode = g["nodes"][names.index("Card_Root")]
kids = [g["nodes"][i] for i in rootnode.get("children", [])]
check(len(kids) == 4 and all(len(k.get("children", [])) == 6 for k in kids), "GLB: 4 drawings x 6 parts under Card_Root")
check(abs(times["max"][0] - 10.0) < 1e-3 and times["count"] == 301, "GLB: 10.0 s, 301 sampled keys")
anims = g["animations"]
check(len(anims) == 1, "GLB: one clip (flight + drawing swaps) for scroll scrubbing")
boil = [(g["nodes"][c["target"]["node"]]["name"], a["samplers"][c["sampler"]]["interpolation"])
        for a in anims for c in a["channels"] if g["nodes"][c["target"]["node"]]["name"].startswith(("Card_Drawing_", "Wind_Drawing_"))]
print("GLB animations:", [a["name"] for a in anims], "boil samplers:", boil)
check(len(boil) == 8 and all(i == "STEP" for _, i in boil), "GLB: drawing swaps exported as STEP, one scale track per group")
check(len(g.get("images", [])) == 2, "GLB: paper textures embedded")
parts = [g["nodes"][c] for k in kids for c in [g["nodes"].index(k)] + k.get("children", [])]
check(all(not any(x in n for x in ("translation", "rotation", "scale", "matrix")) for n in parts),
      "GLB: drawings and parts at identity under Card_Root")

if "--render" in sys.argv:
    out = os.path.join(ROOT, "renders", "keyframes")
    os.makedirs(out, exist_ok=True)
    sc.render.resolution_percentage = 50
    sc.cycles.samples = 16
    sc.cycles.device = "CPU"
    for f in (16, 44, 68, 88, 112, 152, 192, 228, 300):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(out, f"frame_{f:03d}.png")
        bpy.ops.render.render(write_still=True)

print("ALL PASS" if ok else "SOME CHECKS FAILED")
