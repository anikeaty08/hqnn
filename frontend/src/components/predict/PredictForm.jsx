'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, ErrorNote, Field, Input, Panel, Segmented, Select, Textarea, Toggle } from '../app/kit';
import MoleculeView from '../app/MoleculeView';
import { ModelPicker } from './ModelPicker';

export function PredictForm({ form, set, onSubmit, running, error, presets, models, project, defaultModelName }) {
  const [query, setQuery] = useState('');
  const [search, searchState] = useAction(() => api('/molecules/search', { query: { name: query.trim() } }), {
    onSuccess: (c) => set({ smiles: c.smiles, name: query.trim() }),
  });
  const smiles = form.smiles.trim();

  return (
    <Panel bodyClass="p-0">
      <form className="grid lg:grid-cols-[1.2fr_1fr]" onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
        <div className="space-y-5 border-b border-ink/10 p-6 lg:border-b-0 lg:border-r">
          <Field label="Search by name" hint="Looks the compound up on PubChem.">
            <div className="flex gap-2">
              <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="imatinib" onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (query.trim()) search(); } }} />
              <Btn variant="outline" loading={searchState.loading} disabled={!query.trim()} onClick={search}>Search</Btn>
            </div>
          </Field>
          <ErrorNote error={searchState.error} />
          <Field label="SMILES">
            <Textarea mono required value={form.smiles} onChange={(e) => set({ smiles: e.target.value, name: '' })} placeholder="CC(=O)Oc1ccccc1C(=O)O" className="min-h-[80px]" />
          </Field>
          <ModelPicker models={models} modelId={form.modelId} onModel={(modelId) => set({ modelId, compareId: '' })} compareId={form.compareId} onCompare={(compareId) => set({ compareId })} fallbackName={defaultModelName} />
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Circuit" hint="Both shows the quantum model beside its classical twin.">
              <Segmented value={form.variant} onChange={(variant) => set({ variant })} options={[{ value: 'quantum', label: 'Quantum' }, { value: 'classical', label: 'Classical' }, { value: 'both', label: 'Both' }]} />
            </Field>
            <Field label="Your rules">
              <Select value={form.setId} onChange={(e) => set({ setId: e.target.value })}>
                <option value="">None</option>
                {presets?.map((c) => <option key={c.id} value={c.id}>{c.name}{c.global ? '' : ' · project'}</option>)}
              </Select>
            </Field>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-5">
            {project && project.role !== 'viewer'
              ? <Toggle checked={form.save} onChange={(save) => set({ save })} label={<span className="text-ink/70">Save to <strong className="font-medium text-ink">{project.name}</strong></span>} />
              : <span className="text-[13px] text-taupe">Quick check: you can save it afterwards.</span>}
            <Btn type="submit" loading={running} disabled={!smiles}>Run prediction</Btn>
          </div>
          <ErrorNote error={error} />
        </div>
        <div className="flex min-h-[260px] items-center justify-center bg-paper/50 p-6">
          {smiles ? <MoleculeView smiles={smiles} width={420} height={280} /> : <p className="text-[14px] text-taupe">The structure appears here as you type.</p>}
        </div>
      </form>
    </Panel>
  );
}
