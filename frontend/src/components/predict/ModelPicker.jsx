'use client';

import Link from 'next/link';
import { Field, Select } from '../app/kit';

/** Which trained model scores the molecule, and optionally a second one to compare it with. */
export function ModelPicker({ models, modelId, onModel, compareId, onCompare, fallbackName }) {
  const ready = (models || []).filter((m) => m.ready);
  const name = (m) => `${m.name}${m.beta ? ' (beta)' : ''}`;
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      <Field label="Trained model" hint={<Link href="/app/models" className="underline underline-offset-4">How good is each model?</Link>}>
        <Select value={modelId} onChange={(e) => onModel(e.target.value)}>
          <option value="">{fallbackName ? `Project default (${fallbackName})` : 'Default'}</option>
          {ready.map((m) => <option key={m.id} value={m.id}>{name(m)}</option>)}
        </Select>
      </Field>
      <Field label="Compare with" hint={ready.length < 2 ? 'Only one model is available today.' : 'Shows both answers side by side.'}>
        <Select value={compareId} onChange={(e) => onCompare(e.target.value)} disabled={ready.length < 2}>
          <option value="">Nothing</option>
          {ready.filter((m) => m.id !== (modelId || 'standard')).map((m) => <option key={m.id} value={m.id}>{name(m)}</option>)}
        </Select>
      </Field>
    </div>
  );
}
