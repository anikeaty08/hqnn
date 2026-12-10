'use client';

import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { short } from '../../lib/format';
import { Btn, ErrorNote, Field, Input, Panel, Segmented, Select, useToast } from '../app/kit';
import { canEdit } from '../app/common';
import Molecule2D from '../app/Molecule2D';

const MODES = [{ value: 'seed', label: 'Improve a molecule' }, { value: 'scaffold', label: 'Keep a core' }, { value: 'scratch', label: 'From scratch' }];

/** Step 1 and 2: what a good molecule must satisfy, where to start, then generate. */
export function GoalForm({ project, onStarted }) {
  const params = useSearchParams();
  const toast = useToast();
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const targets = useApi(`/projects/${project.id}/targets`, [project.id]);
  const [f, setF] = useState({ mode: params.get('mode') || 'seed', cs: params.get('cs') || '', seed_molecule_id: params.get('seed') || '', seed_smiles: '', scaffold_smiles: '', target_id: '', count: 100, rounds: 5, keep: 20, seed: 0 });
  const [advanced, setAdvanced] = useState(false);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const [start, state] = useAction(
    () => api('/generation', {
      method: 'POST',
      body: {
        project_id: project.id, constraint_set_id: f.cs, mode: f.mode,
        seed_molecule_id: f.mode === 'seed' && f.seed_molecule_id && !f.seed_smiles ? f.seed_molecule_id : null,
        seed_smiles: f.mode === 'seed' && f.seed_smiles ? f.seed_smiles : null,
        scaffold_smiles: f.mode === 'scaffold' ? f.scaffold_smiles : null,
        target_id: f.target_id || null,
        count: Number(f.count), rounds: Number(f.rounds), keep: Number(f.keep), seed: Number(f.seed),
      },
    }),
    { onSuccess: (r) => { toast('Generation started'); onStarted(r); } },
  );
  useEffect(() => {
    if (!f.cs && presets.data?.length) setF((s) => ({ ...s, cs: presets.data[0].id }));
  }, [presets.data, f.cs]);
  const drawn = f.mode === 'seed' ? f.seed_smiles : f.mode === 'scaffold' ? f.scaffold_smiles : '';

  return (
    <Panel caption="Step 1" title="Goal" className="h-fit">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(); }}>
        {project.goal && <p className="rounded-xl bg-sand/60 p-3 text-[13px] text-ink/80">{project.goal}</p>}
        <Field label="Rules a good molecule must pass">
          <Select required value={f.cs} onChange={set('cs')}><option value="" disabled>Choose…</option>{presets.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
        </Field>
        <Field label="Start from"><Segmented size="sm" value={f.mode} onChange={(mode) => setF((s) => ({ ...s, mode }))} options={MODES} /></Field>
        {f.mode === 'seed' && (
          <>
            <Field label="Molecule (SMILES)"><Input mono value={f.seed_smiles} onChange={set('seed_smiles')} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
            {f.seed_molecule_id && !f.seed_smiles && <p className="font-mono text-[11.5px] text-taupe">Starting from the molecule you chose ({short(f.seed_molecule_id)})</p>}
          </>
        )}
        {f.mode === 'scaffold' && <Field label="Core (SMILES)" hint="Every candidate keeps this."><Input mono required value={f.scaffold_smiles} onChange={set('scaffold_smiles')} placeholder="c1ccccc1" /></Field>}
        {drawn && <div className="rounded-xl border border-ink/10 bg-paper/60 p-2"><Molecule2D smiles={drawn} width={340} height={120} /></div>}
        <button type="button" onClick={() => setAdvanced((a) => !a)} className="caption text-[10px] underline underline-offset-4">{advanced ? 'Hide' : 'Show'} advanced settings</button>
        {advanced && (
          <div className="space-y-4">
            <Field label="Target (optional)"><Select value={f.target_id} onChange={set('target_id')}><option value="">None</option>{targets.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Per round"><Input type="number" min="1" max="2000" value={f.count} onChange={set('count')} /></Field>
              <Field label="Rounds"><Input type="number" min="1" max="30" value={f.rounds} onChange={set('rounds')} /></Field>
              <Field label="Keep"><Input type="number" min="1" max="200" value={f.keep} onChange={set('keep')} /></Field>
            </div>
          </div>
        )}
        <ErrorNote error={state.error} />
        <div className="border-t border-ink/10 pt-4"><Btn type="submit" loading={state.loading} disabled={!canEdit(project) || !f.cs}>Generate</Btn></div>
      </form>
    </Panel>
  );
}
