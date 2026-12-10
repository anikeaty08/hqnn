// Ready-made structures, with how the redock check went for each when we tested it.
export const PROTEINS = [
  ['3PTB', 'Trypsin', 'pocket check passes'],
  ['1STP', 'Streptavidin', 'pocket check passes'],
  ['1HSG', 'HIV protease', 'pocket check warns'],
  ['1UYD', 'HSP90', 'pocket check warns'],
];

export const fit = (score) => (score == null ? '—' : score <= -8 ? 'Strong fit' : score <= -6 ? 'Moderate fit' : 'Weak fit');
