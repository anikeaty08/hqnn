'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { ago, label } from '../../lib/format';
import { cx } from '../app/kit';
import { Icon } from '../app/icons';
import { useAsk } from './AskContext';

/** Chats grouped the way Claude groups them: each project is a folder of its chats; the rest below. */
export function HistoryPanel({ onNavigate }) {
  const { sessions, projects, sid, project } = useAsk();
  const list = sessions.data || [];
  const loose = list.filter((c) => !c.project_id);
  const byProject = (pid) => list.filter((c) => c.project_id === pid);

  return (
    <div className="space-y-7">
      <section>
        <p className="caption mb-2 px-1 text-[10px] text-taupe">Projects</p>
        {projects.length === 0 ? (
          <p className="px-1 text-[12.5px] leading-snug text-taupe">Create a project to group chats and give them shared instructions and knowledge.</p>
        ) : (
          <ul className="space-y-0.5">
            {projects.map((p) => <ProjectGroup key={p.id} p={p} chats={byProject(p.id)} startOpen={project?.id === p.id} onNavigate={onNavigate} />)}
          </ul>
        )}
      </section>
      <section>
        <p className="caption mb-2 px-1 text-[10px] text-taupe">Chats</p>
        <ul className="space-y-1">
          {loose.filter((c) => !c.agent_mode).map((c) => <ChatItem key={c.id} c={c} active={c.id === sid} onNavigate={onNavigate} />)}
          {sessions.data && loose.every((c) => c.agent_mode) && <li className="px-1 text-[13px] text-taupe">Chats outside a project appear here.</li>}
        </ul>
      </section>
      {loose.some((c) => c.agent_mode) && (
        <section>
          <p className="caption mb-2 px-1 text-[10px] text-taupe">Agent sessions</p>
          <ul className="space-y-1">{loose.filter((c) => c.agent_mode).map((c) => <ChatItem key={c.id} c={c} active={c.id === sid} onNavigate={onNavigate} />)}</ul>
        </section>
      )}
      <p className="px-1 text-[12px] leading-snug text-taupe">
        Memory: <Link href="/app/settings#memory" className="text-ink underline decoration-ink/25 underline-offset-2 hover:decoration-ink">manage what it remembers</Link>
      </p>
    </div>
  );
}

function ProjectGroup({ p, chats, startOpen, onNavigate }) {
  const { fresh, sid } = useAsk();
  const [open, setOpen] = useState(startOpen);
  useEffect(() => { if (startOpen) setOpen(true); }, [startOpen]);
  return (
    <li>
      <div className="group flex items-center rounded-lg pr-1 hover:bg-sand/60">
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex min-w-0 flex-1 items-center gap-2 px-2 py-2 text-left">
          <Icon name="chevron" className={cx('h-3 w-3 shrink-0 text-taupe transition-transform duration-300', open && 'rotate-90')} />
          <Icon name="project" className="h-4 w-4 shrink-0 text-ink/60" />
          <span className="truncate text-[13.5px]">{p.name}</span>
          {chats.length > 0 && <span className="ml-auto shrink-0 font-mono text-[10.5px] text-taupe">{chats.length}</span>}
        </button>
        <button type="button" aria-label={`New chat in ${p.name}`} title="New chat in this project" onClick={() => { fresh(p.id); onNavigate?.(); }}
          className="rounded-md p-1.5 text-taupe opacity-0 transition-opacity hover:text-ink focus:opacity-100 group-hover:opacity-100"><Icon name="plus" className="h-3.5 w-3.5" /></button>
      </div>
      {open && (
        <ul className="mb-1 ml-[22px] space-y-0.5 border-l border-ink/10 pl-2">
          {chats.filter((c) => !c.agent_mode).map((c) => <ChatItem key={c.id} c={c} active={c.id === sid} compact onNavigate={onNavigate} />)}
          {chats.some((c) => c.agent_mode) && <li className="caption px-2 pb-0.5 pt-2 text-[9.5px] text-taupe">Agent</li>}
          {chats.filter((c) => c.agent_mode).map((c) => <ChatItem key={c.id} c={c} active={c.id === sid} compact onNavigate={onNavigate} />)}
          {chats.length === 0 && <li className="px-2 py-1.5 text-[12.5px] text-taupe">No chats yet.</li>}
          <li><Link href={`/app/projects/${p.id}?tab=assistant`} className="block px-2 py-1 text-[12px] text-taupe hover:text-ink">Instructions & knowledge →</Link></li>
        </ul>
      )}
    </li>
  );
}

function ChatItem({ c, active, compact, onNavigate }) {
  const { chats, removeSession, renameSession, moveSession, projects } = useAsk();
  const [menu, setMenu] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(c.title);
  const box = useRef(null);
  useEffect(() => {
    if (!menu) return undefined;
    const close = (e) => { if (!box.current?.contains(e.target)) setMenu(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [menu]);

  if (renaming) {
    return (
      <li>
        <form onSubmit={(e) => { e.preventDefault(); renameSession(c, title.trim()); setRenaming(false); }} className="px-1 py-1">
          <input autoFocus value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} onBlur={() => setRenaming(false)} aria-label="Chat title"
            onKeyDown={(e) => { if (e.key === 'Escape') setRenaming(false); }}
            className="w-full rounded-lg border border-ink/25 bg-card px-2.5 py-1.5 text-[13px] outline-none focus:border-ink/50" />
        </form>
      </li>
    );
  }
  return (
    <li ref={box} className="group relative">
      <Link href={`/app/ask?c=${c.id}`} onClick={() => onNavigate?.()}
        className={cx('block w-full rounded-xl border px-3 pr-9 text-left transition-colors', compact ? 'py-1.5' : 'py-2.5', active ? 'border-ink/20 bg-card shadow-sm' : 'border-transparent hover:bg-sand/60')}>
        <span className="flex items-center gap-2">
          {chats[c.id]?.busy && <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-ink" title="Answering" />}
          <span className="flex min-w-0 items-center gap-1.5">
            <span className="block min-w-0 truncate text-[13.5px]">{c.title}</span>
          </span>
        </span>
        {!compact && <span className="mt-0.5 flex items-center gap-2 font-mono text-[10.5px] text-taupe">{ago(c.last_at)}{c.subject_kind && <><span>·</span>{label(c.subject_kind)}</>}</span>}
      </Link>
      <button type="button" aria-label="Chat options" aria-expanded={menu} onClick={() => setMenu((m) => !m)}
        className={cx('absolute right-1.5 rounded-md p-1 text-taupe transition-opacity hover:text-ink focus:opacity-100', compact ? 'top-1' : 'top-2', menu ? 'opacity-100' : 'opacity-0 group-hover:opacity-100')}>
        <Icon name="menu" className="h-3.5 w-3.5" />
      </button>
      {menu && (
        <div role="menu" className="absolute right-0 top-full z-30 mt-1 w-56 overflow-hidden rounded-xl border border-ink/10 bg-card py-1 text-[13px] shadow-[0_24px_48px_-24px_rgba(10,16,22,0.35)]">
          <MenuItem icon="pencil" onClick={() => { setMenu(false); setTitle(c.title); setRenaming(true); }}>Rename</MenuItem>
          <p className="caption px-3 pb-1 pt-2 text-[9.5px] text-taupe">Move to project</p>
          <div className="thin-scroll max-h-44 overflow-y-auto">
            {projects.filter((p) => p.id !== c.project_id).map((p) => (
              <MenuItem key={p.id} icon="project" onClick={() => { setMenu(false); moveSession(c, p.id); }}>{p.name}</MenuItem>
            ))}
            {c.project_id && <MenuItem icon="out" onClick={() => { setMenu(false); moveSession(c, null); }}>Remove from project</MenuItem>}
            {projects.length === 0 && <p className="px-3 py-1.5 text-[12px] text-taupe">No projects yet.</p>}
          </div>
          <div className="my-1 border-t border-ink/[0.07]" />
          <MenuItem icon="trash" onClick={() => { setMenu(false); removeSession(c); }}>Delete</MenuItem>
        </div>
      )}
    </li>
  );
}

function MenuItem({ icon, onClick, children }) {
  return (
    <button type="button" role="menuitem" onClick={onClick} className="flex w-full items-center gap-2.5 px-3 py-1.5 text-left transition-colors hover:bg-sand/70">
      <Icon name={icon} className="h-3.5 w-3.5 shrink-0 text-taupe" />
      <span className="truncate">{children}</span>
    </button>
  );
}
