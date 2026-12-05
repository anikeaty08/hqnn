'use client';

import { cx } from '../app/kit';
import { Icon } from '../app/icons';

/** The agent's live to-do list, kept in view above its answer (like Claude Code's): done, doing, pending. */
export function TaskList({ items }) {
  if (!items?.length) return null;
  const done = items.filter((i) => i.status === 'done').length;
  return (
    <div className="mb-4 rounded-xl border border-ink/10 bg-card px-4 py-3">
      <p className="caption mb-2 flex items-center justify-between text-[10px] text-taupe"><span>Tasks</span><span className="font-mono">{done}/{items.length}</span></p>
      <ul className="space-y-1.5">
        {items.map((it, i) => (
          <li key={i} className="flex items-start gap-2.5 text-[13.5px] leading-snug">
            <span aria-hidden="true" className={cx('mt-[3px] flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[4px] border',
              it.status === 'done' ? 'border-ink bg-ink text-paper' : it.status === 'doing' ? 'border-ink' : 'border-ink/25')}>
              {it.status === 'done' && <Icon name="check" className="h-2.5 w-2.5" strokeWidth={2.5} />}
              {it.status === 'doing' && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink" />}
            </span>
            <span className={cx(it.status === 'done' && 'text-taupe line-through decoration-ink/20', it.status === 'doing' && 'font-medium text-ink', it.status === 'pending' && 'text-ink/70')}>{it.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
