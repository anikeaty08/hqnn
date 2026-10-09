'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, TypedWord } from './fx';
import { Button, Chevron } from './ui';
import { scrollTo } from '../lib/motion';
import { HERO_MOLECULES } from '../lib/heroMolecules';

const HeroMolecules3D = dynamic(() => import('./HeroMolecules3D'), { ssr: false });

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const INTRO = 1.7;

function MoleculeCaption({ index }) {
  const ref = useRef(null);
  const m = HERO_MOLECULES[index];
  useLayoutEffect(() => {
    if (!ref.current) return;
    gsap.fromTo(ref.current.children, { y: 14, opacity: 0 }, { y: 0, opacity: 1, duration: 0.9, ease: 'expo.out', stagger: 0.06, delay: 0.9 });
  }, [index]);
  return (
    <div ref={ref} className="pointer-events-none flex items-end gap-6">
      <div>
        <p className="caption text-[10px] text-taupe">
          {String(index + 1).padStart(2, '0')} / {String(HERO_MOLECULES.length).padStart(2, '0')}
        </p>
        <p className="mt-2 font-serif text-[1.65rem] leading-none text-ink">{m.name}</p>
      </div>
      <p className="pb-0.5 font-mono text-[11px] text-taupe">
        {m.formula} · {m.mw} g/mol
      </p>
    </div>
  );
}

export default function BrandHero() {
  const root = useRef(null);
  const [mol, setMol] = useState(0);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-hero-in]', { y: 28, opacity: 0, duration: 1.2, ease: 'expo.out', stagger: 0.1, delay: INTRO + 0.15 });
      gsap.to('[data-hero-copy]', {
        y: -70,
        opacity: 0,
        ease: 'none',
        scrollTrigger: { trigger: root.current, start: 'top top', end: 'bottom 20%', scrub: 0.6 },
      });
    }, root);
    return () => ctx.revert();
  }, []);

  return (
    <section id="top" ref={root} className="relative flex h-[100svh] min-h-[640px] flex-col overflow-hidden bg-paper">
      <HeroMolecules3D scrollEnd="bottom top" introDelay={INTRO} onChange={setMol} />

      <div data-hero-copy className="container-x pointer-events-none relative z-10 flex flex-1 items-end pb-16 pt-[46vh] lg:items-center lg:pb-0 lg:pt-20">
        <div className="max-w-[640px]">
          <p data-hero-in className="caption mb-8 flex items-center gap-3 text-taupe">
            <span className="h-px w-8 bg-stone" />
            Hybrid quantum drug discovery
          </p>
          <h1 className="pointer-events-auto font-serif text-[clamp(2.6rem,5.2vw,5rem)] leading-[1.02] tracking-[-0.02em] text-ink">
            <FlipChars as="span" text="Discover better molecules with" delay={INTRO} className="block" />
            <TypedWord words={['context.', 'confidence.', 'control.']} delay={INTRO + 1.1} className="block min-h-[1.04em] text-taupe" />
          </h1>
          <p data-hero-in className="mt-8 max-w-md text-[17px] leading-relaxed text-ink/70 lg:text-lg">
            Predict, design, dock and decide in one connected workspace, with a quantum model and its classical twin side by side.
          </p>
          <div data-hero-in className="pointer-events-auto mt-10 flex flex-wrap items-center gap-4">
            <Button href="/login">Enter workspace</Button>
            <Button href="#features" variant="outline" onClick={(e) => { e.preventDefault(); scrollTo('#features'); }}>
              Explore the platform
            </Button>
          </div>
        </div>
      </div>

      <div data-hero-copy className="container-x relative z-10 flex items-end justify-between pb-8">
        <div data-hero-in className="hidden lg:block">
          <MoleculeCaption index={mol} />
        </div>
        <p data-hero-in className="caption hidden text-[10px] text-taupe lg:block">Drag to rotate · click to change</p>
        <a
          data-hero-in
          href="#manifesto"
          onClick={(e) => { e.preventDefault(); scrollTo('#manifesto'); }}
          aria-label="Scroll to the next section"
          className="group pointer-events-auto relative ml-auto flex h-12 w-12 items-center justify-center overflow-hidden rounded-full border border-stone text-taupe transition-colors hover:border-ink hover:bg-ink hover:text-paper lg:ml-0"
        >
          <Chevron className="h-3 w-3 rotate-90 transition-transform duration-500 ease-snap group-hover:translate-y-8" />
          <Chevron className="absolute h-3 w-3 -translate-y-8 rotate-90 transition-transform duration-500 ease-snap group-hover:translate-y-0" />
        </a>
      </div>
    </section>
  );
}
