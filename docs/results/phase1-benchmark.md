# Phase 1 results: HQNN vs classical, five assigned properties

Real data, real runs. Produced by `python -m app.ml.cli benchmark` (see `backend/app/ml/benchmark.py`).

## Conditions (read before quoting any number)

| | |
|---|---|
| Data | MoleculeNet via DeepChem S3: Tox21, ClinTox, BACE, HIV, ESOL, Lipophilicity, FreeSolv, plus RDKit QED computed on the pooled set. Dataset content hash `c0d9da25110a2c1b…`, 53,182 curated molecules |
| Split | Bemis–Murcko scaffold split 80/10/10, **seeded**: the 5 seeds give 5 different splits (and initialisations). No scaffold appears in two splits (asserted) |
| Models | `hqnn` (8 qubits, 2 layers, angle encoding, ring CNOT), `classical_twin` (same encoder/trunk/heads, circuit replaced by a parameter-matched MLP), Random Forest (500 trees), XGBoost |
| Training | single-task (other endpoints masked), 40 epochs max, early stopping patience 8 on validation loss, batch 128, AdamW lr 1e-3 |
| Features | ~217 RDKit descriptors (train-fit scaler) + 2048-bit Morgan |
| Cap | the QED set is capped to a fixed 8,000-molecule subsample (it is 53k and computed, not measured) |
| Hardware | CPU simulator, exact statevector, no noise |

## What was NOT done

- **Chemprop (GNN) was not run**: it is not installed in the environment that produced this table. Re-run with `pip install chemprop`.
- **The 26 TDC datasets were not available** (the host was unreachable from the build sandbox), so the pooled multi-task model over all 47 endpoints was not trained. Only the five benchmark tasks were run, single-task.
- **Hyperparameters were not tuned** for any model. The circuit was fixed at 8 qubits / 2 layers.
- The *Params* column is dominated by the shared classical encoder (~610k); the circuit itself has **48** trainable parameters.
- The "within noise" label in the verdict list is a deliberately loose rule (difference within the larger seed-std). It is a screening heuristic, not a significance test: for toxicity it labels 0.749 vs 0.820 "within noise" because the seed spread is large. Read the numbers.

## Results (mean ± std over 5 seeds, test split)

| Property | Task | Model | Primary metric | Params | Train s | Infer ms/1k |
|---|---|---|---|---:|---:|---:|
| toxicity | `tox21_sr_p53` | hqnn | ROC_AUC 0.749 ± 0.078 | 613,863 | 56.8 | 0.21 |
| toxicity | `tox21_sr_p53` | classical_twin | ROC_AUC 0.767 ± 0.068 | 613,857 | 7.9 | 0.01 |
| toxicity | `tox21_sr_p53` | rf | ROC_AUC 0.817 ± 0.062 | 334,924 | 5.4 | 0.44 |
| toxicity | `tox21_sr_p53` | xgboost | ROC_AUC 0.820 ± 0.042 | 11,671 | 4.6 | 0.01 |
| solubility | `solubility_logs` | hqnn | RMSE 0.788 ± 0.061 | 608,743 | 32.1 | 0.37 |
| solubility | `solubility_logs` | classical_twin | RMSE 0.840 ± 0.077 | 608,737 | 3.3 | 0.02 |
| solubility | `solubility_logs` | rf | RMSE 0.872 ± 0.067 | 542,282 | 12.0 | 2.08 |
| solubility | `solubility_logs` | xgboost | RMSE 0.868 ± 0.075 | 9,476 | 1.8 | 0.02 |
| bioactivity | `bace_inhibition` | hqnn | ROC_AUC 0.872 ± 0.031 | 609,511 | 19.7 | 0.33 |
| bioactivity | `bace_inhibition` | classical_twin | ROC_AUC 0.865 ± 0.028 | 609,505 | 3.0 | 0.02 |
| bioactivity | `bace_inhibition` | rf | ROC_AUC 0.878 ± 0.022 | 198,818 | 3.2 | 1.55 |
| bioactivity | `bace_inhibition` | xgboost | ROC_AUC 0.863 ± 0.025 | 3,698 | 0.8 | 0.01 |
| drug_likeness | `qed` | hqnn | RMSE 0.021 ± 0.001 | 613,863 | 272.7 | 0.14 |
| drug_likeness | `qed` | classical_twin | RMSE 0.021 ± 0.001 | 613,857 | 26.3 | 0.01 |
| drug_likeness | `qed` | rf | RMSE 0.001 ± 0.001 | 4,007,308 | 164.1 | 0.34 |
| drug_likeness | `qed` | xgboost | RMSE 0.014 ± 0.004 | 57,306 | 60.4 | 0.02 |
| binding_affinity | `bace_pic50` | hqnn | RMSE 0.765 ± 0.079 | 609,511 | 125.3 | 2.73 |
| binding_affinity | `bace_pic50` | classical_twin | RMSE 0.780 ± 0.101 | 609,505 | 9.9 | 0.11 |
| binding_affinity | `bace_pic50` | rf | RMSE 0.849 ± 0.063 | 703,374 | 27.6 | 1.48 |
| binding_affinity | `bace_pic50` | xgboost | RMSE 0.812 ± 0.092 | 13,067 | 3.2 | 0.01 |

- toxicity: HQNN within noise of classical_twin (roc_auc 0.749 ± 0.078 vs 0.767 ± 0.068; 613,863 vs 613,857 params)
- toxicity: HQNN within noise of rf (roc_auc 0.749 ± 0.078 vs 0.817 ± 0.062; 613,863 vs 334,924 params)
- toxicity: HQNN within noise of xgboost (roc_auc 0.749 ± 0.078 vs 0.820 ± 0.042; 613,863 vs 11,671 params)
- solubility: HQNN within noise of classical_twin (rmse 0.788 ± 0.061 vs 0.840 ± 0.077; 608,743 vs 608,737 params)
- solubility: HQNN beats rf (rmse 0.788 ± 0.061 vs 0.872 ± 0.067; 608,743 vs 542,282 params)
- solubility: HQNN beats xgboost (rmse 0.788 ± 0.061 vs 0.868 ± 0.075; 608,743 vs 9,476 params)
- bioactivity: HQNN within noise of classical_twin (roc_auc 0.872 ± 0.031 vs 0.865 ± 0.028; 609,511 vs 609,505 params)
- bioactivity: HQNN within noise of rf (roc_auc 0.872 ± 0.031 vs 0.878 ± 0.022; 609,511 vs 198,818 params)
- bioactivity: HQNN within noise of xgboost (roc_auc 0.872 ± 0.031 vs 0.863 ± 0.025; 609,511 vs 3,698 params)
- drug_likeness: HQNN within noise of classical_twin (rmse 0.021 ± 0.001 vs 0.021 ± 0.001; 613,863 vs 613,857 params)
- drug_likeness: HQNN trails rf (rmse 0.021 ± 0.001 vs 0.001 ± 0.001; 613,863 vs 4,007,308 params)
- drug_likeness: HQNN trails xgboost (rmse 0.021 ± 0.001 vs 0.014 ± 0.004; 613,863 vs 57,306 params)
- binding_affinity: HQNN within noise of classical_twin (rmse 0.765 ± 0.079 vs 0.780 ± 0.101; 609,511 vs 609,505 params)
- binding_affinity: HQNN beats rf (rmse 0.765 ± 0.079 vs 0.849 ± 0.063; 609,511 vs 703,374 params)
- binding_affinity: HQNN within noise of xgboost (rmse 0.765 ± 0.079 vs 0.812 ± 0.092; 609,511 vs 13,067 params)


## Honest reading

- **HQNN ≈ its classical twin on every property** (differences are inside the seed spread). The circuit does not hurt and does not clearly help at this scale.
- **Tree models beat both neural models on toxicity** (ROC-AUC ≈ 0.82 vs ≈ 0.75) and on QED, where Random Forest is near-exact (QED is a deterministic function of descriptors it is given).
- **The neural models are ahead on solubility and BACE pIC50 regression** (RMSE 0.79 / 0.77 vs 0.87 / 0.81–0.85), HQNN and classical twin alike. That is an advantage of the shared multi-layer encoder, not of the quantum circuit.
- The quantum model costs ~7–10× the training time of its classical twin (simulation).
- This matches the design's expectation (`docs/design/hqnn.md`): the HQNN is not expected to beat XGBoost or a GNN on raw accuracy, and here it does not. The parameter-efficiency, small-data and noise experiments (`app.ml.experiments`, `notebooks/04_ablations.ipynb`) are the places a quantum advantage could still show; they have **not** been run on real data yet.
