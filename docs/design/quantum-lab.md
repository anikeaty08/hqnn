# Quantum Lab

The research and development side of the platform: build and run quantum ML experiments, always next to a classical baseline, and promote the result into production only if it earns it.

Diagram: [`quantum-lab.png`](../diagrams/quantum-lab.png).

```mermaid
flowchart TD
    A[Choose dataset] --> B[Choose target property]
    B --> C[Configure circuit: feature map, qubits, layers, entanglement]
    C --> D[Preview the rendered circuit]
    D --> E[Choose backend: simulator, noisy simulator, real hardware]
    E -->|real hardware| F[Cost + runtime estimate, confirm]
    E -->|simulator| G[Background training job]
    F --> G
    G --> H[Live loss curve]
    H --> I[Results: quantum vs classical baseline]
    I --> J[Ask AI]
    I --> K[Promote model]
```

## Circuit configuration, not a circuit editor

A freeform, drag-and-drop gate composer (an IBM Quantum Composer–style tool) is a serious piece of software in its own right and out of scope for one developer. Instead: the user picks parameters in a form — feature map (angle, ZZ, IQP, data re-uploading), qubit count, layer count, entanglement pattern — and the system **renders a read-only circuit diagram** from those choices for the preview step. Same payoff, "see the circuit before you run it," at a fraction of the build cost.

## A training run is not automatically a model

Most experiments are exploratory and never get promoted. The lab notebook (every run, its config, its result) is a different thing from the model registry (the small number of versions actually used for predictions):

```sql
training_runs(id, job_id FK UNIQUE, dataset_id FK, property_key FK,
               feature_map, qubits, layers, entanglement,
               backend,          -- simulator | noisy_simulator | real_hardware
               sweep_id FK NULL, sweep_point_index,
               seed, promoted_model_id FK NULL)
```

`training_runs` follows the same pattern as `generation_runs` and `docking_runs`: a 1:1 detail table under the `jobs` supertype (see [data-model.md § 3](data-model.md#3-jobs-is-a-supertype)). `promoted_model_id` is set only when a run is promoted; most rows never get one.

## Sweeps — how the ablation studies actually get produced

`hqnn.md` commits to feature-map ablations, qubit/depth sweeps, a small-data regime and noise tests. Launching those one run at a time — by hand, for every seed — is exactly the kind of manual tedium that means they never actually get done. A sweep fans out into child runs automatically:

```sql
experiment_sweeps(id, project_id, varying_param, seeds_per_point, created_by)
sweep_points(id, sweep_id FK, point_index, param_value)
```

Pick a parameter to vary (qubits, feature map, training-set fraction, noise model), a range, and a seed count; the Lab creates one `training_run` per point per seed, runs them as a batch of jobs, and plots them together. Each of the five experiments in `hqnn.md` is one sweep:

| Experiment | Varying parameter |
|---|---|
| Feature-map ablation | `feature_map` |
| Qubits and depth | `qubits`, `layers` |
| Small-data regime | training fraction (5% → 100%) |
| Noise | `backend` (noise-free, noisy simulator, real device) |
| Gradient variance | `layers`, tracked per training step |

## Backend and cost

| Backend | Confirmation needed | Cost |
|---|---|---|
| Simulator | No | Compute time only |
| Noisy simulator | No | More compute time |
| Real hardware | **Yes** | Queue time + per-shot cost on Amazon Braket |

Real-hardware runs reuse the exact same costed-action pattern as Agentic Discovery's approval gates ([ai-agents.md § 3](ai-agents.md#3-approval-gates)) rather than a second, bespoke confirmation flow: show the estimate, require an explicit click, record who approved it.

## Live training

The `job.progress` payload for a training job carries `{ epoch, total_epochs, train_loss, val_loss }`, not just a percentage, so the Lab can draw a live loss curve while the job runs rather than a bar that means nothing until it finishes.

## Results — two templates

| Task type | Shown as |
|---|---|
| Classification (toxicity, bioactivity) | ROC-AUC, confusion matrix, ROC curve |
| Regression (solubility, drug-likeness, binding affinity) | RMSE, R², predicted-vs-actual scatter |

Every result also shows circuit information — depth, gate count, parameter count — which is what makes the parameter-efficiency framing in `hqnn.md` concrete rather than a claim with nothing behind it. **The classical baseline is always shown alongside, automatically** — the Lab trains both from one "Run experiment" action, never leaving it to the user to remember to also run the comparison.

## Ask AI

Experiments and models are valid Ask AI subjects (extending the subject kinds in [ai-agents.md](ai-agents.md)): "explain this loss curve," "why did the quantum model perform differently here," "explain this circuit," "what should I try next." These are read-only — the AI can suggest a next experiment, never launch one itself.

## Promotion

A run's model is promoted to `production` only if it beats the current production model on the validation split for its tasks ([hqnn.md § Promotion](hqnn.md#promotion-to-production)). The UI enforces this rather than offering a bare "Promote" button: if the candidate is worse, the user sees why and must explicitly override, rather than silently being allowed to regress production.

## Agentic Discovery

`start_training` generalises the earlier `run_quantum_hardware` tool to cover every backend, not only real hardware — Discovery can launch a simulator sweep as one step of a larger goal ("find the best qubit count for toxicity prediction"), and the approval gate fires specifically when the chosen backend is `real_hardware`.
