// Conversation tree: every message points at the one it answers; an edit is a sibling version.

export const EMPTY = { rows: null, live: null, busy: false, error: null, sel: {} };

export const newId = () =>
  crypto.randomUUID
    ? crypto.randomUUID()
    : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => ((c === 'x' ? Math.random() * 16 : (Math.random() * 4) + 8) | 0).toString(16));

export function childrenOf(rows) {
  const kids = {};
  for (const r of rows || []) (kids[r.parent_id || 'root'] ||= []).push(r);
  for (const k of Object.keys(kids)) kids[k].sort((a, b) => (a.created_at < b.created_at ? -1 : 1));
  return kids;
}

/** The branch being shown: from the root, follow the selected (default: newest) child at each fork. */
export function branch(kids, sel) {
  const out = [];
  const seen = new Set();
  let k = 'root';
  while (kids[k]?.length && !seen.has(k)) {
    seen.add(k);
    const list = kids[k];
    const i = Math.min(sel[k] ?? list.length - 1, list.length - 1);
    out.push({ m: list[i], key: k, i, n: list.length });
    k = list[i].id;
  }
  return out;
}
