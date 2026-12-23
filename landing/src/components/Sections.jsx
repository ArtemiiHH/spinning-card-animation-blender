// Everything below the hero. Names, figures and prices are placeholders, labelled as such.

import { useEffect, useRef } from 'react';
import holoCard from '../assets/holo-card.webp';

export function Handoff({ copyRef }) {
  const title = useRef(null);
  const peek = useRef(null);

  // The heading slides up once it is in view, then the card once its slot is well in view, never
  // sooner than CARD_AFTER ms after the heading. Both slide back down once they are below the screen
  // again. Positions are read on every scroll frame, so even a jump straight past the section works.
  useEffect(() => {
    const CARD_AFTER = 450;
    const t = title.current, c = peek.current;
    let titleAt = 0, wait = 0, frame = 0;
    const check = () => {
      frame = 0;
      const vh = innerHeight, tTop = t.getBoundingClientRect().top, cTop = c.getBoundingClientRect().top;
      if (tTop > vh) {                                   // below the screen: reset both
        t.classList.remove('in'); c.classList.remove('in'); clearTimeout(wait); wait = 0;
        return;
      }
      if (tTop < vh * 0.88 && !t.classList.contains('in')) { t.classList.add('in'); titleAt = performance.now(); }
      if (cTop > vh) { c.classList.remove('in'); clearTimeout(wait); wait = 0; }
      else if (cTop < vh * 0.78 && t.classList.contains('in') && !c.classList.contains('in') && !wait) {
        wait = setTimeout(() => { wait = 0; c.classList.add('in'); }, Math.max(0, titleAt + CARD_AFTER - performance.now()));
      }
    };
    const onScroll = () => { frame ||= requestAnimationFrame(check); };
    addEventListener('scroll', onScroll, { passive: true });
    addEventListener('resize', onScroll);
    check();
    return () => {
      removeEventListener('scroll', onScroll); removeEventListener('resize', onScroll);
      cancelAnimationFrame(frame); clearTimeout(wait);
    };
  }, []);

  return (
    <section className="handoff blue-paper">
      <div className="handoff-column">
        <div ref={copyRef}>
          <div ref={title} className="slide-mask">
            <h2 className="boil">One wire for<br />every payment.</h2>
          </div>
          <p className="lead">Cards, wallets, bank transfers and payouts in one account, with one API and one dashboard.</p>
        </div>
        <div ref={peek} className="card-peek">
          <img src={holoCard} width="1081" height="624" alt="Hand-drawn holographic payment card" />
        </div>
      </div>
    </section>
  );
}

const LOGOS = [
  ['Mapleworks', { fontFamily: 'Bowlby One' }],
  ['Tinyloaf', { fontFamily: 'Gochi Hand', fontSize: '1.5em' }],
  ['brightfold', { fontWeight: 800, letterSpacing: '-.04em' }],
  ['QUILLBOX', { fontFamily: 'Bowlby One' }],
  ['Ottertail', { fontFamily: 'Gochi Hand', fontSize: '1.5em' }],
  ['Paperkite', { fontWeight: 800 }],
];

export function Logos() {
  return (
    <section className="logos" aria-label="Customers">
      <h2 className="boil small">Teams getting paid<br />with <span className="brand">Bluewire</span></h2>
      {/* a tilted band with drawn lines along it; inside, two identical halves: the strip slides
          left by one half, then starts over unseen */}
      <div className="banner" data-sketch="lines">
        <div className="banner-track">
          <div className="banner-strip">
            {[0, 1].map((half) => (
              <ul key={half} aria-hidden={half === 1}>
                {[...LOGOS, ...LOGOS].map(([n, style], i) => (
                  <li key={i} style={style} aria-hidden={i >= LOGOS.length} className={i >= LOGOS.length ? 'repeat' : undefined}>{n}</li>
                ))}
              </ul>
            ))}
          </div>
        </div>
      </div>
      <p className="note">sample names, swap in real customers</p>
    </section>
  );
}

const icon = { stroke: '#151515', strokeWidth: 3, strokeLinejoin: 'round', strokeLinecap: 'round' };
const FEATURES = [
  { r: '-1.5deg', title: 'Accept cards and wallets', text: 'Every major card and wallet, online and in person, with one checkout that converts.',
    art: <><rect x="4" y="6" width="70" height="44" rx="7" fill="#3663CE" {...icon} /><rect x="13" y="16" width="14" height="11" rx="2" fill="#E0CD96" {...icon} strokeWidth="2.5" /><path d="M14 38c14-2 30-1 46-2" stroke="#A9BEF4" strokeWidth="4" strokeLinecap="round" fill="none" /></> },
  { r: '1.2deg', title: 'Payouts in a day', text: 'Your money lands in your bank the next business day, or instantly when you need it.',
    art: <path d="M44 4 20 32h16l-6 20 26-30H40l6-18Z" fill="#FFD43B" {...icon} /> },
  { r: '-.8deg', title: 'Fraud checks that learn', text: "Every payment is scored in milliseconds, so good customers sail through and bad ones don't.",
    art: <><path d="M40 4 64 13c0 18-8 32-24 39C24 45 16 31 16 13Z" fill="#A9BEF4" {...icon} /><path d="m30 28 7 7 13-14" fill="none" {...icon} strokeWidth="3.5" /></> },
  { r: '1.8deg', title: 'One clean API', text: 'Charges, refunds, payouts and webhooks with clear docs and libraries for every stack.',
    art: <path d="M26 12 10 28l16 16M54 12l16 16-16 16M46 8 34 48" fill="none" {...icon} strokeWidth="3.5" /> },
];

export function Features() {
  return (
    <section id="product" className="features">
      <h2 className="boil">Everything money<br />needs to <mark data-sketch="highlight">move.</mark></h2>
      <div className="grid">
        {FEATURES.map((f) => (
          <article key={f.title} data-sketch="box" style={{ '--r': f.r }}>
            <svg viewBox="0 0 80 56" aria-hidden="true">{f.art}</svg>
            <h3>{f.title}</h3>
            <p>{f.text}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export function Developers() {
  return (
    <section id="developers" className="dev">
      <div>
        <h2 className="boil">Get paid in<br /><mark data-sketch="highlight">5 lines.</mark></h2>
        <p className="lead">Install the library, add your key, make a charge. Test mode works from the first minute.</p>
        <a className="btn btn-sun" href="#docs" data-sketch="button">Read the docs</a>
      </div>
      <div className="code-wrap">
        <pre data-sketch="box" data-fill="#151515"><code>
<span className="c">// npm i bluewire</span>{'\n'}
<span className="k">const</span> bw = <span className="k">new</span> Bluewire(process.env.BLUEWIRE_KEY);{'\n\n'}
<span className="k">await</span> bw.charges.create({'{'}{'\n'}
{'  '}amount: <span className="n">4200</span>, currency: <span className="s">'usd'</span>,{'\n'}
{'  '}source: <span className="s">'tok_visa'</span>, description: <span className="s">'Order #1042'</span>,{'\n'}
{'}'});</code></pre>
        <p className="note arrow-note">that's it! ↖</p>
      </div>
    </section>
  );
}

export function Security() {
  return (
    <section className="security">
      <svg className="shield" viewBox="0 0 120 140" aria-hidden="true">
        <path d="M60 6 110 24c0 46-18 82-50 108C28 106 10 70 10 24Z" fill="#3663CE" stroke="#151515" strokeWidth="5" strokeLinejoin="round" />
        <path d="M60 40v34M60 92v2" stroke="#fff" strokeWidth="10" strokeLinecap="round" />
      </svg>
      <div>
        <h2 className="boil">Built to be<br />boringly safe.</h2>
        <p className="lead">Card data is encrypted end to end and swapped for tokens before it touches your servers. Access is locked down, every change is logged, and outside auditors check our work.</p>
        <ul className="pills">
          {['Encryption', 'Tokenisation', 'Audit logs', '2-factor everywhere'].map((p) => <li key={p} data-sketch="button">{p}</li>)}
        </ul>
      </div>
    </section>
  );
}

export function Pricing() {
  return (
    <section id="pricing" className="pricing">
      <article data-sketch="box" style={{ '--r': '-1deg' }}>
        <p className="note">no setup fees, no monthly fees</p>
        <h2 className="boil">Simple<br />pricing.</h2>
        <p className="price"><b>2.6%</b> + 25¢ <span>per card payment</span></p>
        <p className="note sample">sample rate for this mock-up</p>
        <a className="btn btn-sun" href="#pricing-page" data-sketch="button">See pricing</a>
      </article>
    </section>
  );
}

export function Closer() {
  return (
    <section id="start" className="closer">
      <p className="giant boil">Get paid.</p>
      <a className="btn btn-sun big" href="#signup" data-sketch="button">Start with Bluewire</a>
    </section>
  );
}
