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

  const scramble = () => {
    if (!ref.current) return;
    const dots = ref.current.querySelectorAll('[data-logo-dot]');
    gsap.killTweensOf(dots);
    gsap.timeline()
      .to(dots, {
        x: () => gsap.utils.random(-46, 46),
        y: () => gsap.utils.random(-30, 30),
        scale: () => gsap.utils.random(0.4, 1.6),
        duration: 0.32,
        ease: 'power3.out',
        stagger: { each: 0.002, from: 'random' },
      })
      .to(dots, { x: 0, y: 0, scale: 1, duration: 1.1, ease: 'elastic.out(1, .45)', stagger: { each: 0.003, from: 'random' } });
  };

  const gather = () => {
    if (!ref.current) return;
    const dots = ref.current.querySelectorAll('[data-logo-dot]');
    if (gsap.isTweening(dots[0])) return;
    gsap.timeline()
      .to(dots, { x: () => gsap.utils.random(-5, 5), y: () => gsap.utils.random(-4, 4), duration: 0.16, stagger: { each: 0.0015, from: 'random' } })
      .to(dots, { x: 0, y: 0, duration: 0.72, ease: 'elastic.out(1, .5)', stagger: { each: 0.0025, from: 'random' } });
  };

  return (
    <svg ref={ref} viewBox={`0 0 ${(cols + 1) * STEP} ${5 * STEP}`} role="img" aria-label={text} onPointerEnter={gather} onClick={scramble} className={`w-auto overflow-visible ${className}`}>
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

// The glyph as dots: a benzene ring, its aromatic circle, one bond and an atom, over faint noise.
const GLYPH = (() => {
  const cx = 19;
  const cy = 21;
  const R = 13.5;
  const lit = [];
  const vert = Array.from({ length: 6 }, (_, i) => {
    const a = ((-90 + i * 60) * Math.PI) / 180;
    return [cx + R * Math.cos(a), cy + R * Math.sin(a)];
  });
  vert.forEach(([x1, y1], i) => {
    const [x2, y2] = vert[(i + 1) % 6];
    for (let k = 0; k < 3; k++) lit.push({ x: x1 + ((x2 - x1) * k) / 3, y: y1 + ((y2 - y1) * k) / 3, r: k === 0 ? 1.75 : 1.45, o: 1 });
  });
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * Math.PI * 2;
    lit.push({ x: cx + 6.2 * Math.cos(a), y: cy + 6.2 * Math.sin(a), r: 0.95, o: 0.5 });
  }
  const [bx, by] = vert[1];
  const node = { x: 43, y: 7 };
  for (let k = 1; k < 4; k++) lit.push({ x: bx + ((node.x - bx) * k) / 4, y: by + ((node.y - by) * k) / 4, r: 1.35, o: 1 });
  lit.push({ x: node.x, y: node.y, r: 3.1, o: 1 });
  const noise = [];
  for (let y = 1.5; y <= 39; y += 4.6) {
    for (let x = 1.5; x <= 47; x += 4.6) {
      if (lit.every((d) => Math.hypot(d.x - x, d.y - y) > 2.8)) noise.push({ x, y, r: 0.6, o: 0.2 });
    }
  }
  return { lit, noise };
})();

export function MoleculeGlyph({ tone = 'dark', className = '', intro = true }) {
  const root = useRef(null);
  const color = tone === 'dark' ? 'text-ink' : 'text-paper';

  useEffect(() => {
    if (!intro || !root.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-glyph-dot]', {
        x: () => gsap.utils.random(-10, 10),
        y: () => gsap.utils.random(-8, 8),
        scale: 0,
        opacity: 0,
        transformOrigin: '50% 50%',
        duration: 0.7,
        ease: 'back.out(2.2)',
        stagger: { each: 0.008, from: 'random' },
      });
    }, root);
    return () => ctx.revert();
  }, [intro]);

  const dots = () => root.current?.querySelectorAll('[data-glyph-dot]') || [];
  const gather = () => {
    const d = dots();
    if (!d.length || gsap.isTweening(d[0])) return;
    gsap.timeline()
      .to(d, { x: () => gsap.utils.random(-2.5, 2.5), y: () => gsap.utils.random(-2, 2), duration: 0.16, stagger: { each: 0.003, from: 'random' } })
      .to(d, { x: 0, y: 0, duration: 0.7, ease: 'elastic.out(1, .5)', stagger: { each: 0.004, from: 'random' } });
  };
  const scramble = () => {
    const d = dots();
    gsap.killTweensOf(d);
    gsap.timeline()
      .to(d, { x: () => gsap.utils.random(-18, 18), y: () => gsap.utils.random(-14, 14), scale: () => gsap.utils.random(0.4, 1.6), transformOrigin: '50% 50%', duration: 0.3, ease: 'power3.out', stagger: { each: 0.003, from: 'random' } })
      .to(d, { x: 0, y: 0, scale: 1, duration: 1.1, ease: 'elastic.out(1, .45)', stagger: { each: 0.004, from: 'random' } });
  };

  return (
    <svg ref={root} viewBox="0 0 48 40" aria-hidden="true" onPointerEnter={gather} onClick={scramble} className={`overflow-visible ${color} ${className}`}>
      {GLYPH.noise.map((d, i) => <circle key={`n${i}`} data-glyph-dot cx={d.x} cy={d.y} r={d.r} opacity={d.o} fill="currentColor" />)}
      {GLYPH.lit.map((d, i) => <circle key={`l${i}`} data-glyph-dot cx={d.x} cy={d.y} r={d.r} opacity={d.o} fill="currentColor" />)}
    </svg>
  );
}

export function Wordmark({ tone = 'dark', className = '', large = false, compact = false }) {
  return (
    <span className={`inline-flex items-center gap-3 ${className}`}>
      <MoleculeGlyph tone={tone} className={large ? 'h-[clamp(2.7rem,7.5vw,7.5rem)] w-auto shrink-0' : compact ? 'h-[26px] w-auto' : 'h-[30px] w-auto'} />
      <DotWord tone={tone} className={large ? 'h-[clamp(2.25rem,6vw,6rem)]' : compact ? 'h-[11px]' : 'h-[16px] lg:h-[18px]'} />
    </span>
  );
}

const R_LIT = 3.1;
const R_NOISE = 1.3;

/** Footer wordmark: decodes letter by letter when it scrolls in or is clicked; dots lean away from the pointer. */
export function DotWordPlay({ text = 'ENTANGLEBIO', muteFrom = 8, className = '' }) {
  const ref = useRef(null);
  const { letters, cols } = dotLayout(text);
  const width = (cols + 1) * STEP;

  useEffect(() => {
    const svg = ref.current.querySelector('svg');
    const stop = svg.querySelector('[data-stop]');
    const cells = [...svg.querySelectorAll('[data-cell]')].map((el) => ({
      el,
      x: +el.getAttribute('cx'),
      y: +el.getAttribute('cy'),
      on: el.dataset.on === '1',
      li: +el.dataset.li,
      dx: 0,
      dy: 0,
      s: 0,
    }));
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let decoding = null;
    const setCell = (c, on, duration) =>
      gsap.to(c.el, { attr: { r: on ? R_LIT : R_NOISE }, opacity: on ? 1 : 0.2, duration, ease: 'power2.out', overwrite: 'auto' });
    const decode = () => {
      if (decoding?.isActive()) return;
      const tl = gsap.timeline();
      letters.forEach((_, li) => {
        const own = cells.filter((c) => c.li === li);
        const frames = reduced ? 0 : 5 + li;
        const start = li * 0.05;
        for (let f = 0; f < frames; f++) tl.call(() => own.forEach((c) => setCell(c, Math.random() < 0.45, 0.06)), null, start + f * 0.07);
        tl.call(() => own.forEach((c) => setCell(c, c.on, 0.3)), null, start + frames * 0.07);
      });
      tl.fromTo(stop, { scale: 0, transformOrigin: '50% 50%' }, { scale: 1, duration: 0.9, ease: 'elastic.out(1, 0.4)' }, '>-0.05');
      decoding = tl;
    };

    const RADIUS = 30;
    const PUSH = 11;
    let px = -1e4;
    let py = -1e4;
    let active = false;
    let raf = 0;
    const tick = () => {
      let moving = false;
      for (const c of cells) {
        let tx = 0;
        let ty = 0;
        let ts = 0;
        if (active) {
          const ddx = c.x - px;
          const ddy = c.y - py;
          const d = Math.hypot(ddx, ddy);
          if (d < RADIUS) {
            const k = 1 - d / RADIUS;
            const inv = d > 0.001 ? 1 / d : 0;
            tx = ddx * inv * PUSH * k * k;
            ty = ddy * inv * PUSH * k * k;
            ts = k;
          }
        }
        c.dx += (tx - c.dx) * 0.18;
        c.dy += (ty - c.dy) * 0.18;
        c.s += (ts - c.s) * 0.18;
        if (Math.abs(c.dx) + Math.abs(c.dy) + Math.abs(c.s) > 0.02) moving = true;
        const sc = 1 + c.s * 0.9;
        c.el.setAttribute('transform', `translate(${(c.x + c.dx).toFixed(2)} ${(c.y + c.dy).toFixed(2)}) scale(${sc.toFixed(3)}) translate(${-c.x} ${-c.y})`);
      }
      raf = moving || active ? requestAnimationFrame(tick) : 0;
    };
    const toLocal = (e) => {
      const pt = svg.createSVGPoint();
      pt.x = e.clientX;
      pt.y = e.clientY;
      return pt.matrixTransform(svg.getScreenCTM().inverse());
    };
    const onMove = (e) => {
      const p = toLocal(e);
      px = p.x;
      py = p.y;
      active = true;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const onLeave = () => {
      active = false;
      if (!raf) raf = requestAnimationFrame(tick);
    };

    const host = ref.current;
    if (!reduced) {
      host.addEventListener('pointermove', onMove);
      host.addEventListener('pointerleave', onLeave);
    }
    host.addEventListener('click', decode);

    let st = null;
    if (!reduced) {
      import('gsap/ScrollTrigger').then(({ ScrollTrigger }) => {
        gsap.registerPlugin(ScrollTrigger);
        st = ScrollTrigger.create({
          trigger: host,
          start: 'top bottom-=40',
          once: true,
          onEnter: () => {
            cells.forEach((c) => gsap.set(c.el, { attr: { r: R_NOISE }, opacity: 0.2 }));
            gsap.set(stop, { scale: 0, transformOrigin: '50% 50%' });
            decode();
          },
        });
      });
    }

    return () => {
      cancelAnimationFrame(raf);
      host.removeEventListener('pointermove', onMove);
      host.removeEventListener('pointerleave', onLeave);
      host.removeEventListener('click', decode);
      st?.kill();
      decoding?.kill();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  return (
    <button ref={ref} type="button" aria-label="EntangleBio. Click to decode the wordmark" className={`group block w-full cursor-pointer touch-pan-y text-left ${className}`}>
      <svg viewBox={`-4 -4 ${width + 8} ${5 * STEP + 8}`} aria-hidden="true" className="h-auto w-full overflow-visible">
        {letters.map(({ rows, x0 }, li) => (
          <g key={li} className={li >= muteFrom ? 'text-taupe' : 'text-paper'}>
            {rows.flatMap((row, y) =>
              [...row].map((c, x) => {
                const on = c === 'X';
                return (
                  <circle
                    key={`${x}${y}`}
                    data-cell
                    data-on={on ? '1' : '0'}
                    data-li={li}
                    cx={(x0 + x) * STEP + STEP / 2}
                    cy={y * STEP + STEP / 2}
                    r={on ? R_LIT : R_NOISE}
                    opacity={on ? 1 : 0.2}
                    fill="currentColor"
                  />
                );
              }),
            )}
          </g>
        ))}
        <circle data-stop className="text-stone" cx={cols * STEP + STEP / 2} cy={4 * STEP + STEP / 2} r={R_LIT + 0.9} fill="currentColor" />
      </svg>
    </button>
  );
}
