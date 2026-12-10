# HQNN

The hybrid quantum neural network, what it predicts, and how it is compared against classical models. Diagrams: [`hqnn-model.png`](../diagrams/hqnn-model.png), [`ml-pipeline.png`](../diagrams/ml-pipeline.png).

## Architecture

```
SMILES → RDKit features → classical encoder → 8-qubit circuit → shared trunk → 6 task heads
         (~200 descriptors  (MLP → 8 numbers   (feature map +       (8 → 64)      (47 endpoints)
          + 2048-bit Morgan)  scaled to [0, π])  2–4 variational
                                                 layers, ⟨Z⟩ readout)
```

- **Feature maps compared:** angle encoding, ZZ, IQP, and data re-uploading.
- **Variational layers:** rotations plus a CNOT ring, 2–4 layers, trainable angles.
- **Readout:** ⟨Z⟩ on each qubit gives 8 values in [−1, 1].
- **Framework:** PennyLane inside PyTorch, trained end to end.
- **Gradients:** backpropagation through the statevector simulator (exact; identical to adjoint to ~1e-8, but ~100× faster on a minibatch because PennyLane's adjoint cannot broadcast a batch and re-runs one circuit per sample — measured in `backend/app/ml`). Adjoint stays selectable. Parameter-shift on real hardware and shot-based runs.

## Multi-task heads

The circuit is the expensive part, so it is shared. Adding a head costs a few hundred classical weights, not another quantum model.

| Head | Tasks |
|---|---|
| Toxicity | 19 — Tox21 ×12, ClinTox, hERG, AMES, DILI, LD50, carcinogenicity, skin reaction |
| ADME | 19 — Caco-2, HIA, P-gp, F20%, PAMPA, BBB, PPB, VDss, CYP ×8, clearance ×2, half-life |
| Physicochemical | 3 — solubility (logS), lipophilicity (logD), hydration free energy |
| Bioactivity | 2 — BACE-1 inhibition, HIV replication inhibition |
| Binding affinity | 3 — BACE pIC50, Davis and KIBA kinase affinity |
| Drug-likeness | 1 — QED, checked against the RDKit value |

**Loss:** binary cross-entropy for probabilities, MSE for numbers, masked where a dataset has no label for that task, weighted per head.

## The classical baseline

The baseline keeps the same encoder, trunk and heads, and swaps only the circuit for an MLP with about the same number of parameters. Any difference in results is the circuit's doing, not a difference in everything around it. Random Forest, XGBoost and Chemprop (a GNN) are reported alongside as strong external references.

## Benchmark protocol

The five properties assigned in the brief get the formal study, one representative task each:

| Property | Benchmark task | Metric |
|---|---|---|
| Toxicity | Tox21 SR-p53 | ROC-AUC |
| Solubility | ESOL logS | RMSE, R² |
| Bioactivity | BACE inhibition | ROC-AUC |
| Drug-likeness | QED | RMSE, R² |
| Binding affinity | BACE pIC50 | RMSE, R² |

Rules for every number reported:

- **Scaffold split** (Bemis–Murcko), 80 / 10 / 10. Test molecules have core structures the model never saw. Random splits flatter every model and are not used.
- **Five seeds**, reported as mean ± standard deviation.
- **Also reported:** training time, inference time, parameter count, calibration.
- **Logged in MLflow** with dataset version, split seed, code commit and config, so every number can be rebuilt.

## Experiments

| Experiment | Question |
|---|---|
| Feature-map ablation | Which encoding works best for molecular data? |
| Qubits and depth | Where do accuracy and training cost level off? |
| Small-data regime | Train on 5%, 10%, 25%, 50%, 100% — does the HQNN degrade more gracefully? |
| Noise | Noise-free vs a hardware noise model vs a real device |
| Gradient variance | Do gradients vanish as depth grows (barren plateaus)? |

## Uncertainty

Each prediction carries a confidence from a small deep ensemble (the spread across members). The Molecule Report shows it as a chip and the Generative Studio uses it to avoid rewarding confident nonsense.

## What counts as a good result

The HQNN may well not beat XGBoost or Chemprop on raw accuracy. Quantum machine learning on today's simulators rarely does, and the report will say so plainly if it does not. The comparison is framed around:

- **Parameter efficiency** — accuracy per trainable parameter.
- **The small-data regime** — where expressive, low-parameter models may help.
- **Noise behaviour** — how much accuracy survives on realistic hardware.

## Promotion to production

A newly trained model goes into the registry as `candidate`. It is promoted to `production` only if it beats the current production model on the validation split for its tasks. The inference engine loads the new version without a restart. Old versions stay `archived`, and old predictions keep pointing at the version that produced them.

## Experiments and the lab

The numbers above are what the Quantum Lab produces. Each experiment is a `training_run`, most of which never get promoted — the lab notebook and the model registry are different sizes on purpose. The five experiment types above are not run as one-off manual jobs; they are **sweeps**, which fan out into many `training_runs` across a parameter range and plot them together. This is the actual mechanism that produces the ablation plots, not just a description of what they should show. Full design: [quantum-lab.md](quantum-lab.md).
