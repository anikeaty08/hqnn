'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipText, Reveal } from './fx';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const INK = '#0a1016';
const TAUPE = '#74808b';
const STONE = '#b4bdc6';
const SAND = '#e3e7eb';
const CARD = '#ffffff';
const PAPER = '#f3f5f7';

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Draws every `[data-draw]` stroke in, fades in `[data-pop]` blocks, then (if motion is allowed) sends
 * a pulse along each `[data-flow]` path forever. Nothing is hidden for visitors who prefer less motion. */
function useDiagramMotion(root) {
  useLayoutEffect(() => {
    if (reduced()) return undefined;
    const ctx = gsap.context(() => {
      const draws = gsap.utils.toArray('[data-draw]');
      draws.forEach((el) => {
        const len = el.getTotalLength ? el.getTotalLength() : 200;
        gsap.set(el, { strokeDasharray: len, strokeDashoffset: len });
      });
      gsap.set('[data-pop]', { opacity: 0, y: 10 });
      gsap.set('[data-pulse]', { opacity: 0 });
      const tl = gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 78%', once: true } });
      tl.to('[data-draw]', { strokeDashoffset: 0, duration: 1.4, ease: 'power2.inOut', stagger: { amount: 0.9 } })
        .to('[data-pop]', { opacity: 1, y: 0, duration: 0.8, ease: 'expo.out', stagger: { amount: 1.2 } }, '-=1.1')
        .add(() => {
          gsap.to('[data-pulse]', { opacity: 0.85, duration: 0.6 });
          gsap.utils.toArray('[data-pulse]').forEach((p, i) => {
            gsap.fromTo(p, { attr: { cx: +p.dataset.x0 } }, {
              attr: { cx: +p.dataset.x1 }, duration: 2.6 + (i % 3) * 0.4, ease: 'none', repeat: -1, delay: (i % 5) * 0.35,
            });
          });
        });
    }, root);
    return () => ctx.revert();
  }, [root]);
}

// ── The hybrid model, drawn from the production model card ──────────────────────────────────

const WIRES = 8;
const LAYERS = 4;
const WY = (i) => 128 + i * 38;
const LX = (l) => 500 + l * 92;

export function ModelDiagram() {
  const root = useRef(null);
  useDiagramMotion(root);

  const gates = [];
  const links = [];
  for (let l = 0; l < LAYERS; l += 1) {
    for (let w = 0; w < WIRES; w += 1) {
      gates.push(<rect key={`g${l}-${w}`} data-pop x={LX(l) - 11} y={WY(w) - 11} width="22" height="22" rx="5" fill={CARD} stroke={INK} strokeWidth="1.4" />);
    }
    // ring entanglement: each wire is linked to the next, and the last wraps round to the first
    for (let w = 0; w < WIRES - 1; w += 1) {
      links.push(<line key={`k${l}-${w}`} data-draw x1={LX(l) + 34} x2={LX(l) + 34} y1={WY(w)} y2={WY(w + 1)} stroke={TAUPE} strokeWidth="1.4" />);
    }
    links.push(<path key={`r${l}`} data-draw d={`M ${LX(l) + 34} ${WY(WIRES - 1)} C ${LX(l) + 62} ${WY(WIRES - 1)}, ${LX(l) + 62} ${WY(0)}, ${LX(l) + 34} ${WY(0)}`} fill="none" stroke={TAUPE} strokeWidth="1.4" strokeDasharray="3 4" />);
    for (let w = 0; w < WIRES; w += 1) {
      links.push(<circle key={`d${l}-${w}`} data-pop cx={LX(l) + 34} cy={WY(w)} r="3.4" fill={INK} />);
    }
  }

  return (
    <div ref={root} className="overflow-x-auto rounded-3xl bg-card p-4 shadow-[0_40px_80px_-50px_rgba(6,20,27,0.35)] thin-scroll sm:p-8">
      <svg viewBox="0 0 1200 520" className="mx-auto block min-w-[860px] w-full" role="img"
        aria-label="QDrugNet v2 architecture: 5,482 input features pass a residual backbone; an 8-qubit, 4-layer quantum circuit (or a parameter-matched classical layer) sits beside it, and both feed one output per endpoint, 267 in all.">
        <defs>
          <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" fill={TAUPE} />
          </marker>
        </defs>

        {/* 1 · input */}
        <g data-pop>
          <rect x="30" y="196" width="150" height="128" rx="14" fill={PAPER} stroke={STONE} />
          <text x="105" y="244" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="30" fill={INK}>5,482</text>
          <text x="105" y="270" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="13" fill={TAUPE}>molecular</text>
          <text x="105" y="288" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="13" fill={TAUPE}>features</text>
        </g>
        <path data-draw d="M182 260 H238" stroke={TAUPE} strokeWidth="1.6" fill="none" markerEnd="url(#arr)" />

        {/* 2 · encoder */}
        <g data-pop>
          <rect x="242" y="176" width="150" height="168" rx="14" fill={INK} />
          <text x="317" y="224" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12" letterSpacing="1.5" fill={STONE}>BACKBONE</text>
          <text x="317" y="262" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="26" fill={PAPER}>1,024 × 2</text>
          <text x="317" y="296" textAnchor="middle" fontFamily="JetBrains Mono, monospace" fontSize="12" fill={STONE}>residual blocks</text>
        </g>
        <path data-draw d="M394 260 H444" stroke={TAUPE} strokeWidth="1.6" fill="none" markerEnd="url(#arr)" />

        {/* 3 · the quantum core */}
        <g data-pop>
          <rect x="446" y="62" width="400" height="338" rx="18" fill={PAPER} stroke={STONE} />
          <text x="466" y="90" fontFamily="Geist, sans-serif" fontSize="12" letterSpacing="1.5" fill={TAUPE}>QUANTUM SIDE BRANCH · 8 QUBITS · 4 LAYERS</text>
        </g>
        {Array.from({ length: WIRES }).map((_, w) => (
          <g key={w}>
            <line data-draw x1="466" x2="826" y1={WY(w)} y2={WY(w)} stroke={STONE} strokeWidth="1.4" />
            <text data-pop x="454" y={WY(w) + 4} textAnchor="end" fontFamily="JetBrains Mono, monospace" fontSize="10" fill={TAUPE}>q{w}</text>
            <circle data-pulse data-x0="466" data-x1="826" cx="466" cy={WY(w)} r="3" fill={INK} opacity="0.85" />
          </g>
        ))}
        {links}
        {gates}
        <text data-pop x="646" y="424" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12.5" fill={TAUPE}>
          rotation gates (3 per qubit per layer) · ring entanglement
        </text>
        <text data-pop x="646" y="444" textAnchor="middle" fontFamily="JetBrains Mono, monospace" fontSize="13" fill={INK}>
          8 × 4 × 3 = 96 trainable parameters
        </text>

        {/* the classical twin: same slot, same shape */}
        <g data-pop>
          <rect x="446" y="462" width="400" height="44" rx="12" fill="none" stroke={TAUPE} strokeDasharray="5 5" />
          <text x="646" y="489" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="13.5" fill={TAUPE}>
            or the classical twin: a parameter-matched layer in the same slot
          </text>
        </g>

        <path data-draw d="M848 260 H890" stroke={TAUPE} strokeWidth="1.6" fill="none" markerEnd="url(#arr)" />

        {/* 4 · trunk */}
        <g data-pop>
          <rect x="894" y="196" width="104" height="128" rx="14" fill={SAND} stroke={STONE} />
          <text x="946" y="240" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12" letterSpacing="1.5" fill={TAUPE}>JOIN</text>
          <text x="946" y="276" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="22" fill={INK}>+ 8</text>
        </g>

        {/* 5 · heads */}
        {Array.from({ length: 9 }).map((_, i) => (
          <path key={i} data-draw d={`M1000 260 C 1034 260, 1040 ${96 + i * 41}, 1074 ${96 + i * 41}`} stroke={STONE} strokeWidth="1.3" fill="none" />
        ))}
        {Array.from({ length: 9 }).map((_, i) => (
          <circle key={i} data-pop cx="1082" cy={96 + i * 41} r="7" fill={i % 4 === 0 ? INK : CARD} stroke={INK} strokeWidth="1.3" />
        ))}
        <text data-pop x="1112" y="262" fontFamily="Newsreader, serif" fontSize="26" fill={INK}>267</text>
        <text data-pop x="1112" y="284" fontFamily="Geist, sans-serif" fontSize="12" fill={TAUPE}>endpoints</text>
      </svg>
    </div>
  );
}

// ── The workflow, from a molecule to a decision ─────────────────────────────────────────────

const STEPS = [
  { t: 'Molecule', s: 'SMILES, name or file' },
  { t: 'Standardise', s: 'one clean structure' },
  { t: 'Predict', s: 'quantum and classical' },
  { t: 'Constrain', s: 'rules with reasons' },
  { t: 'Report', s: 'evidence in one page' },
  { t: 'Dock & design', s: 'next candidates' },
];

export function PipelineDiagram() {
  const root = useRef(null);
  useDiagramMotion(root);
  const x = (i) => 90 + i * 204;
  return (
    <div ref={root} className="overflow-x-auto rounded-3xl bg-ink p-4 thin-scroll sm:p-8">
      <svg viewBox="0 0 1200 230" className="mx-auto block min-w-[860px] w-full" role="img"
        aria-label="Workflow: molecule, standardise, predict, constrain, report, then dock and design.">
        <line data-draw x1={x(0)} x2={x(5)} y1="96" y2="96" stroke="#47525c" strokeWidth="2" />
        {[0, 1, 2, 3, 4].map((i) => (
          <circle key={i} data-pulse data-x0={x(i)} data-x1={x(i + 1)} cx={x(i)} cy="96" r="4.5" fill={PAPER} />
        ))}
        {STEPS.map((st, i) => (
          <g key={st.t} data-pop>
            <circle cx={x(i)} cy="96" r="34" fill={i === 2 ? PAPER : '#1b242c'} stroke={i === 2 ? PAPER : '#47525c'} strokeWidth="1.5" />
            <text x={x(i)} y="103" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="24" fill={i === 2 ? INK : PAPER}>{i + 1}</text>
            <text x={x(i)} y="164" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="23" fill={PAPER}>{st.t}</text>
            <text x={x(i)} y="188" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="13.5" fill={STONE}>{st.s}</text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function Architecture() {
  return (
    <section id="how" className="relative py-28 lg:py-40">
      <div className="container-x">
        <Reveal as="p" className="caption text-taupe">UNDER THE HOOD</Reveal>
        <h2 className="mt-8 max-w-[24ch] font-serif text-[clamp(2rem,4vw,3.6rem)] leading-[1.06] tracking-[-0.015em] text-ink">
          <FlipText text="A small quantum circuit inside a normal network." />
        </h2>
        <p className="mt-6 max-w-xl leading-relaxed text-ink/70">
          Molecules become 5,482 numbers that pass a residual backbone. Beside it, eight simulated qubits entangle an 8-number
          summary over four layers, and the two are joined before 267 outputs read off the answers. Swap that one branch
          for a classical one and you have the twin we compare against.
        </p>
        <div className="mt-14 lg:mt-20"><ModelDiagram /></div>

        <h3 className="mt-28 max-w-[22ch] font-serif text-[clamp(1.7rem,3vw,2.6rem)] leading-[1.1] text-ink lg:mt-40">
          <FlipText text="From a molecule to a decision, in one place." />
        </h3>
        <div className="mt-12 lg:mt-16"><PipelineDiagram /></div>
      </div>
    </section>
  );
}
