import { useRef } from 'react';
import BoilFilter from './components/BoilFilter.jsx';
import Nav from './components/Nav.jsx';
import Hero from './components/Hero.jsx';
import { Handoff, Logos, Features, Developers, Security, Pricing, Closer } from './components/Sections.jsx';
import Footer from './components/Footer.jsx';
import { useSketches } from './lib/sketch.js';

export default function App() {
  const root = useRef(null);
  const handoffCopy = useRef(null);      // the hero lifts this text in over its blue ending
  useSketches(root);                     // Rough.js outlines for every [data-sketch] element
  return (
    <div ref={root}>
      <BoilFilter />
      <Nav />
      <main id="top">
        <Hero nextCopy={handoffCopy} />
        <Handoff copyRef={handoffCopy} />
        <Logos />
        <Features />
        <Developers />
        <Security />
        <Pricing />
        <Closer />
      </main>
      <Footer />
    </div>
  );
}
