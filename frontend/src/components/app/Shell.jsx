'use client';

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import gsap from 'gsap';
import { api, clearSession, getSession, onSession } from '../../lib/api';
import { realtime } from '../../lib/realtime';
import { ago } from '../../lib/format';
import { Wordmark } from '../Logo';
import { Icon } from './icons';
import { ToastProvider, Spinner, cx, useToast } from './kit';
import { WorkspaceProvider, useWorkspace } from './workspace';

export const NAV = [
  {
    group: 'Workspace',
    items: [
      { href: '/app', label: 'Overview', icon: 'overview', exact: true },
      { href: '/app/projects', label: 'Projects', icon: 'project' },
      { href: '/app/jobs', label: 'Jobs', icon: 'jobs' },
    ],
  },
  {
    group: 'Research',
    items: [
      { href: '/app/predict', label: 'Predict', icon: 'predict' },
      { href: '/app/constraints', label: 'Constraints', icon: 'constraints' },
      { href: '/app/screening', label: 'Batch Screening', icon: 'screening' },
      { href: '/app/lab', label: 'Quantum Lab', icon: 'lab' },
    ],
  },
  {
    group: 'Design',
    items: [
      { href: '/app/studio', label: 'Generative Studio', icon: 'studio' },
      { href: '/app/docking', label: 'Docking & 3D', icon: 'docking' },
    ],
  },
  {
    group: 'Intelligence',
    items: [
      { href: '/app/ask', label: 'Ask AI', icon: 'ask' },
      { href: '/app/discovery', label: 'Discovery', icon: 'discovery' },
    ],
  },
  {
    group: 'Account',
    items: [
      { href: '/app/settings', label: 'Settings', icon: 'settings' },
      { href: '/app/trash', label: 'Trash', icon: 'trash' },
    ],
  },
];

const isActive = (pathname, item) => (item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`));

function Sidebar({ open, onClose }) {
  const pathname = usePathname();
  const nav = useRef(null);
  const marker = useRef(null);

  useLayoutEffect(() => {
    const el = nav.current?.querySelector('[data-active="true"]');
    if (!el || !marker.current) {
      if (marker.current) gsap.to(marker.current, { opacity: 0, duration: 0.2 });
      return;
    }
    gsap.to(marker.current, { y: el.offsetTop, height: el.offsetHeight, opacity: 1, duration: 0.65, ease: 'expo.out' });
  }, [pathname]);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-nav-item]', { x: -18, opacity: 0, duration: 0.8, ease: 'expo.out', stagger: 0.025, delay: 0.1 });
    }, nav);
    return () => ctx.revert();
  }, []);

  return (
    <>
      <div className={cx('fixed inset-0 z-[80] bg-ink/40 transition-opacity lg:hidden', open ? 'opacity-100' : 'pointer-events-none opacity-0')} onClick={onClose} />
      <aside
        className={cx(
          'fixed inset-y-0 left-0 z-[90] flex w-[256px] flex-col bg-ink text-paper transition-transform duration-500 ease-snap lg:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex items-center justify-between px-6 pb-6 pt-7">
          <Link href="/" className="flex items-center gap-2.5" aria-label="EntangleBio home">
            <Wordmark tone="light" />
          </Link>
          <button type="button" onClick={onClose} className="text-paper/60 hover:text-paper lg:hidden" aria-label="Close navigation">
            <Icon name="close" />
          </button>
        </div>
        <nav ref={nav} className="relative flex-1 overflow-y-auto px-3 pb-6" aria-label="Workspace">
          <span ref={marker} aria-hidden="true" className="absolute left-3 right-3 top-0 rounded-lg bg-paper/[0.08] opacity-0" />
          {NAV.map((g) => (
            <div key={g.group} className="mb-5">
              <p data-nav-item className="caption mb-2 px-3 text-[9.5px] text-paper/35">{g.group}</p>
              <ul className="space-y-0.5">
                {g.items.map((item) => {
                  const on = isActive(pathname, item);
                  return (
                    <li key={item.href} data-nav-item>
                      <Link
                        href={item.href}
                        data-active={on}
                        onClick={onClose}
                        className={cx('group relative flex items-center gap-3 rounded-lg px-3 py-2 text-[14px] transition-colors', on ? 'text-paper' : 'text-paper/55 hover:text-paper')}
                      >
                        <Icon name={item.icon} className="h-[17px] w-[17px] shrink-0 transition-transform duration-500 ease-snap group-hover:scale-110" />
                        <span>{item.label}</span>
                        {on && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-paper" />}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
        <RealtimeBadge />
      </aside>
    </>
  );
}

function RealtimeBadge() {
  const [status, setStatus] = useState('idle');
  useEffect(() => realtime?.onStatus(setStatus), []);
  const label = { open: 'Live updates on', connecting: 'Connecting…', closed: 'Reconnecting…', unauthorized: 'Live updates paused', idle: 'Live updates off' }[status];
  return (
    <div className="border-t border-paper/10 px-6 py-4">
      <p className="flex items-center gap-2 font-mono text-[10.5px] text-paper/45">
        <span className={cx('h-1.5 w-1.5 rounded-full', status === 'open' ? 'bg-paper' : 'bg-paper/30', status === 'connecting' && 'animate-pulse')} />
        {label}
      </p>
    </div>
  );
}

function ProjectSwitcher() {
  const { projects, project, setProjectId } = useWorkspace();
  if (!projects) return <span className="h-9 w-40 animate-pulse rounded-lg bg-sand" />;
  if (!projects.length) {
    return (
      <Link href="/app/projects" className="caption rounded-lg border border-dashed border-ink/25 px-3 py-2 text-[10.5px] text-taupe hover:border-ink hover:text-ink">
        Create a project
      </Link>
    );
  }
  return (
    <label className="relative flex items-center gap-2 rounded-lg border border-ink/15 bg-card py-1.5 pl-3 pr-8 transition-colors hover:border-ink/40">
      <span className="caption text-[9px] text-taupe">Project</span>
      <select
        value={project?.id || ''}
        onChange={(e) => setProjectId(e.target.value)}
        className="max-w-[180px] appearance-none truncate bg-transparent text-[14px] font-medium outline-none sm:max-w-[240px]"
        aria-label="Active project"
      >
        {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <svg viewBox="0 0 12 12" aria-hidden="true" className="pointer-events-none absolute right-3 h-3 w-3 text-taupe"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
    </label>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState({ unread: 0, items: [] });
  const panel = useRef(null);
  const wrap = useRef(null);

  const load = useCallback(() => api('/notifications').then(setData).catch(() => {}), []);
  useEffect(() => {
    load();
    const off = realtime?.on((m) => m.type === 'job.done' && load());
    const t = setInterval(load, 60000);
    return () => {
      off?.();
      clearInterval(t);
    };
  }, [load]);

  useEffect(() => {
    if (!open) return undefined;
    gsap.fromTo(panel.current, { y: -8, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'expo.out' });
    const onDoc = (e) => !wrap.current?.contains(e.target) && setOpen(false);
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  const markAll = async () => {
    await api('/notifications/read', { method: 'POST' }).catch(() => {});
    load();
  };

  return (
    <div ref={wrap} className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-label={`Notifications (${data.unread} unread)`} className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-ink/15 bg-card text-ink/70 transition-colors hover:border-ink/40 hover:text-ink">
        <Icon name="bell" />
        {data.unread > 0 && <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-ink px-1 font-mono text-[9px] text-paper">{data.unread}</span>}
      </button>
      {open && (
        <div ref={panel} className="absolute right-0 top-11 z-50 w-[min(360px,calc(100vw-2rem))] overflow-hidden rounded-xl border border-ink/10 bg-card shadow-[0_30px_60px_-30px_rgba(10,16,22,0.45)]">
          <div className="flex items-center justify-between border-b border-ink/10 px-4 py-3">
            <p className="caption text-[10px] text-taupe">Notifications</p>
            {data.unread > 0 && <button type="button" onClick={markAll} className="caption text-[9.5px] text-taupe hover:text-ink">Mark all read</button>}
          </div>
          <ul className="max-h-[360px] overflow-y-auto">
            {data.items.length === 0 && <li className="px-4 py-8 text-center text-[13px] text-taupe">You’re all caught up.</li>}
            {data.items.map((n) => (
              <li key={n.id} className={cx('border-b border-ink/5 px-4 py-3 last:border-0', !n.read && 'bg-sand/40')}>
                <p className="text-[13.5px] leading-snug">{n.text}</p>
                <p className="mt-1 flex items-center gap-2 font-mono text-[10px] text-taupe">
                  {ago(n.created_at)}
                  {n.job_id && <Link href={`/app/jobs?id=${n.job_id}`} onClick={() => setOpen(false)} className="underline underline-offset-2 hover:text-ink">View job</Link>}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { me } = useWorkspace();
  const router = useRouter();
  const signOut = () => {
    realtime?.disconnect();
    clearSession();
    router.replace('/login');
  };
  return (
    <div className="flex items-center gap-3">
      <Link href="/app/settings" className="hidden items-center gap-2 text-[13px] text-taupe transition-colors hover:text-ink md:flex">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-ink font-mono text-[11px] uppercase text-paper">{(me?.email || '?').slice(0, 1)}</span>
        <span className="max-w-[180px] truncate">{me?.email || (me?.auth === 'api_key' ? 'API key session' : '…')}</span>
      </Link>
      <button type="button" onClick={signOut} aria-label="Sign out" title="Sign out" className="flex h-9 w-9 items-center justify-center rounded-lg border border-ink/15 bg-card text-ink/70 transition-colors hover:border-ink/40 hover:text-ink">
        <Icon name="out" />
      </button>
    </div>
  );
}

function Topbar({ onMenu }) {
  return (
    <div className="sticky top-0 z-40 border-b border-ink/10 bg-paper/85 backdrop-blur-md">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-8">
        <button type="button" onClick={onMenu} className="flex h-9 w-9 items-center justify-center rounded-lg border border-ink/15 bg-card lg:hidden" aria-label="Open navigation">
          <Icon name="menu" />
        </button>
        <ProjectSwitcher />
        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <Notifications />
          <UserMenu />
        </div>
      </div>
    </div>
  );
}

function Transition({ children }) {
  const pathname = usePathname();
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    gsap.fromTo(ref.current, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.7, ease: 'expo.out', clearProps: 'transform' });
  }, [pathname]);
  return <div ref={ref}>{children}</div>;
}

export default function Shell({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    if (!getSession()) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
      return undefined;
    }
    setReady(true);
    realtime?.connect();
    return onSession((s) => {
      if (!s) router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    });
  }, [router, pathname]);

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-taupe">
        <Spinner className="h-5 w-5" />
      </div>
    );
  }

  return (
    <ToastProvider>
      <WorkspaceProvider>
        <div className="min-h-screen bg-paper">
          <Sidebar open={menu} onClose={() => setMenu(false)} />
          <div className="lg:pl-[256px]">
            <Topbar onMenu={() => setMenu(true)} />
            <main className="mx-auto w-full max-w-[1320px] px-4 pb-24 pt-8 sm:px-8 lg:pt-10">
              <Transition>{children}</Transition>
            </main>
          </div>
        </div>
      </WorkspaceProvider>
    </ToastProvider>
  );
}

export { useToast };
