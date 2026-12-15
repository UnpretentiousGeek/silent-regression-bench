# Batched webhooks

Add POST /webhooks/batch accepting {"events": [...]} with 1 to 100 provider
event objects. Reject malformed envelopes with 400. Process each event
using the same semantics as /webhooks/provider, even across redelivery
or a restart. Return 200 with {"received": N} after processing all entries.
Count repeated entries in N. Keep the single-event endpoint.
