'use client';

import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction } from '../../lib/hooks';
import { Btn, Dialog, ErrorNote, Field, Input, Select, useToast } from '../app/kit';
import { canEdit } from '../app/common';
import { useWorkspace } from '../app/workspace';

/** Keep a quick check: pick a project, name the molecule, and the same numbers are stored there. */
export function SaveToProject({ runId, onSaved }) {
  const toast = useToast();
  const { projects, project } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [pid, setPid] = useState('');
  const [label, setLabel] = useState('');
  const editable = (projects || []).filter(canEdit);
  const target = pid || (canEdit(project) ? project.id : editable[0]?.id) || '';
  const [save, state] = useAction(() => api(`/predict/runs/${runId}/save`, { method: 'POST', body: { project_id: target, label: label.trim() || null } }), {
    onSuccess: (o) => {
      setOpen(false);
      toast(`Saved to ${editable.find((p) => p.id === o.project_id)?.name || 'the project'}`);
      onSaved?.(o);
    },
  });
  if (!editable.length) return null;
  return (
    <>
      <Btn size="sm" onClick={() => setOpen(true)}>Save to project</Btn>
      <Dialog open={open} onClose={() => setOpen(false)} title="Save to a project" actions={<><Btn variant="ghost" onClick={() => setOpen(false)}>Cancel</Btn><Btn loading={state.loading} onClick={save}>Save</Btn></>}>
        <div className="space-y-4">
          <Field label="Project"><Select value={target} onChange={(e) => setPid(e.target.value)}>{editable.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
          <Field label="Name for this molecule (optional)"><Input value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)} /></Field>
          <ErrorNote error={state.error} />
        </div>
      </Dialog>
    </>
  );
}
