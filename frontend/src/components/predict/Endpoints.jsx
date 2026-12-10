'use client';

import { useState } from 'react';
import { label, num } from '../../lib/format';
import { Panel } from '../app/kit';
import { TONE } from './tone';

const SHOWN = 6;

const answer = (v) => (v.reading ? v.reading : `${num(v.value)}${v.unit ? ` ${v.unit}` : ''}`);

function Row({ k, v, other }) {
  const second = [
    v.classical && `classical twin ${num(v.classical.value)}`,
    other && `${other.name}: ${answer(other.entry)}`,
  ].filter(Boolean);
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5">
      <span className="min-w-0 text-[13.5px] text-ink/75">{v.name || label(k)}</span>
      <span className="flex flex-wrap items-center justify-end gap-2">
        <span className={`rounded-full border px-2.5 py-0.5 text-[12.5px] ${TONE[v.tone] || TONE.neutral}`}>{answer(v)}</span>
        {v.kind === 'classification' && <span className="w-10 text-right font-mono text-[11px] text-taupe" title="Model probability">{Math.round(v.value * 100)}%</span>}
        <span className="w-24 text-right text-[11px] text-taupe">{v.confidence_label} confidence</span>
      </span>
      {second.length > 0 && <span className="w-full text-right font-mono text-[11px] text-taupe">{second.join(' · ')}</span>}
    </li>
  );
}

function Section({ section, predictions, compare }) {
  const [all, setAll] = useState(false);
  const keys = all ? section.keys : section.keys.slice(0, Math.max(SHOWN, section.concerns));
  return (
    <Panel title={section.title} caption={section.concerns ? `${section.concerns} to look at` : 'Nothing flagged'}>
      <ul className="-my-2 divide-y divide-ink/5">
        {keys.map((k) => <Row key={k} k={k} v={predictions[k]} other={compare?.predictions?.[k] && { name: compare.model_name, entry: compare.predictions[k] }} />)}
      </ul>
      {section.keys.length > keys.length && <button type="button" onClick={() => setAll(true)} className="caption mt-4 text-[10px] underline underline-offset-4">Show all {section.keys.length}</button>}
    </Panel>
  );
}

/** Predictions grouped by the question they answer, with the worrying ones first. */
export function Endpoints({ report, compare }) {
  if (!report.sections?.length) {
    return <Panel title="No model predictions"><p className="text-[14px] text-taupe">No trained model is serving predictions, so this report shows exact calculated values only (see Details).</p></Panel>;
  }
  return (
    <div className="grid items-start gap-6 xl:grid-cols-2">
      {report.sections.map((s) => <Section key={s.id} section={s} predictions={report.predictions} compare={compare} />)}
    </div>
  );
}
