'use client';

import { assetUrl } from '../../../lib/api';
import { Btn, Notice, useToast } from '../../app/kit';

/** The one time a key is visible, with a call you can paste straight into a terminal. */
export function NewKey({ created, onClose }) {
  const toast = useToast();
  const example = `curl -H "X-API-Key: ${created.key}" ${assetUrl(created.project_id ? `/projects/${created.project_id}` : '/projects')}`;
  const copy = (text, what) => navigator.clipboard?.writeText(text).then(() => toast(`${what} copied`));
  return (
    <Notice tone="warn" title="Copy it now. You will not see it again.">
      <span className="block break-all font-mono text-[12.5px] text-ink">{created.key}</span>
      <span className="mt-3 block break-all rounded-lg bg-sand/70 p-3 font-mono text-[11.5px] text-ink">{example}</span>
      <span className="mt-3 flex flex-wrap gap-2">
        <Btn size="sm" onClick={() => copy(created.key, 'Key')}>Copy key</Btn>
        <Btn size="sm" variant="outline" onClick={() => copy(example, 'Example')}>Copy example</Btn>
        <Btn size="sm" variant="ghost" onClick={onClose}>I have saved it</Btn>
      </span>
    </Notice>
  );
}
