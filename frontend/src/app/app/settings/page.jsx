'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, clearSession } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useAction, useApi } from '../../../lib/hooks';
import { ago } from '../../../lib/format';
import { Badge, Btn, Confirm, Empty, ErrorNote, Field, Input, KV, Loading, Notice, PageHeader, Panel, Table, useToast } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';

export default function SettingsPage() {
  const toast = useToast();
  const router = useRouter();
  const { me } = useWorkspace();
  const keys = useApi('/api-keys');
  const [name, setName] = useState('');
  const [fresh, setFresh] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [typed, setTyped] = useState('');

  const [create, cState] = useAction(() => api('/api-keys', { method: 'POST', body: { name: name.trim() } }), { onSuccess: (k) => { setFresh(k); setName(''); keys.reload(); } });
  const revoke = async (k) => {
    try {
      await api(`/api-keys/${k.id}`, { method: 'DELETE' });
      toast('Key revoked');
      keys.reload();
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  const [del, dState] = useAction(() => api('/me', { method: 'DELETE' }), {
    onSuccess: () => { realtime?.disconnect(); clearSession(); router.replace('/'); },
  });

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Account" title="Settings" description="Your identity, API keys for scripted access, and account deletion." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Panel caption="Identity" title="You">
          <KV items={[['Email', me?.email || '—'], ['Signed in with', me?.auth === 'api_key' ? 'API key' : 'Session token'], ['User id', me?.id ? me.id.slice(0, 8) : '—']]} />
        </Panel>

        <Panel caption="Access" title="API keys" className="xl:row-span-2">
          <p className="mb-5 text-[14px] text-taupe">Send a key as <code className="font-mono text-ink">X-API-Key</code> to call the REST API. A key is shown once; only its hash is stored.</p>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); create(); }}>
            <Input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} placeholder="Notebook key" aria-label="Key name" />
            <Btn type="submit" loading={cState.loading} disabled={!name.trim()}>Create key</Btn>
          </form>
          <div className="mt-3"><ErrorNote error={cState.error} /></div>
          {fresh && (
            <div className="mt-5">
              <Notice tone="warn" title="Copy it now. You will not see it again.">
                <span className="block break-all font-mono text-[12.5px] text-ink">{fresh.key}</span>
                <span className="mt-3 flex gap-2"><Btn size="sm" onClick={() => navigator.clipboard?.writeText(fresh.key).then(() => toast('Key copied'))}>Copy</Btn><Btn size="sm" variant="ghost" onClick={() => setFresh(null)}>I have saved it</Btn></span>
              </Notice>
            </div>
          )}
          <div className="mt-6">
            <ErrorNote error={keys.error} onRetry={keys.reload} />
            {keys.loading && !keys.data ? <Loading rows={2} /> : keys.data?.length === 0 ? <Empty title="No API keys" /> : (
              <Table rows={keys.data} columns={[
                { key: 'name', label: 'Name', render: (k) => <span className="font-medium">{k.name}</span> },
                { key: 'prefix', label: 'Prefix', render: (k) => <span className="font-mono text-[12px]">{k.prefix}…</span> },
                { key: 'used', label: 'Last used', render: (k) => <span className="text-taupe">{k.last_used_at ? ago(k.last_used_at) : 'never'}</span> },
                { key: 'a', label: '', align: 'right', render: (k) => (k.revoked ? <Badge>revoked</Badge> : <Btn size="sm" variant="ghost" onClick={() => revoke(k)}>Revoke</Btn>) },
              ]} />
            )}
          </div>
        </Panel>

        <Panel caption="Danger zone" title="Delete my account">
          <p className="text-[14px] leading-relaxed text-taupe">Everything you own is purged at once: projects, molecules you added, runs, chats and API keys. The deletion itself is logged. This cannot be undone.</p>
          <Btn variant="danger" className="mt-5" onClick={() => setConfirm(true)}>Delete account</Btn>
          <Confirm open={confirm} danger title="Delete your account?" confirmLabel="Delete everything" loading={dState.loading} onConfirm={() => typed === 'DELETE' && del()} onClose={() => setConfirm(false)}
            body={<span>Type <strong>DELETE</strong> to confirm.<Input className="mt-3" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type DELETE to confirm" /></span>} />
          <div className="mt-3"><ErrorNote error={dState.error} /></div>
        </Panel>
      </div>
    </div>
  );
}
