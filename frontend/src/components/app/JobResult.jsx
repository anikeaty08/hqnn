'use client';

import { Json } from './kit';

const pct = (p) => (typeof p === 'number' ? `${Math.round(p * 100)}%` : null);
const nice = (k) => k.replace(/_/g, ' ');

/** One retrosynthesis route: the reaction that makes the product, and what you would buy. */
function Route({ route, n }) {
  const step = route.children?.find((c) => c.type === 'reaction');
  const parts = step?.children?.filter((c) => c.type === 'mol') || [];
  const p = pct(step?.metadata?.policy_probability);
  return (
    <li className="rounded-xl border border-ink/10 p-4">
      <p className="caption text-[10px] text-taupe">Route {n}{p ? ` · ${p} typical for this reaction` : ''}</p>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px]">
        {parts.map((m, i) => (
          <span key={m.smiles + i} className="inline-flex items-center gap-2">
            {i > 0 && <span className="text-taupe">+</span>}
            <span className="break-all rounded-lg bg-sand px-2.5 py-1 font-mono text-[12px]">{m.smiles}</span>
            <span className={`text-[11px] ${m.in_stock ? 'text-ink' : 'text-taupe'}`}>{m.in_stock ? 'in stock' : 'not in stock'}</span>
          </span>
        ))}
        {parts.length > 0 && <span aria-hidden className="text-taupe">→</span>}
        <span className="break-all rounded-lg border border-ink/20 px-2.5 py-1 font-mono text-[12px]">{route.smiles}</span>
      </div>
    </li>
  );
}

/** A finished job's result in words, with the raw data tucked away. */
export function JobResult({ kind, result }) {
  if (!result || typeof result !== 'object') return null;
  const routes = Array.isArray(result.routes) ? result.routes : null;
  const facts = Object.entries(result).filter(([, v]) => ['string', 'number', 'boolean'].includes(typeof v));
  return (
    <div className="space-y-4">
      {routes && (
        <>
          <p className="text-[15px]">
            {result.solved ? `Found ${routes.length} way${routes.length === 1 ? '' : 's'} to make this molecule.` : 'No complete route was found.'}
          </p>
          <ol className="space-y-3">{routes.map((r, i) => <Route key={i} route={r} n={i + 1} />)}</ol>
        </>
      )}
      {!routes && facts.length > 0 && (
        <dl className="grid grid-cols-2 gap-3 text-[13px] sm:grid-cols-3">
          {facts.map(([k, v]) => (
            <div key={k}><dt className="caption text-[9px] text-taupe">{nice(k)}</dt><dd className="mt-1 break-words font-mono">{typeof v === 'number' && !Number.isInteger(v) ? v.toFixed(3) : String(v)}</dd></div>
          ))}
        </dl>
      )}
      <details className="text-[13px] text-taupe">
        <summary className="cursor-pointer select-none hover:text-ink">Raw data</summary>
        <div className="mt-3"><Json value={result} /></div>
      </details>
    </div>
  );
}
