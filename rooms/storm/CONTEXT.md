# Storm call-back list

## Job
Keep a private, offline list for one local intake operator during a connectivity outage.
Supports [features 2 and 6](../../_shared/FEATURES-100.md).

## Inputs
- Open [index.html](index.html) directly from disk on a trusted device in a dedicated browser profile.
- Enter the requested trade, US phone and five-digit ZIP with the caller's permission.
- Follow the [privacy rules](../../_shared/rules.md).

## Process
Save locally. Review the oldest entry and remove it after handling the call.
Keep using the same browser, profile and file location. Avoid private browsing.

## Outputs
Pending entries stay in this browser's IndexedDB until removed or browser storage is cleared
or evicted. Anyone with access to that profile may see them. No account, sync, dispatch or delivery.

## Check
From the repository root, install the test-only dependency with
`npm install --no-save --no-package-lock --ignore-scripts fake-indexeddb@6.2.4`.
Run `node --test rooms/storm/test.cjs`. Use synthetic records only.
