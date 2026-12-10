'use client';

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { Btn } from '../app/kit';
import { Icon } from '../app/icons';
import { Markdown } from '../app/Markdown';
import { RunDetails } from './RunDetails';
import { Thinking } from './Thinking';
import { TaskList } from './TaskList';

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

export function UserMessage({ m, version, onPick, onEdit, canEdit }) {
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

export function AssistantMessage({ m, live }) {
  const ref = useRef(null);
  const [details, setDetails] = useState(false);
  useLayoutEffect(() => {
    if (ref.current && !live) gsap.fromTo(ref.current, { y: 8, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'expo.out' });
  }, [m.id, live]);
  return (
    <div ref={ref} className="group">
      <TaskList items={(m.steps || []).filter((s) => s.kind === 'plan').pop()?.items} />
      <Thinking steps={(m.steps || []).filter((s) => s.kind !== 'plan')} live={live} ms={m.thought_ms} />
      {(m.content || !live) && <Markdown>{m.content}</Markdown>}
      {!live && m.content && (
        <div className="mt-1.5 flex gap-1 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
          <Copy text={m.content} />
          {m.id && <IconBtn label="Run details" onClick={() => setDetails(true)}><Icon name="jobs" className="h-3.5 w-3.5" /></IconBtn>}
        </div>
      )}
      {details && <RunDetails messageId={m.id} onClose={() => setDetails(false)} />}
    </div>
  );
}
