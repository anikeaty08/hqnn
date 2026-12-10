'use client';

import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

const SCRAMBLE_CHARS = 'ENTANGLEBIO01∙/+';

export function useScramble(text, { duration = 0.7 } = {}) {
  const ref = useRef(null);
  const run = useCallback(() => {
    if (!ref.current) return;
    const original = text;
    let iteration = 0;
    const interval = setInterval(() => {
      if (!ref.current) {
        clearInterval(interval);
        return;
      }
      ref.current.innerText = original
        .split('')
        .map((letter, index) => {
          if (index < iteration) return original[index];
          return SCRAMBLE_CHARS[Math.floor(Math.random() * SCRAMBLE_CHARS.length)];
        })
        .join('');

      if (iteration >= original.length) {
        clearInterval(interval);
      }
      iteration += 1 / 3;
    }, 30);
  }, [text]);

  return [ref, run];
}

export function Scramble({ text, className = '', as: Tag = 'span' }) {
  const [ref, run] = useScramble(text);
  return (
    <Tag ref={ref} onMouseEnter={run} onFocus={run} className={className}>
      {text}
    </Tag>
  );
}

export function FlipText({ text, className = '', stagger = 14 }) {
  let n = 0;
  const words = text.split(' ');
  return (
    <span className={`relative ${className}`}>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true" className="select-none">
        {words.map((w, wi) => (
          <span key={wi}>
            <span className="inline-flex overflow-hidden align-bottom [perspective:400px]">
              {[...w].map((c) => {
                const style = { transitionDelay: `${n++ * stagger}ms` };
                return (
                  <span key={n} className="relative inline-block">
                    <span
                      className="inline-block origin-[50%_100%] transition-[translate,rotate] duration-[550ms] ease-snap group-hover:-translate-y-full group-hover:[rotate:x_70deg]"
                      style={style}
                    >
                      {c}
                    </span>
                    <span
                      className="absolute left-0 top-full inline-block origin-[50%_0%] [rotate:x_-70deg] transition-[translate,rotate] duration-[550ms] ease-snap group-hover:-translate-y-full group-hover:[rotate:x_0deg]"
                      style={style}
                    >
                      {c}
                    </span>
                  </span>
                );
              })}
            </span>
            {wi < words.length - 1 ? ' ' : ''}
          </span>
        ))}
      </span>
    </span>
  );
}

/**
 * Large title split into characters. Characters flip into place (3D) on load, or once when the
 * title scrolls into view with `onScroll`; each character flips over again when the pointer touches it.
 */
export function FlipChars({ text, as: Tag = 'h1', className = '', delay = 0, onScroll = false, manual = false }) {
  const ref = useRef(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const chars = el.querySelectorAll('[data-char]');
    const ctx = gsap.context(() => {
      if (manual) return; // a parent timeline animates the characters
      const intro = {
        yPercent: 90,
        rotateX: -95,
        opacity: 0,
        transformOrigin: '50% 100%',
        duration: 1.3,
        ease: 'expo.out',
        stagger: 0.028,
        delay,
      };
      if (onScroll) gsap.from(chars, { ...intro, scrollTrigger: { trigger: el, start: 'top bottom-=60', once: true } });
      else gsap.from(chars, intro);
    }, el);

    const flip = (e) => {
      const c = e.target.closest('[data-char]');
      if (!c || gsap.isTweening(c)) return;
      gsap.fromTo(c, { rotateX: 0 }, { rotateX: 360, duration: 0.9, ease: 'power3.inOut', transformOrigin: '50% 55%' });
    };
    el.addEventListener('mouseover', flip);
    return () => {
      el.removeEventListener('mouseover', flip);
      ctx.revert();
    };
  }, [delay, onScroll, manual]);

  const words = text.split(' ');
  return (
    <Tag ref={ref} className={className} aria-label={text}>
      {words.map((w, wi) => (
        <span key={wi} aria-hidden="true" className="inline-block whitespace-nowrap [perspective:900px]">
          {[...w].map((c, ci) => (
            <span key={ci} data-char className="inline-block will-change-transform">
              {c}
            </span>
          ))}
          {wi < words.length - 1 && <span className="inline-block">&nbsp;</span>}
        </span>
      ))}
    </Tag>
  );
}

export function Reveal({ as: Tag = 'div', delay = 0, y = 30, className = '', children, ...rest }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (!ref.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from(ref.current, {
        y,
        opacity: 0,
        duration: 1.1,
        ease: 'expo.out',
        delay: delay / 1000,
        scrollTrigger: { trigger: ref.current, start: 'top 90%', once: true },
      });
    }, ref);
    return () => ctx.revert();
  }, [delay, y]);

  return (
    <Tag ref={ref} className={className} {...rest}>
      {children}
    </Tag>
  );
}

/** A large statement whose lines rise into place once, as the paragraph enters view. */
export function ScrubWords({ text, as: Tag = 'p', className = '' }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (!ref.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from(ref.current.querySelectorAll('[data-word-inner]'), {
        yPercent: 110,
        duration: 1,
        ease: 'expo.out',
        stagger: 0.012,
        scrollTrigger: { trigger: ref.current, start: 'top 82%', once: true },
      });
    }, ref);
    return () => ctx.revert();
  }, []);

  return (
    <Tag ref={ref} className={className}>
      <span className="sr-only">{text}</span>
      {text.split(' ').map((w, i) => (
        <span key={i} aria-hidden="true" className="inline-block overflow-hidden pb-[0.1em] align-bottom">
          <span data-word-inner className="inline-block">{w}</span>&nbsp;
        </span>
      ))}
    </Tag>
  );
}

export function TypedWord({ words, delay = 0, className = '' }) {
  const [text, setText] = useState(words[0]);
  const [typing, setTyping] = useState(false);

  useEffect(() => {
    let timer = 0;
    let i = 0;
    const type = (word, n) => {
      setText(word.slice(0, n));
      if (n < word.length) {
        timer = setTimeout(() => type(word, n + 1), 60 + Math.random() * 50);
      } else {
        timer = setTimeout(() => erase(word, word.length), 2400);
      }
    };
    const erase = (word, n) => {
      setText(word.slice(0, n));
      if (n > 0) {
        timer = setTimeout(() => erase(word, n - 1), 28);
      } else {
        i = (i + 1) % words.length;
        timer = setTimeout(() => type(words[i], 1), 260);
      }
    };
    setText('');
    setTyping(true);
    timer = setTimeout(() => type(words[0], 1), delay * 1000);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [words.join('|'), delay]);

  return (
    <span className={className}>
      {text.endsWith('.') ? (
        <>
          {text.slice(0, -1)}
          <span className="text-taupe">.</span>
        </>
      ) : (
        text || '\u200b'
      )}
      {typing && <span className="caret" aria-hidden="true" />}
    </span>
  );
}

export function GridLines() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0">
      <div className="container-x grid h-full grid-cols-4 lg:grid-cols-12">
        {Array.from({ length: 12 }, (_, i) => (
          <span
            key={i}
            className={`border-l border-ink/[0.05] ${i === 11 ? 'border-r' : ''} ${
              i >= 4 ? 'hidden lg:block' : ''
            } ${i === 3 ? 'border-r lg:border-r-0' : ''}`}
          />
        ))}
      </div>
    </div>
  );
}
