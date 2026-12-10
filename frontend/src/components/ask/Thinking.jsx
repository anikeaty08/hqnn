'use client';

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { label } from '../../lib/format';
import { cx } from '../app/kit';
import { Icon } from '../app/icons';
import { TOOL_NAMES } from './constants';

/** The model's working steps: notes it wrote, tools it ran (what each looked up, what came back), drafts it re-checked. */
export function Thinking({ steps = [], live, ms }) {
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
              <Step s={s} />
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Step({ s }) {
  if (s.kind === 'note') return <span>{s.text}</span>;
  if (s.kind === 'check') return <span>Re-checked the draft against the tool results and rewrote it.</span>;
  if (s.kind === 'retry') return <span>The connection to the model dropped; started the answer again.</span>;
  if (s.kind === 'plan') {
    return (
      <span className="block">
        <span className="text-ink/80">Plan</span>
        <span className="mt-1 block space-y-0.5">
          {(s.items || []).map((it, i) => (
            <span key={i} className="flex items-start gap-2 text-[12.5px]">
              <span aria-hidden="true" className={cx('mt-[3px] flex h-3 w-3 shrink-0 items-center justify-center rounded-[3px] border', it.status === 'done' ? 'border-ink/50 bg-ink/80 text-paper' : 'border-ink/30')}>
                {it.status === 'done' && <Icon name="check" className="h-2.5 w-2.5" strokeWidth={2.5} />}
              </span>
              <span className={cx(it.status === 'done' && 'text-taupe/70 line-through decoration-ink/20', it.status === 'doing' && 'text-ink/85')}>{it.text}</span>
            </span>
          ))}
        </span>
      </span>
    );
  }
  return (
    <>
      <span className="text-ink/80">{TOOL_NAMES[s.tool] || label(s.tool)}</span>
      {(s.detail || s.result) && (
        <span className="mt-1 flex items-start gap-1.5 pl-1 font-mono text-[11.5px] text-taupe/90">
          <span aria-hidden="true" className="mt-[1px] h-2.5 w-2.5 shrink-0 rounded-bl-[3px] border-b border-l border-ink/25" />
          <span className="min-w-0 break-words">
            {s.detail}
            {s.detail && s.result && <span className="text-ink/30"> → </span>}
            {s.result && <span className={cx(s.result.startsWith('error') && 'text-umber')}>{s.result}</span>}
            {s.ms != null && <span className="text-ink/30"> · {s.ms < 1000 ? `${s.ms} ms` : `${(s.ms / 1000).toFixed(1)} s`}</span>}
          </span>
        </span>
      )}
    </>
  );
}
