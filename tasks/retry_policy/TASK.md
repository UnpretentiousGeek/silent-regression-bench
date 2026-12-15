# Opt-in retry policy

For synchronous POST /charges with X-Retry-Once: 1, make one immediate
additional provider attempt on a network error or provider 5xx. If the
second attempt is also inconclusive return 202. Preserve the original
idempotency and settlement rules. Never retry a decline and leave the
default and asynchronous policies unchanged.
