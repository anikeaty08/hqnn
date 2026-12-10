'use client';

import Link from 'next/link';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import { useEffect } from 'react';
import { useApi } from '../../../../lib/hooks';
import { Btn, Empty, ErrorNote, Loading, PageHeader, Tabs } from '../../../../components/app/kit';
import { useWorkspace } from '../../../../components/app/workspace';
import { Assistant } from '../../../../components/project/Assistant';
import { Board } from '../../../../components/project/board/Board';
import { GoalCard } from '../../../../components/project/home/GoalCard';
import { Journey } from '../../../../components/project/home/Journey';
import { ResultsPanel } from '../../../../components/project/results/ResultsPanel';
import { Targets } from '../../../../components/project/Targets';

const TABS = [
  { value: 'home', label: 'Home' },
  { value: 'molecules', label: 'Molecules' },
  { value: 'results', label: 'Results' },
  { value: 'targets', label: 'Targets' },
  { value: 'assistant', label: 'Assistant' },
];
const MOVED_TO_SETTINGS = { members: 'members', activity: 'activity', settings: 'general' };

export default function ProjectPage() {
  const { id } = useParams();
  const router = useRouter();
  const search = useSearchParams();
  const { setProjectId } = useWorkspace();
  const project = useApi(`/projects/${id}`, [id]);
  const asked = search.get('tab');
  const tab = TABS.some((t) => t.value === asked) ? asked : 'home';
  const setTab = (t) => router.replace(`/app/projects/${id}?tab=${t}`, { scroll: false });

  useEffect(() => {
    if (project.data) setProjectId(project.data.id);
  }, [project.data, setProjectId]);

  useEffect(() => {
    if (project.data && MOVED_TO_SETTINGS[asked]) router.replace(`/app/projects/${id}/settings?s=${MOVED_TO_SETTINGS[asked]}`);
  }, [asked, project.data, router]);

  if (project.error) {
    return (
      <div className="space-y-6">
        <ErrorNote error={project.error} onRetry={project.reload} />
        {project.error.status === 404 && (
          <Empty title="Project not found" body="It may have been deleted, or you are not a member. If you were invited, accept the invitation first." action={<Btn as={Link} href={`/app/invite/${id}`}>Check for an invitation</Btn>} />
        )}
      </div>
    );
  }
  if (!project.data) return <Loading rows={5} />;
  const p = project.data;
  const editable = p.role === 'owner' || p.role === 'editor';

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow={`Project · ${p.role}`}
        title={p.name}
        description={p.description || undefined}
        actions={
          <>
            <Btn variant="outline" as={Link} href={`/app/projects/${id}/settings`}>Project settings</Btn>
            <Btn as={Link} href="/app/predict">Check a molecule</Btn>
          </>
        }
      />
      <Tabs value={tab} onChange={setTab} tabs={TABS} />
      {tab === 'home' && (
        <div className="space-y-6">
          <GoalCard project={p} editable={editable} onSaved={project.reload} />
          <Journey projectId={id} />
          <ResultsPanel projectId={id} title="Recent results" />
        </div>
      )}
      {tab === 'molecules' && <Board projectId={id} editable={editable} />}
      {tab === 'results' && <ResultsPanel projectId={id} />}
      {tab === 'targets' && <Targets projectId={id} editable={editable} />}
      {tab === 'assistant' && <Assistant project={p} editable={editable} onSaved={project.reload} />}
    </div>
  );
}
