# HQNN Drug Discovery Platform

**Quantum-enhanced molecular property prediction and de novo design, in one web platform.**

Draw or paste a molecule and get a full drug profile in seconds: toxicity, solubility, bioactivity, drug-likeness, binding affinity and 100+ ADMET endpoints, each with a confidence score and an atom-level explanation. Every prediction can be made by a Hybrid Quantum Neural Network (HQNN), a classical model, or both side by side. From there you can generate better molecules, dock them into a protein, render them in 3D, and ask an AI copilot to explain any number on the screen.

> **Status:** design complete (this document). Implementation follows the build phases in §9.

---

## Contents

1. [What the platform does](#1-what-the-platform-does)
2. [Property coverage](#2-property-coverage)
3. [User flow](#3-user-flow)
4. [System design](#4-system-design)
5. [Data model](#5-data-model)
6. [API and realtime events](#6-api-and-realtime-events)
7. [Tech stack](#7-tech-stack)
8. [Repository layout](#8-repository-layout)
9. [Build phases](#9-build-phases)
10. [Known limits](#10-known-limits)

---

## 1. What the platform does

### Research core: the HQNN
The project answers one question: **can a Hybrid Quantum Neural Network predict drug properties as well as classical models, and at what cost?** The HQNN takes RDKit molecular features, encodes them into an 8-qubit variational circuit through a quantum feature map, and feeds the measured qubits into multi-task heads. The five assigned properties (toxicity, solubility, bioactivity, drug-likeness, binding affinity) form the formal benchmark set. The same shared quantum layer also powers 47 learned endpoints across six property families.

### Product features

**Predict a molecule**
- Draw (Ketcher), paste SMILES, search by drug name (PubChem), or upload a file
- Structure check and clean-up; bad input gets a fix hint instead of an error
- Model choice: Quantum, Classical, or Both side by side
- Molecule Report: scorecard and radar chart, BOILED-Egg plot, drug-likeness rules, 100+ properties, confidence on every value, atom heatmap showing which atoms drive a prediction, nearest approved drugs, interactive 3D viewer

**Batch screening**
- Upload CSV or SDF and screen thousands of molecules as a background job with live progress
- Sort, filter and ap