# OneRoom Ship Gate — Thu Dec 24, 2026, evening (ET)

Run these three checks in order. ALL pass = Tier A (whole app drops Dec 25, 6:00am ET).
ANY fail = Tier B (public drop + demo), decided that night, no 5am debate.

## Check 1 — Signup works
- [ ] A brand-new user can create an account / enter OneRoom with no payment, no card, no subscription prompt anywhere.
- [ ] Signup data stays local / on our own stack (privacy rule: no data leaves the app).
- Test: fresh browser, fresh email, complete signup, land inside the app.

## Check 2 — A free/local model answers inside the app
- [ ] Ask a real question in the app's AI box; answer comes from FreeLLMAPI / a free-usage model / a local model (Ollama) — NOT a paid model.
- [ ] Model name shown or loggable so the answer's source is provable for the drop post (real numbers only).
- Test: "What are my goals?" answered from goal data, source = free/local.

## Check 3 — Browser room loads a service
- [ ] Browser room opens a real service tab (Gmail or a school portal) and the page is usable.
- [ ] Tab suspends when idle; note idle RAM vs the same tab in Chrome (feeds the drop post).
- Test: load service, log in state persists, switch away 5 min, RAM snapshot both ways.

## Status at prep time (Dec 23, 2026, 5:16am ET) — honest
- No OneRoom app build exists on Ember's VM yet; Command Center dashboard lives on Star Forge (Claude-built). Gate checks are UNRUN until a build is in hand.
- Shortest path to Tier A: Star Forge dashboard as the base + signup page + Ollama/FreeLLMAPI hookup + Wry browser-room prototype (Goal 1 v0.1 scaffold).
- Tier B assets (positioning brief, waitlist page, demo script) need no gate — build them regardless so the floor is guaranteed.

## After the gate
- Result logged on this goal the same night (pass/fail per check, evidence).
- Drop posts drafted for Christian's tap — nothing public posts without it.
