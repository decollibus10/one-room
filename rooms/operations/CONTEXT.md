# Operations

Private read-only activity room for the [1room.dev bot organization](../../_shared/BOT-ORGANIZATION.md).

Operations uses the existing verified owner profile check and fails closed when the owner pin is missing. A signed-in guest or another profile receives no fleet data. The only source is the existing Fleet View hub on loopback, fetched on opening or refreshing the room.

The hub reports top-level T3 Code threads grouped by activity. Device coverage is explicit. A device with no fresh report has unknown activity. The organizational seats describe responsibilities. The feed does not identify seat assignments or providers outside T3 Code.

Verify with the owner profile and an available hub. Confirm that an unrelated profile and a guest cannot trigger a hub request. Confirm the unavailable state with the hub stopped or a synthetic failed response.
