'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import { DrawSVGPlugin } from 'gsap/DrawSVGPlugin';
import { MotionPathPlugin } from 'gsap/MotionPathPlugin';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin, MotionPathPlugin);

const INK = '#0a1016';
const TAUPE = '#74808b';
const STONE = '#b4bdc6';
const SAND = '#e3e7eb';
const PAPER = '#f3f5f7';

// ── Three small illustrations. They are schematic, not real results, and say so. ─────────────

function PredictArt() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A molecule report with a confidence gauge and endpoint bars (illustrative).">
      <rect data-frame x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} strokeWidth="1.5" />
      <text x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>MOLECULE REPORT</text>
      <circle cx="104" cy="140" r="52" fill="none" stroke={SAND} strokeWidth="12" />
      <circle data-art="gauge" cx="104" cy="140" r="52" fill="none" stroke={INK} strokeWidth="12" strokeLinecap="round" transform="rotate(-90 104 140)" strokeDasharray="327" strokeDashoffset="327" />
      <text data-art="pct" x="104" y="150" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="30" fill={INK}>0%</text>
      <path data-art="orbitpath" d="M 104 78 a 62 62 0 1 1 0 124 a 62 62 0 1 1 0 -124" fill="none" stroke="none" />
      <circle data-art="orbit" r="5" cx="0" cy="0" fill={INK} opacity="0" />
      <text x="104" y="222" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11" fill={TAUPE}>confidence</text>
      {[['hERG', 0.34], ['Solubility', 0.72], ['BBB', 0.55], ['CYP3A4', 0.2]].map(([n, v], i) => (
        <g key={n} transform={`translate(196 ${78 + i * 40})`}>
          <text y="-8" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>{n}</text>
          <rect width="176" height="8" rx="4" fill={SAND} />
          <rect data-art="bar" data-w={176 * v} width="0" height="8" rx="4" fill={i === 1 ? INK : TAUPE} />
        </g>
      ))}
      <g data-art="chip" opacity="0">
        <rect x="36" y="244" width="176" height="42" rx="21" fill={PAPER} stroke={STONE} />
        <text x="124" y="270" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12" fill={INK}>nearest approved drug</text>
      </g>
      <text x="394" y="304" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="9.5" fill={STONE}>illustrative</text>
    </svg>
  );
}

function ConstrainArt() {
  const rules = [
    ['Molecular weight', '≤ 500', true],
    ['LogP', '≤ 5', true],
    ['TPSA', '≤ 90', false],
    ['H-bond donors', '≤ 5', true],
  ];
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="Rules each marked pass or fail, with a reason for the one that fails (illustrative).">
      <rect data-frame x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} strokeWidth="1.5" />
      <text x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>CONSTRAINT SET</text>
      {rules.map(([n, lim, ok], i) => (
        <g key={n} data-art="rule" opacity="0" transform={`translate(36 ${70 + i * 52})`}>
          <rect width="348" height="40" rx="12" fill={ok ? PAPER : '#fff'} stroke={ok ? SAND : INK} strokeWidth={ok ? 1 : 1.5} />
          <text x="16" y="25" fontFamily="Geist, sans-serif" fontSize="13" fill={INK}>{n}</text>
          <text x="196" y="25" fontFamily="JetBrains Mono, monospace" fontSize="12" fill={TAUPE}>{lim}</text>
          <circle cx="318" cy="20" r="11" fill={ok ? INK : '#fff'} stroke={INK} strokeWidth="1.5" />
          {ok
            ? <path d="M312 20 l4 4 l8 -9" fill="none" stroke={PAPER} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            : <path d="M313 15 l10 10 M323 15 l-10 10" fill="none" stroke={INK} strokeWidth="2" strokeLinecap="round" />}
        </g>
      ))}
      <rect data-art="scan" x="36" y="70" width="348" height="2" rx="1" fill={INK} opacity="0" />
      <g data-art="reason" opacity="0">
        <text x="36" y="296" fontFamily="Geist, sans-serif" fontSize="12" fill={INK}>Fails: polar surface area is too high for the target.</text>
      </g>
      <text x="394" y="304" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="9.5" fill={STONE}>illustrative</text>
    </svg>
  );
}

function CompareArt() {
  const rows = [['Endpoint A', 0.74, 0.68], ['Endpoint B', 0.58, 0.61], ['Endpoint C', 0.83, 0.79]];
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="The same three endpoints scored by the hybrid quantum model and its classical twin, side by side (illustrative).">
      <rect data-frame x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} strokeWidth="1.5" />
      <text x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>SIDE BY SIDE</text>
      <g transform="translate(36 70)">
        <rect width="10" height="10" rx="3" fill={INK} /><text x="18" y="9" fontFamily="Geist, sans-serif" fontSize="11.5" fill={INK}>Hybrid quantum</text>
        <rect x="140" width="10" height="10" rx="3" fill={TAUPE} /><text x="158" y="9" fontFamily="Geist, sans-serif" fontSize="11.5" fill={INK}>Classical twin</text>
      </g>
      {rows.map(([n, a, b], i) => (
        <g key={n} transform={`translate(36 ${112 + i * 66})`}>
          <text y="-6" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>{n}</text>
          <rect y="2" width="340" height="9" rx="4.5" fill={SAND} />
          <rect data-art="barq" data-w={340 * a} y="2" width="0" height="9" rx="4.5" fill={INK} />
          <rect y="18" width="340" height="9" rx="4.5" fill={SAND} />
          <rect data-art="barc" data-w={340 * b} y="18" width="0" height="9" rx="4.5" fill={TAUPE} />
        </g>
      ))}
      <text x="394" y="304" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="9.5" fill={STONE}>illustrative</text>
    </svg>
  );
}

const ART = [PredictArt, ConstrainArt, CompareArt];

const PILLARS = [
  {
    title: 'Predict',
    body: 'Paste a SMILES string or search a drug by name. The Molecule Report puts predictions, confidence, exact RDKit values, measured evidence, and the nearest approved drugs on one page.',
    tags: ['240 endpoints', 'Confidence on each', 'Exact RDKit values'],
    tone: 'bg-card text-ink', muted: 'text-ink/70', panel: 'bg-paper',
  },
  {
    title: 'Constrain',
    body: 'Say what good looks like. Hard limits and soft preferences live in one reusable constraint set, and every failed rule comes back with a plain-language reason.',
    tags: ['Hard and soft rules', 'Reusable sets', 'Reasons, not scores'],
    tone: 'bg-ink text-paper', muted: 'text-paper/70', panel: 'bg-paper',
  },
  {
    title: 'Compare',
    body: 'Every prediction can run on the hybrid quantum model, a classical baseline, or both side by side, so the research question stays at the centre of each decision.',
    tags: ['Quantum or classical', 'Both at once', 'Same data, same split'],
    tone: 'bg-sand text-ink', muted: 'text-ink/70', panel: 'bg-card',
  },
];

/** Plays one card when it is mostly on screen: masked line reveals (SplitText), a 3D character flip on
 * the title, the frame drawn in (DrawSVG), then the illustration itself. */
function playCard(card) {
  const q = (sel) => card.querySelectorAll(sel);
  const tl = gsap.timeline({ defaults: { ease: 'expo.out' } });

  // Title: characters flip up out of a mask. Body: lines slide up out of a mask, then the split is undone.
  const title = card.querySelector('[data-ptitle]');
  const body = card.querySelector('[data-pbody]');
  gsap.set([title, body], { autoAlpha: 1 });
  const ts = SplitText.create(title, { type: 'chars', charsClass: 'pchar' });
  const bs = SplitText.create(body, { type: 'lines', mask: 'lines' });
  card._split = ts;
  tl.from(ts.chars, { yPercent: 110, rotationX: -80, opacity: 0, transformOrigin: '50% 100%', duration: 1.1, stagger: 0.035 }, 0)
    .from(bs.lines, { yPercent: 105, duration: 1, stagger: 0.09, onComplete: () => bs.revert() }, 0.15)
    .from(q('[data-ptag]'), { y: 18, opacity: 0, scale: 0.85, duration: 0.8, stagger: 0.07, ease: 'back.out(2)' }, 0.5);

  // Frame: the card's illustration outline draws itself in.
  tl.from(q('[data-frame]'), { drawSVG: 0, duration: 1.3, ease: 'power2.inOut' }, 0.1);

  // Predict: the gauge fills while its percentage counts up; a dot orbits the ring.
  const pct = card.querySelector('[data-art="pct"]');
  if (pct) {
    const n = { v: 0 };
    tl.to(card.querySelector('[data-art="gauge"]'), { strokeDashoffset: 327 * 0.22, duration: 1.6 }, 0.5)
      .to(n, { v: 78, duration: 1.6, ease: 'power3.out', onUpdate: () => { pct.textContent = `${Math.round(n.v)}%`; } }, 0.5);
    const dot = card.querySelector('[data-art="orbit"]');
    const path = card.querySelector('[data-art="orbitpath"]');
    if (dot && path) {
      tl.set(dot, { opacity: 1 }, 0.9).to(dot, {
        duration: 5, ease: 'none', repeat: -1,
        motionPath: { path, align: path, alignOrigin: [0.5, 0.5] },
      }, 0.9);
    }
  }
  q('[data-art="bar"],[data-art="barq"]').forEach((el, i) => tl.to(el, { attr: { width: +el.dataset.w }, duration: 1.3 }, 0.7 + i * 0.12));
  q('[data-art="barc"]').forEach((el, i) => tl.to(el, { attr: { width: +el.dataset.w }, duration: 1.3 }, 1.0 + i * 0.12));
  tl.to(q('[data-art="chip"]'), { opacity: 1, duration: 0.7 }, 1.3);

  // Constrain: rules pop in one after another, a scan line sweeps them, the failing reason appears.
  tl.fromTo(q('[data-art="rule"]'), { opacity: 0, x: -24 }, { opacity: 1, x: 0, duration: 0.7, stagger: 0.16, ease: 'back.out(1.6)' }, 0.5);
  const scan = card.querySelector('[data-art="scan"]');
  if (scan) {
    tl.set(scan, { opacity: 0.35 }, 1.4).fromTo(scan, { y: 0 }, { y: 188, duration: 1.8, ease: 'power1.inOut', repeat: -1, yoyo: true }, 1.4);
  }
  tl.to(q('[data-art="reason"]'), { opacity: 1, duration: 0.7 }, 1.6);
  return tl;
}

function showCardInstantly(card) {
  card.querySelectorAll('[data-art="gauge"]').forEach((el) => { el.style.strokeDashoffset = 327 * 0.22; });
  card.querySelectorAll('[data-art="pct"]').forEach((el) => { el.textContent = '78%'; });
  card.querySelectorAll('[data-w]').forEach((el) => el.setAttribute('width', el.dataset.w));
  card.querySelectorAll('[data-art="chip"],[data-art="rule"],[data-art="reason"]').forEach((el) => el.setAttribute('opacity', '1'));
  card.querySelectorAll('[data-ptitle],[data-pbody]').forEach((el) => { el.style.visibility = 'visible'; el.style.opacity = '1'; });
}

/** Mouse tilt with a moving glare on the illustration panel (quickTo keeps it smooth). */
function bindTilt(panel) {
  const glare = panel.querySelector('[data-glare]');
  gsap.set(panel, { transformPerspective: 900, transformOrigin: '50% 50%' });
  const rx = gsap.quickTo(panel, 'rotationX', { duration: 0.6, ease: 'power3.out' });
  const ry = gsap.quickTo(panel, 'rotationY', { duration: 0.6, ease: 'power3.out' });
  const onMove = (e) => {
    const r = panel.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width;
    const py = (e.clientY - r.top) / r.height;
    ry((px - 0.5) * 12);
    rx((0.5 - py) * 10);
    if (glare) { glare.style.setProperty('--gx', `${px * 100}%`); glare.style.setProperty('--gy', `${py * 100}%`); gsap.to(glare, { opacity: 1, duration: 0.3, overwrite: true }); }
  };
  const onLeave = () => { rx(0); ry(0); if (glare) gsap.to(glare, { opacity: 0, duration: 0.6 }); };
  panel.addEventListener('pointermove', onMove);
  panel.addEventListener('pointerleave', onLeave);
  return () => { panel.removeEventListener('pointermove', onMove); panel.removeEventListener('pointerleave', onLeave); };
}

/** Tags drift toward the pointer, then spring back. */
function bindMagnet(tag) {
  const x = gsap.quickTo(tag, 'x', { duration: 0.5, ease: 'power3.out' });
  const y = gsap.quickTo(tag, 'y', { duration: 0.5, ease: 'power3.out' });
  const onMove = (e) => {
    const r = tag.getBoundingClientRect();
    x((e.clientX - (r.left + r.width / 2)) * 0.35);
    y((e.clientY - (r.top + r.height / 2)) * 0.5);
  };
  const onLeave = () => { gsap.to(tag, { x: 0, y: 0, duration: 0.8, ease: 'elastic.out(1, 0.45)', overwrite: true }); };
  tag.addEventListener('pointermove', onMove);
  tag.addEventListener('pointerleave', onLeave);
  return () => { tag.removeEventListener('pointermove', onMove); tag.removeEventListener('pointerleave', onLeave); };
}

/** The title's letters ripple when the pointer crosses it. */
function bindWave(title) {
  const onEnter = () => {
    const chars = title.querySelectorAll('.pchar');
    if (!chars.length) return;
    gsap.fromTo(chars, { yPercent: 0 }, { yPercent: -14, duration: 0.28, ease: 'power2.out', stagger: { each: 0.03, yoyo: true, repeat: 1 }, overwrite: 'auto' });
  };
  title.addEventListener('pointerenter', onEnter);
  return () => title.removeEventListener('pointerenter', onEnter);
}

export default function Pillars() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const cards = gsap.utils.toArray('[data-pcard]', root.current);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      cards.forEach(showCardInstantly);
      return undefined;
    }
    const cleanups = [];
    const mm = gsap.matchMedia(root);

    // Hide the copy until its card plays, so the reveal starts from nothing rather than from a flash.
    gsap.set(root.current.querySelectorAll('[data-ptitle],[data-pbody]'), { autoAlpha: 0 });

    mm.add('(min-width: 0px)', () => {
      cards.forEach((card) => {
        ScrollTrigger.create({ trigger: card, start: 'top 72%', once: true, onEnter: () => playCard(card) });
        const title = card.querySelector('[data-ptitle]');
        if (title) cleanups.push(bindWave(title));
      });
    });

    // Fine pointers only: tilt, glare and magnetic tags.
    mm.add('(hover: hover) and (pointer: fine)', () => {
      cards.forEach((card) => {
        const panel = card.querySelector('[data-ppanel]');
        if (panel) cleanups.push(bindTilt(panel));
        card.querySelectorAll('[data-ptag]').forEach((t) => cleanups.push(bindMagnet(t)));
      });
    });

    // Desktop: the cards stack (each recedes and dims as the next arrives) and the illustration drifts
    // against the text, so the card has depth while you scroll.
    mm.add('(min-width: 1024px)', () => {
      cards.forEach((card, i) => {
        gsap.set(card, { transformOrigin: '50% 0%' });
        const art = card.querySelector('[data-pwrap]');
        if (art) gsap.fromTo(art, { yPercent: 7 }, { yPercent: -7, ease: 'none', scrollTrigger: { trigger: card, start: 'top bottom', end: 'bottom top', scrub: 0.8 } });
        if (i === cards.length - 1) return;
        const next = cards[i + 1];
        const dim = card.querySelector('[data-pdim]');
        const st = { trigger: next, start: 'top 80%', end: 'top 20%', scrub: true };
        gsap.to(card, { scale: 0.93, ease: 'none', scrollTrigger: st });
        gsap.to(dim, { opacity: 0.22, ease: 'none', scrollTrigger: st });
      });
    });

    // Mobile: each card rises into place.
    mm.add('(max-width: 1023px)', () => {
      cards.forEach((card) => gsap.from(card, {
        y: 70, opacity: 0, duration: 1.1, ease: 'expo.out', immediateRender: false,
        scrollTrigger: { trigger: card, start: 'top 90%', once: true },
      }));
    });

    return () => { cleanups.forEach((fn) => fn()); mm.revert(); };
  }, []);

  return (
    <ol ref={root} className="mt-24 space-y-6 lg:mt-32 lg:space-y-[14vh]">
      {PILLARS.map((p, i) => {
        const Art = ART[i];
        return (
          <li
            key={p.title}
            data-pcard
            style={{ top: `calc(84px + ${i * 22}px)` }}
            className={`relative overflow-hidden rounded-3xl shadow-[0_40px_90px_-50px_rgba(6,20,27,0.45)] will-change-transform lg:sticky ${p.tone}`}
          >
            <div className="grid items-center gap-8 p-7 sm:p-10 lg:min-h-[460px] lg:grid-cols-[1.05fr_0.95fr] lg:gap-14 lg:p-14">
              <div>
                <span className={`caption ${i === 1 ? 'text-paper/50' : 'text-taupe'}`}>0{i + 1}</span>
                <h3 data-ptitle className="mt-6 cursor-default font-serif text-[clamp(2.6rem,5vw,4.4rem)] leading-[1.08] tracking-[-0.02em] [perspective:600px]">
                  {p.title}
                </h3>
                <p data-pbody className={`mt-6 max-w-md leading-relaxed ${p.muted}`}>{p.body}</p>
                <ul className="mt-8 flex flex-wrap gap-2">
                  {p.tags.map((t) => (
                    <li
                      key={t}
                      data-ptag
                      className={`cursor-default rounded-full border px-4 py-1.5 text-[13px] ${i === 1 ? 'border-paper/25 text-paper/80' : 'border-ink/20 text-ink/75'}`}
                    >
                      {t}
                    </li>
                  ))}
                </ul>
              </div>
              <div data-pwrap>
                <div data-ppanel className={`relative aspect-[420/330] w-full rounded-2xl ${p.panel} p-2 shadow-inner will-change-transform`}>
                  <Art />
                  <div
                    data-glare
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 rounded-2xl opacity-0"
                    style={{ background: 'radial-gradient(circle at var(--gx, 50%) var(--gy, 50%), rgba(255,255,255,0.55), rgba(255,255,255,0) 55%)', mixBlendMode: 'soft-light' }}
                  />
                </div>
              </div>
            </div>
            <div data-pdim aria-hidden="true" className="pointer-events-none absolute inset-0 bg-ink opacity-0" />
          </li>
        );
      })}
    </ol>
  );
}
