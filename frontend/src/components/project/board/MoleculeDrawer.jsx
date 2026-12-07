'use client';

import Link from 'next/link';
import { useEffect, useRef } from 'react';
import gsap from 'gsap';
import { useApi } from '../../../lib/hooks';
import { date, short } from '../../../lib/format';
import { askLink } from '../../../lib/links';
import { Btn, Field, Loading, Select } from '../../app/kit';
import MoleculeView from '../../app/MoleculeView';
import { Comments } from '../Comments';
import { Decision } from './Decision';
import { STAGE_LABEL } from './stages';

function History({ moleculeId }) {
  const history = useApi(`/molecules/${moleculeId}/history`, [moleculeId]);
  if (history.loading && !history.data) return <Loading rows={2} />;
  if (!history.data?.length) return <p className="text-[13px] text-taupe">No predictions yet.</p>;
  return (
    <ul className="divide-y divide-ink/5 rounded-xl border border-ink/10 bg-card">
      {history.data.map((r) => (
        <li key={r.run_id}>
          <Link href={`/app/predict?run=${r.run_id}`} className="flex items-center justify-between px-4 py-2.5 text-[13px] hover:bg-sand/50">
            <span>{date(r.created_at)}</span>
            <span className="font-mono text-taupe">{short(r.run_id)} · open</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function MoleculeDrawer({ molecule: m, projectId, stages, editable, onClose, onMove, onDecided }) {
  const ref = useRef(null);
  const open = !!m;
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    gsap.fromTo(ref.current, { xPercent: 100 }, { xPercent: 0, duration: 0.7, ease: 'expo.out' });
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!m) return null;
  const q = 'What do we know about this molecule in this project, and what should happen to it next?';
  return (
    <div className="fixed inset-0 z-[150]">
      <div className="absolute inset-0 bg-ink/30" onClick={onClose} />
      <aside ref={ref} className="absolute inset-y-0 right-0 flex w-full max-w-[520px] flex-col overflow-y-auto bg-paper shadow-[-40px_0_80px_-40px_rgba(10,16,22,0.5)]" aria-label="Molecule details">
        <div className="flex items-start justify-between border-b border-ink/10 px-6 py-5">
          <h2 className="min-w-0 truncate font-serif text-[1.7rem]">{m.label || 'Unnamed molecule'}</h2>
          <button type="button" onClick={onClose} className="caption text-[10px] text-taupe hover:text-ink">Close</button>
        </div>
        <div className="space-y-6 p-6">
          <div className="rounded-2xl border border-ink/10 bg-card p-4"><MoleculeView smiles={m.smiles} width={440} height={220} /></div>
          <p className="break-all font-mono text-[12px] text-taupe">{m.smiles}</p>
          <div className="flex flex-wrap gap-2">
            <Btn size="sm" as={Link} href={`/app/predict?smiles=${encodeURIComponent(m.smiles)}`}>Check it</Btn>
            <Btn size="sm" variant="outline" as={Link} href={`/app/docking?molecule=${m.molecule_id}`}>Dock</Btn>
            <Btn size="sm" variant="outline" as={Link} href={`/app/studio?seed=${m.molecule_id}`}>Make variants</Btn>
            <Btn size="sm" variant="outline" as={Link} href={`/app/studio?tab=retro&smiles=${encodeURIComponent(m.smiles)}`}>Can it be made?</Btn>
            <Btn size="sm" variant="outline" as={Link} href={askLink({ projectId, molecule: m.molecule_id, q })}>Ask in chat</Btn>
          </div>
          <Decision molecule={m} projectId={projectId} editable={editable} onSaved={onDecided} />
          {editable && (
            <Field label="Column">
              <Select value="" onChange={(e) => e.target.value && onMove(m.molecule_id, e.target.value)}>
                <option value="" disabled>Move to…</option>
                {stages.map((s) => <option key={s} value={s}>{STAGE_LABEL[s] || s}</option>)}
              </Select>
            </Field>
          )}
          <div>
            <p className="caption mb-3 text-[10px] text-taupe">Prediction history</p>
            <History moleculeId={m.molecule_id} />
          </div>
          <Comments projectId={projectId} entityType="molecule" entityId={m.molecule_id} />
        </div>
      </aside>
    </div>
  );
}
