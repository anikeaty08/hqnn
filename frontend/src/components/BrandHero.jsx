'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, Scramble, TypedWord } from './fx';
import { Button, Chevron } from './ui';
import { scrollTo } from '../lib/motion';
import MoleculeLineArt from './MoleculeLineArt';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const HERO_PIN = '+=90%';

const PRODUCT_LOOP = [
  'Molecule reports',
  'Batch screening',
  'Generative design',
  'Docking & 3D',
  'Human-guided discovery',
];

function HeroFoot() {
  const loop = [...PRODUCT_LOOP, ...PRODUCT_LOOP];
  return (
    <div data-hero-in className="container-x pointer-events-auto relative flex items-center gap-6 pb-8">
      <p className="caption hidden shrink-0 text-[11px] text-taupe lg:block">ONE CONNECTED WORKSPACE</p>
      <div className="relative min-w-0 flex-1 overflow-hidden [mask-image:linear-gradient(to_right,transparent,black_12%,black_88%,transparent)]">
        <ul className="flex w-max animate-marquee items-center gap-16 py-3 hover:[animation-play-state:paused]" aria-label="Platform capabilities">
          {loop.map((item, index) => (
            <li key={`${item}-${index}`} aria-hidden={index >= PRODUCT_LOOP.length} className="whitespace-nowrap text-[15px] font-semibold tracking-tight text-taupe transition-colors hover:text-ink">
              <Scramble text={item} />
            </li>
          ))}
        </ul>
      </div>
      <a href="#manifesto" onClick={(event) => { event.preventDefault(); scrollTo('#manifesto'); }} aria-label="Scroll to the next section" className="group relative hidden h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-full border border-stone text-taupe transition-colors hover:border-ink hover:bg-ink hover:text-paper sm:flex">
        <Chevron className="h-3 w-3 rotate-90 transition-transform duration-500 ease-snap group-hover:translate-y-8" />
        <Chevron className="absolute h-3 w-3 -translate-y-8 rotate-90 transition-transform duration-500 ease-snap group-hover:translate-y-0" />
      </a>
    </div>
  );
}

export default function BrandHero() {
  const root = useRef(null);
  const mark = useRef(null);

  useLayoutEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) return undefined;

    const ctx = gsap.context(() => {
      gsap.from('[data-hero-in]', { y: 28, opacity: 0, duration: 1.2, ease: 'expo.out', stagger: 0.1, delay: 1.75 });
      gsap.from(mark.current, { scale: 0.7, opacity: 0, rotateY: -18, duration: 1.8, delay: 1.45, ease: 'expo.out', transformOrigin: '50% 50%' });

      gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top top', end: HERO_PIN, pin: true, scrub: 0.8, anticipatePin: 1 } })
        .to('[data-hero-copy]', { y: -80, opacity: 0, ease: 'none' }, 0.2)
        .to(mark.current, { scale: 1.45, rotateZ: 7, opacity: 0, filter: 'blur(12px)', ease: 'none' }, 0);
    }, root);

    const xTo = gsap.quickTo(mark.current, 'x', { duration: 0.9, ease: 'power3.out' });
    const yTo = gsap.quickTo(mark.current, 'y', { duration: 0.9, ease: 'power3.out' });
    const onMove = (event) => {
      const rect = root.current.getBoundingClientRect();
      xTo(((event.clientX - rect.left) / rect.width - 0.5) * 22);
      yTo(((event.clientY - rect.top) / rect.height - 0.5) * 16);
    };
    root.current.addEventListener('pointermove', onMove);
    return () => {
      root.current?.removeEventListener('pointermove', onMove);
      ctx.revert();
    };
  }, []);

  return (
    <section id="top" ref={root} className="relative flex h-[100svh] min-h-[620px] flex-col overflow-hidden bg-paper">
      <div ref={mark} data-hero-mark className="pointer-events-auto absolute right-[-10vw] top-[10vh] z-0 w-[min(88vw,720px)] select-none text-ink [perspective:1000px] sm:right-[1vw] sm:top-[12vh] lg:right-[2vw] lg:top-1/2 lg:-translate-y-1/2">
        <MoleculeLineArt delay={1.35} className="h-auto w-full drop-shadow-[0_28px_40px_rgba(6,20,27,0.08)]" />
      </div>

      <div data-hero-copy className="container-x pointer-events-none relative z-10 grid flex-1 items-end pb-10 pt-[42vh] lg:grid-cols-12 lg:items-center lg:pt-28">
        <div className="lg:col-span-6">
          <p data-hero-in className="caption mb-8 flex items-center gap-3 text-taupe">
            <span className="h-px w-8 bg-stone" />
            <Scramble text="MOLECULE INTELLIGENCE · FROM IDEA TO EVIDENCE" />
          </p>
          <h1 className="pointer-events-auto font-serif text-[clamp(2.45rem,5vw,4.85rem)] leading-[1.02] tracking-[-0.02em] text-ink">
            <FlipChars as="span" text="Discover better molecules with" delay={1.55} className="block" />
            <TypedWord words={['context.', 'confidence.', 'control.']} delay={2.6} className="block min-h-[1.04em] text-taupe" />
          </h1>
          <p data-hero-in className="mt-8 max-w-md text-[17px] leading-relaxed text-ink/75 lg:text-lg">
            Predict, design, dock, and decide in one connected discovery workspace.
          </p>
          <div data-hero-in className="pointer-events-auto mt-10 flex flex-wrap items-center gap-4">
            <Button href="/login">Enter workspace</Button>
            <Button href="#features" variant="outline" onClick={(event) => { event.preventDefault(); scrollTo('#features'); }}>Explore platform</Button>
          </div>
        </div>
      </div>
      <div data-hero-copy className="relative z-10"><HeroFoot /></div>
    </section>
  );
}
