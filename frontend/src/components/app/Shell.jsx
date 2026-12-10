'use client';

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import gsap from 'gsap';
import { api, clearSession, getSession, onSession } from '../../lib/api';
import { realtime } from '../../lib/realtime';
import { displayName, initials } from '../../lib/user';
import { ago } from '../../lib/format';
import { MoleculeGlyph } from '../Logo';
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
      { href: '/app/models', label: 'Models', icon: 'board' },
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
      { href: '/app/ask', label: 'Assistant', icon: 'ask' },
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
  const rail = useRef(null);
  const [hover, setHover] = useState(false);
  const expanded = hover || open;

  useLayoutEffect(() => {
    if (!rail.current || window.matchMedia('(max-width: 1023px)').matches) return;
    gsap.to(rail.current, { width: expanded ? 244 : 76, duration: 0.55, ease: 'expo.out' });
    gsap.to(rail.current.querySelectorAll('[data-rail-label]'), { opacity: expanded ? 1 : 0, x: expanded ? 0 : -8, duration: 0.35, ease: 'power2.out', stagger: expanded ? 0.008 : 0, delay: expanded ? 0.1 : 0 });
  }, [expanded]);

  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const ctx = gsap.context(() => {
      gsap.from('[data-nav-item]', { x: -14, opacity: 0, duration: 0.8, ease: 'expo.out', stagger: 0.02, delay: 0.1 });
    }, rail);
    return () => ctx.revert();
  }, []);

  return (
    <>
      <div className={cx('fixed inset-0 z-[80] bg-ink/30 transition-opacity lg:hidden', open ? 'opacity-100' : 'pointer-events-none opacity-0')} onClick={onClose} />
      <aside
        ref={rail}
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        className={cx(
          'fixed inset-y-0 left-0 z-[90] flex w-[244px] flex-col overflow-hidden border-r border-ink/[0.07] bg-card/95 backdrop-blur transition-transform duration-500 ease-snap lg:w-[76px] lg:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 shrink-0 items-center px-[22px]">
          <Link href="/" aria-label="EntangleBio home" className="flex items-center gap-3 whitespace-nowrap">
            <MoleculeGlyph className="h-[30px] w-[36px] shrink-0" />
            <span data-rail-label className="font-serif text-[1.3rem] leading-none tracking-[-0.02em]">EntangleBio</span>
          </Link>
        </div>
        <nav className="flex-1 overflow-y-auto overflow-x-hidden px-3 pb-4 pt-2" aria-label="Workspace">
          {NAV.map((g, gi) => (
            <div key={g.group} className={gi ? 'mt-5' : ''}>
              <p data-nav-item className="mb-1.5 px-3 text-[9.5px] font-medium uppercase tracking-[0.12em] text-taupe/80"><span data-rail-label>{g.group}</span></p>
              <ul className="space-y-0.5">
                {g.items.map((item) => {
                  const on = isActive(pathname, item);
                  return (
                    <li key={item.href} data-nav-item>
                      <Link
                        href={item.href}
                        onClick={onClose}
                        title={item.label}
                        aria-current={on ? 'page' : undefined}
                        className={cx('group relative flex h-10 items-center gap-3.5 rounded-xl px-[14px] text-[14px] transition-colors duration-300', on ? 'bg-ink text-paper' : 'text-ink/60 hover:bg-sand/70 hover:text-ink')}
                      >
                        <Icon name={item.icon} className="h-[18px] w-[18px] shrink-0 transition-transform duration-500 ease-snap group-hover:scale-110" />
                        <span data-rail-label className="whitespace-nowrap">{item.label}</span>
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
    <div className="flex h-12 shrink-0 items-center gap-3 border-t border-ink/[0.07] px-[26px]" title={label}>
      <span className={cx('h-2 w-2 shrink-0 rounded-full', status === 'open' ? 'bg-ink' : 'bg-stone', status === 'connecting' && 'animate-pulse')} />
      <span data-rail-label className="whitespace-nowrap font-mono text-[10.5px] text-taupe">{label}</span>
    </div>
  );
}

function ProjectSwitcher() {
  const { projects, project, setProjectId } = useWorkspace();
  const router = useRouter();
  const pathname = usePathname();
  // Switching project changes the whole screen: a project page opens the chosen project (same tab), the other screens read the project from here.
  const choose = (id) => {
    setProjectId(id);
    if (/^\/app\/projects\/[^/]+/.test(pathname)) router.push(`/app/projects/${id}${window.location.search.includes('tab=') ? window.location.search : ''}`);
  };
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
        onChange={(e) => choose(e.target.value)}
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
  const signOut = async () => {
    // end the server-side session first, so this token stops working everywhere it was copied
    await api('/auth/logout', { method: 'POST' }).catch(() => {});
    realtime?.disconnect();
    clearSession();
    router.replace('/login');
  };
  return (
    <div className="flex items-center gap-3">
      <Link href="/app/settings" className="hidden items-center gap-2.5 text-[13px] text-taupe transition-colors hover:text-ink md:flex" title={me?.email || undefined}>
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-[11px] font-medium tracking-wide text-paper">{me ? initials(me) : ''}</span>
        <span className="max-w-[180px] truncate">{me ? displayName(me) : '…'}</span>
      </Link>
      <button type="button" onClick={signOut} aria-label="Sign out" title="Sign out" className="flex h-9 w-9 items-center justify-center rounded-lg border border-ink/15 bg-card text-ink/70 transition-colors hover:border-ink/40 hover:text-ink">
        <Icon name="out" />
      </button>
    </div>
  );
}

const ACTIONS = [
  { label: 'Predict a molecule', href: '/app/predict', icon: 'predict', hint: 'Paste SMILES or search a drug' },
  { label: 'Create a project', href: '/app/projects', icon: 'plus', hint: 'Start a new workspace' },
  { label: 'Upload a library to screen', href: '/app/screening', icon: 'screening', hint: 'CSV, TSV, SDF or SMI' },
  { label: 'Ask the AI a question', href: '/app/ask', icon: 'ask', hint: 'Streamed, cited answers' },
  { label: 'Create an API key', href: '/app/settings', icon: 'key', hint: 'Scripted access' },
];

function CommandPalette({ open, onClose }) {
  const router = useRouter();
  const { projects, setProjectId } = useWorkspace();
  const [q, setQ] = useState('');
  const [i, setI] = useState(0);
  const box = useRef(null);
  const input = useRef(null);

  const all = [
    ...ACTIONS.map((a) => ({ ...a, group: 'Quick actions' })),
    ...NAV.flatMap((g) => g.items.map((n) => ({ label: n.label, href: n.href, icon: n.icon, group: 'Go to', hint: g.group }))),
    ...(projects || []).map((p) => ({ label: p.name, href: `/app/projects/${p.id}`, icon: 'project', group: 'Projects', hint: p.role, project: p.id })),
  ];
  const needle = q.trim().toLowerCase();
  const rows = needle ? all.filter((r) => `${r.label} ${r.hint || ''}`.toLowerCase().includes(needle)) : all;

  useEffect(() => {
    if (!open) return;
    setQ('');
    setI(0);
    setTimeout(() => input.current?.focus(), 30);
    gsap.fromTo('[data-cmd-bg]', { opacity: 0 }, { opacity: 1, duration: 0.25 });
    gsap.fromTo(box.current, { y: -18, scale: 0.98, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.5, ease: 'expo.out' });
  }, [open]);

  useEffect(() => setI(0), [q]);
  useEffect(() => {
    box.current?.querySelector(`[data-cmd-row="${i}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [i]);

  if (!open) return null;
  const run = (r) => {
    if (!r) return;
    if (r.project) setProjectId(r.project);
    onClose();
    router.push(r.href);
  };
  let lastGroup = '';
  return (
    <div className="fixed inset-0 z-[300] flex items-start justify-center px-4 pt-[14vh]" role="dialog" aria-modal="true" aria-label="Command palette">
      <div data-cmd-bg className="absolute inset-0 bg-ink/35 backdrop-blur-[3px]" onClick={onClose} />
      <div ref={box} className="relative w-full max-w-[620px] overflow-hidden rounded-2xl border border-ink/10 bg-card shadow-[0_50px_100px_-30px_rgba(10,16,22,0.55)]">
        <div className="flex items-center gap-3 border-b border-ink/10 px-5">
          <Icon name="search" className="h-[18px] w-[18px] text-taupe" />
          <input
            ref={input}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              else if (e.key === 'ArrowDown') { e.preventDefault(); setI((x) => Math.min(rows.length - 1, x + 1)); }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setI((x) => Math.max(0, x - 1)); }
              else if (e.key === 'Enter') { e.preventDefault(); run(rows[i]); }
            }}
            placeholder="Search pages, projects and actions…"
            className="h-14 flex-1 bg-transparent text-[16px] outline-none placeholder:text-stone"
            aria-label="Search"
          />
          <kbd className="rounded-md border border-ink/15 px-1.5 py-0.5 font-mono text-[10px] text-taupe">esc</kbd>
        </div>
        <ul className="max-h-[52vh] overflow-y-auto p-2" role="listbox">
          {rows.length === 0 && <li className="px-4 py-10 text-center text-[14px] text-taupe">Nothing matches this search.</li>}
          {rows.map((r, n) => {
            const head = r.group !== lastGroup ? r.group : null;
            lastGroup = r.group;
            return (
              <li key={`${r.group}-${r.href}-${n}`} role="option" aria-selected={n === i}>
                {head && <p className="px-3 pb-1 pt-3 text-[9.5px] font-medium uppercase tracking-[0.12em] text-taupe">{head}</p>}
                <button type="button" data-cmd-row={n} onMouseMove={() => setI(n)} onClick={() => run(r)} className={cx('flex w-full items-center gap-3.5 rounded-xl px-3 py-2.5 text-left transition-colors', n === i ? 'bg-ink text-paper' : 'text-ink')}>
                  <Icon name={r.icon} className="h-[17px] w-[17px] shrink-0" />
                  <span className="flex-1 truncate text-[14.5px]">{r.label}</span>
                  {r.hint && <span className={cx('truncate text-[12px]', n === i ? 'text-paper/60' : 'text-taupe')}>{r.hint}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

function Topbar({ onMenu, onSearch }) {
  const pathname = usePathname();
  const current = NAV.flatMap((g) => g.items.map((n) => ({ ...n, group: g.group }))).find((n) => isActive(pathname, n));
  return (
    <div className="sticky top-0 z-40 bg-paper/80 backdrop-blur-xl">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-8">
        <button type="button" onClick={onMenu} className="flex h-10 w-10 items-center justify-center rounded-xl border border-ink/10 bg-card lg:hidden" aria-label="Open navigation">
          <Icon name="menu" />
        </button>
        <p className="hidden items-center gap-2 text-[13px] text-taupe xl:flex">
          <span>{current?.group || 'Workspace'}</span>
          <span className="text-stone">/</span>
          <span className="font-medium text-ink">{current?.label || 'Overview'}</span>
        </p>
        <button type="button" onClick={onSearch} className="group mx-auto hidden h-10 w-full max-w-[420px] items-center gap-3 rounded-xl border border-ink/10 bg-card/80 px-4 text-left text-[13.5px] text-taupe transition-[border-color,box-shadow] duration-300 hover:border-ink/30 hover:shadow-[0_10px_30px_-18px_rgba(10,16,22,0.4)] sm:flex" aria-label="Open command palette">
          <Icon name="search" className="h-4 w-4" />
          <span className="flex-1">Search or jump to…</span>
          <kbd className="rounded-md border border-ink/15 px-1.5 py-0.5 font-mono text-[10px]">Ctrl K</kbd>
        </button>
        <div className="ml-auto flex items-center gap-2 sm:ml-0 sm:gap-3">
          <button type="button" onClick={onSearch} className="flex h-10 w-10 items-center justify-center rounded-xl border border-ink/10 bg-card sm:hidden" aria-label="Search"><Icon name="search" /></button>
          <ProjectSwitcher />
          <Notifications />
          <UserMenu />
        </div>
      </div>
    </div>
  );
}

function Transition({ children, className }) {
  const pathname = usePathname();
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    gsap.fromTo(ref.current, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.7, ease: 'expo.out', clearProps: 'transform' });
  }, [pathname]);
  return <div ref={ref} className={className}>{children}</div>;
}

export default function Shell({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [menu, setMenu] = useState(false);
  const [cmd, setCmd] = useState(false);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmd((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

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

  const fill = pathname?.startsWith('/app/ask');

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
        <div className={cx('relative bg-paper', fill ? 'h-dvh overflow-hidden' : 'min-h-screen')}>
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 h-[420px] bg-[radial-gradient(900px_300px_at_70%_-40px,rgba(10,16,22,0.06),transparent),linear-gradient(rgba(10,16,22,0.035)_1px,transparent_1px),linear-gradient(90deg,rgba(10,16,22,0.035)_1px,transparent_1px)] bg-[length:auto,56px_56px,56px_56px] [mask-image:linear-gradient(to_bottom,black,transparent)] lg:left-[76px]" />
          <Sidebar open={menu} onClose={() => setMenu(false)} />
          <CommandPalette open={cmd} onClose={() => setCmd(false)} />
          <div className="relative lg:pl-[76px]">
            <Topbar onMenu={() => setMenu(true)} onSearch={() => setCmd(true)} />
            {/* A chat fills the screen below the top bar and scrolls only its conversation (one scrollbar, like ChatGPT). */}
            <main className={fill ? 'mx-auto flex h-[calc(100dvh-4rem)] w-full max-w-[1280px] flex-col px-3 pb-4 pt-1 sm:px-6' : 'mx-auto w-full max-w-[1280px] px-4 pb-24 pt-6 sm:px-8 lg:pt-8'}>
              <Transition className={fill ? 'flex min-h-0 flex-1 flex-col' : undefined}>{children}</Transition>
            </main>
          </div>
        </div>
      </WorkspaceProvider>
    </ToastProvider>
  );
}

export { useToast };
