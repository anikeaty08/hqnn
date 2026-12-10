'use client';

import { label, num, pct } from '../../lib/format';
import { Badge, Meter, Panel, Pass } from '../app/kit';

const RULE_NAMES = { lipinski: 'Lipinski', ghose: 'Ghose', veber: 'Veber', egan: 'Egan', muegge: 'Muegge', lead_likeness: 'Lead-likeness' };

/** Your own rules, the classic drug-likeness filters and structural alerts. */
export function RulesTab({ report: r }) {
  const cons = r.constraints;
  return (
    <div className="grid items-start gap-6 xl:grid-cols-2">
      {cons && (
        <Panel caption="Your rules" title={cons.passed_hard ? 'Passes every hard rule' : 'Fails a hard rule'} actions={cons.soft_score != null && <Badge tone="outline">Soft score {pct(cons.soft_score)}</Badge>}>
          <p className="mb-5 text-[14px] text-taupe">{cons.explanation}</p>
          <ul className="space-y-4">
            {cons.results.map((x) => (
              <li key={x.property}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <Pass ok={x.passed}>{label(x.property)}</Pass>
                  <span className="font-mono text-[12px] text-taupe">{num(x.actual)} <span className="text-stone">/ {x.limit}</span> <Badge className="ml-1">{x.kind}</Badge></span>
                </div>
                <Meter value={x.satisfaction} className="mt-2" />
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <Panel caption="Drug-likeness" title="Rule filters">
        <ul className="divide-y divide-ink/5">
          {Object.entries(r.computed?.rules || {}).map(([k, v]) => (
            <li key={k} className="flex items-start justify-between gap-4 py-3">
              <Pass ok={v.passed}>{RULE_NAMES[k] || label(k)}</Pass>
              <span className="text-right text-[12.5px] text-taupe">{v.violations.length ? v.violations.join(' · ') : 'No violations'}</span>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel caption="Structure" title="Alerts and absorption">
        <div className="space-y-5">
          {Object.entries(r.computed?.alerts || {}).map(([k, list]) => (
            <div key={k}>
              <Pass ok={list.length === 0}>{k.toUpperCase()} alerts</Pass>
              {list.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5 pl-6">{list.map((a) => <Badge key={a}>{a.replace(/_/g, ' ')}</Badge>)}</div>}
            </div>
          ))}
          {r.computed?.boiled_egg && (
            <p className="border-t border-ink/10 pt-4 text-[13.5px] text-taupe">
              BOILED-Egg estimate: {r.computed.boiled_egg.gi_absorbed ? 'absorbed from the gut' : 'not absorbed from the gut'}, {r.computed.boiled_egg.bbb_permeant ? 'reaches the brain' : 'stays out of the brain'}.
            </p>
          )}
        </div>
      </Panel>
    </div>
  );
}
