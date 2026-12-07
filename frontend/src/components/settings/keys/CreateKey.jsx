'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, Dialog, ErrorNote, Field, Input, Select } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';
import { EXPIRY, SCOPES } from './options';

const START = { name: '', expiry: '90', days: 180, scope: 'run', project_id: '' };

export function CreateKey({ open, onClose, onCreated }) {
  const { projects } = useWorkspace();
  const [f, setF] = useState(START);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const days = f.expiry === 'never' ? null : Number(f.expiry === 'custom' ? f.days : f.expiry);
  const [create, state] = useAction(
    () => api('/api-keys', { method: 'POST', body: { name: f.name.trim(), expires_in_days: days, scope: f.scope, project_id: f.project_id || null } }),
    { onSuccess: (k) => { setF(START); onCreated(k); } },
  );
  const valid = f.name.trim() && (days === null || (days >= 1 && days <= 730));
  return (
    <Dialog open={open} onClose={onClose} title="Create an API key" actions={<><Btn variant="ghost" onClick={onClose}>Cancel</Btn><Btn loading={state.loading} disabled={!valid} onClick={create}>Create</Btn></>}>
      <div className="space-y-4">
        <Field label="Name"><Input autoFocus maxLength={100} value={f.name} onChange={set('name')} placeholder="Notebook key" /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Expires after"><Select value={f.expiry} onChange={set('expiry')}>{EXPIRY.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</Select></Field>
          {f.expiry === 'custom' && <Field label="Days (1 to 730)"><Input type="number" min="1" max="730" value={f.days} onChange={set('days')} /></Field>}
          <Field label="Permission"><Select value={f.scope} onChange={set('scope')}>{Object.entries(SCOPES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</Select></Field>
          <Field label="Limit to a project"><Select value={f.project_id} onChange={set('project_id')}><option value="">All my projects</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
        </div>
        <p className="text-[13px] text-taupe">{SCOPES[f.scope].hint}</p>
        {f.expiry === 'never' && <p className="text-[13px] text-amber-900">A key that never expires keeps working until you revoke it.</p>}
        <ErrorNote error={state.error} />
      </div>
    </Dialog>
  );
}
