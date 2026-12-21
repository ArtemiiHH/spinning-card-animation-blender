import { useEffect, useRef } from 'react';

// SVG wobble filter; its noise seed changes 10x a second for the hand-drawn "line boil".
export default function BoilFilter() {
  const noise = useRef(null);
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let seed = 1;
    const id = setInterval(() => noise.current?.setAttribute('seed', String((seed = seed % 4 + 1))), 100);
    return () => clearInterval(id);
  }, []);
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
      <filter id="boil">
        <feTurbulence ref={noise} type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="1" />
        <feDisplacementMap in="SourceGraphic" scale="3" />
      </filter>
      {/* the same wobble, frozen */}
      <filter id="still">
        <feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="1" />
        <feDisplacementMap in="SourceGraphic" scale="3" />
      </filter>
    </svg>
  );
}
