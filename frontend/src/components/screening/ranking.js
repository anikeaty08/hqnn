/** Ways to order screened molecules. Each: the value it reads and whether higher is better. */
export const RANKINGS = {
  qed_exact: { label: 'Most drug-like', higher: true },
  herg: { label: 'Lowest heart risk (hERG)', higher: false },
  ames: { label: 'Least likely mutagenic', higher: false },
  dili: { label: 'Lowest liver risk', higher: false },
  solubility_logs: { label: 'Most soluble', higher: true },
};

export function best(rows, key, n) {
  const { higher } = RANKINGS[key];
  return rows
    .filter((r) => typeof r.values?.[key] === 'number')
    .sort((a, b) => (higher ? b.values[key] - a.values[key] : a.values[key] - b.values[key]))
    .slice(0, n);
}
