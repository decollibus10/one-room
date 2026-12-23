# stages/01_gate/CONTEXT.md — ship gate contract

## Job
Decide Tier A vs Tier B for the Christmas drop. Runs Thu Dec 24, 2026, evening ET.

## Inputs
- `_shared/GATE-CHECKLIST.md` — the three checks, in order
- `_shared/DROP-PLAN-CHRISTMAS.md`
- A OneRoom build in hand

## Process
Run the three checks exactly as the checklist states them: (1) signup works with no payment/card/subscription prompt, data local; (2) a free/local model answers inside the app, source provable; (3) the browser room loads a real service, login persists, idle tab suspends, RAM snapshot vs Chrome.

## Outputs
- `output/gate-report.md`: PASS/FAIL per check, each with its evidence (screenshot or log), plus the idle-RAM numbers.

## Check
All three pass → Tier A. Any fail → Tier B, no debate at 5am. The report is the proof artifact; unrun checks are recorded as UNRUN, never assumed.
