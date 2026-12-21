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

    # wind lines: own rig so they don't flip or flutter with the card
    wind_root = bpy.data.objects.new("Wind_Root", None)
    wind_root.empty_display_type, wind_root.empty_display_size = "PLAIN_AXES", 0.4
    scene.collection.objects.link(wind_root)
    wind_anchor = bpy.data.objects.new("Wind_Anchor", None)     # sits at the card's back edge
    wind_anchor.empty_display_type, wind_anchor.empty_display_size = "SINGLE_ARROW", 0.3
    scene.collection.objects.link(wind_anchor)
    wind_anchor.parent = wind_root
    wind_anchor.location = (-CARD_W / 2 - 0.08, 0.08, 0)        # behind the card, a bit further back
    winds = [build_wind(chr(65 + i), i, wind_anchor, m_ink) for i in range(DRAWINGS)]

    animate(root, wind_root, wind_anchor)
    animate_boil(drawings)
    animate_boil(winds)                      # same sequence: wind boils with the card drawing
    for ob in [root] + drawings + [wind_root, wind_anchor] + winds:   # same track name => one glTF clip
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


def build_wind(tag, seed, anchor, m_ink):
    """One hand-drawn set of wind streaks: tapered ink strokes trailing to -X."""
    rnd = random.Random(500 + seed * 31)
    grp = bpy.data.objects.new(f"Wind_Drawing_{tag}", None)
    grp.empty_display_type, grp.empty_display_size = "PLAIN_AXES", 0.2
    bpy.context.collection.objects.link(grp)
    grp.parent = anchor
    for j, (z0, gap, length, width) in enumerate(WIND_LINES):
        z0 += rnd.uniform(-0.04, 0.04)
        length *= rnd.uniform(0.9, 1.1)
        bow = rnd.uniform(-0.06, 0.06)
        n = 36
        t = np.linspace(0, 1, n)
        x = -(gap + rnd.uniform(-0.04, 0.04)) - length * t
        z = z0 + bow * np.sin(math.pi * t) + 0.012 * np.sin(2 * math.pi * (2.5 * t + rnd.random()))
        w = width * np.clip(4 * t * (1 - t), 0, 1) ** 0.45 * (1.15 - 0.45 * t)   # brush taper
        w = np.maximum(w, 0.002)
        bm = bmesh.new()
        top = [bm.verts.new((x[i], 0, z[i] + w[i] / 2)) for i in range(n)]
        bot = [bm.verts.new((x[i], 0, z[i] - w[i] / 2)) for i in range(n)]
        for i in range(n - 1):
            bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))       # faces the camera (-Y)
        bm.normal_update()
        mesh_obj(f"Wind_Line_{tag}{j + 1}", bm, [m_ink], grp)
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

# The path is drawn by HEADING: the direction of travel changes smoothly along the path,
# so every turn is a clean curve (no straight joins) and the card can point where it flies.
# Units are pixels of the 1920x1080 frame, origin at the centre, y up.
START_PX = (-1080.0, -585.0)        # off-screen, bottom-left corner
ENTRY_LEN = 1150.0                  # sweep out of the corner and along the bottom
LOOP_R = 240.0                      # loop-the-loop radius
MID_LEN = 260.0                     # gentle bend between the loop and the climb
CLIMB_R = 365.0                     # anticlockwise climb up the right side
CLIMB_TURN = 215.0                  # degrees turned during the climb
ENTRY_HEADING = 40.0                # degrees: flying up-right out of the corner
CENTER = (0.0, 0.0)

F_ARC_END, F_FLIP_END, F_END = round(100 * TS), round(132 * TS), FRAME_END

# cartoon timing: speed (relative) at points along the path. Whips into the loop, eases off
# over the top, slows right down on the way out, then picks up again for the climb.
SPEED_PLAN = [("start", 0.95), ("entry_mid", 1.15), ("entry_end", 1.65), ("loop_q1", 1.8),
              ("loop_top", 1.25), ("loop_q3", 0.72), ("loop_end", 0.5), ("climb_start", 0.85),
              ("climb_mid", 1.25), ("end", 0.9)]
# rotation follow-through: the card's turn trails the path a little and overshoots when it slows
ROLL_SPRING = 0.12                  # stiffness per frame^2 (higher = tighter follow)
ROLL_DAMPING = 0.55                 # 1 = no overshoot
# wind lines behind the card: (height, gap behind card, length, width) in card units
WIND_LINES = [(0.62, 0.15, 1.15, 0.07), (0.10, 0.05, 1.85, 0.085),
              (-0.45, 0.22, 1.3, 0.07), (0.36, 1.45, 0.45, 0.055)]
WIND_FADE = (round(92 * TS), round(99 * TS))   # wind gone before the grow + flip
# distance from camera (apparent size) by frame; "loop_start"/"loop_end" come from the timing.
# Starts far away and comes toward the screen as it flies right along the bottom.
DIST_KEYS_SPEC = [(0, 95), ("loop_start", 42), ("loop_end", 38), (F_ARC_END, 15), (126 * TS, 6.0), (FRAME_END, 2.6)]
LOOP_DEPTH = 0.3                    # loop tilted in depth: up to 30% further away over the top
# 3D tilt while flying: the nose turns toward the screen when the card comes closer (around its
# vertical axis = Three.js Y), and the card banks its top/bottom edges into turns
TILT_TOWARD = 0.75                  # share of the true 3D travel angle
TILT_MAX = 42                       # degrees
BANK_PER_DEG = 3.5                  # bank degrees per degree/frame of turning
BANK_MAX = 30
TILT_FADE = (round(92 * TS), round(103 * TS))   # tilts gone before the flips
# flip: 2.5 fast turns around the card's vertical axis (ends on the blue back), with a
# quick wind-up, a spin that speeds up then slows, a small overshoot and a settle
FLIP_KEYS = [(f * TS, a) for f, a in [(0, 0), (100, 0), (104, -25), (108, 40), (113, 300), (118, 600),
                                      (123, 820), (127, 905), (131, 918), (135, 896), (140, 900), (150, 900)]]
FLIP_TILT = 10                      # degrees of coin-like wobble while spinning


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
    """Dense path in pixels from a smooth heading curve. Returns points, arc length, heading
    (unwrapped degrees) and named arc-length landmarks."""
    l1, l2 = ENTRY_LEN, ENTRY_LEN + 2 * math.pi * LOOP_R
    l3 = l2 + MID_LEN
    lc = CLIMB_R * math.radians(CLIMB_TURN)
    mid_turn = math.degrees(MID_LEN / CLIMB_R) * 0.45
    h_keys = [(0, ENTRY_HEADING), (l1 * 0.55, 8), (l1, 0)]
    h_keys += [(l1 + (l2 - l1) * q, 360 * q) for q in (0.25, 0.5, 0.75, 1.0)]       # the loop
    h_keys += [(l3, 360 + mid_turn), (l3 + lc / 2, 360 + mid_turn + CLIMB_TURN / 2),
               (l3 + lc, 360 + mid_turn + CLIMB_TURN)]                              # the climb
    hf = pchip(h_keys)
    s = np.linspace(0, l3 + lc, 6000)
    head = np.array([hf(x) for x in s])
    th = np.radians(head)
    step = s[1] - s[0]
    d = np.stack([np.cos(th), np.sin(th)], 1) * step
    pts = np.array(START_PX) + np.r_[np.zeros((1, 2)), np.cumsum(d[:-1], 0)]
    marks = {"start": 0.0, "entry_mid": l1 / 2, "entry_end": l1,
             "loop_q1": l1 + (l2 - l1) * 0.25, "loop_top": l1 + (l2 - l1) * 0.5,
             "loop_q3": l1 + (l2 - l1) * 0.75, "loop_end": l2, "climb_start": l3,
             "climb_mid": l3 + lc / 2, "end": l3 + lc}
    return pts, s, head, marks


def spring_follow(target):
    """Damped spring chasing the target angle: follow-through and a little overshoot.
    The leftover error is eased out over the hold so the last frame lands exactly."""
    k, c = ROLL_SPRING, 2 * ROLL_DAMPING * math.sqrt(ROLL_SPRING)
    x, v, out = target[0], target[1] - target[0], []
    for tgt in target:
        out.append(x)
        v += k * (tgt - x) - c * v
        x += v
    out = np.array(out)
    err = out - target
    for f in range(F_FLIP_END, F_END + 1):
        out[f] -= err[f] * smoothstep(F_FLIP_END, F_END - 4 * TS, f)
    return out


def sample_motion():
    """Per-frame (u, v, d, roll_deg, pitch_deg, yaw_deg, stretch, wind)."""
    pts, s, head, marks = build_path()
    loop_end_s = marks["loop_end"]
    speed = pchip([(marks[name], v) for name, v in SPEED_PLAN])
    inv_v = np.array([1 / speed(x) for x in s])
    t_of_s = np.r_[0, np.cumsum((inv_v[:-1] + inv_v[1:]) / 2 * np.diff(s))]
    t_of_s *= F_ARC_END / t_of_s[-1]                     # path takes frames 0..F_ARC_END
    s_of_f = np.interp(np.arange(F_ARC_END + 1), t_of_s, s)
    loop_end_f = float(np.interp(loop_end_s, s, t_of_s))
    px = np.stack([np.interp(s_of_f, s, pts[:, 0]), np.interp(s_of_f, s, pts[:, 1])], 1)
    hd = np.interp(s_of_f, s, head)

    # after the path: glide into the centre (Hermite, matching velocity), then hold
    p0, v0 = px[-1], px[-1] - px[-2]
    n1 = F_FLIP_END - F_ARC_END
    tail = []
    for k in range(1, F_END - F_ARC_END + 1):
        if k <= n1:
            t = k / n1
            h00, h10, h01 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2
            tail.append(h00 * p0 + h10 * v0 * n1 + h01 * (np.array(CENTER) + [0, 16]))
        else:
            t = smoothstep(F_FLIP_END, F_END, F_ARC_END + k)
            tail.append(np.array(CENTER) + [0, 16 * (1 - t)])
    px = np.r_[px, np.array(tail)]
    uv = px / np.array([960.0, 540.0])

    # roll: the card points along its path; afterwards it keeps turning the same way
    # until it is upright again (next multiple of 360), easing to a stop
    h_end, rate = hd[-1], hd[-1] - hd[-2]
    target = math.ceil(h_end / 360) * 360
    roll_t = []
    for k in range(1, F_END - F_ARC_END + 1):
        t = min(k / (F_FLIP_END - F_ARC_END + 8 * TS), 1.0)
        T = F_FLIP_END - F_ARC_END + 8 * TS
        h00, h10, h01 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2
        roll_t.append(h00 * h_end + h10 * rate * T + h01 * target)
    roll = spring_follow(np.r_[hd, roll_t])

    vel = np.gradient(px, axis=0)
    spd = np.linalg.norm(vel, axis=1)
    loop_start_f = float(np.interp(marks["entry_end"], s, t_of_s))
    named = {"loop_start": loop_start_f, "loop_end": loop_end_f}
    dist = pchip([(named.get(f, f), math.log(d)) for f, d in DIST_KEYS_SPEC])
    d_arr = np.array([math.exp(dist(f)) for f in range(F_END + 1)])
    # loop tilted in depth: further away over the top, back at the bottom (zero slope at both ends)
    for f in range(F_ARC_END + 1):
        q = (s_of_f[f] - marks["entry_end"]) / (marks["loop_end"] - marks["entry_end"])
        if 0 < q < 1:
            d_arr[f] *= 1 + LOOP_DEPTH * (1 - math.cos(2 * math.pi * q)) / 2

    # true 3D velocity: screen motion in world units + motion toward the camera
    world = np.stack([uv[:, 0] * TAN_H * d_arr, d_arr, uv[:, 1] * TAN_V * d_arr], 1)
    wv = np.gradient(world, axis=0)
    toward = np.degrees(np.arctan2(-wv[:, 1], np.hypot(wv[:, 0], wv[:, 2])))
    turn = np.gradient(roll)
    tilt_fade = np.array([1 - smoothstep(*TILT_FADE, f) for f in range(F_END + 1)])
    yaw3d = np.clip(TILT_TOWARD * toward, -TILT_MAX, TILT_MAX) * tilt_fade
    bank = np.clip(BANK_PER_DEG * turn, -BANK_MAX, BANK_MAX) * tilt_fade
    # soften: 5-frame moving average, so the tilts ease in and out
    kern = np.ones(5) / 5
    yaw3d = np.convolve(np.pad(yaw3d, 2, mode="edge"), kern, "valid")
    bank = np.convolve(np.pad(bank, 2, mode="edge"), kern, "valid")
    flip = pchip(FLIP_KEYS)
    print(f"tilt: toward-screen {yaw3d.min():.0f}..{yaw3d.max():.0f} deg, bank {bank.min():.0f}..{bank.max():.0f} deg")
    print(f"timing: loop {np.interp(ENTRY_LEN, s, t_of_s):.0f}-{loop_end_f:.0f}, climb to {F_ARC_END}, "
          f"flip done {F_FLIP_END}, end {F_END}; roll {h_end:.0f} -> {target}")

    out = []
    for f in range(F_END + 1):
        flutter = 6 * (1 - smoothstep(88 * TS, 118 * TS, f))     # gentle paper wobble
        pitch = flutter * math.sin(2 * math.pi * f / (13 * TS))
        spin = min(max((f - 104 * TS) / (31 * TS), 0.0), 1.0)          # 0..1 through the flips
        pitch += FLIP_TILT * math.sin(math.pi * spin) * math.sin(math.pi * spin * 2.5)
        yaw_wob = 0.6 * flutter * math.sin(2 * math.pi * f / (19 * TS) + 1.0)
        stretch = 0.18 * spd[f] / spd[:F_ARC_END].max() * (1 - smoothstep(95 * TS, 118 * TS, f))
        # wind lines: longer the faster it flies, gone before the flip
        wind = 1.3 * smoothstep(0.3, 1.0, spd[f] / spd[:F_ARC_END].max()) * (1 - smoothstep(*WIND_FADE, f))
        # Blender: -Z turns the nose (+X) toward the camera; -X tilts the top edge away
        out.append((uv[f][0], uv[f][1], d_arr[f], roll[f], pitch - bank[f],
                    flip(f) + yaw_wob - yaw3d[f], stretch, wind))
    return out


def animate(root, wind_root, wind_anchor):
    root.rotation_mode = "ZXY"     # Z (card's vertical axis) = flip, X = pitch, Y = screen roll
    for f, (u, v, d, roll, pitch, yaw, st, wind) in enumerate(sample_motion()):
        root.location = (u * TAN_H * d, CAM_Y + d, v * TAN_V * d)
        # wind follows the card's position and screen roll only (stays flat to the camera)
        wind_root.location = root.location
        wind_root.rotation_euler = (0, math.radians(-roll), 0)
        wind_anchor.scale = (wind, 1, 1)                        # lines stretch with speed
        for ob, paths in ((wind_root, ("location", "rotation_euler")), (wind_anchor, ("scale",))):
            for path in paths:
                ob.keyframe_insert(path, frame=f)
        # Blender +Y roll is clockwise as seen by the camera, screen angles are anticlockwise
        root.rotation_euler = (math.radians(pitch), math.radians(-roll), math.radians(yaw))
        root.scale = (1 + st, 1, 1 / (1 + st))                  # squash & stretch
        for path in ("location", "rotation_euler", "scale"):
            root.keyframe_insert(path, frame=f)
    for ob, nm in ((root, "CardFlight"), (wind_root, "WindFollow"), (wind_anchor, "WindStretch")):
        ob.animation_data.action.name = nm
        for fc in fcurves_of(ob.animation_data.action):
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
    """Fix-ups after export, for the drawing groups (names starting with `prefix`).

    The exporter bakes NLA animation as LINEAR, and for groups under an animated or
    zero-scaled parent it mis-computes their local transforms (scales of 16, wild
    translations). Their animation is fully known, so rewrite it exactly: only a scale
    track, 1 when the drawing is shown and 0 when hidden, with STEP interpolation.
    Their rest transforms, and those of their parts, are reset to identity."""
    import json
    import struct
    with open(path, "rb") as fh:
        data = fh.read()
    jlen = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20 + jlen])
    blen = struct.unpack_from("<I", data, 20 + jlen)[0]
    binary = bytearray(data[28 + jlen:28 + jlen + blen])
    seq = boil_sequence()

    def view(acc_i, comps):
        a = g["accessors"][acc_i]
        bv = g["bufferViews"][a["bufferView"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(binary, np.float32, a["count"] * comps, off).reshape(a["count"], comps)

    is_group = lambda ch: g["nodes"][ch["target"]["node"]].get("name", "").startswith(prefix)
    for anim in g.get("animations", []):
        keep = [ch for ch in anim["channels"] if not (is_group(ch) and ch["target"]["path"] != "scale")]
        used = sorted({ch["sampler"] for ch in keep})
        remap = {old: new for new, old in enumerate(used)}
        anim["samplers"] = [anim["samplers"][i] for i in used]
        for ch in keep:
            ch["sampler"] = remap[ch["sampler"]]
        anim["channels"] = keep
        for ch in keep:
            if not is_group(ch):
                continue
            smp = anim["samplers"][ch["sampler"]]
            smp["interpolation"] = "STEP"
            idx = ord(g["nodes"][ch["target"]["node"]]["name"][-1]) - 65
            frames = np.rint(view(smp["input"], 1)[:, 0] * FPS).astype(int)
            vals = np.array([[1.0] * 3 if seq[min(f, FRAME_END)] == idx else [0.0] * 3 for f in frames], np.float32)
            out = view(smp["output"], 3)
            binary[out.ctypes.data - np.frombuffer(binary, np.uint8).ctypes.data:][:vals.nbytes] = vals.tobytes()
    for nd in g["nodes"]:
        if nd.get("name", "").startswith(prefix):
            for i in [g["nodes"].index(nd)] + nd.get("children", []):
                for key in ("translation", "rotation", "scale", "matrix"):
                    g["nodes"][i].pop(key, None)
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    tail = bytes(data[28 + jlen + blen:])
    out = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", blen, 0x004E4942) + bytes(binary) + tail
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, 12 + len(out)) + out)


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
    glb_steps(GLB_PATH, ("Card_Drawing_", "Wind_Drawing_"))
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
