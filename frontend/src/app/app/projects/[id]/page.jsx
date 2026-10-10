'use client';

import Link from 'next/link';
import { useParams, useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { download } from '../../../../lib/api';
import { useApi } from '../../../../lib/hooks';
import { Btn, Empty, ErrorNote, Loading, PageHeader, Tabs } from '../../../../components/app/kit';
import { useWorkspace } from '../../../../components/app/workspace';
import { Board } from '../../../../components/project/Board';
import { Targets } from '../../../../components/project/Targets';
import { Members } from '../../../../components/project/Members';
import { Activity } from '../../../../components/project/Activity';
import { Assistant } from '../../../../components/project/Assistant';
import { ProjectSettings } from '../../../../components/project/ProjectSettings';

export default function ProjectPage() {
  const { id } = useParams();
  const { setProjectId } = useWorkspace();
  const project = useApi(`/projects/${id}`, [id]);
  const search = useSearchParams();
  const [tab, setTab] = useState(search.get('tab') || 'board');

  useEffect(() => {
    if (project.data) setProjectId(project.data.id);
  }, [project.data, setProjectId]);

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
        description={p.description || 'No description yet.'}
        actions={
          <>
            <Btn variant="outline" onClick={() => download(`/projects/${id}/export`, { query: { format: 'csv' }, filename: `${p.name}.csv` })}>Export CSV</Btn>
            <Btn as={Link} href="/app/predict">Add by prediction</Btn>
          </>
        }
      />
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { value: 'board', label: 'Discovery Board' },
          { value: 'assistant', label: 'Assistant' },
          { value: 'targets', label: 'Targets' },
          { value: 'members', label: 'Members' },
          { value: 'activity', label: 'Activity' },
          { value: 'settings', label: 'Settings' },
        ]}
      />
      {tab === 'board' && <Board projectId={id} editable={editable} />}
      {tab === 'assistant' && <Assistant project={p} editable={editable} onSaved={project.reload} />}
      {tab === 'targets' && <Targets projectId={id} editable={editable} />}
      {tab === 'members' && <Members projectId={id} role={p.role} />}
      {tab === 'activity' && <Activity projectId={id} />}
      {tab === 'settings' && <ProjectSettings project={p} onSaved={project.reload} />}
    </div>
  );
}
