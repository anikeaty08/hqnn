'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { label } from '../../lib/format';
import { ErrorNote, cx } from '../app/kit';
import { Icon } from '../app/icons';
import { useAsk } from './AskContext';
import { SUGGESTIONS } from './constants';
import { AssistantMessage, UserMessage } from './Messages';

export function Composer() {
  const { chat, status, send } = useAsk();
  const [text, setText] = useState('');
  const submit = () => { if (send(text)) setText(''); };
  return (
    <>
      <ErrorNote error={chat.error} />
      {status !== 'open' && <p className="mb-2 font-mono text-[11px] text-taupe">{status === 'unauthorized' ? 'Your session expired. Sign in again.' : 'Connecting…'}</p>}
      <form className="relative" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={Math.min(6, Math.max(1, text.split('\n').length))} maxLength={8000} aria-label="Message"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } }}
          placeholder={chat.busy ? 'Answering… you can open another chat meanwhile' : 'Ask anything about your molecules…'}
          className="block w-full resize-none rounded-2xl border border-ink/15 bg-card py-4 pl-5 pr-14 text-[15px] leading-relaxed shadow-[0_18px_40px_-28px_rgba(10,16,22,0.35)] outline-none transition-colors focus:border-ink/40" />
        <button type="submit" aria-label="Send" disabled={!text.trim() || chat.busy || status !== 'open'}
          className="absolute bottom-2.5 right-2.5 flex h-9 w-9 items-center justify-center rounded-xl bg-ink text-paper transition-opacity disabled:opacity-25">
          {chat.busy ? <span className="h-3 w-3 rounded-[3px] bg-paper" /> : <Icon name="send" className="h-4 w-4" />}
        </button>
      </form>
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
              <Composer />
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
        </div>
      </div>
      {!empty && <div className="bg-gradient-to-t from-paper via-paper/90 to-transparent px-4 pb-5 pt-2"><div className="mx-auto max-w-[52rem]"><Composer /></div></div>}
    </section>
  );
}
