'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction } from '../../../lib/hooks';
import { Btn, Confirm, ErrorNote, Panel, useToast } from '../../app/kit';
import { useWorkspace } from '../../app/workspace';

export function DeleteProject({ project }) {
  const toast = useToast();
  const router = useRouter();
  const { reloadProjects } = useWorkspace();
  const [confirm, setConfirm] = useState(false);
  const [del, state] = useAction(() => api(`/projects/trash/project/${project.id}`, { method: 'DELETE' }), {
    onSuccess: async () => { toast('Project moved to Trash'); await reloadProjects(); router.replace('/app/projects'); },
  });
  if (project.role !== 'owner') return <Panel title="Delete project"><p className="text-[14px] text-taupe">Only an owner can delete this project.</p></Panel>;
  return (
    <Panel caption="Danger zone" title="Delete project">
      <p className="text-[14px] text-taupe">The project moves to Trash and can be restored for 30 days. After that it is purged.</p>
      <Btn variant="danger" className="mt-5" onClick={() => setConfirm(true)}>Move to Trash</Btn>
      <Confirm open={confirm} danger title="Move this project to Trash?" body={`“${project.name}” will be hidden from every member until it is restored.`} confirmLabel="Move to Trash" loading={state.loading} onConfirm={del} onClose={() => setConfirm(false)} />
      <div className="mt-3"><ErrorNote error={state.error} /></div>
    </Panel>
  );
}
