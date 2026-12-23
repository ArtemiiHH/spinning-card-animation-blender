// Renders the hero's live card animation to a transparent looping video (landing/src/assets/drawn-cards.webm).
// Needs playwright and ffmpeg (libvpx-vp9). With the landing page served (npm run build && npx vite preview):
//   node scripts/render_drawn_cards_video.cjs http://localhost:4173/
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');

const FPS = 60, LOOP = 5, REPEATS = 2;       // LOOP = 2 x --beat in styles.css; 2 x 5s = 10s
const ART = 710, PAD = 29;                   // room around the drawing for the ripples and sway
const out = path.join(__dirname, '../landing/src/assets/drawn-cards.webm');
const SAFARI = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15';

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'cards-'));
  const browser = await chromium.launch();
  const worker = async (first, step) => {
    // Hero.jsx gives Safari the live layers, which are what we record
    const page = await browser.newPage({ viewport: { width: 768, height: 664 }, deviceScaleFactor: 1.5, userAgent: SAFARI });
    await page.goto(process.argv[2]);
    await page.waitForSelector('.float-front');
    await page.evaluate(async ([w, pad]) => {
      const art = document.querySelector('.hero-art').outerHTML;
      document.body.innerHTML = `<div style="position:fixed;inset:${pad}px auto auto ${pad}px;width:${w}px">${art}</div>`;
      document.documentElement.style.background = document.body.style.background = 'none';
      document.querySelectorAll('.hero-art img').forEach((i) => { i.style.maxHeight = 'none'; });
      await Promise.all([...document.images].map((i) => i.decode()));
    }, [ART, PAD]);
    for (let i = first; i < FPS * LOOP; i += step) {
      await page.evaluate((t) => document.getAnimations().forEach((a) => { a.pause(); a.currentTime = t; }), i * 1000 / FPS);
      await page.screenshot({ path: path.join(dir, `${String(i).padStart(4, '0')}.png`), omitBackground: true });
    }
  };
  await Promise.all([0, 1, 2, 3].map((k) => worker(k, 4)));
  await browser.close();
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-stream_loop', String(REPEATS - 1), '-framerate', String(FPS), '-i', path.join(dir, '%04d.png'),
    '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-auto-alt-ref', '0', '-crf', '42', '-b:v', '0',
    '-row-mt', '1', '-tile-columns', '2', '-cpu-used', '4', '-threads', '4', out], { stdio: 'inherit' });
  fs.rmSync(dir, { recursive: true });
})();
