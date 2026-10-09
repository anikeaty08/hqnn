'use client';

import React, { useEffect, useRef } from 'react';
import gsap from 'gsap';

const STEP = 8;
const FONT = {
  E: ['XXXX', 'X...', 'XXX.', 'X...', 'XXXX'],
  N: ['X..X', 'XX.X', 'X.XX', 'X..X', 'X..X'],
  T: ['XXXXX', '..X..', '..X..', '..X..', '..X..'],
  A: ['.XX.', 'X..X', 'XXXX', 'X..X', 'X..X'],
  G: ['.XXX', 'X...', 'X.XX', 'X..X', '.XXX'],
  L: ['X...', 'X...', 'X...', 'X...', 'XXXX'],
  B: ['XXX.', 'X..X', 'XXX.', 'X..X', 'XXX.'],
  I: ['XXX', '.X.', '.X.', '.X.', 'XXX'],
  O: ['.XX.', 'X..X', 'X..X', 'X..X', '.XX.'],
};

function dotLayout(text) {
  const letters = [];
  let col = 0;
  for (const ch of text) {
    const rows = FONT[ch] || FONT.O;
    letters.push({ rows, x0: col });
    col += rows[0].length + 1;
  }
  return { letters, cols: col };
}

export function DotWord({ text = 'ENTANGLEBIO', tone = 'dark', intro = true, className = 'h-5' }) {
  const ref = useRef(null);
  const { letters, cols } = dotLayout(text);
  const main = tone === 'dark' ? 'text-ink' : 'text-paper';

  useEffect(() => {
    if (!intro || !ref.current) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-logo-dot]', {
        x: () => gsap.utils.random(-16, 16),
        y: () => gsap.utils.random(-12, 12),
        scale: 0,
        opacity: 0,
        duration: 0.72,
        ease: 'back.out(2.2)',
        stagger: { each: 0.007, from: 'random' },
      });
    }, ref);
    return () => ctx.revert();
  }, [intro]);

  const gather = () => {
    if (!ref.current) return;
    const dots = ref.current.querySelectorAll('[data-logo-dot]');
    gsap.timeline()
      .to(dots, { x: () => gsap.utils.random(-5, 5), y: () => gsap.utils.random(-4, 4), duration: 0.16, stagger: { each: 0.0015, from: 'random' } })
      .to(dots, { x: 0, y: 0, duration: 0.72, ease: 'elastic.out(1, .5)', stagger: { each: 0.0025, from: 'random' } });
  };

  return (
    <svg ref={ref} viewBox={`0 0 ${(cols + 1) * STEP} ${5 * STEP}`} role="img" aria-label={text} onPointerEnter={gather} className={`w-auto overflow-visible ${className}`}>
      {letters.map(({ rows, x0 }, letterIndex) => (
        <g key={letterIndex}>
          {rows.flatMap((row, y) => [...row].map((value, x) => {
            const lit = value === 'X';
            const accent = lit && ((letterIndex + x * 2 + y * 3) % 11 === 0 || (letterIndex * 3 + x + y) % 17 === 2);
            const noiseAccent = !lit && (letterIndex * 5 + x * 3 + y) % 23 === 4;
            return (
              <circle
                key={`${x}-${y}`}
                data-logo-dot
                cx={(x0 + x) * STEP + STEP / 2}
                cy={y * STEP + STEP / 2}
                r={lit ? '3.05' : '1.25'}
                fill="currentColor"
                opacity={lit ? 1 : noiseAccent ? 0.48 : 0.2}
                className={accent || noiseAccent ? 'text-entangle' : main}
              />
            );
          }))}
        </g>
      ))}
    </svg>
  );
}

export function MoleculeGlyph({ tone = 'dark', className = '' }) {
  const root = useRef(null);
  const color = tone === 'dark' ? 'text-ink' : 'text-paper';

  const move = (event) => {
    const svg = root.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width - 0.5;
    const y = (event.clientY - rect.top) / rect.height - 0.5;
    gsap.to(svg.querySelector('[data-glyph-core]'), {
      x: x * 3,
      y: y * 3,
      rotate: x * 3,
      duration: 0.45,
      ease: 'power3.out',
      transformOrigin: '50% 50%',
    });
  };

  const reset = () => {
    const core = root.current?.querySelector('[data-glyph-core]');
    if (core) gsap.to(core, { x: 0, y: 0, rotate: 0, duration: 0.7, ease: 'expo.out' });
  };

  return (
    <svg
      ref={root}
      viewBox="0 0 52 40"
      aria-hidden="true"
      onPointerMove={move}
      onPointerLeave={reset}
      className={`overflow-visible ${color} ${className}`}
    >
      <g data-glyph-core fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round">
        <path d="M8 20 17 5h18l9 15-9 15H17Z" />
        <path d="m11.5 20 7-11.5h13" opacity=".42" />
        <path d="m40.5 20-7 11.5h-13" opacity=".42" />
        <path d="M44 20h6" stroke="#e8322b" />
      </g>
    </svg>
  );
}

export function Wordmark({ tone = 'dark', className = '', large = false }) {
  return (
    <span className={`inline-flex items-center gap-3 ${className}`}>
      <MoleculeGlyph tone={tone} className={large ? 'h-[clamp(2.7rem,7.5vw,7.5rem)] w-auto' : 'h-7 w-auto'} />
      <DotWord tone={tone} className={large ? 'h-[clamp(2.25rem,6vw,6rem)]' : 'h-[17px] lg:h-[19px]'} />
    </span>
  );
}
