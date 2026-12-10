'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { date } from '../../../lib/format';
import { Btn, Empty, ErrorNote, Field, Loading, Notice, Panel, Select, Table, useToast } from '../../app/kit';

export function Sharing({ project, editable }) {
  const toast = useToast();
  const links = useApi('/share', [project.id], { query: { project_id: project.id } });
  const [days, setDays] = useState('30');
  const [fresh, setFresh] = useState(null);
  const [create, state] = useAction(() => api('/share', { method: 'POST', body: { project_id: project.id, days: Number(days) || null } }), {
    onSuccess: (s) => { setFresh(s); links.reload(); },
  });
  const revoke = async (l) => {
    try {
      await api(`/share/${l.id}`, { method: 'DELETE' });
      toast('Link switched off');
      if (fresh?.id === l.id) setFresh(null);
      links.reload();
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  const url = fresh && typeof window !== 'undefined' ? `${window.location.origin}/s/${fresh.token}` : '';
  return (
    <Panel
      caption="Read-only"
      title="Sharing links"
      actions={editable && (
        <>
          <Field label="" className="w-36"><Select value={days} onChange={(e) => setDays(e.target.value)} aria-label="Expires after"><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option><option value="">Never expires</option></Select></Field>
          <Btn size="sm" loading={state.loading} onClick={create}>Create link</Btn>
        </>
      )}
    >
      <ErrorNote error={state.error || links.error} />
      {fresh && (
        <div className="mb-5">
          <Notice tone="info" title="Anyone with this link can view. It is shown only once.">
            <span className="block break-all font-mono text-[12px]">{url}</span>
            <span className="mt-3 block"><Btn size="sm" onClick={() => navigator.clipboard?.writeText(url).then(() => toast('Link copied'))}>Copy</Btn></span>
          </Notice>
        </div>
      )}
      {links.loading && !links.data ? <Loading rows={2} /> : !links.data?.length ? <Empty title="No sharing links" body="Create one to show this project to someone without an account." /> : (
        <Table rows={links.data} columns={[
          { key: 'created', label: 'Created', render: (l) => <>{date(l.created_at)}<span className="block text-[11.5px] text-taupe">{l.mine ? 'by you' : 'by a teammate'}</span></> },
          { key: 'expires', label: 'Expires', render: (l) => (l.expires_at ? date(l.expires_at) : 'Never') },
          { key: 'status', label: 'Status', render: (l) => <span className="capitalize">{l.status}</span> },
          { key: 'a', label: '', align: 'right', render: (l) => l.status === 'active' && editable && <Btn size="sm" variant="ghost" onClick={() => revoke(l)}>Switch off</Btn> },
        ]} />
      )}
    </Panel>
  );
}
