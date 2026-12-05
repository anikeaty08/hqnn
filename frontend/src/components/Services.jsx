'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import { FlipChars, FlipText } from './fx';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger, SplitText);
}

// ── Sub-list: numbered feature cards inside each curtain panel ────────────

function SubList({ stage, index, dark = false, compact = false }) {
  return (
    <ul className={`border-t ${dark ? 'border-paper/15' : 'border-ink/15'}`}>
      {stage.cards.map((c, ci) => (
        <li
          key={c.title}
          data-row
          className={`group relative grid grid-cols-[3.2rem_1fr] gap-x-3 border-b transition-transform duration-500 ease-snap hover:translate-x-2 ${
            compact ? 'py-3' : 'py-5'
          } ${dark ? 'border-paper/10' : 'border-ink/15'}`}
        >
          <span className={`caption pt-1.5 text-[11px] ${dark ? 'text-paper/50' : 'text-taupe'}`}>
            0{index + 1}.{ci + 1}
          </span>
          <span
            data-rline
            aria-hidden="true"
            className={`pointer-events-none absolute -bottom-px left-0 h-px w-full origin-left ${dark ? 'bg-paper/60' : 'bg-ink/60'}`}
          />
          <div>
            <h4
              className={`font-serif leading-tight ${
                compact ? 'text-[1.1rem]' : 'text-[1.35rem] lg:text-[1.55rem]'
              }`}
            >
              <FlipText text={c.title} stagger={10} />
            </h4>
            <p
              className={`mt-1 max-w-lg leading-relaxed ${
                compact ? 'text-[13px]' : 'text-[14.5px]'
              } ${dark ? 'text-paper/65' : 'text-taupe'}`}
            >
              {c.body}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}

// ── Curtain panel tones — alternating Klar palette ────────────────────────

const CURTAIN_TONES = [
  { box: 'bg-ink text-paper', dark: true },
  { box: 'bg-sand text-ink', dark: false },
  { box: 'bg-umber text-paper', dark: true },
  { box: 'bg-card text-ink', dark: false },
  { box: 'bg-ink text-paper', dark: true },
];

// PIN_MQ must exactly match the `pin:` Tailwind variant defined in tailwind.config.js
const PIN_MQ =
  '(min-width: 1024px) and (min-height: 640px) and (prefers-reduced-motion: no-preference)';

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
        body: 'Request a cinematic Blender render: an HD still and a turntable video.',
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

// ── Services section ──────────────────────────────────────────────────────

/**
 * Full-bleed curtain panels — one per platform feature — that wipe up over each other.
 *
 * Desktop wide/tall + no reduced motion (PIN_MQ):
 *   - Section is pinned for (N-1) × viewport heights
 *   - Panels [1..N] start with clipPath inset(100%) and wipe in
 *   - The previous panel scales + fades as the next arrives
 *
 * Mobile / reduced motion:
 *   - Panels stack at natural height with no JS clip-path animation
 */
export default function Services() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let dead = false;
    let mm = null;
    const splits = [];

    const build = () => {
      if (dead) return;
      mm = gsap.matchMedia(root.current);

      mm.add(PIN_MQ, () => {
        const panels = gsap.utils.toArray('[data-curtain]', root.current);
        const dots = gsap.utils.toArray('[data-rail-dot]', root.current);
        const fill = root.current.querySelector('[data-rail-fill]');
        const setActive = (i) => dots.forEach((d, k) => { d.dataset.on = k === i ? '1' : '0'; });
        setActive(0);
        gsap.set(panels.slice(1), { clipPath: 'inset(100% 0% 0% 0%)' });

        // Body copy reveals line by line; feature rows start hidden with their rule undrawn.
        const bodies = panels.map((p) => {
          const el = p.querySelector('[data-curtain-body]');
          const sp = SplitText.create(el, { type: 'lines', mask: 'lines' });
          splits.push(sp);
          return sp;
        });
        panels.forEach((p, i) => {
          if (i === 0) return;
          gsap.set(bodies[i].lines, { yPercent: 105 });
          gsap.set(p.querySelectorAll('[data-row]'), { opacity: 0, y: 28 });
          gsap.set(p.querySelectorAll('[data-rline]'), { scaleX: 0 });
        });

        const tl = gsap.timeline({
          defaults: { ease: 'none' },
          scrollTrigger: {
            trigger: root.current,
            pin: true,
            start: 'top top',
            end: () => `+=${window.innerHeight * (STAGES.length - 1)}`,
            scrub: 0.8,
            snap: { snapTo: 1 / (STAGES.length - 1), duration: { min: 0.25, max: 0.7 }, ease: 'power1.inOut', delay: 0.06 },
          },
        });

        // The first panel plays once as the section arrives.
        const first = panels[0];
        gsap.from(first.querySelectorAll('[data-char]'), {
          yPercent: 90, rotateX: -95, opacity: 0, transformOrigin: '50% 100%', duration: 1.3, ease: 'expo.out', stagger: 0.028,
          scrollTrigger: { trigger: root.current, start: 'top 70%', once: true },
        });
        gsap.from(bodies[0].lines, { yPercent: 105, duration: 1, stagger: 0.09, ease: 'expo.out', scrollTrigger: { trigger: root.current, start: 'top 70%', once: true } });
        gsap.from(first.querySelectorAll('[data-row]'), { opacity: 0, y: 28, duration: 0.9, stagger: 0.12, ease: 'expo.out', scrollTrigger: { trigger: root.current, start: 'top 60%', once: true } });
        gsap.from(first.querySelectorAll('[data-rline]'), { scaleX: 0, duration: 1.1, stagger: 0.12, ease: 'power3.out', scrollTrigger: { trigger: root.current, start: 'top 60%', once: true } });

        // Ghost numbers drift upward through the whole pin.
        panels.forEach((p, i) => {
          const ghost = p.querySelector('[data-ghost]');
          if (ghost) tl.fromTo(ghost, { yPercent: 12 }, { yPercent: -12, duration: STAGES.length - 1 }, 0);
          tl.addLabel(`p${i}`, i);
        });

        panels.slice(1).forEach((p, i) => {
          const at = i;
          tl.to(p, { clipPath: 'inset(0% 0% 0% 0%)', duration: 1 }, at)
            .from(p.querySelector('[data-curtain-inner]'), { yPercent: 18, duration: 1 }, at)
            .from(p.querySelectorAll('[data-char]'), { yPercent: 90, rotateX: -95, opacity: 0, transformOrigin: '50% 100%', duration: 0.5, stagger: 0.02, ease: 'power3.out' }, at + 0.35)
            .to(bodies[i + 1].lines, { yPercent: 0, duration: 0.45, stagger: 0.06, ease: 'power3.out' }, at + 0.45)
            .to(p.querySelectorAll('[data-row]'), { opacity: 1, y: 0, duration: 0.4, stagger: 0.1, ease: 'power3.out' }, at + 0.55)
            .to(p.querySelectorAll('[data-rline]'), { scaleX: 1, duration: 0.5, stagger: 0.1, ease: 'power2.out' }, at + 0.6)
            .to(panels[i].querySelector('[data-curtain-inner]'), { scale: 0.92, opacity: 0.35, duration: 1 }, at)
            .call(() => setActive(i + 1), null, at + 0.5)
            .call(() => setActive(i), null, at + 0.45);
        });
        tl.to(fill, { scaleY: 1, duration: STAGES.length - 1, ease: 'none' }, 0);

        const clicks = dots.map((d, i) => {
          const go = () => {
            const st = tl.scrollTrigger;
            window.scrollTo({ top: st.start + (st.end - st.start) * (i / (STAGES.length - 1)), behavior: 'smooth' });
          };
          d.addEventListener('click', go);
          return () => d.removeEventListener('click', go);
        });
        return () => clicks.forEach((c) => c());
      });
    };

    if (reduce) return undefined;
    (document.fonts?.ready ?? Promise.resolve()).then(build);
    return () => { dead = true; if (mm) mm.revert(); splits.forEach((sp) => sp.revert()); };
  }, []);

  return (
    <section
      id="features"
      ref={root}
      className="relative pin:h-[100svh] pin:overflow-hidden"
    >
      {/* Progress rail (desktop pin only) */}
      <div className="pointer-events-none absolute right-5 top-1/2 z-20 hidden -translate-y-1/2 pin:block">
        <div className="relative flex flex-col items-center gap-5">
          <span aria-hidden="true" className="absolute bottom-2 top-2 w-px bg-current opacity-25 mix-blend-difference" />
          <span data-rail-fill aria-hidden="true" className="absolute bottom-2 top-2 w-px origin-top scale-y-0 bg-white mix-blend-difference" />
          {STAGES.map((s, i) => (
            <button
              key={s.name}
              type="button"
              data-rail-dot
              data-on={i === 0 ? '1' : '0'}
              aria-label={`Go to ${s.name}`}
              className="pointer-events-auto relative z-10 h-3 w-3 rounded-full bg-white mix-blend-difference transition-transform duration-500 data-[on='0']:scale-[0.55] data-[on='0']:opacity-60"
            />
          ))}
        </div>
      </div>

      {STAGES.map((s, i) => {
        const tone = CURTAIN_TONES[i % CURTAIN_TONES.length];
        return (
          <div
            key={s.name}
            data-curtain
            className={`relative py-20 sm:py-24 pin:absolute pin:inset-0 pin:py-0 ${tone.box}`}
          >
            <span
              data-ghost
              aria-hidden="true"
              className={`pointer-events-none absolute -bottom-10 right-4 select-none font-serif text-[clamp(12rem,26vw,24rem)] leading-none ${tone.dark ? 'text-paper/[0.05]' : 'text-ink/[0.05]'}`}
            >
              0{i + 1}
            </span>
            <div
              data-curtain-inner
              className="container-x relative grid gap-8 pin:h-full pin:content-center lg:grid-cols-12 lg:gap-10"
            >
              {/* Left: caption + big headline + body */}
              <div className="lg:col-span-6">
                <p className={`caption ${tone.dark ? 'text-paper/55' : 'text-taupe'}`}>
                  PLATFORM FEATURES · 0{i + 1}/0{STAGES.length}
                </p>
                <FlipChars
                  as="h3"
                  text={s.name}
                  manual
                  className="mt-6 font-serif text-[clamp(3rem,7vw,7rem)] leading-[0.95] tracking-[-0.02em]"
                />
                <p
                  data-curtain-body
                  className={`mt-6 max-w-md text-[16px] leading-relaxed ${
                    tone.dark ? 'text-paper/70' : 'text-ink/70'
                  }`}
                >
                  {s.body}
                </p>
              </div>

              {/* Right: numbered sub-cards */}
              <div className="lg:col-span-5 lg:col-start-8">
                <SubList stage={s} index={i} dark={tone.dark} compact />
              </div>
            </div>
          </div>
        );
      })}
    </section>
  );
}
