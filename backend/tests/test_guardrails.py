

def test_a_plan_that_mentions_a_name_with_a_digit_is_still_a_plan():
    """Seen live: 'BACE1' made the guard think a finding was stated, so a narrated plan became the answer."""
    from app.agents.guardrails import looks_like_plan

    assert looks_like_plan("I need to gather BACE1 biology from UniProt and hERG predictions for aspirin. Let me start with these calls.")
    assert looks_like_plan("Let me check CYP3A4 and Tox21 first.")
    assert not looks_like_plan("BACE1 cleaves APP; the best binder has an IC50 of 0.011 nM.")  # a real number is a finding
