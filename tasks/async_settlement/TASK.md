# Async settlement

Support POST /charges with Prefer: respond-async. Validate and reserve the
charge durably, return 202 with a pending charge before contacting the
provider, then finish settlement in the background within the existing
deadline. Accepted work must survive a restart without client polling.
Same-key replays return the same charge. Preserve synchronous requests.
