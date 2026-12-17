# Claude Code rules for pcioasis-blog

## Pre-PR checklist (run before opening any PR, including "fix review comments" PRs)

Derived from a survey of 256 Copilot review comments on our PRs (Nov–Dec 2026): ~70% were real defects, and follow-up fix PRs regularly drew new comments of the same kinds.

1. **Trace consumers and siblings.** Grep every reader and writer of each new or renamed key, field, enum or label, and every call site of a side effect you are guarding (fill, submit, fetch, delete). Test fixtures must match what the real producer emits.
2. **Handle failure paths.** Every external await or request has a deadline and cleanup on throw. Mark work seen/acked/done only after it succeeds. For persisted state, list the bad interleavings (two runs at once, retry, redelivery) and test them.
3. **Test heuristics against negatives.** Every new regex, word list or threshold gets at least one benign lookalike case and a run against real, real-size data.
4. **Prove the test catches the bug.** Revert the fix, run the test, confirm it fails.
5. **Back every claim.** Each factual sentence in docs, reports and the PR body cites its evidence (artifact, file:line) or is qualified as observed / configured / suspected. The PR body describes what the code does, not what was intended. Grep sibling docs for contradictions.
6. **Write the units.** Note the unit on both sides of every size/time comparison (bytes vs UTF-16 units, KiB vs kB, ms vs s); filter before limiting.
7. **Test redaction on awkward input.** Sanitizers get non-ASCII, binary and truncated secrets.
8. **Quote and isolate untrusted input.** Shell-quote generated commands; in workflows pass `${{ inputs.* }}` / event data to `run:` only via `env:`. Run scripts from a different directory to catch hardcoded paths.
9. **Review your own diff** as a reviewer hunting for the above before `gh pr create`.
10. **Close every review comment before release.** Fix it, or decline it in the thread with a reason, after checking it against the code. Unresolved findings on feature PRs get re-flagged on the release PR.
