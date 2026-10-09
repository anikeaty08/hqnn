'use client';

import { Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import { useRouter, useSearchParams } from 'next/navigation';
import gsap from 'gsap';
import { Wordmark } from '../../components/Logo';
import { FlipText } from '../../components/fx';
import { api, clearSession, getSession, setSession } from '../../lib/api';
import { HERO_MOLECULES } from '../../lib/heroMolecules';

const HeroMolecules3D = dynamic(() => import('../../components/HeroMolecules3D'), { ssr: false });

const inputClass =
  'mt-3 w-full border-0 border-b border-ink/20 bg-transparent px-0 py-3 text-[17px] outline-none transition-colors placeholder:text-stone focus:border-ink';

function LoginInner() {
  const root = useRef(null);
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get('next')?.startsWith('/app') ? params.get('next') : '/app';
  const [mode, setMode] = useState('email');
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [key, setKey] = useState('');
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [mol, setMol] = useState(0);

  useEffect(() => {
    if (getSession()) router.replace(next);
  }, [router, next]);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-login-in]', { y: 30, opacity: 0, duration: 1.05, ease: 'expo.out', stagger: 0.08 });
      gsap.from('[data-login-visual]', { clipPath: 'inset(0 100% 0 0)', duration: 1.25, ease: 'expo.inOut' });
    }, root);
    return () => ctx.revert();
  }, []);

  useLayoutEffect(() => {
    gsap.fromTo('[data-mode-pane]', { y: 12, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'expo.out' });
  }, [mode]);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setBusy(true);
    try {
      if (mode === 'email') {
        const res = await fetch('/api/auth/dev-token', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, name, remember }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data?.error?.message || 'Sign-in is unavailable right now.');
        setSession({ token: data.token, exp: data.exp, kind: 'jwt', email: data.email });
      } else {
        const token = key.trim();
        if (!token.startsWith('hq_')) throw new Error('API keys start with “hq_”.');
        setSession({ token, kind: 'api_key' });
      }
      await api('/me');
      router.replace(next);
    } catch (err) {
      clearSession();
      setError(err.message || 'Sign-in failed.');
      setBusy(false);
    }
  };

  const current = HERO_MOLECULES[mol];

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
        <section data-login-visual className="relative hidden overflow-hidden bg-sand lg:block">
          <div className="absolute inset-0 opacity-50 [background-image:linear-gradient(rgba(10,16,22,.05)_1px,transparent_1px),linear-gradient(90deg,rgba(10,16,22,.05)_1px,transparent_1px)] [background-size:72px_72px]" />
          <HeroMolecules3D align="center" introDelay={0.4} onChange={setMol} />
          <div className="pointer-events-none absolute inset-x-10 bottom-10 flex items-end justify-between">
            <div>
              <p className="caption text-[10px] text-taupe">Now forming</p>
              <p className="mt-2 font-serif text-3xl">{current.name}</p>
            </div>
            <p className="font-mono text-[11px] text-taupe">{current.formula} · {current.mw} g/mol</p>
          </div>
        </section>

        <section className="flex items-center px-5 py-28 sm:px-10 lg:px-[9vw]">
          <div className="mx-auto w-full max-w-[440px]">
            <p data-login-in className="caption text-[11px] text-taupe">Workspace access</p>
            <h1 data-login-in className="mt-6 font-serif text-[clamp(2.7rem,5vw,4.6rem)] leading-[.98] tracking-[-.025em]">Welcome back.</h1>
            <p data-login-in className="mt-5 max-w-sm leading-relaxed text-ink/65">Continue to your projects, molecules, and active discovery runs.</p>

            <div data-login-in className="mt-10 inline-flex rounded-lg border border-ink/15 p-1" role="tablist">
              {[
                ['email', 'Work email'],
                ['key', 'API key'],
              ].map(([v, l]) => (
                <button key={v} type="button" role="tab" aria-selected={mode === v} onClick={() => { setMode(v); setError(''); }} className={`caption rounded-md px-4 py-1.5 text-[10.5px] transition-colors ${mode === v ? 'bg-ink text-paper' : 'text-taupe hover:text-ink'}`}>
                  {l}
                </button>
              ))}
            </div>

            <form data-login-in onSubmit={submit} className="mt-8 space-y-7">
              <div data-mode-pane className="space-y-7">
                {mode === 'email' ? (
                  <>
                    <label className="block">
                      <span className="caption text-[10px] text-taupe">Work email</span>
                      <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className={inputClass} />
                    </label>
                    <label className="block">
                      <span className="caption text-[10px] text-taupe">Display name <span className="normal-case tracking-normal text-stone">(optional)</span></span>
                      <input type="text" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Dr. Ada Lovelace" className={inputClass} />
                    </label>
                  </>
                ) : (
                  <label className="block">
                    <span className="caption text-[10px] text-taupe">API key</span>
                    <input type="password" required autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="hq_…" className={`${inputClass} font-mono text-[15px]`} />
                    <span className="mt-2 block text-[12px] text-taupe">Create keys under Settings → API keys. Keys are shown once.</span>
                  </label>
                )}
              </div>

              {mode === 'email' && (
                <label className="flex items-center gap-2 text-[14px] text-ink/65">
                  <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="h-4 w-4 accent-ink" /> Keep me signed in for 12 hours
                </label>
              )}

              <button type="submit" disabled={busy} className="group caption relative isolate flex w-full items-center justify-center rounded-md px-7 py-3.5 text-paper before:absolute before:inset-0 before:-z-10 before:rounded-md before:bg-ink before:transition-[inset,background-color] before:duration-[450ms] before:ease-snap hover:before:-inset-1 hover:before:bg-ink-2 disabled:opacity-60">
                <FlipText text={busy ? 'Signing in…' : 'Sign in securely'} />
              </button>
              {error && <p role="alert" className="border-l-2 border-umber pl-4 text-[13px] leading-relaxed text-umber">{error}</p>}
            </form>

            <p data-login-in className="mt-12 border-t border-ink/10 pt-6 text-[12px] leading-relaxed text-taupe">Protected workspace. Predictions support research decisions and are not clinical evidence.</p>
          </div>
        </section>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
