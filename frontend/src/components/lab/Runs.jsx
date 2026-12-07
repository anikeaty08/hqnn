'use client';

import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { ago, label, num } from '../../lib/format';
import { Badge, ErrorNote, Loading, Panel, Status, Table } from '../app/kit';
import { RunView } from './RunView';

export function Runs({ projectId, editable, initialRun }) {
  const runs = useApi('/quantum/runs', [projectId], { query: { project_id: projectId } });
  const [open, setOpen] = useState(initialRun || null);
  return (
    <div className="space-y-6">
      {open && <RunView runId={open} editable={editable} />}
      <Panel caption="History" title="Experiments">
        <ErrorNote error={runs.error} onRetry={runs.reload} />
        {runs.loading && !runs.data ? <Loading /> : (
          <Table
            rows={runs.data}
            empty="No experiments yet. Configure one in the first tab."
            onRow={(r) => { setOpen(r.id); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
            columns={[
              { key: 'name', label: 'Run', render: (r) => <><span className="font-medium">{r.name || label(r.property)}</span><span className="block text-[11.5px] text-taupe">{label(r.property)} · {ago(r.created_at)}{r.sweep_id ? ' · part of a sweep' : ''}</span></> },
              { key: 'circuit', label: 'Circuit', render: (r) => <span className="font-mono text-[12px]">{r.feature_map} · {r.qubits}q · {r.layers}L</span> },
              { key: 'scores', label: 'Quantum / classical', render: (r) => <span className="font-mono">{num(r.primary)} / {num(r.classical_primary)}</span> },
              { key: 'status', label: 'Status', render: (r) => <span className="flex flex-wrap gap-1"><Status value={r.status} />{r.promoted && <Badge tone="ink">promoted</Badge>}</span> },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}
