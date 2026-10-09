'use client';

import React, { useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { Wordmark } from '../../components/Logo';
import MoleculeLineArt from '../../components/MoleculeLineArt';
import { FlipText } from '../../components/fx';

export default function LoginPage() {
  const root = useRef(null);
  const [visible, setVisible] = useState(false);
  const [message, setMessage] = useState('');

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-login-in]', { y: 30, opacity: 0, duration: 1.05, ease: 'expo.out', stagger: 0.09 });
      gsap.from('[data-login-visual]', { clipPath: 'inset(0 100% 0 0)', duration: 1.25, ease: 'expo.inOut' });
    }, root);
    return () => ctx.revert();
  }, []);

  const submit = (event) => {
    event.preventDefault();
    setMessage('Secure workspace sign-in will use the configured Cognito identity provider.');
  };

  return (
    <main ref={root} className="min-h-screen bg-paper text-ink">
      <header className="fixed inset-x-0 top-0 z-30">
        <div className="container-x flex items-center justify-between py-5 lg:py-7">
          <Link href="/" aria-label="Back to EntangleBio home"><Wordmark /></Link>
          <Link href="/" className="group caption inline-flex items-center gap-3 text-[11px] text-taupe transition-colors hover:text-ink">
            <span className="transition-transform duration-300 group-hover:-translate-x-1">←</span>
            Back to site
          </Link>
        </div>
      </header>

      <div className="grid min-h-screen lg:grid-cols-2">
        <section data-login-visual className="relative hidden overflow-hidden bg-sand lg:flex lg:items-center lg:justify-center">
          <div className="absolute inset-0 opacity-40 [background-image:linear-gradient(rgba(6,20,27,.06)_1px,transparent_1px),linear-gradient(90deg,rgba(6,20,27,.06)_1px,transparent_1px)] [background-size:72px_72px]" />
          <MoleculeLineArt className="relative z-10 w-[78%] max-w-[680px] text-ink" />
          <p className="caption absolute bottom-10 left-10 text-[10px] text-taupe">ONE MOLECULE · EVERY DECISION CONNECTED</p>
        </section>

        <section className="flex items-center px-5 py-28 sm:px-10 lg:px-[10vw]">
          <div className="mx-auto w-full max-w-[440px]">
            <p data-login-in className="caption text-[11px] text-taupe">WORKSPACE ACCESS</p>
            <h1 data-login-in className="mt-6 font-serif text-[clamp(2.7rem,5vw,4.8rem)] leading-[.98] tracking-[-.025em]">Welcome back.</h1>
            <p data-login-in className="mt-5 max-w-sm leading-relaxed text-ink/65">Continue to your projects, molecules, and active discovery runs.</p>

            <form data-login-in onSubmit={submit} className="mt-12 space-y-7">
              <label className="block">
                <span className="caption text-[10px] text-taupe">WORK EMAIL</span>
                <input type="email" name="email" required autoComplete="email" placeholder="you@company.com" className="mt-3 w-full border-0 border-b border-ink/20 bg-transparent px-0 py-3 text-[17px] outline-none transition-colors placeholder:text-stone focus:border-ink" />
              </label>
              <label className="block">
                <span className="flex items-center justify-between"><span className="caption text-[10px] text-taupe">PASSWORD</span><button type="button" onClick={() => setVisible((value) => !value)} className="caption text-[9px] text-taupe transition-colors hover:text-ink">{visible ? 'HIDE' : 'SHOW'}</button></span>
                <input type={visible ? 'text' : 'password'} name="password" required autoComplete="current-password" placeholder="••••••••••••" className="mt-3 w-full border-0 border-b border-ink/20 bg-transparent px-0 py-3 text-[17px] outline-none transition-colors placeholder:text-stone focus:border-ink" />
              </label>

              <div className="flex items-center justify-between gap-4 text-[14px] text-ink/65">
                <label className="flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-ink" /> Keep me signed in</label>
                <a href="mailto:hello@entanglebio.ai?subject=Workspace access" className="underline decoration-ink/25 underline-offset-4 transition-colors hover:text-ink">Need access?</a>
              </div>

              <button type="submit" className="group caption relative isolate flex w-full items-center justify-center rounded-md px-7 py-3.5 text-paper before:absolute before:inset-0 before:-z-10 before:rounded-md before:bg-ink before:transition-[inset,background-color] before:duration-[450ms] before:ease-snap hover:before:-inset-1 hover:before:bg-ink-2">
                <FlipText text="Sign in securely" />
              </button>
              {message && <p role="status" className="border-l-2 border-entangle pl-4 text-[13px] leading-relaxed text-taupe">{message}</p>}
            </form>

            <p data-login-in className="mt-12 border-t border-ink/10 pt-6 text-[12px] leading-relaxed text-taupe">Protected workspace. Predictions support research decisions and are not clinical evidence.</p>
          </div>
        </section>
      </div>
    </main>
  );
}
