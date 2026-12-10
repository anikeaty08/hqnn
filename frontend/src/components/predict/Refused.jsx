'use client';

import Link from 'next/link';
import { askLink } from '../../lib/links';
import { Btn, Panel } from '../app/kit';
import MoleculeView from '../app/MoleculeView';
import { Computed } from './DetailsTab';

/** A structure the models cannot score: say so plainly, and still show what can be calculated exactly. */
export function Refused({ report: r }) {
  const rej = r.rejection;
  return (
    <div className="space-y-6">
      <Panel caption="Cannot be scored" title={rej.title}>
        <div className="grid gap-8 lg:grid-cols-[1fr_1.1fr]">
          <div>
            <MoleculeView smiles={r.smiles} width={420} height={240} />
            <p className="mt-3 break-all font-mono text-[12px] text-taupe">{r.smiles}</p>
          </div>
          <div>
            <p className="text-[15px] leading-relaxed text-ink/85">{rej.message}</p>
            <p className="mt-4 text-[14px] leading-relaxed text-taupe">{rej.hint}</p>
            <p className="mt-4 text-[13px] text-taupe">Heavy atoms: {rej.heavy_atoms}</p>
            <div className="mt-5"><Btn size="sm" variant="outline" as={Link} href={askLink({ molecule: r.molecule_id })}>Ask in chat</Btn></div>
          </div>
        </div>
      </Panel>
      <Computed values={r.computed?.values || {}} />
    </div>
  );
}
