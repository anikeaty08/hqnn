'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { label } from '../../lib/format';
import { Btn, ErrorNote, Field, Input, Panel, Select, useToast } from '../app/kit';
import { PROPERTIES, SWEEP } from './constants';

export function SweepForm({ projectId, editable, onStarted }) {
  const toast = useToast();
  const [f, setF] = useState({ name: '', property_key: 'herg', varying_param: 'qubits', values: SWEEP.qubits.slice(0, 3).join(','), seeds: 3, epochs: 20 });
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const values = f.values.split(',').map((v) => v.trim()).filter(Boolean).map((v) => (Number.isNaN(Number(v)) ? v : Number(v)));
  const [create, state] = useAction(
    () => api('/quantum/sweeps', { method: 'POST', body: { project_id: projectId, name: f.name.trim() || null, property_key: f.property_key, varying_param: f.varying_param, values, seeds: Number(f.seeds), epochs: Number(f.epochs) } }),
    { onSuccess: (o) => { toast('Sweep started'); onStarted(o.sweep_id); } },
  );
  return (
    <Panel caption="Fair comparison" title="New sweep" className="h-fit">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create(); }}>
        <Field label="Name (optional)"><Input maxLength={120} value={f.name} onChange={set('name')} /></Field>
        <Field label="Property"><Select value={f.property_key} onChange={set('property_key')}>{PROPERTIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        <Field label="Vary"><Select value={f.varying_param} onChange={(e) => setF((s) => ({ ...s, varying_param: e.target.value, values: SWEEP[e.target.value].slice(0, 3).join(',') }))}>{Object.keys(SWEEP).map((k) => <option key={k} value={k}>{label(k)}</option>)}</Select></Field>
        <Field label="Values" hint={`Comma separated. Suggested: ${SWEEP[f.varying_param].join(', ')}`}><Input value={f.values} onChange={set('values')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Seeds per value" hint="3 or more to trust it."><Input type="number" min="1" max="10" value={f.seeds} onChange={set('seeds')} /></Field>
          <Field label="Epochs"><Input type="number" min="1" max="300" value={f.epochs} onChange={set('epochs')} /></Field>
        </div>
        <ErrorNote error={state.error} />
        <Btn type="submit" loading={state.loading} disabled={!editable || !values.length} className="w-full">Start sweep</Btn>
        <p className="text-[12px] text-taupe">Queues {values.length * Number(f.seeds || 0)} training runs, each with its classical twin. They run one at a time.</p>
      </form>
    </Panel>
  );
}
