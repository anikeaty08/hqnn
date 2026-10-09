'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';

export default function MoleculeLineArt({ className = '', delay = 0.1 }) {
  const root = useRef(null);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      const bonds = gsap.utils.toArray('[data-bond]');
      bonds.forEach((bond) => {
        const length = bond.getTotalLength();
        gsap.set(bond, {
          strokeDasharray: length,
          strokeDashoffset: length,
          x: gsap.utils.random(-75, 75),
          y: gsap.utils.random(-55, 55),
          rotate: gsap.utils.random(-12, 12),
          opacity: 0,
          transformOrigin: '50% 50%',
        });
      });

      gsap.timeline({ delay })
        .to(bonds, {
          x: 0,
          y: 0,
          rotate: 0,
          opacity: 1,
          strokeDashoffset: 0,
          duration: 1.35,
          ease: 'expo.inOut',
          stagger: { each: 0.035, from: 'random' },
        })
        .from('[data-atom]', {
          y: 10,
          opacity: 0,
          duration: 0.55,
          ease: 'power3.out',
          stagger: 0.07,
        }, '-=0.38')
        .from('[data-site]', {
          scaleX: 0,
          opacity: 0,
          duration: 0.7,
          ease: 'expo.out',
          transformOrigin: '0% 50%',
        }, '-=0.3');
    }, root);
    return () => ctx.revert();
  }, [delay]);

  return (
    <svg ref={root} viewBox="0 0 720 560" role="img" aria-label="Animated molecular bond structure" className={`overflow-visible ${className}`}>
      <g fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
        <path data-bond d="M250 200 330 150" />
        <path data-bond d="M330 150 410 200" />
        <path data-bond d="M410 200 410 290" />
        <path data-bond d="M410 290 330 340" />
        <path data-bond d="M330 340 250 290" />
        <path data-bond d="M250 290 250 200" />
        <path data-bond d="M410 200 490 150" />
        <path data-bond d="M490 150 570 200" />
        <path data-bond d="M570 200 570 290" />
        <path data-bond d="M570 290 490 340" />
        <path data-bond d="M490 340 410 290" />

        <path data-bond d="M269 211 331 172" strokeWidth="2" opacity=".52" />
        <path data-bond d="M392 211 392 279" strokeWidth="2" opacity=".52" />
        <path data-bond d="M269 280 330 318" strokeWidth="2" opacity=".52" />
        <path data-bond d="M431 210 490 172" strokeWidth="2" opacity=".52" />
        <path data-bond d="M552 211 552 279" strokeWidth="2" opacity=".52" />
        <path data-bond d="M431 280 490 318" strokeWidth="2" opacity=".52" />

        <path data-bond d="M250 200 180 154 112 190" />
        <path data-bond d="M250 290 174 335 120 304" />
        <path data-bond d="M490 150 505 74 563 42" />
        <path data-bond d="M570 290 636 332" />
        <path data-bond d="M490 340 506 430 440 488" />
        <path data-bond d="M506 430 580 472" />
      </g>

      <g data-atom fill="currentColor" fontFamily="Geist, sans-serif" fontSize="24" fontWeight="600">
        <text x="82" y="198">O</text>
        <text x="87" y="313">N</text>
        <text x="552" y="24">O</text>
        <text x="644" y="341">F</text>
        <text x="590" y="481">O</text>
      </g>

      <g data-site>
        <path d="M440 488h86" stroke="#e8322b" strokeWidth="4" strokeLinecap="round" />
        <text x="538" y="495" fill="#e8322b" fontFamily="Geist, sans-serif" fontSize="18" fontWeight="600">active site</text>
      </g>
    </svg>
  );
}
