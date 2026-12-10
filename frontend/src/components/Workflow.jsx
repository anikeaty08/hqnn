'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import { DrawSVGPlugin } from 'gsap/DrawSVGPlugin';
import { FlipChars, Reveal } from './fx';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin);

const INK = '#0a1016';
const TAUPE = '#74808b';
const STONE = '#b4bdc6';
const SAND = '#e3e7eb';
const PAPER = '#f3f5f7';

const STEPS = [
  {
    title: 'Bring a Molecule',
    body: 'Paste a SMILES string, search by name, or upload a library. EntangleBio standardises the structure and keeps the source attached to every result.',
  },
  {
    title: 'Define What Good Looks Like',
    body: 'Set the properties that matter, separate hard limits from preferences, and make the trade-offs visible before screening begins.',
  },
  {
    title: 'Read the Report',
    body: 'Review predictions, confidence, the constraint breakdown, and supporting evidence in one consistent report, then re-run any past configuration in a click.',
  },
  {
    title: 'Train and Promote',
    body: 'Configure a circuit in Quantum Lab, train it beside its classical baseline, and promote a model only when it beats the one in production.',
  },
];

// ── Four schematic illustrations. `data-wdraw` strokes are drawn in, `data-wpop` blocks fade up. ──

const Frame = () => <rect data-wdraw x="14" y="14" width="392" height="302" rx="18" fill="#fff" stroke={STONE} strokeWidth="1.5" />;
const Note = () => <text data-wpop x="394" y="304" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="9.5" fill={STONE}>illustrative</text>;
const Label = ({ children }) => <text data-wpop x="36" y="48" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>{children}</text>;

function ArtMolecule() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A SMILES string is standardised into a clean structure with its source kept (illustrative).">
      <Frame /><Label>INPUT</Label>
      <rect data-wdraw x="36" y="70" width="348" height="44" rx="12" fill={PAPER} stroke={STONE} />
      <defs><clipPath id="wclip"><rect data-wclip x="48" y="74" width="0" height="36" /></clipPath></defs>
      <text clipPath="url(#wclip)" x="50" y="98" fontFamily="JetBrains Mono, monospace" fontSize="15" fill={INK}>CC(=O)Oc1ccccc1C(=O)O</text>
      <path data-wdraw d="M210 122 V160" stroke={TAUPE} strokeWidth="1.6" fill="none" strokeDasharray="4 4" />
      <path data-wdraw d="M104 176 l30 -17 l30 17 v34 l-30 17 l-30 -17 z" fill="none" stroke={INK} strokeWidth="2" strokeLinejoin="round" />
      <circle data-wdraw cx="134" cy="193" r="15" fill="none" stroke={INK} strokeWidth="1.5" />
      <path data-wdraw d="M164 176 l22 -13 M164 210 l22 13" stroke={INK} strokeWidth="2" fill="none" />
      <g data-wpop><rect x="232" y="168" width="150" height="38" rx="19" fill={INK} /><text x="307" y="192" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12.5" fill={PAPER}>standardised</text></g>
      <g data-wpop><rect x="232" y="216" width="150" height="38" rx="19" fill="none" stroke={STONE} /><text x="307" y="240" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12.5" fill={TAUPE}>source kept</text></g>
      <Note />
    </svg>
  );
}

function ArtLimits() {
  const row = (y, name, a, b, hard) => (
    <g key={name}>
      <text data-wpop x="36" y={y - 12} fontFamily="Geist, sans-serif" fontSize="12" fill={INK}>{name}</text>
      <line data-wdraw x1="36" x2="384" y1={y} y2={y} stroke={SAND} strokeWidth="6" strokeLinecap="round" />
      <line data-wdraw x1={36 + 348 * a} x2={36 + 348 * b} y1={y} y2={y} stroke={hard ? INK : TAUPE} strokeWidth="6" strokeLinecap="round" />
      <circle data-wpop cx={36 + 348 * a} cy={y} r="8" fill="#fff" stroke={hard ? INK : TAUPE} strokeWidth="2" />
      <circle data-wpop cx={36 + 348 * b} cy={y} r="8" fill="#fff" stroke={hard ? INK : TAUPE} strokeWidth="2" />
    </g>
  );
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="Hard limits and soft preferences set as ranges (illustrative).">
      <Frame /><Label>HARD LIMITS</Label>
      {row(96, 'Molecular weight', 0.1, 0.62, true)}
      {row(148, 'LogP', 0.05, 0.5, true)}
      <text data-wpop x="36" y="206" fontFamily="Geist, sans-serif" fontSize="11" letterSpacing="1.5" fill={TAUPE}>PREFERENCES</text>
      {row(250, 'Solubility', 0.4, 0.92, false)}
      {row(296, 'hERG risk', 0.04, 0.34, false)}
      <Note />
    </svg>
  );
}

function ArtReport() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="A report page with predictions, constraints and evidence (illustrative).">
      <Frame /><Label>MOLECULE REPORT</Label>
      <rect data-wdraw x="70" y="74" width="310" height="214" rx="14" fill={PAPER} stroke={STONE} />
      <rect data-wdraw x="52" y="86" width="310" height="214" rx="14" fill="#fff" stroke={STONE} />
      <circle data-wdraw cx="108" cy="146" r="26" fill="none" stroke={INK} strokeWidth="6" />
      <g data-wpop><text x="108" y="151" textAnchor="middle" fontFamily="Newsreader, serif" fontSize="15" fill={INK}>High</text></g>
      <line data-wdraw x1="156" x2="338" y1="128" y2="128" stroke={INK} strokeWidth="5" strokeLinecap="round" />
      <line data-wdraw x1="156" x2="300" y1="148" y2="148" stroke={STONE} strokeWidth="5" strokeLinecap="round" />
      <line data-wdraw x1="156" x2="320" y1="168" y2="168" stroke={STONE} strokeWidth="5" strokeLinecap="round" />
      <line data-wdraw x1="74" x2="338" y1="196" y2="196" stroke={SAND} strokeWidth="2" />
      <g data-wpop><rect x="74" y="212" width="82" height="30" rx="15" fill={INK} /><text x="115" y="231" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11.5" fill={PAPER}>3 of 4 pass</text></g>
      <g data-wpop><rect x="166" y="212" width="96" height="30" rx="15" fill="none" stroke={STONE} /><text x="214" y="231" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>evidence</text></g>
      <g data-wpop><rect x="272" y="212" width="66" height="30" rx="15" fill="none" stroke={STONE} /><text x="305" y="231" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="11.5" fill={TAUPE}>re-run</text></g>
      <Note />
    </svg>
  );
}

function ArtTrain() {
  return (
    <svg viewBox="0 0 420 330" className="h-full w-full" role="img" aria-label="Two training curves, with a model promoted only if it beats production (illustrative).">
      <Frame /><Label>TRAIN BESIDE THE BASELINE</Label>
      <path data-wdraw d="M44 84 V252 H386" fill="none" stroke={STONE} strokeWidth="1.5" />
      <line data-wdraw x1="44" x2="386" y1="130" y2="130" stroke={TAUPE} strokeWidth="1.3" strokeDasharray="5 5" />
      <text data-wpop x="384" y="122" textAnchor="end" fontFamily="Geist, sans-serif" fontSize="11" fill={TAUPE}>in production</text>
      <path data-wdraw d="M48 236 C 100 220, 130 160, 190 144 S 300 108, 380 100" fill="none" stroke={INK} strokeWidth="3" strokeLinecap="round" />
      <path data-wdraw d="M48 240 C 100 226, 140 182, 200 164 S 300 138, 380 128" fill="none" stroke={TAUPE} strokeWidth="3" strokeLinecap="round" />
      <g data-wpop transform="translate(44 266)"><rect width="9" height="9" rx="3" fill={INK} /><text x="16" y="9" fontFamily="Geist, sans-serif" fontSize="11.5" fill={INK}>Hybrid quantum</text><rect x="130" width="9" height="9" rx="3" fill={TAUPE} /><text x="146" y="9" fontFamily="Geist, sans-serif" fontSize="11.5" fill={INK}>Classical twin</text></g>
      <g data-wpop><rect x="270" y="30" width="114" height="28" rx="14" fill={INK} /><text x="327" y="48" textAnchor="middle" fontFamily="Geist, sans-serif" fontSize="12" fill={PAPER}>Promote ↑</text></g>
      <Note />
    </svg>
  );
}

const ART = [ArtMolecule, ArtLimits, ArtReport, ArtTrain];

/** One step's reveal, used on the pinned timeline (desktop) and on enter (mobile). */
function stepIn(tl, step, at) {
  const body = step.querySelector('[data-wbody]');
  const title = step.querySelector('[data-wtitle]');
  const ts = SplitText.create(title, { type: 'lines', mask: 'lines' });
  const bs = SplitText.create(body, { type: 'lines', mask: 'lines' });
  tl.from(ts.lines, { yPercent: 110, duration: 0.5, stagger: 0.08, ease: 'power3.out' }, at)
    .from(bs.lines, { yPercent: 105, duration: 0.5, stagger: 0.05, ease: 'power3.out' }, at + 0.1)
    .from(step.querySelector('[data-wnum]'), { opacity: 0, y: 40, duration: 0.6, ease: 'power3.out' }, at)
    .from(step.querySelectorAll('[data-wdraw]'), { drawSVG: 0, duration: 0.7, stagger: { amount: 0.35 }, ease: 'power2.inOut' }, at + 0.05)
    .from(step.querySelectorAll('[data-wpop]'), { opacity: 0, y: 8, duration: 0.5, stagger: { amount: 0.3 }, ease: 'power2.out' }, at + 0.3);
  const clip = step.querySelector('[data-wclip]');
  if (clip) tl.to(clip, { attr: { width: 330 }, duration: 0.9, ease: 'steps(22)' }, at + 0.25);
  return [ts, bs];
}

export function Approach() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const steps = gsap.utils.toArray('[data-wstep]', root.current);
    if (reduce) {
      root.current.querySelectorAll('[data-wclip]').forEach((c) => c.setAttribute('width', '330'));
      return undefined;
    }
    // Split text only once the web fonts are in, or the lines are measured against the fallback font.
    let dead = false;
    let mm = null;
    const build = () => {
    if (dead) return;
    mm = gsap.matchMedia(root);
    const n = steps.length;

    // ── Desktop: the section pins; the scroll position is the playhead of one timeline ──
    mm.add('(min-width: 1024px)', () => {
      const dots = gsap.utils.toArray('[data-wdot]', root.current);
      const fill = root.current.querySelector('[data-wfill]');
      const setActive = (i) => dots.forEach((d, k) => {
        d.dataset.on = k === i ? '1' : '0';
        d.setAttribute('aria-current', k === i ? 'step' : 'false');
      });
      setActive(0);

      const tl = gsap.timeline({
        defaults: { ease: 'none' },
        scrollTrigger: {
          trigger: root.current.querySelector('[data-wpin]'),
          start: 'top top',
          end: `+=${n * 95}%`,
          pin: true,
          scrub: 0.7,
          anticipatePin: 1,
          snap: { snapTo: 'labels', duration: { min: 0.25, max: 0.7 }, ease: 'power1.inOut', delay: 0.05 },
        },
      });
      // One slot per step. A reveal takes about 1.1 of the slot; the step then holds until the next arrives.
      const U = 1.6;
      const SETTLED = 1.25;
      gsap.set(steps, { autoAlpha: 0 });
      steps.forEach((step, i) => {
        const t0 = i * U;
        tl.addLabel(`s${i}`, t0 + SETTLED); // snap points sit where a step is fully drawn
        if (i > 0) tl.to(steps[i - 1], { autoAlpha: 0, yPercent: -6, duration: 0.3, ease: 'power2.in' }, t0 - 0.12);
        tl.set(step, { autoAlpha: 1, yPercent: 0 }, t0);
        if (i > 0) tl.from(step, { yPercent: 6, duration: 0.35, ease: 'power2.out' }, t0);
        stepIn(tl, step, t0 + 0.02);
        tl.call(() => setActive(i), null, t0 + 0.15);
        if (i > 0) tl.call(() => setActive(i - 1), null, t0 - 0.2); // scrolling back up
      });
      tl.to(fill, { scaleY: 1, duration: (n - 1) * U + SETTLED, ease: 'none' }, 0);
      tl.to({}, { duration: 0.5 }, (n - 1) * U + SETTLED); // a short hold on the last step

      // Clicking a step in the stepper scrolls to it.
      const clicks = dots.map((d, i) => {
        const go = () => {
          const st = tl.scrollTrigger;
          const total = tl.duration();
          const y = st.start + (st.end - st.start) * ((i * 1.6 + 1.25) / total);
          window.scrollTo({ top: y, behavior: 'smooth' });
        };
        d.addEventListener('click', go);
        return () => d.removeEventListener('click', go);
      });
      return () => clicks.forEach((c) => c());
    });

    // ── Mobile and tablet: no pin; each step plays as it arrives ──
    mm.add('(max-width: 1023px)', () => {
      steps.forEach((step) => {
        const tl = gsap.timeline({ scrollTrigger: { trigger: step, start: 'top 82%', once: true } });
        stepIn(tl, step, 0);
      });
    });
    };
    (document.fonts?.ready ?? Promise.resolve()).then(build);

    return () => { dead = true; if (mm) mm.revert(); };
  }, []);

  return (
    <section id="approach" ref={root} className="relative bg-sand/60">
      <div data-wpin className="container-x py-24 lg:flex lg:min-h-[100svh] lg:items-center lg:py-0">
        <div className="grid w-full gap-12 lg:grid-cols-12 lg:gap-10">
          {/* Left: caption, headline, and the stepper with its drawing progress line */}
          <div className="lg:col-span-4">
            <Reveal as="p" className="caption text-taupe">OUR WORKFLOW</Reveal>
            <FlipChars
              as="h2"
              text="From molecule to informed decision."
              onScroll
              className="mt-6 font-serif text-[clamp(2.2rem,3.6vw,3.4rem)] font-normal leading-[1.05] tracking-[-0.015em] text-ink"
            />
            <Reveal as="p" delay={100} className="mt-6 max-w-sm leading-relaxed text-ink/80">
              A clear path from input to shortlist, with the evidence and next action visible at every step.
            </Reveal>

            <ol className="relative mt-12 hidden lg:block">
              <span aria-hidden="true" className="absolute bottom-3 left-[11px] top-3 w-px bg-stone/60" />
              <span data-wfill aria-hidden="true" className="absolute bottom-3 left-[11px] top-3 w-px origin-top scale-y-0 bg-ink" />
              {STEPS.map((s, i) => (
                <li key={s.title}>
                  <button
                    type="button"
                    data-wdot
                    data-on={i === 0 ? '1' : '0'}
                    className="group relative flex w-full items-center gap-5 py-3.5 text-left"
                  >
                    <span className="relative z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-stone bg-paper text-[11px] text-taupe transition-colors duration-500 group-data-[on='1']:border-ink group-data-[on='1']:bg-ink group-data-[on='1']:text-paper">
                      {i + 1}
                    </span>
                    <span className="font-serif text-[1.15rem] leading-tight text-ink/50 transition-colors duration-500 group-hover:text-ink group-data-[on='1']:text-ink">
                      {s.title}
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          </div>

          {/* Right: the stage. On desktop the four steps are stacked and cross-faded by the timeline. */}
          <div className="lg:col-span-8">
            <div className="relative space-y-6 lg:h-[min(600px,72svh)] lg:space-y-0">
              {STEPS.map((s, i) => {
                const Art = ART[i];
                return (
                  <article
                    key={s.title}
                    data-wstep
                    className="relative overflow-hidden rounded-3xl bg-ink p-7 text-paper shadow-[0_40px_90px_-50px_rgba(6,20,27,0.55)] sm:p-10 lg:absolute lg:inset-0 lg:p-12"
                  >
                    <span
                      data-wnum
                      aria-hidden="true"
                      className="pointer-events-none absolute -bottom-6 -left-2 select-none font-serif text-[clamp(9rem,17vw,16rem)] leading-none text-paper/[0.06]"
                    >
                      0{i + 1}
                    </span>
                    <div className="relative grid h-full items-center gap-8 lg:grid-cols-[1fr_1.05fr] lg:gap-12">
                      <div>
                        <span className="caption text-paper/50">Step 0{i + 1}</span>
                        <h3 data-wtitle className="mt-5 font-serif text-[clamp(1.8rem,3vw,2.7rem)] leading-[1.1] tracking-[-0.01em]">
                          {s.title}
                        </h3>
                        <p data-wbody className="mt-5 max-w-md leading-relaxed text-paper/70">{s.body}</p>
                      </div>
                      <div className="aspect-[420/330] w-full rounded-2xl bg-paper p-2">
                        <Art />
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
