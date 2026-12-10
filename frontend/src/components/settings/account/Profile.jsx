'use client';

import { useEffect, useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { date } from '../../../lib/format';
import { initials } from '../../../lib/user';
import { Btn, ErrorNote, Field, Input, Panel, useToast } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';

const signedInWith = (me) => (me?.auth === 'api_key' ? 'API key' : me?.has_password ? 'Email and password' : 'Development sign-in');

export function Profile() {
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
