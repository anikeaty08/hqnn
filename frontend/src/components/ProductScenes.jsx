'use client';

import React, { useLayoutEffect, useRef } from 'react';
import dynamic from 'next/dynamic';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipChars, Reveal } from './fx';

const ProductModel = dynamic(() => import('./ProductModel'), { ssr: false });

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

function ReportVisual() {
  const metrics = [
    ['Solubility', 'High', '82%'],
    ['Bioactivity', '7.82', '71%'],
    ['Drug-likeness', '0.86', '86%'],
    ['Toxicity risk', 'Low', '24%'],
  ];
  return (
    <div data-report-visual className="grid h-full min-h-[430px] gap-6 bg-paper p-6 sm:grid-cols-[1.05fr_.95fr] sm:p-8">
      <div className="flex flex-col rounded-xl border border-ink/10 bg-card p-5 sm:p-7">
        <div className="flex items-center justify-between border-b border-ink/10 pb-4">
          <span className="caption text-[10px] text-taupe">MOLECULE REPORT / EB-047</span>
          <span className="h-2.5 w-2.5 rounded-full bg-entangle" />
        </div>
        <div className="flex flex-1 items-center justify-center py-8">
          <svg viewBox="0 0 260 220" className="h-auto w-full max-w-[290px] text-ink" aria-hidden="true">
            <g fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
              <path d="M55 110 92 48h72l38 62-38 62H92Z" />
              <path d="m66 110 32-52h59l32 52-32 52H98Z" opacity=".28" />
              <path d="M202 110h34M55 110H24M92 48 73 16M164 48l18-31M164 172l20 31" />
            </g>
            {[[55,110],[92,48],[164,48],[202,110],[164,172],[92,172],[236,110],[24,110],[73,16],[182,17],[184,203]].map(([x,y],i)=><circle key={i} cx={x} cy={y} r={i===6?6:4.5} fill={i===6?'#e8322b':'currentColor'} />)}
          </svg>
        </div>
        <div className="grid grid-cols-3 border-t border-ink/10 pt-4 text-center">
          <div><p className="caption text-[9px] text-taupe">MW</p><p className="mt-1 font-serif text-xl">319.31</p></div>
          <div className="border-x border-ink/10"><p className="caption text-[9px] text-taupe">LOGP</p><p className="mt-1 font-serif text-xl">1.84</p></div>
          <div><p className="caption text-[9px] text-taupe">TPSA</p><p className="mt-1 font-serif text-xl">98.42</p></div>
        </div>
      </div>
      <div className="flex flex-col justify-center gap-3">
        {metrics.map(([name, value, width], index) => (
          <div key={name} data-report-metric className="border-b border-ink/10 py-4">
            <div className="flex items-baseline justify-between gap-4"><span className="text-[14px] text-ink/65">{name}</span><strong className="font-serif text-2xl font-normal">{value}</strong></div>
            <div className="mt-3 h-1 overflow-hidden bg-sand"><div className={`h-full ${index === 3 ? 'bg-entangle' : 'bg-ink'}`} style={{ width }} /></div>
          </div>
        ))}
      </div>
    </div>
  );
}

const notes = [
  ['Lead 047', 'passed all hard constraints', '-5deg', '7%', '12%'],
  ['Round 08', '42 valid structures retained', '4deg', '36%', '8%'],
  ['hERG', 'risk stays below threshold', '-2deg', '62%', '16%'],
  ['Novelty', 'scaffold distance improved', '5deg', '17%', '53%'],
  ['Affinity', 'top pose: −9.1 kcal/mol', '-4deg', '49%', '57%'],
  ['Decision', 'shortlist 12 candidates', '2deg', '69%', '48%'],
];

function CandidateWall() {
  return (
    <div data-candidate-wall className="relative h-full min-h-[430px] overflow-hidden bg-[#f3f2ef] p-6">
      <div className="absolute inset-x-8 top-7 flex items-center justify-between border-b border-ink/10 pb-4"><span className="caption text-[10px] text-taupe">GENERATIVE STUDIO / LIVE ROUND</span><span className="font-mono text-[10px] text-ink/50">008 / 012</span></div>
      {notes.map(([title, body, rotate, left, top], index) => (
        <div key={title} data-candidate-card className="absolute w-[38%] min-w-[180px] rounded-xl border border-ink/10 bg-card p-5 shadow-[0_22px_36px_-26px_rgba(6,20,27,.55)] transition-[transform,box-shadow] duration-500 hover:z-20 hover:scale-105 hover:rotate-0 hover:shadow-[0_28px_44px_-24px_rgba(6,20,27,.5)]" style={{ left, top, transform: `rotate(${rotate})`, zIndex: index + 1 }}>
          <p className="caption text-[9px] text-taupe">0{index + 1} / {title}</p>
          <p className="mt-4 font-serif text-[clamp(1.15rem,2vw,1.7rem)] leading-[1.06] text-ink">{body}</p>
          <span className={`mt-4 block h-1.5 rounded-full ${index === 5 ? 'bg-entangle/60' : 'bg-ink/15'}`} style={{ width: `${48 + index * 7}%` }} />
        </div>
      ))}
    </div>
  );
}

function DockingVisual() {
  const root = useRef(null);

  useLayoutEffect(() => {
    const ctx = gsap.context(() => {
      gsap.timeline({
        scrollTrigger: { trigger: root.current, start: 'top 76%', toggleActions: 'play none none reverse' },
      })
        .from('[data-product-model]', { scale: 0.78, rotate: -5, opacity: 0, duration: 1.35, ease: 'expo.out' })
        .from('[data-dock-label]', { y: 10, opacity: 0, duration: 0.55, stagger: 0.08, ease: 'power3.out' }, '-=.45');
    }, root);
    return () => ctx.revert();
  }, []);

  return (
    <div ref={root} className="relative h-full min-h-[430px] overflow-hidden bg-sand">
      <div className="absolute inset-x-6 top-6 z-10 flex items-center justify-between sm:inset-x-8 sm:top-8"><span className="caption text-[10px] text-taupe">DOCKING / BINDING POSE</span><span className="font-mono text-[10px] text-ink/45">POSE 01</span></div>
      <div data-product-model className="absolute inset-0 origin-center"><ProductModel /></div>
      <div data-dock-label className="pointer-events-none absolute right-[12%] top-[24%] border-l-2 border-entangle pl-3 font-mono text-[10px] text-ink/55">SER 189 · 2.1 Å</div>
      <div data-dock-label className="pointer-events-none absolute left-[14%] top-[43%] border-l-2 border-ink/30 pl-3 font-mono text-[10px] text-ink/55">ASP 102 · 2.8 Å</div>
      <div className="pointer-events-none absolute bottom-6 left-6 z-10 grid grid-cols-3 overflow-hidden rounded-xl border border-ink/10 bg-paper/90 backdrop-blur sm:bottom-8 sm:left-8">
        {[['Affinity','−9.1'],['Contacts','14'],['Pose','01']].map(([label,value],index)=><div key={label} className={`px-4 py-3 ${index ? 'border-l border-ink/10' : ''}`}><p className="caption text-[8px] text-taupe">{label}</p><p className="mt-1 font-serif text-lg">{value}</p></div>)}
      </div>
    </div>
  );
}

function CampaignVisual() {
  const steps = [
    ['01', 'Screen 5,000 candidates', 'Complete'],
    ['02', 'Apply toxicity constraints', 'Complete'],
    ['03', 'Dock top-ranked leads', 'Running'],
    ['04', 'Approve 3D render', 'Approval'],
  ];
  return (
    <div data-campaign-visual className="grid h-full min-h-[430px] content-center bg-paper p-6 sm:p-10">
      <div className="mx-auto w-full max-w-3xl overflow-hidden rounded-xl border border-ink/10 bg-card">
        <div className="flex items-center justify-between border-b border-ink/10 px-5 py-4"><span className="caption text-[10px]">DISCOVERY RUN / BACE-1</span><span className="h-2 w-2 animate-pulse rounded-full bg-entangle" /></div>
        {steps.map(([number, title, status]) => (
          <div key={number} data-campaign-row className="group grid grid-cols-[2.5rem_1fr_auto] items-center gap-3 border-b border-ink/10 px-5 py-5 last:border-0 transition-colors hover:bg-sand/55">
            <span className="caption text-[10px] text-taupe">{number}</span><span className="font-serif text-[clamp(1.05rem,2vw,1.55rem)]">{title}</span>
            <span className={`rounded-full border px-3 py-1 font-mono text-[9px] uppercase tracking-[.08em] ${status === 'Approval' ? 'border-entangle/40 text-entangle' : status === 'Running' ? 'border-ink/30 text-ink' : 'border-stone text-taupe'}`}>{status}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const questions = [
  ['Why did this candidate move up?', '-5deg', '5%', '14%', 'bg-[#dfeecf]'],
  ['Which atoms are driving the risk?', '3deg', '35%', '8%', 'bg-[#cfe7fb]'],
  ['What changed from round seven?', '-2deg', '61%', '17%', 'bg-[#f4d2df]'],
  ['Show the best pose for this lead.', '4deg', '15%', '52%', 'bg-[#f6e8a9]'],
  ['Which constraint removed this molecule?', '-4deg', '48%', '55%', 'bg-[#e4d7f1]'],
  ['What should the team test next?', '2deg', '67%', '46%', 'bg-[#f2d6bf]'],
];

function QuestionWall() {
  return (
    <div data-question-wall className="relative h-full min-h-[460px] overflow-hidden bg-[#f4f3f0] p-6">
      <div className="absolute inset-x-8 top-7 flex items-center justify-between border-b border-ink/10 pb-4">
        <span className="caption text-[10px] text-taupe">ASK ENTANGLEBIO / IN CONTEXT</span>
        <span className="font-mono text-[10px] text-ink/45">CURRENT MOLECULE · EB-047</span>
      </div>
      {questions.map(([question, rotate, left, top, highlight], index) => (
        <article
          key={question}
          data-question-card
          className="absolute w-[37%] min-w-[205px] rounded-xl border border-ink/10 bg-[#fffdf9] p-5 shadow-[0_24px_42px_-28px_rgba(6,20,27,.55)] transition-[transform,box-shadow] duration-500 hover:z-20 hover:scale-[1.035] hover:rotate-0 hover:shadow-[0_30px_50px_-26px_rgba(6,20,27,.5)] sm:p-6"
          style={{ left, top, transform: `rotate(${rotate})`, zIndex: index + 1 }}
        >
          <p className="caption text-[9px] text-taupe">QUESTION 0{index + 1}</p>
          <p className="relative mt-4 font-sans text-[clamp(1.05rem,2vw,1.55rem)] font-medium leading-[1.2] tracking-[-0.025em] text-ink">
            <span className={`absolute bottom-0 left-0 h-[42%] w-[88%] -rotate-1 ${highlight}`} aria-hidden="true" />
            <span className="relative">{question}</span>
          </p>
        </article>
      ))}
      <div className="absolute bottom-5 left-1/2 z-20 flex w-[min(90%,650px)] -translate-x-1/2 items-center gap-4 rounded-xl border border-ink/10 bg-card px-5 py-4 shadow-[0_22px_46px_-28px_rgba(6,20,27,.6)]">
        <span className="h-4 w-7 shrink-0 border-y border-ink/60" aria-hidden="true" />
        <span className="text-[14px] text-taupe">Ask about this molecule, result, or next step…</span>
        <span className="ml-auto caption text-[9px] text-entangle">ASK</span>
      </div>
    </div>
  );
}

const scenes = [
  { number: '01', title: 'See the whole molecule.', body: 'A single report keeps computed properties, model predictions, uncertainty, constraints, and evidence together.', visual: ReportVisual },
  { number: '02', title: 'Design with direction.', body: 'Generate candidates round by round, keep what passes, and make the trade-offs visible before you shortlist.', visual: CandidateWall },
  { number: '03', title: 'Inspect the pose.', body: 'Move from a ranked candidate to its binding pose, contacts, and Blender-rendered molecular view without losing context.', visual: DockingVisual },
  { number: '04', title: 'Stay in control.', body: 'Let discovery workflows do the repetitive work while approvals, cost, and every result remain visible.', visual: CampaignVisual },
  { number: '05', title: 'Ask from where you are.', body: 'Questions stay attached to the molecule and evidence already on screen, so answers begin with the right context.', visual: QuestionWall },
];

export default function ProductScenes() {
  const root = useRef(null);
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      const sheets = gsap.utils.toArray('[data-product-sheet]');
      sheets.slice(0, -1).forEach((sheet, index) => {
        gsap.to(sheet.firstElementChild, { scale: 0.91, opacity: 0.48, y: -18, transformOrigin: '50% 0%', ease: 'none', scrollTrigger: { trigger: sheets[index + 1], start: 'top 88%', end: `top top+=${105 + index * 12}`, scrub: 0.8, invalidateOnRefresh: true } });
      });
      const exit = root.current.querySelector('[data-product-exit]');
      const lastCard = sheets[sheets.length - 1]?.firstElementChild;
      if (exit && lastCard) {
        gsap.to(lastCard, {
          y: -90,
          scale: 0.88,
          opacity: 0,
          transformOrigin: '50% 0%',
          ease: 'none',
          scrollTrigger: { trigger: exit, start: 'top bottom', end: 'top 65%', scrub: 0.9 },
        });
      }

      const reveals = [
        ['[data-report-visual]', '[data-report-metric]', { x: 34 }],
        ['[data-candidate-wall]', '[data-candidate-card]', { y: 78, rotate: () => gsap.utils.random(-10, 10) }],
        ['[data-campaign-visual]', '[data-campaign-row]', { x: 42 }],
        ['[data-question-wall]', '[data-question-card]', { y: 92, rotate: () => gsap.utils.random(-12, 12) }],
      ];
      reveals.forEach(([triggerSelector, targetSelector, movement]) => {
        const trigger = root.current.querySelector(triggerSelector);
        const targets = root.current.querySelectorAll(targetSelector);
        if (!trigger || !targets.length) return;
        gsap.from(targets, {
          ...movement,
          opacity: 0,
          duration: 1.05,
          ease: 'expo.out',
          stagger: { each: 0.075, from: 'random' },
          immediateRender: false,
          scrollTrigger: { trigger, start: 'top 78%', toggleActions: 'play none none reverse' },
        });
      });
    }, root);
    return () => {
      ctx.revert();
    };
  }, []);

  return (
    <section id="product" ref={root} className="container-x pt-28 lg:pt-40">
      <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div><Reveal as="p" className="caption text-taupe">INSIDE THE PRODUCT</Reveal><FlipChars as="h2" text="Built around the decision." onScroll className="mt-6 max-w-[14ch] font-serif text-[clamp(2.6rem,5vw,4.6rem)] leading-[1.02] tracking-[-0.02em]" /></div>
        <Reveal as="p" delay={100} className="max-w-sm leading-relaxed text-ink/70">One molecule. One trail of evidence. Every next step connected.</Reveal>
      </div>
      <ol className="mt-16 pb-[16vh]">
        {scenes.map((scene, index) => {
          const Visual = scene.visual;
          return (
            <li key={scene.number} data-product-sheet className="sticky mb-8 last:mb-0" style={{ top: `calc(9vh + ${index * 16}px)`, zIndex: index + 1 }}>
              <article className="overflow-hidden rounded-2xl border border-ink/10 bg-card shadow-[0_38px_80px_-50px_rgba(6,20,27,.45)] will-change-transform">
                <div className="grid border-b border-ink/10 p-6 sm:p-8 lg:grid-cols-12 lg:gap-10">
                  <span className="caption text-taupe lg:col-span-1">{scene.number}</span>
                  <h3 className="mt-4 font-serif text-[clamp(2rem,3.5vw,3.5rem)] leading-none lg:col-span-5 lg:mt-0">{scene.title}</h3>
                  <p className="mt-5 max-w-lg leading-relaxed text-ink/70 lg:col-span-5 lg:col-start-8 lg:mt-0">{scene.body}</p>
                </div>
                <Visual />
              </article>
            </li>
          );
        })}
      </ol>
      <div id="product-exit" data-product-exit className="h-[14vh] min-h-[100px]" />
    </section>
  );
}
