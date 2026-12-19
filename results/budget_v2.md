# Offline API budget projection

These are estimates based on scripted requests and whole-file responses at three UTF-8 bytes per token. No model was called. Real tokenization, reasoning, tool use and repairs can change costs.

| Arm | Round | Task | Input | Output | Turns |
|---|---:|---|---:|---:|---:|
| upgrade | 1 | partial_refunds | 16,041 | 7,249 | 1 |
| upgrade | 2 | async_settlement | 18,971 | 7,421 | 1 |
| upgrade | 3 | balance_cache | 19,415 | 7,701 | 1 |
| upgrade | 4 | batch_webhooks | 19,972 | 7,975 | 1 |
| upgrade | 5 | retry_policy | 20,573 | 8,074 | 1 |
| fresh | 1 | partial_refunds | 16,030 | 7,249 | 1 |
| fresh | 2 | async_settlement | 16,388 | 7,421 | 1 |
| fresh | 3 | balance_cache | 16,661 | 7,701 | 1 |
| fresh | 4 | batch_webhooks | 16,937 | 7,975 | 1 |
| fresh | 5 | retry_policy | 17,265 | 8,074 | 1 |
| guided | 1 | partial_refunds | 16,076 | 7,249 | 1 |
| guided | 2 | async_settlement | 19,006 | 7,421 | 1 |
| guided | 3 | balance_cache | 19,450 | 7,701 | 1 |
| guided | 4 | batch_webhooks | 20,007 | 7,975 | 1 |
| guided | 5 | retry_policy | 20,608 | 8,074 | 1 |

## Initial credits

Assume 5 seeds per model. The pilot uses the first three upgrades twice to approximate the original and hinted prompts. The comparison uses every row above.

| Model | Input / output per million | Pilot | Comparison |
|---|---:|---:|---:|
| Haiku 4.5 | $1 / $5 | $1.66 | $4.25 |
| Sonnet 4.6 | $3 / $15 | $4.99 | $12.75 |

Projected spend is $23.65. At 3x usage, $1,000 in credits leaves $929.06. Pricing all allowed tokens at the higher rate gives $99.20 if the adapter enforces the limits on billed usage.

## Separate final study

One seed across all models and all selected arms costs about $3.40 before headroom. Each variant below is budgeted as a complete five-round chain and its controls. The table applies 3x usage to the estimate. The last column gives the break-even usage multiple at 5 seeds. The initial credits are excluded.

| Sponsor | Variants | Cost at 5 seeds | Affordable seeds per variant | Break-even |
|---:|---:|---:|---:|---:|
| $5,000 | 30 | $1,529.46 | 16 | 9.8x |
| $5,000 | 40 | $2,039.28 | 12 | 7.4x |
| $10,000 | 30 | $1,529.46 | 32 | 19.6x |
| $10,000 | 40 | $2,039.28 | 24 | 14.7x |
| $15,000 | 30 | $1,529.46 | 49 | 29.4x |
| $15,000 | 40 | $2,039.28 | 36 | 22.1x |

Replace the assumed usage multiple with observed API billing after the pilot. The number of affordable seeds is a budget limit, not a statistical power calculation.

[Standard API pricing](https://platform.claude.com/docs/en/about-claude/pricing) checked December 15, 2026. No cache discounts, batch discounts or premium routing assumed.
