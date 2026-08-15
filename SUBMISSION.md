# Submission

**Title:** SpecComplianceBounty — Code Bounty Judged Against Prose Intent, Not a Stored Expected Value

**Description (1000 chars, verified programmatically against
`SUBMISSION_DESCRIPTION.txt` via
`python3 -c "print(len(open(path).read().rstrip(chr(10))))"`):** see
`SUBMISSION_DESCRIPTION.txt` in this folder — the exact text submitted, kept
as its own file so the character count is independently reproducible.

## Evidence links

- **GitHub repo:** (filled in after push)
- **StudioNet contract address:** `0xd9B004074f901827787d0CE5c321A14377B0D6e9`
  — canonical deployment. Full-surface, convergence, and the worked
  example's own integration test were run against separate deployments
  first to prove the mechanism live (see README's "Measured on live
  consensus" for exact numbers: a real `MET/HIGH` verdict on correct code in
  47.1s, a real `NOT_MET/HIGH` on wrong code in 21.4s, two independent runs
  converging on identical `MET/HIGH`), then this canonical address was
  deployed clean for the submission itself.
- **Explorer:** https://explorer-studio.genlayer.com/address/0xd9B004074f901827787d0CE5c321A14377B0D6e9
- **Studio import:** open `https://studio.genlayer.com` and import
  `0xd9B004074f901827787d0CE5c321A14377B0D6e9`

## Git hygiene

Verified with:

```bash
git log --format='%B' -- "intelligent contract/(spec-compliance-bounty)" | grep -i "co-authored\|claude\|generated with"
```

No matches — no AI/agent attribution in any commit message.
