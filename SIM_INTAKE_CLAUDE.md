# Homeowner call-back intake (Claude)

Date: Sunday, Dec 27, 2026. Branch: `sim-claude-intake-1227`. Code: `storm-intake/`.

## Short summary

- **The homeowner form is built and works on this PC.** It is not online, and nothing here puts it online.
- Unit tests: **39 passed, 0 failed**. Browser check: **16 passed, 0 failed**. Load check: **12 passed, 0 failed**.
- **It is not ready for real homeowners.** It still needs hosting away from this PC, a decision on the product, and a check of the consent wording. See "What is left".
- The storm simulation's `results.md` did not exist when this work started or finished. No result here comes from it.

## What a homeowner gets

1. A line at the top of every page: call 911 for downed wires, gas smell, fire or someone hurt.
2. One short form with large buttons. ZIP code and details are optional.
3. A confirmation page with a code and a copy of what was saved. It appears only after the request is on disk.
4. A plain message for every failure that reaches our page, with their answers kept wherever the server or phone script still has them.

## Choices for a homeowner with no power or bad signal

| Problem | What it does |
|---|---|
| Slow signal | The whole form is one 11 KB page, 4.4 KB compressed. No images, fonts or outside files |
| Reply gets lost, so they send again | Each form has an ID made on the phone. The same ID and phone number is stored once |
| Signal drops while sending | The phone keeps the answers, says "NOT CONFIRMED YET", and retries by itself with growing waits. It stops after 15 tries to save battery |
| Page closes or reloads | Unsent answers come back with the same ID, for up to 3 days. They are erased from the phone once sent |
| Wi-Fi sign-in page answers instead of us | Not mistaken for success. Only our own marker counts |
| No JavaScript | The plain form works. The server supplies the ID, so a resend is still stored once |
| They fix a detail and send again | The request is updated and keeps its place. The old answers are kept in the file |
| An old retry arrives after an edit | It cannot lower the urgency. The more urgent answer wins |
| Two people are handed the same saved page | Both are kept, because the phone number is part of the key |
| Same person starts a second form | Both are kept, and the list flags the shared phone number. Nothing is dropped on a guess |

With no signal at all, the page cannot load for the first time. A phone line or text number would be needed for that, and neither exists.

## Choices for 100x load

- **No shared lock and no login.** This avoids findings 7 and 8 in the surge review.
- **Slow phones cost little.** One event loop holds all connections, so a slow phone does not use up a thread.
- **Saves are grouped.** One writer commits up to 200 waiting requests at a time. SQLite runs in WAL mode with full disk sync and a 5-second busy timeout.
- **Every line has a limit.** Past 1,000 connections or 2,000 waiting saves, people get a 503 page and a time to retry. Retry times are spread out so phones do not all come back together.
- **An unclear save says so.** If the disk takes over 12 seconds, the page says "we are not sure it was saved" and that sending again is safe.

One failure has no page of ours: past 2,000 open connections, extra ones are cut off, and the browser shows its own error. The server logs and counts these.

There is **no per-person rate limit**, on purpose. Phone companies put many customers behind one address, so a limit per address could block real homeowners in a storm. The contractor branch is building rate limits. Choose the number for this form with that in mind.

## Test results

All run on Star Forge on Dec 27, 2026, with made-up people. The final code was used for these runs.

| Command (from `storm-intake/`) | Result |
|---|---|
| `python -m unittest discover -s tests` | 39 passed, 0 failed. Run three times at once, same result each time |
| `node tests/browser_check.mjs <Chrome>` | 16 passed, 0 failed |
| `python tests/load_check.py` | 12 passed, 0 failed |

Load check numbers:

| Case | People | Result | 99% answered within |
|---|---|---|---|
| Crowd: 100 connections, every 4th person sends twice | 3,000 | All stored once. About 1,800 sends per second | 77 ms |
| Flood: 200 connections, waiting line cut to 10 | 1,000 | 601 "busy" answers, then all stored once | 65 ms |
| Weak signal: 300 phones each taking 6 seconds to send, plus normal traffic | 1,300 | All stored once | 26 ms (normal traffic) |

The server used about 30 MB of memory at the end of each case. On simulated slow 3G (400 kbit/s, 400 ms delay), the page took 588 ms and sending took 543 ms.

**What these numbers do not prove**
- Client and server shared one PC, with no internet, HTTPS or proxy between them.
- Nobody has given a normal-day number, so "100x" is not tied to a real count.
- The restart test kills the program, not the power. Surviving a power cut relies on SQLite's full disk sync and was not tested.
- Real phones, iPhone Safari and screen readers were not tested. Neither was Linux, which a host would probably use.

**One unexplained stall.** The first run of `test_server.py` hung until its 100-second limit, right after its sixth test. It did not return in 10 later full runs of those tests. The cause is unknown. The tests now print where they are stuck if it happens again. Watch for it before relying on this.

**Bug found and fixed by the tests:** a phone number typed with full-width digits lost one digit and could have been stored as a wrong number. It is now refused with a message.

## What is left

**Christian decides**
1. Which product this is. The drafted offer is a sheet for one contractor's own missed calls. This form collects homeowner details to share with contractors. The surge review calls these two different products (finding 2).
2. The consent wording. What is in the form is a draft and has had no legal check.
3. Where it runs. This PC is in the storm area, so it should be hosted elsewhere, under a name other than OneRoom (findings 5 and 6).

**Then to build**
1. Hosting with HTTPS, and `/healthz` kept private.
2. Spam control and a rate limit that does not block shared phone-company addresses.
3. Backups, and a date to delete homeowner details. The file is not encrypted.
4. The link to the contractor list. The format is in `storm-intake/README.md`. It has not been tried with the contractor branch.
5. A phone or text option, and Spanish.
6. A fresh review by someone other than the builder. None has been done.

## Files

| File in `storm-intake/` | Job |
|---|---|
| `intake.py` | Commands: `serve` and `list` |
| `storm_intake/form.py` | Questions, checks and consent wording |
| `storm_intake/store.py` | The saved queue, duplicates and order |
| `storm_intake/server.py` | Web server, limits and error handling |
| `storm_intake/pages.py`, `page.css`, `page.js` | The pages and the phone script |
| `tests/` | Unit tests, load check and browser check |
| `README.md` | How to run it, and the hand-off format |
