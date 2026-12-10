'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { Btn, ErrorNote, Field, Json, Panel, Select } from '../../app/kit';

export function Reapply({ project }) {
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const [set, setSet] = useState('');
  const [out, setOut] = useState(null);
  const [reapply, state] = useAction(() => api(`/projects/${project.id}/screening/reapply`, { method: 'POST', query: { constraint_set_id: set } }), { onSuccess: setOut });
  return (
    <Panel caption="Batch screening" title="Re-apply rules">
      <p className="text-[14px] text-taupe">Apply a different rule set to molecules already screened here, without running predictions again.</p>
      <div className="mt-4 flex max-w-xl flex-wrap items-end gap-3">
        <Field label="Rule set" className="min-w-[220px] flex-1">
          <Select value={set} onChange={(e) => setSet(e.target.value)}>
            <option value="">Choose…</option>
            {presets.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Btn loading={state.loading} disabled={!set} onClick={reapply}>Re-apply</Btn>
      </div>
      <div className="mt-4"><ErrorNote error={state.error} /></div>
      {out && (out.length ? <Json value={out} className="mt-4" /> : <p className="mt-4 text-[14px] text-taupe">No screened molecules in this project yet.</p>)}
    </Panel>
  );
}
