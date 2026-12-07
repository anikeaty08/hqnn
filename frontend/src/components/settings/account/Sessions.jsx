'use client';

import { useRouter } from 'next/navigation';
import { api, clearSession } from '../../../lib/api';
import { realtime } from '../../../lib/realtime';
import { useAction, useApi } from '../../../lib/hooks';
import { ago } from '../../../lib/format';
import { describeAgent } from '../../../lib/user';
import { Badge, Btn, Empty, ErrorNote, Loading, Panel, useToast } from '../../app/kit';
import { Icon } from '../../app/icons';
import { useWorkspace } from '../../app/workspace';

export function Sessions() {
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
