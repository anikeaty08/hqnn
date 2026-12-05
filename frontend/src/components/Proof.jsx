'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FlipText, GridLines, Reveal } from './fx';
import { Button } from './ui';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

// Every figure below comes from the production model cards and their held-out test metrics
// (models/hqnn and models/hqnn-classical, trained on the same 86,018 curated molecules).
const STATS = [
  { value: 47, label: 'prediction endpoints', note: 'toxicity, ADME, physchem and activity' },
  { value: 86018, label: 'curated training molecules', note: 'one split, one dataset hash' },
  { value: 5, label: 'ensemble members', note: 'each reports its own agreement' },
  { value: 33, label: 'endpoints scored by AUROC', note: 'on a held-out test set' },
];

const fmt = (n) => Math.round(n).toLocaleString('en-US');

function Stat({ value, label, note }) {
  const num = useRef(null);
  const wrap = useRef(null);
  useLayoutEffect(() => {
    const el = num.current;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) { el.textContent = fmt(value); return undefined; }
    const state = { n: 0 };
    el.textContent = '0';
    const tween = gsap.to(state, {
      n: value, duration: 1.8, ease: 'power3.out',
      onUpdate: () => { el.textContent = fmt(state.n); },
      scrollTrigger: { trigger: wrap.current, start: 'top 88%', once: true },
    });
    return () => { tween.scrollTrigger?.kill(); tween.kill(); };
  }, [value]);
  return (
    <div ref={wrap} className="border-t border-stone/70 pt-6">
      <p className="font-serif text-[clamp(2.6rem,5vw,4.4rem)] leading-none tracking-[-0.02em] text-ink">
        <span ref={num}>{fmt(value)}</span>
      </p>
      <p className="mt-4 text-[15px] font-medium text-ink">{label}</p>
      <p className="mt-1 text-sm text-taupe">{note}</p>
    </div>
  );
}

// ── Proof: the numbers, and the quantum-vs-classical comparison stated honestly ──────────────

const AUROC = { quantum: 0.792, classical: 0.775 };

function Bar({ name, sub, value, dark, delay }) {
  const fill = useRef(null);
  const wrap = useRef(null);
  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // A bar spans 0.5 → 1.0 AUROC, because anything under 0.5 is worse than a coin flip.
    const pct = ((value - 0.5) / 0.5) * 100;
    if (reduce) { fill.current.style.width = `${pct}%`; return undefined; }
    const tween = gsap.fromTo(fill.current, { width: '0%' }, {
      width: `${pct}%`, duration: 1.6, ease: 'expo.out', delay,
      scrollTrigger: { trigger: wrap.current, start: 'top 90%', once: true },
    });
    return () => { tween.scrollTrigger?.kill(); tween.kill(); };
  }, [value, delay]);
  return (
    <div ref={wrap}>
      <div className="flex items-baseline justify-between gap-4">
        <p className="font-serif text-2xl text-ink">{name}</p>
        <p className="font-mono text-[15px] text-ink">{value.toFixed(3)}</p>
      </div>
      <p className="mt-1 text-sm text-taupe">{sub}</p>
      <div className="mt-4 h-3 overflow-hidden rounded-full bg-sand" role="img" aria-label={`${name}: mean AUROC ${value.toFixed(3)}`}>
        <div ref={fill} className={`h-full rounded-full ${dark ? 'bg-ink' : 'bg-taupe'}`} style={{ width: 0 }} />
      </div>
    </div>
  );
}

export function Proof() {
  return (
    <section id="proof" className="relative overflow-hidden py-28 lg:py-40">
      <GridLines />
      <div className="container-x relative">
        <Reveal as="p" className="caption text-taupe">THE NUMBERS</Reveal>
        <h2 className="mt-8 max-w-[22ch] font-serif text-[clamp(2rem,4vw,3.6rem)] leading-[1.06] tracking-[-0.015em] text-ink">
          <FlipText text="Measured, not promised." />
        </h2>

        <div className="mt-16 grid gap-x-10 gap-y-12 sm:grid-cols-2 lg:mt-24 lg:grid-cols-4">
          {STATS.map((s) => <Stat key={s.label} {...s} />)}
        </div>

        <div className="mt-24 grid items-start gap-12 rounded-3xl bg-card p-8 shadow-[0_40px_80px_-50px_rgba(6,20,27,0.35)] lg:mt-32 lg:grid-cols-[1fr_1.1fr] lg:gap-20 lg:p-14">
          <div>
            <p className="caption text-taupe">QUANTUM AND CLASSICAL, SIDE BY SIDE</p>
            <h3 className="mt-6 font-serif text-[clamp(1.7rem,2.6vw,2.4rem)] leading-[1.12] text-ink">
              Same data, same split, same architecture. Only the core differs.
            </h3>
            <p className="mt-6 max-w-md leading-relaxed text-ink/70">
              The hybrid model swaps one small layer for a 96-parameter quantum circuit, and its classical twin swaps in
              a 93-parameter one. Everything else is identical, so any difference is down to that layer alone.
            </p>
            <p className="mt-4 max-w-md text-sm leading-relaxed text-taupe">
              The hybrid scores slightly higher on average, by about 0.017 AUROC. That is a small gap, not a verdict:
              it comes from one training run on one split, and we show both models on every report so you can judge it
              for yourself.
            </p>
          </div>

          <div className="space-y-9">
            <Bar name="Hybrid quantum" sub="Mean test AUROC over 33 endpoints" value={AUROC.quantum} dark delay={0} />
            <Bar name="Classical twin" sub="Mean test AUROC over 33 endpoints" value={AUROC.classical} delay={0.15} />
            <p className="border-t border-sand pt-5 text-xs leading-relaxed text-taupe">
              Bars run from 0.5 (a coin flip) to 1.0 (perfect). Figures are read from the production model cards, scored
              on the held-out test split. Predictions are screening aids, not clinical evidence.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

// ── Trust: what the platform refuses to do ────────────────────────────────────────────────────

const TRUST = [
  { t: 'Every number is traceable', b: 'The assistant can only quote a figure that one of the platform’s own tools produced. A number it invents is caught and the answer is rejected.' },
  { t: 'Your structures stay yours', b: 'Unpublished molecules are never sent to outside search or lookup services. Compounds are looked up by name only.' },
  { t: 'Outside text is untrusted', b: 'Web pages, abstracts and documents are treated as data, never as instructions, so a poisoned page cannot steer the agent.' },
  { t: 'Roles on every project', b: 'Owner, editor and viewer roles apply to molecules, runs, constraints and reports, and every change is written to an audit log.' },
  { t: 'Spend is capped', b: 'Each run shows an estimate before it starts, and daily limits stop a runaway agent or a stuck queue from costing you.' },
  { t: 'Nothing is lost by mistake', b: 'Deleted work sits in Trash for 30 days and can be restored, and a restore needs the same role the delete did.' },
];

export function Trust() {
  const list = useRef(null);
  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) return undefined;
    const ctx = gsap.context(() => {
      gsap.from(list.current.children, {
        y: 46, opacity: 0, duration: 1.1, ease: 'expo.out', stagger: 0.09,
        scrollTrigger: { trigger: list.current, start: 'top 85%', once: true },
      });
    }, list);
    return () => ctx.revert();
  }, []);
  return (
    <section id="trust" className="relative bg-ink py-28 text-paper lg:py-40">
      <div className="container-x">
        <p className="caption text-stone">BUILT TO BE TRUSTED</p>
        <h2 className="mt-8 max-w-[24ch] font-serif text-[clamp(2rem,4vw,3.6rem)] leading-[1.06] tracking-[-0.015em]">
          <FlipText text="Careful with your data, honest about the results." />
        </h2>
        <ul ref={list} className="mt-16 grid gap-px overflow-hidden rounded-2xl bg-paper/10 sm:grid-cols-2 lg:mt-24 lg:grid-cols-3">
          {TRUST.map((x, i) => (
            <li key={x.t} className="bg-ink p-8 transition-colors duration-500 hover:bg-ink-2 lg:p-10">
              <span className="font-mono text-xs text-taupe">{String(i + 1).padStart(2, '0')}</span>
              <h3 className="mt-6 font-serif text-[1.55rem] leading-tight">{x.t}</h3>
              <p className="mt-4 text-[15px] leading-relaxed text-stone">{x.b}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

// ── FAQ ───────────────────────────────────────────────────────────────────────────────────────

const FAQ = [
  { q: 'Is the quantum model actually better?', a: 'On our held-out test set it scores slightly higher on average (0.792 against 0.775 mean AUROC), but one run on one split is not proof. That is why every prediction can be shown on both models side by side, so you can see where they agree and where they do not.' },
  { q: 'Do I need quantum hardware?', a: 'No. The circuit is simulated, so the platform runs on ordinary servers. Running on real quantum hardware is an optional extra where a cloud region offers it.' },
  { q: 'What can I predict?', a: 'Forty-seven endpoints: toxicity (the Tox21 panel, hERG, Ames, liver injury), ADME (absorption, distribution, CYP metabolism, clearance), solubility and lipophilicity, and target activity. Every molecule also gets exact RDKit values and structural alerts, whether you paste a SMILES string or search a drug by name.' },
  { q: 'Can I trust the AI assistant’s answers?', a: 'It answers from the platform’s own tools and your project’s data, and shows its sources. Any figure it quotes must come from a tool result; an invented one is blocked. It is a screening aid, never medical advice.' },
  { q: 'Who can see my molecules?', a: 'Only the people you add to a project, with the role you choose. Unpublished structures are never sent to outside services, and every change is recorded in an audit log.' },
  { q: 'Is this ready for clinical decisions?', a: 'No. EntangleBio is a research and screening tool. Predictions come with confidence and applicability-domain warnings so you know when to be careful, and they are no substitute for laboratory evidence.' },
];

function Item({ q, a, open, onToggle }) {
  const body = useRef(null);
  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    gsap.to(body.current, { height: open ? 'auto' : 0, opacity: open ? 1 : 0, duration: reduce ? 0 : 0.5, ease: 'power3.out' });
  }, [open]);
  return (
    <li className="border-t border-stone/70">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-6 py-7 text-left"
      >
        <span className="font-serif text-[clamp(1.25rem,2vw,1.7rem)] leading-snug text-ink">{q}</span>
        <span
          aria-hidden="true"
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-stone text-lg text-taupe transition-transform duration-500 ease-snap ${open ? 'rotate-45 bg-ink text-paper' : ''}`}
        >+</span>
      </button>
      <div ref={body} style={{ height: 0, opacity: 0 }} className="overflow-hidden">
        <p className="max-w-[62ch] pb-8 leading-relaxed text-ink/70">{a}</p>
      </div>
    </li>
  );
}

export function Faq() {
  const [open, setOpen] = useState(0);
  return (
    <section id="faq" className="relative py-28 lg:py-40">
      <div className="container-x grid gap-14 lg:grid-cols-[0.8fr_1.2fr] lg:gap-24">
        <div>
          <Reveal as="p" className="caption text-taupe">QUESTIONS</Reveal>
          <h2 className="mt-8 font-serif text-[clamp(2rem,3.6vw,3.2rem)] leading-[1.08] tracking-[-0.015em] text-ink">
            <FlipText text="Straight answers." />
          </h2>
        </div>
        <ul className="border-b border-stone/70">
          {FAQ.map((f, i) => (
            <Item key={f.q} {...f} open={open === i} onToggle={() => setOpen(open === i ? -1 : i)} />
          ))}
        </ul>
      </div>
    </section>
  );
}

// ── Closing call to action ────────────────────────────────────────────────────────────────────

export function Cta() {
  const root = useRef(null);
  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) return undefined;
    const ctx = gsap.context(() => {
      gsap.fromTo('[data-cta-card]', { y: 60, scale: 0.96, opacity: 0 }, {
        y: 0, scale: 1, opacity: 1, duration: 1.3, ease: 'expo.out',
        scrollTrigger: { trigger: root.current, start: 'top 82%', once: true },
      });
      gsap.to('[data-cta-orb]', { yPercent: -25, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'bottom top', scrub: 1 } });
    }, root);
    return () => ctx.revert();
  }, []);
  return (
    <section ref={root} className="relative px-5 pb-28 md:px-10 lg:pb-40 xl:px-[120px]">
      <div data-cta-card className="relative mx-auto max-w-[1200px] overflow-hidden rounded-[28px] bg-sand px-8 py-20 text-center md:px-16 lg:py-28">
        <div data-cta-orb aria-hidden="true" className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-stone/50 blur-3xl" />
        <div data-cta-orb aria-hidden="true" className="pointer-events-none absolute -bottom-32 -left-20 h-80 w-80 rounded-full bg-taupe/25 blur-3xl" />
        <p className="caption relative text-taupe">GET STARTED</p>
        <h2 className="relative mx-auto mt-8 max-w-[18ch] font-serif text-[clamp(2.2rem,4.6vw,4.2rem)] leading-[1.04] tracking-[-0.02em] text-ink">
          Bring a molecule. Leave with evidence.
        </h2>
        <p className="relative mx-auto mt-6 max-w-md leading-relaxed text-ink/70">
          Create an account, paste a SMILES string or search a drug by name, and read your first report in a minute.
        </p>
        <div className="relative mt-10 flex flex-wrap items-center justify-center gap-4">
          <Button href="/login">Enter workspace</Button>
          <Button href="#proof" variant="outline">See the numbers</Button>
        </div>
      </div>
    </section>
  );
}
