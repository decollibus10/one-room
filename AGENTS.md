> Historical notes for the earlier public version of OneRoom. For the current product, see https://1room.dev.

# AGENTS.md — OneRoom entry file

You are in the OneRoom repo. This file only routes. Content lives on the shelves it points to.

## Where things live

| You need | Go to |
|---|---|
| What OneRoom is, the pipeline, the invariants | `CONTEXT.md` |
| The hard rules (subscription-less, privacy, free models) | `_shared/rules.md` |
| The feature list, ranked most impact / least code | `_shared/FEATURES-100.md` |
| The Christmas drop plan (Tier A / Tier B) | `_shared/DROP-PLAN-CHRISTMAS.md` |
| The Dec 24 ship-gate checklist | `_shared/GATE-CHECKLIST.md` |
| The current stage's contract | `stages/01_gate/CONTEXT.md`, `stages/02_build/CONTEXT.md`, `stages/03_drop/CONTEXT.md` |
| A room's contract | `rooms/CONTEXT.md`, then that room's `CONTEXT.md` |
| Shared Memory pilot | `rooms/memoryroom/CONTEXT.md` |
| Templates for a new room or check | `_templates/` |
| Checker scripts | `_tools/` |

## Working rules

- Read the contract of the folder you are working in before touching anything. One folder, one job.
- A step is done only when its stage's check passes. A failed check stops the run there.
- Nothing public posts without the owner's tap.
- Facts live in one home. Link, never copy.
