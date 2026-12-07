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


def new_state(params: dict) -> dict:
    return {"params": params, "steps": {i: {"status": "pending", "note": None} for i in IDS}, "data": {}}
