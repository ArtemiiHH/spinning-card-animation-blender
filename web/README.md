# Card animation for a website: scroll-driven

Drop-in package: scrolling plays the 10 s card animation forward, and scrolling back plays it in reverse. It ends on a full-screen blue for a seamless handoff to the next section.

| File | What it is |
|---|---|
| `card_animation.glb` | The animation (Three.js loads it). About 1.5 MB, textures embedded |
| `card-scroll.js` | ES module: `initCardScroll()` pins a section and maps scroll to the animation |
| `index.html` | Working demo: hero → card section → blue section |

Try the demo locally (it must be served over HTTP, not opened as a file):

```bash
cd web && python3 -m http.server 8000
```

Then open http://localhost:8000.

## Add it to your site

1. Copy `card-scroll.js` and `card_animation.glb` next to your page (or anywhere, and pass `src`).
2. Give the animation a full-height section, then make the next section blue:

```html
<section id="card" style="height:100vh;background:#F1F0EC;overflow:hidden"></section>
<section style="background:#3663CE">…</section>
```

3. Load Three.js and GSAP (an import map from a CDN, or your bundler), then initialise:

```html
<script type="importmap">
{"imports":{
  "three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js",
  "three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/",
  "gsap":"https://cdn.jsdelivr.net/npm/gsap@3.13.0/index.js",
  "gsap/ScrollTrigger":"https://cdn.jsdelivr.net/npm/gsap@3.13.0/ScrollTrigger.js"
}}
</script>
<script type="module">
  import { gsap } from 'gsap';
  import { ScrollTrigger } from 'gsap/ScrollTrigger';
  import { initCardScroll } from './card-scroll.js';

  await initCardScroll({
    section: document.getElementById('card'),
    src: 'card_animation.glb',
    gsap, ScrollTrigger,
    scrollLength: '+=300%',   // how long the pinned scroll lasts (3 screen heights)
  });
</script>
```

With a bundler (Vite, Next.js and so on): `npm i three gsap`, then use the same imports. Put the GLB in your public folder and pass its URL as `src`.

## Options

| Option | Default | What it does |
|---|---|---|
| `section` | (required) | The element to pin while the animation plays |
| `src` | `card_animation.glb` next to the module | GLB URL, or an `ArrayBuffer` |
| `gsap`, `ScrollTrigger` | `null` | Pass both to use GSAP pinning and smoothing |
| `scrollLength` | `'+=300%'` | Scroll distance of the pinned part (GSAP `end`) |
| `scrub` | `0.6` | Seconds of scroll smoothing; `true` for none |
| `endColor` | `#3663CE` | Blue the animation ends on; fills any screen shape at the end |
| `minWidthShare` | `0.6` | On portrait screens, the least share of the 16:9 width that stays visible (lower = bigger card on phones) |
| `onProgress` | `null` | `(p) => {}`, called with progress 0–1 |

It returns `{ setProgress(p), progress, duration, destroy() }`. Use `setProgress` to drive the animation from your own scroll code.

**Without GSAP:** make the section tall with a sticky child, and pass the child as `stage`:

```html
<section id="card" style="height:400vh">
  <div id="stage" style="position:sticky;top:0;height:100vh;background:#F1F0EC;overflow:hidden"></div>
</section>
<script type="module">
  import { initCardScroll } from './card-scroll.js';
  initCardScroll({ section: document.getElementById('card'), stage: document.getElementById('stage') });
</script>
```

## How it behaves

- **Scrubbing:** the animation's easing is baked into the GLB, so scroll maps linearly to time. Scrolling back plays it in reverse. The 4 hand-drawn versions swap on exact frames (glTF `STEP`), so there are no in-between sizes.
- **Screen shapes:** the 16:9 composition keeps its full width on wide and ultrawide screens, so nothing peeks in at the edges. On portrait screens it crops the sides a little (`minWidthShare`). In the last 8% the `endColor` fades in behind the card, so the end is fully blue on any screen.
- **Performance:** it only renders when the scroll position changes, and pixel ratio is capped at 2.
- **Rebuild:** `scripts/build_card_scene.py` re-exports the GLB and copies it here.
