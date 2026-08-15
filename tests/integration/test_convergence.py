"""
Convergence test: the property this primitive depends on validators agreeing
about is the banded verdict itself (MET / NOT_MET / UNCLEAR), grounded in the
same captured sandbox trace and prose spec. This asserts the STRICT form:
not "no bad outcome occurred" but that two independently-posted, independently
-judged cases, funded and submitted with byte-identical spec_text, sealed
inputs, and submitted code, converge on the IDENTICAL verdict band. A weak
assertion (e.g. "verdict is one of the three valid strings") would pass even
if the equivalence principle were silently letting validators disagree and
the leader's answer through unchecked - the exact "Fake Consensus" failure
mode the design record explicitly rejects `prompt_non_comparative` to avoid.
This is the strong form that would actually catch that regression.

Every validator independently re-executes the identical submitted code
against the identical sealed inputs inside its own sandbox before any model
is asked anything (see the module docstring in
contracts/spec_compliance_bounty.py), so this test is also implicitly
checking that the sandbox's own execution is deterministic across
validators -- a divergent trace would show up here as a divergent verdict
just as surely as a genuine judgement disagreement would.

Run with:
    gltest tests/integration/test_convergence.py -v -s --network studionet
"""
import time

from gltest import get_contract_factory, get_default_account, create_accounts
from gltest.assertions import tx_execution_failed

WAIT = dict(wait_interval=8000, wait_retries=60)

SPEC = (
    "solve(x) must return an empty list whenever the input list x is empty, "
    "and must return the input list unchanged whenever it is non-empty."
)
INPUTS = '["[]", "[1, 2, 3]", "[5]"]'
CODE = "def solve(x):\n    return x\n"


def test_identical_evidence_converges_on_the_identical_verdict_band():
    owner = get_default_account()
    poster, submitter = create_accounts(2)

    factory = get_contract_factory("SpecComplianceBounty")
    contract = factory.deploy(account=owner, **WAIT)
    print(f"\n[deploy] SpecComplianceBounty at {contract.address}")

    verdicts = []
    for i in range(2):
        print(f"\n--- run {i} ---")
        r = contract.connect(poster).post_case(args=[SPEC, INPUTS]).transact(value=100, **WAIT)
        assert not tx_execution_failed(r), r
        case_id = i + 1

        t0 = time.time()
        r = contract.connect(submitter).submit_and_judge(args=[case_id, CODE]).transact(**WAIT)
        print(f"  submit_and_judge took {time.time() - t0:.1f}s, status:", r.get("status"))
        assert not tx_execution_failed(r), r

        sub = contract.get_submission(args=[case_id, 0]).call()
        print("  verdict:", sub["verdict"], "confidence:", sub["confidence"])
        verdicts.append(sub["verdict"])

    print("\nverdicts across both runs:", verdicts)
    assert verdicts[0] == verdicts[1], (
        "identical evidence (byte-identical spec_text + sealed inputs + "
        "submitted code) must converge on the identical verdict band across "
        f"independently-judged cases; got {verdicts[0]!r} vs {verdicts[1]!r}"
    )
    assert verdicts[0] in ("MET", "NOT_MET", "UNCLEAR")
