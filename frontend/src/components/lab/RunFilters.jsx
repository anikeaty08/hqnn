'use client';

import { label } from '../../lib/format';
import { Input, Select } from '../app/kit';

export const NO_FILTER = { q: '', property: '', status: '' };

export function matches(run, { q, property, status }) {
  const text = `${run.name || ''} ${run.notes || ''}`.toLowerCase();
  return (!property || run.property === property) && (!status || run.status === status) && text.includes(q.trim().toLowerCase());
}

const unique = (runs, key) => [...new Set(runs.map((r) => r[key]))].sort();

/** Narrow the history by words in the name or notes, by property and by status. */
export function RunFilters({ runs, value, onChange }) {
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value });
  return (
    <div className="mb-4 grid gap-2 sm:grid-cols-[minmax(0,1fr)_200px_160px]">
      <Input value={value.q} onChange={set('q')} placeholder="Search names and notes" aria-label="Search runs" />
      <Select value={value.property} onChange={set('property')} aria-label="Property">
        <option value="">All properties</option>
        {unique(runs, 'property').map((p) => <option key={p} value={p}>{label(p)}</option>)}
      </Select>
      <Select value={value.status} onChange={set('status')} aria-label="Status">
        <option value="">Any status</option>
        {unique(runs, 'status').map((s) => <option key={s} value={s}>{label(s)}</option>)}
      </Select>
    </div>
  );
}
