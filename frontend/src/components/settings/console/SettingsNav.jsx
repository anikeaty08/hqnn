'use client';

import Link from 'next/link';
import { cx } from '../../app/kit';

/** One sidebar for one set of settings. `base` is the page the links point at. */
export function SettingsNav({ label, base, items, current, footer }) {
  return (
    <nav aria-label={label} className="space-y-6 lg:sticky lg:top-24">
      <div>
        <p className="caption mb-2 px-3 text-[10px] text-taupe">{label}</p>
        <ul className="space-y-0.5" aria-label={label}>
          {items.map((s) => (
            <li key={s.id}>
              <Link href={`${base}?s=${s.id}`} scroll={false} aria-current={s.id === current ? 'page' : undefined}
                className={cx('block rounded-lg px-3 py-2 text-[14px] transition-colors', s.id === current ? 'bg-ink text-paper' : 'text-ink/70 hover:bg-sand/70 hover:text-ink')}>
                {s.label}
              </Link>
            </li>
          ))}
        </ul>
      </div>
      {footer}
    </nav>
  );
}
