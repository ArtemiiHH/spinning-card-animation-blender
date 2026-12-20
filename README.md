# Hand-drawn payment card animation

A blue, hand-drawn card flies in from the left, rises toward the camera, flips 180°, then straightens and fills the whole viewport. 30 fps, 5 s (frames 0–150), 16:9, fixed camera.

![Key frames 0, 20, 40, 60, 75, 90, 105, 125, 150](renders/contact_sheet.png)

Preview video: [`renders/card_animation_preview.mp4`](renders/card_animation_preview.mp4) (960×540, Cycles, over the storyboard background).

| File | What it is |
|---|---|
| `blender/card_animation.blend` | Editable scene (Blender 5.3): model, materials, lights, camera, animation |
| `export/card_animation.glb` | Animated GLB for Three.js (textures embedded, camera included) |
| `scripts/build_card_scene.py` | Rebuilds the scene from scratch, saves the .blend, exports the GLB |
| `scripts/verify_scene.py` | Checks keyframes, framing and the GLB; `--render` writes the stills in `renders/keyframes/` |

## Scene structure

- `Card_Root`: empty, the **only animated object** (action `CardFlight`)
  - `Card_Body`: rounded slab with wobbly organic edges, blue paper texture, dark blue edge
  - `Card_Outline_Front` / `Card_Outline_Back`: black ink strokes of varying width
  - `Card_Chip` + `Card_Chip_Outline`
  - `Card_Stripe`
- `Camera` (static, 50 mm), `Key_Sun`, `Fill_Sun`

Materials are flat: Principled BSDF with matching emission, so they export as glTF base color plus emissive and read as cel-shaded under any lighting. The hand-drawn outlines are real geometry, so they survive the GLB export.

## Timing

| Frame | Time | Pose |
|---|---|---|
| 0 | 0.0 s | Off-screen left, far away, tilted |
| 30 | 1.0 s | Entering, cut by the left edge |
| 60 | 2.0 s | Rising toward the centre |
| 105 | 3.5 s | 180° flip done (Blender local Z = glTF/Three.js local Y) |
| 150 | 5.0 s | Square to the camera; the blue back covers the whole viewport (from about frame 135 on) |

Auto-clamped Bézier easing. The GLB animation is sampled every frame, so scrubbing works the same forward and in reverse.

## Three.js + GSAP ScrollTrigger

```js
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
gsap.registerPlugin(ScrollTrigger);

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.setSize(innerWidth, innerHeight);
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.add(new THREE.AmbientLight(0xffffff, 1.5));

new GLTFLoader().load('card_animation.glb', (gltf) => {
  scene.add(gltf.scene);
  const camera = gltf.cameras[0];            // the exact Blender framing
  camera.aspect = innerWidth / innerHeight;  // keep 16:9 or wider so the end frame stays covered
  camera.updateProjectionMatrix();

  const mixer = new THREE.AnimationMixer(gltf.scene);
  const clip = gltf.animations[0];           // "CardFlight", 5 s
  const action = mixer.clipAction(clip);
  action.play();
  action.paused = true;

  const state = { t: 0 };
  gsap.to(state, {
    t: clip.duration - 1e-4,               // stay on the full-blue last frame
    ease: 'none',                            // the easing is already baked into the clip
    scrollTrigger: { trigger: '#card-section', start: 'top top', end: '+=2000', scrub: true, pin: true },
    onUpdate: () => { mixer.setTime(state.t); renderer.render(scene, camera); },
  });
  renderer.render(scene, camera);
});
```

The end frame is covered at 16:9 and wider. For taller (portrait) viewports, raise the camera's FOV or move the last keyframe closer to the camera.

## Rebuild

```bash
blender -b -P scripts/build_card_scene.py
```

Or, without the Blender app, use the `bpy` module (`pip install bpy`, Python 3.13):

```bash
python scripts/build_card_scene.py && python scripts/verify_scene.py --render
```

For the optional transparent PNG sequence, open the .blend (Cycles, film transparent, 1920×1080) and render the animation to `renders/sequence/`.
