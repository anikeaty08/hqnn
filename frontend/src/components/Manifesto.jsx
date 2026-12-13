'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import { DrawSVGPlugin } from 'gsap/DrawSVGPlugin';
import { Reveal } from './fx';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin);

const TEXT =
  'EntangleBio turns a molecular idea into a connected trail of predictions, candidates, poses, and decisions. Every result keeps its evidence and next action close, so research moves forward without losing context.';
const KEYS = ['predictions,', 'candidates,', 'poses,', 'decisions.'];
const NODES = [
  { label: 'Predictions', sub: '240 endpoints' },
  { label: 'Candidates', sub: 'within your limits' },
  { label: 'Poses', sub: 'docked, scored' },
  { label: 'Decisions', sub: 'evidence attached' },
];

export default function Manifesto({ cta: ctaNode = null }) {
  const root = useRef(null);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    let dead = false;
    let ctx = null;
    let split = null;

    const build = () => {
      if (dead) return;
      const el = root.current;
      ctx = gsap.context(() => {
        // Words light up one by one as the paragraph crosses the screen.
        const p = el.querySelector('[data-mtext]');
        split = SplitText.create(p, { type: 'words', wordsClass: 'mword' });
        gsap.set(split.words, { opacity: 0.14 });
        gsap.to(split.words, {
          opacity: 1, ease: 'none', stagger: 0.12,
          scrollTrigger: { trigger: p, start: 'top 82%', end: 'bottom 48%', scrub: 0.6 },
        });

        // The four key terms get an underline that draws in once they are lit.
        split.words.filter((w) => KEYS.includes(w.textContent.trim().toLowerCase())).forEach((w, i) => {
          w.style.backgroundImage = 'linear-gradient(currentColor, currentColor)';
          w.style.backgroundRepeat = 'no-repeat';
          w.style.backgroundPosition = '0 96%';
          w.style.backgroundSize = '0% 2px';
          gsap.to(w, {
            backgroundSize: '100% 2px', duration: 0.9, ease: 'power3.out', delay: i * 0.08,
            scrollTrigger: { trigger: w, start: 'top 58%', once: true },
          });
        });

        // The trail: a line draws through four nodes while you scroll; each node pops as it is reached.
        const trail = el.querySelector('[data-mtrail]');
        const line = trail.querySelector('[data-mline]');
        const nodes = trail.querySelectorAll('[data-mnode]');
        const tl = gsap.timeline({
          defaults: { ease: 'none' },
          scrollTrigger: { trigger: trail, start: 'top 82%', end: 'top 38%', scrub: 0.7 },
        });
        tl.from(line, { drawSVG: 0, duration: nodes.length });
        nodes.forEach((n, i) => {
          tl.from(n, { scale: 0, opacity: 0, transformOrigin: '50% 50%', duration: 0.5, ease: 'back.out(2)' }, i * 0.95);
          tl.from(n.parentElement.querySelectorAll('[data-mlabel]'), { y: 14, opacity: 0, duration: 0.5, stagger: 0.08, ease: 'power2.out' }, i * 0.95 + 0.15);
        });
      }, root);
    };
    (document.fonts?.ready ?? Promise.resolve()).then(build);

    // Magnetic CTA.
    const cta = root.current.querySelector('[data-mcta]');
    let off = () => {};
    if (cta && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
      const x = gsap.quickTo(cta, 'x', { duration: 0.5, ease: 'power3.out' });
      const y = gsap.quickTo(cta, 'y', { duration: 0.5, ease: 'power3.out' });
      const move = (e) => {
        const r = cta.getBoundingClientRect();
        x((e.clientX - (r.left + r.width / 2)) * 0.3);
        y((e.clientY - (r.top + r.height / 2)) * 0.4);
      };
      const leave = () => gsap.to(cta, { x: 0, y: 0, duration: 0.8, ease: 'elastic.out(1, 0.45)', overwrite: true });
      cta.addEventListener('pointermove', move);
      cta.addEventListener('pointerleave', leave);
      off = () => { cta.removeEventListener('pointermove', move); cta.removeEventListener('pointerleave', leave); };
    }

    return () => { dead = true; off(); if (ctx) ctx.revert(); if (split) split.revert(); };
  }, []);

  return (
    <div ref={root}>
      <div className="flex flex-wrap items-center justify-between gap-6">
        <Reveal as="p" className="caption text-taupe">WHO WE ARE</Reveal>
        <Reveal><span data-mcta className="inline-block">{ctaNode}</span></Reveal>
      </div>

      <p data-mtext className="mt-14 max-w-[36ch] font-serif text-[clamp(1.8rem,3.3vw,3.2rem)] leading-[1.14] tracking-[-0.012em]">
        {TEXT}
      </p>

      {/* The trail */}
      <div data-mtrail className="mt-20 hidden md:block" aria-label="Predictions, candidates, poses, decisions">
        <svg viewBox="0 0 1000 150" className="w-full" role="img" aria-hidden="true">
          <path data-mline d="M60 50 H940" fill="none" stroke="#0a1016" strokeWidth="2" strokeLinecap="round" />
          {NODES.map((n, i) => {
            const cx = 60 + i * (880 / 3);
            return (
              <g key={n.label}>
                <circle data-mnode cx={cx} cy="50" r="11" fill="#f3f5f7" stroke="#0a1016" strokeWidth="2.5" />
                <text data-mlabel x={cx} y="96" textAnchor={i === 0 ? 'start' : i === 3 ? 'end' : 'middle'} dx={i === 0 ? -50 : i === 3 ? 50 : 0} fontFamily="Newsreader, serif" fontSize="26" fill="#0a1016">{n.label}</text>
                <text data-mlabel x={cx} y="122" textAnchor={i === 0 ? 'start' : i === 3 ? 'end' : 'middle'} dx={i === 0 ? -50 : i === 3 ? 50 : 0} fontFamily="Geist, sans-serif" fontSize="14" fill="#74808b">{n.sub}</text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
