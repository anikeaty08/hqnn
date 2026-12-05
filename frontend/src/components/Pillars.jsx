'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipText } from './fx';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const INK = '#0a1016';
const TAUPE = '#74808b';
const STONE = '#b4bdc6';
const SAND = '#e3e7eb';
const PAPER = '#f3f5f7';

// ── Three small illustrations. They are schematic, not real results, and say so. ─────────────

function PredictArt() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A molecule report with a confidence gauge and endpoint bars (illustrative).">
      <rect x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} />
      <text x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>MOLECULE REPORT</text>
      <circle cx="104" cy="140" r="52" fill="none" stroke={SAND} strokeWidth="12" />
      <circle data-art="gauge" cx="104" cy="140" r="52" fill="none" stroke={INK} strokeWidth="12" strokeLinecap="round" transform="rotate(-90 104 140)" strokeDasharray="327" strokeDashoffset="327" />
      <text x="104" y="147" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="22" fill={INK}>High</text>
      <text x="104" y="212" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11" fill={TAUPE}>confidence</text>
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
      <rect x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} />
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
      <rect x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} />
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
    tags: ['47 endpoints', 'Confidence on each', 'Exact RDKit values'],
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

/** Plays one card's illustration the first time the card comes into view. */
function playArt(card) {
  const q = (s) => card.querySelectorAll(s);
  const tl = gsap.timeline();
  q('[data-art="gauge"]').forEach((el) => tl.to(el, { strokeDashoffset: 327 * 0.22, duration: 1.4, ease: 'expo.out' }, 0));
  q('[data-art="bar"],[data-art="barq"]').forEach((el, i) => tl.to(el, { attr: { width: +el.dataset.w }, duration: 1.2, ease: 'expo.out' }, 0.15 + i * 0.1));
  q('[data-art="barc"]').forEach((el, i) => tl.to(el, { attr: { width: +el.dataset.w }, duration: 1.2, ease: 'expo.out' }, 0.45 + i * 0.1));
  tl.to(q('[data-art="chip"]'), { opacity: 1, duration: 0.6 }, 0.9);
  tl.to(q('[data-art="rule"]'), { opacity: 1, duration: 0.5, stagger: 0.18, ease: 'power2.out' }, 0.1);
  tl.to(q('[data-art="reason"]'), { opacity: 1, duration: 0.6 }, 1.0);
  return tl;
}

function showArtInstantly(card) {
  card.querySelectorAll('[data-art="gauge"]').forEach((el) => { el.style.strokeDashoffset = 327 * 0.22; });
  card.querySelectorAll('[data-w]').forEach((el) => el.setAttribute('width', el.dataset.w));
  card.querySelectorAll('[data-art="chip"],[data-art="rule"],[data-art="reason"]').forEach((el) => { el.setAttribute('opacity', '1'); });
}

export default function Pillars() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const cards = gsap.utils.toArray('[data-pcard]', root.current);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      cards.forEach(showArtInstantly);
      return undefined;
    }
    const mm = gsap.matchMedia(root);

    // Every size: the illustration plays once, when its card is mostly on screen.
    mm.add('(min-width: 0px)', () => {
      cards.forEach((card) => {
        ScrollTrigger.create({ trigger: card, start: 'top 72%', once: true, onEnter: () => playArt(card) });
      });
    });

    // Desktop: the cards stack. Each one is sticky; as the next slides over it, it recedes and dims.
    mm.add('(min-width: 1024px)', () => {
      cards.forEach((card, i) => {
        gsap.set(card, { transformOrigin: '50% 0%' });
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

    return () => mm.revert();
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
            className={`relative overflow-hidden rounded-3xl shadow-[0_40px_90px_-50px_rgba(6,20,27,0.45)] will-change-transform lg:sticky group ${p.tone}`}
          >
            <div className="grid items-center gap-8 p-7 sm:p-10 lg:min-h-[460px] lg:grid-cols-[1.05fr_0.95fr] lg:gap-14 lg:p-14">
              <div>
                <span className={`caption ${i === 1 ? 'text-paper/50' : 'text-taupe'}`}>0{i + 1}</span>
                <h3 className="mt-6 font-serif text-[clamp(2.6rem,5vw,4.4rem)] leading-none tracking-[-0.02em] [&_.absolute]:opacity-0 group-hover:[&_.absolute]:opacity-100">
                  <FlipText text={p.title} />
                </h3>
                <p className={`mt-6 max-w-md leading-relaxed ${p.muted}`}>{p.body}</p>
                <ul className="mt-8 flex flex-wrap gap-2">
                  {p.tags.map((t) => (
                    <li
                      key={t}
                      className={`rounded-full border px-4 py-1.5 text-[13px] ${i === 1 ? 'border-paper/25 text-paper/80' : 'border-ink/20 text-ink/75'}`}
                    >
                      {t}
                    </li>
                  ))}
                </ul>
              </div>
              <div className={`aspect-[420/330] w-full rounded-2xl ${p.panel} p-2 shadow-inner`}>
                <Art />
              </div>
            </div>
            <div data-pdim aria-hidden="true" className="pointer-events-none absolute inset-0 bg-ink opacity-0" />
          </li>
        );
      })}
    </ol>
  );
}
