'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, Reveal } from './fx';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const AGENTS = [
  {
    key: 'ask',
    name: 'Ask AI',
    lead: 'Answers about the result in front of you.',
    rows: [
      ['Lives', 'On a result: a molecule, job, chart or docked pose'],
      ['Runs for', 'Seconds, streamed as it thinks'],
      ['Can do', 'Read only: predict, explain, look up, search'],
      ['Kept safe by', 'It cannot write anything'],
    ],
  },
  {
    key: 'discovery',
    name: 'Agentic Discovery',
    lead: 'Turns a research goal into a tracked campaign.',
    rows: [
      ['Lives', 'Its own section, with a live plan'],
      ['Runs for', 'Minutes to hours, even with the tab closed'],
      ['Can do', 'Reads, plus starts real jobs'],
      ['Kept safe by', 'Approval gates, a budget cap and playbooks'],
    ],
  },
];

const PLAN = [
  { title: 'Screen the uploaded library', note: 'Batch screening' },
  { title: 'Apply the project constraint set', note: 'Constraints' },
  { title: 'Dock the top candidates', note: 'Needs approval', gate: true },
  { title: 'Write the research report', note: 'Report' },
];

const CAPABILITIES = [
  { icon: 'context', title: 'Context-aware', body: 'Receives the subject on screen, so “why is this toxic?” needs no setup.' },
  { icon: 'tools', title: 'Real tool calls', body: 'Calls the same services as the website. Every number comes from the models.' },
  { icon: 'analysis', title: 'Result analysis', body: 'Explains patterns, compares candidates and summarises experiments.' },
  { icon: 'search', title: 'Cited search', body: 'Literature retrieval over PubMed abstracts plus web search, every claim cited.' },
  { icon: 'memory', title: 'Long-term memory', body: 'Facts about your work are recalled across threads.' },
  { icon: 'tracker', title: 'Workflow tracking', body: 'Discovery shows its plan as a live checklist as results arrive.' },
  { icon: 'gate', title: 'Approval gates', body: 'Anything slow or paid stops and asks before it runs.' },
  { icon: 'report', title: 'Research reports', body: 'Every number in the report links to the step that produced it.' },
];

const ICONS = {
  context: <><rect x="4" y="5" width="16" height="12" rx="2" /><path d="M8 21h8M12 17v4M8 10h3M8 13h6" /></>,
  tools: <><path d="M14.5 5.5a3.5 3.5 0 0 0 4.9 4.1l-8.8 8.8a1.8 1.8 0 0 1-2.5-2.5l8.8-8.8a3.5 3.5 0 0 0-2.4-1.6" /></>,
  analysis: <><path d="M4 19h16M7 16V11M12 16V6M17 16v-3" /></>,
  search: <><circle cx="11" cy="11" r="6" /><path d="m20 20-4.2-4.2M9 11h4" /></>,
  memory: <><path d="M12 4v16M5 8h14M5 16h14" /><rect x="3" y="4" width="18" height="16" rx="2" /></>,
  tracker: <><path d="m4 7 1.5 1.5L8 6M4 13l1.5 1.5L8 12M11 7h9M11 13h9M11 19h5" /><circle cx="6" cy="19" r="1.4" /></>,
  gate: <><rect x="5" y="10" width="14" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v2" /></>,
  report: <><path d="M7 3h7l4 4v14H7z" /><path d="M14 3v4h4M10 12h5M10 15h5M10 18h3" /></>,
};

function CapIcon({ name }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-6 w-6">
      <g data-cap-stroke fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
        {ICONS[name]}
      </g>
    </svg>
  );
}

function PlanChecklist() {
  return (
    <ol className="mt-8 space-y-2.5">
      {PLAN.map((s, i) => (
        <li key={s.title} data-plan-step className="flex items-center gap-4 rounded-xl border border-paper/10 px-4 py-3.5">
          <span className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-paper/25">
            <span data-plan-fill className="absolute inset-0 scale-0 rounded-full bg-paper" />
            <svg viewBox="0 0 12 12" className="relative h-3 w-3 text-ink">
              <path data-plan-tick d="m2.5 6.2 2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" pathLength="1" strokeDasharray="1" strokeDashoffset="1" />
            </svg>
          </span>
          <span className="min-w-0 flex-1 text-[15px] text-paper/85">{s.title}</span>
          <span
            data-plan-note
            className={`shrink-0 rounded-full border px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.08em] ${s.gate ? 'border-dashed border-paper/60 text-paper' : 'border-paper/15 text-paper/45'}`}
          >
            {String(i + 1).padStart(2, '0')} · {s.note}
          </span>
        </li>
      ))}
    </ol>
  );
}

function AskComposer() {
  const chips = ['Molecule', 'Prediction run', 'Docked pose'];
  return (
    <div className="mt-8 rounded-xl border border-ink/10 bg-paper p-4">
      <div className="flex flex-wrap gap-2">
        {chips.map((c) => (
          <span key={c} data-ask-chip className="inline-flex items-center gap-1.5 rounded-full border border-ink/15 bg-card px-3 py-1 text-[12px] text-ink/70">
            <span className="h-1.5 w-1.5 rounded-full bg-ink" />
            {c}
          </span>
        ))}
      </div>
      <p className="mt-4 text-[15px] text-ink/85">
        <span data-ask-text>Why does this candidate fail the hERG constraint?</span>
        <span className="caret" aria-hidden="true" />
      </p>
      <div className="mt-4 flex items-center justify-between border-t border-ink/10 pt-3">
        <span className="caption text-[9.5px] text-taupe">Context attached automatically</span>
        <span className="caption rounded-md bg-ink px-3 py-1 text-[9.5px] text-paper">Ask</span>
      </div>
    </div>
  );
}

export default function Intelligence() {
  const root = useRef(null);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-agent-card]', {
        y: 70,
        opacity: 0,
        duration: 1.2,
        ease: 'expo.out',
        stagger: 0.12,
        scrollTrigger: { trigger: '[data-agents]', start: 'top 82%', once: true },
      });
      gsap.from('[data-agent-row]', {
        x: -16,
        opacity: 0,
        duration: 0.8,
        ease: 'expo.out',
        stagger: 0.04,
        scrollTrigger: { trigger: '[data-agents]', start: 'top 70%', once: true },
      });
      gsap.from('[data-ask-chip]', {
        y: 10,
        opacity: 0,
        scale: 0.9,
        duration: 0.7,
        ease: 'back.out(2)',
        stagger: 0.12,
        scrollTrigger: { trigger: '[data-agents]', start: 'top 60%', once: true },
      });

      // the Discovery plan completes as you scroll, and visibly pauses at the approval gate
      const plan = gsap.timeline({
        scrollTrigger: { trigger: '[data-plan]', start: 'top 80%', end: 'bottom 45%', scrub: 0.8 },
      });
      gsap.utils.toArray('[data-plan-step]').forEach((step, i) => {
        const gate = PLAN[i].gate;
        plan
          .to(step.querySelector('[data-plan-fill]'), { scale: 1, duration: 0.5, ease: 'power2.out' }, i)
          .to(step.querySelector('[data-plan-tick]'), { strokeDashoffset: 0, duration: 0.4 }, i + 0.2)
          .to(step, { borderColor: 'rgba(243,245,247,0.35)', duration: 0.3 }, i);
        if (gate) plan.to({}, { duration: 0.8 });
      });

      gsap.from('[data-cap]', {
        y: 40,
        opacity: 0,
        duration: 1,
        ease: 'expo.out',
        stagger: { each: 0.06, grid: 'auto', from: 'start' },
        scrollTrigger: { trigger: '[data-caps]', start: 'top 85%', once: true },
      });
    }, root);
    return () => ctx.revert();
  }, []);

  const onCapEnter = (e) => {
    const strokes = e.currentTarget.querySelector('[data-cap-stroke]');
    if (!strokes || gsap.isTweening(strokes)) return;
    gsap.fromTo(strokes, { rotate: -8, scale: 0.9, transformOrigin: '50% 50%' }, { rotate: 0, scale: 1, duration: 0.7, ease: 'elastic.out(1, 0.45)' });
  };

  return (
    <section id="intelligence" ref={root} className="relative py-28 lg:py-40">
      <div className="container-x">
        <div className="grid gap-8 lg:grid-cols-12 lg:items-end">
          <div className="lg:col-span-7">
            <Reveal as="p" className="caption text-taupe">Intelligence</Reveal>
            <FlipChars as="h2" text="Two agents. One set of real tools." onScroll className="mt-6 max-w-[15ch] font-serif text-[clamp(2.6rem,5vw,4.6rem)] leading-[1.02] tracking-[-0.02em]" />
          </div>
          <Reveal as="p" delay={100} className="max-w-md leading-relaxed text-ink/70 lg:col-span-5">
            The AI is not a chat box on every page. Ask AI answers about what you are looking at; Agentic Discovery runs whole campaigns, and asks before it spends.
          </Reveal>
        </div>

        <div data-agents className="mt-16 grid gap-4 lg:mt-24 lg:grid-cols-2">
          {AGENTS.map((a) => {
            const dark = a.key === 'discovery';
            return (
              <article
                key={a.key}
                data-agent-card
                className={`flex flex-col rounded-[22px] p-7 sm:p-10 ${dark ? 'bg-ink text-paper' : 'border border-ink/10 bg-card text-ink'}`}
              >
                <p className={`caption text-[11px] ${dark ? 'text-paper/45' : 'text-taupe'}`}>{dark ? '02' : '01'}</p>
                <h3 className="mt-10 font-serif text-[clamp(2.2rem,3.4vw,3.2rem)] leading-none">{a.name}</h3>
                <p className={`mt-4 text-[17px] ${dark ? 'text-paper/70' : 'text-ink/70'}`}>{a.lead}</p>
                <dl className={`mt-8 border-t ${dark ? 'border-paper/10' : 'border-ink/10'}`}>
                  {a.rows.map(([k, v]) => (
                    <div key={k} data-agent-row className={`grid grid-cols-[7.5rem_1fr] gap-4 border-b py-3.5 text-[14.5px] ${dark ? 'border-paper/10' : 'border-ink/10'}`}>
                      <dt className={`caption pt-0.5 text-[10px] ${dark ? 'text-paper/40' : 'text-taupe'}`}>{k}</dt>
                      <dd className={dark ? 'text-paper/85' : 'text-ink/85'}>{v}</dd>
                    </div>
                  ))}
                </dl>
                <div className="mt-auto">
                  {dark ? (
                    <div data-plan>
                      <PlanChecklist />
                    </div>
                  ) : (
                    <AskComposer />
                  )}
                </div>
              </article>
            );
          })}
        </div>

        <div data-caps className="mt-20 grid border-t border-ink/10 sm:grid-cols-2 lg:mt-28 lg:grid-cols-4">
          {CAPABILITIES.map((c, i) => (
            <div
              key={c.title}
              data-cap
              onMouseEnter={onCapEnter}
              className={`group relative border-b border-ink/10 px-1 py-9 sm:px-6 ${i % 4 !== 3 ? 'lg:border-r' : ''} ${i % 2 === 0 ? 'sm:border-r lg:border-r' : 'sm:border-r-0'} ${i % 4 === 3 ? 'lg:border-r-0' : ''}`}
            >
              <span className="flex h-12 w-12 items-center justify-center rounded-full border border-ink/15 text-ink transition-colors duration-500 group-hover:border-ink group-hover:bg-ink group-hover:text-paper">
                <CapIcon name={c.icon} />
              </span>
              <h4 className="mt-7 font-serif text-[1.4rem] leading-tight">{c.title}</h4>
              <p className="mt-2 max-w-[30ch] text-[14.5px] leading-relaxed text-taupe">{c.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
