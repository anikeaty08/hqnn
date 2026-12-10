'use client';

import { useRef, useState } from 'react';
import gsap from 'gsap';
import { api, assetUrl } from '../../lib/api';
import { useAction, useApi, useJob } from '../../lib/hooks';
import { Btn, ErrorNote, Field, Input, Panel, Select, Toggle, useToast } from '../app/kit';
import { JobCard, canEdit } from '../app/common';
import { Dropzone } from './Dropzone';
import { Outcome } from './Outcome';
import { Stepper } from './Stepper';
import { ValidationReport } from './ValidationReport';

export function UploadFlow({ project, onScreened }) {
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
    onSuccess: (r) => { setScreenJob(r.job_id); onScreened?.(); toast(`Screening ${r.n_molecules?.toLocaleString?.() ?? ''} molecules`); bump(); },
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
      {upload && <ValidationReport uploadId={upload.upload_id} summary={upload.summary} />}
      {valJob && !ready && <JobCard jobId={valJob} title="Validation" showResult={false} compact />}
      {upload && ready && !screenJob && (
        <Panel caption="Confirm" title="Screen the valid molecules">
          <div className="grid gap-5 md:grid-cols-2">
            <Field label="Constraint set" hint="Optional. Every molecule is evaluated against it."><Select value={cs} onChange={(e) => setCs(e.target.value)}><option value="">None</option>{presets.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
            <div className="flex items-end"><Toggle checked={warnings} onChange={setWarnings} label="Include molecules with warnings" /></div>
          </div>
          <ErrorNote error={cState.error} />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-5">
            <div className="flex gap-2"><Btn variant="ghost" onClick={reset}>Start over</Btn><Btn loading={cState.loading} onClick={confirm} disabled={!valid}>Screen {valid ? valid.toLocaleString() : ''} molecules</Btn></div>
          </div>
        </Panel>
      )}
      {screenJob && <Outcome jobId={screenJob} project={project} onReset={reset} />}
    </div>
  );
}
