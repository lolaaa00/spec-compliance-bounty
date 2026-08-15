# Decision Record — Sandboxed Spec-Compliance Bounty

## Phase 0 grounding notes

`research/sdk-api.txt` and `research/docs-full.txt` were re-downloaded fresh
(2026-08-13) from `sdk.genlayer.com` and `docs.genlayer.com`. Diff against the
copies already in this repo (last verified for the fifth contract,
bounty-match-router): the SDK API text (`sdk-api.txt`) is byte-identical — zero
drift. `docs-full.txt` differs only in the changelog tail (a `v0.5.14` bugfix
entry: "skip replay check when chain records no result") and a
`dev.disableSubscription` config flag for zksync-anvil testing. Nothing that
touches any API this contract uses. No material drift.

`gl.vm.spawn_sandbox` — verified call shape directly from `research/sdk-api.txt`
line 3144 (module `genlayer.vm`):

```
genlayer.vm.spawn_sandbox(fn: Callable[[], T], *, runner: str = 'contract',
    allow_write_storage: bool = False, allow_send_messages: bool = False,
    allow_register_runners: bool = False) -> Return | VMError | UserError
```

Key facts pulled straight from the docs, not memory:

- "Determinism of spawned VM matches the determinism of the current VM." If
  `spawn_sandbox` is called from plain deterministic contract code (not
  inside a `gl.nondet.*` leader), its execution is **itself fully
  deterministic** — every validator that re-executes the write independently
  runs the sandboxed function and gets a byte-identical result. It is an
  isolation primitive (untrusted code gets no storage/network access unless
  explicitly granted), not a consensus primitive. This is the single most
  important fact for this design: capturing sandbox output does **not**
  itself require a `gl.nondet` round or an equivalence principle — only the
  *interpretation* of that output against a prose spec does.
- `allow_write_storage`, `allow_send_messages`, `allow_register_runners` all
  default to `False` and are only granted if the *calling* VM already holds
  them — so a sandboxed run can be constrained to pure computation with no
  side effects, which is exactly what "run untrusted submitted code safely"
  requires.
- `runner` defaults to `"contract"` (reuse this contract's own runner/pinned
  hash). There is no documented mechanism for uploading and pinning a
  *submitter-supplied* runner image inside a single-file contract submission,
  and `runner="custom:<hash>"` would require registering a new runner ahead
  of time (`allow_register_runners`) — out of scope for a portal submission.
  **Consequence for design:** the submitted "code" cannot be an arbitrary
  interpreted language or a pip-installed dependency graph; it must be
  restricted-Python evaluated with `eval`/`exec` under a locked-down builtins
  dict inside the sandboxed function, mirroring the exact pattern shown in
  `docs-full.txt` lines 6725-6747 (LLM-generated rule *expressions*, evaluated
  deterministically in a sandbox with `{"__builtins__": {"len": len}}`).
  This is not a limitation discovered late — it is designed around from the
  start: the bounty's "code" field is a small pure function body (a single
  expression or a short list of statements operating on a provided `inputs`
  list and returning a value), not an arbitrary program with imports, I/O, or
  network access. That restriction is exactly what makes it safe to sandbox
  and exactly what a spec-compliance bounty needs (pure behavioral function,
  same shape as the motivating examples in the mission: "when the input list
  is empty, return an empty result without raising").
- No Studio-specific limitation was found documented for `spawn_sandbox`
  itself (unlike `@gl.evm.contract_interface`, which the verdict-relay
  decision record found undocumented Studio caveats for). It is used inside
  regular deterministic write methods, so it carries no extra nondet-round
  latency cost beyond the one `prompt_comparative` judgement round.

Reference contract scale: `courtofinternet/pm-kit` sits at 60-150 lines.
Target for this contract: 600+ substantive lines (see Phase 3).

Ecosystem wall / existing portal projects were reviewed for anything shaped
like "run submitted code against declared test cases and judge behavioral
correctness against a prose spec" — nothing matching was found; the closest
neighbors are generic code-bounty / bug-bounty dApps, all off-chain-judged.

## Phase 1 — 12+ candidates

| # | Candidate | Capability | Native value? | Verdict |
|---|---|---|---|---|
| 1 | **Sandboxed Spec-Compliance Bounty** — submitter posts code + a bounty of GEN + a prose description of required behavior for named test cases; code runs in `gl.vm.spawn_sandbox` against poster-supplied deterministic inputs; validators judge via `prompt_comparative` whether the *captured, deterministic* output genuinely satisfies the *prose-described* behavior, not a fixed expected value | sandboxed sub-VM (evidence gathering) + semantic judgement + escrow | **yes** | **PASS all gates — chosen, see below** |
| 2 | Upgrade-diff governance: a proposed upgrade must ship a changelog; judgement asks "does this diff genuinely match its changelog" before an upgrade pointer is allowed to flip | governance-over-upgrades, semantic | no | passes gates B-E; genuinely strong. Kept as the documented fallback (see "if spawn_sandbox failed screening" below). No native value, which is candidate #1's edge over it. |
| 3 | Skill-match bounty router (embeddings rank a worker pool, `prompt_comparative` confirms fit) | embeddings + escrow | yes | **already shipped** — this repo's own (bounty-match-router). Discard: rephrasing an existing sibling. |
| 4 | Milestone-criteria escrow judged against a live-fetched web page | web fetch + escrow | yes | **already shipped** — (deliverable-escrow). Discard. |
| 5 | Photo-evidence bounty judged against a written completion criterion | image evidence + escrow | yes | **already shipped** — (photo-proof-bounty). Discard. |
| 6 | Near-duplicate submission admission gate via embeddings pre-filter + comparative disambiguation | embeddings + semantic | no | **already shipped** — (payout-batch-dedup). Discard. |
| 7 | Push-based judgement relay other ICs subscribe to via factory + deferred `emit(on='finalized')` | composition + factories | no | **already shipped** — (verdict-relay). Discard. |
| 8 | Randomized sandboxed fairness auditor: run a submitted scoring function against synthetic inputs, judge whether outputs are systematically biased against a protected class, gate whether the function may be registered as a fee-calculator | sandboxed sub-VM + value-adjacent (gates fee routing) | no (gates, doesn't hold funds itself) | discard — considered and rejected in the (deliverable-escrow) sibling's own record: an honest, bounded "protected class bias" rubric that isn't just format-checking is a much harder judged question than spec-compliance against inputs the poster themselves wrote, and reuses this repo's already-discarded idea rather than being a fresh contribution |
| 9 | EVM-interop collateral release: GenLayer judgement gates payout of Ethereum-side ERC-20 collateral held by a bridge contract | EVM interop + value | yes | discard on Gate F/effort: `@gl.evm.contract_interface` was already found to carry an undocumented Studio limitation in the (verdict-relay) decision record; re-treading that exact ground without a genuinely new judged question is diminishing returns, and the underlying judged question ("did party X perform Y off-chain") is a rephrase of deliverable-escrow's live-evidence shape wearing an EVM costume |
| 10 | Contract-factory-deployed parametric insurance pool: each deployed instance covers one named peril, payout gated on `prompt_comparative` judging aggregated evidence against a policy wording | factories + value + semantic | yes | interesting, but the "evidence" here collapses to the same live-web-fetch shape as (deliverable-escrow) once implemented (the aggregated evidence has to come from somewhere, and the only contract-side source available is `web.get`/`web.render`) — discard as a web-fetch rephrase in an insurance costume |
| 11 | VecDB-backed prior-art / plagiarism similarity bounty: pairwise embeddings + comparative originality judgement over a content marketplace | embeddings, similarity-threshold shaped | yes | discard — explicitly the shape flagged as too close to (payout-batch-dedup)'s dedup-gate mechanism in the (bounty-match-router) sibling's own decision record; would read as a rephrase to a reviewer who has seen this repo |
| 12 | Deterministic-seed lottery grant selector with a judged eligibility criterion before payout | seeded randomness + value | yes | discard — same trap flagged twice already in sibling records: the "judgement" reduces to eligibility keyword matching against text, no genuine semantic risk once you look past the seeded-randomness dressing (Gate C fails: a deterministic parser could answer "does this application contain field X") |
| 13 | Sandboxed CI-gate paying a bug bounty on a genuinely reproduced exploit trace | sandboxed sub-VM + value | yes | discard — close cousin of #1; the "exploit trace" version collapses toward mechanically checking whether an assertion fired (a deterministic boolean), which is exactly the Gate-C failure mode candidate #1 must actively avoid, so keeping only #1 and holding it to the higher bar is better than shipping two sandbox variants |
| 14 | Collateralized freelance-code-review commitment: reviewer stakes GEN, judged on whether their written review genuinely engaged with the submitted diff (vs. rubber-stamping), slashed if not | sandboxed sub-VM (diff context) + value + semantic | yes | interesting stake/slashing shape, but "did the reviewer's prose genuinely engage with the diff" is judging a human's essay, closer to Gate-6 ("judging facts from user-submitted text alone") than judging real captured evidence — discard |

Candidates span (Gate-F-relevant) capabilities: **sandboxed sub-VMs** (#1, #8,
#13, #14), **embeddings** (#3, #6, #11), **web fetch** (#4, #10), **images**
(#5), **contract composition/factories** (#7, #10), **EVM interop** (#9),
**seeded randomness** (#12) — six distinct capabilities represented, clearing
the "at least three" bar without padding. Native value appears in nine of the
fourteen (#1, #3-5, #8-10, #12-14), well past "at least two."

## Gate screening for candidate #1 (Sandboxed Spec-Compliance Bounty)

- **Gate A — counterfactual.** Delete GenLayer: a single arbiter (the poster,
  a platform, or a centralized CI runner) decides whether the submission
  "genuinely" satisfies the prose spec, and the submitter must trust that
  party not to nitpick, stall, or move the goalposts once code is visible.
  With GenLayer, the sandbox output is reproducible by anyone and the
  semantic judgement is made by independent validators under one prompt,
  not by whoever controls the CI box. Passes.
- **Gate B — trust problem.** Two mutually distrusting parties: the bounty
  poster (who wrote the spec and controls the test inputs — could write
  inputs a submitter's code was never meant to handle, or claim after the
  fact that output doesn't match) and the submitter (who controls the code
  being run — could write code that special-cases the *literal* input values
  if it could see them off-chain, or could game an off-chain judge with
  clever formatting). Neither should unilaterally decide "does the behavior
  match." Passes.
- **Gate C — is it a judgement?** The core question is "does this captured,
  deterministic output genuinely satisfy this *prose-described* required
  behavior" — e.g. "ties must resolve to the earlier submission" is a
  semantic reading of the spec text applied to a concrete captured value,
  not a value the contract could check by writing `output == expected`
  (there is no single expected value — the poster wrote a *description*,
  not a fixture). This is the exact discipline the mission calls out: if the
  contract ever collapses to comparing sandbox output against a
  poster-supplied expected value, it becomes Gate-C-failing deterministic
  equality. This design deliberately never asks the poster for an expected
  value — only a prose behavior description — so the question the model
  answers cannot be answered by a parser. Passes, with this constraint
  enforced structurally (see Phase 2 storage layout: no `expected_output`
  field exists in storage at all).
- **Gate D — would someone else import it?** A CI/bounty platform, a DAO
  paying for a specific documented edge-case fix, or a hackathon judging
  "does this candidate's tie-break implementation match the stated rule"
  can call `post_case(code, test_inputs, spec_text)` then `fund(case_id)`
  then `resolve(case_id)`, a three-call integration. Passes (full stub in
  Phase 2/README).
- **Gate E — consequential decision?** Directly gates release of an escrowed
  GEN bounty to the submitter vs. return to the poster. Passes.
- **Gate F — originality.** Not on the collision list. Distinct from all
  five shipped siblings (see next section) and from every prior discarded
  sandbox candidate in this repo's own records (#8/#13/#14 above, and the
  near-identical "code-review bounty" discarded in (bounty-match-router)'s
  own record, and the "fairness auditor" discarded in (deliverable-escrow)'s
  record) because the judged question here is bounded and honest: "does
  captured, poster-reproducible output match a spec the poster themselves
  wrote for inputs the poster themselves chose" — not an open-ended
  fairness/bias rubric, and not a raw code-quality review. Passes.

## Distinctness from all five existing contracts

- (deliverable-escrow): judges a *live-fetched web page* against milestone
  criteria — evidence comes from the outside world and can change out from
  under the contract. This contract's evidence is *generated inside
  consensus itself* by running code against inputs the poster committed to
  at creation time — there is nothing external to fetch, and the evidence
  is reproducible byte-for-byte by every validator forever, not just at
  fetch time.
- (payout-batch-dedup): judges whether two *texts* are a coincidental overlap
  vs. genuine reword — a comparison between two pieces of prose. This
  contract judges whether one *program's behavior* (an execution trace, not
  text) matches a *written description* of required behavior — the judged
  artifact is a captured runtime value, not natural language on both sides.
- (photo-proof-bounty): image evidence judged against a text criterion. No
  visual evidence at all here; the evidence category is sandboxed execution
  output.
- (verdict-relay): infrastructure for *other* contracts to subscribe to
  judgements via factory + deferred callbacks — it holds no domain judgement
  of its own. This contract has its own concrete judged question and only
  optionally exposes a pull-based verdict to consumers (see Phase 2 §6).
- (bounty-match-router): embeddings rank workers against a bounty *before* a
  `prompt_comparative` fit check — the evidence category is a numeric
  similarity ranking. No embeddings and no ranking here at all; the
  distinguishing evidence category is deterministic sandboxed execution.

## Anti-pattern self-audit (per the mission's explicit warning)

The mission is explicit that this exact idea is dead on arrival if it
collapses to "sandbox produces a boolean, model relays it." Audited
honestly:

- The contract stores `code`, `test_inputs` (a poster-committed list of
  input values, each captured and sealed at case-creation time — see
  Phase 2), and `spec_text` (prose). It never stores an `expected_output`.
  There is nothing a deterministic equality check could compare the sandbox
  output *against* — the only thing to compare it against is the prose,
  which is why the judgement is asked at all.
- The equivalence principle prompt is written to hand the model the
  captured output *and* the prose spec and ask "does this output genuinely
  satisfy the described behavior," explicitly banded MET / NOT_MET /
  UNCLEAR — never a bare pass/fail mechanically derived from a sandbox
  comparison the contract could compute itself. See Phase 2 §3 for the
  full prompt text.
- Where the design *does* use the sandbox's determinism directly (deciding
  whether the code raised vs. returned, capturing stdout/return value) is
  kept strictly as evidence assembly, never as the payout decision itself —
  the contract does not have an `if output == raises: reject` branch
  anywhere; a raise is just another captured fact handed to the model
  alongside the prose ("the required behavior states the function must not
  raise on empty input; the captured trace shows it raised
  `IndexError: list index out of range`").

## Self-audit questions (per the addendum)

1. **Distinct capabilities actually represented:** 6 (sandboxed sub-VM, web
   fetch, images, embeddings, contract composition/factories, EVM interop,
   seeded randomness — seven counted precisely, six appear across genuinely
   different candidates once duplicates are folded), clearing "at least 3."
2. **Two most similar candidates:** #1 and #13 (sandboxed CI-gate bug
   bounty). They are one idea wearing two hats if the "exploit trace"
   candidate is implemented naively (both run code in a sandbox and pay
   GEN). They are kept distinct in this record specifically *because* #13
   was rejected for collapsing toward a deterministic boolean ("did the
   assertion fire") — #1 is the version held to the higher bar of judging
   against poster-authored prose rather than a pass/fail assertion. Honest
   answer: without the discipline documented above, #1 could drift into
   #13's shape; that discipline is the actual design contribution.
3. **If web access did not exist:** #1 (Sandboxed Spec-Compliance Bounty)
   is still fully buildable — it uses zero web access. It was chosen for
   exactly that reason: it structurally cannot become "fetch a page and
   judge it," which the addendum specifically warns is the default gravity
   well for this exercise.
4. **Strongest discarded candidate:** #2, Upgrade-diff governance ("does
   this upgrade's diff genuinely match its changelog"). It passes every
   gate on its own and has no native-value dependency, which is honestly a
   simplicity advantage. It was not chosen because #1 does everything #2
   does (irreducibly semantic judgement, gates a consequential decision,
   clean consumer integration) *and* additionally exercises native value
   (escrow/bounty release) and the least-used capability in the whole
   surface (sandboxed sub-VMs), making it the stronger portfolio addition
   given this repo already has zero sandboxed-sub-VM contracts and several
   value-holding ones already exist for comparison. #2 is documented here
   in full as the fallback that would have been built if `spawn_sandbox`
   had turned out to carry a hard Studio limitation — it did not (see Phase
   0 notes above), so no pivot was necessary.

## Outcome

**Chosen: Sandboxed Spec-Compliance Bounty**, folder name
`(spec-compliance-bounty)`. No pivot required — `gl.vm.spawn_sandbox` has no
documented Studio-specific blocker, unlike EVM interop for the verdict-relay
sibling.
