'use client';

import { useEffect, useRef } from 'react';
import gsap from 'gsap';

export function Circuit({ svg }) {
  const ref = useRef(null);
  useEffect(() => {
    if (!ref.current) return;
    gsap.fromTo(ref.current.querySelectorAll('line, rect, circle, path'), { opacity: 0 }, { opacity: 1, duration: 0.5, stagger: { each: 0.004, from: 'start' }, ease: 'power2.out' });
  }, [svg]);
  return <div ref={ref} className="rounded-xl border border-ink/10 bg-card p-3 [&_svg]:h-auto [&_svg]:w-full [&_svg]:max-w-full [&_svg_*]:stroke-[currentColor]" dangerouslySetInnerHTML={{ __html: svg }} />;
}
