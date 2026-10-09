'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, FlipText, GridLines, Reveal, ScrubWords } from './fx';
import { Button } from './ui';
import { scrollTo } from '../lib/motion';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

// ── Statement: who we are + fanning pillar cards ──────────────────────────

const PILLAR_TONES = ['bg-card text-ink', 'bg-ink text-paper', 'bg-sand text-ink'];

const PILLARS = [
  {
    title: 'Predict',
    body: 'Paste a SMILES string or search a drug by name. The Molecule Report puts predictions, confidence, exact RDKit values, measured evidence, and the nearest approved drugs on one page.',
  },
  {
    title: 'Constrain',
    body: 'Say what good looks like. Hard limits and soft preferences live in one reusable constraint set, and every failed rule comes back with a plain-language reason.',
  },
  {
    title: 'Compare',
    body: 'Every prediction can run on the hybrid quantum model, a classical baseline, or both side by side, so the research question stays at the centre of each decision.',
  },
];

export function Statement() {
  const list = useRef(null);

  useLayoutEffect(() => {
    const mm = gsap.matchMedia(list);

    // Desktop: cards start piled on top of each other and fan out as you scroll in
    mm.add('(min-width: 768px)', () => {
      const cards = gsap.utils.toArray(list.current.children);
      gsap.fromTo(
        cards,
        {
          x: (i, el) => (1 - i) * (el.offsetWidth + 16),
          y: (i) => (i - 1) * 22,
          rotate: (i) => (i - 1) * -5,
          scale: 0.84,
        },
        {
          x: 0,
          y: 0,
          rotate: 0,
          scale: 1,
          ease: 'power2.out',
          scrollTrigger: {
            trigger: list.current,
            start: 'top 88%',
            end: 'top 32%',
            scrub: 1,
            invalidateOnRefresh: true,
          },
        }
      );
    });

    // Mobile: each card reveals individually from below
    mm.add('(max-width: 767px)', () => {
      gsap.utils.toArray(list.current.children).forEach((card) =>
        gsap.from(card, {
          y: 80,
          scale: 0.9,
          opacity: 0,
          duration: 1.1,
          ease: 'expo.out',
          immediateRender: false,
          scrollTrigger: { trigger: card, start: 'top 90%', toggleActions: 'play none none none' },
        })
      );
    });

    return () => mm.revert();
  }, []);

  return (
    <section id="manifesto" className="relative overflow-hidden py-28 lg:py-44">
      <GridLines />
      <div className="container-x relative">
        <div className="flex flex-wrap items-center justify-between gap-6">
          <Reveal as="p" className="caption text-taupe">
            WHO WE ARE
          </Reveal>
          <Reveal>
            <Button href="#features" onClick={() => scrollTo('#features')}>
              Explore Features
            </Button>
          </Reveal>
        </div>

        <ScrubWords
          text="EntangleBio turns a molecular idea into a connected trail of predictions, candidates, poses, and decisions. Every result keeps its evidence and next action close, so research moves forward without losing context."
          className="mt-14 max-w-[36ch] font-serif text-[clamp(1.8rem,3.3vw,3.2rem)] leading-[1.14] tracking-[-0.012em]"
        />

        <ol ref={list} className="mt-24 grid gap-4 md:grid-cols-3 lg:mt-32">
          {PILLARS.map((p, i) => (
            <li
              key={p.title}
              style={{ zIndex: 3 - i }}
              className={`group relative flex min-h-[300px] flex-col rounded-2xl p-8 shadow-[0_40px_80px_-50px_rgba(6,20,27,0.35)] will-change-transform lg:min-h-[360px] lg:p-10 ${PILLAR_TONES[i % 3]}`}
            >
              <span className={`caption ${i === 1 ? 'text-paper/50' : 'text-taupe'}`}>0{i + 1}</span>
              <h3 className="mt-auto font-serif text-[2.6rem] leading-none lg:text-[3rem]">
                <FlipText text={p.title} />
              </h3>
              <p className={`mt-4 max-w-xs leading-relaxed ${i === 1 ? 'text-paper/70' : 'text-ink/75'}`}>
                {p.body}
              </p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

// ── Approach: expandable accordion cards ─────────────────────────────────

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

export function Approach() {
  const [active, setActive] = useState(0);
  const list = useRef(null);

  // Stagger accordion items in on scroll — identical to Klar's Approach
  useLayoutEffect(() => {
    if (!list.current) return;
    const ctx = gsap.context(() => {
      gsap.from(list.current.children, {
        y: 60,
        opacity: 0,
        duration: 1.1,
        ease: 'expo.out',
        stagger: 0.1,
        immediateRender: false,      // ← don't flash to y:60/opacity:0 on mount
        scrollTrigger: {
          trigger: list.current,
          start: 'top 82%',
          toggleActions: 'play none none none',
        },
      });
    }, list);
    return () => ctx.revert();
  }, []);

  return (
    <section id="approach" className="relative bg-sand/60 py-28 lg:py-40">
      <div className="container-x grid gap-14 lg:grid-cols-12 lg:gap-10">
        {/* Sticky left: caption + headline + summary */}
        <div className="lg:col-span-5">
          <div className="lg:sticky lg:top-32">
            <Reveal as="p" className="caption text-taupe">
              OUR WORKFLOW
            </Reveal>
            <FlipChars
              as="h2"
              text="From molecule to informed decision."
              onScroll
              className="mt-6 font-serif text-[clamp(2.4rem,4vw,3.8rem)] font-normal leading-[1.05] tracking-[-0.015em] text-ink"
            />
            <Reveal as="p" delay={100} className="mt-6 max-w-sm leading-relaxed text-ink/80">
              A clear path from input to shortlist, with the evidence and next action visible at every step.
            </Reveal>
          </div>
        </div>

        {/* Right: expandable accordion steps */}
        <ol ref={list} className="flex flex-col gap-3 lg:col-span-7">
          {STEPS.map((s, i) => {
            const on = active === i;
            return (
              <li key={s.title}>
                <button
                  type="button"
                  aria-expanded={on}
                  onMouseEnter={() => setActive(i)}
                  onFocus={() => setActive(i)}
                  onClick={() => setActive(i)}
                  className={`w-full rounded-2xl px-6 text-left transition-[background-color,color,padding,box-shadow,transform] duration-700 ease-snap lg:px-9 ${
                    on
                      ? 'scale-[1.015] bg-ink py-9 text-paper shadow-[0_40px_80px_-40px_rgba(6,20,27,0.55)] lg:py-11'
                      : 'bg-card py-6 text-ink hover:bg-paper'
                  }`}
                >
                  <span className="flex items-center justify-between gap-6">
                    <span className="flex items-baseline gap-5">
                      <span
                        className={`caption transition-colors duration-700 ${
                          on ? 'text-paper/50' : 'text-taupe'
                        }`}
                      >
                        Step 0{i + 1}
                      </span>
                      <span className="font-serif text-[clamp(1.5rem,2.4vw,2.2rem)] leading-tight">
                        {s.title}
                      </span>
                    </span>
                    {/* Plus / × icon */}
                    <span
                      aria-hidden="true"
                      className={`relative h-4 w-4 shrink-0 transition-transform duration-700 ease-snap ${
                        on ? 'rotate-45' : ''
                      }`}
                    >
                      <span className="absolute left-0 top-1/2 h-px w-4 -translate-y-1/2 bg-current" />
                      <span className="absolute left-1/2 top-0 h-4 w-px -translate-x-1/2 bg-current" />
                    </span>
                  </span>

                  {/* Collapsible body */}
                  <span
                    className={`grid transition-[grid-template-rows,opacity] duration-700 ease-snap ${
                      on ? 'grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0'
                    }`}
                  >
                    <span className="block overflow-hidden">
                      <span className="flex items-end justify-between gap-8 pt-8">
                        <span className="block max-w-md leading-relaxed text-paper/70">
                          {s.body}
                        </span>
                        {/* Ghost index number */}
                        <span
                          aria-hidden="true"
                          className="font-serif text-[clamp(4.5rem,8vw,7.5rem)] leading-[0.8] text-paper/10"
                        >
                          0{i + 1}
                        </span>
                      </span>
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
