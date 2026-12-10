'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, Dialog, ErrorNote, Field, Input, Textarea, useToast } from '../../app/kit';
import MoleculeView from '../../app/MoleculeView';

const EMPTY = { smiles: '', label: '', notes: '' };

export function AddMolecule({ open, projectId, onClose, onAdded }) {
  const toast = useToast();
  const [form, setForm] = useState(EMPTY);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const [save, state] = useAction(
    () => api(`/projects/${projectId}/molecules`, { method: 'POST', body: { smiles: form.smiles.trim(), label: form.label || null, notes: form.notes || null } }),
    { onSuccess: () => { toast('Molecule added'); setForm(EMPTY); onAdded(); } },
  );
  return (
    <Dialog open={open} onClose={onClose} title="Add a molecule" actions={<><Btn variant="ghost" onClick={onClose}>Cancel</Btn><Btn loading={state.loading} disabled={!form.smiles.trim()} onClick={save}>Add</Btn></>}>
      <div className="space-y-4">
        <Field label="SMILES"><Input mono required value={form.smiles} onChange={set('smiles')} placeholder="CC(=O)Oc1ccccc1C(=O)O" /></Field>
        {form.smiles.trim() && <div className="rounded-xl border border-ink/10 bg-paper p-2"><MoleculeView smiles={form.smiles.trim()} width={420} height={160} /></div>}
        <Field label="Name (optional)" hint="Only your project sees it."><Input value={form.label} onChange={set('label')} /></Field>
        <Field label="Notes"><Textarea value={form.notes} onChange={set('notes')} className="min-h-[60px]" /></Field>
        <ErrorNote error={state.error} />
      </div>
    </Dialog>
  );
}
