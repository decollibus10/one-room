# stages/02_build/CONTEXT.md — build contract

## Job
Build toward Tier A in the order that reaches the gate fastest.

## Inputs
- `stages/01_gate/output/gate-report.md` (once the gate has run; before that, the checklist)
- `_shared/FEATURES-100.md` — build in its order: most impact, least code first
- `_shared/rules.md`

## Process
1. Existing Star Forge dashboard as the base.
2. Signup page: local-first account, no payment anywhere.
3. Model hookup: Ollama local + FreeLLMAPI router, swappable, paid models excluded.
4. Browser room prototype per `rooms/browser/CONTEXT.md`.
5. P2P file drop between the user's own devices (the Christmas slice of P2P).

## Outputs
- Builds on Star Forge, each tied to the gate check or feature number it serves.

## Check
Every build item names the gate check or feature it moves. Work that moves neither waits.
