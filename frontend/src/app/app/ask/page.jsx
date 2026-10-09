'use client';

import { Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import gsap from 'gsap';
import { api } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useApi } from '../../../lib/hooks';
import { ago, label } from '../../../lib/format';
import { Badge, Btn, ErrorNote, Loading, Notice, PageHeader, Textarea, cx, useToast } from '../../../components/app/kit';
import { Icon } from '../../../components/app/icons';
import { useWorkspace } from '../../../components/app/workspace';

const TOOL_NAMES = {
  predict_properties: 'Predicting properties', lookup_pubchem: 'Searching PubChem', search_literature: 'Searching literature', web_search: 'Searching the web',
  similar_molecules: 'Finding similar molecules', explain_prediction: 'Explaining the prediction', get_job: 'Reading the job', get_molecule: 'Reading the molecule',
};
const SUGGESTIONS = [
  'What is the LogP of aspirin and is it drug-like?',
  'Compare caffeine and theobromine for blood-brain barrier penetration.',
  'What does the literature say about hERG liability in CNS drugs?',
  'Why would a molecule fail Lipinski’s rule of five?',
];
const CONF = { high: 'ink', medium: 'outline', low: 'muted' };

function Message({ m, onEdit, onDelete, last }) {
  const ref = useRef(null);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(m.content);
  useLayoutEffect(() => {
    if (ref.current && !m.streaming) gsap.fromTo(ref.current, { y: 12, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: 'expo.out' });
  }, [m.id, m.streaming]);
  const user = m.role === 'user';
  return (
    <div ref={ref} className={cx('flex', user ? 'justify-end' : 'justify-start')}>
      <div className={cx('max-w-[min(720px,92%)] rounded-2xl px-5 py-4', user ? 'bg-ink text-paper' : 'border border-ink/10 bg-card')}>
        {m.tools?.length > 0 && (
          <div className="mb-3 flex flex-wrap gap-1.5">
            {m.tools.map((t, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 rounded-full border border-ink/15 px-2.5 py-0.5 font-mono text-[10px] text-taupe">
                <span className={cx('h-1.5 w-1.5 rounded-full bg-ink', m.streaming && i === m.tools.length - 1 && 'animate-pulse')} />
                {TOOL_NAMES[t] || label(t)}
              </span>
            ))}
          </div>
        )}
        {editing ? (
          <div className="space-y-2">
            <Textarea value={text} onChange={(e) => setText(e.target.value)} className="min-h-[72px] bg-paper/10 text-ink" />
            <div className="flex gap-2"><Btn size="sm" variant="light" disabled={!text.trim()} onClick={() => { onEdit(m, text.trim()); setEditing(false); }}>Resend</Btn><Btn size="sm" variant="ghost" className="text-paper/70" onClick={() => setEditing(false)}>Cancel</Btn></div>
          </div>
        ) : (
          <p className="whitespace-pre-wrap text-[15.5px] leading-relaxed">{m.content}{m.streaming && <span className="caret" aria-hidden="true" />}</p>
        )}
        {!user && !m.streaming && m.content && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-ink/10 pt-3">
            {m.confidence && <Badge tone={CONF[m.confidence]}>{m.confidence} confidence</Badge>}
            {m.citations?.map((c, i) => (
              c.url ? <a key={i} href={c.url} target="_blank" rel="noreferrer" className="inline-flex max-w-[260px] items-center gap-1 truncate rounded-full border border-ink/15 px-2.5 py-0.5 text-[11px] text-ink/70 hover:border-ink hover:text-ink"><span className="font-mono text-[9px] text-taupe">[{i + 1}]</span>{c.title || c.id}</a>
                : <span key={i} className="rounded-full border border-ink/15 px-2.5 py-0.5 text-[11px] text-ink/70"><span className="font-mono text-[9px] text-taupe">[{i + 1}]</span> {c.title || c.id}</span>
            ))}
          </div>
        )}
        {user && !editing && m.id && last && (
          <div className="mt-2 flex gap-3 font-mono text-[10px] text-paper/50"><button type="button" className="hover:text-paper" onClick={() => setEditing(true)}>Edit</button><button type="button" className="hover:text-paper" onClick={() => onDelete(m)}>Delete</button></div>
        )}
      </div>
    </div>
  );
}

function AskInner() {
  const params = useSearchParams();
  const toast = useToast();
  const { projectId } = useWorkspace();
  const sessions = useApi('/chat/sessions');
  const memory = useApi('/memory');
  const [sid, setSid] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [status, setStatus] = useState('idle');
  const scroller = useRef(null);
  const subject = params.get('molecule') ? { kind: 'molecule', id: params.get('molecule') } : params.get('job') ? { kind: 'job', id: params.get('job') } : params.get('run') ? { kind: 'prediction_run', id: params.get('run') } : null;
  const sidRef = useRef(null);
  sidRef.current = sid;

  useEffect(() => realtime?.onStatus(setStatus), []);
  useEffect(() => { realtime?.connect(); }, []);
  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' }); }, [messages]);

  const load = useCallback(async (id) => {
    try {
      const rows = await api(`/chat/sessions/${id}/messages`);
      setMessages(rows.map((r) => ({ ...r, tools: [] })));
    } catch (err) { setError(err); }
  }, []);

  useEffect(() => {
    const off = realtime?.on((f) => {
      if (f.type === 'chat.token') {
        if (!sidRef.current) { setSid(f.session_id); sidRef.current = f.session_id; }
        if (f.session_id !== sidRef.current) return;
        setMessages((ms) => {
          const last = ms[ms.length - 1];
          if (last?.streaming) return [...ms.slice(0, -1), { ...last, content: last.content + f.text }];
          return [...ms, { id: null, role: 'assistant', content: f.text, streaming: true, tools: [] }];
        });
      } else if (f.type === 'chat.tool_call') {
        if (!sidRef.current) { setSid(f.session_id); sidRef.current = f.session_id; }
        setMessages((ms) => {
          const last = ms[ms.length - 1];
          if (last?.streaming) return [...ms.slice(0, -1), { ...last, tools: [...last.tools, f.tool] }];
          return [...ms, { id: null, role: 'assistant', content: '', streaming: true, tools: [f.tool] }];
        });
      } else if (f.type === 'chat.done' && f.text !== undefined) {
        setSid(f.session_id);
        sidRef.current = f.session_id;
        setBusy(false);
        setMessages((ms) => {
          const last = ms[ms.length - 1];
          const done = { id: f.message_id, role: 'assistant', content: f.text, citations: f.citations, confidence: f.confidence, tools: last?.streaming ? last.tools : [] };
          return last?.streaming ? [...ms.slice(0, -1), done] : [...ms, done];
        });
        sessions.reload();
        memory.reload();
        api(`/chat/sessions/${f.session_id}/messages`).then((rows) => setMessages((ms) => ms.map((m) => (m.role === 'user' && !m.id ? { ...m, id: rows.find((r) => r.role === 'user' && r.content === m.content)?.id ?? m.id } : m)))).catch(() => {});
      } else if (f.type === 'chat.reset') {
        setMessages((ms) => (ms[ms.length - 1]?.streaming ? [...ms.slice(0, -1), { ...ms[ms.length - 1], content: '', tools: ms[ms.length - 1].tools }] : ms));
      } else if (f.type === 'chat.error' || (f.type === 'error' && busy)) {
        setBusy(false);
        setMessages((ms) => ms.filter((m) => !(m.streaming && !m.content)).map((m) => ({ ...m, streaming: false })));
        setError({ message: f.message });
      }
    });
    return off;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const send = (t = text) => {
    const body = t.trim();
    if (!body || busy) return;
    setError(null);
    setBusy(true);
    setText('');
    setMessages((ms) => [...ms, { id: null, role: 'user', content: body }]);
    realtime.send({ type: 'chat.send', session_id: sid, subject: sid ? null : subject, text: body });
  };
  const edit = (m, t) => {
    realtime.send({ type: 'chat.edit', message_id: m.id, text: t });
    setMessages((ms) => ms.slice(0, ms.findIndex((x) => x === m)));
    send(t);
  };
  const remove = (m) => {
    realtime.send({ type: 'chat.delete', message_id: m.id });
    setMessages((ms) => ms.filter((x) => x !== m));
    toast('Message deleted');
  };
  const removeSession = async (c) => {
    try {
      await api(`/projects/trash/chat_session/${c.id}`, { method: 'DELETE' });
      if (c.id === sid) fresh();
      sessions.reload();
      toast('Conversation moved to Trash');
    } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const forgetOne = async (m) => {
    try { await api(`/memory/${m.id}`, { method: 'DELETE' }); memory.reload(); } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const forgetAll = async () => {
    try { await api('/memory', { method: 'DELETE' }); memory.reload(); toast('Memory cleared'); } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const fresh = () => { setSid(null); sidRef.current = null; setMessages([]); setError(null); };

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Intelligence" title="Ask AI" description="Read-only answers grounded in this platform’s own tools. Every number comes from a tool result, and every claim is cited." actions={<Btn variant="outline" onClick={fresh}>New chat</Btn>} />
      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <aside className="hidden space-y-8 lg:block">
          <div>
            <p className="caption mb-3 text-[10px] text-taupe">History</p>
            <ul className="space-y-1">
              {sessions.data?.map((c) => (
                <li key={c.id} className="group relative">
                  <button type="button" onClick={() => { setSid(c.id); load(c.id); setError(null); }} className={cx('w-full rounded-xl border px-3 py-2.5 pr-9 text-left transition-colors', c.id === sid ? 'border-ink/20 bg-card shadow-sm' : 'border-transparent hover:bg-sand/60')}>
                    <span className="block truncate text-[13.5px]">{c.title}</span>
                    <span className="mt-0.5 flex items-center gap-2 font-mono text-[10.5px] text-taupe">{ago(c.last_at)}<span>·</span>{c.messages} msg{c.subject_kind && <><span>·</span>{label(c.subject_kind)}</>}</span>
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
        <section className="flex h-[calc(100vh-17rem)] min-h-[520px] flex-col overflow-hidden rounded-2xl border border-ink/10 bg-paper/50">
          {subject && !sid && <div className="border-b border-ink/10 bg-sand/50 px-5 py-2.5 text-[13px]"><span className="caption mr-2 text-[9.5px] text-taupe">Context</span>This chat is about a {label(subject.kind).toLowerCase()} ({subject.id.slice(0, 8)}).</div>}
          <div ref={scroller} className="flex-1 space-y-5 overflow-y-auto px-4 py-6 sm:px-6" aria-live="polite">
            {messages.length === 0 && (
              <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center text-center">
                <Icon name="ask" className="h-9 w-9 text-stone" strokeWidth={1.2} />
                <p className="mt-5 font-serif text-[1.7rem]">Ask about a molecule, result or target.</p>
                <div className="mt-6 grid w-full gap-2">
                  {SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => send(s)} className="rounded-xl border border-ink/10 bg-card px-4 py-3 text-left text-[14px] text-ink/80 transition-[border-color,transform] hover:-translate-y-0.5 hover:border-ink/40">{s}</button>)}
                </div>
              </div>
            )}
            {messages.map((m, i) => <Message key={m.id || `t${i}`} m={m} onEdit={edit} onDelete={remove} last={i === messages.length - 2 || i === messages.length - 1} />)}
            {busy && !messages.some((m) => m.streaming) && <p className="font-mono text-[12px] text-taupe">Thinking<span className="caret" /></p>}
          </div>
          <div className="border-t border-ink/10 bg-card p-4">
            <ErrorNote error={error} />
            {status !== 'open' && <p className="mb-2 font-mono text-[11px] text-taupe">{status === 'unauthorized' ? 'Your session expired. Sign in again.' : 'Connecting to live updates…'}</p>}
            <form className="flex items-end gap-3" onSubmit={(e) => { e.preventDefault(); send(); }}>
              <Textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }} placeholder="Ask anything about your molecules…" className="min-h-[52px] flex-1" maxLength={8000} aria-label="Message" />
              <Btn type="submit" loading={busy} disabled={!text.trim() || status !== 'open'}>Send</Btn>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}

export default function AskPage() {
  return <Suspense fallback={null}><AskInner /></Suspense>;
}
