'use client';

import { Empty, ErrorNote, Loading, Panel, cx } from '../app/kit';
import { canEdit } from '../app/common';
import Molecule2D from '../app/Molecule2D';
import { AddMolecule } from './AddMolecule';

/** Step 1: which molecules to dock. Click a card to select it. */
export function Ligands({ project, board, picked, setPicked }) {
  const mols = board.data ? Object.values(board.data.columns).flat() : [];
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  return (
    <Panel caption="Molecules" title={`Choose molecules · ${picked.length} selected`}>
      {canEdit(project) && <AddMolecule project={project} onAdded={(id) => { board.reload(); setPicked((p) => (p.includes(id) ? p : [...p, id])); }} />}
      <ErrorNote error={board.error} />
      {board.loading && !board.data ? <Loading /> : mols.length === 0 ? <Empty title="No molecules yet" body="Add one above, then click it to select it." /> : (
        <div className="grid max-h-[520px] gap-3 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
          {mols.map((m) => {
            const on = picked.includes(m.molecule_id);
            return (
              <button key={m.molecule_id} type="button" onClick={() => toggle(m.molecule_id)} aria-pressed={on} className={cx('rounded-xl border p-3 text-left transition-[border-color,background-color]', on ? 'border-ink bg-sand/60' : 'border-ink/10 hover:border-ink/30')}>
                <Molecule2D smiles={m.smiles} width={220} height={110} />
                <p className="mt-2 truncate text-[13px] font-medium">{m.label || 'Unnamed'}</p>
                {m.decision === 'drop' && <p className="text-[11px] text-rose-900">Dropped by the team</p>}
              </button>
            );
          })}
        </div>
      )}
    </Panel>
  );
}
