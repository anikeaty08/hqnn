'use client';

import Link from 'next/link';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { askLink } from '../../lib/links';
import { Btn, ErrorNote, Field, Input, Panel, Select, cx } from '../app/kit';
import { canEdit } from '../app/common';
import { PROTEINS } from './constants';

/** Step 2: which protein, then start. */
export function Setup({ project, picked, onStarted }) {
  const targets = useApi(`/projects/${project.id}/targets`, [project.id]);
  const [pdb, setPdb] = useState('');
  const [target, setTarget] = useState('');
  const [ex, setEx] = useState(8);
  const [start, state] = useAction(
    () => api('/docking', { method: 'POST', body: { project_id: project.id, molecule_ids: picked, pdb_id: pdb.trim() || null, target_id: target || null, exhaustiveness: Number(ex) } }),
    { onSuccess: (o) => onStarted(o.job_id) },
  );
  const missing = !canEdit(project) ? 'You have a viewer role in this project, so you cannot start docking.' : !picked.length ? 'Choose at least one molecule.' : !pdb && !target ? 'Choose a protein.' : null;
  const known = PROTEINS.find(([id]) => id === pdb);
  return (
    <Panel caption="Protein" title="Where to dock" className="h-fit">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
        <div className="flex flex-wrap gap-2">
          {PROTEINS.map(([id, name, check]) => (
            <button key={id} type="button" title={check} onClick={() => { setPdb(id); setTarget(''); }} aria-pressed={pdb === id} className={cx('rounded-full border px-3 py-1 text-[12.5px] transition-colors', pdb === id ? 'border-ink bg-ink text-paper' : 'border-ink/15 hover:border-ink/40')}>{name}</button>
          ))}
        </div>
        {known && <p className="text-[12px] text-taupe">{pdb}: {known[2]} in our test.</p>}
        <Field label="PDB ID" hint="Pick a protein above, or type any 4-character code."><Input mono value={pdb} onChange={(e) => setPdb(e.target.value.toUpperCase())} placeholder="4IVT" maxLength={4} /></Field>
        <Link className="inline-block text-[13px] underline underline-offset-4" href={askLink({ projectId: project.id, q: 'Find protein structures (PDB ids) for this protein or disease, with one line on why each: ' })}>Find a protein by name in chat</Link>
        {targets.data?.length > 0 && <Field label="Or a project target"><Select value={target} onChange={(e) => { setTarget(e.target.value); setPdb(''); }}><option value="">None</option>{targets.data.map((t) => <option key={t.id} value={t.id}>{t.name}{t.structures.length ? ` · ${t.structures.join(', ')}` : ''}</option>)}</Select></Field>}
        <Field label={`Search effort · ${ex}`} hint="Higher searches longer."><input type="range" min="1" max="32" value={ex} onChange={(e) => setEx(e.target.value)} className="w-full accent-ink" /></Field>
        <ErrorNote error={state.error} />
        <div className="space-y-2 border-t border-ink/10 pt-4">
          <Btn type="submit" loading={state.loading} disabled={!!missing}>Start docking</Btn>
          {missing && <p className="text-[12.5px] text-taupe">{missing}</p>}
        </div>
      </form>
    </Panel>
  );
}
