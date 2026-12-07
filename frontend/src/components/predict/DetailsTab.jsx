'use client';

import { label, num, pct, short, UNITS } from '../../lib/format';
import { Meter, Panel, Table } from '../app/kit';
import MoleculeView from '../app/MoleculeView';

const PHYS = ['mol_weight', 'logp', 'tpsa', 'hbd', 'hba', 'rotatable_bonds', 'molar_refractivity', 'ring_count', 'aromatic_rings', 'formal_charge', 'fraction_csp3', 'heavy_atoms', 'qed_exact', 'sa_score'];

export function Computed({ values }) {
  return (
    <Panel caption="Calculated exactly (RDKit)" title="Physical and chemical properties">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4 xl:grid-cols-7">
        {PHYS.filter((k) => k in values).map((k) => (
          <div key={k} className="border-b border-ink/10 pb-3">
            <dt className="caption text-[9px] text-taupe">{label(k)}</dt>
            <dd className="mt-1 font-serif text-[1.3rem]">{num(values[k])}<span className="ml-1 text-[12px] text-taupe">{UNITS[k] || ''}</span></dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}

/** The numbers behind the verdict: calculated values, measured data, similar drugs and how it was run. */
export function DetailsTab({ report: r }) {
  return (
    <div className="space-y-6">
      <Computed values={r.computed?.values || {}} />
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel caption="Evidence" title="Measured values">
          {r.evidence?.experimental?.length ? (
            <Table rows={r.evidence.experimental} rowKey={(e, i) => `${e.property}-${i}`} columns={[
              { key: 'property', label: 'Property', render: (e) => label(e.property) },
              { key: 'value', label: 'Measured', render: (e) => <span className="font-mono">{num(e.value)}</span> },
              { key: 'dataset', label: 'Dataset', render: (e) => <span className="text-taupe">{e.dataset}</span> },
            ]} />
          ) : <p className="text-[14px] text-taupe">This exact molecule is not in any training dataset, so there is no measured value to show beside the prediction.</p>}
        </Panel>
        <Panel caption="This run" title="How it was made">
          <dl className="space-y-3 text-[13px]">
            <div><dt className="caption text-[9px] text-taupe">Model</dt><dd className="mt-1">{r.model_name}{r.model_version ? ` · version ${r.model_version}` : ''}</dd></div>
            <div><dt className="caption text-[9px] text-taupe">InChIKey</dt><dd className="mt-1 break-all font-mono">{r.inchikey}</dd></div>
            <div><dt className="caption text-[9px] text-taupe">Run</dt><dd className="mt-1 font-mono">{short(r.run_id)}</dd></div>
          </dl>
        </Panel>
      </div>
      {r.similar_drugs?.length > 0 && (
        <Panel caption="Context" title="Nearest approved drugs">
          <ul className="grid gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {r.similar_drugs.map((d) => (
              <li key={d.name} className="rounded-xl border border-ink/10 p-3">
                <MoleculeView smiles={d.smiles} width={200} height={130} />
                <div className="mt-2 flex items-center justify-between gap-2">
                  <span className="truncate text-[13px] font-medium capitalize">{d.name}</span>
                  <span className="font-mono text-[11px] text-taupe">{pct(d.similarity)}</span>
                </div>
                <Meter value={d.similarity} className="mt-2" />
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
