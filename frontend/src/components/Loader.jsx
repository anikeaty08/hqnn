'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { DotWord } from './Logo';

export default function Loader({ onComplete }) {
  const root = useRef(null);
  const count = useRef(null);
  const [done, setDone] = useState(false);

  useLayoutEffect(() => {
    if (done) return;
    document.body.style.overflow = 'hidden';
    const counter = { v: 0 };
    const ctx = gsap.context(() => {
      gsap
        .timeline({
          onComplete: () => {
            document.body.style.overflow = '';
            setDone(true);
            onComplete?.();
          },
        })
        .to(counter, {
          v: 100,
          duration: 1.2,
          ease: 'power2.inOut',
          onUpdate: () => {
            if (count.current) {
              count.current.textContent = String(Math.round(counter.v)).padStart(3, '0');
            }
          },
        })
        .to('[data-loader-inner]', { y: -30, opacity: 0, duration: 0.4, ease: 'power2.in' })
        .to(root.current, { clipPath: 'inset(0 0 100% 0)', duration: 0.9, ease: 'expo.inOut' }, '-=0.15');
    }, root);

    return () => ctx.revert();
  }, [done, onComplete]);

  if (done) return null;

  return (
    <div
      ref={root}
      className="fixed inset-0 z-[300] flex items-center justify-center bg-paper [clip-path:inset(0_0_0%_0)]"
      aria-hidden="true"
    >
      <div data-loader-inner className="flex w-full max-w-[760px] flex-col items-center gap-6 px-8 text-ink">
        <DotWord text="EB" className="h-14 sm:h-16" />
        <DotWord text="ENTANGLEBIO" className="h-4 sm:h-5" />
        <span className="caption tabular-nums text-taupe font-mono text-sm">
          <span ref={count}>000</span>
        </span>
      </div>
    </div>
  );
}
