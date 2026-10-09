'use client';

import { useState } from 'react';
import { api } from '../../../lib/api';
import { useAction, useApi } from '../../../lib/hooks';
import { label, num } from '../../../lib/format';
import { Badge, Btn, Empty, ErrorNote, Field, Input, Loading, PageHeader, Panel, Pass, Select, Stagger, Table, useToast } from '../../../components/app/kit';
import { useWorkspace } from '../../../components/app/workspace';

const KEYS = ['mol_weight', 'logp', 'tpsa', 'hbd', 'hba', 'rotatable_bonds', 'qed_exact', 'sa_score', 'ring_count', 'aromatic_rings', 'fraction_csp3', 'heavy_atoms', 'formal_charge', 'lipinski_violations', 'pains_alerts', 'brenk_alerts'];
const OPS = { lt: '<', lte: '≤', gt: '>', gte: '≥', range: 'between' };
const blank = () => ({ property_key: 'mol_weight', kind: 'hard', operator: 'lt', value_min: '', value_max: '', weight: 1, direction: '' });

function ruleText(r) {
  if (r.operator === 'range') return `${r.value_min} – ${r.value_max}`;
  return `${OPS[r.operator]} ${r.operator === 'lt' || r.operator === 'lte' ? r.value_max : r.value_min}`;
}

export default function ConstraintsPage() {
  const toast = useToast();
  const { projectId, project } = useWorkspace();
  const presets = useApi('/constraints/presets', [projectId], { query: { project_id: projectId || undefined } });
  const [name, setName] = useState('');
  const [scope, setScope] = useState('project');
  const [rules, setRules] = useState([blank()]);
  const [evalId, setEvalId] = useState('');
  const [values, setValues] = useState({});
  const [result, setResult] = useState(null);

  const setRule = (i, patch) => setRules((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const body = () => ({
    project_id: scope === 'project' && projectId ? projectId : null,
    name: name.trim() || null,
    rules: rules.map((r) => ({
      property_key: r.property_key,
      kind: r.kind,
      operator: r.operator,
      value_min: r.value_min === '' ? null : Number(r.value_min),
      value_max: r.value_max === '' ? null : Number(r.value_max),
      weight: Number(r.weight) || 1,
      direction: r.kind === 'soft' && r.direction ? r.direction : null,
    })),
  });
  const [create, createState] = useAction(() => api('/constraints', { method: 'POST', body: body() }), {
    onSuccess: (cs) => {
      toast(`Constraint set “${cs.name}” saved (${cs.rules} rules)`);
      setName('');
      setRules([blank()]);
      presets.reload();
    },
  });
  const selected = presets.data?.find((p) => p.id === evalId);
  const [evaluate, evalState] = useAction(
    () => api(`/constraints/${evalId}/evaluate`, { method: 'POST', body: { values: Object.fromEntries(Object.entries(values).filter(([, v]) => v !== '').map(([k, v]) => [k, Number(v)])) } }),
    { onSuccess: setResult },
  );

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Research" title="Constraints" description="One reusable definition of what good looks like. The same set drives Predict, Batch Screening and the Generative Studio." />

      <div className="grid gap-6 xl:grid-cols-[1.1fr_1fr]">
        <div className="space-y-6">
          <Panel caption="Library" title="Constraint sets">
            <ErrorNote error={presets.error} onRetry={presets.reload} />
            {presets.loading && !presets.data ? <Loading /> : presets.data?.length === 0 ? (
              <Empty title="No constraint sets yet" body="Create one on the right." />
            ) : (
              <Stagger className="space-y-3" deps={[presets.data?.length]}>
                {presets.data?.map((p) => (
                  <div key={p.id} className="rounded-xl border border-ink/10 p-4">
                    <div className="flex items-center justify-between gap-3">
                      <p className="font-serif text-[1.25rem]">{p.name}</p>
                      <div className="flex items-center gap-2">
                        <Badge>{p.global ? 'preset' : 'project'}</Badge>
                        <Btn size="sm" variant="outline" onClick={() => { setEvalId(p.id); setResult(null); }}>Test it</Btn>
                      </div>
                    </div>
                    <ul className="mt-3 flex flex-wrap gap-2">
                      {p.rules.map((r, i) => (
                        <li key={i} className="rounded-lg border border-ink/10 px-2.5 py-1 text-[12.5px]">
                          <span className="font-medium">{label(r.property_key)}</span> <span className="font-mono text-taupe">{ruleText(r)}</span>
                          <span className="ml-1.5 text-[10px] uppercase tracking-wide text-taupe">{r.kind}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </Stagger>
            )}
          </Panel>

          {selected && (
            <Panel caption="Evaluate" title={`Test “${selected.name}”`} actions={<Btn size="sm" variant="ghost" onClick={() => { setEvalId(''); setResult(null); }}>Close</Btn>}>
              <p className="mb-4 text-[14px] text-taupe">Enter values to see each rule’s actual value against its limit. No model is called.</p>
              <div className="grid gap-4 sm:grid-cols-2">
                {[...new Set(selected.rules.map((r) => r.property_key))].map((k) => (
                  <Field key={k} label={label(k)}><Input type="number" step="any" value={values[k] ?? ''} onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))} /></Field>
                ))}
              </div>
              <div className="mt-5"><Btn loading={evalState.loading} onClick={evaluate}>Evaluate</Btn></div>
              <div className="mt-4"><ErrorNote error={evalState.error} /></div>
              {result && (
                <div className="mt-5 space-y-3 border-t border-ink/10 pt-5">
                  <Pass ok={result.passed_hard}>{result.explanation}</Pass>
                  {result.soft_score != null && <p className="text-[13px] text-taupe">Soft score {Math.round(result.soft_score * 100)}%</p>}
                  <Table rows={result.results} rowKey={(r) => r.property} columns={[
                    { key: 'property', label: 'Property', render: (r) => label(r.property) },
                    { key: 'limit', label: 'Limit', render: (r) => <span className="font-mono">{r.limit}</span> },
                    { key: 'actual', label: 'Actual', render: (r) => <span className="font-mono">{num(r.actual)}</span> },
                    { key: 'ok', label: '', render: (r) => <Pass ok={r.passed}>{r.kind}</Pass> },
                  ]} />
                </div>
              )}
            </Panel>
          )}
        </div>

        <Panel caption="New" title="Build a constraint set" className="h-fit">
          <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); create(); }}>
            <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Oral CNS candidates" /></Field>
            <Field label="Available to">
              <Select value={scope} onChange={(e) => setScope(e.target.value)}>
                <option value="project">{project ? `This project: ${project.name}` : 'This project'}</option>
                <option value="global">Everything I do</option>
              </Select>
            </Field>
            <div className="space-y-3">
              {rules.map((r, i) => (
                <div key={i} className="rounded-xl border border-ink/10 bg-paper/50 p-3">
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Select value={r.property_key} onChange={(e) => setRule(i, { property_key: e.target.value })} className="col-span-2 py-2 text-[13px]">
                      {KEYS.map((k) => <option key={k} value={k}>{label(k)}</option>)}
                    </Select>
                    <Select value={r.kind} onChange={(e) => setRule(i, { kind: e.target.value })} className="py-2 text-[13px]"><option value="hard">hard</option><option value="soft">soft</option></Select>
                    <Select value={r.operator} onChange={(e) => setRule(i, { operator: e.target.value })} className="py-2 text-[13px]">
                      {Object.entries(OPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </Select>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {(r.operator === 'range' || r.operator === 'gt' || r.operator === 'gte') && <Input type="number" step="any" placeholder="min" value={r.value_min} onChange={(e) => setRule(i, { value_min: e.target.value })} className="py-2 text-[13px]" />}
                    {(r.operator === 'range' || r.operator === 'lt' || r.operator === 'lte') && <Input type="number" step="any" placeholder="max" value={r.value_max} onChange={(e) => setRule(i, { value_max: e.target.value })} className="py-2 text-[13px]" />}
                    {r.kind === 'soft' && <Input type="number" step="any" min="0" placeholder="weight" value={r.weight} onChange={(e) => setRule(i, { weight: e.target.value })} className="py-2 text-[13px]" />}
                    {r.kind === 'soft' && <Select value={r.direction} onChange={(e) => setRule(i, { direction: e.target.value })} className="py-2 text-[13px]"><option value="">no direction</option><option value="minimize">minimize</option><option value="maximize">maximize</option></Select>}
                    <Btn size="sm" variant="ghost" onClick={() => setRules((rs) => (rs.length > 1 ? rs.filter((_, j) => j !== i) : rs))} className="ml-auto">Remove</Btn>
                  </div>
                </div>
              ))}
            </div>
            <Btn size="sm" variant="outline" onClick={() => setRules((rs) => [...rs, blank()])}>Add rule</Btn>
            <ErrorNote error={createState.error} />
            <Btn type="submit" loading={createState.loading} className="w-full">Save constraint set</Btn>
          </form>
        </Panel>
      </div>
    </div>
  );
}
