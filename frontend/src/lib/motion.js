'use client';

import Lenis from 'lenis';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

let lenisInstance = null;

export function initSmoothScroll() {
  if (typeof window === 'undefined' || lenisInstance) return lenisInstance;

  lenisInstance = new Lenis({
    duration: 1.2,
    easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
    smoothWheel: true,
    wheelMultiplier: 1.0,
    touchMultiplier: 1.8,
  });

  lenisInstance.on('scroll', ScrollTrigger.update);

  gsap.ticker.add((time) => {
    lenisInstance.raf(time * 1000);
  });

  gsap.ticker.lagSmoothing(0);

  return lenisInstance;
}

export function getLenis() {
  return lenisInstance;
}

/** Smooth-scroll to a selector, element or y offset. A pinned element is reached through its
 * pin-spacer, otherwise the scroll would land partway through the pin. */
export function scrollTo(target) {
  if (typeof window === 'undefined') return;
  let y = target;
  if (typeof target !== 'number') {
    const el = typeof target === 'string' ? document.querySelector(target) : target;
    if (!el) return;
    const anchor = el.parentElement?.classList.contains('pin-spacer') ? el.parentElement : el;
    y = anchor.getBoundingClientRect().top + window.scrollY;
  }
  if (lenisInstance) lenisInstance.scrollTo(y, { duration: 1.4 });
  else window.scrollTo({ top: y, behavior: 'smooth' });
}

export { gsap, ScrollTrigger };
