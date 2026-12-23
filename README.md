<div align="center">

# OneRoom

**Every service in your life, as a room in one app. One memory. One brain. Yours.**

No subscriptions. No telemetry. No cloud holding your data. Your life, on your machine.

<!-- ONEROOM-STATS:BEGIN -->
![Rooms](https://img.shields.io/badge/rooms-51-blue) ![Upgrades shipped](https://img.shields.io/badge/upgrades%20shipped-200-brightgreen) ![Status](https://img.shields.io/badge/status-early%20access-orange) ![Telemetry](https://img.shields.io/badge/telemetry-zero-blueviolet) ![Subscriptions](https://img.shields.io/badge/subscriptions-none-success) ![License](https://img.shields.io/badge/license-TBD-lightgrey)

**Latest milestone:** OneRoom live with 51 rooms — Engine room and Life Game Slice 1 built and verified (Dec 23, 2026) · **Last updated:** 2026-12-23
<!-- ONEROOM-STATS:END -->

</div>

---

## Why OneRoom?

Your life is scattered across forty apps, forty logins, and forty subscriptions — and every one of them keeps a copy of your data on someone else's server.

OneRoom flips that. **Every service becomes a room in a single app** that lives on your own machine:

- 🎯 **Goals, habits, calendar, budget** — your day, in one place
- 🌐 **A real browser room** — with tab suspension, so idle tabs cost almost no RAM
- 🤖 **A built-in AI brain** — local models (Ollama) and free-tier routing (FreeLLMAPI). No paid model required, ever
- 🔐 **A Vault** — your logins and API keys, encrypted, on your device
- 🎮 **A Life Game** — your real-life goals as skills and quests, XP only from verified real actions
- ⚙️ **An Engine room** — watch the app improve itself: a live floor where upgrades are built, checked, and deployed
- 🔒 **Privacy Mode** — one switch forces every AI call to on-device models only

## The rules it is built on

| Rule | What it means |
|---|---|
| **Subscription-less** | Anyone can sign up. No card, no paid tier, no subscription prompt anywhere. |
| **Local-first** | Your data lives on your machine. Zero telemetry, zero analytics. No OneRoom server holds user data. |
| **Free / local AI only** | FreeLLMAPI, free-usage models, and local Ollama models. The router is swappable; no feature may depend on a paid model. |
| **Encrypted P2P** | Music and file sharing go device-to-device, encrypted — no cloud middleman. |
| **Low idle footprint** | Inactive rooms and tabs suspend. Idle RAM is the headline metric, measured against Chrome. |

## The rooms (51 and growing)

**Daily life** — Goals · Notes · Calendar · Habits · Journal · Mood · Sleep · Weight · Workout · Reminders · Timer

**Money & work** — Budget · Jobs · Resume · Cover Letter · Assignments · Study · Flashcards

**Web & media** — Browser · Articles · RSS · Podcasts · Music · Photos · Recipes · Downloads · Bookmarks · History

**Tools** — Calculator · PDF · OCR · Whiteboard · Clipboard · Packages · Contacts · Grocery · Fuel · Car Care · Takeout · Wishlist · Subscriptions · Weather · Repos · Codes · Web Apps · Workbench · Voice · Backup · Settings · About

**The special ones** — 🎮 Life Game · ⚙️ Engine room · 🔐 Vault · 📋 Review Desk · 🩺 USB Health · 🤖 AI Projects

## Status — honest version

OneRoom is in **early access** and under heavy construction.

- ✅ **Working today:** the app runs locally, guest mode works, 51 rooms are in the live catalog, local AI answers in-app, and verified upgrades deploy through an automated pipeline (watcher + checks + room walks).
- 🚧 **In progress:** the self-improving Engine room, the Life Game, P2P file sharing between your own devices.
- 📅 **Public drop: Dec 25, 2026, 6:00am ET.** A ship gate on Dec 24 decides the tier — the whole app, or a public drop + honestly labeled demo.
- ⏸️ **Deferred on purpose:** account sign-in (guest mode is the way in for now).

Roadmap and ranked feature lists live in [`_shared/`](_shared/) — start with [`_shared/FEATURES-100.md`](_shared/FEATURES-100.md). The drop plan is [`_shared/DROP-PLAN-CHRISTMAS.md`](_shared/DROP-PLAN-CHRISTMAS.md); the gate is [`_shared/GATE-CHECKLIST.md`](_shared/GATE-CHECKLIST.md).

## Early access

Want in early? The early-access repo is the front door:

**→ [decollibus10/oneroom-early-access](https://github.com/decollibus10/oneroom-early-access)**

**Home-screen widget:** the glanceable OneRoom status widget lives at [`widget/oneroom-widget.html`](widget/oneroom-widget.html) — engine room up front, the other rooms a tap away.

## How this repo is organized

OneRoom is built with **ICM (Interpretable Context Methodology)**: the folder structure *is* the architecture. Every working folder carries a `CONTEXT.md` contract — inputs, process, outputs, and the check that proves it works. [`AGENTS.md`](AGENTS.md) at the root only routes; content lives on the shelves it points to. One folder, one job.

```
stages/    01_gate → 02_build → 03_drop   (the shipping pipeline)
rooms/     one folder per room, each with its own contract
_shared/   hard rules, ranked feature lists, the drop plan
_templates/  the starting point for every new room
_tools/    the checkers that prove each stage passed
```

## Contributing

Goals here are worked in the open. See [`CONTRIBUTING.md`](CONTRIBUTING.md) — every goal is stated with a deliverable, a way to verify it, and the goal it serves. No filler work, no unverifiable claims.

## License

To be decided by the owner. No license is granted yet.
