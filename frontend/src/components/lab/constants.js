export const PROPERTIES = [
  ['herg', 'hERG blockade'], ['ames', 'AMES mutagenicity'], ['dili', 'Liver injury (DILI)'], ['solubility_logs', 'Aqueous solubility (logS)'],
  ['bace_inhibition', 'BACE-1 inhibition'], ['bace_pic50', 'BACE pIC50'], ['qed', 'QED drug-likeness'], ['davis_affinity', 'Davis kinase affinity'],
  ['kiba_affinity', 'KIBA kinase affinity'], ['bbb', 'Blood-brain barrier'], ['caco2', 'Caco-2 permeability'], ['lipophilicity_logd', 'Lipophilicity (logD)'],
];
export const SWEEP = { feature_map: ['angle', 'zz', 'iqp', 'reupload'], qubits: [2, 4, 6, 8], layers: [1, 2, 3, 4], train_fraction: [0.1, 0.25, 0.5, 1], noise_p: [0, 0.01, 0.05, 0.1], backend: ['simulator', 'noisy_simulator'] };
