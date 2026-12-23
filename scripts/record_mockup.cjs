// Records the landing page as a promo video: the site inside a drawn browser window on the blue
// paper background, scrolling through every section, with a camera zoom onto the flying card.
// Output: renders/bluewire_mockup.mp4 (1920x1080, 60 fps)
//
// It renders frame by frame on a fake clock (Playwright's page.clock for timers and JS animation,
// CSS animations stepped by hand), so the video is smooth however slow the computer is.
// Everything is drawn at 2x (3840x2160) so the zoomed-in shot stays sharp.
//
// Needs: playwright (with a Chromium), sharp, and ffmpeg (on PATH, or set FFMPEG, or the ffmpeg-static package).
// With the landing page built and served:
//   cd landing && npm run build && npx vite preview --port 4321
//   node scripts/record_mockup.cjs http://localhost:4321/
// Optional: CHROMIUM=/path/to/chrome to use a specific browser build.
//           KEEP=1 keeps the captured site frames (it prints the folder); FRAMES=<that folder> reuses them,
//           so changes to the zoom or the window only redo the quick last steps.

const { chromium } = require('playwright');
const sharp = require('sharp');
const { spawn } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');

const URL_TO_RECORD = process.argv[2] || 'http://localhost:4321/';
const ADDRESS = 'bluewire.com';                // text shown in the address bar
const OUT = path.join(__dirname, '../renders/bluewire_mockup.mp4');
const FPS = 60;

// Layout of the 1920x1080 video. The site is rendered at 1440x810 CSS px, scaled to fill the screen.
const W = 1920, H = 1080, S = 2;                      // S: internal render scale
const SITE = { w: 1440, h: 810 };
const SCREEN = { x: 192, y: 129, w: 1536, h: 864 };   // where the site sits in the video
const BORDER = 3, BAR = 52, RADIUS = 16;              // window outline, title bar height, corner radius

// Scroll path: [seconds, scrollY or a section selector, optional offset in px].
// A selector scrolls that section to the top; 'center:sel' centres it; 'bottom:sel' puts its bottom at the screen's bottom.
// Between two points the scroll eases in and out.
const PATH = [
  [0, 0],
  [2.5, 0],                                  // hold on the hero: cards floating, paper flickering
  [4.0, 230],                                // the flying card comes in from the left...
  [7.6, 330],                                // ...and drifts slowly while the camera is zoomed in on it
  [13, 'bottom:.handoff'],                   // the rest of the flight; the page turns blue
  [15, 'bottom:.handoff'],                   // heading and big card slide up
  [17, 'center:.logos'],
  [19, 'center:.logos'],                     // the banner running
  [20.8, '#product', -20],
  [22.3, '#product', -20],
  [24.1, '#developers', -10],
  [25.6, '#developers', -10],
  [30.6, 'bottom:#start'],                   // a steady glide through security and pricing to the closer
  [33.5, 'bottom:#start'],
];

// Camera zoom onto the flying card: in over IN s from START, held HOLD s, out over OUT s.
// The camera follows the card, found by its blue in the lower part of the site (TRACK_AREA, fractions of the screen).
const ZOOM = { start: 3.4, in: 1, hold: 2, out: 1, scale: 2.4 };
const TRACK_AREA = { top: 0.62, bottom: 1 };
const isCardBlue = (r, g, b) => b > 140 && r < 110 && g < 150 && b - r > 70;

const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function findFfmpeg() {
  if (process.env.FFMPEG) return process.env.FFMPEG;
  try { return require('ffmpeg-static'); } catch { return 'ffmpeg'; }
}

// The browser window, with a transparent hole where the site goes (rounded at the bottom corners).
// Laid out in 1920x1080 CSS px and screenshotted at 2x.
function frameHtml(bgDataUri) {
  const { x, y, w, h } = SCREEN, r = RADIUS - BORDER;
  const hole = `M0 0H${W}V${H}H0Z M${x} ${y}H${x + w}V${y + h - r}a${r} ${r} 0 0 1 -${r} ${r}H${x + r}a${r} ${r} 0 0 1 -${r} -${r}Z`;
  const win = { x: x - BORDER, y: y - BAR - BORDER, w: w + 2 * BORDER, h: h + BAR + 2 * BORDER };
  return `<!doctype html><html><head>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@500;600&display=block">
<style>
  html,body{margin:0;width:${W}px;height:${H}px;background:transparent;overflow:hidden}
  .bg{position:fixed;inset:0;background:#3663CE url(${bgDataUri}) 0 0/1400px;clip-path:path(evenodd,'${hole}')}
  .shadow{position:fixed;inset:0;clip-path:path(evenodd,'${hole}')}   /* full-page box, so the hole is in page coordinates */
  .shadow div{position:absolute;left:${win.x + 14}px;top:${win.y + 14}px;width:${win.w}px;height:${win.h}px;border-radius:${RADIUS}px;background:#151515}
  .win{position:fixed;left:${win.x}px;top:${win.y}px;width:${win.w}px;height:${win.h}px;box-sizing:border-box;border:${BORDER}px solid #151515;border-radius:${RADIUS}px}
  .bar{height:${BAR}px;box-sizing:border-box;background:#F1F0EC;border-bottom:${BORDER}px solid #151515;border-radius:${r}px ${r}px 0 0;
       display:flex;align-items:center;padding:0 20px;gap:10px;font:500 17px "Schibsted Grotesk",system-ui,sans-serif;color:#151515}
  .dot{width:13px;height:13px;border-radius:50%;border:2.5px solid #151515}
  .url{position:absolute;left:50%;top:${(BAR - BORDER) / 2}px;translate:-50% -50%;width:520px;height:32px;box-sizing:border-box;border:2.5px solid #151515;border-radius:9px;
       background:#fff;display:flex;align-items:center;justify-content:center;gap:8px}
  .url svg{width:13px;height:15px}
</style></head><body>
  <div class="bg"></div><div class="shadow"><div></div></div>
  <div class="win"><div class="bar">
    <span class="dot" style="background:#FF6B5E"></span><span class="dot" style="background:#FFD43B"></span><span class="dot" style="background:#4CC46A"></span>
    <div class="url"><svg viewBox="0 0 13 15"><rect x="1.2" y="6.2" width="10.6" height="7.6" rx="1.6" fill="none" stroke="#151515" stroke-width="2"/><path d="M3.6 6.2V4.4a2.9 2.9 0 0 1 5.8 0v1.8" fill="none" stroke="#151515" stroke-width="2"/></svg>${ADDRESS}</div>
  </div></div>
</body></html>`;
}

// Steps every CSS animation and transition to the fake clock (they otherwise run on real time)
function syncCssAnimations(vt) {
  for (const a of document.getAnimations()) {
    if (!a.__v) { a.__v = { t0: vt, c0: a.currentTime || 0 }; a.pause(); }
    const t = a.__v.c0 + (vt - a.__v.t0) * a.playbackRate;
    const end = a.effect?.getComputedTiming().endTime;
    if (Number.isFinite(end) && t >= end) a.finish();   // lets finished transitions end and be removed
    else a.currentTime = t;
  }
}

// Zoom amount at time t (1 = none)
function zoomAt(t) {
  const { start, in: tin, hold, out, scale } = ZOOM;
  let k = 0;
  if (t >= start && t < start + tin) k = easeInOut((t - start) / tin);
  else if (t >= start + tin && t < start + tin + hold) k = 1;
  else if (t >= start + tin + hold && t < start + tin + hold + out) k = 1 - easeInOut((t - start - tin - hold) / out);
  return { z: 1 + (scale - 1) * k, k };
}

// Finds the card in one frame: centre of its blue pixels, as a fraction of the screen, or null
async function findCard(file) {
  const { data, info } = await sharp(file).resize(384).raw().toBuffer({ resolveWithObject: true });
  let sx = 0, sy = 0, n = 0;
  for (let y = Math.floor(info.height * TRACK_AREA.top); y < info.height * TRACK_AREA.bottom; y++) {
    for (let x = 0; x < info.width; x++) {
      const i = (y * info.width + x) * 3;
      if (isCardBlue(data[i], data[i + 1], data[i + 2])) { sx += x; sy += y; n++; }
    }
  }
  return n > 20 ? [sx / n / info.width, sy / n / info.height] : null;
}

(async () => {
  const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});

  // 1. the window and background, rendered once
  const bg = fs.readFileSync(path.join(__dirname, '../landing/src/assets/paper-blue.webp')).toString('base64');
  const framePage = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: S });
  await framePage.setContent(frameHtml(`data:image/webp;base64,${bg}`), { waitUntil: 'networkidle' });
  await framePage.evaluate(() => document.fonts.ready);
  const frameBuf = await framePage.screenshot({ omitBackground: true });
  await framePage.close();

  // 2. the site, frame by frame. Safari's user agent makes the hero use its CSS-animated card layers,
  //    which follow the fake clock, instead of the looping video, which would not.
  let total;
  const work = process.env.FRAMES || fs.mkdtempSync(path.join(os.tmpdir(), 'mockup-'));
  const frameFile = (f) => path.join(work, `${String(f).padStart(5, '0')}.jpg`);
  if (process.env.FRAMES) {
    total = fs.readdirSync(work).filter((n) => n.endsWith('.jpg')).length;
    console.log(`reusing ${total} frames from ${work}`);
  } else {
    const page = await browser.newPage({
      viewport: { width: SITE.w, height: SITE.h }, deviceScaleFactor: (SCREEN.w * S) / SITE.w,
      userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15',
    });
    page.on('pageerror', (e) => console.error('page error:', e.message));
    await page.clock.install({ time: new Date('2026-01-01T12:00:00') });
    await page.goto(URL_TO_RECORD);
    // let it load: fonts, the 3D card, and the scroll setup that waits for it
    const ready = () => page.evaluate(() => !!document.querySelector('.hero canvas') && document.fonts.status === 'loaded');
    for (let i = 0; i < 80 && !(await ready()); i++) {
      await page.clock.runFor(50);
      await page.waitForTimeout(50);
    }
    for (let i = 0; i < 20; i++) { await page.clock.runFor(50); await page.waitForTimeout(25); }

    // resolve the scroll path to positions
    const stops = await page.evaluate(([path, vh]) => path.map(([t, target, offset = 0]) => {
      if (typeof target === 'number') return [t, target];
      const [mode, sel] = target.includes(':') ? target.split(/:(.*)/) : ['top', target];
      const r = document.querySelector(sel).getBoundingClientRect(), top = r.top + scrollY;
      const y = mode === 'center' ? top + r.height / 2 - vh / 2 : mode === 'bottom' ? top + r.height - vh : top;
      return [t, Math.max(0, Math.round(y + offset))];
    }), [PATH, SITE.h]);
    const scrollAt = (t) => {
      let i = 0;
      while (i < stops.length - 2 && t > stops[i + 1][0]) i++;
      const [t0, y0] = stops[i], [t1, y1] = stops[i + 1];
      return y0 + (y1 - y0) * easeInOut(clamp((t - t0) / (t1 - t0), 0, 1));
    };

    total = Math.round(stops.at(-1)[0] * FPS);
    let vt = 0;                                   // fake time since recording started, in ms
    const started = Date.now();
    for (let f = 0; f < total; f++) {
      const next = Math.round((f + 1) * 1000 / FPS);
      await page.evaluate((y) => { scrollTo(0, y); dispatchEvent(new Event('scroll')); }, scrollAt(f / FPS));
      await page.clock.runFor(next - vt);
      vt = next;
      await page.evaluate(`(${syncCssAnimations})(${vt})`);
      await page.screenshot({ path: frameFile(f), type: 'jpeg', quality: 93 });
      if (f % 120 === 0) console.log(`frame ${f}/${total}  (${Math.round((Date.now() - started) / 1000)}s)`);
    }
  }
  await browser.close();

  // 3. where the camera looks: the card's position while zoomed, smoothed so the camera glides
  const zoomFrames = [];
  for (let f = 0; f < total; f++) if (zoomAt(f / FPS).k > 0) zoomFrames.push(f);
  const raw = new Map();
  for (const f of zoomFrames) raw.set(f, await findCard(frameFile(f)));
  let last = [0.5, 0.5];
  const found = new Map(zoomFrames.map((f) => [f, (last = raw.get(f) || last)]));
  const focus = (f) => {
    const near = zoomFrames.filter((g) => Math.abs(g - f) <= 12).map((g) => found.get(g));
    return [0, 1].map((i) => near.reduce((s, p) => s + p[i], 0) / near.length);
  };

  // 4. each frame: site behind the window, camera crop, encoded
  const CW = W * S, CH = H * S;
  const ffmpeg = spawn(findFfmpeg(), ['-y', '-loglevel', 'error',
    '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', `${W}x${H}`, '-r', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT], { stdio: ['pipe', 'inherit', 'inherit'] });
  const render = async (f) => {
    const { z, k } = zoomAt(f / FPS);
    const full = await sharp({ create: { width: CW, height: CH, channels: 3, background: '#151515' } })
      .composite([{ input: frameFile(f), left: SCREEN.x * S, top: SCREEN.y * S }, { input: frameBuf }])
      .removeAlpha().raw().toBuffer();
    let img = sharp(full, { raw: { width: CW, height: CH, channels: 3 } });
    if (z > 1.0001) {
      const [fx, fy] = focus(f);
      const cx = CW / 2 + ((SCREEN.x + fx * SCREEN.w) * S - CW / 2) * k;   // centre moves to the card as the zoom grows
      const cy = CH / 2 + ((SCREEN.y + fy * SCREEN.h) * S - CH / 2) * k;
      const w = Math.round(CW / z), h = Math.round(CH / z);
      // keep the shot inside the video, and once zoomed in, inside the browser screen (never its edges)
      const lo = (a, b) => a + (b - a) * k;
      const x0 = lo(0, SCREEN.x * S), x1 = lo(CW, (SCREEN.x + SCREEN.w) * S) - w;
      const y0 = lo(0, SCREEN.y * S), y1 = lo(CH, (SCREEN.y + SCREEN.h) * S) - h;
      const left = Math.round(clamp(cx - w / 2, Math.min(x0, x1), Math.max(x0, x1)));
      const top = Math.round(clamp(cy - h / 2, Math.min(y0, y1), Math.max(y0, y1)));
      img = img.extract({ left: clamp(left, 0, CW - w), top: clamp(top, 0, CH - h), width: w, height: h });
    }
    return img.resize(W, H, { kernel: 'lanczos3' }).removeAlpha().raw().toBuffer();
  };
  const AHEAD = 4;                              // frames rendered in parallel, written in order
  const pending = [];
  for (let f = 0; f < total; f++) {
    pending.push(render(f));
    if (pending.length >= AHEAD || f === total - 1) {
      while (pending.length) {
        const buf = await pending.shift();
        if (!ffmpeg.stdin.write(buf)) await new Promise((r) => ffmpeg.stdin.once('drain', r));
      }
    }
  }
  ffmpeg.stdin.end();
  await new Promise((r, j) => ffmpeg.on('close', (c) => (c ? j(new Error(`ffmpeg exited ${c}`)) : r())));
  if (process.env.KEEP) console.log('frames kept in', work);
  else if (!process.env.FRAMES) fs.rmSync(work, { recursive: true });
  console.log('wrote', OUT);
})();
