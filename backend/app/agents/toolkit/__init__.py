"""The agents' extended toolkit, one module per area. Each tool is a plain async function
`(ctx: AppContext, **args) -> dict`; `tool_impl.safe_call` runs it, records the trace and turns
user-level errors into data the model can read."""

from app.agents.toolkit import chemistry, databases, harness, insight, workspace

IMPLS = {
    # workspace awareness
    "get_project_overview": workspace.get_project_overview,
    "query_results": workspace.query_results,
    "get_job_result": workspace.get_job_result,
    "list_project_molecules": workspace.list_project_molecules,
    "search_project_knowledge": workspace.search_project_knowledge,
    # exact chemistry
    "compute_descriptors": chemistry.compute_descriptors,
    "check_constraints": chemistry.check_constraints,
    "standardize_molecule": chemistry.standardize_molecule,
    "substructure_search": chemistry.substructure_search,
    "similarity_search": chemistry.similarity_search,
    # public science databases
    "chembl_bioactivity": databases.chembl_bioactivity,
    "uniprot_target": databases.uniprot_target,
    "pdb_structures": databases.pdb_structures,
    "pubmed_search": databases.pubmed_search,
    # model insight
    "get_model_card": insight.get_model_card,
    "compare_quantum_classical": insight.compare_quantum_classical,
    # the agent's task list
    "update_plan": harness.update_plan,
}
