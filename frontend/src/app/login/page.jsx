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

const COPY = {
  signin: { eyebrow: 'Workspace access', title: 'Welcome back.', body: 'Continue to your projects, molecules, and active discovery runs.', cta: 'Sign in', busy: 'Signing in…' },
  signup: { eyebrow: 'New workspace', title: 'Create your account.', body: 'Your own projects, models and chats. Invite collaborators whenever you are ready.', cta: 'Create account', busy: 'Creating account…' },
  key: { eyebrow: 'Scripted access', title: 'Use an API key.', body: 'For notebooks and pipelines. A key acts as the account that created it.', cta: 'Continue with key', busy: 'Checking key…' },
};

const inputClass =
  'mt-3 w-full border-0 border-b border-ink/20 bg-transparent px-0 py-3 text-[17px] outline-none transition-colors placeholder:text-stone focus:border-ink';

function LoginInner() {
  const root = useRef(null);
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get('next')?.startsWith('/app') ? params.get('next') : '/app';
  const [mode, setMode] = useState(params.get('mode') === 'signup' ? 'signup' : 'signin');
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [reveal, setReveal] = useState(false);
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
      if (mode === 'key') {
        const token = key.trim();
        if (!token.startsWith('hq_')) throw new Error('API keys start with “hq_”.');
        setSession({ token, kind: 'api_key' });
      } else {
        const signup = mode === 'signup';
        const data = await api(signup ? '/auth/signup' : '/auth/login', {
          method: 'POST',
          auth: false,
          body: signup ? { email, password, name } : { email, password, remember },
        });
        setSession({ token: data.token, exp: data.exp, kind: 'jwt', email: data.user.email, name: data.user.name, sid: data.session_id });
      }
      await api('/me');
      router.replace(next);
    } catch (err) {
      clearSession();
      setError(err.message || 'Sign-in failed.');
      setBusy(false);
    }
  };

  const switchMode = (m) => {
    setMode(m);
    setError('');
    setPassword('');
  };
  const copy = COPY[mode];
  const strength = password.length === 0 ? null : password.length < 8 ? 'Too short' : password.length < 12 ? 'Okay' : 'Strong';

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
            <p data-login-in className="caption text-[11px] text-taupe">{copy.eyebrow}</p>
            <h1 data-login-in className="mt-6 font-serif text-[clamp(2.7rem,5vw,4.6rem)] leading-[.98] tracking-[-.025em]">{copy.title}</h1>
            <p data-login-in className="mt-5 max-w-sm leading-relaxed text-ink/65">{copy.body}</p>

            <div data-login-in className="mt-10 inline-flex rounded-lg border border-ink/15 p-1" role="tablist">
              {[
                ['signin', 'Sign in'],
                ['signup', 'Create account'],
                ['key', 'API key'],
              ].map(([v, l]) => (
                <button key={v} type="button" role="tab" aria-selected={mode === v} onClick={() => switchMode(v)} className={`caption rounded-md px-4 py-1.5 text-[10.5px] transition-colors ${mode === v ? 'bg-ink text-paper' : 'text-taupe hover:text-ink'}`}>
                  {l}
                </button>
              ))}
            </div>

            <form data-login-in onSubmit={submit} className="mt-8 space-y-7">
              <div data-mode-pane className="space-y-7">
                {mode === 'key' ? (
                  <label className="block">
                    <span className="caption text-[10px] text-taupe">API key</span>
                    <input type="password" required autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="hq_…" className={`${inputClass} font-mono text-[15px]`} />
                    <span className="mt-2 block text-[12px] text-taupe">Create keys under Account → API keys. Keys are shown once.</span>
                  </label>
                ) : (
                  <>
                    {mode === 'signup' && (
                      <label className="block">
                        <span className="caption text-[10px] text-taupe">Your name</span>
                        <input type="text" required autoComplete="name" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="Ada Lovelace" className={inputClass} />
                      </label>
                    )}
                    <label className="block">
                      <span className="caption text-[10px] text-taupe">Email</span>
                      <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className={inputClass} />
                    </label>
                    <label className="block">
                      <span className="caption flex items-center justify-between text-[10px] text-taupe">
                        Password
                        {mode === 'signup' && strength && <span className={`normal-case tracking-normal ${strength === 'Too short' ? 'text-umber' : 'text-ink/60'}`}>{strength}</span>}
                      </span>
                      <span className="relative block">
                        <input
                          type={reveal ? 'text' : 'password'}
                          aria-label="Password"
                          required
                          minLength={mode === 'signup' ? 8 : undefined}
                          maxLength={200}
                          autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder={mode === 'signup' ? 'At least 8 characters' : '••••••••'}
                          className={`${inputClass} pr-16`}
                        />
                        <button type="button" onClick={() => setReveal((r) => !r)} aria-label={reveal ? 'Hide password' : 'Show password'} className="caption absolute bottom-3 right-0 text-[10px] text-taupe hover:text-ink">
                          {reveal ? 'Hide' : 'Show'}
                        </button>
                      </span>
                    </label>
                  </>
                )}
              </div>

              {mode === 'signin' && (
                <label className="flex items-center gap-2 text-[14px] text-ink/65">
                  <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="h-4 w-4 accent-ink" /> Keep me signed in for 30 days
                </label>
              )}

              <button type="submit" disabled={busy} className="group caption relative isolate flex w-full items-center justify-center rounded-md px-7 py-3.5 text-paper before:absolute before:inset-0 before:-z-10 before:rounded-md before:bg-ink before:transition-[inset,background-color] before:duration-[450ms] before:ease-snap hover:before:-inset-1 hover:before:bg-ink-2 disabled:opacity-60">
                <FlipText text={busy ? copy.busy : copy.cta} />
              </button>
              {error && <p role="alert" className="border-l-2 border-umber pl-4 text-[13px] leading-relaxed text-umber">{error}</p>}
            </form>

            {mode !== 'key' && (
              <p data-login-in className="mt-8 text-[14px] text-ink/65">
                {mode === 'signin' ? 'New here? ' : 'Already have an account? '}
                <button type="button" onClick={() => switchMode(mode === 'signin' ? 'signup' : 'signin')} className="text-ink underline decoration-ink/30 underline-offset-4 transition-colors hover:decoration-ink">
                  {mode === 'signin' ? 'Create an account' : 'Sign in'}
                </button>
              </p>
            )}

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
