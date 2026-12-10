'use client';

import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { date } from '../../lib/format';
import { Badge, ErrorNote, Loading, Panel, Segmented, Table } from '../app/kit';

export function Versions() {
  const [which, setWhich] = useState('hqnn');
  const models = useApi('/quantum/models', [which], { query: { name: which } });
  return (
    <Panel caption="Registry" title="Model versions" actions={<Segmented size="sm" value={which} onChange={setWhich} options={[{ value: 'hqnn', label: 'Quantum' }, { value: 'hqnn-classical', label: 'Classical twin' }]} />}>
      <ErrorNote error={models.error} />
      {models.loading && !models.data ? <Loading /> : (
        <>
          <p className="mb-5 text-[14px] text-taupe">{models.data?.production ? <>Production version: <span className="font-mono text-ink">{models.data.production}</span></> : 'No model is in production yet. Promote a successful experiment to create the first one.'}</p>
          <Table
            rows={models.data?.versions}
            empty="No versions registered."
            rowKey={(v) => v.version}
            columns={[
              { key: 'version', label: 'Version', render: (v) => <span className="font-mono">{v.version}</span> },
              { key: 'status', label: 'Status', render: (v) => <Badge tone={v.status === 'production' ? 'ink' : 'muted'}>{v.status}</Badge> },
              { key: 'n', label: 'Members', render: (v) => v.n_members },
              { key: 'created', label: 'Created', render: (v) => <span className="text-taupe">{date(v.created_at)}</span> },
            ]}
          />
        </>
      )}
    </Panel>
  );
}
