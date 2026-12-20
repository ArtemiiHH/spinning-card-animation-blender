"""Build the hand-drawn payment card animation in Blender, save .blend, export GLB.

Run with either:
    blender -b -P scripts/build_card_scene.py
    python scripts/build_card_scene.py          # with the `bpy` module installed

Outputs (relative to repo root):
    blender/card_animation.blend
    export/card_animation.glb
"""
import math
import os
import random

import bpy
import bmesh
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLEND_PATH = os.path.join(ROOT, "blender", "card_animation.blend")
GLB_PATH = os.path.join(ROOT, "export", "card_animation.glb")

# ---------------------------------------------------------------- settings
FPS = 30
FRAME_START, FRAME_END = 0, 300          # 300 frames = 10.0 s
TS = FRAME_END / 150                     # motion was designed on a 150-frame grid
DRAWINGS = 4                             # hand-drawn versions of the card
BOIL_EVERY = 3                           # frames each drawing is held (10 drawings/s)
CARD_W, CARD_H = 3.0, 1.89               # ISO card ratio ~1.586
CARD_T = 0.03                            # thickness
CARD_R = 0.16                            # corner radius
STROKE = 0.05                            # outline width
LAYER = 0.003                            # gap between stacked flat layers

BLUE = "#3663CE"
BLUE_EDGE = "#2747A0"
INK = "#151515"
CHIP = "#E0CD96"
STRIPE = "#A9BEF4"

random.seed(7)


# ---------------------------------------------------------------- helpers
def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    h = h.lstrip("#")
    return tuple(srgb_to_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (1.0,)


def hex_srgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def rounded_rect(w, h, r, step=0.03, arc_n=10):
    """Closed polyline of a rounded rectangle in the card plane (x, z), CCW."""
    pts = []
    corners = [  # (center, start angle)
        ((w / 2 - r, -h / 2 + r), -90),
        ((w / 2 - r, h / 2 - r), 0),
        ((-w / 2 + r, h / 2 - r), 90),
        ((-w / 2 + r, -h / 2 + r), 180),
    ]
    arcs = []
    for (cx, cz), a0 in corners:
        arcs.append([(cx + r * math.cos(math.radians(a0 + 90 * i / arc_n)),
                      cz + r * math.sin(math.radians(a0 + 90 * i / arc_n)))
                     for i in range(arc_n + 1)])
    for i, arc in enumerate(arcs):
        pts.extend(arc)
        a, b = arc[-1], arcs[(i + 1) % 4][0]
        n = max(1, int(math.dist(a, b) / step))
        pts.extend((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                   for k in range(1, n))
    return np.array(pts)


def normals_and_s(pts):
    """Outward normals and normalised arc length (0..1) for a CCW polyline."""
    nxt, prv = np.roll(pts, -1, 0), np.roll(pts, 1, 0)
    tan = nxt - prv
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    nrm = np.stack([tan[:, 1], -tan[:, 0]], 1)
    seg = np.linalg.norm(pts - prv, axis=1)
    s = np.cumsum(seg) - seg[0]
    return nrm, s / (s[-1] + seg[0])


def wobble(s, amp, freqs=(2, 3, 5, 8, 13, 21), weights=(0.35, 0.3, 0.2, 0.12, 0.07, 0.04)):
    """Periodic low-frequency noise along the outline: the 'hand-drawn' imperfection."""
    out = np.zeros_like(s)
    for f, wgt in zip(freqs, weights):
        out += wgt * np.sin(2 * math.pi * f * s + random.uniform(0, 2 * math.pi))
    return amp * out


def organic_outline(w, h, r, amp):
    pts = rounded_rect(w, h, r)
    nrm, s = normals_and_s(pts)
    return pts + nrm * wobble(s, amp)[:, None]


def mesh_obj(name, bm, materials, parent):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in materials:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    return ob


UV_OFFSET = [0.0, 0.0]          # changed per drawing so the paper grain shifts too


def planar_uv(bm, w, h):
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            x, _, z = lp.vert.co
            lp[uv].uv = ((x + w / 2) / w + UV_OFFSET[0], (z + h / 2) / h + UV_OFFSET[1])


def flat_disc(bm, poly, y, flip=False):
    """Fan-triangulated flat polygon at depth y (stable triangulation for GLB)."""
    c = poly.mean(0)
    cv = bm.verts.new((c[0], y, c[1]))
    vs = [bm.verts.new((p[0], y, p[1])) for p in poly]
    faces = []
    for i in range(len(vs)):
        tri = (cv, vs[i], vs[(i + 1) % len(vs)])
        faces.append(bm.faces.new(tri[::-1] if flip else tri))
    return vs, faces


def slab(name, poly, y_front, y_back, face_mat, side_mat, parent, uv_size):
    """Extruded flat shape. Front faces -Y (toward camera at rest)."""
    bm = bmesh.new()
    fv, ff = flat_disc(bm, poly, y_front, flip=False)
    bv, bf = flat_disc(bm, poly, y_back, flip=True)
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((fv[i], fv[j], bv[j], bv[i]))
        f.material_index = 1
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    planar_uv(bm, *uv_size)
    mats = [face_mat, side_mat] if side_mat else [face_mat]
    if not side_mat:
        for f in bm.faces:
            f.material_index = 0
    return mesh_obj(name, bm, mats, parent)


def stroke_ring(name, center_line, width, y, facing_front, mat, parent, inner_frac=0.4, drift=0.0):
    """Black ink stroke as a flat ring with varying width around a closed polyline."""
    nrm, s = normals_and_s(center_line)
    wv = width * (1 + 0.35 * np.sin(2 * math.pi * 4 * s + random.uniform(0, 6.28))
                  + 0.2 * np.sin(2 * math.pi * 9 * s + random.uniform(0, 6.28))
                  + 0.1 * np.sin(2 * math.pi * 17 * s + random.uniform(0, 6.28)))
    # the ink drifts on and off the fill edge, like a line drawn freehand over a shape
    center_line = center_line + nrm * wobble(s, drift, freqs=(3, 5, 9), weights=(0.5, 0.3, 0.2))[:, None]
    nrm, s = normals_and_s(center_line)
    inner = center_line - nrm * (wv * inner_frac)[:, None]
    outer = center_line + nrm * (wv * (1 - inner_frac))[:, None]
    bm = bmesh.new()
    iv = [bm.verts.new((p[0], y, p[1])) for p in inner]
    ov = [bm.verts.new((p[0], y, p[1])) for p in outer]
    n = len(center_line)
    for i in range(n):
        j = (i + 1) % n
        quad = (iv[i], iv[j], ov[j], ov[i])
        bm.faces.new(quad if facing_front else quad[::-1])
    bm.normal_update()
    return mesh_obj(name, bm, [mat], parent)


# ---------------------------------------------------------------- textures / materials
def paper_image(name, hex_color, size=1024, strength=0.07):
    """Procedural paper grain + faint fibres baked into the colour, packed in the .blend."""
    rng = np.random.default_rng(11)
    # tileable multi-scale noise: white noise low-passed in the frequency domain
    k = np.fft.fftfreq(size)
    k2 = k[:, None] ** 2 + k[None, :] ** 2
    acc = np.zeros((size, size))
    for sigma_px, wgt in ((60, 0.4), (16, 0.3), (4, 0.2), (1, 0.1)):
        spec = np.fft.fft2(rng.normal(size=(size, size)))
        layer = np.real(np.fft.ifft2(spec * np.exp(-2 * (math.pi * sigma_px) ** 2 * k2)))
        acc += wgt * layer / (layer.std() + 1e-9)
    fibres = np.zeros((size, size))
    for _ in range(400):
        x, y = rng.integers(0, size, 2)
        ang, ln = rng.uniform(0, math.pi), rng.integers(10, 40)
        for t in range(ln):
            fibres[int(y + t * math.sin(ang)) % size, int(x + t * math.cos(ang)) % size] = 1
    acc = (acc - acc.mean()) / (acc.std() + 1e-6)
    shade = 1 - strength * 0.5 + strength * 0.25 * acc - strength * 0.6 * fibres
    rgb = np.clip(hex_srgb(hex_color)[None, None, :] * shade[:, :, None], 0, 1)
    px = np.concatenate([rgb, np.ones((size, size, 1))], 2).astype(np.float32)
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.pixels.foreach_set(px.ravel())
    img.file_format = "PNG"
    img.pack()
    return img


def flat_material(name, hex_color, image=None, emission=0.5):
    """Flat, cel-like material: Principled + emission of the same colour.

    Survives glTF export as baseColor(+texture) + emissive(+texture), so it reads flat
    in Three.js under any lighting.
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    bsdf.inputs["Emission Strength"].default_value = emission
    if image:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.location = (-400, 200)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    else:
        bsdf.inputs["Base Color"].default_value = hex_lin(hex_color)
        bsdf.inputs["Emission Color"].default_value = hex_lin(hex_color)
    return mat


# ---------------------------------------------------------------- scene
def build():
    reset_scene()
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = FRAME_START, FRAME_END
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.film_transparent = True
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = hex_lin("#F1F0EC")
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35

    # camera: stationary, looking down +Y
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens, cam_data.sensor_width, cam_data.sensor_fit = 50, 36, "HORIZONTAL"
    cam_data.clip_start, cam_data.clip_end = 0.1, 100
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0, -10, 0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = cam

    # lighting: soft key sun + fill (materials are mostly emissive => flat look)
    for nm, energy, rot in (("Key_Sun", 1.2, (50, 10, -30)), ("Fill_Sun", 0.5, (70, -20, 140))):
        ld = bpy.data.lights.new(nm, "SUN")
        ld.energy, ld.angle = energy, math.radians(15)
        lo = bpy.data.objects.new(nm, ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = tuple(math.radians(a) for a in rot)

    # materials
    m_blue = flat_material("Card_Blue_Paper", BLUE, paper_image("paper_blue", BLUE))
    m_edge = flat_material("Card_Edge", BLUE_EDGE)
    m_ink = flat_material("Ink_Outline", INK, emission=1.0)
    m_chip = flat_material("Chip_Gold", CHIP, paper_image("paper_chip", CHIP, 256))
    m_stripe = flat_material("Stripe_Light", STRIPE)

    # shared parent (the only animated object)
    root = bpy.data.objects.new("Card_Root", None)
    root.empty_display_type, root.empty_display_size = "PLAIN_AXES", 0.5
    scene.collection.objects.link(root)

    drawings = []
    for i in range(DRAWINGS):
        drawings.append(build_drawing(chr(65 + i), i, root, m_blue, m_edge, m_ink, m_chip, m_stripe))

    animate(root)
    animate_boil(drawings)
    for ob in [root] + drawings:             # one NLA track per object, same name => one glTF clip
        act = ob.animation_data.action
        track = ob.animation_data.nla_tracks.new()
        track.name = "CardFlight"
        track.strips.new(act.name, FRAME_START, act)
        ob.animation_data.action = None
    return scene, root


def build_drawing(tag, seed, root, m_blue, m_edge, m_ink, m_chip, m_stripe):
    """One hand-drawn version of the card: every outline gets its own wobble."""
    random.seed(100 + seed * 17)
    UV_OFFSET[:] = [random.random(), random.random()]
    grp = bpy.data.objects.new(f"Card_Drawing_{tag}", None)
    grp.empty_display_type, grp.empty_display_size = "PLAIN_AXES", 0.3
    bpy.context.collection.objects.link(grp)
    grp.parent = root

    yf, yb = -CARD_T / 2, CARD_T / 2
    body_line = organic_outline(CARD_W, CARD_H, CARD_R, amp=0.024)
    slab(f"Card_Body_{tag}", body_line, yf, yb, m_blue, m_edge, grp, (CARD_W, CARD_H))
    stroke_ring(f"Card_Outline_Front_{tag}", body_line, STROKE, yf - LAYER, True, m_ink, grp, drift=0.012)
    stroke_ring(f"Card_Outline_Back_{tag}", body_line, STROKE, yb + LAYER, False, m_ink, grp, drift=0.012)

    # chip (front, upper-left), a little off-square and jittered per drawing
    chip_line = organic_outline(0.42, 0.32, 0.07, amp=0.009)
    chip_line += np.array([-0.95 + random.uniform(-0.015, 0.015), 0.25 + random.uniform(-0.015, 0.015)])
    slab(f"Card_Chip_{tag}", chip_line, yf - 2 * LAYER, yf - LAYER, m_chip, None, grp, (CARD_W, CARD_H))
    stroke_ring(f"Card_Chip_Outline_{tag}", chip_line, 0.024, yf - 3 * LAYER, True, m_ink, grp, drift=0.005)

    # light stripe (front, lower): a marker line that bows and thins a little
    stripe_line = organic_outline(1.6, 0.065, 0.03, amp=0.006)
    x = stripe_line[:, 0]
    bow = random.uniform(0.02, 0.04) * np.sin(math.pi * (x + 0.8) / 1.6 + random.uniform(-0.4, 0.4))
    tilt = random.uniform(-0.02, 0.02) * x
    stripe_line = stripe_line + np.stack([np.zeros_like(x), bow + tilt], 1) + np.array([-0.35, -0.42])
    slab(f"Card_Stripe_{tag}", stripe_line, yf - 2 * LAYER, yf - LAYER, m_stripe, None, grp, (CARD_W, CARD_H))
    return grp


def boil_sequence():
    """Which drawing shows on each frame: held BOIL_EVERY frames, never the same twice in a row."""
    rng = random.Random(3)
    seq, last = [], -1
    for _ in range(FRAME_END // BOIL_EVERY + 1):
        pick = rng.choice([i for i in range(DRAWINGS) if i != last])
        seq.append(pick)
        last = pick
    return [seq[f // BOIL_EVERY] for f in range(FRAME_END + 1)]


def animate_boil(drawings):
    """Swap drawings with stepped scale keys (1 = shown, 0 = hidden): exports as glTF STEP."""
    seq = boil_sequence()
    for i, grp in enumerate(drawings):
        prev = None
        for f in range(FRAME_END + 1):
            on = seq[f] == i
            if on != prev:
                grp.scale = (1, 1, 1) if on else (0, 0, 0)
                grp.keyframe_insert("scale", frame=f)
                prev = on
        for fc in fcurves_of(grp.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
        grp.animation_data.action.name = f"Boil_{grp.name[-1]}"


# ---------------------------------------------------------------- animation
# Draft 2: cartoon flight. The path is designed in SCREEN space (u, v in -1..1,
# v up) plus a camera distance d, then converted to world space every frame.
# Tweak the numbers below; the build bakes one key per frame on Card_Root.
TAN_H = 18 / 50                     # camera: 36 mm sensor, 50 mm lens
TAN_V = TAN_H * 9 / 16
CAM_Y = -10.0

START = (-1.25, -1.2)               # off-screen, bottom-left corner
LOOP_C, LOOP_R = (-0.05, -0.30), 0.20         # loop-the-loop centre, radius (u units)
ARC_C, ARC_R = (0.45, None), 0.32             # anticlockwise climb on the right
ARC_END_DEG = 150                   # where the climb hands over to the flip
CENTER = (0.0, 0.0)

F_LOOP_IN, F_ARC_END, F_FLIP_END, F_END = round(28 * TS), round(100 * TS), round(132 * TS), FRAME_END

# path speed (relative) at frames: fast whoosh in, slower over the loop top
SPEED_KEYS = [(f * TS, v) for f, v in [(0, 1.9), (18, 1.05), (28, 1.15), (38, 0.8), (47, 0.75), (58, 1.35),
                                       (70, 1.2), (88, 1.0), (100, 0.85)]]
# distance from camera (apparent size): tiny until the loop is done, then grows
DIST_KEYS = [(f * TS, d) for f, d in [(0, 48), (58, 44), (100, 15), (126, 6.0), (150, 2.6)]]
# flip around the card's vertical axis, with wind-up and overshoot
FLIP_KEYS = [(f * TS, a) for f, a in [(0, 0), (100, 0), (107, -20), (124, 194), (132, 176), (140, 180), (150, 180)]]


def pchip(keys):
    """Monotone cubic through (x, y) keys: smooth, no overshoot beyond the keys."""
    xs = np.array([k[0] for k in keys], float)
    ys = np.array([k[1] for k in keys], float)
    h = np.diff(xs)
    dl = np.diff(ys) / h
    m = np.zeros_like(ys)
    for i in range(1, len(ys) - 1):
        if dl[i - 1] * dl[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i])
    m[0], m[-1] = dl[0], dl[-1]

    def f(x):
        x = min(max(x, xs[0]), xs[-1])
        i = min(np.searchsorted(xs, x, side="right") - 1, len(h) - 1)
        t = (x - xs[i]) / h[i]
        h00, h10 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t
        h01, h11 = -2 * t**3 + 3 * t**2, t**3 - t**2
        return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return f


def smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def build_path():
    """Dense polyline in pixel space (1920x1080 frame, y up) + loop-progress per point."""
    px = np.array([960.0, 540.0])
    lr = np.array([LOOP_R, LOOP_R * 16 / 9])            # round in pixels
    ar = np.array([ARC_R, ARC_R * 16 / 9])
    lc = np.array(LOOP_C)
    bottom = lc + np.array([0, -lr[1]])                 # loop entry/exit point
    ac = np.array([ARC_C[0], bottom[1] + ar[1]])
    pts, loop = [], []

    s0 = np.array(START)                                # A: corner -> along the bottom
    c1, c2 = s0 + np.array([0.25, 0.45]), bottom - np.array([0.55, 0.0])
    for t in np.linspace(0, 1, 120, endpoint=False):
        p = (1 - t)**3 * s0 + 3 * (1 - t)**2 * t * c1 + 3 * (1 - t) * t**2 * c2 + t**3 * bottom
        pts.append(p); loop.append(0.0)
    for t in np.linspace(0, 1, 240, endpoint=False):    # B: full loop-the-loop, anticlockwise
        th = math.radians(-90 + 360 * t)
        pts.append(lc + lr * np.array([math.cos(th), math.sin(th)])); loop.append(t)
    start2 = np.array([ac[0], bottom[1]])
    for t in np.linspace(0, 1, 40, endpoint=False):     # C: short run right
        pts.append(bottom + (start2 - bottom) * t); loop.append(1.0)
    for t in np.linspace(0, 1, 200):                    # D: anticlockwise climb on the right
        th = math.radians(-90 + (ARC_END_DEG + 90) * t)
        pts.append(ac + ar * np.array([math.cos(th), math.sin(th)])); loop.append(1.0)
    pts = np.array(pts) * px
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    return pts, seg, np.array(loop)


def sample_motion():
    """Per-frame (u, v, d, roll_deg, pitch_deg, yaw_deg, stretch)."""
    pts, seg, loop = build_path()
    speed = pchip(SPEED_KEYS)
    raw = np.array([speed(f) for f in range(F_ARC_END + 1)])
    dist_along = np.r_[0, np.cumsum((raw[:-1] + raw[1:]) / 2)]
    dist_along *= seg[-1] / dist_along[-1]              # arrive exactly at the arc end

    def at(sv):
        i = min(np.searchsorted(seg, sv, side="right") - 1, len(seg) - 2)
        t = (sv - seg[i]) / (seg[i + 1] - seg[i])
        return pts[i] + (pts[i + 1] - pts[i]) * t, loop[i] + (loop[i + 1] - loop[i]) * t

    uv, loopp = [], []
    for f in range(F_ARC_END + 1):
        p, lp = at(dist_along[f])
        uv.append(p / np.array([960.0, 540.0])); loopp.append(lp)
    # E: hand over from the arc to the centre (Hermite, matching velocity), then hold centre
    p0, v0 = uv[-1], (uv[-1] - uv[-2])
    n1 = F_FLIP_END - F_ARC_END
    for k in range(1, F_END - F_ARC_END + 1):
        if k <= n1:
            t = k / n1
            h00, h10, h01 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2
            p = h00 * p0 + h10 * v0 * n1 + h01 * (np.array(CENTER) + [0, 0.03])
        else:
            t = smoothstep(F_FLIP_END, F_END, F_ARC_END + k)
            p = np.array(CENTER) + [0, 0.03 * (1 - t)]
        uv.append(p); loopp.append(1.0)
    uv = np.array(uv)

    vel = np.gradient(uv * np.array([960.0, 540.0]), axis=0)
    heading = np.degrees(np.unwrap(np.arctan2(vel[:, 1], vel[:, 0])))
    spd = np.linalg.norm(vel, axis=1)
    dist = pchip([(f, math.log(d)) for f, d in DIST_KEYS])
    flip = pchip(FLIP_KEYS)

    out = []
    for f in range(F_END + 1):
        spin = 360 * loopp[f]                                    # card follows the loop
        # lean into the direction of travel (heading 0 = flying right, level)
        rel = heading[min(f, F_ARC_END)] - spin
        fade_bank = 1 - smoothstep(F_ARC_END - 5 * TS, F_FLIP_END, f)
        bank = max(-40, min(40, 0.5 * rel)) * fade_bank
        flutter = 13 * (1 - smoothstep(88 * TS, 118 * TS, f))              # paper-like wobble
        pitch = flutter * math.sin(2 * math.pi * f / (13 * TS))
        yaw_wob = 0.8 * flutter * math.sin(2 * math.pi * f / (19 * TS) + 1.0)
        stretch = 0.22 * spd[f] / spd[:F_ARC_END].max() * (1 - smoothstep(95 * TS, 118 * TS, f))
        out.append((uv[f][0], uv[f][1], math.exp(dist(f)), spin + bank, pitch,
                    flip(f) + yaw_wob, stretch))
    return out


def animate(root):
    root.rotation_mode = "ZXY"     # Z (card's vertical axis) = flip, X = pitch, Y = screen roll
    for f, (u, v, d, roll, pitch, yaw, st) in enumerate(sample_motion()):
        root.location = (u * TAN_H * d, CAM_Y + d, v * TAN_V * d)
        # Blender +Y roll is clockwise as seen by the camera, screen angles are anticlockwise
        root.rotation_euler = (math.radians(pitch), math.radians(-roll), math.radians(yaw))
        root.scale = (1 + st, 1, 1 / (1 + st))                  # squash & stretch
        for path in ("location", "rotation_euler", "scale"):
            root.keyframe_insert(path, frame=f)
    act = root.animation_data.action
    act.name = "CardFlight"
    for fc in fcurves_of(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"     # one key per frame: the curve itself is the motion


def fcurves_of(action):
    """Blender 4.4+ layered actions keep F-curves in channelbags."""
    if hasattr(action, "fcurves") and len(action.fcurves):
        return list(action.fcurves)
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


# ---------------------------------------------------------------- output
def glb_steps(path, prefix):
    """Fix-ups after export. The exporter bakes NLA animation as LINEAR. Drawing swaps are sampled every frame,
    so switching their samplers to STEP is exact and stops half-scaled in-betweens."""
    import json
    import struct
    with open(path, "rb") as fh:
        data = fh.read()
    jlen = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20 + jlen])
    for anim in g.get("animations", []):
        for ch in anim["channels"]:
            if g["nodes"][ch["target"]["node"]].get("name", "").startswith(prefix):
                anim["samplers"][ch["sampler"]]["interpolation"] = "STEP"
    # drawings and their parts sit at identity under Card_Root. Hidden drawings have scale 0 at
    # export time, so the exporter's parent-inverse maths yields garbage: reset them to identity.
    for nd in g["nodes"]:
        if nd.get("name", "").startswith(prefix):
            for i in [g["nodes"].index(nd)] + nd.get("children", []):
                for key in ("translation", "rotation", "scale", "matrix"):
                    g["nodes"][i].pop(key, None)
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    rest = data[20 + jlen:]                              # BIN chunk, untouched
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + len(rest))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + rest
    with open(path, "wb") as fh:
        fh.write(out)


def save_and_export(scene):
    os.makedirs(os.path.dirname(BLEND_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
    scene.frame_set(FRAME_START)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH, compress=True)
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_cameras=True,
        export_lights=False,
        export_animations=True,
        export_frame_range=True,
        export_force_sampling=True,
        export_anim_slide_to_zero=True,
        export_animation_mode="NLA_TRACKS",  # same-named tracks merge: one clip "CardFlight"
        export_optimize_animation_size=False,
    )
    glb_steps(GLB_PATH, "Card_Drawing_")
    # web preview: the same GLB as a JS module (the artifact host does not serve .glb)
    import base64
    with open(GLB_PATH, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    with open(os.path.join(ROOT, "viewer", "card_animation_glb.js"), "w") as fh:
        fh.write(f'export default "{b64}";\n')


if __name__ == "__main__":
    sc, _ = build()
    save_and_export(sc)
    print("saved", BLEND_PATH)
    print("exported", GLB_PATH)
