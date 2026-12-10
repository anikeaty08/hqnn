'use client';

import { useParams, useRouter } from 'next/navigation';
import { api } from '../../../../lib/api';
import { useAction } from '../../../../lib/hooks';
import { Btn, ErrorNote, PageHeader, Panel, useToast } from '../../../../components/app/kit';
import { useWorkspace } from '../../../../components/app/workspace';

export default function AcceptInvite() {
  const { id } = useParams();
  const router = useRouter();
  const toast = useToast();
  const { reloadProjects, setProjectId } = useWorkspace();
  const [accept, state] = useAction(() => api(`/projects/${id}/accept`, { method: 'POST' }), {
    onSuccess: async () => {
      await reloadProjects();
      setProjectId(id);
      toast('Invitation accepted');
      router.replace(`/app/projects/${id}`);
    },
  });

  return (
    <div className="mx-auto max-w-xl space-y-8">
      <PageHeader eyebrow="Invitation" title="Join a project" description="You were invited to collaborate on a project. Accept to see its molecules, targets and results." />
      <Panel>
        <p className="text-[15px] leading-relaxed text-ink/70">Accepting adds the project to your workspace with the role the owner chose for you. You can leave at any time.</p>
        <div className="mt-6 space-y-4">
          <ErrorNote error={state.error?.status === 404 ? { message: 'This invitation was not found. It may have been withdrawn, or it was sent to a different email address.' } : state.error} />
          <Btn loading={state.loading} onClick={accept}>Accept invitation</Btn>
        </div>
      </Panel>
    </div>
  );
}
