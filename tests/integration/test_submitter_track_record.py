"""
StudioNet integration test for the worked SubmitterTrackRecord example.
Direct mode cannot reach `entry_outcome` or `win_count_for` at all - both
call `gl.get_contract_at(...)` against a second, independently-deployed
SpecComplianceBounty instance, and gltest-direct 0.29.2 does not support
live cross-contract calls between two direct_deploy()ed instances in the
same process (see the module docstring in examples/submitter_track_record.py
and tests/direct/test_submitter_track_record.py for the full explanation).
This is the one place that path is actually exercised: a real submission is
judged by the primitive on real consensus, a pointer to it is registered on
the board, and the board's own read is proven to reflect the primitive's
real, live verdict rather than a cached or asserted one.

Run with:
    gltest tests/integration/test_submitter_track_record.py -v -s --network studionet
"""
from pathlib import Path

from gltest import get_contract_factory, get_default_account, create_accounts
from gltest.assertions import tx_execution_failed
from gltest.contracts.contract_factory import ContractFactory

WAIT = dict(wait_interval=8000, wait_retries=60)

SPEC = (
    "solve(x) must return an empty list whenever the input list x is empty, "
    "and must return the input list unchanged whenever it is non-empty."
)
INPUTS = '["[]", "[1, 2, 3]", "[5]"]'
CORRECT_CODE = "def solve(x):\n    return x\n"
WRONG_CODE = "def solve(x):\n    return [999]\n"


def test_track_record_reflects_the_primitives_real_live_verdict():
    owner = get_default_account()
    poster, submitter = create_accounts(2)

    bounty_factory = get_contract_factory("SpecComplianceBounty")
    bounty = bounty_factory.deploy(account=owner, **WAIT)
    print(f"\n[deploy] SpecComplianceBounty at {bounty.address}")

    example_path = (
        Path(__file__).resolve().parents[2] / "examples" / "submitter_track_record.py"
    )
    board_factory = ContractFactory.from_file_path(example_path)
    board = board_factory.deploy(account=owner, **WAIT)
    print(f"[deploy] SubmitterTrackRecord at {board.address}")

    # --- a real case, judged MET on real consensus ------------------------
    print("\n[write] post_case(#1) value=100 as poster")
    r = bounty.connect(poster).post_case(args=[SPEC, INPUTS]).transact(value=100, **WAIT)
    assert not tx_execution_failed(r), r
    case_id1 = 1

    print("[write] submit_and_judge(1, CORRECT_CODE) - real sandbox + real consensus round...")
    r = bounty.connect(submitter).submit_and_judge(args=[case_id1, CORRECT_CODE]).transact(**WAIT)
    assert not tx_execution_failed(r), r
    sub1 = bounty.get_submission(args=[case_id1, 0]).call()
    print("  primitive's own verdict:", sub1["verdict"])

    # --- a second real case, judged with clearly wrong code ----------------
    print("\n[write] post_case(#2) value=100 as poster")
    r = bounty.connect(poster).post_case(args=[SPEC, INPUTS]).transact(value=100, **WAIT)
    assert not tx_execution_failed(r), r
    case_id2 = 2

    print("[write] submit_and_judge(2, WRONG_CODE) - real sandbox + real consensus round...")
    r = bounty.connect(submitter).submit_and_judge(args=[case_id2, WRONG_CODE]).transact(**WAIT)
    assert not tx_execution_failed(r), r
    sub2 = bounty.get_submission(args=[case_id2, 0]).call()
    print("  primitive's own verdict:", sub2["verdict"])

    # --- register both pointers on the board, permissionlessly, as a stranger
    print("\n[write] register_attempt(1) and (2) on the board, as poster (not the submitter)")
    r = board.connect(poster).register_attempt(
        args=[bounty.address, case_id1, 0, submitter.address]
    ).transact(**WAIT)
    assert not tx_execution_failed(r), r
    entry1 = 0

    r = board.connect(poster).register_attempt(
        args=[bounty.address, case_id2, 0, submitter.address]
    ).transact(**WAIT)
    assert not tx_execution_failed(r), r
    entry2 = 1

    # --- the board's read must match the primitive's real, live verdict ----
    outcome1 = board.entry_outcome(args=[entry1]).call()
    outcome2 = board.entry_outcome(args=[entry2]).call()
    print("[view] entry_outcome(0):", outcome1)
    print("[view] entry_outcome(1):", outcome2)
    assert outcome1["verdict"] == sub1["verdict"]
    assert outcome1["is_win"] == (sub1["verdict"] == "MET")
    assert outcome2["verdict"] == sub2["verdict"]
    assert outcome2["is_win"] == (sub2["verdict"] == "MET")

    expected_wins = int(sub1["verdict"] == "MET") + int(sub2["verdict"] == "MET")
    wins = int(board.win_count_for(args=[submitter.address]).call())
    print("[view] win_count_for(submitter):", wins, "expected:", expected_wins)
    assert wins == expected_wins

    # --- a pointer to a real bounty_address but a submission that never
    # happened must resolve to a non-win, never a false win ------------------
    print("\n[write] register_attempt pointing at submission_index=5 (never judged)")
    r = board.connect(poster).register_attempt(
        args=[bounty.address, case_id1, 5, submitter.address]
    ).transact(**WAIT)
    assert not tx_execution_failed(r), r
    entry3 = 2
    outcome3 = board.entry_outcome(args=[entry3]).call()
    print("[view] entry_outcome(2) (nonexistent submission):", outcome3)
    assert outcome3["is_win"] is False

    print("\nSubmitterTrackRecord full flow complete: real cases, real consensus "
          "verdicts, board reads match the primitive exactly, no forged wins.")
