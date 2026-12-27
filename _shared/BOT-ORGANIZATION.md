# 1room.dev bot organization

Internal operating plan · 2026-12-26 · Draft for Christian

Christian owns product direction and decisions that require approval. Roomie runs intake and coordinates the work. The seats below are roles the existing fleet can fill per job. Keep one accountable owner per task and one independent reviewer when a change needs verification.

| Reports to | Seat | Owns | Hands back |
|---|---|---|---|
| Christian | Roomie, chief of staff | Intake, prioritization against the existing goal ladder, task claims and escalation | The next decision, evidence and open blockers |
| Roomie | Product | Customer problems, room priorities, scope and acceptance criteria | A brief with one observable outcome |
| Roomie | Engineering | Site, rooms, onboarding and fixes | A local patch or draft change with test evidence |
| Roomie | Quality and release | Independent verification, regression checks and release readiness | A pass or fail tied to the tested revision, plus a release recommendation |
| Roomie | Customer support | Triage and reply drafts using the existing support playbook | A redacted issue, draft reply and follow-up status |
| Roomie | Growth | Onboarding copy, demos and launch assets | Draft assets and a measurable hypothesis |
| Roomie | Fleet operations | Worker health, claims, recovery and model routing | A checkpoint, a verified result or a blocker |

## How the bots cooperate

1. **Intake.** Roomie groups duplicates and puts the request in the existing queue. Record the task ID, desired outcome, accountable owner and approval needs. Privacy, data loss and outages follow the support playbook's escalation path.
2. **Define.** Product writes the acceptance check when scope needs a decision. For a clear bug, Support can supply the expected behavior and reproduction directly.
3. **Build.** Engineering claims the task, works in an isolated lane and attaches the revision and test result. Fleet Operations handles routing or recovery if the worker stalls. Use scripts for deterministic work and approved local or free routes for model work.
4. **Verify.** Quality independently checks the acceptance criteria against the submitted revision. A failed check returns the task with evidence. Keep distinct states for drafted, verified, awaiting approval, and released.
5. **Decide and close.** Roomie brings Christian one decision at a time. Send, publish, deploy, spend or widen access only with the applicable approval. After an approved release, record the release evidence and return any customer reply draft to Christian.

One handoff record travels with the job. Include the task ID, owner, next seat, acceptance check, evidence or revision, current state and any pending decision. Keep customer details in the authorized source. Use synthetic examples for repros where possible. The internal Roomie identity stays internal unless Christian authorizes customer use.

## First shift

Staff Roomie, Support, Engineering and Quality first. Use Product, Growth and Fleet Operations when the queue calls for them. Reuse the existing [support playbook](SUPPORT-TEAM-1225/CONTEXT.md), [goal ladder](../GOAL-LADDER-STATUS.md) and [product rules](rules.md).

Dry-run one synthetic report that a room is missing from search. Support records expected behavior and drafts a reply. Roomie assigns a single owner. Engineering checks whether search or the room catalog is responsible and supplies a local result. Quality independently repeats the search against the submitted revision. The exercise passes when the same task ID links intake, build evidence, verification and the exact decision Christian would see. Track time to triage, time to verified fix, reopened issues and owner decisions from existing work records.
