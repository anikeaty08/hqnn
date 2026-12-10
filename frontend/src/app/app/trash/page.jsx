'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useApi } from '../../../lib/hooks';
import { date } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Loading, PageHeader, Panel, Table, useToast } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';

const NAMES = { project: 'Project', project_molecule: 'Board molecule', chat_session: 'Chat', chat_message: 'Message', report: 'Report' };

export default function TrashPage() {
  const toast = useToast();
  const { reloadProjects } = useWorkspace();
  const trash = useApi('/projects/trash');
  const [busy, setBusy] = useState('');
  const restore = async (t) => {
    setBusy(t.id);
    try {
      await api(`/projects/trash/${t.entity}/${t.id}/restore`, { method: 'POST' });
      toast(`${NAMES[t.entity] || t.entity} restored`);
      await trash.reload();
      if (t.entity === 'project') reloadProjects();
    } catch (err) {
      toast(err.message, { tone: 'error', title: 'Could not restore' });
    } finally {
      setBusy('');
    }
  };
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Account" title="Trash" description="Deleted items stay here for 30 days and can be restored. After that they are purged for good." />
      <Panel caption="Recoverable" title="Deleted items">
        <ErrorNote error={trash.error} onRetry={trash.reload} />
        {trash.loading && !trash.data ? <Loading /> : trash.data?.length === 0 ? <Empty title="Trash is empty" body="Projects, board molecules, reports and chats you delete will wait here." /> : (
          <Table rows={trash.data} rowKey={(t) => t.id} columns={[
            { key: 'entity', label: 'Type', render: (t) => <Badge>{NAMES[t.entity] || t.entity}</Badge> },
            { key: 'name', label: 'Name', render: (t) => <span className="text-[14px]">{t.name || <span className="text-taupe">Untitled</span>}</span> },
            { key: 'id', label: 'ID', render: (t) => <span className="font-mono text-[12px] text-taupe">{t.id.slice(0, 8)}</span> },
            { key: 'del', label: 'Deleted', render: (t) => date(t.deleted_at) },
            { key: 'purge', label: 'Purged on', render: (t) => <span className="text-taupe">{date(t.purges_at, { time: false })}</span> },
            { key: 'a', label: '', align: 'right', render: (t) => <Btn size="sm" variant="outline" loading={busy === t.id} onClick={() => restore(t)}>Restore</Btn> },
          ]} />
        )}
      </Panel>
    </div>
  );
}
