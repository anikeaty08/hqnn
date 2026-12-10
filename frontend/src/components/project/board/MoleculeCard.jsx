'use client';

import { num } from '../../../lib/format';
import { cx } from '../../app/kit';
import Molecule2D from '../../app/Molecule2D';
import { DecisionBadge } from './Decision';

export function MoleculeCard({ molecule: m, editable, onOpen }) {
  return (
    <button
      type="button"
      data-board-card
      draggable={editable}
      onDragStart={(e) => { e.dataTransfer.setData('text/molecule', m.molecule_id); e.dataTransfer.effectAllowed = 'move'; }}
      onClick={() => onOpen(m.molecule_id)}
      className={cx('rounded-xl border border-ink/10 bg-card p-3 text-left transition-[border-color,transform] duration-300 hover:-translate-y-0.5 hover:border-ink/30', m.decision === 'drop' && 'opacity-60')}
    >
      <Molecule2D smiles={m.smiles} width={200} height={110} />
      <p className="mt-2 truncate text-[13.5px] font-medium">{m.label || 'Unnamed molecule'}</p>
      <p className="truncate font-mono text-[10.5px] text-taupe">{m.smiles}</p>
      <span className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-taupe">
        <DecisionBadge decision={m.decision} />
        {m.origin === 'generated' && <span className="rounded-full border border-ink/15 px-2 py-0.5">Generated</span>}
        {m.best_docking != null && <span className="rounded-full border border-ink/15 px-2 py-0.5">Dock {num(m.best_docking)}</span>}
        {m.checks === 0 && <span>Not checked yet</span>}
      </span>
    </button>
  );
}
