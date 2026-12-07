'use client';

import { download } from '../../lib/api';
import { useApi } from '../../lib/hooks';
import { Badge, Btn, ErrorNote, KV, Loading, Panel, Table, useToast } from '../app/kit';

export function ValidationReport({ uploadId, summary }) {
  const toast = useToast();
  const rep = useApi(`/uploads/${uploadId}/report`, [uploadId], { query: { limit: 200 } });
  const s = rep.data?.summary || summary || {};
  const issues = rep.data?.issues || [];
  return (
    <Panel caption="Validation" title="Report" actions={<Btn size="sm" variant="outline" onClick={() => download(`/uploads/${uploadId}/issues.csv`, { filename: 'issues.csv' }).catch((e) => toast(e.message, { tone: 'error' }))}>Download issues.csv</Btn>}>
      <ErrorNote error={rep.error} onRetry={rep.reload} />
      <KV cols={4} items={Object.entries(s).filter(([, v]) => typeof v === 'number').map(([k, v]) => [k.replace(/_/g, ' '), v.toLocaleString()])} />
      {rep.loading && !rep.data ? <div className="mt-5"><Loading rows={2} /></div> : issues.length > 0 && (
        <div className="mt-6"><Table rows={issues} rowKey={(i, n) => n} columns={[
          { key: 'row_no', label: 'Row', render: (i) => <span className="font-mono">{i.row_no}</span> },
          { key: 'severity', label: 'Severity', render: (i) => <Badge tone={i.severity === 'error' ? 'ink' : 'muted'}>{i.severity}</Badge> },
          { key: 'code', label: 'Code', render: (i) => <span className="font-mono text-[12px]">{i.code}</span> },
          { key: 'message', label: 'Message', render: (i) => <span className="text-ink/75">{i.message}</span> },
        ]} /></div>
      )}
      {!rep.loading && issues.length === 0 && <p className="mt-5 text-[14px] text-taupe">No issues found.</p>}
    </Panel>
  );
}
