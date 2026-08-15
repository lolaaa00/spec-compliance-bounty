"""
Full-surface StudioNet integration test for SpecComplianceBounty. Drives
every write method reachable within a practical test budget and reads every
view, printing state after each step. Direct mode cannot reach
`submit_and_judge` at all (gl.vm.spawn_sandbox is unsupported by
gltest-direct at the pinned runner -- see tests/direct/test_spec_compliance_
bounty.py's module docstring), so this is the ONLY place the sandboxed
execution -> judgement -> payout pipeline is exercised end to end, against
a real deterministic sandbox run and a real prompt_comparative consensus
round.

Not attempted here: reclaim_expired_case's success path (needs a real
72-hour wait -- its guard and the exact-boundary case are already proven in
direct mode via warp_to) and reclaim_exhausted_case's success path (needs
20 real submit_and_judge rounds, each a real consensus round -- far outside
a practical test budget; its guard is proven in direct mode). Both are
documented as honest limits in the README.

Run with:
    gltest tests/integration/test_full_surface.py -v -s --network studionet
"""
import time

import pytest
from gltest import get_contract_factory, get_default_account, create_accounts
from gltest.assertions import tx_execution_failed

WAIT = dict(wait_interval=8000, wait_retries=60)

SPEC_ALWAYS_EMPTY = (
    "solve(x) must return an empty list whenever the input list x is empty, "
    "and must return the input list unchanged whenever it is non-empty."
)
INPUTS = '["[]", "[1, 2, 3]", "[5]"]'

CORRECT_CODE = "def solve(x):\n    return x\n"
WRONG_CODE = "def solve(x):\n    return [999]\n"


@pytest.fixture(scope="module")
def parties():
    accounts = create_accounts(2)
    return {"owner": get_default_account(), "poster": accounts[0], "submitter": accounts[1]}


@pytest.fixture(scope="module")
def bounty(parties):
    factory = get_contract_factory("SpecComplianceBounty")
    contract = factory.deploy(account=parties["owner"], **WAIT)
    print(f"\n[deploy] SpecComplianceBounty at {contract.address}")
    return contract


def test_full_surface_drives_every_write_and_view(bounty, parties):
    poster = parties["poster"]
    submitter = parties["submitter"]

    print("\n[view] get_open_case_count:", bounty.get_open_case_count().call())
    print("[view] get_case_count:", bounty.get_case_count().call())

    # --- write: post_case (MET-bound case) ------------------------------------
    print(f"\n[write] post_case(spec, inputs) value=1000 as poster")
    r = bounty.connect(poster).post_case(args=[SPEC_ALWAYS_EMPTY, INPUTS]).transact(value=1000, **WAIT)
    assert not tx_execution_failed(r), r
    case_id = 1
    info = bounty.get_case(args=[case_id]).call()
    print("[view] get_case(1):", info)
    assert info["status"] == 0  # CASE_OPEN
    assert info["test_inputs"] == ["[]", "[1, 2, 3]", "[5]"]

    # --- negative: post_case with an already-full-of-junk json -----------------
    print("\n[write] post_case with malformed test_inputs_json - expect refusal")
    bad = bounty.connect(poster).post_case(args=[SPEC_ALWAYS_EMPTY, "not json"]).transact(value=100, **WAIT)
    assert tx_execution_failed(bad), "malformed test_inputs_json must be refused"
    print("  refused as expected")

    # --- write: submit_and_judge with genuinely correct code --------------------
    # real gl.vm.spawn_sandbox run + real prompt_comparative consensus round
    print("\n[write] submit_and_judge(1, CORRECT_CODE) as submitter - real sandbox + real consensus round, may take a minute...")
    t0 = time.time()
    r = bounty.connect(submitter).submit_and_judge(args=[case_id, CORRECT_CODE]).transact(**WAIT)
    print(f"  took {time.time() - t0:.1f}s, status:", r.get("status"))
    assert not tx_execution_failed(r), r

    info = bounty.get_case(args=[case_id]).call()
    sub = bounty.get_submission(args=[case_id, 0]).call()
    print("[view] get_case(1) after submission:", info)
    print("[view] get_submission(1, 0):", sub)
    assert sub["exists"] is True
    assert sub["verdict"] in ("MET", "NOT_MET", "UNCLEAR")
    print(f"  measured verdict={sub['verdict']} confidence={sub['confidence']}")
    # correct code against this exact spec should be judged MET, but the
    # assertion that actually matters for this suite is the state-machine
    # property below: MET *only ever* means the case resolved and paid out
    if sub["verdict"] == "MET":
        assert info["status"] == 1  # CASE_MET
        assert info["winner"].lower() == submitter.address.lower()
        assert int(bounty.get_open_case_count().call()) == 0
    else:
        assert info["status"] == 0  # still CASE_OPEN, not stranded
        print("  (model judged this NOT_MET/UNCLEAR rather than MET on this run -- "
              "case remains OPEN for another submission, exactly as designed)")

    # --- negative: unknown case ids and code validation --------------------
    print("\n[write] submit_and_judge on unknown case_id - expect refusal")
    unknown = bounty.connect(submitter).submit_and_judge(args=[999, CORRECT_CODE]).transact(**WAIT)
    assert tx_execution_failed(unknown), "an unknown case_id must be refused"
    print("  refused as expected")

    # --- write: a second case, judged with clearly wrong code -----------------
    print(f"\n[write] post_case(#2) value=500 as poster")
    r = bounty.connect(poster).post_case(args=[SPEC_ALWAYS_EMPTY, INPUTS]).transact(value=500, **WAIT)
    assert not tx_execution_failed(r), r
    case_id2 = 2

    print("\n[write] submit_and_judge(2, WRONG_CODE) - real sandbox + real consensus round, may take a minute...")
    t0 = time.time()
    r = bounty.connect(submitter).submit_and_judge(args=[case_id2, WRONG_CODE]).transact(**WAIT)
    print(f"  took {time.time() - t0:.1f}s, status:", r.get("status"))
    assert not tx_execution_failed(r), r
    sub2 = bounty.get_submission(args=[case_id2, 0]).call()
    info2 = bounty.get_case(args=[case_id2]).call()
    print("[view] get_submission(2, 0):", sub2)
    print(f"  measured verdict={sub2['verdict']} confidence={sub2['confidence']}")
    assert sub2["verdict"] != "MET", "code that always returns [999] must never be judged MET against this spec"
    assert info2["status"] == 0  # CASE_OPEN, unresolved, refundable
    print("  case remains OPEN, its escrow untouched -- exactly the permissionless-reclaim setup this contract guarantees")

    # --- write: cancel_case (fresh case, no submissions) ------------------------
    print(f"\n[write] post_case(#3) then cancel_case as poster")
    r = bounty.connect(poster).post_case(args=[SPEC_ALWAYS_EMPTY, INPUTS]).transact(value=250, **WAIT)
    assert not tx_execution_failed(r), r
    case_id3 = 3
    r = bounty.connect(poster).cancel_case(args=[case_id3]).transact(**WAIT)
    assert not tx_execution_failed(r), r
    info3 = bounty.get_case(args=[case_id3]).call()
    print("  status:", info3["status"])
    assert info3["status"] == 2  # CASE_CANCELLED

    print("\n[write] cancel_case(#3) again - expect refusal (double-settlement)")
    dup = bounty.connect(poster).cancel_case(args=[case_id3]).transact(**WAIT)
    assert tx_execution_failed(dup), "a settled case must never be cancelled twice"
    print("  refused as expected")

    # --- negative: cancel_case once a submission is recorded -------------------
    print("\n[write] cancel_case on case #2 (has a recorded submission) - expect refusal")
    blocked = bounty.connect(poster).cancel_case(args=[case_id2]).transact(**WAIT)
    assert tx_execution_failed(blocked), "a case with a recorded submission attempt must never be cancellable"
    print("  refused as expected")

    # --- negative: reclaim_expired_case before the timeout ---------------------
    print("\n[write] reclaim_expired_case(#2) well before the 72h timeout - expect refusal")
    early = bounty.reclaim_expired_case(args=[case_id2]).transact(**WAIT)
    assert tx_execution_failed(early), "reclaim before the timeout must refuse"
    print("  refused as expected")

    # --- negative: reclaim_exhausted_case before the submission budget is used -
    print("\n[write] reclaim_exhausted_case(#2) with only 1/20 attempts used - expect refusal")
    early2 = bounty.reclaim_exhausted_case(args=[case_id2]).transact(**WAIT)
    assert tx_execution_failed(early2), "reclaim before the budget is exhausted must refuse"
    print("  refused as expected")

    print("\nDone. get_case_count:", bounty.get_case_count().call(),
          "get_open_case_count:", bounty.get_open_case_count().call())
    print("Every write method has now been called at least once against", bounty.address)
