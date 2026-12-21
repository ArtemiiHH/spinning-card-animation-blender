# Bluewire landing page: build brief

A simple, hand-drawn-style landing page for **Bluewire**, a payment processor. The homepage opens on the scroll-driven 3D card animation from this repo. The card flies in, loops, flips and fills the screen with Bluewire blue, which hands over to the rest of the page.

The finished page lives in [`landing/`](../landing/). This brief explains how it is built, so it can be rebuilt or extended.

---

## 1. Tech stack

| Need | Technology | Why |
|---|---|---|
| UI | **React 19** | Sections as components; the hero owns the animation's lifecycle |
| Build and dev server | **Vite 8** + `@vitejs/plugin-react` | Fast dev server, small static build, lazy chunks |
| 3D card animation | **Three.js 0.170.0** (`GLTFLoader`), from npm | Plays `card_animation.glb` exported from Blender; loaded in its own lazy chunk |
| Scroll control | **GSAP 3.13.0 + ScrollTrigger**, from npm | Pins the hero and maps scroll to animation time, forward and back |
| Animation glue | **`card-scroll.js`** (this repo, `web/`) | `initCardScroll()`: canvas, resize, end-colour fill, scroll driver |
| Animation asset | **`card_animation.glb`** (1.5 MB), in `public/` | Built by `scripts/build_card_scene.py` in Blender 5.3 |
| Hand-drawn borders, underlines, circles | **Rough.js 4.6.6**, from npm | Sketchy SVG shapes drawn around real HTML elements |
| Wobbly "boiling" lines | **SVG filter** (`feTurbulence` + `feDisplacementMap`) | Gives headings and strokes the same line boil as the card |
| Fonts | **Google Fonts**: *Bowlby One* (display), *Gochi Hand* (handwritten notes), *Schibsted Grotesk* (body) | Chunky poster type plus a marker hand |
| Icons and doodles | **Inline SVG** in JSX | No icon library; matches the hand-drawn look |
| Hosting | Any static host (Netlify, Vercel, Cloudflare Pages, GitHub Pages) | Deploy `dist/` after `npm run build` |

```bash
npm create vite@latest landing -- --template react
npm i three@0.170.0 gsap@3.13.0 roughjs@4.6.6
```

---

## 2. Design system

**Colours** (taken from the card):

| Token | Hex | Use |
|---|---|---|
| `--paper` | `#F1F0EC` | Page background, hero |
| `--blue` | `#3663CE` | Brand; the colour the animation ends on |
| `--ink` | `#151515` | Text and every outline |
| `--sun` | `#FFD43B` | Marker highlights, primary buttons |
| `--chip` | `#E0CD96` | Small accents (the card's chip) |
| `--sky` | `#A9BEF4` | Light blue on blue sections (the card's stripe) |

**Type:**
- **Display:** *Bowlby One*, uppercase, 56–140px, line-height 0.9.
- **Handwritten notes:** *Gochi Hand*, 20–28px, slightly rotated, often with an arrow.
- **Body:** *Schibsted Grotesk*, 17px.

**Hand-drawn rules:**
- Every box, button and badge gets a Rough.js outline (`roughness` 1.6–2.2, `bowing` 1.5, black ink, 2.5px). No CSS borders on these.
- Highlights are Rough.js hachure fills in `--sun` behind words.
- Big headings use the `#boil` SVG filter. Its seed changes every 100 ms (10 drawings per second, like the card's line boil), and it stops under `prefers-reduced-motion`.
- Small rotations (−3° to 3°) on cards and notes; nothing perfectly aligned.

---

## 3. Page structure

1. **Nav (fixed):** "Bluewire" wordmark with a hand-drawn wire squiggle, links (Product, Pricing, Developers, Company), "Sign in", and a yellow "Get started" button.
2. **Hero = the card animation (homepage start):** a full-screen section pinned by ScrollTrigger for 3 screen heights.
   - Headline over the paper background: **"MONEY ON THE WIRE."** Under it: *"Bluewire moves payments from card to bank, fast, for businesses of every size."* Buttons: Get started / Talk to sales. A handwritten "scroll ↓" note.
   - On scroll, the text fades and drifts up over the first 12%. Meanwhile the card enters from the bottom-left corner, loops, climbs, flips 2.5 times and fills the screen blue.
3. **Blue handoff:** a section in `--blue` starting exactly where the animation ends: **"ONE WIRE FOR EVERY PAYMENT."** Three handwritten stats in sketchy circles (sample figures, labelled as sample).
4. **Logo strip:** "Teams paying and getting paid with Bluewire", with placeholder company names in mixed hand-lettered styles, marked as sample. Never use real companies' logos without permission.
5. **Features:** 4 sketchy cards, each with an inline-SVG doodle. Accept cards and wallets · Payouts in a day · Fraud checks that learn · One API.
6. **Developers:** "GET PAID IN 5 LINES", a hand-boxed code sample for a charge request, with a handwritten "that's it!" arrow.
7. **Security:** a paper section with hand-drawn shield doodles. Copy speaks to approach (encryption, tokenisation, audits); it makes no certification claims until real ones exist.
8. **Pricing teaser:** one sketchy card, "Simple pricing" (sample rate), with a "See pricing" button.
9. **Giant closer:** **"GET PAID."** in huge display type across the full width, and a yellow CTA.
10. **Footer** in `--ink`: 4 link columns and the small print.

---

## 4. Wiring up the animation (homepage start)

`src/components/Hero.jsx`:

```jsx
import { useEffect, useRef } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
gsap.registerPlugin(ScrollTrigger);

export default function Hero() {
  const section = useRef(null), copy = useRef(null);
  useEffect(() => {
    let card = null, cancelled = false;
    import('../lib/card-scroll.js').then(({ initCardScroll }) => initCardScroll({
      section: section.current,                  // pinned from the very top of the page
      src: `${import.meta.env.BASE_URL}card_animation.glb`,
      gsap, ScrollTrigger,
      scrollLength: '+=300%',
      endColor: '#3663CE',                       // = the next section's background
      onProgress: (p) => {                       // hero text gets out of the card's way
        const t = Math.min(p / 0.12, 1);
        copy.current.style.opacity = 1 - t;
        copy.current.style.transform = `translateY(${-40 * t}px)`;
      },
    })).then((c) => (cancelled ? c.destroy() : (card = c)));
    return () => { cancelled = true; card?.destroy(); };
  }, []);
  return (
    <div>{/* GSAP wraps the pinned section in a spacer, so React owns only this div */}
      <section ref={section} className="hero">
        <div ref={copy} className="hero-copy">…headline, text, buttons…</div>
      </section>
    </div>
  );
}
```

Rules:
- `<Hero>` is the **first** section in `<main>`, so the pin starts at scroll 0 and the animation starts on the homepage.
- The `cancelled` flag and `destroy()` make it safe under React StrictMode (effects run twice in dev) and on unmount.
- Drive the hero text from `onProgress` by writing styles through refs, not React state: no re-render per scroll frame.
- `card-scroll.js` sets `pointer-events: none` on its canvas, so the hero buttons stay clickable while the card flies over them.
- The next section's background must equal `endColor`, so there is no seam.
- **Load order:** the hero text renders immediately; three.js and the GLB load in a separate chunk, then the canvas appears.

---

## 5. Build steps

1. Scaffold with Vite's React template. Put `card-scroll.js` in `src/lib/` and `card_animation.glb` in `public/`. The Blender build script copies the GLB there automatically.
2. Components: `BoilFilter` (the `#boil` SVG filter and its 100 ms seed timer, off under reduced motion), `Nav`, `Hero`, `Sections` (handoff, logos, features, developers, security, pricing, closer), `Footer`.
3. `useSketches()` hook: draws Rough.js outlines and highlights on every `[data-sketch]` element after fonts load, and again on resize.
4. `styles.css`: tokens, type, layout (CSS grid, `clamp()` sizes), mobile first, one breakpoint at 860px. Keep the section width cap off the hero (`section:not(.hero) > *`) so the end-colour fill covers the full screen.
5. `npm run dev`, then test: scroll down and back up, phone (390×844), desktop (1440×900), ultrawide (2560×1080). Check that the end of the animation meets the blue section with no seam.
6. `npm run build` and deploy `dist/` to a static host.

## 6. Content rules

- Bluewire is a fictional brand for this project. Customer names, figures and prices on the page are **placeholders**, and the page says so.
- Don't use real company logos, testimonials or security certifications until they are real and approved.
