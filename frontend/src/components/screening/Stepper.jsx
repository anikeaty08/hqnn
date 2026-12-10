'use client';

import { cx } from '../app/kit';

const STEPS = ['Upload', 'Validate', 'Screen', 'Results'];

export function Stepper({ step }) {
  return (
    <ol className="flex items-center gap-2 overflow-x-auto" aria-label="Progress">
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2">
          <span className={cx('flex h-7 min-w-7 items-center justify-center rounded-full border px-2 font-mono text-[11px] transition-colors duration-500', i < step ? 'border-ink bg-ink text-paper' : i === step ? 'border-ink text-ink' : 'border-ink/15 text-taupe')}>{i + 1}</span>
          <span className={cx('caption text-[10.5px]', i <= step ? 'text-ink' : 'text-taupe')}>{s}</span>
          {i < STEPS.length - 1 && <span className={cx('mx-1 h-px w-8 transition-colors duration-500 sm:w-14', i < step ? 'bg-ink' : 'bg-ink/15')} />}
        </li>
      ))}
    </ol>
  );
}
