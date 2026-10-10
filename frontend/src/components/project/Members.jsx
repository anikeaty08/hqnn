'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../lib/api';
import { useAction, useApi } from '../../lib/hooks';
import { Badge, Btn, ErrorNote, Field, Input, Loading, Panel, Select, Table, useToast } from '../app/kit';
import { useWorkspace } from '../app/workspace';

export function Members({ projectId, role }) {
  const toast = useToast();
  const { me } = useWorkspace();
  const router = useRouter();
  const { reloadProjects } = useWorkspace();
  const list = useApi(`/projects/${projectId}/members`, [projectId]);
  const [email, setEmail] = useState('');
  const [newRole, setNewRole] = useState('editor');
  const owner = role === 'owner';
  const inviteLink = typeof window !== 'undefined' ? `${window.location.origin}/app/invite/${projectId}` : '';
  const [invite, state] = useAction(() => api(`/projects/${projectId}/members`, { method: 'POST', body: { email, role: newRole } }), {
    onSuccess: () => { toast(`Invited ${email}`); setEmail(''); list.reload(); },
  });
  const setMemberRole = async (m, r) => {
    try {
      await api(`/projects/${projectId}/members/${m.user_id}`, { method: 'PUT', body: { role: r } });
      toast('Role updated');
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  const remove = async (m) => {
    try {
      await api(`/projects/${projectId}/members/${m.user_id}`, { method: 'DELETE' });
      if (m.user_id === me?.id) {
        await reloadProjects();
        router.replace('/app/projects');
        return;
      }
      toast('Member removed');
      list.reload();
    } catch (err) {
      toast(err.message, { tone: 'error' });
    }
  };
  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
      <Panel caption="Team" title="Members">
        <ErrorNote error={list.error} onRetry={list.reload} />
        {!list.data ? <Loading /> : (
          <Table
            rows={list.data}
            rowKey={(m) => m.user_id}
            columns={[
              { key: 'email', label: 'Member', render: (m) => <span className="font-medium">{m.email}{m.user_id === me?.id && <span className="ml-2 text-[12px] text-taupe">(you)</span>}</span> },
              {
                key: 'role', label: 'Role', render: (m) => (owner && m.role !== 'owner' ? (
                  <Select value={m.role} onChange={(e) => setMemberRole(m, e.target.value)} className="py-1.5 text-[13px]">
                    <option value="editor">editor</option>
                    <option value="viewer">viewer</option>
                  </Select>
                ) : <Badge tone={m.role === 'owner' ? 'ink' : 'muted'}>{m.role}</Badge>),
              },
              { key: 'accepted', label: 'Status', render: (m) => <span className="text-[13px] text-taupe">{m.accepted ? 'Active' : 'Invited'}</span> },
              {
                key: 'actions', label: '', align: 'right', render: (m) => (m.role !== 'owner' && (owner || m.user_id === me?.id) ? (
                  <Btn size="sm" variant="ghost" onClick={() => remove(m)}>{m.user_id === me?.id ? 'Leave' : 'Remove'}</Btn>
                ) : null),
              },
            ]}
          />
        )}
      </Panel>
      {owner && (
        <Panel caption="Invite" title="Add a collaborator" className="h-fit">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); invite(); }}>
            <Field label="Email" hint="They must have signed in once before they can be invited."><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="colleague@company.com" /></Field>
            <Field label="Role">
              <Select value={newRole} onChange={(e) => setNewRole(e.target.value)}>
                <option value="editor">Editor: can run and change things</option>
                <option value="viewer">Viewer: read-only</option>
              </Select>
            </Field>
            <ErrorNote error={state.error} />
            <Btn type="submit" loading={state.loading} disabled={!email} className="w-full">Send invitation</Btn>
          </form>
          <div className="mt-6 border-t border-ink/10 pt-5">
            <p className="caption text-[10px] text-taupe">Invitation link</p>
            <p className="mt-2 break-all font-mono text-[11.5px] text-ink/70">{inviteLink}</p>
            <Btn size="sm" variant="outline" className="mt-3" onClick={() => navigator.clipboard?.writeText(inviteLink).then(() => toast('Link copied'))}>Copy link</Btn>
          </div>
        </Panel>
      )}
    </div>
  );
}
