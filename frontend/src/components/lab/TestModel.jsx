'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { label, num } from '../../lib/format';
import { Btn, Field, Input, Panel, useToast } from '../app/kit';

/** Try a finished run on a new molecule: the quantum model and its classical twin answer side by side. */
export function TestModel({ run }) {
  const toast = useToast();
  const [smiles, setSmiles] = useState('CC(=O)Oc1ccccc1C(=O)O');
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const prop = run.metrics?.property || run.config?.property_key;
  const go = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      setOut(await api(`/quantum/runs/${run.id}/test`, { method: 'POST', body: { smiles: smiles.trim() } }));
    } catch (err) {
      setOut(null);
      toast(err.message, { tone: 'error', title: 'Could not test the model' });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel caption="Try it" title="Test this model on a molecule">
      <form onSubmit={go} className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={`Molecule (SMILES) · predicts ${label(prop)}`} className="flex-1"><Input mono required value={smiles} onChange={(e) => setSmiles(e.target.value)} /></Field>
        <Btn type="submit" loading={busy}>Test</Btn>
      </form>
      {out && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          {['quantum', 'classical'].map((k) => {
            const m = out.models[k];
            if (!m) return null;
            return (
              <div key={k} className="rounded-xl border border-ink/10 p-4">
                <p className="caption text-[10px] text-taupe">{k === 'quantum' ? 'Quantum model' : 'Classical twin'}</p>
                <p className="mt-1 font-serif text-[2rem] leading-none">{m.value == null ? '—' : num(m.value)}</p>
                <p className="mt-2 text-[13px] text-taupe">
                  {m.value == null ? `This model saw too few labelled examples of ${label(prop)} to report it.` : `Confidence ${m.confidence_label || num(m.confidence)}${m.in_domain ? '' : ' · far from its training data, treat with caution'}`}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </Panel>
  );
}
