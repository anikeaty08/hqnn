'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useApi } from '../../lib/hooks';
import { ago } from '../../lib/format';
import { Btn, ErrorNote, Panel } from '../app/kit';
import { useWorkspace } from '../app/workspace';

/** Projects you were invited to, with Accept and Decline, so an invitation is never only a link in an email. */
export function Invitations() {
  const router = useRouter();
  const { me, reloadProjects, setProjectId } = useWorkspace();
  const inv = useApi('/projects/invitations');
  const [busy, setBusy] = useState(null);
  const [fail, setFail] = useState(null);
  if (!inv.data?.length) return null;
  const act = async (i, accept) => {
    setBusy(i.project_id); setFail(null);
    try {
      if (accept) await api(`/projects/${i.project_id}/accept`, { method: 'POST' });
      else await api(`/projects/${i.project_id}/members/${me.id}`, { method: 'DELETE' });
      await reloadProjects();
      inv.reload();
      if (accept) { setProjectId(i.project_id); router.push(`/app/projects/${i.project_id}`); }
    } catch (err) { setFail(err); } finally { setBusy(null); }
  };
  return (
    <Panel caption="Invitations" title={inv.data.length === 1 ? 'You were invited to a project' : `You were invited to ${inv.data.length} projects`}>
      <ErrorNote error={fail} />
      <ul className="divide-y divide-ink/[0.07]">
        {inv.data.map((i) => (
          <li key={i.project_id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{i.project_name}</p>
              <p className="truncate text-[13px] text-taupe">{i.invited_by ? `${i.invited_by} invited you` : 'You were invited'} as {i.role} · {ago(i.invited_at)}</p>
            </div>
            <Btn size="sm" loading={busy === i.project_id} onClick={() => act(i, true)}>Accept</Btn>
            <Btn size="sm" variant="ghost" disabled={busy === i.project_id} onClick={() => act(i, false)}>Decline</Btn>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
