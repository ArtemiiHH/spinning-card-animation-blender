// Scroll-driven playback of the hand-drawn card animation (card_animation.glb).
//
//   import { initCardScroll } from './card-scroll.js';
//   const card = await initCardScroll({ section: document.querySelector('#card'), gsap, ScrollTrigger });
//
// The section is pinned while the user scrolls through `scrollLength`; the animation follows
// the scroll forward and backward and ends on a full-screen blue that matches `endColor`.
// Without GSAP, pass `ScrollTrigger: null` and make the section tall (e.g. 400vh) with a
// `position: sticky` child as `stage` — progress is then read from native scrolling.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const DESIGN_ASPECT = 16 / 9;       // the animation is composed for 16:9
const EPS = 1e-4;                   // lands exactly on the stepped drawing swaps

export async function initCardScroll({
  section,                          // element to pin (GSAP) or the tall scroll wrapper (native)
  stage = section,                  // element the canvas fills (the sticky child in native mode)
  src,                              // GLB URL or ArrayBuffer (required)
  gsap = null,
  ScrollTrigger = null,
  scrollLength = '+=300%',          // GSAP: how long the pinned scroll lasts
  scrub = 0.6,                      // GSAP: seconds of smoothing (true = none)
  endColor = '#3663CE',             // blue the animation ends on; used to fill any screen shape
  endClass = '',                    // CSS class that styles the end layer instead of `endColor` (e.g. a texture)
  minWidthShare = 0.6,              // on portrait screens show at least this share of the width
  maxPixelRatio = 2,
  onProgress = null,                // (progress 0..1) => void
} = {}) {
  if (!section) throw new Error('initCardScroll: `section` is required');

  // --- DOM: canvas + end-colour layer
  if (getComputedStyle(stage).position === 'static') stage.style.position = 'relative';
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.setClearColor(0x000000, 0);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxPixelRatio));
  Object.assign(renderer.domElement.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', maxWidth: 'none', margin: '0', display: 'block', pointerEvents: 'none' });
  renderer.domElement.setAttribute('aria-hidden', 'true');
  const fill = document.createElement('div');
  Object.assign(fill.style, { position: 'absolute', inset: '0', opacity: '0', maxWidth: 'none', margin: '0', pointerEvents: 'none' });
  if (endClass) fill.className = endClass;
  else fill.style.background = endColor;
  stage.append(renderer.domElement, fill);

  // --- scene
  const scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 1.1));
  const sun = new THREE.DirectionalLight(0xffffff, 0.9);
  sun.position.set(-2, 6, 4);
  scene.add(sun);

  const loader = new GLTFLoader();
  const gltf = src instanceof ArrayBuffer ? await loader.parseAsync(src, '') : await loader.loadAsync(src);
  scene.add(gltf.scene);
  const camera = gltf.cameras[0];
  const clip = gltf.animations[0];
  const mixer = new THREE.AnimationMixer(gltf.scene);
  mixer.clipAction(clip).play();
  const tanH0 = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * DESIGN_ASPECT;  // design horizontal FOV

  let progress = 0;
  const render = () => {
    mixer.setTime(Math.min(progress * clip.duration + EPS, clip.duration - EPS));
    // matching blue fades in over the last moments: covers screens narrower than 16:9
    const t = Math.min(Math.max((progress - 0.92) / 0.06, 0), 1);
    fill.style.opacity = String(t * t * (3 - 2 * t));
    renderer.render(scene, camera);
  };

  // Keep the design's horizontal view (nothing peeks in on wide screens); on portrait screens
  // crop the sides a little so the card stays a usable size.
  const resize = () => {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h) return;
    const aspect = w / h;
    const tanH = tanH0 * Math.min(Math.max(aspect / DESIGN_ASPECT, minWidthShare), 1);
    camera.aspect = aspect;
    camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(tanH / aspect));
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    render();
  };
  const ro = new ResizeObserver(resize);
  ro.observe(stage);

  const setProgress = (p) => {
    progress = Math.min(Math.max(p, 0), 1);
    render();
    onProgress?.(progress);
  };

  // --- scroll driver
  let cleanup;
  if (ScrollTrigger && gsap) {
    gsap.registerPlugin(ScrollTrigger);
    const state = { p: 0 };
    const tween = gsap.to(state, {
      p: 1, ease: 'none',                      // the easing is baked into the animation
      scrollTrigger: { trigger: section, start: 'top top', end: scrollLength, pin: true, scrub },
      onUpdate: () => setProgress(state.p),
    });
    cleanup = () => { tween.scrollTrigger?.kill(); tween.kill(); };
  } else {
    const onScroll = () => {
      const r = section.getBoundingClientRect();
      const range = r.height - window.innerHeight;
      setProgress(range > 0 ? -r.top / range : 0);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
    cleanup = () => window.removeEventListener('scroll', onScroll);
  }
  resize();

  return {
    setProgress,                              // drive it yourself (0..1)
    get progress() { return progress; },
    duration: clip.duration,
    destroy() {
      cleanup();
      ro.disconnect();
      renderer.dispose();
      renderer.domElement.remove();
      fill.remove();
    },
  };
}
