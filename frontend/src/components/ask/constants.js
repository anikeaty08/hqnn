// What each tool is called in the Thinking tree. Unknown tools fall back to their name, humanised.
export const TOOL_NAMES = {
  predict_properties: 'Predicting properties',
  lookup_pubchem: 'Searching PubChem',
  search_literature: 'Searching literature',
  search_web: 'Searching the web',
  similar_drugs: 'Finding similar drugs',
  explain_atoms: 'Explaining the prediction',
  compare_molecules: 'Comparing molecules',
  filter_results: 'Filtering results',
  get_project_overview: 'Reading the project',
  query_results: 'Ranking project molecules',
  get_job_result: 'Reading a job result',
  search_project_knowledge: 'Searching project documents',
  compute_descriptors: 'Computing exact properties',
  check_constraints: 'Checking constraints',
  standardize_molecule: 'Cleaning the structure',
  substructure_search: 'Searching substructures',
  similarity_search: 'Finding similar molecules',
  chembl_bioactivity: 'Searching ChEMBL',
  uniprot_target: 'Looking up the target (UniProt)',
  pdb_structures: 'Finding structures (PDB)',
  pubmed_search: 'Searching PubMed',
  get_model_card: 'Reading the model card',
  compare_quantum_classical: 'Comparing quantum and classical',
  update_plan: 'Updating the plan',
};

export const SUGGESTIONS = [
  'What is the LogP of aspirin and is it drug-like?',
  'Compare caffeine and theobromine for blood-brain barrier penetration.',
  'What does the literature say about hERG liability in CNS drugs?',
  'Why would a molecule fail Lipinski’s rule of five?',
];
