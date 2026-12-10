"""The seven steps, with the ids the project Path uses (services/workspace/journey.py)."""

STEPS = (
    ("goal", "Set the goal"),
    ("add", "Add molecules"),
    ("check", "Check them"),
    ("shortlist", "Shortlist"),
    ("dock", "Dock"),
    ("make", "Can it be made?"),
    ("decide", "Decide"),
)
IDS = tuple(s for s, _ in STEPS)
TITLES = dict(STEPS)

SHORTLIST_SIZE = 8
DOCK_SIZE = 5
ROUTE_SIZE = 2
KEEP_SIZE = 3
MIN_LEAD_MW = 250  # shortlist from molecules at least this heavy when there are enough of them
JOB_WAIT_S = 1800  # a job that has not ended in this long is given up on


def canon(smiles: str) -> str:
    """One spelling per molecule, so the screening rows, the docking rows and the routes match each other."""
    try:
        from rdkit import Chem

        m = Chem.MolFromSmiles(smiles)
        return Chem.MolToSmiles(m) if m is not None else smiles
    except Exception:  # noqa: BLE001
        return smiles


def has_acid(smiles: str) -> bool:
    """A carboxylic acid: charged in the body, so it rarely crosses the blood-brain barrier."""
    try:
        from rdkit import Chem

        m = Chem.MolFromSmiles(smiles)
        return bool(m is not None and m.HasSubstructMatch(Chem.MolFromSmarts("[CX3](=O)[OX2H1,OX1-]")))
    except Exception:  # noqa: BLE001
        return False


def wants_brain(params: dict) -> bool:
    """A goal that needs the molecule to reach the brain (CNS constraints, or the goal says brain, CNS, Alzheimer's...)."""
    text = f"{params.get('constraints') or ''} {params.get('goal') or ''}".lower()
    return any(w in text for w in ("cns", "brain", "blood-brain", "bbb", "alzheimer", "neuro", "parkinson"))


def new_state(params: dict) -> dict:
    return {"params": params, "steps": {i: {"status": "pending", "note": None} for i in IDS}, "data": {}}
