'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, ErrorNote, Input } from '../app/kit';

/** Add a molecule without leaving the page: a drug name (looked up on PubChem) or a SMILES string. */
export function AddMolecule({ project, onAdded }) {
  const [text, setText] = useState('');
  const [add, state] = useAction(async () => {
    const t = text.trim();
    const save = (smiles, name) => api(`/projects/${project.id}/molecules`, { method: 'POST', body: { smiles, label: name } });
    const byName = async () => save((await api('/molecules/search', { query: { name: t } })).smiles, t);
    const bySmiles = () => save(t, null);
    const looksLikeName = /^[A-Za-z][A-Za-z -]{2,}$/.test(t);
    try {
      return await (looksLikeName ? byName() : bySmiles());
    } catch (first) {
      try { return await (looksLikeName ? bySmiles() : byName()); } catch { throw first; }
    }
  }, { onSuccess: (m) => { setText(''); onAdded(m.molecule_id); } });
  return (
    <form className="mb-5" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add(); }}>
      <div className="flex gap-2">
        <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Add a molecule: aspirin, or a SMILES string" aria-label="Add a molecule" />
        <Btn type="submit" variant="outline" loading={state.loading} disabled={!text.trim()}>Add</Btn>
      </div>
      <ErrorNote error={state.error} />
    </form>
  );
}
