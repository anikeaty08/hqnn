'use client';

import { useState } from 'react';
import { Btn, Field, Input, Panel, Segmented, Select, Toggle } from '../app/kit';
import { PROPERTIES, SWEEP } from './constants';

const BACKENDS = [{ value: 'simulator', label: 'Simulator' }, { value: 'noisy_simulator', label: 'Noisy' }, { value: 'real_hardware', label: 'Hardware' }];

/** The few choices most people need; circuit knobs are folded under "Advanced". */
export function RunForm({ f, setF, editable, onRun }) {
  const [advanced, setAdvanced] = useState(false);
  const set = (k, numeric = false) => (e) => setF((s) => ({ ...s, [k]: numeric ? Number(e.target.value) : e.target.value }));
  const hardware = f.backend === 'real_hardware';
  return (
    <Panel caption="Configure" title="Experiment" className="h-fit">
      <div className="space-y-4">
        <Field label="Name (optional)"><Input maxLength={120} value={f.name} onChange={set('name')} placeholder="So you can find it again" /></Field>
        <Field label="Property to learn"><Select value={f.property_key} onChange={set('property_key')}>{PROPERTIES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        <Toggle checked={f.focus} onChange={(focus) => setF((s) => ({ ...s, focus }))} label="Learn only this property (much faster)" />
        <p className="text-[12px] text-taupe">{f.focus ? 'Good for comparing quantum with classical. Such a model cannot replace the full one.' : 'Trains every property: slow, and the only kind that can be promoted.'}</p>
        <button type="button" onClick={() => setAdvanced((a) => !a)} className="caption text-[10px] underline underline-offset-4">{advanced ? 'Hide' : 'Show'} advanced settings</button>
        {advanced && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Feature map"><Select value={f.feature_map} onChange={set('feature_map')}>{SWEEP.feature_map.map((x) => <option key={x}>{x}</option>)}</Select></Field>
              <Field label="Entanglement"><Select value={f.entanglement} onChange={set('entanglement')}>{['ring', 'linear', 'none'].map((x) => <option key={x}>{x}</option>)}</Select></Field>
              <Field label={`Qubits · ${f.qubits}`}><input type="range" min="1" max="12" value={f.qubits} onChange={set('qubits', true)} className="w-full accent-ink" /></Field>
              <Field label={`Layers · ${f.layers}`}><input type="range" min="1" max="16" value={f.layers} onChange={set('layers', true)} className="w-full accent-ink" /></Field>
            </div>
            <Field label="Backend"><Segmented value={f.backend} onChange={(backend) => setF((s) => ({ ...s, backend }))} size="sm" options={BACKENDS} /></Field>
            {f.backend === 'noisy_simulator' && <Field label={`Noise · ${f.noise_p}`}><input type="range" min="0" max="0.2" step="0.005" value={f.noise_p} onChange={set('noise_p', true)} className="w-full accent-ink" /></Field>}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Epochs"><Input type="number" min="1" max="300" value={f.epochs} onChange={set('epochs', true)} /></Field>
              <Field label="Ensemble members"><Input type="number" min="1" max="5" value={f.members} onChange={set('members', true)} /></Field>
              <Field label="Training fraction"><Input type="number" min="0.05" max="1" step="0.05" value={f.train_fraction} onChange={set('train_fraction', true)} /></Field>
              <Field label="Seed"><Input type="number" value={f.seed} onChange={set('seed', true)} /></Field>
              {hardware && <Field label="Shots" className="col-span-2"><Input type="number" min="1" max="10000" value={f.shots} onChange={set('shots', true)} /></Field>}
            </div>
          </div>
        )}
        <div className="border-t border-ink/10 pt-4">
          <Btn disabled={!editable} onClick={onRun}>Run experiment</Btn>
          {!editable && <p className="mt-2 text-[12px] text-taupe">You have a viewer role in this project, so you cannot start runs.</p>}
        </div>
      </div>
    </Panel>
  );
}
