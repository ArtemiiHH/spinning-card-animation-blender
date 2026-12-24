import { useEffect, useRef } from 'react';

// The footer's mini-game (src/lib/cardGame.js). The physics and confetti libraries load only when the footer
// comes near, and the game runs only while it is on screen.
export default function FooterGame() {
  const canvas = useRef(null), handle = useRef(null), party = useRef(null);
  useEffect(() => {
    let game, alive = true, visible = false;
    const start = async () => {
      const [{ default: Matter }, { createGame }, { default: confetti }] = await Promise.all([
        import('matter-js'), import('../lib/cardGame.js'), import('canvas-confetti'),
        document.fonts.load('100px "Bowlby One"'), document.fonts.load('30px "Gochi Hand"'),
      ]);
      if (!alive) return;
      // confetti on its own canvas over the game, fired from both bottom corners when the last letter breaks
      const shoot = confetti.create(party.current, { resize: true, disableForReducedMotion: true });
      const colors = ['#3663CE', '#FFD43B', '#A9BEF4', '#F1F0EC', '#E0CD96'];
      const onClear = () => {
        for (const [x, angle] of [[0, 60], [1, 120]]) {
          shoot({ particleCount: 90, angle, spread: 60, startVelocity: 55, origin: { x, y: 1 }, colors, ticks: 260, scalar: 1.1 });
        }
        setTimeout(() => shoot({ particleCount: 70, spread: 100, startVelocity: 35, origin: { x: 0.65, y: 0.45 }, colors, ticks: 220 }), 250);
      };
      game = createGame({ canvas: canvas.current, handle: handle.current, Matter, onClear });
      if (visible) game.play();
    };
    // load when the footer is getting close; run (and so drop the first logo in) once it is well on screen
    const near = new IntersectionObserver(([e]) => { if (e.isIntersecting && !game) { near.disconnect(); start(); } }, { rootMargin: '400px 0px' });
    const seen = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      if (game) visible ? game.play() : game.pause();
    }, { threshold: 0.5 });
    near.observe(canvas.current);
    seen.observe(canvas.current);
    return () => { alive = false; near.disconnect(); seen.disconnect(); game?.destroy(); };
  }, []);
  return (
    <div className="footer-game">
      <canvas ref={canvas} role="img" aria-label="Mini game: pull the card back and fling it at the Bluewire letters" />
      <canvas ref={party} className="game-confetti" aria-hidden="true" />
      <div ref={handle} className="game-handle" aria-hidden="true" />
    </div>
  );
}
