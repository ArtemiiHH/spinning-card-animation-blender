import { useEffect, useRef, useState } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import cardFront from '../assets/drawn-card-front.webp';
import cardBack from '../assets/drawn-card-back.webp';
import cardsVideo from '../assets/drawn-cards.webm';
import paper1 from '../assets/paper-hero-1.webp';
import paper2 from '../assets/paper-hero-2.webp';
import paper3 from '../assets/paper-hero-3.webp';

gsap.registerPlugin(ScrollTrigger);
const CARD_SRC = `${import.meta.env.BASE_URL}card_animation.glb`;

// Hero text timing, in animation progress (0..1; the whole pinned scroll is 3 screens long)
const FADE_START = 0.12;    // fully visible until here
const FADE_END = 0.26;      // gone by here
const NOTE_GONE = 0.08;     // the scroll note is gone by here, before the card flies through its spot
const TEXT_TRAVEL = 150;    // vh moved per unit of progress; 300 would match the page's scroll speed

// The next section's text, which comes up from below once the card has turned the screen blue
const LIFT = 45;            // vh the text is pulled up over the hero's blue ending
const RISE = 20;            // vh it starts lower than that, so it rises a bit faster than the scroll

// Created only once the hero is pinned: without the pin, the lifted text would cover the hero.
function riseIn(copy) {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  copy.style.marginTop = `-${LIFT}vh`;
  const tl = gsap.timeline({
    // from the card covering the screen (9vh before the pin ends) until the text is well in view
    scrollTrigger: { trigger: copy.closest('section'), start: 'top 109%', end: 'top 55%', scrub: 0.6, invalidateOnRefresh: true },
  });
  tl.fromTo(copy, { y: () => (calm ? 0 : innerHeight * RISE / 100) }, { y: 0, ease: 'none', duration: 1 }, 0)
    .fromTo(copy, { autoAlpha: 0 }, { autoAlpha: 1, ease: 'none', duration: 0.15 }, 0);
  return () => {
    tl.scrollTrigger?.kill();
    tl.kill();
    gsap.set(copy, { clearProps: 'all' });
  };
}

// The hero picture is a transparent looping video (made by scripts/render_drawn_cards_video.cjs).
// Safari and every iOS browser show WebM transparency as black, so they get the same animation as live
// layers; so do visitors who prefer reduced motion, for whom the layers stand still.
const VIDEO_OK = !(/applewebkit/i.test(navigator.userAgent) && !/chrome\/|android/i.test(navigator.userAgent))
  && !matchMedia('(prefers-reduced-motion: reduce)').matches;

// One card layer and its motion lines, given as [x, y, angle] in the drawing's 710x605 space.
// Each spot has two identical arcs half a cycle apart, so one grows while the other fades out.
function FloatingCard({ className, src, ripples }) {
  return (
    <div className={className}>
      <img src={src} width="1420" height="1210" alt="" />
      <svg viewBox="0 0 710 605" aria-hidden="true">
        {ripples.map(([x, y, angle]) => (
          <g key={x} transform={`translate(${x} ${y}) rotate(${angle})`}>
            <path className="ripple" d="M-23 5Q-1-9 23 5" />
            <path className="ripple" d="M-23 5Q-1-9 23 5" />
          </g>
        ))}
      </svg>
    </div>
  );
}

// Homepage hero: the card animation, pinned at the top of the page and scrubbed by scroll.
// It ends full blue, and the next section (<Handoff>) continues the same blue paper.
export default function Hero({ nextCopy }) {
  const section = useRef(null);
  const copy = useRef(null);
  const note = useRef(null);
  const [video, setVideo] = useState(VIDEO_OK);

  useEffect(() => {
    let card = null, stopRise = null, cancelled = false;
    // three.js is loaded in its own chunk so the page shell paints first
    import('../lib/card-scroll.js').then(({ initCardScroll }) => initCardScroll({
      section: section.current,
      src: CARD_SRC,
      gsap, ScrollTrigger,
      scrollLength: '+=300%',
      endClass: 'blue-paper blue-paper-end',
      onProgress: (p) => {                       // hero text and picture ride up with the scroll, then fade
        if (note.current) note.current.style.opacity = String(1 - Math.min(p / NOTE_GONE, 1));
        const s = copy.current?.style;
        if (!s) return;
        const t = Math.min(Math.max((p - FADE_START) / (FADE_END - FADE_START), 0), 1);
        s.opacity = String(1 - t * t * (3 - 2 * t));
        s.transform = `translateY(${-Math.min(p, FADE_END) * TEXT_TRAVEL}vh)`;
        s.visibility = t >= 1 ? 'hidden' : 'visible';
      },
    })).then((c) => {
      if (cancelled) return c.destroy();
      card = c;
      if (nextCopy.current) stopRise = riseIn(nextCopy.current);
      ScrollTrigger.refresh();
    }).catch((e) => console.error('Card animation failed to load', e));
    return () => { cancelled = true; stopRise?.(); card?.destroy(); };
  }, [nextCopy]);

  // GSAP wraps the pinned section in a spacer, so React owns only the outer div
  return (
    <div>
      <section ref={section} id="hero" className="hero" aria-label="Bluewire">
        {/* three crumpled-paper photos, flipped through fast like stop-motion (styles.css) */}
        <div className="hero-paper" aria-hidden="true">
          {[paper1, paper2, paper3].map((src) => <div key={src} style={{ backgroundImage: `url(${src})` }} />)}
        </div>
        <div ref={copy} className="hero-copy">
          <div className="hero-text">
            <h1 className="boil">Money on<br />the <mark data-sketch="highlight">wire.</mark></h1>
            <p>Bluewire moves payments from card to bank, fast, for businesses of every size.</p>
            <div className="actions">
              <a className="btn btn-sun" href="#start" data-sketch="button">Try free demo</a>
              <a className="btn" href="#developers" data-sketch="button">Read docs</a>
            </div>
          </div>
          {/* two stacked layers of one drawing, made by scripts/split_drawn_cards.py; they float in styles.css */}
          <div className="hero-art" role="img" aria-label="Two hand-drawn payment cards, one gold and one holographic">
            {video ? (
              <video src={cardsVideo} width="1152" height="996" autoPlay loop muted playsInline onError={() => setVideo(false)} />
            ) : (
              <>
                <FloatingCard className="float-back" src={cardBack} ripples={[[32.8, 332.9, -86], [190.4, 565.8, 181]]} />
                <FloatingCard className="float-front" src={cardFront} ripples={[[506.1, 33, 5], [665.6, 251.8, 84]]} />
              </>
            )}
          </div>
        </div>
        <p ref={note} className="note scroll-note">scroll ↓ watch it fly</p>
      </section>
    </div>
  );
}
