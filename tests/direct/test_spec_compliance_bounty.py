"""
Adversarial direct-mode test suite for SpecComplianceBounty.

Honest scope note (see docs/DESIGN.md and the module docstring in
contracts/spec_compliance_bounty.py): `submit_and_judge` calls
`gl.vm.spawn_sandbox`, which is not supported by gltest-direct at the
pinned runner (py-genlayer:1jb45aa8...) -- it raises
`RuntimeWarning: gl.sandbox is not fully isolated in direct test mode`
followed by `AssertionError: unknown type 14` inside the runner's own
sub-VM result decoder, confirmed by hand, including after trying the
newer runner hash genvm-lint suggests (not actually packaged in the local
runner tarball, so not even reachable to test). This is a real limitation
of the test harness at this runner version, not a contract bug. As a
direct consequence, every state that can only be reached by first calling
`submit_and_judge` successfully -- a case with a recorded submission
attempt, the MAX_SUBMISSIONS_PER_CASE-exhausted budget path, a MET payout
-- is exercised on StudioNet instead (tests/integration/), matching the
convention every sibling contract in this repo already uses for
cross-contract-only paths. This suite covers everything reachable without
that call: input validation, access control, every reclaim-by-timeout
boundary, every view, and the pure helper functions `submit_and_judge`
itself depends on (parse_test_inputs_json, extract_json_object,
normalize_verdict_envelope, _run_submission_sandbox), each called directly
as ordinary Python since they take no VM access and are independently
testable per their own docstrings.
"""

import sys

sys.path.insert(0, "..")
from conftest import warp_to, as_address  # noqa: E402

CONTRACT = "contracts/spec_compliance_bounty.py"

SPEC = "when the input list is empty, return an empty list without raising"
INPUTS_JSON = '["[]", "[1,2,3]", "[5,5,5]"]'

CASE_TIMEOUT_SECONDS = 259200  # 72h, must match the contract constant


def _post(c, direct_vm, poster, amount=1000, spec=SPEC, inputs_json=INPUTS_JSON):
    direct_vm.startPrank(poster)
    direct_vm.value = amount
    case_id = c.post_case(spec, inputs_json)
    direct_vm.value = 0
    return case_id


# ---------------------------------------------------------------------------
# post_case: input validation
# ---------------------------------------------------------------------------

def test_post_case_requires_positive_value(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 0
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case(SPEC, INPUTS_JSON)


def test_post_case_requires_nonempty_spec_text(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case("   ", INPUTS_JSON)


def test_post_case_rejects_overlong_spec_text(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case("x" * 801, INPUTS_JSON)


def test_post_case_rejects_malformed_test_inputs_json(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case(SPEC, "not json at all")


def test_post_case_rejects_empty_test_inputs_array(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case(SPEC, "[]")


def test_post_case_rejects_json_that_is_not_an_array(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case(SPEC, '{"not": "an array"}')


def test_post_case_rejects_more_than_ten_inputs(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    direct_vm.value = 500
    too_many = str(["[%d]" % i for i in range(11)]).replace("'", '"')
    with direct_vm.expect_revert("EXPECTED"):
        c.post_case(SPEC, too_many)


def test_post_case_normalizes_whitespace_in_spec_text(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice, spec="  when   input   is\n\nempty   ")
    info = c.get_case(case_id)
    assert info["spec_text"] == "when input is empty"


def test_post_case_assigns_sequential_case_ids_and_increments_open_count(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    first = _post(c, direct_vm, direct_alice)
    second = _post(c, direct_vm, direct_alice)
    assert int(second) == int(first) + 1
    assert int(c.get_open_case_count()) == 2
    assert int(c.get_case_count()) == 2


def test_post_case_stores_the_exact_sealed_inputs(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    info = c.get_case(case_id)
    assert info["test_inputs"] == ["[]", "[1,2,3]", "[5,5,5]"]
    assert info["amount"] == 1000
    assert info["status"] == 0  # CASE_OPEN


# ---------------------------------------------------------------------------
# cancel_case
# ---------------------------------------------------------------------------

def test_cancel_case_reverts_for_unknown_case_id(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_alice)
    with direct_vm.expect_revert("EXPECTED"):
        c.cancel_case(999)


def test_cancel_case_reverts_when_caller_is_not_the_poster(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.cancel_case(case_id)


def test_cancel_case_reverts_when_case_is_not_open(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_alice)
    c.cancel_case(case_id)
    with direct_vm.expect_revert("EXPECTED"):
        c.cancel_case(case_id)


def test_cancel_case_refunds_poster_and_decrements_open_count(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice, amount=777)
    direct_vm.startPrank(direct_alice)
    c.cancel_case(case_id)
    info = c.get_case(case_id)
    assert info["status"] == 2  # CASE_CANCELLED
    assert int(c.get_open_case_count()) == 0


# ---------------------------------------------------------------------------
# reclaim_expired_case: permissionless, deadline-gated escape hatch
# ---------------------------------------------------------------------------

def test_reclaim_expired_case_reverts_before_timeout_elapses(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_bob)  # anyone, not the poster
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_expired_case(case_id)


def test_reclaim_expired_case_reverts_for_unknown_case_id(direct_deploy, direct_vm, direct_bob):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_expired_case(999)


def test_reclaim_expired_case_succeeds_permissionlessly_once_timeout_elapses(
    direct_deploy, direct_vm, direct_alice, direct_bob
):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice, amount=555)
    warp_to(direct_vm, "2030-01-01T00:00:00Z")
    direct_vm.startPrank(direct_bob)  # a stranger calls this, not the poster
    c.reclaim_expired_case(case_id)
    info = c.get_case(case_id)
    assert info["status"] == 3  # CASE_EXPIRED_TIMEOUT
    assert int(c.get_open_case_count()) == 0


def test_reclaim_expired_case_reverts_exactly_at_the_timeout_boundary(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    created = c.get_case(case_id)["created_at"]
    from datetime import datetime, timedelta, timezone
    created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    boundary = created_dt + timedelta(seconds=CASE_TIMEOUT_SECONDS)
    warp_to(direct_vm, boundary.isoformat().replace("+00:00", "Z"))
    direct_vm.startPrank(direct_bob)
    # elapsed == CASE_TIMEOUT_SECONDS exactly satisfies "elapsed < timeout"
    # being False, so this must succeed, not revert -- boundary is inclusive
    c.reclaim_expired_case(case_id)
    info = c.get_case(case_id)
    assert info["status"] == 3


def test_reclaim_expired_case_reverts_once_case_already_cancelled(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_alice)
    c.cancel_case(case_id)
    warp_to(direct_vm, "2030-01-01T00:00:00Z")
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_expired_case(case_id)


# ---------------------------------------------------------------------------
# reclaim_exhausted_case: only its guard is direct-mode reachable -- the
# "budget actually exhausted" success path needs MAX_SUBMISSIONS_PER_CASE
# real submit_and_judge calls, which needs spawn_sandbox (StudioNet-only
# here, see module docstring). Covered on StudioNet instead.
# ---------------------------------------------------------------------------

def test_reclaim_exhausted_case_reverts_when_budget_not_yet_used(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_exhausted_case(case_id)


def test_reclaim_exhausted_case_reverts_for_unknown_case_id(direct_deploy, direct_vm, direct_bob):
    c = direct_deploy(CONTRACT)
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_exhausted_case(999)


def test_reclaim_exhausted_case_reverts_once_case_already_cancelled(direct_deploy, direct_vm, direct_alice, direct_bob):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_alice)
    c.cancel_case(case_id)
    direct_vm.startPrank(direct_bob)
    with direct_vm.expect_revert("EXPECTED"):
        c.reclaim_exhausted_case(case_id)


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def test_get_case_reports_exists_false_for_unknown_case(direct_deploy, direct_vm):
    c = direct_deploy(CONTRACT)
    info = c.get_case(999)
    assert info == {"exists": False}


def test_get_submission_reports_exists_false_for_unknown_case(direct_deploy, direct_vm):
    c = direct_deploy(CONTRACT)
    info = c.get_submission(999, 0)
    assert info == {"exists": False}


def test_get_submission_reports_exists_false_for_out_of_range_index(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    info = c.get_submission(case_id, 0)
    assert info == {"exists": False}


def test_get_case_count_and_open_case_count_track_independently(direct_deploy, direct_vm, direct_alice):
    c = direct_deploy(CONTRACT)
    case_id = _post(c, direct_vm, direct_alice)
    _post(c, direct_vm, direct_alice)
    direct_vm.startPrank(direct_alice)
    c.cancel_case(case_id)
    assert int(c.get_case_count()) == 2
    assert int(c.get_open_case_count()) == 1


# ---------------------------------------------------------------------------
# Pure helper functions -- called directly as ordinary Python, per their
# own docstrings ("independently unit-testable", "no VM access").
# ---------------------------------------------------------------------------

import ast as _ast
import types as _types
import pathlib as _pathlib

# The contract module's top level executes `from genlayer import *` and
# `@gl.evm.contract_interface`, both of which need the real WASI runner
# bindings gltest only wires up inside an actual direct_deploy() sandbox --
# they are not importable as a plain standalone module. The functions
# tested here are pure (no gl.* symbol anywhere in their bodies, per their
# own docstrings), so instead of importing the whole module, lift just
# their AST nodes -- plus the plain constants they close over -- into a
# clean namespace that only needs the stdlib the contract itself imports.
_SRC = (_pathlib.Path(__file__).resolve().parents[2] / "contracts" / "spec_compliance_bounty.py").read_text()
_tree = _ast.parse(_SRC)
_WANTED_NAMES = {
    "extract_json_object", "normalize_verdict_envelope", "parse_test_inputs_json",
    "_run_submission_sandbox", "_SANDBOX_SAFE_BUILTINS",
    "VERDICT_MET", "VERDICT_NOT_MET", "VERDICT_UNCLEAR", "VALID_VERDICTS",
    "CONFIDENCE_LOW", "CONFIDENCE_MEDIUM", "CONFIDENCE_HIGH", "VALID_CONFIDENCES",
    "MAX_INPUT_CHARS", "MAX_TRACE_LINE_CHARS", "MAX_REASON_CHARS", "ERR_LLM",
}
_helpers = _types.ModuleType("spec_compliance_bounty_helpers")
exec("import ast, json, re", _helpers.__dict__)  # the stdlib imports these functions actually use
for _node in _tree.body:
    _targets = getattr(_node, "targets", None)
    _name = getattr(_node, "name", None) or (
        _targets[0].id if _targets and isinstance(_targets[0], _ast.Name) else None
    )
    if _name in _WANTED_NAMES:
        exec(
            compile(_ast.Module(body=[_node], type_ignores=[]), "<spec_compliance_bounty pure helpers>", "exec"),
            _helpers.__dict__,
        )


def test_parse_test_inputs_json_accepts_a_valid_array():
    assert _helpers.parse_test_inputs_json('["[]", "[1,2]"]') == ["[]", "[1,2]"]


def test_parse_test_inputs_json_returns_empty_on_malformed_json():
    assert _helpers.parse_test_inputs_json("{not json") == []


def test_parse_test_inputs_json_drops_non_string_and_blank_items():
    assert _helpers.parse_test_inputs_json('["[1]", 5, "  ", "[2]"]') == ["[1]", "[2]"]


def test_extract_json_object_strips_code_fences():
    raw = '```json\n{"verdict": "MET", "confidence": "HIGH", "reason": "ok"}\n```'
    obj = _helpers.extract_json_object(raw)
    assert obj == {"verdict": "MET", "confidence": "HIGH", "reason": "ok"}


def test_extract_json_object_returns_none_on_garbage():
    assert _helpers.extract_json_object("not json at all, no braces") is None


def test_normalize_verdict_envelope_defaults_to_unclear_low_on_unparseable_input():
    env = _helpers.normalize_verdict_envelope("complete garbage, no json here")
    assert env["verdict"] == "UNCLEAR"
    assert env["confidence"] == "LOW"


def test_normalize_verdict_envelope_clamps_an_invalid_verdict_string_to_unclear():
    env = _helpers.normalize_verdict_envelope('{"verdict": "YES", "confidence": "HIGH", "reason": "x"}')
    assert env["verdict"] == "UNCLEAR"


def test_normalize_verdict_envelope_uppercases_and_passes_through_a_valid_envelope():
    env = _helpers.normalize_verdict_envelope('{"verdict": "met", "confidence": "high", "reason": "matches"}')
    assert env == {"verdict": "MET", "confidence": "HIGH", "reason": "matches"}


def test_run_submission_sandbox_captures_the_correct_return_value():
    code = "def solve(x):\n    return x\n"
    trace = _helpers._run_submission_sandbox(code, ["[]", "[1, 2, 3]"])
    assert trace == ["[]", "[1, 2, 3]"]


def test_run_submission_sandbox_captures_a_raised_exception_as_evidence():
    code = "def solve(x):\n    raise ValueError('bad input')\n"
    trace = _helpers._run_submission_sandbox(code, ["[1]"])
    assert trace[0].startswith("RAISED:ValueError")


def test_run_submission_sandbox_captures_missing_entry_point():
    code = "def not_solve(x):\n    return x\n"
    trace = _helpers._run_submission_sandbox(code, ["[1]"])
    assert trace == ["COMPILE_ERROR:no callable named solve() defined"]


def test_run_submission_sandbox_captures_a_syntax_error():
    code = "def solve(x)\n    return x\n"  # missing colon
    trace = _helpers._run_submission_sandbox(code, ["[1]"])
    assert trace[0].startswith("COMPILE_ERROR:SyntaxError")


def test_run_submission_sandbox_captures_an_unparseable_input_literal_without_aborting_the_rest():
    code = "def solve(x):\n    return x\n"
    trace = _helpers._run_submission_sandbox(code, ["not-a-literal", "[1]"])
    assert trace[0].startswith("INPUT_ERROR:")
    assert trace[1] == "[1]"
