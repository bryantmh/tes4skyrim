"""Where a PR's proof goes in its description.

See: docs/reference/daily_triage.md#proof
"""
from tools.misc.pr_proof import with_proof


def test_proof_is_added_once_and_replaced_after():
    """New proof takes the old one's place and leaves the rest of the description alone."""
    first = with_proof("What was wrong.\n", "old")
    assert first.startswith("What was wrong.\n\n") and "## Proof\n\nold" in first
    again = with_proof(first + "\n\nAdded by hand.", "new")
    assert again == first.replace("old", "new") + "\n\nAdded by hand."
