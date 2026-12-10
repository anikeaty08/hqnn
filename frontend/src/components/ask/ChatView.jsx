'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/api';
import { label } from '../../lib/format';
import { ErrorNote, cx } from '../app/kit';
import { Icon } from '../app/icons';
import { JobCard } from '../app/common';
import { useAsk } from './AskContext';
import { useSearchParams } from 'next/navigation';
import { SUGGESTIONS } from './constants';
import { AssistantMessage, UserMessage } from './Messages';

const MODES = [
  { id: 'normal', name: 'Normal', hint: 'Asks before it generates, docks or saves.' },
  { id: 'plan', name: 'Plan', hint: 'Researches and writes a plan. Nothing runs until you approve.' },
  { id: 'auto', name: 'Auto', hint: 'Runs without asking.' },
];

/** Chosen once, on a new chat: a plain chat or the agent. After the first message it is fixed and only the permission mode can change. */
function TypeChoice() {
  const { mode, setMode } = useAsk();
  return (
    <div role="tablist" aria-label="Assistant type" className="mb-2 inline-flex rounded-full border border-ink/15 bg-card p-0.5 text-[12.5px]">
      {[['Chat', false], ['Agent', true]].map(([n, isAgent]) => (
        <button key={n} type="button" role="tab" aria-selected={!!mode === isAgent} onClick={() => setMode(isAgent ? (mode || 'normal') : null)}
          className={cx('rounded-full px-3.5 py-1 transition-colors', !!mode === isAgent ? 'bg-ink text-paper' : 'text-taupe hover:text-ink')}>{n}</button>
      ))}
    </div>
  );
}

/** The permission mode, as one small pill in the message box (Shift+Tab cycles it, like Claude Code). */
function ModePill() {
  const { mode, setMode, chat } = useAsk();
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    const off = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', off);
    return () => document.removeEventListener('mousedown', off);
  }, []);
  if (!mode) return null;
  const cur = MODES.find((m) => m.id === mode);
  return (
    <div ref={box} className="relative">
      <button type="button" disabled={chat.busy} onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} title="Permission mode (Shift+Tab)"
        className="flex items-center gap-1.5 rounded-full border border-ink/15 px-3 py-1 text-[12.5px] transition-colors hover:border-ink/40 disabled:opacity-50">
        <span className="h-1.5 w-1.5 rounded-full bg-ink" />{cur?.name}
        <Icon name="chevron" className="h-3 w-3 rotate-90 text-taupe" />
      </button>
      {open && (
        <ul role="menu" className="absolute bottom-full left-0 z-20 mb-2 w-72 rounded-xl border border-ink/15 bg-card p-1.5 shadow-lg">
          {MODES.map((m) => (
            <li key={m.id}>
              <button type="button" role="menuitemradio" aria-checked={mode === m.id} onClick={() => { setMode(m.id); setOpen(false); }}
                className={cx('block w-full rounded-lg px-3 py-2 text-left transition-colors hover:bg-sand/70', mode === m.id && 'bg-sand')}>
                <span className="block text-[13.5px]">{m.name}</span>
                <span className="block text-[12px] leading-snug text-taupe">{m.hint}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Jobs the agent started: shown live, and when one finishes the agent picks the conversation back up. */
function RunningJobs() {
  const { chat, jobDone } = useAsk();
  if (!chat.jobs?.length) return null;
  return (
    <div className="space-y-3">
      {chat.jobs.map((j) => <JobCard key={j.job_id} jobId={j.job_id} title="Agent" compact showResult={false} onDone={(job) => jobDone(j, job)} />)}
    </div>
  );
}

/** A question from the agent with tappable answers; the composer stays open for a different one. */
function Question() {
  const { chat, answer } = useAsk();
  const q = chat.question;
  if (!q || chat.busy) return null;
  return (
    <div className="rounded-2xl border border-ink/20 bg-card px-5 py-4">
      <p className="caption text-[10px] text-taupe">The agent needs a choice</p>
      <p className="mt-1 font-serif text-[1.15rem] leading-snug">{q.question}</p>
      <div className="mt-3 flex flex-col gap-2">
        {q.options.map((o) => (
          <button key={o} type="button" onClick={() => answer(o)} className="rounded-xl border border-ink/15 px-4 py-2.5 text-left text-[14px] transition-colors hover:border-ink/50 hover:bg-sand/50">{o}</button>
        ))}
      </div>
      <p className="mt-2 text-[12px] text-taupe">Or type your own answer below.</p>
    </div>
  );
}

const argLine = (args) => Object.entries(args || {}).filter(([, v]) => v !== null && v !== '' && v !== undefined).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v.join(', ') : v}`).join('  ·  ');

/** "Memory updated" under a reply, like ChatGPT's: what was saved or forgotten, with an Undo for new facts. */
function MemoryNote() {
  const { chat, patchChat } = useAsk();
  const n = chat.memoryNote;
  if (!n || chat.busy || (!n.saved.length && !n.forgotten.length)) return null;
  const undo = async () => {
    try { await Promise.all(n.saved.map((f) => api(`/memory/${f.id}`, { method: 'DELETE' }))); } catch {}
    patchChat((c) => ({ ...c, memoryNote: null }));
  };
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-taupe">
      <Icon name="check" className="h-3.5 w-3.5" />
      {n.saved.length > 0 && <span>Memory updated: {n.saved.map((f) => f.fact).join('; ')}</span>}
      {n.forgotten.length > 0 && <span>Forgot: {n.forgotten.join('; ')}</span>}
      {n.saved.length > 0 && <button type="button" onClick={undo} className="underline underline-offset-4 hover:text-ink">Undo</button>}
      <Link href="/app/settings#memory" className="underline underline-offset-4 hover:text-ink">Manage</Link>
    </p>
  );
}

/** What the agent wants to do next; nothing happens until Approve. */
function Approvals() {
  const { chat, mode, approve, decline } = useAsk();
  if (mode !== 'normal' || chat.busy || !chat.approvals?.length) return null;
  return (
    <div className="space-y-3">
      {chat.approvals.map((a) => (
        <div key={a.tool + JSON.stringify(a.full_args)} className="rounded-2xl border border-dashed border-ink/60 bg-card px-5 py-4">
          <p className="caption text-[10px] text-taupe">Waiting for your approval</p>
          <p className="mt-1 font-serif text-[1.15rem] leading-snug">{a.title}</p>
          <p className="mt-1 break-words font-mono text-[11.5px] text-taupe">{argLine(a.args)}</p>
          <div className="mt-3 flex gap-2">
            <button type="button" onClick={() => approve(a)} className="rounded-lg bg-ink px-4 py-1.5 text-[13px] text-paper transition-opacity hover:opacity-85">Approve</button>
            <button type="button" onClick={decline} className="rounded-lg border border-ink/20 px-4 py-1.5 text-[13px] transition-colors hover:border-ink/50">Decline</button>
          </div>
        </div>
      ))}
    </div>
  );
}

/** Plan mode ends with a decision: carry the plan out, asking each time or automatically. */
function PlanApproval({ hasPlan }) {
  const { mode, chat, approvePlan } = useAsk();
  if (mode !== 'plan' || chat.busy || !hasPlan) return null;
  return (
    <div className="rounded-2xl border border-ink/20 bg-sand/50 px-5 py-4">
      <p className="text-[14px]">Happy with this plan?</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={() => approvePlan('normal')} className="rounded-lg bg-ink px-4 py-1.5 text-[13px] text-paper transition-opacity hover:opacity-85">Approve, ask me at each step</button>
        <button type="button" onClick={() => approvePlan('auto')} className="rounded-lg border border-ink/20 px-4 py-1.5 text-[13px] transition-colors hover:border-ink/50">Approve and run automatically</button>
      </div>
      <p className="mt-2 text-[12px] text-taupe">Or reply below to change the plan.</p>
    </div>
  );
}

export function Composer({ fresh = false }) {
  const { chat, status, send, mode, setMode } = useAsk();
  const agentic = mode === 'auto' || mode === 'normal';
  const params = useSearchParams();
  const [text, setText] = useState(() => (fresh ? params.get('q') || '' : '')); // a page can hand over a question to edit and send
  const submit = () => { if (send(text)) setText(''); };
  return (
    <>
      {fresh && <TypeChoice />}
      <ErrorNote error={chat.error} />
      {chat.steered?.length > 0 && <p className="mb-2 font-mono text-[11px] text-taupe">Sent to the agent: {chat.steered.join(' · ')}</p>}
      {status !== 'open' && <p className="mb-2 font-mono text-[11px] text-taupe">{status === 'unauthorized' ? 'Your session expired. Sign in again.' : 'Connecting…'}</p>}
      <form className="relative" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={Math.min(6, Math.max(1, text.split('\n').length))} maxLength={8000} aria-label="Message"
          onKeyDown={(e) => {
            if (e.key === 'Tab' && e.shiftKey && mode && !chat.busy) { e.preventDefault(); setMode(MODES[(MODES.findIndex((m) => m.id === mode) + 1) % MODES.length].id); }
            else if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); }
          }}
          placeholder={chat.busy ? (agentic ? 'The agent is working… type to add an instruction' : 'Working… you can open another chat meanwhile') : mode ? 'Tell the agent what to do…' : 'Ask anything about your molecules…'}
          className="block w-full resize-none rounded-2xl border border-ink/15 bg-card py-4 pl-5 pr-14 text-[15px] leading-relaxed shadow-[0_18px_40px_-28px_rgba(10,16,22,0.35)] outline-none transition-colors focus:border-ink/40" />
        <button type="submit" aria-label="Send" disabled={!text.trim() || (chat.busy && !agentic) || status !== 'open'}
          className="absolute bottom-2.5 right-2.5 flex h-9 w-9 items-center justify-center rounded-xl bg-ink text-paper transition-opacity disabled:opacity-25">
          {chat.busy && !text.trim() ? <span className="h-3 w-3 rounded-[3px] bg-paper" /> : <Icon name="send" className="h-4 w-4" />}
        </button>
      </form>
      {mode && <div className="mt-2"><ModePill /></div>}
    </>
  );
}

/** The conversation: header, messages (the selected branch, then the live exchange) and the composer. */
export function ChatView({ panelOpen, onTogglePanel }) {
  const { sid, chat, chats, shown, sessions, subject, project, send, editMessage, pick, fresh, status, stick } = useAsk();
  const scroller = useRef(null);
  const title = (sessions.data || []).find((c) => c.id === sid)?.title || 'New chat';
  const empty = !chat.live && shown.length === 0;

  useEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [chats, sid, stick]);

  return (
    <section className="flex min-w-0 flex-1 flex-col">
      <div className="flex h-14 shrink-0 items-center gap-3 border-b border-ink/10 px-3 sm:px-4">
        <button type="button" onClick={onTogglePanel} aria-expanded={panelOpen} aria-label={panelOpen ? 'Hide history' : 'Show history'} title="History"
          className={cx('flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors', panelOpen ? 'bg-sand text-ink' : 'text-taupe hover:bg-sand/70 hover:text-ink')}>
          <Icon name="jobs" className="h-4 w-4" />
          <span className="hidden sm:inline">History</span>
          {Object.values(chats).some((c) => c.busy) && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink" title="A chat is answering" />}
        </button>
        <p className="flex min-w-0 flex-1 items-center gap-1.5 text-[14px]">
          {project && (
            <>
              <Link href={`/app/projects/${project.id}?tab=assistant`} className="flex shrink-0 items-center gap-1.5 text-taupe transition-colors hover:text-ink" title="Project instructions and knowledge">
                <Icon name="project" className="h-3.5 w-3.5" />
                <span className="max-w-[12rem] truncate">{project.name}</span>
              </Link>
              <Icon name="chevron" className="h-3 w-3 shrink-0 text-taupe/60" />
            </>
          )}
          <span className="truncate font-medium">{title}</span>
        </p>
        <button type="button" onClick={() => fresh(project?.id)} className="flex items-center gap-1.5 rounded-lg border border-ink/15 px-3 py-1.5 text-[13px] transition-colors hover:border-ink/40">
          <Icon name="plus" className="h-3.5 w-3.5" /> New chat
        </button>
      </div>
      {subject && !chat.rows?.length && <div className="border-b border-ink/10 bg-sand/50 px-5 py-2.5 text-[13px]"><span className="caption mr-2 text-[9.5px] text-taupe">Context</span>This chat is about a {label(subject.kind).toLowerCase()} ({subject.id.slice(0, 8)}).</div>}
      <div ref={scroller} onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }} className="thin-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain" aria-live="polite">
        <div className={cx('mx-auto w-full max-w-[52rem] px-5 sm:px-8', empty ? 'flex min-h-full flex-col py-6' : 'space-y-8 py-10')}>
          {empty && (
            <div className="flex flex-1 flex-col justify-center">
              <p className="mb-2 text-center font-serif text-[2rem] leading-tight">{project ? project.name : 'What are you working on?'}</p>
              {project && <p className="mb-6 text-center text-[14px] text-taupe">Uses this project’s instructions, knowledge and memory.</p>}
              {!project && <div className="mb-4" />}
              <Composer fresh />
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((q) => (
                  <button key={q} type="button" onClick={() => send(q)} disabled={status !== 'open'}
                    className="rounded-full border border-ink/10 bg-card px-3.5 py-1.5 text-[13px] text-ink/70 transition-[border-color,color,transform] hover:-translate-y-0.5 hover:border-ink/35 hover:text-ink disabled:opacity-50">
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {shown.map((p) => (p.m.role === 'user' ? (
            <UserMessage key={p.m.id} m={p.m} version={{ i: p.i, n: p.n }} onPick={(i) => pick(p.key, i)} canEdit={!chat.busy} onEdit={(t) => editMessage(p, t)} />
          ) : (
            <AssistantMessage key={p.m.id} m={p.m} />
          )))}
          {chat.live && (
            <>
              <UserMessage m={{ content: chat.live.user }} canEdit={false} />
              <AssistantMessage m={chat.live.a} live={!chat.live.a.done} />
            </>
          )}
          <MemoryNote />
          <Approvals />
          <Question />
          <RunningJobs />
          <PlanApproval hasPlan={!chat.live && shown.length > 0 && shown[shown.length - 1].m.role === 'assistant' && (shown[shown.length - 1].m.steps || []).some((s) => s.kind === 'plan' && s.items?.length)} />
        </div>
      </div>
      {!empty && <div className="bg-gradient-to-t from-paper via-paper/90 to-transparent px-4 pb-5 pt-2"><div className="mx-auto max-w-[52rem]"><Composer /></div></div>}
    </section>
  );
}
