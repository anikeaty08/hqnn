'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, ErrorNote, Field, Input, Panel, useToast } from '../../app/kit';
import { Icon } from '../../app/icons';
import { useWorkspace } from '../../app/workspace';

export function Password() {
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
