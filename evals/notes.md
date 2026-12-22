# Eval notes (first run, qwen2.5-coder:7b, no retries)

| # | Question | Ran? | Correct? | Failure type |
|---|---|---|---|---|
| 1 | Top 5 states by number of customers | yes | no | semantic: COUNT(customer_id) counts orders, should be COUNT(DISTINCT customer_unique_id) |
| 2 | Which city has the most customers? | yes | partly | semantic: same customer_id issue |
| 3 | Average order value by payment type | no | – | hallucinated column order_value (real: payment_value); also ambiguous meaning |
| 4 | Top 5 categories in English by items sold | no | – | wrong table: English name is in product_category_name_translation |
| 5 | Best-reviewed sellers (≥50 reviews) | no | – | wrong join path: sellers → order_items → orders |
| 6 | Orders delivered late | yes | yes (7,827) | – |