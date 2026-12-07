'use client';

import { date, num } from '../../lib/format';
import { Btn, Panel, Status, Table } from '../app/kit';

export function History({ runs, openId, onOpen }) {
  if (!runs?.length) return null;
  return (
    <Panel caption="History" title="Past docking runs">
      <Table
        rows={runs}
        rowKey={(h) => h.job_id}
        columns={[
          { key: 'when', label: 'When', render: (h) => date(h.created_at) },
          { key: 'pdb', label: 'Protein', render: (h) => <span className="font-mono">{h.pdb_id}</span> },
          { key: 'n', label: 'Molecules', render: (h) => h.n_molecules },
          { key: 'best', label: 'Best estimate', render: (h) => <span className="font-mono">{h.best_score == null ? '—' : num(h.best_score)}</span> },
          { key: 'status', label: 'Status', render: (h) => <Status value={h.status} /> },
          { key: 'open', label: '', render: (h) => <Btn size="sm" variant={openId === h.job_id ? 'primary' : 'ghost'} onClick={() => onOpen(h.job_id)}>{openId === h.job_id ? 'Open' : 'Reopen'}</Btn> },
        ]}
      />
    </Panel>
  );
}
