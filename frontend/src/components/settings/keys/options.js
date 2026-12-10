export const EXPIRY = [
  { value: '7', label: '7 days' },
  { value: '30', label: '30 days' },
  { value: '90', label: '90 days' },
  { value: 'custom', label: 'Custom' },
  { value: 'never', label: 'Never expires' },
];

export const SCOPES = {
  read: { label: 'Read', hint: 'Look at projects and results. Changes nothing.' },
  run: { label: 'Run', hint: 'Read, plus run predictions and add molecules.' },
  full: { label: 'Full', hint: 'Everything your account can do.' },
};

export const STATUS_TONE = {
  active: 'border-ink/15 text-ink',
  expiring: 'border-amber-700/30 bg-amber-50 text-amber-900',
  expired: 'border-rose-700/30 bg-rose-50 text-rose-900',
  revoked: 'border-ink/15 text-stone line-through',
};

export const STATUS_LABEL = { active: 'Active', expiring: 'Expires soon', expired: 'Expired', revoked: 'Revoked' };
