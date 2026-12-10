'use client';

import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { ago, label } from '../../lib/format';
import { Empty, ErrorNote, Panel, Table } from '../app/kit';
import { SweepForm } from './SweepForm';
import { SweepResults } from './SweepResults';

export function Sweeps({ projectId, editable, initialSweep }) {
  const list = useApi('/quantum/sweeps', [projectId], { query: { project_id: projectId } });
  const [open, setOpen] = useState(initialSweep || null);
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[380px_minmax(0,1fr)]">
      <SweepForm projectId={projectId} editable={editable} onStarted={(id) => { setOpen(id); list.reload(); }} />
      <div className="space-y-6">
        {open ? <SweepResults sweepId={open} /> : <Empty title="No sweep open" body="Start one, or open a saved sweep below." />}
        <Panel caption="Saved" title="Past sweeps">
          <ErrorNote error={list.error} onRetry={list.reload} />
          <Table
            rows={list.data}
            rowKey={(s) => s.sweep_id}
            empty="No sweeps yet."
            onRow={(s) => setOpen(s.sweep_id)}
            columns={[
              { key: 'name', label: 'Sweep', render: (s) => <span className="font-medium">{s.name || `Over ${label(s.varying_param)}`}</span> },
              { key: 'vary', label: 'Varies', render: (s) => label(s.varying_param) },
              { key: 'seeds', label: 'Seeds', render: (s) => s.seeds_per_point },
              { key: 'when', label: 'Started', align: 'right', render: (s) => <span className="text-taupe">{ago(s.created_at)}</span> },
            ]}
          />
        </Panel>
      </div>
    </div>
  );
}
