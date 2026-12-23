# Contributing to OneRoom

OneRoom goals are worked in the open, one verifiable piece at a time.

## The format

Every goal, feature, or fix is stated with three things — nothing gets picked up without all three:

1. **Deliverable** — the exact thing that will exist when the work is done.
2. **Verify** — the check that proves it works (a test, a walk, a read-back). "It should work" is not a verify.
3. **Goal** — the larger outcome the work serves.

Open an issue in that format and it can enter the queue. Work that can't be verified doesn't ship.

## The house rules

- **Local-first, always.** No user data leaves the app. Zero telemetry, zero analytics.
- **Free / local models only.** No feature may depend on a paid model or a subscription.
- **Ranked by impact per line of code.** Small, high-value changes go first.
- **Bugs outrank features.** A known defect gets fixed before new work starts.
- **Proof over claims.** A change is done when its check passes, not when it looks done.

The full rule set lives in [`_shared/rules.md`](_shared/rules.md). The ranked feature lists are in [`_shared/`](_shared/).
