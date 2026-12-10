'use client';

import { useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { Panel, cx } from '../app/kit';
import { JobCard } from '../app/common';
import { ResultsPanel } from '../project/results/ResultsPanel';
import { Candidates } from './Candidates';
import { GoalForm } from './GoalForm';

const STEPS = [['Goal', 'Say what a good molecule must satisfy.'], ['Generate', 'Candidates are made and scored, round by round.'], ['Shortlist', 'Keep the ones worth pursuing.'], ['Check', 'Predict, dock and ask if they can be made.']];

export function Generate({ project }) {
  const params = useSearchParams();
  const [run, setRun] = useState(() => (params.get('run') ? { run_id: params.get('run'), job_id: params.get('job') } : null));
  const [tick, setTick] = useState(0);
  const step = !run ? 0 : tick === 0 ? 1 : 2;
  return (
    <div className="space-y-6">
      <ol className="grid gap-2 sm:grid-cols-4">
        {STEPS.map(([name, hint], i) => (
          <li key={name} className={cx('rounded-xl border p-3', i === step ? 'border-ink' : 'border-ink/10')}>
            <p className="text-[13px] font-medium"><span className="mr-2 font-mono text-[11px] text-taupe">{i + 1}</span>{name}</p>
            <p className="mt-1 text-[12px] text-taupe">{hint}</p>
          </li>
        ))}
      </ol>
      <div className="grid items-start gap-6 xl:grid-cols-[400px_minmax(0,1fr)]">
        <GoalForm project={project} onStarted={(r) => { setRun(r); setTick(0); }} />
        <div className="space-y-6">
          {run?.job_id && <JobCard jobId={run.job_id} title="Generation" showResult={false} onDone={() => setTick((t) => t + 1)} />}
          {run ? <Candidates runId={run.run_id} jobId={run.job_id} project={project} tick={tick} /> : <Panel title="Candidates appear here"><p className="text-[14px] text-taupe">Set the goal and press Generate, or reopen an earlier run below.</p></Panel>}
        </div>
      </div>
      <ResultsPanel projectId={project.id} fixedKind="generation" title="Past runs" refresh={tick + (run ? 1 : 0)} empty="Every generation run is kept here for the whole project." />
    </div>
  );
}
