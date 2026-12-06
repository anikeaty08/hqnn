'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import { DrawSVGPlugin } from 'gsap/DrawSVGPlugin';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin);
}

// ── Sub-list: numbered feature rows inside each panel (body opens on hover) ──

function SubList({ stage, index, dark = false }) {
  return (
    <ul className={`border-t ${dark ? 'border-paper/15' : 'border-ink/15'}`}>
      {stage.cards.map((c, ci) => (
        <li
          key={c.title}
          data-row
          className={`group relative border-b py-3 ${dark ? 'border-paper/10' : 'border-ink/15'}`}
        >
          <span
            data-rline
            aria-hidden="true"
            className={`pointer-events-none absolute -bottom-px left-0 h-px w-full origin-left ${dark ? 'bg-paper/60' : 'bg-ink/60'}`}
          />
          <div className="grid grid-cols-[3rem_1fr] gap-x-2 transition-transform duration-500 ease-snap group-hover:translate-x-1.5">
            <span className={`caption pt-1.5 text-[11px] ${dark ? 'text-paper/50' : 'text-taupe'}`}>
              0{index + 1}.{ci + 1}
            </span>
            <div>
              <h4 className="font-serif text-[1.15rem] leading-tight lg:text-[1.3rem]">{c.title}</h4>
              <div className="grid grid-rows-[0fr] transition-[grid-template-rows,opacity] duration-500 ease-snap group-hover:grid-rows-[1fr] max-lg:grid-rows-[1fr]">
                <p className={`overflow-hidden text-[13.5px] leading-relaxed ${dark ? 'text-paper/65' : 'text-taupe'}`}>
                  <span className="block pt-1">{c.body}</span>
                </p>
              </div>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

// ── Content data ──────────────────────────────────────────────────────────

const STAGES = [
  {
    name: 'Predict & Molecule Report',
    body: 'Paste a SMILES string or search a drug name. See the properties, rules, risks, confidence and evidence that shape the next decision.',
    cards: [
      {
        title: 'One Clear Scorecard',
        body: 'The most important properties and trade-offs, arranged for a fast first read.',
      },
      {
        title: 'Absorption & Metabolism',
        body: 'Review permeability, metabolism, clearance, and related risks in context.',
      },
      {
        title: 'Structure-Level Clues',
        body: 'See which parts of the molecule most influence a prediction.',
      },
      {
        title: 'Confidence Beside Every Answer',
        body: 'Uncertainty stays visible so a score never looks more certain than it is.',
      },
    ],
  },
  {
    name: 'Batch Screening',
    body: 'Review a library as one connected job. Validate first, watch progress, then filter and shortlist without losing the original inputs.',
    cards: [
      {
        title: 'Validate Before Running',
        body: 'Catch formatting issues, duplicates, empty rows, and invalid structures early.',
      },
      {
        title: 'Live Progress',
        body: 'Leave a large screen running and return when the results are ready.',
      },
      {
        title: 'Shortlist in Place',
        body: 'Sort, filter, compare, and save the candidates that meet the brief.',
      },
    ],
  },
  {
    name: 'Generative Studio',
    body: 'Explore new candidates from a seed, a core scaffold, or a blank start. Set the goal, watch each round, and keep only what fits.',
    cards: [
      {
        title: 'Visible Design Rounds',
        body: 'See candidates move from generated to valid, within constraints, and ready to compare.',
      },
      {
        title: 'Keep the Important Core',
        body: 'Preserve the scaffold that matters while exploring useful variations around it.',
      },
      {
        title: 'Balance the Trade-offs',
        body: 'Improve activity, safety, and developability together instead of chasing one score.',
      },
    ],
  },
  {
    name: 'Docking & 3D',
    body: 'Move a shortlisted candidate into its target pocket, inspect the pose and contacts, and create a clear 3D view for the team.',
    cards: [
      {
        title: 'Inspect the Binding Pose',
        body: 'AutoDock Vina poses with affinity, contacts and the residues around the pocket.',
      },
      {
        title: 'Clear 3D Views',
        body: 'Explore the docked pose in 3D in your browser, and record a short turntable video.',
      },
      {
        title: 'The Discovery Board',
        body: 'Drag candidates from new to screened, shortlisted, docked and lead, with every move recorded.',
      },
    ],
  },
  {
    name: 'Quantum Lab',
    body: 'Configure a circuit, preview it, and train it on a simulator, a noisy simulator or real hardware, always beside a classical baseline.',
    cards: [
      {
        title: 'Circuit Preview',
        body: 'Pick the feature map, qubit count, depth and entanglement, and see the circuit before it trains.',
      },
      {
        title: 'Classical Baseline, Always',
        body: 'Every run trains its classical twin too, so the comparison is like for like.',
      },
      {
        title: 'Sweeps & Promotion',
        body: 'Sweep a parameter for an ablation study, and promote a model only when it beats production.',
      },
    ],
  },
];


// ── Illustrations (one per feature) ──────────────────────────────────────

const INK = '#0a1016';
const TAUPE = '#74808b';
const STONE = '#b4bdc6';
const SAND = '#e3e7eb';
const PAPER = '#f3f5f7';

const Frame = () => <rect data-fdraw x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} strokeWidth="1.5" />;
const Note = () => <text data-fpop x="394" y="304" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="9.5" fill={STONE}>illustrative</text>;
const Lbl = ({ children }) => <text data-fpop x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>{children}</text>;
const Pill = ({ x, y, w, children, solid = false }) => (
  <g data-fpop>
    <rect x={x} y={y} width={w} height="28" rx="14" fill={solid ? INK : 'none'} stroke={solid ? 'none' : STONE} />
    <text x={x + w / 2} y={y + 18} textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11.5" fill={solid ? PAPER : TAUPE}>{children}</text>
  </g>
);

function ArtScorecard() {
  const rows = [['hERG risk', 0.28, 0.07], ['Solubility', 0.74, 0.1], ['BBB', 0.58, 0.12], ['CYP3A4', 0.4, 0.09]];
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A scorecard of predictions, each with an uncertainty range (illustrative).">
      <Frame /><Lbl>SCORECARD</Lbl>
      {rows.map(([n, v, u], i) => {
        const y = 92 + i * 42;
        const x0 = 150; const w = 234;
        return (
          <g key={n}>
            <text data-fpop x="36" y={y + 4} fontFamily="Geist, sans-serif" fontSize="12" fill={INK}>{n}</text>
            <rect data-fpop x={x0} y={y - 4} width={w} height="8" rx="4" fill={SAND} />
            <rect data-fbar x={x0} y={y - 4} width="0" data-w={w * v} height="8" rx="4" fill={i === 1 ? INK : TAUPE} />
            <g data-fpop stroke={INK} strokeWidth="1.5">
              <line x1={x0 + w * (v - u)} x2={x0 + w * (v + u)} y1={y} y2={y} />
              <line x1={x0 + w * (v - u)} x2={x0 + w * (v - u)} y1={y - 6} y2={y + 6} />
              <line x1={x0 + w * (v + u)} x2={x0 + w * (v + u)} y1={y - 6} y2={y + 6} />
            </g>
          </g>
        );
      })}
      <line data-fdraw x1="36" x2="384" y1="262" y2="262" stroke={SAND} strokeWidth="2" />
      <Pill x={36} y={272} w={120} solid>confidence shown</Pill>
      <Note />
    </svg>
  );
}

function ArtBatch() {
  const rows = [['MOL-0412', 'pass', true], ['MOL-0413', 'pass', false], ['MOL-0414', 'fail', false], ['MOL-0415', 'pass', true], ['MOL-0416', 'pass', true]];
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A batch of molecules screened with live progress and a shortlist (illustrative).">
      <Frame /><Lbl>BATCH · 2,400 MOLECULES</Lbl>
      <rect data-fpop x="36" y="62" width="348" height="8" rx="4" fill={SAND} />
      <rect data-fbar x="36" y="62" width="0" data-w="252" height="8" rx="4" fill={INK} />
      {rows.map(([id, st, star], i) => {
        const y = 86 + i * 44;
        return (
          <g key={id} data-fpop>
            <rect x="36" y={y} width="348" height="34" rx="10" fill={PAPER} stroke={SAND} />
            <circle cx="56" cy={y + 17} r="5" fill={st === 'pass' ? INK : 'none'} stroke={st === 'pass' ? INK : TAUPE} strokeWidth="1.5" />
            <text x="72" y={y + 21} fontFamily="JetBrains Mono, monospace" fontSize="12" fill={INK}>{id}</text>
            <text x="300" y={y + 21} textAnchor="end" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>{st === 'pass' ? 'passes limits' : 'out of range'}</text>
            {star && <path d={`M360 ${y + 7} l3 6 7 1 -5 5 1 7 -6 -3 -6 3 1 -7 -5 -5 7 -1 z`} fill={INK} />}
          </g>
        );
      })}
      <Pill x={36} y={290} w={110} solid>3 shortlisted</Pill>
      <Note />
    </svg>
  );
}

function ArtGenerative() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A kept core scaffold with generated variations that pass the constraints (illustrative).">
      <Frame /><Lbl>ROUND 3 OF 3</Lbl>
      <path data-fdraw d="M92 142 l30 -17 l30 17 v34 l-30 17 l-30 -17 z" fill="none" stroke={INK} strokeWidth="2.2" strokeLinejoin="round" />
      <circle data-fdraw cx="122" cy="159" r="14" fill="none" stroke={INK} strokeWidth="1.5" />
      <text data-fpop x="122" y="214" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>core kept</text>
      {[[100, 'valid'], [159, 'within constraints'], [218, 'ready to compare']].map(([y, t], i) => (
        <g key={t}>
          <path data-fdraw d={`M158 ${159 - (i - 1) * 4} C 200 ${159}, 214 ${y + 14}, 246 ${y + 14}`} fill="none" stroke={TAUPE} strokeWidth="1.6" />
          <g data-fpop>
            <rect x="246" y={y} width="138" height="28" rx="14" fill={i === 1 ? INK : 'none'} stroke={i === 1 ? 'none' : STONE} />
            <text x="262" y={y + 18} fontFamily="Geist, sans-serif" fontSize="11.5" fill={i === 1 ? PAPER : TAUPE}>{t}</text>
            <circle cx="370" cy={y + 14} r="5" fill="none" stroke={i === 1 ? PAPER : TAUPE} strokeWidth="1.4" />
          </g>
        </g>
      ))}
      <line data-fdraw x1="36" x2="384" y1="262" y2="262" stroke={SAND} strokeWidth="2" />
      <Pill x={36} y={274} w={64}>120</Pill><Pill x={112} y={274} w={64}>64</Pill><Pill x={188} y={274} w={64} solid>18</Pill>
      <Note />
    </svg>
  );
}

function ArtDocking() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A ligand docked in a binding pocket with its contacts and affinity (illustrative).">
      <Frame /><Lbl>BINDING POSE</Lbl>
      <path data-fdraw d="M268 62 C 130 70, 120 262, 268 272" fill="none" stroke={INK} strokeWidth="2.4" strokeLinecap="round" />
      <path data-fdraw d="M268 62 C 330 64, 350 96, 340 120" fill="none" stroke={STONE} strokeWidth="1.8" strokeLinecap="round" />
      <path data-fdraw d="M268 272 C 330 270, 352 238, 342 214" fill="none" stroke={STONE} strokeWidth="1.8" strokeLinecap="round" />
      <g data-fligand>
        <path d="M184 150 l22 -13 l22 13 v26 l-22 13 l-22 -13 z" fill="#fff" stroke={INK} strokeWidth="2" strokeLinejoin="round" />
        <circle cx="206" cy="163" r="9" fill="none" stroke={INK} strokeWidth="1.4" />
      </g>
      {[[318, 94, 'ASP 93'], [334, 166, 'TYR 14'], [318, 238, 'LEU 51']].map(([x, y, t]) => (
        <g key={t}>
          <line data-fdraw x1="230" y1="163" x2={x - 8} y2={y} stroke={TAUPE} strokeWidth="1.3" />
          <g data-fpop><circle cx={x} cy={y} r="7" fill="#fff" stroke={INK} strokeWidth="2" /><text x={x + 14} y={y + 4} fontFamily="Geist, sans-serif" fontSize="11" fill={TAUPE}>{t}</text></g>
        </g>
      ))}
      <Pill x={36} y={274} w={134} solid>−8.4 kcal/mol</Pill>
      <Note />
    </svg>
  );
}

function ArtQuantum() {
  const ys = [92, 138, 184, 230];
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A four-qubit circuit with gates and entanglement, trained beside a classical twin (illustrative).">
      <Frame /><Lbl>CIRCUIT PREVIEW</Lbl>
      {ys.map((y, i) => (
        <g key={y}>
          <text data-fpop x="36" y={y + 4} fontFamily="JetBrains Mono, monospace" fontSize="11" fill={TAUPE}>q{i}</text>
          <line data-fdraw x1="62" x2="384" y1={y} y2={y} stroke={STONE} strokeWidth="1.6" />
          <g data-fpop><rect x="88" y={y - 12} width="24" height="24" rx="6" fill={INK} /><text x="100" y={y + 5} textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12" fill={PAPER}>H</text></g>
          <g data-fpop><rect x="164" y={y - 12} width="30" height="24" rx="6" fill="#fff" stroke={INK} strokeWidth="1.6" /><text x="179" y={y + 4} textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="10.5" fill={INK}>Rz</text></g>
        </g>
      ))}
      {[[0, 1, 244], [1, 2, 284], [2, 3, 324]].map(([a, b, x]) => (
        <g key={x}>
          <line data-fdraw x1={x} x2={x} y1={ys[a]} y2={ys[b]} stroke={INK} strokeWidth="1.8" />
          <circle data-fpop cx={x} cy={ys[a]} r="4.5" fill={INK} />
          <g data-fpop><circle cx={x} cy={ys[b]} r="9" fill="#fff" stroke={INK} strokeWidth="1.8" /><path d={`M${x - 5} ${ys[b]} h10 M${x} ${ys[b] - 5} v10`} stroke={INK} strokeWidth="1.5" /></g>
        </g>
      ))}
      <circle data-fpulse cx="62" cy="92" r="4.5" fill={INK} opacity="0" />
      <line data-fdraw x1="36" x2="384" y1="262" y2="262" stroke={SAND} strokeWidth="2" />
      <Pill x={36} y={274} w={110} solid>hybrid</Pill><Pill x={158} y={274} w={140}>classical twin</Pill>
      <Note />
    </svg>
  );
}

const ART = [ArtScorecard, ArtBatch, ArtGenerative, ArtDocking, ArtQuantum];

// ── Section ──────────────────────────────────────────────────────────────

/** Plays one panel once it is in view: text splits (SplitText), rows stagger in with drawn rules, then the
 *  illustration draws itself (DrawSVG) and its specifics play (bars fill, ligand docks, a pulse runs the circuit). */
function playPanel(panel) {
  const q = (sel) => panel.querySelectorAll(sel);
  const title = panel.querySelector('[data-ftitle]');
  const body = panel.querySelector('[data-fbody]');
  gsap.set([title, body], { autoAlpha: 1 });
  const ts = SplitText.create(title, { type: 'words,chars', wordsClass: 'fword', charsClass: 'fchar' });
  const bs = SplitText.create(body, { type: 'lines', mask: 'lines' });
  const tl = gsap.timeline({ defaults: { ease: 'expo.out' } });
  tl.from(ts.chars, { yPercent: 110, rotationX: -80, opacity: 0, transformOrigin: '50% 100%', duration: 1.1, stagger: 0.03 }, 0)
    .from(bs.lines, { yPercent: 105, duration: 1, stagger: 0.09, onComplete: () => bs.revert() }, 0.15)
    .fromTo(q('[data-row]'), { autoAlpha: 0, y: 26 }, { autoAlpha: 1, y: 0, duration: 0.9, stagger: 0.1 }, 0.35)
    .fromTo(q('[data-rline]'), { scaleX: 0 }, { scaleX: 1, duration: 1.1, stagger: 0.1, ease: 'power3.out' }, 0.45)
    .fromTo(panel.querySelector('[data-fart]'), { autoAlpha: 0, y: 30 }, { autoAlpha: 1, y: 0, duration: 0.9 }, 0.2)
    .from(q('[data-fdraw]'), { drawSVG: 0, duration: 1.2, stagger: { amount: 0.5 }, ease: 'power2.inOut' }, 0.35)
    .from(q('[data-fpop]'), { autoAlpha: 0, y: 8, duration: 0.55, stagger: { amount: 0.6 }, ease: 'power2.out' }, 0.7);
  q('[data-fbar]').forEach((el, i) => tl.to(el, { attr: { width: +el.dataset.w }, duration: 1.3, ease: 'power3.out' }, 0.9 + i * 0.12));
  const lig = panel.querySelector('[data-fligand]');
  if (lig) tl.from(lig, { x: -150, autoAlpha: 0, duration: 1.4, ease: 'power3.out' }, 0.8);
  const pulse = panel.querySelector('[data-fpulse]');
  if (pulse) {
    tl.set(pulse, { opacity: 1 }, 1.6)
      .fromTo(pulse, { attr: { cx: 62, cy: 92 } }, { attr: { cx: 384 }, duration: 2.4, ease: 'none', repeat: -1, repeatDelay: 0.6 }, 1.6);
  }
  return tl;
}

function showPanelInstantly(panel) {
  panel.querySelectorAll('[data-fbar]').forEach((el) => el.setAttribute('width', el.dataset.w));
}

// Must exactly match the `pin:` variant in tailwind.config.js
const PIN_MQ = '(min-width: 1024px) and (min-height: 640px) and (prefers-reduced-motion: no-preference)';
const SMALL_MQ = '(max-width: 1023px), (max-height: 639px)';

const TONES = [
  { box: 'bg-ink text-paper', dark: true },
  { box: 'bg-sand text-ink', dark: false },
  { box: 'bg-umber text-paper', dark: true },
  { box: 'bg-card text-ink', dark: false },
  { box: 'bg-ink text-paper', dark: true },
];

/**
 * Platform Features: a horizontal scroll. On a wide, tall screen the section pins and the five feature
 * panels slide sideways with the scroll (snapping to each); each panel plays when it arrives. Below that,
 * the panels stack and play as they enter. Reduced motion shows everything at rest.
 */
export default function Services() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const panels = gsap.utils.toArray('[data-fpanel]', root.current);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      panels.forEach(showPanelInstantly);
      return undefined;
    }
    let dead = false;
    let mm = null;

    const build = () => {
      if (dead) return;
      const hide = () => gsap.set(root.current.querySelectorAll('[data-ftitle],[data-fbody],[data-row],[data-fart]'), { autoAlpha: 0 });
      mm = gsap.matchMedia(root.current);

      mm.add(PIN_MQ, () => {
        hide();
        const track = root.current.querySelector('[data-ftrack]');
        const fill = root.current.querySelector('[data-ffill]');
        const count = root.current.querySelector('[data-fcount]');
        const dist = () => Math.max(0, track.scrollWidth - window.innerWidth);
        const stops = () => panels.map((p) => Math.min(1, Math.max(0, (p.offsetLeft - track.firstElementChild.offsetLeft) / (dist() || 1))));

        const slide = gsap.to(track, {
          x: () => -dist(), ease: 'none',
          scrollTrigger: {
            trigger: root.current.querySelector('[data-fpin]'),
            pin: true, start: 'top top', end: () => `+=${dist()}`, scrub: 0.8, anticipatePin: 1, invalidateOnRefresh: true,
            snap: { snapTo: (v) => gsap.utils.snap(stops(), v), duration: { min: 0.25, max: 0.7 }, ease: 'power1.inOut', delay: 0.05 },
            onUpdate: (self) => {
              gsap.set(fill, { scaleX: self.progress });
              const s = stops();
              let idx = 0;
              s.forEach((v, i) => { if (self.progress >= v - 0.02) idx = i; });
              count.textContent = `0${idx + 1}/0${panels.length}`;
            },
          },
        });

        // The first panel plays as the section arrives; the rest as they slide into view.
        ScrollTrigger.create({ trigger: root.current, start: 'top 65%', once: true, onEnter: () => playPanel(panels[0]) });
        panels.slice(1).forEach((p) => ScrollTrigger.create({
          trigger: p, containerAnimation: slide, start: 'left 80%', once: true, onEnter: () => playPanel(p),
        }));
        // Ghost numbers drift against the slide.
        panels.forEach((p) => {
          const g = p.querySelector('[data-ghost]');
          if (g) gsap.fromTo(g, { xPercent: 14 }, { xPercent: -14, ease: 'none', scrollTrigger: { trigger: p, containerAnimation: slide, start: 'left right', end: 'right left', scrub: true } });
        });
      });

      mm.add(SMALL_MQ, () => {
        hide();
        panels.forEach((p) => ScrollTrigger.create({ trigger: p, start: 'top 82%', once: true, onEnter: () => playPanel(p) }));
      });
    };

    (document.fonts?.ready ?? Promise.resolve()).then(build);
    return () => { dead = true; if (mm) mm.revert(); };
  }, []);

  return (
    <section id="features" ref={root} className="relative">
      <div data-fpin className="relative overflow-hidden py-16 pin:flex pin:h-[100svh] pin:flex-col pin:justify-center pin:py-0">
        {/* Header: caption, counter, progress */}
        <div className="container-x mb-8 flex items-end justify-between gap-6 pin:absolute pin:inset-x-0 pin:top-[104px] pin:mb-0">
          <p className="caption text-taupe">PLATFORM FEATURES</p>
          <p data-fcount className="caption hidden text-taupe pin:block">01/05</p>
        </div>
        <div className="container-x hidden pin:absolute pin:inset-x-0 pin:top-[132px] pin:block">
          <div className="h-px w-full bg-ink/15"><div data-ffill className="h-px origin-left scale-x-0 bg-ink" /></div>
        </div>

        <div data-ftrack className="flex flex-col gap-6 px-[max(1.5rem,calc((100vw-1200px)/2))] will-change-transform pin:mt-10 pin:flex-row pin:gap-8">
          {STAGES.map((st, i) => {
            const tone = TONES[i % TONES.length];
            const Art = ART[i];
            return (
              <article
                key={st.name}
                data-fpanel
                className={`relative overflow-hidden rounded-3xl p-7 shadow-[0_40px_90px_-50px_rgba(6,20,27,0.45)] sm:p-10 pin:h-[min(580px,70svh)] pin:w-[min(1180px,88vw)] pin:shrink-0 pin:p-12 ${tone.box}`}
              >
                <span
                  data-ghost
                  aria-hidden="true"
                  className={`pointer-events-none absolute -bottom-8 right-6 select-none font-serif text-[clamp(10rem,20vw,19rem)] leading-none ${tone.dark ? 'text-paper/[0.05]' : 'text-ink/[0.05]'}`}
                >
                  0{i + 1}
                </span>
                <div className="relative grid h-full items-center gap-8 lg:grid-cols-[1fr_0.9fr] lg:gap-12">
                  <div>
                    <p className={`caption ${tone.dark ? 'text-paper/55' : 'text-taupe'}`}>0{i + 1} / 0{STAGES.length}</p>
                    <h3 data-ftitle className="mt-4 font-serif text-[clamp(2.2rem,3.8vw,3.6rem)] leading-[1.02] tracking-[-0.02em] [perspective:600px]">
                      {st.name}
                    </h3>
                    <p data-fbody className={`mt-4 max-w-md text-[15px] leading-relaxed ${tone.dark ? 'text-paper/70' : 'text-ink/70'}`}>{st.body}</p>
                    <div className="mt-6">
                      <SubList stage={st} index={i} dark={tone.dark} />
                    </div>
                  </div>
                  <div data-fart className="aspect-[420/330] w-full rounded-2xl bg-paper p-2 shadow-inner">
                    <Art />
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
