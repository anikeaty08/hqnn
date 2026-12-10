'use client';

import { LEVEL } from './tone';

/** The answer first: a headline, what is wrong or right, how far to trust it, and what to do next. */
export function Verdict({ verdict }) {
  const level = LEVEL[verdict.level] || LEVEL.uncertain;
  return (
    <div>
      <span className={`inline-block rounded-full border px-3 py-0.5 text-[12px] ${level.box}`}>{level.word}</span>
      <h2 className="mt-3 font-serif text-[1.9rem] leading-tight">{verdict.headline}</h2>
      {verdict.concerns.length > 0 && <p className="mt-2 text-[14px] text-rose-900">{verdict.concerns.join(' · ')}</p>}
      {verdict.strengths.length > 0 && <p className="mt-1 text-[14px] text-emerald-900">{verdict.strengths.slice(0, 4).join(' · ')}</p>}
      <p className="mt-3 text-[13.5px] text-taupe"><span className="font-medium text-ink">Trust: {verdict.trust.level}.</span> {verdict.trust.reasons.join('. ')}.</p>
      <p className="mt-1 text-[13.5px] text-taupe"><span className="font-medium text-ink">Next:</span> {verdict.next_steps.join(' · ')}</p>
    </div>
  );
}
