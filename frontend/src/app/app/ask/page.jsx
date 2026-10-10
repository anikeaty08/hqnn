'use client';

import { Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import gsap from 'gsap';
import { api } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useApi } from '../../../lib/hooks';
import { ago, label } from '../../../lib/format';
import { Btn, ErrorNote, cx, useToast } from '../../../components/app/kit';
import { Icon } from '../../../components/app/icons';
import { Markdown } from '../../../components/app/Markdown';

const TOOL_NAMES = {
  predict_properties: 'Predicting properties', lookup_pubchem: 'Searching PubChem', search_literature: 'Searching literature', search_web: 'Searching the web',
  similar_drugs: 'Finding similar drugs', explain_atoms: 'Explaining the prediction', compare_molecules: 'Comparing molecules', filter_results: 'Filtering results',
};

const SUGGESTIONS = [
  'What is the LogP of aspirin and is it drug-like?',
  'Compare caffeine and theobromine for blood-brain barrier penetration.',
  'What does the literature say about hERG liability in CNS drugs?',
  'Why would a molecule fail Lipinski’s rule of five?',
];

const newId = () => (crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => ((c === 'x' ? Math.random() * 16 : (Math.random() * 4) + 8) | 0).toString(16)));
const EMPTY = { rows: null, live: null, busy: false, error: null, sel: {}, steps: {} };

// --- conversation tree: every message points at the one it answers; an edit is a sibling version ---
function childrenOf(rows) {
  const kids = {};
  for (const r of rows || []) (kids[r.parent_id || 'root'] ||= []).push(r);
  for (const k of Object.keys(kids)) kids[k].sort((a, b) => (a.created_at < b.created_at ? -1 : 1));
  return kids;
}
function branch(kids, sel) {
  const out = [];
  const seen = new Set();
  let k = 'root';
  while (kids[k]?.length && !seen.has(k)) {
    seen.add(k);
    const list = kids[k];
    const i = Math.min(sel[k] ?? list.length - 1, list.length - 1);
    out.push({ m: list[i], key: k, i, n: list.length });
    k = list[i].id;
  }
  return out;
}

// The model's working steps: tools it ran, notes it wrote between them, drafts it threw away.
function Thinking({ steps = [], live, ms }) {
  const [open, setOpen] = useState(live);
  const list = useRef(null);
  useEffect(() => { setOpen(live); }, [live]);
  useLayoutEffect(() => {
    const el = list.current?.lastElementChild;
    if (el && live) gsap.fromTo(el, { x: -6, opacity: 0 }, { x: 0, opacity: 1, duration: 0.4, ease: 'expo.out' });
  }, [steps.length, live]);
  if (!live && !steps.length) return null;
  const secs = Math.max(1, Math.round((ms || 0) / 1000));
  return (
    <div className="mb-3">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex items-center gap-2 text-[13px] text-taupe transition-colors hover:text-ink">
        <span className={cx('relative flex h-2 w-2', !live && 'opacity-40')}>
          {live && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-ink/40" />}
          <span className="relative inline-flex h-2 w-2 rounded-full bg-ink" />
        </span>
        <span className={cx(live && 'thinking-shimmer')}>{live ? 'Thinking' : `Thought for ${secs}s`}</span>
        {steps.length > 0 && <Icon name="chevron" className={cx('h-3 w-3 transition-transform duration-300', open && 'rotate-90')} />}
      </button>
      {open && steps.length > 0 && (
        <ol ref={list} className="mt-2.5 space-y-2 border-l border-ink/15 pl-4">
          {steps.map((s, i) => (
            <li key={i} className="relative text-[13px] leading-snug text-taupe">
              <span className={cx('absolute -left-[19.5px] top-[7px] h-[6px] w-[6px] rounded-full border border-ink/40 bg-paper', live && i === steps.length - 1 && 'bg-ink')} />
              {s.kind === 'tool' && <span className="text-ink/80">{TOOL_NAMES[s.tool] || label(s.tool)}</span>}
              {s.kind === 'note' && <span>{s.text}</span>}
              {s.kind === 'check' && <span>Re-checked the draft against the tool results and rewrote it.</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function IconBtn({ label: l, onClick, children }) {
  return <button type="button" aria-label={l} title={l} onClick={onClick} className="rounded-md p-1.5 text-taupe transition-colors hover:bg-sand hover:text-ink">{children}</button>;
}

function Versions({ i, n, onPick }) {
  if (n < 2) return null;
  return (
    <span className="flex items-center gap-0.5 font-mono text-[11px] text-taupe">
      <IconBtn label="Previous version" onClick={() => onPick(Math.max(0, i - 1))}><Icon name="chevron" className="h-3 w-3 rotate-180" /></IconBtn>
      {i + 1}/{n}
      <IconBtn label="Next version" onClick={() => onPick(Math.min(n - 1, i + 1))}><Icon name="chevron" className="h-3 w-3" /></IconBtn>
    </span>
  );
}

function Copy({ text }) {
  const [done, setDone] = useState(false);
  return (
    <IconBtn label={done ? 'Copied' : 'Copy'} onClick={() => { navigator.clipboard?.writeText(text); setDone(true); setTimeout(() => setDone(false), 1400); }}>
      <Icon name={done ? 'check' : 'copy'} className="h-3.5 w-3.5" />
    </IconBtn>
  );
}

function UserMessage({ m, version, onPick, onEdit, canEdit }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(m.content);
  useEffect(() => { setText(m.content); }, [m.content]);
  if (editing) {
    return (
      <div className="ml-auto w-full max-w-[85%] rounded-2xl border border-ink/15 bg-card p-3 shadow-sm">
        <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={Math.min(8, text.split('\n').length + 1)} aria-label="Edit message"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (text.trim()) { onEdit(text.trim()); setEditing(false); } } if (e.key === 'Escape') setEditing(false); }}
          className="w-full resize-none bg-transparent px-1 text-[15px] leading-relaxed outline-none" />
        <div className="mt-2 flex justify-end gap-2">
          <Btn size="sm" variant="ghost" onClick={() => { setEditing(false); setText(m.content); }}>Cancel</Btn>
          <Btn size="sm" disabled={!text.trim() || text.trim() === m.content} onClick={() => { onEdit(text.trim()); setEditing(false); }}>Save & send</Btn>
        </div>
      </div>
    );
  }
  return (
    <div className="group flex flex-col items-end">
      <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl bg-sand/80 px-4 py-2.5 text-[15px] leading-relaxed">{m.content}</div>
      <div className="mt-1 flex min-h-[28px] items-center gap-1">
        <span className="flex gap-1 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
          <Copy text={m.content} />
          {canEdit && <IconBtn label="Edit" onClick={() => setEditing(true)}><Icon name="pencil" className="h-3.5 w-3.5" /></IconBtn>}
        </span>
        {version && <Versions {...version} onPick={onPick} />}
      </div>
    </div>
  );
}

function AssistantMessage({ m, live }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    if (ref.current && !live) gsap.fromTo(ref.current, { y: 8, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'expo.out' });
  }, [m.id, live]);
  return (
    <div ref={ref} className="group">
      <Thinking steps={m.steps} live={live} ms={m.thoughtMs} />
      {(m.content || !live) && <Markdown>{m.content}</Markdown>}
      {!live && m.content && <div className="mt-1.5 flex gap-1 opacity-0 transition-opacity group-hover:opacity-100"><Copy text={m.content} /></div>}
    </div>
  );
}

function AskInner() {
  const params = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const sessions = useApi('/chat/sessions');
  const memory = useApi('/memory');
  const sid = params.get('c');
  const [chats, setChats] = useState({});
  const [text, setText] = useState('');
  const [status, setStatus] = useState('idle');
  const scroller = useRef(null);
  const stick = useRef(true);
  const [panel, setPanel] = useState(false);
  useEffect(() => { try { setPanel(localStorage.getItem('ask.history') === 'open'); } catch {} }, []);
  const togglePanel = () => setPanel((o) => { try { localStorage.setItem('ask.history', o ? 'closed' : 'open'); } catch {} return !o; });
  const subject = params.get('molecule') ? { kind: 'molecule', id: params.get('molecule') } : params.get('job') ? { kind: 'job', id: params.get('job') } : params.get('run') ? { kind: 'prediction_run', id: params.get('run') } : null;

  const patch = useCallback((id, fn) => setChats((all) => ({ ...all, [id]: fn({ ...EMPTY, ...all[id] }) })), []);
  const chat = { ...EMPTY, ...chats[sid] };

  // Every chat has its own UUID from the start (in the URL), so frames can never land in the wrong chat.
  useEffect(() => {
    if (!sid) {
      const q = new URLSearchParams(params.toString());
      const id = newId();
      patch(id, (c) => ({ ...c, rows: [] }));
      q.set('c', id);
      router.replace(`/app/ask?${q.toString()}`);
    }
  }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps

  const load = useCallback(async (id) => {
    try {
      const rows = await api(`/chat/sessions/${id}/messages`);
      patch(id, (c) => ({ ...c, rows }));
    } catch (err) {
      patch(id, (c) => ({ ...c, rows: [], error: err.status === 404 ? null : err }));
    }
  }, [patch]);

  useEffect(() => { if (sid && !chats[sid]?.rows && !chats[sid]?.busy) load(sid); }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => realtime?.onStatus(setStatus), []);
  useEffect(() => { realtime?.connect(); }, []);

  useEffect(() => {
    const off = realtime?.on((f) => {
      const id = f.session_id;
      if (f.type === 'error') { // not addressed to a chat (e.g. rate limit): release every chat still waiting
        setChats((all) => Object.fromEntries(Object.entries(all).map(([k, c]) => [k, c.busy ? { ...c, busy: false, live: null, error: { message: f.message } } : c])));
        return;
      }
      if (!id || !f.type?.startsWith('chat.')) return;
      if (f.type === 'chat.token') {
        patch(id, (c) => (c.live ? { ...c, live: { ...c.live, a: { ...c.live.a, content: c.live.a.content + f.text } } } : c));
      } else if (f.type === 'chat.tool_call') {
        // Text written before a tool call is the model narrating its work: it goes under Thinking.
        patch(id, (c) => {
          if (!c.live) return c;
          const a = c.live.a;
          const steps = [...a.steps, ...(a.content.trim() ? [{ kind: 'note', text: a.content.trim() }] : []), { kind: 'tool', tool: f.tool }];
          return { ...c, live: { ...c.live, a: { ...a, content: '', steps } } };
        });
      } else if (f.type === 'chat.reset') {
        patch(id, (c) => {
          if (!c.live) return c;
          const a = c.live.a;
          const step = f.reason === 'unverified' ? [{ kind: 'check' }] : a.content.trim() ? [{ kind: 'note', text: a.content.trim() }] : [];
          return { ...c, live: { ...c.live, a: { ...a, content: '', steps: [...a.steps, ...step] } } };
        });
      } else if (f.type === 'chat.done' && f.text !== undefined) {
        patch(id, (c) => {
          const a = c.live?.a;
          const steps = a ? { ...c.steps, [f.message_id]: { steps: a.steps, thoughtMs: Date.now() - a.startedAt } } : c.steps;
          return { ...c, busy: false, steps, live: c.live ? { ...c.live, a: { ...a, content: f.text, done: true } } : null };
        });
        api(`/chat/sessions/${id}/messages`).then((rows) => patch(id, (c) => ({ ...c, rows, live: null }))).catch(() => patch(id, (c) => ({ ...c, live: null })));
        sessions.reload();
        memory.reload();
      } else if (f.type === 'chat.error') {
        patch(id, (c) => ({ ...c, busy: false, live: null, error: { message: f.message } }));
        load(id);
      }
    });
    return off;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const kids = useMemo(() => childrenOf(chat.rows), [chat.rows]);
  const path = useMemo(() => branch(kids, chat.sel), [kids, chat.sel]);

  // While a turn runs, show the branch up to the message it continues, then the live exchange.
  const shown = chat.live ? path.slice(0, chat.live.parent ? path.findIndex((p) => p.m.id === chat.live.parent) + 1 : 0) : path;

  useEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [chats, sid]);

  const send = (body, { editOf = null, parent } = {}) => {
    const t = body.trim();
    if (!t || chat.busy || !sid || status !== 'open') return false;
    const tip = parent !== undefined ? parent : path.length ? path[path.length - 1].m.id : null;
    stick.current = true;
    patch(sid, (c) => ({ ...c, busy: true, error: null, live: { parent: tip, user: t, a: { content: '', steps: [], startedAt: Date.now() } } }));
    realtime.send({ type: 'chat.send', session_id: sid, subject: chat.rows?.length ? null : subject, text: t, parent_id: editOf ? null : tip, edit_of: editOf });
    return true;
  };
  const editMessage = (p, t) => {
    // A new version beside the edited message: the old one and its answer stay one click away.
    const parent = p.m.parent_id || null;
    patch(sid, (c) => ({ ...c, sel: { ...c.sel, [p.key]: p.n } }));
    send(t, { editOf: p.m.id, parent });
  };
  const pick = (key, i) => patch(sid, (c) => ({ ...c, sel: { ...c.sel, [key]: i } }));

  const removeSession = async (c) => {
    try {
      await api(`/projects/trash/chat_session/${c.id}`, { method: 'DELETE' });
      if (c.id === sid) fresh();
      sessions.reload();
      toast('Conversation moved to Trash');
    } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const forgetOne = async (m) => { try { await api(`/memory/${m.id}`, { method: 'DELETE' }); memory.reload(); } catch (e) { toast(e.message, { tone: 'error' }); } };
  const forgetAll = async () => { try { await api('/memory', { method: 'DELETE' }); memory.reload(); toast('Memory cleared'); } catch (e) { toast(e.message, { tone: 'error' }); } };
  const fresh = () => {
    const id = newId();
    patch(id, (c) => ({ ...c, rows: [] }));
    setText('');
    router.push(`/app/ask?c=${id}`);
  };

  const empty = !chat.live && path.length === 0;
  const composer = (
    <>
    <ErrorNote error={chat.error} />
    {status !== 'open' && <p className="mb-2 font-mono text-[11px] text-taupe">{status === 'unauthorized' ? 'Your session expired. Sign in again.' : 'Connecting…'}</p>}
    <form className="relative" onSubmit={(e) => { e.preventDefault(); if (send(text)) setText(''); }}>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={Math.min(6, Math.max(1, text.split('\n').length))} maxLength={8000} aria-label="Message"
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (send(text)) setText(''); } }}
        placeholder={chat.busy ? 'Answering… you can open another chat meanwhile' : 'Ask anything about your molecules…'}
        className="block w-full resize-none rounded-2xl border border-ink/15 bg-card py-4 pl-5 pr-14 shadow-[0_18px_40px_-28px_rgba(10,16,22,0.35)] text-[15px] leading-relaxed outline-none transition-colors focus:border-ink/40" />
      <button type="submit" aria-label="Send" disabled={!text.trim() || chat.busy || status !== 'open'}
        className="absolute bottom-2.5 right-2.5 flex h-9 w-9 items-center justify-center rounded-xl bg-ink text-paper transition-opacity disabled:opacity-25">
        {chat.busy ? <span className="h-3 w-3 rounded-[3px] bg-paper" /> : <Icon name="send" className="h-4 w-4" />}
      </button>
    </form>
    </>
  );

  return (
    <div className="relative flex min-h-0 flex-1 overflow-hidden rounded-2xl border border-ink/10 bg-paper/60">
        {panel && <button type="button" aria-label="Close history" onClick={togglePanel} className="absolute inset-0 z-10 bg-ink/10 lg:hidden" />}
        <aside className={cx('absolute inset-y-0 left-0 z-20 w-[280px] space-y-8 overflow-y-auto border-r border-ink/10 bg-card px-4 py-5 transition-transform duration-500 ease-snap lg:static lg:z-auto lg:bg-card/60',
          panel ? 'translate-x-0' : '-translate-x-full lg:hidden')}>
          <div>
            <p className="caption mb-3 text-[10px] text-taupe">History</p>
            <ul className="space-y-1">
              {sessions.data?.map((c) => (
                <li key={c.id} className="group relative">
                  <button type="button" onClick={() => { router.push(`/app/ask?c=${c.id}`); if (window.innerWidth < 1024) setPanel(false); }} className={cx('w-full rounded-xl border px-3 py-2.5 pr-9 text-left transition-colors', c.id === sid ? 'border-ink/20 bg-card shadow-sm' : 'border-transparent hover:bg-sand/60')}>
                    <span className="flex items-center gap-2">
                      {chats[c.id]?.busy && <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-ink" title="Answering" />}
                      <span className="block truncate text-[13.5px]">{c.title}</span>
                    </span>
                    <span className="mt-0.5 flex items-center gap-2 font-mono text-[10.5px] text-taupe">{ago(c.last_at)}{c.subject_kind && <><span>·</span>{label(c.subject_kind)}</>}</span>
                  </button>
                  <button type="button" aria-label="Delete conversation" onClick={() => removeSession(c)} className="absolute right-2 top-2.5 rounded-md p-1 text-taupe opacity-0 transition-opacity hover:text-ink focus:opacity-100 group-hover:opacity-100"><Icon name="trash" className="h-3.5 w-3.5" /></button>
                </li>
              ))}
              {sessions.data?.length === 0 && <li className="px-1 text-[13px] text-taupe">Your conversations will appear here.</li>}
            </ul>
          </div>
          <div>
            <div className="mb-3 flex items-center justify-between"><p className="caption text-[10px] text-taupe">What I remember</p>{memory.data?.length > 0 && <button type="button" className="font-mono text-[10px] text-taupe hover:text-ink" onClick={forgetAll}>Forget all</button>}</div>
            <ul className="space-y-1.5">
              {memory.data?.map((m) => (
                <li key={m.id} className="group flex items-start gap-2 rounded-lg border border-ink/[0.07] bg-card px-3 py-2 text-[12.5px] leading-snug">
                  <span className="flex-1">{m.fact}</span>
                  <button type="button" aria-label="Forget this" onClick={() => forgetOne(m)} className="text-taupe opacity-0 transition-opacity hover:text-ink focus:opacity-100 group-hover:opacity-100"><Icon name="close" className="h-3.5 w-3.5" /></button>
                </li>
              ))}
              {memory.data?.length === 0 && <li className="text-[12.5px] leading-snug text-taupe">Nothing yet. When you say things like “I work on BACE-1”, I remember it for later chats. You can remove anything here.</li>}
            </ul>
          </div>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-14 shrink-0 items-center gap-3 border-b border-ink/10 px-3 sm:px-4">
            <button type="button" onClick={togglePanel} aria-expanded={panel} aria-label={panel ? 'Hide history' : 'Show history'} title="History"
              className={cx('flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors', panel ? 'bg-sand text-ink' : 'text-taupe hover:bg-sand/70 hover:text-ink')}>
              <Icon name="jobs" className="h-4 w-4" />
              <span className="hidden sm:inline">History</span>
              {Object.values(chats).some((c) => c.busy) && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink" title="A chat is answering" />}
            </button>
            <p className="min-w-0 flex-1 truncate text-[14px] font-medium">{(sessions.data || []).find((c) => c.id === sid)?.title || 'New chat'}</p>
            <button type="button" onClick={fresh} className="flex items-center gap-1.5 rounded-lg border border-ink/15 px-3 py-1.5 text-[13px] transition-colors hover:border-ink/40">
              <Icon name="plus" className="h-3.5 w-3.5" /> New chat
            </button>
          </div>
          {subject && !chat.rows?.length && <div className="border-b border-ink/10 bg-sand/50 px-5 py-2.5 text-[13px]"><span className="caption mr-2 text-[9.5px] text-taupe">Context</span>This chat is about a {label(subject.kind).toLowerCase()} ({subject.id.slice(0, 8)}).</div>}
          <div ref={scroller} onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }} className="min-h-0 flex-1 thin-scroll overflow-y-auto overscroll-contain" aria-live="polite">
            <div className={cx('mx-auto w-full max-w-[52rem] px-5 sm:px-8', empty ? 'flex min-h-full flex-col py-6' : 'space-y-8 py-10')}>
              {empty && (
                <div className="flex flex-1 flex-col justify-center">
                  <p className="mb-6 text-center font-serif text-[2rem] leading-tight">What are you working on?</p>
                  {composer}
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
                <AssistantMessage key={p.m.id} m={{ ...p.m, ...(chat.steps[p.m.id] || {}) }} />
              )))}
              {chat.live && (
                <>
                  <UserMessage m={{ content: chat.live.user }} canEdit={false} />
                  <AssistantMessage m={chat.live.a} live={!chat.live.a.done} />
                </>
              )}
            </div>
          </div>
          {!empty && <div className="bg-gradient-to-t from-paper via-paper/90 to-transparent px-4 pb-5 pt-2"><div className="mx-auto max-w-[52rem]">{composer}</div></div>}
        </section>
    </div>
  );
}

export default function AskPage() {
  return <Suspense fallback={null}><AskInner /></Suspense>;
}
