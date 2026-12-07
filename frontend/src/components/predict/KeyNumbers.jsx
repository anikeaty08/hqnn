'use client';

import { UNITS, label, num } from '../../lib/format';

const KEYS = ['mol_weight', 'logp', 'tpsa', 'qed_exact', 'lipinski_violations'];

/** The handful of calculated numbers people look for first; the rest are under Details. */
export function KeyNumbers({ values = {} }) {
  return (
    <dl className="mt-4 flex flex-wrap gap-x-7 gap-y-3">
      {KEYS.filter((k) => k in values).map((k) => (
        <div key={k}>
          <dt className="caption text-[9px] text-taupe">{label(k)}</dt>
          <dd className="mt-0.5 font-serif text-[1.25rem]">{num(values[k])}<span className="ml-1 text-[12px] text-taupe">{UNITS[k] || ''}</span></dd>
        </div>
      ))}
    </dl>
  );
}
