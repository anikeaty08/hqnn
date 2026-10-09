'use client';

import { useCallback, useRef, useState } from 'react';
import gsap from 'gsap';
import { api, assetUrl, download } from '../../../lib/api';
import { useAction, useApi, useJob } from '../../../lib/hooks';
import { num, short } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, KV, Loading, Notice, PageHeader, Panel, Select, Table, Toggle, cx, useToast } from '../../../components/app/kit';
import { Estimate, JobCard, WithProject, canEdit } from '../../../components/app/common';

const STEPS = ['Upload', 'Validate', 'Screen', 'Results'];

function Stepper({ step }) {
  return (
    <ol className="flex items-center gap-2 overflow-x-auto" aria-label="Progress">
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2">
          <span className={cx('flex h-7 min-w-7 items-center justify-center rounded-full border px-2 font-mono text-[11px] transition-colors duration-500', i < step ? 'border-ink bg-ink text-paper' : i === step ? 'border-ink text-ink' : 'border-ink/15 text-taupe')}>{i + 1}</span>
          <span className={cx('caption text-[10.5px]', i <= step ? 'text-ink' : 'text-taupe')}>{s}</span>
          {i < STEPS.length - 1 && <span className={cx('mx-1 h-px w-8 transition-colors duration-500 sm:w-14', i < step ? 'bg-ink' : 'bg-ink/15')} />}
        </li>
      ))}
    </ol>
  );
}

function Dropzone({ onFile, disabled, busy, file }) {
  const [over, setOver] = useState(false);
  const input = useRef(null);
  const pick = useCallback((f) => f && onFile(f), [onFile]);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); if (!disabled) pick(e.dataTransfer.files?.[0]); }}
      className={cx('flex min-h-[220px] flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors duration-300', over ? 'border-ink bg-sand/60' : 'border-ink/20', disabled && 'opacity-60')}
    >
      <svg viewBox="0 0 48 48" className="h-12 w-12 text-ink" aria-hidden="true"><g fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M24 32V10M16 18l8-8 8 8M8 34v4h32v-4" /></g></svg>
      <p className="mt-5 font-serif text-[1.5rem]">{file ? file.name : 'Drop a CSV, TSV, SDF or SMI file'}</p>
      <p className="mt-2 text-[14px] text-taupe">{file ? `${(file.size / 1024).toFixed(1)} KB` : 'Up to 100,000 molecules. Nothing runs until you have seen the validation report.'}</p>
      <input ref={input} type="file" accept=".csv,.tsv,.sdf,.smi" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} aria-label="Choose a file" />
      <Btn className="mt-6" variant="outline" loading={busy} disabled={disabled} onClick={() => input.current?.click()}>{file ? 'Choose a different file' : 'Choose a file'}</Btn>
    </div>
  );
}

function Report({ uploadId, summary }) {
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

function Screening({ project }) {
  const toast = useToast();
  const root = useRef(null);
  const presets = useApi('/constraints/presets', [project.id], { query: { project_id: project.id } });
  const [file, setFile] = useState(null);
  const [column, setColumn] = useState('');
  const [upload, setUpload] = useState(null);
  const [valJob, setValJob] = useState(null);
  const [cs, setCs] = useState('');
  const [warnings, setWarnings] = useState(true);
  const [screenJob, setScreenJob] = useState(null);
  const [error, setError] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [ready, setReady] = useState(false);

  const step = screenJob ? 3 : ready ? 2 : upload ? 1 : 0;
  const bump = () => root.current && gsap.fromTo(root.current, { y: 10, opacity: 0.4 }, { y: 0, opacity: 1, duration: 0.6, ease: 'expo.out' });

  const run = async (f) => {
    setError(null);
    setFile(f);
    setUpload(null);
    setReady(false);
    setScreenJob(null);
    setValJob(null);
    setUploading(true);
    try {
      const { upload_id, post } = await api('/uploads', { method: 'POST', body: { project_id: project.id, filename: f.name, size_bytes: f.size } });
      const form = new FormData();
      Object.entries(post.fields || {}).forEach(([k, v]) => form.append(k, v));
      form.append('file', f);
      const res = await fetch(assetUrl(post.url), { method: 'POST', body: form });
      if (!res.ok) throw new Error(res.status === 413 ? 'The file is larger than the upload limit.' : `The upload was rejected (${res.status}).`);
      const done = await api(`/uploads/${upload_id}/complete`, { method: 'POST', body: { smiles_column: column || null } });
      setUpload(done);
      if (done.validation_job_id) setValJob(done.validation_job_id);
      else setReady(done.status === 'validated');
      bump();
    } catch (err) {
      setError(err);
      setFile(null);
    } finally {
      setUploading(false);
    }
  };

  useJob(valJob, { onDone: async (j) => {
    try {
      const rep = await api(`/uploads/${upload.upload_id}/report`, { query: { limit: 1 } });
      setUpload((u) => ({ ...u, status: rep.status, summary: rep.summary }));
      setReady(rep.status === 'validated' && j.status === 'succeeded');
      if (j.status === 'failed') setError({ message: 'Validation failed. Check the file and try again.' });
      bump();
    } catch (e) { setError(e); }
  } });

  const [confirm, cState] = useAction(() => api(`/uploads/${upload.upload_id}/confirm`, { method: 'POST', body: { constraint_set_id: cs || null, include_warnings: warnings } }), {
    onSuccess: (r) => { setScreenJob(r.job_id); toast(`Screening ${r.n_molecules?.toLocaleString?.() ?? ''} molecules`); bump(); },
  });

  const valid = upload?.summary?.valid ?? 0;
  const reset = () => { setFile(null); setUpload(null); setReady(false); setScreenJob(null); setValJob(null); setError(null); };

  return (
    <div ref={root} className="space-y-6">
      <Stepper step={step} />
      <ErrorNote error={error} />
      {!upload && (
        <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
          <Dropzone onFile={run} file={file} busy={uploading} disabled={!canEdit(project)} />
          <Panel caption="Options" title="Before you upload" className="h-fit">
            <Field label="SMILES column" hint="Leave empty to detect it automatically."><Input value={column} onChange={(e) => setColumn(e.target.value)} placeholder="smiles" /></Field>
            {!canEdit(project) && <p className="mt-4 text-[13px] text-taupe">You have a viewer role in this project, so you cannot upload.</p>}
          </Panel>
        </div>
      )}
      {upload && <Report uploadId={upload.upload_id} summary={upload.summary} />}
      {valJob && !ready && <JobCard jobId={valJob} title="Validation" showResult={false} compact />}
      {upload && ready && !screenJob && (
        <Panel caption="Confirm" title="Screen the valid molecules">
          <div className="grid gap-5 md:grid-cols-2">
            <Field label="Constraint set" hint="Optional. Every molecule is evaluated against it."><Select value={cs} onChange={(e) => setCs(e.target.value)}><option value="">None</option>{presets.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
            <div className="flex items-end"><Toggle checked={warnings} onChange={setWarnings} label="Include molecules with warnings" /></div>
          </div>
          <ErrorNote error={cState.error} />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-5">
            <Estimate kind="batch_screen" params={{ n_molecules: valid }} />
            <div className="flex gap-2"><Btn variant="ghost" onClick={reset}>Start over</Btn><Btn loading={cState.loading} onClick={confirm} disabled={!valid}>Screen {valid ? valid.toLocaleString() : ''} molecules</Btn></div>
          </div>
        </Panel>
      )}
      {screenJob && <Outcome jobId={screenJob} project={project} onReset={reset} />}
    </div>
  );
}

function Outcome({ jobId, project, onReset }) {
  const toast = useToast();
  return (
    <div className="space-y-6">
      <JobCard jobId={jobId} title="Batch screening" />
      <Panel caption="Download" title="Results">
        <div className="flex flex-wrap gap-2">
          {['csv', 'sdf', 'json'].map((f) => <Btn key={f} size="sm" variant="outline" onClick={() => download(`/exports/screening/${jobId}`, { query: { format: f }, filename: `screening-${short(jobId)}.${f}` }).catch((e) => toast(e.message, { tone: 'error' }))}>{f.toUpperCase()}</Btn>)}
          <Btn size="sm" variant="ghost" onClick={onReset}>Screen another file</Btn>
        </div>
        <p className="mt-4 text-[13px] text-taupe">Screened molecules also appear on the <a className="underline underline-offset-4" href={`/app/projects/${project.id}`}>Discovery Board</a> in the Screened column.</p>
      </Panel>
    </div>
  );
}

export default function ScreeningPage() {
  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Batch Screening" description="Upload a library, see a validation report before anything runs, then screen thousands of molecules in the background with live progress." />
      <WithProject purpose="screen a library">{(project) => <Screening project={project} />}</WithProject>
    </div>
  );
}
