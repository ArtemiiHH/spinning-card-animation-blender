import { useEffect } from 'react';
import rough from 'roughjs';

const INK = '#151515', SUN = '#FFD43B';

// Draws a Rough.js SVG layer behind one element, by its data-sketch kind:
//   button / box → sketchy rectangle, circle → sketchy ellipse, highlight → marker hachure,
//   lines → one line along the top edge and one along the bottom
export function sketch(el) {
  el.querySelector(':scope > svg.sketch')?.remove();
  const w = el.offsetWidth, h = el.offsetHeight;
  if (!w || !h) return;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.classList.add('sketch');
  svg.setAttribute('viewBox', `-6 -6 ${w + 12} ${h + 12}`);
  svg.setAttribute('aria-hidden', 'true');
  const rc = rough.svg(svg);
  const kind = el.dataset.sketch;
  const stroke = el.dataset.stroke || INK;
  const seed = [...el.textContent].reduce((a, c) => a + c.charCodeAt(0), 7) % 9973 + 1;   // stable per element
  // Bowing grows with length, so very long sides (the header) are kept as straight as a button's
  const bowing = 'still' in el.dataset || kind === 'lines' ? 1.5 * Math.min(1, 200 / w) : 1.5;
  const base = { stroke, strokeWidth: 2.5, roughness: 1.8, bowing, seed };
  let node;
  if (kind === 'lines') {
    node = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    node.append(rc.line(0, 0, w, 0, { ...base, strokeWidth: 3 }), rc.line(0, h, w, h, { ...base, strokeWidth: 3, seed: seed + 1 }));
  } else if (kind === 'highlight') {
    node = rc.rectangle(-2, h * 0.38, w + 4, h * 0.56,
      { ...base, stroke: 'none', fill: SUN, fillStyle: 'hachure', hachureGap: 5, fillWeight: 6, hachureAngle: -12 });
  } else if (kind === 'circle') {
    node = rc.ellipse(w / 2, h / 2, w, h, { ...base, strokeWidth: 3, roughness: 2.2 });
  } else {
    const fill = el.dataset.fill || (el.classList.contains('btn-sun') ? SUN : undefined);
    node = rc.rectangle(0, 0, w, h, { ...base, fill, fillStyle: 'solid', roughness: kind === 'box' ? 1.6 : 2 });
    if (el.classList.contains('btn')) {
      // Hover colour: same seed, so same wobbly shape. Sits under the ink outline; styles.css wipes it in.
      const wipe = rc.rectangle(0, 0, w, h, { ...base, stroke: 'none', fill: 'currentColor', fillStyle: 'solid', roughness: 2 });
      wipe.classList.add('btn-wipe');
      node.insertBefore(wipe, node.lastChild);
    }
  }
  svg.appendChild(node);
  el.prepend(svg);
}

// Sketches everything under `ref` once fonts are in, and again after resizes.
export function useSketches(ref) {
  useEffect(() => {
    const all = () => ref.current?.querySelectorAll('[data-sketch]').forEach(sketch);
    let alive = true, t;
    document.fonts.ready.then(() => alive && all());
    const onResize = () => { clearTimeout(t); t = setTimeout(all, 150); };
    addEventListener('resize', onResize);
    return () => { alive = false; clearTimeout(t); removeEventListener('resize', onResize); };
  }, [ref]);
}
