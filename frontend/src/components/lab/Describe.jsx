'use client';

import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, ErrorNote, Input, Textarea } from '../app/kit';

/** The run's name and the team's notes on it, saved together. */
export function Describe({ run, onSaved }) {
  const [f, setF] = useState({ name: run.name || '', notes: run.notes || '' });
  useEffect(() => setF({ name: run.name || '', notes: run.notes || '' }), [run.id, run.name, run.notes]);
  const [save, state] = useAction(() => api(`/quantum/runs/${run.id}`, { method: 'PATCH', body: f }), { onSuccess: onSaved });
  const same = f.name === (run.name || '') && f.notes === (run.notes || '');
  return (
    <form className="max-w-xl space-y-2" onSubmit={(e) => { e.preventDefault(); save(); }}>
      <Input value={f.name} maxLength={120} onChange={(e) => setF((s) => ({ ...s, name: e.target.value }))} placeholder="Name this run" aria-label="Run name" />
      <Textarea rows={2} value={f.notes} maxLength={4000} onChange={(e) => setF((s) => ({ ...s, notes: e.target.value }))} placeholder="Notes: why you ran it, what you learned" aria-label="Run notes" />
      <ErrorNote error={state.error} />
      <Btn type="submit" size="sm" variant="outline" loading={state.loading} disabled={same}>Save</Btn>
    </form>
  );
}
