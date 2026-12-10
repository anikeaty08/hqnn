'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { ago } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Loading, PageHeader, Textarea, cx, useToast } from '../../../components/app/kit';
import { Icon } from '../../../components/app/icons';
import { useWorkspace } from '../../../components/app/workspace';

const STAGES = ['new', 'screened', 'shortlisted', 'docked', 'lead'];
const SHORT = { new: 'new', screened: 'screen', shortlisted: 'short', docked: 'dock', lead: 'lead' };

function Funnel({ projectId }) {
  const board = useApi(`/projects/${projectId}/board`, [projectId]);
  const ref = useRef(null);
  const counts = board.data ? STAGES.map((s) => board.data.columns[s]?.length || 0) : null;
  const total = counts ? counts.reduce((a, b) => a + b, 0) : 0;
  useEffect(() => {
    if (!counts || !ref.current) return;
    gsap.fromTo(ref.current.querySelectorAll('[data-seg]'), { scaleX: 0 }, { scaleX: 1, duration: 1, ease: 'expo.out', stagger: 0.08, transformOrigin: '0 50%' });
  }, [total]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!counts) return <div className="h-[46px] animate-pulse rounded-lg bg-sand/70" />;
  return (
    <div ref={ref}>
      <div className="flex h-2 gap-[3px] overflow-hidden rounded-full">
        {STAGES.map((s, i) => (
          <span key={s} data-seg className={cx('h-full rounded-full', total ? '' : 'bg-sand')} style={{ flex: total ? Math.max(counts[i], 0.001) : 1, background: total ? `rgba(10,16,22,${0.18 + i * 0.2})` : undefined }} title={`${s}: ${counts[i]}`} />
        ))}
      </div>
      <div className="mt-2.5 flex justify-between font-mono text-[10.5px] text-taupe">
        {STAGES.map((s, i) => <span key={s} className={counts[i] ? 'text-ink' : ''}>{counts[i]} <span className="text-stone">{SHORT[s]}</span></span>)}
      </div>
    </div>
  );
}

function ProjectCard({ p, index, onOpen }) {
  const ref = useRef(null);
  const move = (e) => {
    const r = ref.current.getBoundingClientRect();
    ref.current.style.setProperty('--mx', `${e.clientX - r.left}px`);
    ref.current.style.setProperty('--my', `${e.clientY - r.top}px`);
  };
  return (
    <Link
      ref={ref}
      href={`/app/projects/${p.id}`}
      onClick={onOpen}
      onPointerMove={move}
      className="group relative flex min-h-[250px] flex-col overflow-hidden rounded-[22px] border border-ink/[0.07] bg-card p-6 shadow-[0_36px_70px_-56px_rgba(10,16,22,0.4)] transition-[transform,box-shadow] duration-500 ease-snap hover:-translate-y-1 hover:shadow-[0_44px_80px_-50px_rgba(10,16,22,0.5)]"
    >
      <span aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-500 group-hover:opacity-100" style={{ background: 'radial-gradient(320px circle at var(--mx) var(--my), rgba(10,16,22,0.05), transparent 65%)' }} />
      <span className="relative flex items-center justify-between">
        <span className="font-mono text-[11px] text-taupe">{String(index + 1).padStart(2, '0')}</span>
        <Badge tone={p.role === 'owner' ? 'ink' : 'muted'}>{p.role}</Badge>
      </span>
      <span className="relative mt-8 block font-serif text-[1.75rem] leading-[1.05]">{p.name}</span>
      <span className="relative mt-2 line-clamp-2 min-h-[2.6em] text-[14px] leading-snug text-taupe">{p.description || 'No description yet.'}</span>
      <span className="relative mt-auto block pt-6"><Funnel projectId={p.id} /></span>
      <span className="relative mt-4 flex items-center justify-between border-t border-ink/[0.07] pt-3 text-[12px] text-taupe">
        Created {ago(p.created_at)}
        <span className="flex items-center gap-1 text-ink transition-transform duration-500 ease-snap group-hover:translate-x-1">Open <Icon name="arrow" className="h-3.5 w-3.5" /></span>
      </span>
    </Link>
  );
}

function NewProject({ onCreated }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const form = useRef(null);
  const [create, state] = useAction(() => api('/projects', { method: 'POST', body: { name: name.trim(), description: description.trim() || null } }), { onSuccess: onCreated });
  useEffect(() => {
    if (open && form.current) gsap.fromTo(form.current.children, { y: 14, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'expo.out', stagger: 0.06 });
  }, [open]);
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="group flex min-h-[250px] flex-col items-center justify-center rounded-[22px] border-2 border-dashed border-ink/15 p-6 text-center transition-[border-color,background-color] duration-500 hover:border-ink hover:bg-card/70">
        <span className="flex h-14 w-14 items-center justify-center rounded-full border border-ink/20 transition-[transform,background-color,color] duration-500 ease-snap group-hover:rotate-90 group-hover:bg-ink group-hover:text-paper"><Icon name="plus" className="h-6 w-6" /></span>
        <span className="mt-5 font-serif text-[1.5rem]">New project</span>
        <span className="mt-1 text-[13.5px] text-taupe">Molecules, targets, runs and comments in one place.</span>
      </button>
    );
  }
  return (
    <form ref={form} className="flex min-h-[250px] flex-col gap-4 rounded-[22px] border border-ink bg-card p-6" onSubmit={(e) => { e.preventDefault(); create(); }}>
      <Field label="Project name"><Input autoFocus required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="BACE-1 inhibitors" /></Field>
      <Field label="What are you looking for?"><Textarea maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Brain-penetrant leads with low hERG risk…" className="min-h-[70px]" /></Field>
      <ErrorNote error={state.error} />
      <div className="mt-auto flex gap-2"><Btn type="submit" loading={state.loading} disabled={!name.trim()}>Create project</Btn><Btn variant="ghost" onClick={() => setOpen(false)}>Cancel</Btn></div>
    </form>
  );
}

export default function ProjectsPage() {
  const router = useRouter();
  const toast = useToast();
  const { projects, reloadProjects, setProjectId, error } = useWorkspace();
  const grid = useRef(null);
  const [q, setQ] = useState('');
  const shown = (projects || []).filter((p) => `${p.name} ${p.description || ''}`.toLowerCase().includes(q.trim().toLowerCase()));

  useEffect(() => {
    if (!projects || !grid.current || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    gsap.fromTo(grid.current.children, { y: 36, opacity: 0 }, { y: 0, opacity: 1, duration: 0.9, ease: 'expo.out', stagger: 0.07, clearProps: 'transform,opacity' });
  }, [projects?.length]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Workspace" title="Projects" description="Every molecule, target and run lives inside a project. Open one to work its Discovery Board from new to lead." />
      {projects && projects.length > 3 && (
        <div className="relative max-w-sm"><Icon name="search" className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-taupe" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter projects" className="pl-10" aria-label="Filter projects" /></div>
      )}
      <ErrorNote error={error} onRetry={reloadProjects} />
      {!projects ? (
        <Loading rows={3} />
      ) : (
        <div ref={grid} className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          <NewProject onCreated={async (p) => { await reloadProjects(); setProjectId(p.id); toast(`Project “${p.name}” created`); router.push(`/app/projects/${p.id}`); }} />
          {shown.map((p, i) => <ProjectCard key={p.id} p={p} index={i} onOpen={() => setProjectId(p.id)} />)}
          {projects.length === 0 && <div className="md:col-span-1 xl:col-span-2"><Empty title="Start with a project" body="Create one on the left, then add molecules from Predict or upload a library to screen." /></div>}
        </div>
      )}
    </div>
  );
}
