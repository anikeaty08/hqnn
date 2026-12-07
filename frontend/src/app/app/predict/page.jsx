'use client';

import Link from 'next/link';
import { Suspense, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { useRouter, useSearchParams } from 'next/navigation';
import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { label, num, pct, short, UNITS } from '../../../lib/format';
import {
  Badge, Btn, ErrorNote, Field, Input, Meter, Notice, PageHeader, Panel, Pass, Segmented, Select, Stagger, Table, Textarea, Toggle, useToast,
} from '../../../components/app/kit';
import Molecule2D from '../../../components/app/Molecule2D';
import MoleculeView from '../../../components/app/MoleculeView';
import { useWorkspace } from '../../../components/app/workspace';

const PHYS = ['mol_weight', 'logp', 'tpsa', 'hbd', 'hba', 'rotatable_bonds', 'molar_refractivity', 'ring_count', 'aromatic_rings', 'formal_charge', 'fraction_csp3', 'heavy_atoms', 'qed_exact', 'sa_score'];
const RULE_NAMES = { lipinski: 'Lipinski', ghose: 'Ghose', veber: 'Veber', egan: 'Egan', muegge: 'Muegge', lead_likeness: 'Lead-likeness' };

function PredictInner() {
  const params = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const { project, projectId } = useWorkspace();
  const presets = useApi('/constraints/presets', [projectId], { query: { project_id: projectId || undefined } });

  const [smiles, setSmiles] = useState(params.get('smiles') || '');
  const [name, setName] = useState('');
  const [query, setQuery] = useState('');
  const [model, setModel] = useState('both');
  const [setId, setSetId] = useState(params.get('cs') || '');
  const [save, setSave] = useState(true);
  const [report, setReport] = useState(null);
  const [checked, setChecked] = useState(null);

  useEffect(() => {
    const run = params.get('run');
    if (!run) return;
    api(`/predict/runs/${run}/rerun`)
      .then((cfg) => {
        if (cfg.smiles) setSmiles(cfg.smiles);
        if (cfg.model) setModel(cfg.model);
        if (cfg.constraint_set_id) setSetId(cfg.constraint_set_id);
        toast('Form filled from the earlier run');
      })
      .catch((err) => toast(err.message, { tone: 'error' }));
  }, [params, toast]);

  const [search, searchState] = useAction(() => api('/molecules/search', { query: { name: query.trim() } }), {
    onSuccess: (c) => {
      setSmiles(c.smiles);
      setName(query.trim());
      setChecked(null);
    },
  });
  const [standardise, stdState] = useAction(() => api('/molecules/standardise', { method: 'POST', body: { smiles: smiles.trim(), name: name || null } }), { onSuccess: setChecked });
  const [predict, predState] = useAction(
    () => api('/predict', {
      method: 'POST',
      body: { smiles: smiles.trim(), model, name: name || null, constraint_set_id: setId || null, project_id: save && projectId ? projectId : null },
    }),
    { onSuccess: (r) => { setReport(r); if (save && projectId) toast(`Saved to ${project?.name}`); } },
  );

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow="Research"
        title="Predict"
        description="Paste SMILES or search a drug name. The Molecule Report keeps predictions, constraints and evidence separate, and says so when a model is not available."
      />

      <Panel bodyClass="p-0">
        <form
          className="grid lg:grid-cols-[1.15fr_1fr]"
          onSubmit={(e) => {
            e.preventDefault();
            predict();
          }}
        >
          <div className="space-y-6 border-b border-ink/10 p-6 lg:border-b-0 lg:border-r lg:p-8">
            <Field label="Search by name" hint="Looks the compound up on PubChem.">
              <div className="flex gap-2">
                <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="imatinib" onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (query.trim()) search(); } }} />
                <Btn variant="outline" loading={searchState.loading} disabled={!query.trim()} onClick={search}>Search</Btn>
              </div>
            </Field>
            <ErrorNote error={searchState.error} />
            <Field label="SMILES">
              <Textarea mono required value={smiles} onChange={(e) => { setSmiles(e.target.value); setChecked(null); }} placeholder="CC(=O)Oc1ccccc1C(=O)O" className="min-h-[88px]" />
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Model">
                <Segmented value={model} onChange={setModel} options={[{ value: 'quantum', label: 'Quantum' }, { value: 'classical', label: 'Classical' }, { value: 'both', label: 'Both' }]} />
              </Field>
              <Field label="Constraint set">
                <Select value={setId} onChange={(e) => setSetId(e.target.value)}>
                  <option value="">None</option>
                  {presets.data?.map((c) => <option key={c.id} value={c.id}>{c.name}{c.global ? '' : ' · project'}</option>)}
                </Select>
              </Field>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-6">
              {project ? <Toggle checked={save} onChange={setSave} label={<span className="text-ink/70">Save to <strong className="font-medium text-ink">{project.name}</strong></span>} /> : <span className="text-[13px] text-taupe">Not saved to a project</span>}
              <div className="flex gap-2">
                <Btn variant="ghost" loading={stdState.loading} disabled={!smiles.trim()} onClick={standardise}>Check structure</Btn>
                <Btn type="submit" loading={predState.loading} disabled={!smiles.trim()}>Run prediction</Btn>
              </div>
            </div>
            <ErrorNote error={predState.error || stdState.error} />
            {checked && (
              <Notice tone="info" title="Standardised structure">
                <span className="block break-all font-mono text-[12px]">{checked.smiles}</span>
                <span className="mt-1 block font-mono text-[11px] text-taupe">{checked.formula} · {checked.inchikey}</span>
              </Notice>
            )}
          </div>
          <div className="flex min-h-[300px] items-center justify-center bg-paper/50 p-6">
            {smiles.trim() ? <MoleculeView smiles={smiles.trim()} width={460} height={300} /> : <p className="text-[14px] text-taupe">The structure appears here as you type.</p>}
          </div>
        </form>
      </Panel>

      {report && <Report report={report} model={model} setId={setId} onStudio={(q) => router.push(`/app/studio?${q}`)} />}
    </div>
  );
}

function Gauge({ value, max = 1, text, caption, invert = false }) {
  const ring = useRef(null);
  const r = 34;
  const c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, (value ?? 0) / max));
  const shown = invert ? 1 - frac : frac;
  useEffect(() => {
    if (!ring.current) return;
    gsap.fromTo(ring.current, { strokeDashoffset: c }, { strokeDashoffset: c * (1 - shown), duration: 1.4, ease: 'expo.out', delay: 0.2 });
  }, [shown, c]);
  return (
    <div className="flex flex-col items-center">
      <div className="relative h-[84px] w-[84px]">
        <svg viewBox="0 0 84 84" className="-rotate-90" aria-hidden="true">
          <circle cx="42" cy="42" r={r} fill="none" stroke="currentColor" strokeOpacity=".14" strokeWidth="5" />
          <circle ref={ring} cx="42" cy="42" r={r} fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c} />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center font-serif text-[1.35rem]">{text}</span>
      </div>
      <span className="caption mt-2 text-[9px] opacity-60">{caption}</span>
    </div>
  );
}

/** A structure the models cannot score: say so plainly instead of showing a report of zeros. */
function Refused({ r }) {
  const rej = r.rejection;
  return (
    <Panel caption="Cannot be scored" title={rej.title}>
      <div className="grid gap-8 lg:grid-cols-[1fr_1.1fr]">
        <dl className="space-y-4 text-[13px]">
          <div><dt className="caption text-[9px] text-taupe">You entered</dt><dd className="mt-1 break-all font-mono text-ink/85">{r.input_smiles || '—'}</dd></div>
          <div><dt className="caption text-[9px] text-taupe">The platform understood</dt><dd className="mt-1 break-all font-mono text-ink/85">{r.smiles}</dd></div>
          <div><dt className="caption text-[9px] text-taupe">Heavy atoms</dt><dd className="mt-1 font-mono text-ink/85">{rej.heavy_atoms}</dd></div>
        </dl>
        <div>
          <p className="text-[15px] leading-relaxed text-ink/85">{rej.message}</p>
          <p className="mt-4 text-[14px] leading-relaxed text-taupe">{rej.hint}</p>
          <div className="mt-5 flex flex-wrap gap-2">
            <Btn size="sm" variant="outline" as={Link} href={`/app/ask?molecule=${r.molecule_id}`}>Ask AI about it</Btn>
          </div>
        </div>
      </div>
    </Panel>
  );
}

function Report({ report: r, model, setId, onStudio }) {
  const toast = useToast();
  const { project, projectId } = useWorkspace();
  const values = r.computed?.values || {};
  const preds = Object.entries(r.predictions || {});
  const cons = r.constraints;

  const [toStudio, studioState] = useAction(
    () => api('/generation/from-failed', {
      method: 'POST',
      body: {
        project_id: projectId,
        molecule_id: r.molecule_id,
        constraint_set_id: setId,
        values: Object.fromEntries(Object.entries({ ...values, ...Object.fromEntries(preds.map(([k, v]) => [k, v.value])) }).filter(([, v]) => typeof v === 'number')),
      },
    }),
    { onSuccess: (o) => onStudio(new URLSearchParams({ seed: o.seed_molecule_id, cs: o.constraint_set_id, mode: o.mode }).toString()) },
  );
  const [addBoard, boardState] = useAction(() => api(`/projects/${projectId}/molecules`, { method: 'POST', body: { smiles: r.smiles } }), {
    onSuccess: () => toast(`Added to ${project?.name}'s board`),
  });

  if (r.rejection) return <Refused r={r} />;

  return (
    <Stagger className="space-y-6" deps={[r.run_id]}>
      <Panel dark bodyClass="p-0">
        <div className="grid lg:grid-cols-[1fr_1.2fr]">
          <div className="flex items-center justify-center border-b border-paper/10 bg-paper/[0.03] p-6 lg:border-b-0 lg:border-r">
            <MoleculeView smiles={r.smiles} width={420} height={260} dark />
          </div>
          <div className="flex flex-col p-6 lg:p-8">
            <p className="caption text-[10px] text-paper/45">Molecule report · run {short(r.run_id)}</p>
            <p className="mt-4 break-all font-mono text-[13px] text-paper/85">{r.smiles}</p>
            <div className="mt-7 flex items-start gap-7 border-y border-paper/10 py-6">
              <Gauge value={values.qed_exact} text={num(values.qed_exact, 2)} caption="QED" />
              <Gauge value={values.sa_score} max={10} invert text={num(values.sa_score, 1)} caption="SYNTH. EASE" />
              <Gauge value={Object.values(r.computed?.rules || {}).filter((x) => x.passed).length} max={Math.max(1, Object.keys(r.computed?.rules || {}).length)} text={`${Object.values(r.computed?.rules || {}).filter((x) => x.passed).length}/${Object.keys(r.computed?.rules || {}).length}`} caption="RULES PASSED" />
            </div>
            <dl className="mt-6 grid grid-cols-2 gap-4 text-[13px]">
              <div><dt className="caption text-[9px] text-paper/40">InChIKey</dt><dd className="mt-1 break-all font-mono text-paper/80">{r.inchikey}</dd></div>
              <div><dt className="caption text-[9px] text-paper/40">Model version</dt><dd className="mt-1 font-mono text-paper/80">{r.model_version || 'None in production'}</dd></div>
              <div><dt className="caption text-[9px] text-paper/40">Compared</dt><dd className="mt-1 text-paper/80 capitalize">{model}</dd></div>
              <div><dt className="caption text-[9px] text-paper/40">Constraints</dt><dd className="mt-1 text-paper/80">{cons ? (cons.passed_hard ? 'All hard rules pass' : 'Fails a hard rule') : 'Not applied'}</dd></div>
            </dl>
            <div className="mt-auto flex flex-wrap gap-2 pt-8">
              {projectId && <Btn size="sm" variant="light" loading={boardState.loading} onClick={addBoard}>Add to board</Btn>}
              {projectId && setId && cons && !cons.passed_hard && <Btn size="sm" variant="light" loading={studioState.loading} onClick={toStudio}>Optimise in Studio</Btn>}
              <Btn size="sm" variant="light" as={Link} href={`/app/docking?smiles=${encodeURIComponent(r.smiles)}&molecule=${r.molecule_id}`}>Dock</Btn>
              <Btn size="sm" variant="light" as={Link} href={`/app/ask?molecule=${r.molecule_id}`}>Ask about it</Btn>
            </div>
            <div className="mt-3"><ErrorNote error={studioState.error || boardState.error} /></div>
          </div>
        </div>
      </Panel>

      {r.warnings?.length > 0 && (
        <Notice tone="warn" title="Read before using these numbers">
          <ul className="list-disc space-y-1 pl-4">{r.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </Notice>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        {cons && (
          <Panel caption="Constraints" title={cons.passed_hard ? 'Passes every hard rule' : 'Fails a hard rule'} actions={cons.soft_score != null && <Badge tone="outline">Soft score {pct(cons.soft_score)}</Badge>}>
            <p className="mb-5 text-[14px] text-taupe">{cons.explanation}</p>
            <ul className="space-y-4">
              {cons.results.map((x) => (
                <li key={x.property}>
                  <div className="flex items-center justify-between gap-3">
                    <Pass ok={x.passed}>{label(x.property)}</Pass>
                    <span className="font-mono text-[12px] text-taupe">{num(x.actual)} <span className="text-stone">/ {x.limit}</span> <Badge className="ml-1">{x.kind}</Badge></span>
                  </div>
                  <Meter value={x.satisfaction} className="mt-2" />
                </li>
              ))}
            </ul>
          </Panel>
        )}

        <Panel caption="Model" title="Predicted endpoints">
          {preds.length === 0 ? (
            <p className="text-[14px] leading-relaxed text-taupe">No production model is serving predictions yet, so this report shows exact RDKit values only. Train and promote a model in <Link href="/app/lab" className="text-ink underline underline-offset-4">Quantum Lab</Link>.</p>
          ) : (
            <Table
              rows={preds}
              rowKey={([k]) => k}
              columns={[
                { key: 'name', label: 'Endpoint', render: ([k, v]) => v.name || label(k) },
                { key: 'q', label: 'Quantum', render: ([, v]) => <span className="font-mono">{v.label || num(v.value)}{v.unit ? ` ${v.unit}` : ''}</span> },
                { key: 'c', label: 'Classical', render: ([, v]) => <span className="font-mono text-taupe">{v.classical ? num(v.classical.value) : '—'}</span> },
                { key: 'conf', label: 'Confidence', render: ([, v]) => <Badge tone={v.confidence_label === 'high' ? 'ink' : 'muted'}>{v.confidence_label}</Badge> },
              ]}
            />
          )}
        </Panel>

        <Panel caption="RDKit · exact" title="Physicochemical properties" className="xl:col-span-2">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4 xl:grid-cols-7">
            {PHYS.filter((k) => k in values).map((k) => (
              <div key={k} className="border-b border-ink/10 pb-3">
                <dt className="caption text-[9px] text-taupe">{label(k)}</dt>
                <dd className="mt-1 font-serif text-[1.35rem]">{num(values[k])}<span className="ml-1 text-[12px] text-taupe">{UNITS[k] || ''}</span></dd>
              </div>
            ))}
          </dl>
        </Panel>

        <Panel caption="Drug-likeness" title="Rule filters">
          <ul className="divide-y divide-ink/5">
            {Object.entries(r.computed?.rules || {}).map(([k, v]) => (
              <li key={k} className="flex items-start justify-between gap-4 py-3">
                <Pass ok={v.passed}>{RULE_NAMES[k] || label(k)}</Pass>
                <span className="text-right text-[12.5px] text-taupe">{v.violations.length ? v.violations.join(' · ') : 'No violations'}</span>
              </li>
            ))}
          </ul>
        </Panel>

        <Panel caption="Structure" title="Alerts & absorption">
          <div className="space-y-5">
            {Object.entries(r.computed?.alerts || {}).map(([k, list]) => (
              <div key={k}>
                <Pass ok={list.length === 0}>{k.toUpperCase()} alerts</Pass>
                {list.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5 pl-6">{list.map((a) => <Badge key={a}>{a.replace(/_/g, ' ')}</Badge>)}</div>}
              </div>
            ))}
            {r.computed?.boiled_egg && (
              <div className="grid grid-cols-2 gap-3 border-t border-ink/10 pt-5">
                <div className="rounded-xl border border-ink/10 p-4"><p className="caption text-[9px] text-taupe">BOILED-Egg · GI</p><p className="mt-2 font-serif text-[1.3rem]">{r.computed.boiled_egg.gi_absorbed ? 'Absorbed' : 'Not absorbed'}</p></div>
                <div className="rounded-xl border border-ink/10 p-4"><p className="caption text-[9px] text-taupe">BOILED-Egg · BBB</p><p className="mt-2 font-serif text-[1.3rem]">{r.computed.boiled_egg.bbb_permeant ? 'Permeant' : 'Not permeant'}</p></div>
              </div>
            )}
          </div>
        </Panel>

        <Panel caption="Evidence" title="Measured values">
          {r.evidence?.experimental?.length ? (
            <Table
              rows={r.evidence.experimental}
              rowKey={(e, i) => `${e.property}-${i}`}
              columns={[
                { key: 'property', label: 'Property', render: (e) => label(e.property) },
                { key: 'value', label: 'Measured', render: (e) => <span className="font-mono">{num(e.value)}</span> },
                { key: 'dataset', label: 'Dataset', render: (e) => <span className="text-taupe">{e.dataset}</span> },
              ]}
            />
          ) : (
            <p className="text-[14px] text-taupe">This exact molecule is not in any training dataset, so there is no measured value to show beside the prediction.</p>
          )}
        </Panel>

        <Panel caption="Context" title="Nearest approved drugs">
          <ul className="grid gap-3 sm:grid-cols-2">
            {r.similar_drugs.map((d) => (
              <li key={d.name} className="rounded-xl border border-ink/10 p-3">
                <MoleculeView smiles={d.smiles} width={240} height={160} />
                <div className="mt-2 flex items-center justify-between">
                  <span className="text-[14px] font-medium capitalize">{d.name}</span>
                  <span className="font-mono text-[11px] text-taupe">{pct(d.similarity)}</span>
                </div>
                <Meter value={d.similarity} className="mt-2" />
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <p className="text-center text-[12px] text-taupe">{r.disclaimer}</p>
    </Stagger>
  );
}

export default function PredictPage() {
  return (
    <Suspense fallback={null}>
      <PredictInner />
    </Suspense>
  );
}
