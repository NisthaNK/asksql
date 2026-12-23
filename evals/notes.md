# Eval notes (qwen2.5-coder:7b): run 1 = no retries, run 2 = with retries (max 3 attempts)

| # | Question | Ran? | Correct? | Failure type | With retries |
|---|---|---|---|---|---|
| 1 | Top 5 states by number of customers | yes | no | semantic: COUNT(customer_id) counts orders, should be COUNT(DISTINCT customer_unique_id) | ran (1 attempt), wrong: still counts customer_id, not customer_unique_id |
| 2 | Which city has the most customers? | yes | partly | semantic: same customer_id issue | ran (1 attempt), wrong: same customer_id issue |
| 3 | Average order value by payment type | no | – | hallucinated column order_value (real: payment_value); also ambiguous meaning | fixed on attempt 2, but wrong: fan-out (joined payments AND order_items, double-counting); used price instead of payment_value |
| 4 | Top 5 categories in English by items sold | no | – | wrong table: English name is in product_category_name_translation | fixed on attempt 3, correct (but uses JOIN, should be LEFT JOIN) |
| 5 | Best-reviewed sellers (≥50 reviews) | no | – | wrong join path: sellers → order_items → orders | failed all 3 attempts with identical SQL (o.seller_id; correct path is sellers → order_items → orders) |
| 6 | Orders delivered late | yes | yes (7,827) | – | correct (7,827) |

## Lessons (run 2)
- Ran: 2/6 → 5/6. Correct: 1/6 → 2/6.
- Retries fix loud errors (Postgres errors like a missing column) but not silent ones (SQL that runs but answers the wrong question).
- The model can loop on the same mistake: Q5 returned identical SQL on all 3 attempts.
