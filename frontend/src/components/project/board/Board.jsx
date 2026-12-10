'use client';

import { useCallback, useState } from 'react';
import { api } from '../../../lib/api';
import { useApi } from '../../../lib/hooks';
import { Btn, ErrorNote, Loading, cx, useToast } from '../../app/kit';
import { AddMolecule } from './AddMolecule';
import { MoleculeCard } from './MoleculeCard';
import { MoleculeDrawer } from './MoleculeDrawer';
import { STAGE_LABEL } from './stages';

export function Board({ projectId, editable }) {
  const toast = useToast();
  const board = useApi(`/projects/${projectId}/board`, [projectId]);
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState(null);
  const [dragOver, setDragOver] = useState(null);
  const open = openId && board.data ? Object.values(board.data.columns).flat().find((m) => m.molecule_id === openId) : null;
  const close = useCallback(() => setOpenId(null), []);

  const move = async (moleculeId, stage) => {
    try {
      await api(`/projects/${projectId}/molecules/${moleculeId}/stage`, { method: 'PUT', body: { stage } });
      toast(`Moved to ${STAGE_LABEL[stage] || stage}`);
      board.reload();
    } catch (err) {
      toast(err.message, { tone: 'error', title: 'Could not move' });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[14px] text-taupe">Drag a card to move it along, or open it to decide keep or drop.</p>
        {editable && <Btn size="sm" onClick={() => setAdding(true)}>Add molecule</Btn>}
      </div>
      <ErrorNote error={board.error} onRetry={board.reload} />
      {!board.data ? <Loading rows={3} /> : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
          {board.data.stages.map((stage) => (
            <section
              key={stage}
              onDragOver={(e) => { if (editable) { e.preventDefault(); setDragOver(stage); } }}
              onDragLeave={() => setDragOver((s) => (s === stage ? null : s))}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(null);
                const mid = e.dataTransfer.getData('text/molecule');
                if (mid) move(mid, stage);
              }}
              className={cx('flex flex-col rounded-2xl border p-3 transition-colors', dragOver === stage ? 'border-ink bg-sand' : 'border-ink/10 bg-sand/40')}
            >
              <div className="flex items-center justify-between px-2 pb-3 pt-1">
                <p className="caption text-[10.5px]">{STAGE_LABEL[stage] || stage}</p>
                <span className="font-mono text-[11px] text-taupe">{board.data.columns[stage].length}</span>
              </div>
              <div className="flex max-h-[560px] flex-col gap-2 overflow-y-auto">
                {board.data.columns[stage].map((m) => <MoleculeCard key={m.molecule_id} molecule={m} editable={editable} onOpen={setOpenId} />)}
                {board.data.columns[stage].length === 0 && <p className="px-4 py-6 text-center text-[12px] text-stone">Nothing here</p>}
              </div>
            </section>
          ))}
        </div>
      )}
      <AddMolecule open={adding} projectId={projectId} onClose={() => setAdding(false)} onAdded={() => { setAdding(false); board.reload(); }} />
      <MoleculeDrawer molecule={open} projectId={projectId} stages={board.data?.stages || []} editable={editable} onClose={close} onMove={move} onDecided={() => board.reload()} />
    </div>
  );
}
