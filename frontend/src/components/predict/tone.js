export const TONE = {
  good: 'border-emerald-700/30 bg-emerald-50 text-emerald-900',
  bad: 'border-rose-700/30 bg-rose-50 text-rose-900',
  unsure: 'border-amber-700/30 bg-amber-50 text-amber-900',
  neutral: 'border-ink/15 text-ink',
};

export const LEVEL = {
  good: { box: TONE.good, word: 'Looks good' },
  mixed: { box: TONE.unsure, word: 'Mixed' },
  concern: { box: TONE.bad, word: 'Concern' },
  uncertain: { box: TONE.neutral, word: 'Uncertain' },
};
