# Storm 100x surge-readiness review (Claude)

Date: Sunday, Dec 27, 2026. Branch: `sim-claude-1227`. Read-only review.

## Short summary

**OneRoom cannot run this service on Monday. The storm call-back feature is not in it.**

- There is no call-back list, contractor signup, homeowner form, payment flow, or outgoing email or text code. Not in this branch, and not in the served release.
- What exists is a drafted offer outside the repo. It sells something different from the brief: a **Google Sheet set up for one contractor**, who types in their own missed calls. It does not collect homeowners or sell leads.
- So the first thing to break at 100x is not a server. It is one person, one inbox and hand setup.
- OneRoom's served app is private to one Windows PC and one owner. That is right for its job and wrong for a public storm intake.

**Recommendation:** do not put this on OneRoom before Monday. Sell the sheet as drafted, cap the number of setups, and keep public intake off this PC.

## What was reviewed

| Short name | What it is |
|---|---|
| (plain path) | This branch. 22 files. The only app code is one read-only room (`app/rooms/operations.py`, `operations.json`, `app/web/rooms/operations.js`) |
| `REL/` | The served release, `%LOCALAPPDATA%\OneRoom\live\releases\20261227-122427-273115-0d8279ff7e29`. `live\current.txt` names it. Read only |
| `OFFER/` | `Desktop\Codex Projects\Projects\first-customer-1226`. The drafted offer. Read only |

**Correction to the brief:** it says the source of the served app is this repo. This branch does not contain the server. There is no `app/server.py` here. A copy exists in the main checkout. I did not check whether it matches the release. Server findings below cite `REL/`, so a fix cannot be made on this branch as it stands.

## How things were verified

**Every finding is from reading code or files. No test was run.** This session refused permission for Python, curl and most shell commands. That means:

- No load numbers, response times, page sizes in bytes or password-hash timings were measured. None are given.
- I did not confirm the process on port 8768 is running, only which release it is set to serve.
- "Not found" means a text search of this branch and of `REL/app` returned nothing relevant. Searches in `REL/app` for storm, contractor, homeowner, roofing, plumb and HVAC hit only weather labels, sample data and unrelated room text.
- Items marked *inferred* follow from the code plus known Python or SQLite behavior. They need a test.

## Ranked findings

### 1. CRITICAL: the storm call-back service does not exist in OneRoom
- **What breaks:** everything in the brief's flow. A homeowner cannot ask for a call. A contractor cannot sign up, pay or receive a list.
- **Evidence:** not found in codebase (this branch or `REL/app`). The full list of server actions is at `REL/app/server.py:548-638` and `:1045-1156`. None is an intake, order or payment.
- **Who is hurt:** homeowners, contractors, Christian.
- **Fix:** do not advertise it as a OneRoom feature. Use the sheet offer for this storm.

### 2. CRITICAL: the brief and the drafted offer describe two different products
- **What breaks:** promises. The brief says homeowners ask for a call-back and contractors get the list. The offer page says the contractor or their office "types in each missed call" and that the list "doesn't fill itself in".
- **Evidence:** `OFFER/offer.html:38-40`; `OFFER/AD.md:9`.
- **Who is hurt:** contractors who think they are buying leads, and Christian when they ask for them. Homeowners too, if their details are sold without clear consent.
- **Fix:** Christian picks one product before anything is sent. The drafted one is safer: it holds no homeowner data on his side. Selling homeowner details needs consent wording and a legal check first.

### 3. CRITICAL: setup, sales and support all run through one person and one inbox
- **What breaks:** at 100x demand, requests queue in one mailbox. Each sale means a hand-made sheet, a voicemail greeting, a text template and 30 days of fixes by email.
- **Evidence:** the only call to action is a `mailto:` link (`OFFER/offer.html:28`, `:41`). Deliverables at `:38`. "Everything is done by email" at `:41`.
- **Who is hurt:** late buyers, who get silence during the storm. Then Christian, who also has class Monday at 6:15 PM.
- **Fix:** set a hard cap and a cut-off time. Prepare one master sheet to copy. Add an auto-reply that says "full" when it is. Hand over a self-serve copy instead of a custom setup.

### 4. CRITICAL: the served app cannot be reached by the public
- **What breaks:** any plan to send customers to it. It listens only on `127.0.0.1`. From other devices it accepts one Tailscale login. It refuses public Funnel traffic.
- **Evidence:** `REL/app/server.py:1185` (bind), `:989-1004` (who gets in), `:993` (Funnel refused), `REL/_tools/live.py:21` (port 8768).
- **Who is hurt:** every contractor and homeowner.
- **Fix:** keep this lock. **Do not open it up for the storm.** Private records live behind it. Public intake belongs on a separate hosted service.

### 5. HIGH: OneRoom's own rules forbid this service
- **What breaks:** a paid OneRoom feature that stores homeowners' details centrally breaks two written rules: no card prompt or paid tier, and no OneRoom server holding user data.
- **Evidence:** `_shared/rules.md:6-7`; `CONTEXT.md:9-10`; `README.md:5-6`.
- **Who is hurt:** Christian, on trust in the OneRoom promise.
- **Fix:** run the service as a separate product under its own name and page.

### 6. HIGH: one machine, one process, one disk, one power line
- **What breaks:** if the PC, its power or its internet fails, the whole app is gone. The PC is in the storm area.
- **Evidence:** a single `Server` in one process at `REL/_tools/live.py:403-407`; one SQLite file at `REL/_tools/live.py:403`. No replica or failover was found in the code read. Room records are sealed to this Windows user (`REL/app/vault.py:12-34`), so a copied database file alone will not open on another PC. A Backup room exists (`REL/app/rooms/backup.json:5`) and describes a file the owner makes and stores himself.
- **Who is hurt:** anyone relying on it, at the moment they need it.
- **Fix:** host any storm service off-site. Make and store a backup file before Monday either way.

### 7. HIGH: one lock covers almost every request, and new connections wait on it too
- **What breaks:** the server starts a thread per connection, but nearly all workspace actions run inside one lock. That includes reads. The accept loop also takes this lock through `service_actions`, so a slow request delays new connections, not just other actions. *(Inferred for the accept loop.)*
- **Evidence:** `REL/app/server.py:101` (lock), `:549` (held for the whole action), `:465-480` (session checks), `:1188-1190` (accept loop). Waiting connections are capped at 128 (`:1180`). No thread cap was found.
- **Who is hurt:** everyone at once. The app looks frozen.
- **Fix:** move cleanup to its own timer thread. Hold the lock only for session changes. Let reads run without it.

### 8. HIGH: signup and sign-in are slow on purpose, and run inside that lock with no limit
- **What breaks:** the password hash is heavy by design (scrypt, n=2^15, r=8, p=3, about 32 MB each). It runs while holding the lock, so logins go one at a time and block all other work. No limit on attempts was found. A crowd, or one script, can stall the app.
- **Evidence:** `REL/app/server.py:77-78` (hash), `:135-156` (login), `:549-552` (inside the lock). The only request limiter found covers one clip-sharing key: `REL/app/rooms/doomscroll.py:678-687`.
- **Who is hurt:** contractors signing in when the storm hits.
- **Fix:** hash before taking the lock. Add limits per address and per account.

### 9. HIGH: a save on bad signal can be lost or doubled
- **What breaks:** requests have no timeout, no retry and no offline queue. If a save reaches the server but the reply is lost, the user sees an error and taps again. The server makes a new ID each time, so the same caller is stored twice.
- **Evidence:** `REL/app/web/app.js:47-60` (single `fetch`, no timeout); `REL/app/server.py:348-357` (ID made on the server). Unsaved text lives in page memory only: `REL/app/web/rooms.js:49-50`.
- **Who is hurt:** contractors in the field. Also the homeowner who is called twice, or never.
- **Fix:** make the ID on the phone and send it with the save. Store unsent entries on the phone, then retry. Show "Saved on this phone, not sent yet".

### 10. MEDIUM: each save gets slower as the list grows
- **What breaks:** every save re-reads and decrypts the whole room, then sends it all back, inside the lock. At 100x records, both the wait and the download grow with each entry.
- **Evidence:** `REL/app/server.py:415` returns all items; `:332-339` decrypts each one; `REL/app/web/rooms.js:155-156` replaces the full list.
- **Who is hurt:** the busiest contractor, most of all on weak signal.
- **Fix:** return only the changed record. Page the list.

### 11. MEDIUM: SQLite runs on default settings
- **What breaks:** no `journal_mode` or `busy_timeout` is set for the main database. A second process writing at the same time can cause a wait, then a "Could not access local storage" error. *(Inferred. The live database file was not opened, so its stored journal mode is unknown.)*
- **Evidence:** `REL/app/server.py:102`, `:372`, `:549` (plain connects); `:1167-1168` (error). A search for both settings in `REL/app` found nothing.
- **Who is hurt:** anyone saving during a clash. The save fails and must be redone.
- **Fix:** turn on WAL, set a clear busy timeout, and retry short clashes. This matters less than finding 7, because the lock already lines up writes inside this process.

### 12. MEDIUM: a restart signs everyone out and wipes guest work
- **What breaks:** sessions and all guest records are held in memory. A crash or reboot clears them. Normal release swaps do keep sessions.
- **Evidence:** `REL/app/server.py:100`, `:348-354`; swap keeps them at `REL/_tools/live.py:242-247`.
- **Who is hurt:** anyone who picked "Continue as guest" to save time.
- **Fix:** store sessions on disk. Warn guests plainly before they type a customer's details.

### 13. MEDIUM: the page is heavy for weak signal, and nothing is cached
- **What breaks:** the app loads many script files, and every reply says `no-store`, so each reload fetches them again. The service worker handles only device media streams, so there is no offline page.
- **Evidence:** `REL/app/server.py:970` (`no-store`); `REL/app/web/app.js:1-13` (imports), with 1,284 lines in that file alone; `REL/app/web/device-sw.js:3-6`. The host video is also fetched at `REL/app/web/app.js:1268`. Size in bytes not measured.
- **Who is hurt:** anyone on one bar.
- **Fix:** for storm use, serve one small plain page. Cache fixed files.

### 14. MEDIUM: the offer is not live, and its wording expires when the storm starts
- **What breaks:** the sales window. The page needs a public link first, and the harness state file says nothing has been sent, published or paid.
- **Evidence:** `OFFER/AD.md:13-14`; `OFFER/LIST.md:3-4`; `claude-harness/STATE.md:24`. The state file is a Dec 26 record. I did not check Gmail or the web.
- **Who is hurt:** Christian.
- **Fix:** decide today, or save it for the next storm. Re-check the forecast before sending.

### 15. LOW: the one room on this branch does not help in a storm
- **What it does:** it shows fleet activity to the owner. If its feed is down it waits up to 15 seconds, then shows a clear message.
- **Evidence:** `app/rooms/operations.py:15-42`; `app/web/rooms/operations.js:42-44`.
- **Fix:** none needed for this service.

## Missing features

| Feature | Status | Closest existing piece |
|---|---|---|
| Call-back list | Not found in codebase | CRM room: `REL/app/rooms/crm.json`. It has name, phone, stage and consent. It has **no urgency field, address or job type**, and follow-up is a date with no time |
| Emergency-first sorting | Not found in codebase | CRM sorts by follow-up date, not urgency: `REL/app/web/rooms/crm.js:18-21` |
| Homeowner request form | Not found in codebase | None. No public endpoint exists |
| Contractor signup | Not found in codebase | Local account signup: `REL/app/server.py:142-148`. It makes a profile on this PC, not a customer account |
| Payment | Not found in codebase | Invoices room keeps records only: `REL/rooms/invoices/CONTEXT.md:6-13` |
| Email or text sending | Not found in codebase | None. CRM says "Nothing is sent from here": `REL/app/rooms/crm.json:5` |
| Delivery to several contractors | Not found in codebase | None |
| Job claiming, so two crews do not call the same home | Not found in codebase | None. Version checks stop overwrites only: `REL/app/server.py:407-414` |
| Public request limits or spam control | Not found in codebase | One clip-key limiter: `REL/app/rooms/doomscroll.py:678-687` |
| Offline entry | Not found in codebase | In-page drafts: `REL/app/web/rooms.js:49-50` |
| The sample Google Sheet | Not in `OFFER/` | The harness log says a working sample was made (`claude-harness/TRACE.md:1853`). Its location is not recorded there. Unverified |

## User experience under stress

### (a) Contractor on a phone, on a roof, calls piling up

**Today, with the drafted offer:**
1. If the page gets published, it should load well on weak signal. It is one short file with no outside images, fonts or scripts, and it has a phone layout (`OFFER/offer.html:5-24`).
2. The only button opens an email app. If email is not set up on that phone, it may do nothing useful. There is no form, phone number or text option (`:28`, `:41`).
3. They wait for Christian. The page gives no reply time, remaining spots or cut-off.
4. They pay "after you've seen it working" (`:37`). The page does not say how.
5. In the storm, someone still types in every missed call (`:39`). The busiest shops have the least time for that.
6. Two people editing one sheet, and using it with no signal, are not covered on the page. Test both on a real phone before selling.

**If they were sent to OneRoom:** they cannot reach it (finding 4). If they could, the first screen asks for an email and a 10-character password, and says the account is "on this device" (`REL/app/web/index.html:22-36`). After a failed save the text stays on screen, because the form clears only after success (`REL/app/web/rooms.js:243-244`). It is lost if the phone closes the tab. An ended session also clears drafts (`REL/app/web/app.js:57`, `REL/app/web/rooms.js:49`).

### (b) Homeowner, no power, one bar or none

1. There is nowhere for them to ask for help. No page, form, number or text line was found.
2. They call contractors directly and reach voicemail. The offer includes a greeting that asks for the right details (`OFFER/offer.html:38`). **That greeting is the only part of this service a homeowner ever touches.**
3. They get no confirmation, place in line or expected time.
4. Nothing works offline for them. A voice call or a text is the best route on weak signal, and neither is built.
5. Nothing tells them to call 911 or the power company for downed wires, gas or a tree on an occupied house. Put that first in the greeting and in the text template.

## Simulation results

`C:\Users\c10de\knowledge\simulations\storm-100x-20261227\results.md` **did not exist** when this review was finished. I checked at the start and again at the end. No finding here comes from the simulation.

## Suggested order of work

**Before Monday, no OneRoom code needed**
1. Choose the product: the sheet, not homeowner leads (finding 2).
2. Cap the setups and set a cut-off time (finding 3).
3. Find the sample sheet, make it the master copy, and test it on a phone with signal off.
4. Put the 911 and utility line at the top of the voicemail greeting and text.
5. Make a OneRoom backup file and store it off the PC (finding 6).

**After the storm, only if contractors paid**
1. Build a small hosted service, separate from OneRoom: one plain form, text-in, IDs made on the phone, request limits, and consent wording.
2. Fix findings 7, 8 and 9 in OneRoom anyway. They affect normal use too.
