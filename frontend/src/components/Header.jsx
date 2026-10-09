'use client';

import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { Wordmark } from './Logo';
import { FlipText } from './fx';
import { Button } from './ui';
import { scrollTo } from '../lib/motion';

function MenuDots({ open }) {
  return (
    <span className="grid grid-cols-3 gap-[3px]" aria-hidden="true">
      {Array.from({ length: 6 }, (_, index) => (
        <span
          key={index}
          className={`h-[6px] w-[6px] rounded-full transition-[transform,background-color] duration-500 ease-snap ${
            open
              ? index % 2
                ? 'scale-0 bg-taupe'
                : 'scale-110 bg-ink'
              : index === 2 || index === 3
                ? 'bg-entangle'
                : 'bg-taupe group-hover:bg-ink'
          }`}
          style={{ transitionDelay: `${index * 30}ms` }}
        />
      ))}
    </span>
  );
}

export default function Header() {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [hidden, setHidden] = useState(false);
  const lastY = useRef(0);
  const panel = useRef(null);
  const tl = useRef(null);

  useEffect(() => {
    const onScroll = () => {
      const y = window.scrollY;
      setScrolled(y > 40);
      const delta = y - lastY.current;
      if (y < 140 || delta < -2) setHidden(false);
      else if (y > 220 && delta > 7) setHidden(true);
      lastY.current = y;
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useLayoutEffect(() => {
    const ctx = gsap.context(() => {
      gsap.set(panel.current, { clipPath: 'inset(0 0 100% 0)', visibility: 'hidden' });
      tl.current = gsap
        .timeline({ paused: true })
        .set(panel.current, { visibility: 'visible' })
        .to(panel.current, { clipPath: 'inset(0 0 0% 0)', duration: 0.8, ease: 'expo.inOut' })
        .from(
          '[data-menu-item]',
          {
            yPercent: 120,
            rotateX: -60,
            opacity: 0,
            duration: 0.9,
            ease: 'expo.out',
            stagger: 0.06,
            transformOrigin: '50% 100%',
          },
          '-=0.35'
        )
        .from('[data-menu-foot]', { opacity: 0, y: 20, duration: 0.6 }, '-=0.6');
    }, panel);
    return () => ctx.revert();
  }, []);

  useEffect(() => {
    if (open) {
      tl.current?.timeScale(1).play();
      document.body.style.overflow = 'hidden';
    } else {
      tl.current?.timeScale(1.6).reverse();
      document.body.style.overflow = '';
    }
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  const handleLink = (e, href) => {
    if (href.startsWith('/')) {
      setOpen(false);
      return;
    }
    e.preventDefault();
    setOpen(false);
    setTimeout(() => scrollTo(href), 450);
  };

  const menuItems = [
    { label: 'Platform', href: '#features' },
    { label: 'Workflow', href: '#approach' },
    { label: 'Intelligence', href: '#intelligence' },
    { label: 'Sign in', href: '/login' },
  ];

  return (
    <>
      <header
        className={`fixed inset-x-0 top-0 z-[70] transition-transform duration-500 ease-snap ${
          hidden && !open ? '-translate-y-full' : ''
        }`}
      >
        <div
          aria-hidden="true"
          className={`absolute inset-0 border-b border-ink/5 bg-paper/95 backdrop-blur-md transition-opacity duration-500 ${
            scrolled && !open ? 'opacity-100' : 'opacity-0'
          }`}
        />
        <div className="container-x relative flex items-center justify-between py-5 lg:py-7">
          <a
            href="#top"
            onClick={(e) => handleLink(e, '#top')}
            aria-label="EntangleBio. back to top"
            className="group flex items-center gap-2"
          >
            <Wordmark />
          </a>

          {/* Centered animated dots menu toggle */}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              aria-label={open ? 'Close menu' : 'Open menu'}
              className="group flex h-11 w-11 items-center justify-center sm:absolute sm:left-1/2 sm:top-1/2 sm:-translate-x-1/2 sm:-translate-y-1/2"
            >
              <MenuDots open={open} />
            </button>
          </div>

          {/* Right Action Button */}
          <div className="hidden sm:block">
            <Button href="/login" onClick={(e) => handleLink(e, '/login')}>
              Sign in
            </Button>
          </div>
        </div>
      </header>

      {/* Full-screen menu overlay with 3D link tip (Klar style) */}
      <div
        ref={panel}
        id="site-menu"
        className="fixed inset-0 z-[60] flex flex-col bg-paper"
        aria-hidden={!open}
      >
        <div className="container-x flex flex-1 flex-col justify-between py-24 lg:py-28">
          <div className="caption text-taupe">Platform Navigation</div>

          <nav className="my-auto flex flex-col gap-4 lg:gap-6">
            {menuItems.map((item, idx) => (
              <div key={item.label} className="overflow-hidden">
                <a
                  data-menu-item
                  href={item.href}
                  onClick={(e) => handleLink(e, item.href)}
                  className="group inline-flex items-baseline gap-4 font-serif text-[clamp(2.5rem,5.5vw,5.5rem)] leading-none text-ink transition-colors hover:text-entangle"
                >
                  <span className="caption text-sm text-taupe">0{idx + 1}</span>
                  <span>{item.label}</span>
                </a>
              </div>
            ))}
          </nav>

          <div
            data-menu-foot
            className="flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-6 text-sm text-taupe"
          >
            <p>Predict · Design · Dock · Decide</p>
            <p className="caption text-[11px] text-ink">EntangleBio workspace</p>
          </div>
        </div>
      </div>
    </>
  );
}
