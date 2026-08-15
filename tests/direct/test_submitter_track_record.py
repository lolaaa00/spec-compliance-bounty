"""
Direct-mode tests for the worked consumer example
(examples/submitter_track_record.py).

Deliberately scoped to exclude `entry_outcome` and `win_count_for`: both
call `gl.get_contract_at(...)` against a second, independently-deployed
SpecComplianceBounty instance, and gltest-direct 0.29.2 does not support
live cross-contract calls between two direct_deploy()ed instances in the
same process -- the same known gap documented in the sibling examples'
test suites (see (photo-proof-bounty)/tests/direct/test_civic_fix_board.py
and (verdict-relay)'s ClaimRouter test split). Whether those two views
actually reflect the primitive's live verdict is verified on StudioNet
instead; see tests/integration/.

What CAN be verified here, deterministically, with only this one contract
deployed: registration bookkeeping, input validation, both zero-address
guards, the per-submitter cap, and address coercion.
"""
import sys

sys.path.insert(0, "..")
from conftest import as_address  # noqa: E402

BOARD = "examples/submitter_track_record.py"
ZERO_ADDR_HEX = "0x" + "00" * 20


def test_register_attempt_rejects_zero_address_bounty(direct_deploy, direct_bob):
    board = direct_deploy(BOARD)
    raised = False
    try:
        board.register_attempt(ZERO_ADDR_HEX, 1, 0, as_address(direct_bob).as_hex)
    except Exception:
        raised = True
    assert raised


def test_register_attempt_rejects_zero_address_submitter(direct_deploy, direct_bob):
    board = direct_deploy(BOARD)
    raised = False
    try:
        board.register_attempt(as_address(direct_bob).as_hex, 1, 0, ZERO_ADDR_HEX)
    except Exception:
        raised = True
    assert raised


def test_register_attempt_returns_sequential_ids_and_records_fields(direct_deploy, direct_alice, direct_bob):
    board = direct_deploy(BOARD)
    bounty_addr = as_address(direct_alice).as_hex
    submitter_addr = as_address(direct_bob).as_hex
    e0 = board.register_attempt(bounty_addr, 3, 0, submitter_addr)
    e1 = board.register_attempt(bounty_addr, 3, 1, submitter_addr)
    assert int(e0) == 0
    assert int(e1) == 1
    info = board.get_entry(e0)
    assert info["case_id"] == 3
    assert info["submission_index"] == 0
    assert info["submitter"].lower() == submitter_addr.lower()
    assert info["bounty_address"].lower() == bounty_addr.lower()


def test_register_attempt_is_permissionless_anyone_may_register_for_any_submitter(
    direct_deploy, direct_vm, direct_alice, direct_bob
):
    """Deliberate: the write itself never checks msg.sender, since the
    win/loss check happens at read time straight off the primitive -- a
    pointer filed by a stranger cannot forge a win, only reflect the real
    submission (or a non-existent one) under the named submitter's address."""
    board = direct_deploy(BOARD)
    bounty_addr = as_address(direct_alice).as_hex
    submitter_addr = as_address(direct_bob).as_hex
    with direct_vm.prank(direct_alice):  # alice registers a pointer for bob
        eid = board.register_attempt(bounty_addr, 1, 0, submitter_addr)
    info = board.get_entry(eid)
    assert info["submitter"].lower() == submitter_addr.lower()


def test_register_attempt_accepts_addresses_as_hex_strings(direct_deploy, direct_alice, direct_bob):
    """Same coercion gotcha as the primitive itself: calldata addresses
    arrive as hex strings on a real network, never as Address objects."""
    board = direct_deploy(BOARD)
    bounty_hex = as_address(direct_alice).as_hex
    submitter_hex = as_address(direct_bob).as_hex
    assert isinstance(bounty_hex, str) and isinstance(submitter_hex, str)
    eid = board.register_attempt(bounty_hex, 5, 2, submitter_hex)
    info = board.get_entry(eid)
    assert info["bounty_address"].lower() == bounty_hex.lower()


def test_entries_for_groups_multiple_entries_by_submitter(direct_deploy, direct_alice, direct_bob):
    board = direct_deploy(BOARD)
    bounty_addr = as_address(direct_alice).as_hex
    bob_addr = as_address(direct_bob).as_hex
    alice_addr = as_address(direct_alice).as_hex
    e0 = board.register_attempt(bounty_addr, 1, 0, bob_addr)
    e1 = board.register_attempt(bounty_addr, 2, 0, bob_addr)
    board.register_attempt(bounty_addr, 3, 0, alice_addr)
    ids = [int(x) for x in board.entries_for(bob_addr)]
    assert sorted(ids) == sorted([int(e0), int(e1)])
    assert [int(x) for x in board.entries_for(alice_addr)] == [2]


def test_entries_for_unknown_submitter_returns_empty_list(direct_deploy, direct_bob):
    board = direct_deploy(BOARD)
    assert list(board.entries_for(as_address(direct_bob).as_hex)) == []


def test_get_entry_unknown_id_raises(direct_deploy):
    board = direct_deploy(BOARD)
    raised = False
    try:
        board.get_entry(999)
    except Exception:
        raised = True
    assert raised


def test_next_id_increments_monotonically(direct_deploy, direct_alice, direct_bob):
    board = direct_deploy(BOARD)
    bounty_addr = as_address(direct_alice).as_hex
    submitter_addr = as_address(direct_bob).as_hex
    assert int(board.get_next_id()) == 0
    board.register_attempt(bounty_addr, 1, 0, submitter_addr)
    assert int(board.get_next_id()) == 1
    board.register_attempt(bounty_addr, 2, 0, submitter_addr)
    assert int(board.get_next_id()) == 2


def test_per_submitter_entry_cap_is_enforced(direct_deploy, direct_alice, direct_bob):
    board = direct_deploy(BOARD)
    bounty_addr = as_address(direct_alice).as_hex
    submitter_addr = as_address(direct_bob).as_hex
    for i in range(500):
        board.register_attempt(bounty_addr, i, 0, submitter_addr)
    raised = False
    try:
        board.register_attempt(bounty_addr, 500, 0, submitter_addr)
    except Exception:
        raised = True
    assert raised, "the 501st entry for the same submitter must be rejected"
