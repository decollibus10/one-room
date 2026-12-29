# rooms/browser/CONTEXT.md — browser room contract

## Job
One room that holds the user's web services as tabs (Gmail, a school portal, banking, socials, shopping) inside OneRoom, suspending them when idle so the app stays light.

## Inputs
- `_shared/rules.md` (privacy: no data leaves the app)
- `_shared/GATE-CHECKLIST.md`, check 3
- `_shared/FEATURES-100.md` items 13–20, 87, 97

## Process
- Rust shell (tao/wry) with the system WebView: WebView2 on Windows, WebKit on macOS.
- Inactive tabs suspend: timers and rendering paused, state kept on disk, restored on focus.
- Suspension is controlled by the app, not the engine's heuristics. Nothing phones home.

## Outputs
- A working browser room in the app build.
- An idle-RAM measurement: same tabs in OneRoom vs the same tabs in Chrome with Memory Saver ON.

## Check
- A real service (Gmail or a school portal) loads and its login persists.
- Google sign-in inside WebView2 is tested explicitly — if it fails, sign-in opens in the user's normal browser and the service connects by API instead. A failed in-room login kills that service in the room, not the app.
- The RAM numbers are written into the stage 01 gate report. No numbers, no pass.
