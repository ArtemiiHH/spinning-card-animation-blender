import { useEffect, useRef } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(ScrollTrigger);
const CARD_SRC = `${import.meta.env.BASE_URL}card_animation.glb`;

// Homepage hero: the card animation, pinned at the top of the page and scrubbed by scroll.
// It ends full blue, and the next section (<Handoff>) is the same blue.
export default function Hero() {
  const section = useRef(null);
  const copy = useRef(null);

  useEffect(() => {
    let card = null, cancelled = false;
    // three.js is loaded in its own chunk so the page shell paints first
    import('../lib/card-scroll.js').then(({ initCardScroll }) => initCardScroll({
      section: section.current,
      src: CARD_SRC,
      gsap, ScrollTrigger,
      scrollLength: '+=300%',
      endColor: '#3663CE',
      onProgress: (p) => {                       // hero text clears the way for the card
        const t = Math.min(p / 0.12, 1), s = copy.current?.style;
        if (!s) return;
        s.opacity = String(1 - t);
        s.transform = `translateY(${-40 * t}px)`;
        s.visibility = t >= 1 ? 'hidden' : 'visible';
      },
    })).then((c) => {
      if (cancelled) return c.destroy();
      card = c;
      ScrollTrigger.refresh();
    }).catch((e) => console.error('Card animation failed to load', e));
    return () => { cancelled = true; card?.destroy(); };
  }, []);

  // GSAP wraps the pinned section in a spacer, so React owns only the outer div
  return (
    <div>
      <section ref={section} id="hero" className="hero" aria-label="Bluewire">
        <div ref={copy} className="hero-copy">
          <h1 className="boil">Money on<br />the <mark data-sketch="highlight">wire.</mark></h1>
          <p>Bluewire moves payments from card to bank, fast, for businesses of every size.</p>
          <div className="actions">
            <a className="btn btn-sun" href="#start" data-sketch="button">Get started</a>
            <a className="btn" href="#sales" data-sketch="button">Talk to sales</a>
          </div>
          <p className="note scroll-note">scroll ↓ watch it fly</p>
        </div>
      </section>
    </div>
  );
}
