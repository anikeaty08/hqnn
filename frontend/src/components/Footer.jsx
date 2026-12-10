'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { DotWordPlay } from './Logo';
import { FlipChars, FlipText, Scramble } from './fx';
import { Button, Chevron } from './ui';
import { scrollTo } from '../lib/motion';

if (typeof window !== 'undefined') gsap.registerPlugin(ScrollTrigger);

const REPO = 'https://github.com/supratik24/hqnn';
const ext = { target: '_blank', rel: 'noopener noreferrer' };

const PLATFORM = [
  { label: 'Features', href: '#features' },
  { label: 'Workflow', href: '#approach' },
  { label: 'Intelligence', href: '#intelligence' },
];

const MODULES = [
  { label: 'Predict', href: '/app/predict' },
  { label: 'Batch Screening', href: '/app/screening' },
  { label: 'Generative Studio', href: '/app/studio' },
  { label: 'Docking & 3D', href: '/app/docking' },
  { label: 'Quantum Lab', href: '/app/lab' },
];

function Col({ title, children, className = '' }) {
  return (
    <div className={className}>
      <p className="caption text-[11px] text-taupe">{title}</p>
      <div className="mt-6">{children}</div>
    </div>
  );
}

function FooterLink({ href, children, external }) {
  const onClick = (e) => {
    if (href.startsWith('#')) {
      e.preventDefault();
      scrollTo(href);
    }
  };
  return (
    <a href={href} onClick={onClick} {...(external ? ext : {})} className="group inline-block text-paper/80 transition-colors hover:text-paper">
      <FlipText text={children} stagger={12} />
    </a>
  );
}

/** The footer sits "under" the page and slides up into place as the page lifts away. */
export default function Footer() {
  const root = useRef(null);
  const inner = useRef(null);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from(inner.current, {
        yPercent: -22,
        opacity: 0.3,
        ease: 'none',
        scrollTrigger: { trigger: root.current, start: 'top bottom', end: 'top 15%', scrub: true },
      });
    }, root);
    return () => ctx.revert();
  }, []);

  return (
    <footer id="site-footer" ref={root} className="relative -mt-[28px] overflow-hidden bg-ink pt-[28px] text-stone">
      <div ref={inner}>
        <div className="container-x pt-24 lg:pt-32">
          <p className="caption text-[11px] text-taupe">Ready to accelerate discovery?</p>
          <FlipChars as="p" text="Move every molecule forward." onScroll className="mt-8 max-w-[19ch] font-serif text-[clamp(2.4rem,5.4vw,5.2rem)] leading-[1.04] text-paper" />
          <div className="mt-12">
            <Button href="/login" variant="light">Enter workspace</Button>
          </div>
        </div>

        <div className="container-x mt-24 grid gap-12 border-t border-paper/10 pt-14 sm:grid-cols-2 lg:grid-cols-12">
          <Col title="About EntangleBio" className="sm:col-span-2 lg:col-span-5">
            <p className="max-w-sm leading-relaxed text-paper/75">
              A connected molecular discovery workspace: hybrid quantum predictions beside classical baselines, generative design, docking, and agents that ask before they spend.
            </p>
          </Col>
          <Col title="Platform" className="lg:col-span-2 lg:col-start-7">
            <ul className="space-y-3">
              {PLATFORM.map((l) => (
                <li key={l.label}><FooterLink href={l.href}>{l.label}</FooterLink></li>
              ))}
            </ul>
          </Col>
          <Col title="Modules" className="lg:col-span-2">
            <ul className="space-y-3">
              {MODULES.map((m) => (
                <li key={m.label}>
                  <a href={m.href} className="text-paper/80 transition-colors hover:text-paper">
                    <Scramble text={m.label} />
                  </a>
                </li>
              ))}
            </ul>
          </Col>
          <Col title="Connect" className="lg:col-span-2">
            <ul className="space-y-3">
              <li><FooterLink href={REPO} external>GitHub</FooterLink></li>
              <li><FooterLink href={`${REPO}/tree/main/docs/design`} external>Design notes</FooterLink></li>
              <li><FooterLink href="/login">Sign in</FooterLink></li>
            </ul>
          </Col>
        </div>

        <div className="container-x mt-24">
          <DotWordPlay />
        </div>

        <div className="container-x mt-12 flex flex-col gap-4 border-t border-paper/10 py-7 sm:flex-row sm:items-center sm:justify-between">
          <p className="caption text-[11px] text-taupe">
            © {new Date().getFullYear()} EntangleBio <span className="mx-2">•</span> Predictions are screening aids, not clinical evidence
          </p>
          <button type="button" onClick={() => scrollTo(0)} className="caption group inline-flex items-center gap-2 text-[11px] text-taupe transition-colors hover:text-paper">
            <FlipText text="Back to top" stagger={12} />
            <Chevron className="h-3 w-3 -rotate-90 transition-transform duration-300 group-hover:-translate-y-1" />
          </button>
        </div>
      </div>
    </footer>
  );
}
