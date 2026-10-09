export const PROPERTY_LABELS = {
  mol_weight: 'Molecular weight',
  logp: 'LogP',
  logd: 'LogD',
  tpsa: 'TPSA',
  hbd: 'H-bond donors',
  hba: 'H-bond acceptors',
  rotatable_bonds: 'Rotatable bonds',
  molar_refractivity: 'Molar refractivity',
  ring_count: 'Rings',
  aromatic_rings: 'Aromatic rings',
  formal_charge: 'Formal charge',
  fraction_csp3: 'Fraction Csp3',
  heavy_atoms: 'Heavy atoms',
  h_atoms: 'Hydrogens',
  carbon_atoms: 'Carbons',
  heteroatoms: 'Heteroatoms',
  qed_exact: 'QED',
  sa_score: 'Synthetic accessibility',
  lipinski_violations: 'Lipinski violations',
  pains_alerts: 'PAINS alerts',
  brenk_alerts: 'Brenk alerts',
  lead_likeness: 'Lead-likeness',
};

export const UNITS = { mol_weight: 'Da', tpsa: 'Å²' };

export function label(key) {
  if (!key) return '';
  return PROPERTY_LABELS[key] || key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function num(v, digits) {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (typeof v !== 'number' || Number.isNaN(v)) return String(v);
  if (Number.isInteger(v)) return v.toLocaleString();
  const d = digits ?? (Math.abs(v) >= 100 ? 1 : Math.abs(v) >= 1 ? 2 : 3);
  return v.toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: 0 });
}

export function pct(v) {
  if (v === null || v === undefined) return '—';
  return `${Math.round(v * 100)}%`;
}

export function cents(c) {
  if (c === null || c === undefined) return '—';
  return (c / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD' });
}

export function date(v, { time = true } = {}) {
  if (!v) return '—';
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return String(v);
  return d.toLocaleString(undefined, time ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' });
}

export function ago(v) {
  if (!v) return '—';
  const s = Math.round((Date.now() - new Date(v).getTime()) / 1000);
  if (s < 45) return 'just now';
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  if (d < 30) return `${d} d ago`;
  return date(v, { time: false });
}

export function short(id) {
  return id ? String(id).slice(0, 8) : '—';
}

export function errorText(err) {
  if (!err) return '';
  return err.message || String(err);
}
