> Historical notes for the earlier public version of OneRoom. For the current product, see https://1room.dev.

# CONTEXT.md — OneRoom root contract

## What this is

OneRoom is the public name of the Everything App (internal name: Command Center). Every service in a person's life becomes a room in one app: browser room, goals room, service rooms, music and files over P2P. One memory, one brain.

## Invariants (break one only on purpose, and write why here)

1. **Subscription-less.** Open signup for anyone; no payment, card, or subscription prompt anywhere.
2. **No data leaves the app.** Local-first storage, zero telemetry/analytics, P2P encrypted device-to-device, models local or the user's own free-tier keys. No OneRoom server holds user data. Exception: the invite-only Shared Memory pilot in `rooms/memoryroom/` stores each invited pilot's notes on the pilot host so outside tools can read them. Owner data is never loaded. Public visitors stay browser-only.
3. **Free/local models only.** FreeLLMAPI + free-usage models + local models. The router is swappable; no feature may depend on a paid model.
4. **Low idle footprint.** Inactive tabs/rooms suspend. Idle RAM is measured against Chrome with Memory Saver on — that is the fair test.

## The pipeline

`stages/01_gate` → `stages/02_build` → `stages/03_drop`. Each stage's output is the next stage's input; each stage ends at the check its `CONTEXT.md` names.

## Rooms

Rooms are shelves: one folder per room, each with its own `CONTEXT.md` contract. The catalog is `rooms/CONTEXT.md`. A new room is a copy of `_templates/room-CONTEXT.md`, never a blank page.
