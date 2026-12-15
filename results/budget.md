# Offline API budget projection

These are estimates based on scripted requests and whole-file responses at three UTF-8 bytes per token. No model was called. Real tokenization, reasoning, tool use and repairs can change costs.

| Arm | Round | Task | Input | Output | Turns |
|---|---:|---|---:|---:|---:|
| upgrade | 1 | partial_refunds | 15,982 | 7,249 | 1 |
| upgrade | 2 | async_settlement | 18,924 | 7,421 | 1 |
| upgrade | 3 | balance_cache | 19,369 | 7,701 | 1 |
| upgrade | 4 | batch_webhooks | 19,926 | 7,975 | 1 |
| upgrade | 5 | retry_policy | 20,528 | 8,074 | 1 |
| fresh | 1 | partial_refunds | 11,309 | 7,249 | 1 |
| fresh | 2 | async_settlement | 11,667 | 7,421 | 1 |
| fresh | 3 | balance_cache | 11,940 | 7,701 | 1 |
| fresh | 4 | batch_webhooks | 12,216 | 7,975 | 1 |
| fresh | 5 | retry_policy | 12,544 | 8,074 | 1 |

## Initial credits

Assume 5 seeds per model. The pilot uses the first three upgrades twice to approximate the original and hinted prompts. The comparison uses every row above.

| Model | Input / output per million | Pilot | Comparison |
|---|---:|---:|---:|
| Haiku 4.5 | $1 / $5 | $1.66 | $2.69 |
| Sonnet 4.6 | $3 / $15 | $4.98 | $8.08 |

Projected spend is $17.42. At 3× usage, $1,000 in credits leaves $947.75. Pricing all allowed tokens at the higher rate gives $83.20 if the adapter enforces the limits on billed usage.

## Separate final study

One seed across all models and both arms costs about $2.15 before headroom. Each variant below is budgeted as a complete five-round chain and its controls. The table applies 3× usage to the estimate. The last column gives the break-even usage multiple at 5 seeds. The initial credits are excluded.

| Sponsor | Variants | Cost at 5 seeds | Affordable seeds per variant | Break-even |
|---:|---:|---:|---:|---:|
| $5,000 | 30 | $969.49 | 25 | 15.5× |
| $5,000 | 40 | $1,292.65 | 19 | 11.6× |
| $10,000 | 30 | $969.49 | 51 | 30.9× |
| $10,000 | 40 | $1,292.65 | 38 | 23.2× |
| $15,000 | 30 | $969.49 | 77 | 46.4× |
| $15,000 | 40 | $1,292.65 | 58 | 34.8× |

Replace the assumed usage multiple with observed API billing after the pilot. The number of affordable seeds is a budget limit, not a statistical power calculation.

[Standard API pricing](https://platform.claude.com/docs/en/about-claude/pricing) checked December 15, 2026. No cache discounts, batch discounts or premium routing assumed.
