import rough from 'roughjs';

// Footer mini-game: pull the little card back in its slingshot and fling it at a big drawn "Bluewire".
// Letters break on hard hits, when they topple, or when they leave the field; the pieces fall away.
// When every piece of the logo is gone, a new logo drops in a few seconds later.
//
// The world is laid out in its own units (600 tall, as wide as the box's shape) and scaled to the canvas,
// so the physics feel the same on every screen. Everything is drawn in code: Rough.js for the lines,
// the site's fonts for the letters, and the page's #boil filter (in CSS) for the hand-drawn wobble.

// It sits on the dark footer, so its lines are drawn in the paper colour instead of ink
const LINE = '#F1F0EC', BLUE = '#3663CE', CHIP = '#E0CD96', SKY = '#A9BEF4';
const H = 600, GROUND = 548;                    // world height, and where the ground line is
const EDGE = 4;                                 // invisible walls this far in from the canvas edges keep the card in
const STEP = 1000 / 60;                         // fixed physics step
const G = 0.001 * STEP * STEP;                  // Matter's gravity, as speed gained per step
const CARD = { w: 104, h: 67, air: 0.004 };
const MAX_PULL = 150, POWER = 0.2;              // pull distance limit, launch speed per unit of pull
const FADE = 180;                               // ms a spent card takes to fade out
const BREAK = 6.5;                              // impact speed (along the hit) that breaks a letter
const NEXT_ROUND = 2600;                        // ms after the last piece falls
const CAT = { ground: 1, letter: 2, card: 4, piece: 8 };
const SQUIGGLE = 'M2 14c6-9 10 8 16 0s9-10 15-1 10 7 14-1 9-7 15-2';   // the logo's wire

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const rand = (a, b) => a + Math.random() * (b - a);

function offscreen(w, h, scale) {
  const c = document.createElement('canvas');
  c.width = Math.ceil(w * scale); c.height = Math.ceil(h * scale);
  const ctx = c.getContext('2d');
  ctx.scale(scale, scale);
  return { c, ctx, w, h };
}

// Cuts a convex polygon in two along the line through p with normal n
function slice(poly, p, n) {
  const a = [], b = [];
  const side = (v) => (v.x - p.x) * n.x + (v.y - p.y) * n.y;
  poly.forEach((v, i) => {
    const w = poly[(i + 1) % poly.length], sv = side(v), sw = side(w);
    (sv >= 0 ? a : b).push(v);
    if ((sv >= 0) !== (sw >= 0)) {
      const t = sv / (sv - sw), x = { x: v.x + (w.x - v.x) * t, y: v.y + (w.y - v.y) * t };
      a.push(x); b.push({ ...x });
    }
  });
  return [a, b].filter((q) => q.length >= 3);
}
const area = (q) => Math.abs(q.reduce((s, v, i) => { const w = q[(i + 1) % q.length]; return s + v.x * w.y - w.x * v.y; }, 0) / 2);

export function createGame({ canvas, handle, Matter, onFirstShot, onClear }) {
  const { Engine, Bodies, Body, Composite, Events, Vertices } = Matter;
  const ctx = canvas.getContext('2d');
  const engine = Engine.create({ positionIterations: 8, velocityIterations: 6 });
  const world = engine.world;

  let W = 1200, scale = 1, dpr = 1;
  let staticLayer, cardSprite;
  let targets = [], pieces = [], card = null, ground;
  let sling = { x: 0, y: 0 }, forks = [];
  let drag = null, shots = 0, roundClear = 0, nextRoundAt = 0, cleared = false, pendingWire = null;
  let raf = 0, last = 0, acc = 0, running = false, now = 0;
  const toBreak = new Set();

  // ---- layout and drawing assets ----------------------------------------------------------

  function layout() {
    const r = canvas.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    dpr = Math.min(2, devicePixelRatio || 1);
    W = Math.max(720, (H * r.width) / r.height);
    scale = r.width / W;
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
    const narrow = W < 1100;   // phones: already tight, so the slingshot stays near the edge
    sling = { x: narrow ? clamp(W * 0.11, 130, 230) : clamp(W * 0.2, 140, 400), y: GROUND - 196 };
    forks = [{ x: sling.x - 80, y: sling.y - 6 }, { x: sling.x + 80, y: sling.y - 6 }];   // prongs either side of the card
    drawStaticLayer();
    drawCardSprite();
    return true;
  }

  function drawStaticLayer() {
    const s = offscreen(W, H, scale * dpr);
    const rc = rough.canvas(s.c), g = rough.generator();   // draws through the scaled context
    const opt = { stroke: LINE, strokeWidth: 3.2, roughness: 1.4, bowing: 0.6, seed: 4 };
    rc.draw(g.line(-10, GROUND, W + 10, GROUND, opt));
    // slingshot: a forked stick
    const { x, y } = sling;
    const knot = y + 100;
    rc.draw(g.line(x, GROUND, x, knot, { ...opt, strokeWidth: 6, seed: 5 }));
    rc.draw(g.curve([[x, knot], [forks[0].x + 13, knot - 26], [forks[0].x, forks[0].y]], { ...opt, strokeWidth: 6, seed: 6 }));
    rc.draw(g.curve([[x, knot], [forks[1].x - 13, knot - 26], [forks[1].x, forks[1].y]], { ...opt, strokeWidth: 6, seed: 7 }));
    staticLayer = s;
  }

  function drawCardSprite() {
    const pad = 8, s = offscreen(CARD.w + pad * 2, CARD.h + pad * 2, scale * dpr * 1.6);
    const rc = rough.canvas(s.c), g = rough.generator();
    const r = 10, w = 112, h = 72, k = CARD.w / w;   // drawn at 112x72, scaled to the card's size
    s.ctx.translate(pad, pad); s.ctx.scale(k, k);
    const round = `M${r} 0H${w - r}Q${w} 0 ${w} ${r}V${h - r}Q${w} ${h} ${w - r} ${h}H${r}Q0 ${h} 0 ${h - r}V${r}Q0 0 ${r} 0Z`;
    rc.draw(g.path(round, { stroke: LINE, strokeWidth: 3, fill: BLUE, fillStyle: 'solid', roughness: 0.9, seed: 3 }));
    rc.draw(g.rectangle(16, 20, 22, 16, { stroke: '#151515', strokeWidth: 2, fill: CHIP, fillStyle: 'solid', roughness: 0.7, seed: 8 }));
    rc.draw(g.line(18, 54, 74, 51, { stroke: SKY, strokeWidth: 4, roughness: 0.8, seed: 9 }));
    cardSprite = { c: s.c, w: s.w, h: s.h };
  }

  // A letter (or the wire) rendered once, to be drawn at its body's position and angle
  function glyphSprite(draw, w, h) {
    const pad = 14, s = offscreen(w + pad * 2, h + pad * 2, scale * dpr);
    s.ctx.translate(pad, pad);
    draw(s.ctx);
    return { c: s.c, w: s.w, h: s.h };
  }

  // ---- the logo ---------------------------------------------------------------------------

  // Two rows on the right: the wire + "BLUE" on top, a bigger "WIRE" as the base it stands on.
  // Capitals, so every letter has a flat top for the row above to rest on.
  function buildLogo(dropIn) {
    const m = document.createElement('canvas').getContext('2d');
    const measure = (word, F) => { m.font = `${F}px "Bowlby One"`; return [...word].map((ch) => ({ ch, t: m.measureText(ch) })); };
    const GAP = 0.05;                                   // space between letters, per unit of font size
    const rowWidth = (ms, F) => ms.reduce((s, { t }) => s + t.width, 0) + GAP * F * (ms.length - 1);
    const TOP = 0.72;                                   // top row's size relative to the base
    const cap100 = measure('W', 100)[0].t.actualBoundingBoxAscent;
    const baseShare = W < 1100 ? 0.5 : 0.4;            // of the field's width
    const F = Math.min((100 * W * baseShare) / rowWidth(measure('WIRE', 100), 100), (100 * 0.8 * GROUND) / ((1 + TOP) * cap100));
    const Ft = F * TOP;
    const base = measure('WIRE', F), top = measure('BLUE', Ft);
    const baseW = rowWidth(base, F), topW = rowWidth(top, Ft);
    const baseX = W - Math.max(40, W * (W < 1100 ? 0.07 : 0.13)) - baseW;
    const baseTop = GROUND - Math.max(...base.map(({ t }) => t.actualBoundingBoxAscent));
    const list = [];

    const letter = (ch, t, size, x, bottom, dropY) => {
      const L = t.actualBoundingBoxLeft, R = t.actualBoundingBoxRight, A = t.actualBoundingBoxAscent, D = Math.max(0, t.actualBoundingBoxDescent);
      const w = L + R, h = A + D, stroke = Math.max(4, size * 0.035);
      const b = Bodies.rectangle(x - L + w / 2, dropIn ? dropY - h : bottom - h / 2, w, h, {
        density: 0.003, friction: 0.8, frictionStatic: 1, restitution: 0.02, chamfer: { radius: 3 },
        frictionAir: dropIn ? 0.04 : 0.01,              // dropping in: falls gently, so landings don't break anything
        collisionFilter: { category: CAT.letter, mask: CAT.ground | CAT.letter | CAT.card | CAT.piece },
      });
      b.sprite = glyphSprite((c) => {
        c.font = `${size}px "Bowlby One"`; c.textBaseline = 'alphabetic';
        c.lineJoin = 'round'; c.lineWidth = stroke * 2; c.strokeStyle = LINE;
        c.strokeText(ch, L, A); c.fillStyle = BLUE; c.fillText(ch, L, A);
      }, w, h);
      b.kind = 'letter'; b.size = { w, h }; b.armed = !dropIn; b.calm = 0;
      if (dropIn) { b.inertiaWas = b.inertia; Body.setInertia(b, Infinity); }
      list.push(b);
    };

    let x = baseX;
    base.forEach(({ ch, t }, i) => { letter(ch, t, F, x, GROUND, -40 - i * 60); x += t.width + GAP * F; });
    x = baseX + (baseW - topW) / 2;                    // centred over the base
    const topX = x;
    top.forEach(({ ch, t }, i) => { letter(ch, t, Ft, x, baseTop - 1, -320 - i * 60); x += t.width + GAP * Ft; });

    // the logo's wire, floating level with "BLUE"
    const capT = top[0].t.actualBoundingBoxAscent;
    const wireW = 1.3 * Ft, k = wireW / 64, wireH = 16 * k;
    const wire = Bodies.rectangle(topX - 0.22 * Ft - wireW / 2, baseTop - capT * 0.52, wireW * 0.94, wireH,
      { isStatic: true, collisionFilter: { category: CAT.letter, mask: CAT.card | CAT.letter | CAT.piece } });
    wire.sprite = glyphSprite((c) => {
      c.translate(0, -5 * k); c.scale(k, k);
      c.strokeStyle = LINE; c.lineWidth = 3.4; c.lineCap = 'round';
      c.stroke(new Path2D(SQUIGGLE));
    }, wireW, wireH);
    wire.kind = 'wire'; wire.size = { w: wireW, h: wireH };
    if (dropIn) pendingWire = wire;                 // added once the letters have landed, so none falls onto it
    else list.push(wire);

    targets = list;
    Composite.add(world, list);
  }

  // ---- breaking ---------------------------------------------------------------------------

  function shatter(t) {
    Composite.remove(world, t);
    targets = targets.filter((x) => x !== t);
    const { w, h } = t.size;
    let polys = [[{ x: -w / 2, y: -h / 2 }, { x: w / 2, y: -h / 2 }, { x: w / 2, y: h / 2 }, { x: -w / 2, y: h / 2 }]];
    const cuts = t.kind === 'wire' ? 3 : 5;
    for (let i = 0; i < cuts; i++) {
      polys.sort((a, b) => area(b) - area(a));
      const big = polys.shift(), c = Vertices.centre(big), ang = rand(0, Math.PI);
      polys.push(...slice(big, { x: c.x + rand(-6, 6), y: c.y + rand(-6, 6) }, { x: Math.cos(ang), y: Math.sin(ang) }));
    }
    const cos = Math.cos(t.angle), sin = Math.sin(t.angle);
    for (const poly of polys) {
      if (area(poly) < 40) continue;
      const c = Vertices.centre(poly);
      const px = t.position.x + c.x * cos - c.y * sin, py = t.position.y + c.x * sin + c.y * cos;
      const p = Bodies.fromVertices(px, py, [poly], {
        density: 0.002, frictionAir: 0.01,
        collisionFilter: { category: CAT.piece, mask: CAT.letter },
      });
      if (!p) continue;
      Body.setAngle(p, t.angle);
      const out = Math.hypot(c.x, c.y) || 1;
      Body.setVelocity(p, { x: t.velocity.x * 0.6 + (c.x / out) * rand(2, 5), y: t.velocity.y * 0.6 + (c.y / out) * rand(1, 4) - rand(2, 5) });
      Body.setAngularVelocity(p, rand(-0.25, 0.25));
      p.local = poly.map((v) => ({ x: v.x - c.x, y: v.y - c.y }));
      p.offset = { x: -c.x, y: -c.y };
      p.sprite = t.sprite; p.born = now;
      pieces.push(p);
      Composite.add(world, p);
    }
  }

  Events.on(engine, 'collisionStart', ({ pairs }) => {
    for (const { bodyA, bodyB, collision } of pairs) {
      const a = bodyA.parent, b = bodyB.parent, n = collision.normal;
      const speed = Math.abs((a.velocity.x - b.velocity.x) * n.x + (a.velocity.y - b.velocity.y) * n.y);
      for (const [t, other] of [[a, b], [b, a]]) {
        if (other === card?.body && t.kind === 'letter' && targets.includes(t)) card.hitAt ??= now;   // the card has done its job (the wire alone doesn't stop it)
        if (!targets.includes(t)) continue;
        if (other.armed === false) continue;          // a letter still dropping in doesn't break what it lands on
        if (t.kind === 'wire' ? speed > 2.5 : t.armed && speed > (other === card?.body ? 4 : BREAK)) toBreak.add(t);
      }
    }
  });

  // ---- the card ---------------------------------------------------------------------------

  function newCard() {
    card = { body: null, x: sling.x, y: sling.y, angle: 0, born: now, fade: 0, calm: 0 };
    placeHandle();
  }

  function launch() {
    const dx = card.x - sling.x, dy = card.y - sling.y;
    if (Math.hypot(dx, dy) < 24) { card.x = sling.x; card.y = sling.y; return; }   // too small a pull: snap back
    const b = Bodies.rectangle(card.x, card.y, CARD.w, CARD.h, {
      density: 0.0045, frictionAir: CARD.air, restitution: 0.25, friction: 0.4, chamfer: { radius: 8 },
      collisionFilter: { category: CAT.card, mask: CAT.ground | CAT.letter },
    });
    Body.setAngle(b, card.angle);
    Body.setVelocity(b, { x: -dx * POWER, y: -dy * POWER });
    Body.setAngularVelocity(b, -dx * POWER * 0.006);
    Composite.add(world, b);
    card.body = b; card.launched = now;
    if (shots++ === 0) onFirstShot?.();
    placeHandle();
  }

  // where the drag handle (an invisible element over the card) sits, in CSS px
  function placeHandle() {
    const ready = card && !card.body;
    handle.style.display = ready ? 'block' : 'none';
    if (!ready) return;
    const s = 170 * scale;   // generous touch target
    handle.style.width = handle.style.height = `${s}px`;
    handle.style.left = `${card.x * scale - s / 2}px`;
    handle.style.top = `${card.y * scale - s / 2}px`;
  }

  const toWorld = (e) => {
    const r = canvas.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };
  function onDown(e) {
    if (!card || card.body) return;
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    const p = toWorld(e);
    drag = { id: e.pointerId, ox: card.x - p.x, oy: card.y - p.y };
    handle.classList.add('grabbing');
  }
  function onMove(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const p = toWorld(e);
    let dx = p.x + drag.ox - sling.x, dy = p.y + drag.oy - sling.y;
    const d = Math.hypot(dx, dy);
    if (d > MAX_PULL) { dx *= MAX_PULL / d; dy *= MAX_PULL / d; }
    if (dx > 30) dx = 30;   // pulls go back, not forward
    card.x = Math.max(sling.x + dx, CARD.w * 0.55); card.y = Math.min(sling.y + dy, GROUND - CARD.h / 2);   // stays on screen
    card.angle = Math.atan2(-dy, -dx) * 0.35;
  }
  function onUp(e) {
    if (!drag || e.pointerId !== drag.id) return;
    drag = null;
    handle.classList.remove('grabbing');
    launch();
  }
  handle.addEventListener('pointerdown', onDown);
  handle.addEventListener('pointermove', onMove);
  handle.addEventListener('pointerup', onUp);
  handle.addEventListener('pointercancel', onUp);

  // ---- simulation -------------------------------------------------------------------------

  function step() {
    Engine.update(engine, STEP);
    now += STEP;
    toBreak.forEach(shatter);
    toBreak.clear();

    for (const t of [...targets]) {
      if (t.kind !== 'letter') continue;
      const speed = Math.hypot(t.velocity.x, t.velocity.y);
      if (!t.armed) {                               // dropping in: arm once it has landed and settled
        t.calm = speed < 0.3 && t.position.y > 0 ? t.calm + 1 : 0;
        if (t.calm > 12) { t.armed = true; Body.setInertia(t, t.inertiaWas); t.frictionAir = 0.01; }
        continue;
      }
      const out = t.position.x < -300 || t.position.x > W + 300 || t.position.y > H + 300;
      if (out) { Composite.remove(world, t); targets = targets.filter((x) => x !== t); }
      else if (Math.abs(Math.sin(t.angle)) > 0.75 || Math.cos(t.angle) < 0) shatter(t);   // toppled over
    }

    pieces = pieces.filter((p) => {
      const gone = now - p.born > 1800 || p.position.y > H + 200;
      if (gone) Composite.remove(world, p);
      return !gone;
    });

    if (card?.body) {
      const b = card.body, speed = Math.hypot(b.velocity.x, b.velocity.y);
      card.calm = speed < 0.5 ? card.calm + 1 : 0;
      const out = b.position.x > W + 200 || b.position.x < -200 || b.position.y > H + 200;
      // gone shortly after it hits the logo, or once it has stopped, left, or flown for a while
      const hitDone = card.hitAt != null && now - card.hitAt > 180;
      if (!card.fade && (hitDone || out || card.calm > 20 || now - card.launched > 3500)) card.fade = now;
      if (card.fade && now - card.fade > FADE) { Composite.remove(world, b); newCard(); }
    }

    if (pendingWire && targets.every((t) => t.armed)) {   // the new logo has landed: the wire pops in
      pendingWire.born = now; targets.push(pendingWire); Composite.add(world, pendingWire); pendingWire = null;
    }
    if (!targets.length && !cleared) { cleared = true; onClear?.(); }   // the last letter just broke
    if (!targets.length && !pieces.length && !nextRoundAt) { nextRoundAt = now + NEXT_ROUND; roundClear = now; }
    if (nextRoundAt && now >= nextRoundAt) { nextRoundAt = 0; cleared = false; buildLogo(true); }
  }

  // ---- drawing ----------------------------------------------------------------------------

  function drawSprite(sp, x, y, angle, alpha = 1) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(x, y); ctx.rotate(angle);
    ctx.drawImage(sp.c, -sp.w / 2, -sp.h / 2, sp.w, sp.h);
    ctx.restore();
  }

  function render() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(scale * dpr, 0, 0, scale * dpr, 0, 0);
    ctx.drawImage(staticLayer.c, 0, 0, W, H);

    for (const t of targets) drawSprite(t.sprite, t.position.x, t.position.y, t.angle, t.born ? clamp((now - t.born) / 250, 0, 1) : 1);

    for (const p of pieces) {
      const age = now - p.born, a = age < 1200 ? 1 : 1 - (age - 1200) / 600;
      ctx.save();
      ctx.globalAlpha = clamp(a, 0, 1);
      ctx.translate(p.position.x, p.position.y); ctx.rotate(p.angle);
      ctx.beginPath();
      p.local.forEach((v, i) => (i ? ctx.lineTo(v.x, v.y) : ctx.moveTo(v.x, v.y)));
      ctx.closePath(); ctx.clip();
      ctx.drawImage(p.sprite.c, p.offset.x - p.sprite.w / 2, p.offset.y - p.sprite.h / 2, p.sprite.w, p.sprite.h);
      ctx.restore();
    }

    if (card) {
      const b = card.body;
      const x = b ? b.position.x : card.x, y = b ? b.position.y : card.y, ang = b ? b.angle : card.angle;
      const pop = b ? 1 : clamp((now - card.born) / 160, 0, 1);
      const alpha = card.fade ? 1 - (now - card.fade) / FADE : 1;
      // rubber bands, behind and in front of the card
      // the bands hold the card by its back edge (the side facing away from the shot)
      const back = { x: x - Math.cos(ang) * CARD.w * 0.42, y: y - Math.sin(ang) * CARD.w * 0.42 };
      if (!b) band(forks[0], back.x, back.y);
      drawSprite(cardSprite, x, y, ang, clamp(alpha, 0, 1) * pop);
      if (!b) band(forks[1], back.x, back.y);
      if (drag) aimDots();
    }

    ctx.font = '30px "Gochi Hand"'; ctx.fillStyle = SKY; ctx.textAlign = 'center';
    if (!shots) note('pull back & let go!', sling.x + 50, sling.y - 100, -0.06);
    if (roundClear && now - roundClear < NEXT_ROUND) note('all paid ✓  again in a sec…', W * 0.62, GROUND - 230, -0.04);
  }

  function band(from, x, y) {
    ctx.strokeStyle = LINE; ctx.lineWidth = 4; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.lineTo(x, y); ctx.stroke();
  }

  function note(text, x, y, rot) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.fillText(text, 0, 0); ctx.restore();
  }

  // dotted path the card will take, worked out with the same gravity and air drag as the physics
  function aimDots() {
    let x = card.x, y = card.y, vx = -(card.x - sling.x) * POWER, vy = -(card.y - sling.y) * POWER;
    ctx.fillStyle = LINE;
    for (let i = 1; i <= 64; i++) {
      vx *= 1 - CARD.air; vy = vy * (1 - CARD.air) + G;
      x += vx; y += vy;
      if (y > GROUND || y < EDGE || x > W - EDGE) break;
      if (i % 4 === 0) {
        ctx.globalAlpha = 1 - i / 80;
        ctx.beginPath(); ctx.arc(x, y, Math.max(2.5, 7 - i / 12), 0, Math.PI * 2); ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
  }

  // ---- loop -------------------------------------------------------------------------------

  function frame(t) {
    raf = requestAnimationFrame(frame);
    acc += Math.min(100, t - (last || t));
    last = t;
    let n = 0;
    while (acc >= STEP && n++ < 4) { step(); acc -= STEP; }
    if (n >= 4) acc = 0;
    render();
  }

  function reset(dropIn = false) {
    Composite.clear(world, false);
    targets = []; pieces = []; nextRoundAt = 0; roundClear = 0; drag = null; cleared = false; pendingWire = null;
    if (!layout()) return;
    const solid = { isStatic: true, friction: 0.9, collisionFilter: { category: CAT.ground, mask: CAT.letter | CAT.card } };
    // springy, so a card thrown at the edge bounces back. Only the card hits them: new letters drop in from above the top
    const wall = { ...solid, friction: 0.1, restitution: 0.6, collisionFilter: { category: CAT.ground, mask: CAT.card } };
    ground = Bodies.rectangle(W / 2, GROUND + 50, W * 3, 100, solid);
    Composite.add(world, [ground,
      Bodies.rectangle(EDGE - 100, H / 2, 200, H * 3, wall),       // left
      Bodies.rectangle(W - EDGE + 100, H / 2, 200, H * 3, wall),   // right
      Bodies.rectangle(W / 2, EDGE - 100, W * 3, 200, wall)]);     // top
    buildLogo(dropIn);
    newCard();
    render();
  }

  let resizeTimer;
  let size = '';
  const ro = new ResizeObserver(([e]) => {   // rebuilt only when the size really changes (it also fires once on start)
    const now = `${Math.round(e.contentRect.width)}x${Math.round(e.contentRect.height)}`;
    if (now === size) return;
    const first = !size; size = now;
    if (!first) { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => reset(false), 200); }
  });
  ro.observe(canvas);
  reset(true);   // the first logo drops in, once the game starts running (when the footer is on screen)

  return {
    play() { if (!running) { running = true; last = 0; raf = requestAnimationFrame(frame); } },
    pause() { running = false; cancelAnimationFrame(raf); },
    destroy() {
      cancelAnimationFrame(raf); ro.disconnect(); clearTimeout(resizeTimer);
      handle.removeEventListener('pointerdown', onDown); handle.removeEventListener('pointermove', onMove);
      handle.removeEventListener('pointerup', onUp); handle.removeEventListener('pointercancel', onUp);
      Events.off(engine); Engine.clear(engine);
    },
  };
}
