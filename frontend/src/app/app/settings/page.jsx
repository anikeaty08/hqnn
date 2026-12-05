'use client';

import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api, clearSession } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useAction, useApi } from '../../../lib/hooks';
import { ago, date } from '../../../lib/format';
import { describeAgent, initials } from '../../../lib/user';
import { Badge, Btn, Confirm, Empty, ErrorNote, Field, Input, Loading, Notice, PageHeader, Panel, Table, useToast } from '../../../components/app/kit';
import { Icon } from '../../../components/app/icons';
import { useWorkspace } from '../../../components/app/workspace';
import { MemoryPanel } from '../../../components/settings/MemoryPanel';
import { UsagePanel } from '../../../components/settings/UsagePanel';
import { NotificationsPanel } from '../../../components/settings/NotificationsPanel';

const signedInWith = (me) => (me?.auth === 'api_key' ? 'API key' : me?.has_password ? 'Email and password' : 'Development sign-in');

function Profile() {
  const toast = useToast();
  const { me, setMe } = useWorkspace();
  const [name, setName] = useState('');
  useEffect(() => setName(me?.name || ''), [me?.name]);
  const dirty = name.trim() && name.trim() !== (me?.name || '');
  const [save, state] = useAction(() => api('/me', { method: 'PATCH', body: { name: name.trim() } }), {
    onSuccess: (p) => { setMe((m) => ({ ...m, ...p })); toast('Name updated'); },
  });

  return (
    <Panel caption="Profile" title="You">
      <div className="flex items-center gap-5">
        <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-ink font-serif text-[1.5rem] text-paper">{me ? initials(me) : ''}</span>
        <div className="min-w-0">
          <p className="truncate font-serif text-[1.6rem] leading-tight">{me?.name || 'Add your name'}</p>
          <p className="truncate text-[14px] text-taupe">{me?.email || (me?.auth === 'api_key' ? 'Signed in with an API key' : '…')}</p>
        </div>
      </div>

      <form className="mt-7" onSubmit={(e) => { e.preventDefault(); if (dirty) save(); }}>
        <Field label="Display name" hint="Used in your greeting and on everything you share with collaborators.">
          <div className="flex gap-2">
            <Input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder="Ada Lovelace" aria-label="Display name" disabled={me?.auth === 'api_key'} />
            <Btn type="submit" disabled={!dirty} loading={state.loading}>Save</Btn>
          </div>
        </Field>
        <div className="mt-3"><ErrorNote error={state.error} /></div>
      </form>

      <dl className="mt-7 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-ink/[0.07] pt-6 text-[14px]">
        <div><dt className="caption text-[10px] text-taupe">Member since</dt><dd className="mt-1">{me?.created_at ? date(me.created_at, { time: false }) : '—'}</dd></div>
        <div><dt className="caption text-[10px] text-taupe">Signed in with</dt><dd className="mt-1">{me ? signedInWith(me) : '—'}</dd></div>
      </dl>
    </Panel>
  );
}

function Password() {
  const toast = useToast();
  const { me, setMe } = useWorkspace();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const has = me?.has_password;
  const [save, state] = useAction(() => api('/auth/password', { method: 'POST', body: { current, new: next } }), {
    onSuccess: (r) => {
      setCurrent(''); setNext('');
      setMe((m) => ({ ...m, has_password: true }));
      toast(r.revoked_other_sessions ? `Password saved. ${r.revoked_other_sessions} other device${r.revoked_other_sessions === 1 ? '' : 's'} signed out.` : 'Password saved');
    },
  });
  if (me?.auth === 'api_key') return null;

  return (
    <Panel caption="Security" title={has ? 'Change password' : 'Set a password'}>
      <p className="text-[14px] leading-relaxed text-taupe">
        {has ? 'Choosing a new password signs out every other device.' : 'This account has no password yet. Set one to sign in with your email from any device.'}
      </p>
      <form className="mt-6 space-y-4" onSubmit={(e) => { e.preventDefault(); save(); }}>
        {has && (
          <Field label="Current password">
            <Input type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
        )}
        <Field label="New password" hint="At least 8 characters.">
          <Input type="password" required minLength={8} maxLength={200} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Btn type="submit" loading={state.loading} disabled={next.length < 8 || (has && !current)} icon={<Icon name="lock" className="h-4 w-4" />}>
          {has ? 'Update password' : 'Set password'}
        </Btn>
        <ErrorNote error={state.error} />
      </form>
    </Panel>
  );
}

function Sessions() {
  const toast = useToast();
  const router = useRouter();
  const { me } = useWorkspace();
  const sessions = useApi(me?.auth === 'api_key' ? null : '/auth/sessions');
  const others = sessions.data?.filter((s) => !s.current) || [];

  const signOut = async (s) => {
    try {
      await api(`/auth/sessions/${s.id}`, { method: 'DELETE' });
      if (s.current) {
        realtime?.disconnect();
        clearSession();
        router.replace('/login');
        return;
      }
      toast(`Signed out ${describeAgent(s.user_agent)}`);
      sessions.reload();
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };
  const [signOutOthers, oState] = useAction(() => api('/auth/sessions/revoke-others', { method: 'POST' }), {
    onSuccess: (r) => { toast(`${r.revoked} device${r.revoked === 1 ? '' : 's'} signed out`); sessions.reload(); },
  });
  if (me?.auth === 'api_key') return null;

  return (
    <Panel
      caption="Sessions"
      title="Where you're signed in"
      actions={others.length > 0 && <Btn size="sm" variant="ghost" loading={oState.loading} onClick={signOutOthers}>Sign out all other devices</Btn>}
    >
      <ErrorNote error={sessions.error || oState.error} onRetry={sessions.reload} />
      {sessions.loading && !sessions.data ? <Loading rows={2} /> : sessions.data?.length === 0 ? (
        <Empty title="No password sessions" body="You signed in with the development sign-in. Set a password to manage devices here." />
      ) : (
        <ul className="divide-y divide-ink/[0.07]">
          {sessions.data?.map((s) => {
            const mobile = /iPhone|Android|iPad/.test(s.user_agent || '');
            return (
              <li key={s.id} className="flex items-center gap-4 py-4 first:pt-0 last:pb-0">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-ink/10 text-ink/70"><Icon name={mobile ? 'phone' : 'monitor'} /></span>
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-[15px] font-medium">{describeAgent(s.user_agent)}{s.current && <Badge tone="outline">This device</Badge>}</p>
                  <p className="truncate text-[12.5px] text-taupe">
                    {s.current ? 'Active now' : `Active ${ago(s.last_seen_at)}`} · signed in {ago(s.created_at)}{s.ip ? ` · ${s.ip}` : ''}
                  </p>
                </div>
                <Btn size="sm" variant="ghost" onClick={() => signOut(s)}>Sign out</Btn>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

function ApiKeys() {
  const toast = useToast();
  const keys = useApi('/api-keys');
  const [name, setName] = useState('');
  const [fresh, setFresh] = useState(null);
  const [create, cState] = useAction(() => api('/api-keys', { method: 'POST', body: { name: name.trim() } }), { onSuccess: (k) => { setFresh(k); setName(''); keys.reload(); } });
  const revoke = async (k) => {
    try {
      await api(`/api-keys/${k.id}`, { method: 'DELETE' });
      toast('Key revoked');
      keys.reload();
    } catch (err) { toast(err.message, { tone: 'error' }); }
  };

  return (
    <Panel caption="Access" title="API keys">
      <p className="mb-5 text-[14px] text-taupe">Send a key as <code className="font-mono text-ink">X-API-Key</code> to call the REST API. A key is shown once; only its hash is stored.</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); create(); }}>
        <Input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} placeholder="Notebook key" aria-label="Key name" />
        <Btn type="submit" loading={cState.loading} disabled={!name.trim()} icon={<Icon name="key" className="h-4 w-4" />}>Create key</Btn>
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
        {keys.loading && !keys.data ? <Loading rows={2} /> : keys.data?.length === 0 ? <Empty title="No API keys yet" body="Create one for notebooks, scripts or CI." /> : (
          <Table rows={keys.data} columns={[
            { key: 'name', label: 'Name', render: (k) => <span className="font-medium">{k.name}</span> },
            { key: 'prefix', label: 'Prefix', render: (k) => <span className="font-mono text-[12px]">{k.prefix}…</span> },
            { key: 'created', label: 'Created', render: (k) => <span className="text-taupe">{ago(k.created_at)}</span> },
            { key: 'used', label: 'Last used', render: (k) => <span className="text-taupe">{k.last_used_at ? ago(k.last_used_at) : 'never'}</span> },
            { key: 'a', label: '', align: 'right', render: (k) => (k.revoked ? <Badge>revoked</Badge> : <Btn size="sm" variant="ghost" onClick={() => revoke(k)}>Revoke</Btn>) },
          ]} />
        )}
      </div>
    </Panel>
  );
}

function DangerZone() {
  const router = useRouter();
  const [confirm, setConfirm] = useState(false);
  const [typed, setTyped] = useState('');
  const [del, dState] = useAction(() => api('/me', { method: 'DELETE' }), {
    onSuccess: () => { realtime?.disconnect(); clearSession(); router.replace('/'); },
  });
  return (
    <Panel caption="Danger zone" title="Delete my account" className="border-umber/20">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
        <p className="max-w-2xl text-[14px] leading-relaxed text-taupe">Everything you own is purged at once: projects, molecules you added, runs, chats and API keys. The deletion itself is logged. This cannot be undone.</p>
        <Btn variant="danger" className="shrink-0" onClick={() => setConfirm(true)}>Delete account</Btn>
      </div>
      <Confirm open={confirm} danger title="Delete your account?" confirmLabel="Delete everything" loading={dState.loading} onConfirm={() => typed === 'DELETE' && del()} onClose={() => setConfirm(false)}
        body={<span>Type <strong>DELETE</strong> to confirm.<Input className="mt-3" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type DELETE to confirm" /></span>} />
      <div className="mt-3"><ErrorNote error={dState.error} /></div>
    </Panel>
  );
}

export default function SettingsPage() {
  const { me } = useWorkspace();
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Account" title={me?.name ? me.name : 'Your account'} description="Your profile, password, AI usage, memory, signed-in devices and API keys." />
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <div className="space-y-6"><Profile /><Password /><MemoryPanel /></div>
        <div className="space-y-6"><UsagePanel /><NotificationsPanel /><Sessions /><ApiKeys /></div>
      </div>
      <DangerZone />
    </div>
  );
}
