'use client';

import React, { useLayoutEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Wordmark } from './Logo';
import { FlipChars, FlipText, Scramble } from './fx';
import { Button, Chevron } from './ui';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

// ── Internal primitives ───────────────────────────────────────────────────

function Col({ title, children, className = '' }) {
  return (
    <div className={className}>
      <p className="caption text-[11px] text-paper/40">{title}</p>
      <div className="mt-6">{children}</div>
    </div>
  );
}

const EXT = { target: '_blank', rel: 'noopener noreferrer' };

function FooterLink({ href, children, external }) {
  return (
    <a
      href={href}
      {...(external ? EXT : {})}
      className="group inline-block text-paper/75 transition-colors hover:text-paper"
    >
      <FlipText text={children} stagger={12} />
    </a>
  );
}

// ── Footer ────────────────────────────────────────────────────────────────

/**
 * Exact Klar footer pattern:
 *  - Sits "under" the page via negative margin-top so the main card lifts off it
 *  - Inner div slides up with a parallax scroll tween
 *  - Big serif CTA above the grid
 *  - 4-column link grid (Vision · Platform · Contact · Connect)
 *  - Full-width molecular wordmark
 *  - Fine copyright bar + back-to-top
 */
export default function Footer() {
  const root = useRef(null);
  const inner = useRef(null);

  useLayoutEffect(() => {
    const ctx = gsap.context(() => {
      // Parallax slide-up: inner content starts lower and rises as the footer enters view
      gsap.from(inner.current, {
        yPercent: 12,
        opacity: 0.55,
        ease: 'none',
        scrollTrigger: {
          trigger: root.current,
          start: 'top bottom',
          end: 'top 28%',
          scrub: 0.8,
        },
      });
    }, root);
    return () => ctx.revert();
  }, []);

  const platform = [
    { label: 'Platform', href: '#features' },
    { label: 'Workflow', href: '#approach' },
    { label: 'Product', href: '#product' },
    { label: 'Sign in', href: '/login' },
  ];

  const company = [
    { label: 'Approach', href: '#approach' },
    { label: 'GitHub', href: 'https://github.com/aniketsrinivasan/hqnn', external: true },
    { label: 'Docs', href: '#' },
  ];

  return (
    <footer
      id="site-footer"
      ref={root}
      className="relative -mt-[28px] overflow-hidden bg-ink pt-[28px] text-stone"
    >
      <div ref={inner}>
        {/* ── Big CTA ────────────────────────────────────────────────── */}
        <div className="container-x pt-24 lg:pt-32">
          <p className="caption text-[11px] text-paper/40">READY TO ACCELERATE DISCOVERY?</p>
          <FlipChars
            as="p"
            text="Move every molecule forward."
            onScroll
            className="mt-8 max-w-[19ch] font-serif text-[clamp(2.4rem,5.4vw,5.2rem)] leading-[1.04] text-paper"
          />
          <div className="mt-12">
            <Button
              href="/login"
              variant="light"
            >
              Enter workspace
            </Button>
          </div>
        </div>

        {/* ── Link grid ──────────────────────────────────────────────── */}
        <div className="container-x mt-24 grid gap-12 border-t border-paper/10 pt-14 sm:grid-cols-2 lg:grid-cols-12">
          {/* Vision blurb */}
          <Col title="ABOUT ENTANGLEBIO" className="sm:col-span-2 lg:col-span-5">
            <p className="max-w-sm leading-relaxed text-paper/70">
              A connected molecular discovery workspace for prediction, design, docking, and human-guided decisions.
            </p>
            <p className="mt-6 caption text-[11px] text-paper/35">
              PREDICT · DESIGN · DOCK · DECIDE
            </p>
          </Col>

          {/* Platform links */}
          <Col title="PLATFORM" className="lg:col-span-2 lg:col-start-7">
            <ul className="space-y-3">
              {platform.map((l) => (
                <li key={l.label}>
                  <FooterLink href={l.href}>{l.label}</FooterLink>
                </li>
              ))}
            </ul>
          </Col>

          {/* Company links */}
          <Col title="COMPANY" className="lg:col-span-2">
            <ul className="space-y-3">
              {company.map((l) => (
                <li key={l.label}>
                  <FooterLink href={l.href} external={l.external}>{l.label}</FooterLink>
                </li>
              ))}
            </ul>
          </Col>

          {/* Connect */}
          <Col title="CONNECT" className="lg:col-span-2">
            <ul className="space-y-3">
              <li>
                <FooterLink href="mailto:hello@entanglebio.ai">hello@entanglebio.ai</FooterLink>
              </li>
              <li>
                <FooterLink href="https://github.com/aniketsrinivasan/hqnn" external>
                  GitHub
                </FooterLink>
              </li>
              <li>
                <FooterLink href="https://linkedin.com" external>
                  LinkedIn
                </FooterLink>
              </li>
            </ul>
          </Col>
        </div>

        {/* ── Full-width wordmark ─────────────────────────────────────── */}
        <div className="container-x mt-24 border-t border-paper/10 pt-12">
          <Wordmark tone="light" large className="w-full opacity-90" />
        </div>

        {/* ── Bottom bar ─────────────────────────────────────────────── */}
        <div className="container-x mt-12 flex flex-col gap-4 border-t border-paper/10 py-7 sm:flex-row sm:items-center sm:justify-between">
          <p className="caption text-[11px] text-paper/35">
            © {new Date().getFullYear()} EntangleBio
            <span className="mx-2">•</span>
            hello@entanglebio.ai
          </p>
          <a
            href="#top"
            className="caption group inline-flex items-center gap-2 text-[11px] text-paper/35 transition-colors hover:text-paper"
            onClick={(e) => {
              e.preventDefault();
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
          >
            <FlipText text="Back to top" stagger={12} />
            <Chevron className="h-3 w-3 -rotate-90 transition-transform duration-300 group-hover:-translate-y-1" />
          </a>
        </div>
      </div>
    </footer>
  );
}
