'use client';

import { useEffect } from 'react';
import gsap from 'gsap';

/** Honours the system "reduce motion" setting for every GSAP animation in the site: they still run
 * to their end state, but near-instantly, so nothing is left half-drawn and nobody is made dizzy. */
export default function MotionPrefs() {
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const apply = () => {
      gsap.globalTimeline.timeScale(mq.matches ? 50 : 1);
      document.documentElement.classList.toggle('reduce-motion', mq.matches);
    };
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);
  return null;
}
