'use client';

import { useState } from 'react';
import { Notice, Panel, Stagger, Tabs } from '../app/kit';
import MoleculeView from '../app/MoleculeView';
import { DetailsTab } from './DetailsTab';
import { Endpoints } from './Endpoints';
import { KeyNumbers } from './KeyNumbers';
import { Refused } from './Refused';
import { ReportActions } from './ReportActions';
import { RulesTab } from './RulesTab';
import { Verdict } from './Verdict';

/** The Molecule Report: verdict and next steps on top, everything else behind three tabs. */
export function Report({ report: r, compare, setId, saved, onSaved }) {
  const [tab, setTab] = useState('predictions');
  if (r.rejection) return <Refused report={r} />;
  return (
    <Stagger className="space-y-6" deps={[r.run_id]}>
      <Panel bodyClass="p-0">
        <div className="grid lg:grid-cols-[1fr_1.3fr]">
          <div className="flex flex-col justify-center border-b border-ink/10 bg-paper/50 p-6 lg:border-b-0 lg:border-r">
            <MoleculeView smiles={r.smiles} width={400} height={240} />
          </div>
          <div className="p-6 lg:p-8">
            {r.verdict ? <Verdict verdict={r.verdict} /> : <h2 className="font-serif text-[1.7rem]">Calculated properties</h2>}
            <KeyNumbers values={r.computed?.values} />
            {compare?.verdict && <p className="mt-4 border-t border-ink/10 pt-3 text-[13.5px]"><span className="font-medium">{compare.model_name} says:</span> {compare.verdict.headline}</p>}
            <ReportActions report={r} saved={saved} setId={setId} onSaved={onSaved} />
          </div>
        </div>
      </Panel>
      {r.warnings?.length > 0 && (
        <Notice tone="warn" title="Read before using these numbers">
          <ul className="list-disc space-y-1 pl-4">{r.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </Notice>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'predictions', label: 'Predictions' }, { value: 'rules', label: 'Rules and alerts' }, { value: 'details', label: 'Details' }]} />
      {tab === 'predictions' && <Endpoints report={r} compare={compare} />}
      {tab === 'rules' && <RulesTab report={r} />}
      {tab === 'details' && <DetailsTab report={r} />}
      <p className="text-center text-[12px] text-taupe">{r.disclaimer}</p>
    </Stagger>
  );
}
