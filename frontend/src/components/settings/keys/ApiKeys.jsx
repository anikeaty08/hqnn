'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useApi } from '../../../lib/hooks';
import { ago, date } from '../../../lib/format';
import { Btn, Confirm, Empty, ErrorNote, Loading, Panel, Table, useToast } from '../../app/kit';
import { Icon } from '../../app/icons';
import { CreateKey } from './CreateKey';
import { NewKey } from './NewKey';
import { SCOPES, STATUS_LABEL, STATUS_TONE } from './options';

export function ApiKeys() {
  const toast = useToast();
  const keys = useApi('/api-keys');
  const [creating, setCreating] = useState(false);
  const [fresh, setFresh] = useState(null);
  const [ask, setAsk] = useState(null); // { key, action: 'rotate' | 'revoke' }
  const [busy, setBusy] = useState(false);

  const created = (k) => { setCreating(false); setFresh(k); keys.reload(); };
  const confirm = async () => {
    setBusy(true);
    try {
      if (ask.action === 'rotate') created(await api(`/api-keys/${ask.key.id}/rotate`, { method: 'POST' }));
      else { await api(`/api-keys/${ask.key.id}`, { method: 'DELETE' }); toast('Key revoked'); keys.reload(); }
      setAsk(null);
    } catch (err) {
      toast(err.message, { tone: 'error' });
    } finally {
      setBusy(false);
    }
  };
  const soon = keys.data?.filter((k) => k.status === 'expiring') || [];

  return (
    <Panel caption="Access" title="API keys" actions={<Btn size="sm" onClick={() => setCreating(true)} icon={<Icon name="key" className="h-4 w-4" />}>Create key</Btn>}>
      <p className="mb-5 text-[14px] text-taupe">Send a key as <code className="font-mono text-ink">X-API-Key</code> to call the REST API. A key is shown once; only its fingerprint is stored.</p>
      {fresh && <div className="mb-5"><NewKey created={fresh} onClose={() => setFresh(null)} /></div>}
      {soon.length > 0 && <p className="mb-4 text-[13.5px] text-amber-900">{soon.map((k) => k.name).join(', ')} {soon.length === 1 ? 'expires' : 'expire'} soon. Rotate to get a replacement; the old key keeps working for 24 hours.</p>}
      <ErrorNote error={keys.error} onRetry={keys.reload} />
      {keys.loading && !keys.data ? <Loading rows={2} /> : keys.data?.length === 0 ? <Empty title="No API keys yet" body="Create one for notebooks, scripts or CI." /> : (
        <Table rows={keys.data} columns={[
          { key: 'name', label: 'Name', render: (k) => <><span className="font-medium">{k.name}</span><span className="block font-mono text-[11px] text-taupe">{k.prefix}…</span></> },
          { key: 'scope', label: 'Permission', render: (k) => <>{SCOPES[k.scope]?.label || k.scope}<span className="block text-[11.5px] text-taupe">{k.project_name || 'All projects'}</span></> },
          { key: 'status', label: 'Status', render: (k) => <><span className={`rounded-full border px-2 py-0.5 text-[11.5px] ${STATUS_TONE[k.status]}`}>{STATUS_LABEL[k.status]}</span><span className="mt-1 block text-[11.5px] text-taupe">{k.expires_at ? date(k.expires_at, { time: false }) : 'No expiry'}</span></> },
          { key: 'used', label: 'Usage', render: (k) => <>{k.use_count} requests<span className="block text-[11.5px] text-taupe">{k.last_used_at ? `Last ${ago(k.last_used_at)}` : 'Never used'}</span></> },
          { key: 'a', label: '', align: 'right', render: (k) => (k.status === 'active' || k.status === 'expiring') && (
            <span className="inline-flex flex-wrap justify-end gap-1">
              <Btn size="sm" variant="ghost" onClick={() => setAsk({ key: k, action: 'rotate' })}>Rotate</Btn>
              <Btn size="sm" variant="ghost" onClick={() => setAsk({ key: k, action: 'revoke' })}>Revoke</Btn>
            </span>
          ) },
        ]} />
      )}
      <CreateKey open={creating} onClose={() => setCreating(false)} onCreated={created} />
      <Confirm
        open={!!ask}
        danger={ask?.action === 'revoke'}
        title={ask?.action === 'rotate' ? 'Rotate this key?' : 'Revoke this key?'}
        body={ask?.action === 'rotate' ? `A new key replaces “${ask?.key.name}”. The old one keeps working for 24 hours so you can switch over.` : `“${ask?.key.name}” stops working at once.`}
        confirmLabel={ask?.action === 'rotate' ? 'Rotate' : 'Revoke'}
        loading={busy}
        onConfirm={confirm}
        onClose={() => setAsk(null)}
      />
    </Panel>
  );
}
