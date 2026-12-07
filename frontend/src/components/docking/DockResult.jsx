'use client';

import { useEffect } from 'react';
import { assetUrl, download } from '../../lib/api';
import { useApi, TERMINAL } from '../../lib/hooks';
import { num, short } from '../../lib/format';
import { Btn, ErrorNote, KV, Loading, Panel, Table, useToast } from '../app/kit';
import { PoseViewer } from '../app/PoseViewer';

export function DockResult({ runId }) {
  const toast = useToast();
  const run = useApi(`/docking/${runId}`, [runId]);
  useEffect(() => {
    if (!run.data || TERMINAL.has(run.data.status)) return undefined;
    const t = setInterval(run.reload, 4000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run.data?.status, runId]);
  const d = run.data;
  if (run.error) return <ErrorNote error={run.error} onRetry={run.reload} />;
  if (!d) return <Loading rows={2} />;
  const contacts = Array.isArray(d.contacts) ? d.contacts : d.contacts ? Object.entries(d.contacts).map(([k, v]) => ({ residue: k, ...(typeof v === 'object' ? v : { value: v }) })) : [];
  return (
    <Panel caption={`Docking run ${short(d.id)}`} title="Binding pose" actions={<>{['pdb', 'sdf', 'csv', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => download(`/exports/docking/${d.id}`, { query: { format: f }, filename: `docking-${short(d.id)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }))}>{f.toUpperCase()}</Btn>)}</>}>
      <KV cols={4} items={[['Status', d.status], ['Structure', d.pdb_id || '—'], ['Vina estimate', d.best_score != null ? `${num(d.best_score)} kcal/mol` : '—'], ['Contacts', contacts.length || '—']]} />
      {contacts.length > 0 && <div className="mt-6"><Table rows={contacts} rowKey={(c, i) => i} columns={Object.keys(contacts[0]).slice(0, 5).map((k) => ({ key: k, label: k.replace(/_/g, ' '), render: (c) => <span className="font-mono text-[12.5px]">{typeof c[k] === 'number' ? num(c[k]) : String(c[k])}</span> }))} /></div>}
      {d.status === 'succeeded' && d.pose_url && <div className="mt-6"><PoseViewer runId={d.id} /></div>}
      {d.status === 'succeeded' && <p className="mt-3 max-w-2xl text-[12.5px] leading-relaxed text-taupe">The Vina estimate is a fast computer ranking of how well the molecule fits this site, not a measured binding strength. Use it to compare molecules against the same protein, and check the redock result before relying on it.</p>}
      {d.pose_url && <p className="mt-5 text-[13px]"><a className="underline underline-offset-4" href={assetUrl(d.pose_url)} target="_blank" rel="noreferrer">Open pose file</a></p>}
    </Panel>
  );
}
