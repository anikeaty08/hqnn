'use client';

import { num } from '../../lib/format';
import { Badge, Btn, cx } from '../app/kit';

const NAMES = { quantum: 'Quantum', classical: 'Classical twin' };

/** One model in the catalog with how it did on molecules it never trained on. */
export function ModelCard({ model: m, selected = false, onSelect, children }) {
  return (
    <article className={cx('rounded-2xl border p-5', selected ? 'border-ink' : 'border-ink/10')}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-serif text-[1.35rem]">{m.name} {m.beta && <Badge>beta</Badge>} {selected && <Badge tone="ink">in use</Badge>}</h3>
          <p className="mt-1 max-w-2xl text-[13.5px] text-taupe">{m.description}</p>
        </div>
        {onSelect && !selected && <Btn size="sm" variant="outline" onClick={onSelect}>Use this</Btn>}
      </div>
      {m.ready ? (
        <dl className="mt-4 grid gap-3 sm:grid-cols-2">
          {m.variants.map((v) => (
            <div key={v.variant} className="rounded-xl bg-sand/50 p-3 text-[13px]">
              <dt className="caption text-[9.5px] text-taupe">{NAMES[v.variant] || v.variant}</dt>
              <dd className="mt-1">
                {v.endpoints} endpoints
                {v.mean_roc_auc != null && <> · yes/no score {num(v.mean_roc_auc, 3)} (ROC-AUC, 1 is perfect, 0.5 is a coin toss)</>}
                {v.mean_r2 != null && <> · number score {num(v.mean_r2, 3)} (R², 1 is perfect)</>}
              </dd>
            </div>
          ))}
        </dl>
      ) : <p className="mt-3 text-[13px] text-taupe">Not available yet.</p>}
      {children}
    </article>
  );
}
