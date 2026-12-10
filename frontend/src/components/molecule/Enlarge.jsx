'use client';

import { useState } from 'react';
import { Btn, Dialog } from '../app/kit';
import Molecule2D from '../app/Molecule2D';

/** Past this many atoms a card-sized drawing is unreadable. */
const LARGE_HEAVY = 60;

export const heavyAtoms = (smiles) => (smiles?.match(/Cl|Br|Si|Se|[BCNOPSFI]|[bcnops]/g) || []).length;

/** A button that opens a big, scrollable drawing, shown only for large molecules. */
export function Enlarge({ smiles, dark = false }) {
  const [open, setOpen] = useState(false);
  const atoms = heavyAtoms(smiles);
  if (atoms <= LARGE_HEAVY) return null;
  const scale = Math.min(3, 1 + atoms / 120);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={`caption mt-2 block text-[10px] underline underline-offset-4 ${dark ? 'text-paper/70 hover:text-paper' : 'text-taupe hover:text-ink'}`}>
        Large molecule ({atoms} atoms): enlarge
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Structure" actions={<Btn variant="ghost" onClick={() => setOpen(false)}>Close</Btn>}>
        <div className="max-h-[60vh] overflow-auto rounded-xl border border-ink/10 bg-paper">
          <div style={{ width: `${scale * 100}%` }}><Molecule2D smiles={smiles} width={Math.round(460 * scale)} height={Math.round(340 * scale)} /></div>
        </div>
        <p className="mt-3 text-[12px] text-taupe">Scroll to move around the drawing.</p>
      </Dialog>
    </>
  );
}
