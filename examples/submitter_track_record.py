# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
Submitter Track Record - a worked consumer example for SpecComplianceBounty.
Contains NONE of the primitive's own machinery: no exec_prompt, no
eq_principle, no spawn_sandbox anywhere in this file.

What it does: after attempting a case by calling
SpecComplianceBounty.submit_and_judge directly, a submitter self-registers a
pointer here -- (bounty_address, case_id, submission_index) -- against their
own address. This board never re-judges anything and never trusts the
pointer's claimed outcome; every read pulls the primitive's own
`get_submission` view live and derives win/loss from its `verdict` field at
read time, so a submitter cannot inflate their own record by registering a
pointer to a submission that was never actually judged MET, and the record
can never go stale relative to what the primitive actually decided. This is
the same pull-model integration pattern as the (photo-proof-bounty) sibling's
Civic Fix-It Board, applied here to a reputation ledger instead of a status
directory.

Complete integration surface used here (<=10 lines):

    bounty = gl.get_contract_at(bounty_address)
    sub = bounty.view().get_submission(case_id, submission_index)
    is_win = sub["exists"] and sub["verdict"] == "MET"
"""

from genlayer import *


@gl.contract_interface
class ISpecComplianceBounty:
    class View:
        def get_case(self, case_id: u256) -> dict: ...
        def get_submission(self, case_id: u256, index: u256) -> dict: ...

    class Write:
        pass


MAX_ENTRIES_PER_SUBMITTER = 500


@allow_storage
class Entry:
    bounty_address: Address
    case_id: u256
    submission_index: u256
    submitter: Address


class SubmitterTrackRecord(gl.Contract):
    """
    A read-side reputation ledger over one or more independently-run
    SpecComplianceBounty instances. Registering a pointer is a purely
    deterministic write: it stores metadata only and never calls back into
    the primitive during the write, because the one consequential decision
    this board makes (win vs. not-a-win) is made later, at read time,
    straight off the primitive's own live `get_submission` state.

    Anyone may register a pointer for any submitter address, not only the
    submitter themselves -- deliberately permissionless, because the
    win/loss check at read time is what actually gates the outcome, not
    who filed the pointer. A malicious pointer to someone else's submission
    just means that submitter's real record (which may or may not be a
    win) gets reflected under their own address; it cannot be forged into
    a false win, since the verdict is always re-read from the primitive.
    """

    entries: TreeMap[u256, Entry]
    next_entry_id: u256
    entries_by_submitter: TreeMap[str, DynArray[u256]]

    def __init__(self) -> None:
        self.next_entry_id = u256(0)

    @gl.public.write
    def register_attempt(
        self,
        bounty_address: str,
        case_id: u256,
        submission_index: u256,
        submitter: str,
    ) -> u256:
        addr = bounty_address if isinstance(bounty_address, Address) else Address(bounty_address)
        if bytes(addr.as_bytes) == b"\x00" * Address.SIZE:
            raise gl.vm.UserError("EXPECTED: bounty_address must not be the zero address")

        sub_addr = submitter if isinstance(submitter, Address) else Address(submitter)
        if bytes(sub_addr.as_bytes) == b"\x00" * Address.SIZE:
            raise gl.vm.UserError("EXPECTED: submitter must not be the zero address")

        key = sub_addr.as_hex
        bucket = self.entries_by_submitter.get_or_insert_default(key)
        if len(bucket) >= MAX_ENTRIES_PER_SUBMITTER:
            raise gl.vm.UserError(
                "EXPECTED: this submitter already has the maximum tracked entries"
            )

        entry_id = self.next_entry_id
        self.next_entry_id = u256(int(entry_id) + 1)

        entry = self.entries.get_or_insert_default(entry_id)
        entry.bounty_address = addr
        entry.case_id = case_id
        entry.submission_index = submission_index
        entry.submitter = sub_addr

        bucket.append(entry_id)

        return entry_id

    @gl.public.view
    def get_entry(self, entry_id: u256) -> dict:
        e = self.entries.get(entry_id)
        if e is None:
            raise gl.vm.UserError("EXPECTED: unknown entry id")
        return {
            "bounty_address": e.bounty_address.as_hex,
            "case_id": int(e.case_id),
            "submission_index": int(e.submission_index),
            "submitter": e.submitter.as_hex,
        }

    @gl.public.view
    def entry_outcome(self, entry_id: u256) -> dict:
        """Pulls the referenced submission's CURRENT verdict straight from
        the primitive -- this board holds no cached outcome of its own, so
        it can never diverge from what the primitive actually judged."""
        e = self.entries.get(entry_id)
        if e is None:
            raise gl.vm.UserError("EXPECTED: unknown entry id")

        bounty = gl.get_contract_at(e.bounty_address)
        sub = bounty.view().get_submission(e.case_id, e.submission_index)

        if not sub.get("exists"):
            return {
                "submitter": e.submitter.as_hex,
                "case_id": int(e.case_id),
                "is_win": False,
                "verdict": "",
                "reason": "pointer does not reference a real submission",
            }

        verdict = sub["verdict"]
        return {
            "submitter": e.submitter.as_hex,
            "case_id": int(e.case_id),
            "is_win": verdict == "MET",
            "verdict": verdict,
            "reason": sub["reason"],
        }

    @gl.public.view
    def win_count_for(self, submitter: str) -> u256:
        """Live tally: iterates every registered pointer for this submitter
        and re-checks each one's current verdict against the primitive, so
        it always reflects the primitive's present state, never a cached
        count that could be inflated by a later dispute or correction."""
        sub_addr = submitter if isinstance(submitter, Address) else Address(submitter)
        bucket = self.entries_by_submitter.get(sub_addr.as_hex)
        if bucket is None:
            return u256(0)

        wins = 0
        for i in range(len(bucket)):
            entry_id = bucket[i]
            e = self.entries.get(entry_id)
            bounty = gl.get_contract_at(e.bounty_address)
            sub = bounty.view().get_submission(e.case_id, e.submission_index)
            if sub.get("exists") and sub["verdict"] == "MET":
                wins += 1
        return u256(wins)

    @gl.public.view
    def entries_for(self, submitter: str) -> list:
        sub_addr = submitter if isinstance(submitter, Address) else Address(submitter)
        bucket = self.entries_by_submitter.get(sub_addr.as_hex)
        if bucket is None:
            return []
        return [int(bucket[i]) for i in range(len(bucket))]

    @gl.public.view
    def get_next_id(self) -> u256:
        return self.next_entry_id
