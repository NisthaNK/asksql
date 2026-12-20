BEGIN;                                                    -- start a transaction: everything below succeeds together or nothing changes

TRUNCATE olist.customers, olist.orders, olist.products, olist.sellers, olist.product_category_name_translation, olist.geolocation, olist.order_items, olist.order_payments, olist.order_reviews RESTART IDENTITY;   -- empty the tables first so re-running never creates duplicates (all listed together because tables point to each other); RESTART IDENTITY makes geolocation_id start from 1 again

COPY olist.customers (                                    -- bulk-load rows from a CSV file into the customers table
    customer_id, customer_unique_id,                      -- CSV column 1 and 2 go into these table columns
    customer_zip_code_prefix, customer_city, customer_state -- CSV columns 3, 4 and 5 go into these table columns
)
FROM '/data/olist_customers_dataset.csv'                  -- path INSIDE the container (your ./data folder is mounted there)
WITH (FORMAT csv, HEADER true);                           -- file is CSV with quoted values; HEADER true = skip the first line (column names)

COPY olist.orders (                                       -- bulk-load rows from a CSV file into the orders table
    order_id, customer_id, order_status,                  -- CSV columns 1 to 3
    order_purchase_timestamp, order_approved_at,          -- CSV columns 4 and 5
    order_delivered_carrier_date,                         -- CSV column 6
    order_delivered_customer_date,                        -- CSV column 7
    order_estimated_delivery_date                         -- CSV column 8
)
FROM '/data/olist_orders_dataset.csv'                     -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line; empty unquoted fields become NULL

COPY olist.products (                                     -- bulk-load rows from a CSV file into the products table
    product_id, product_category_name,                    -- CSV columns 1 and 2
    product_name_lenght, product_description_lenght,      -- CSV columns 3 and 4
    product_photos_qty, product_weight_g,                 -- CSV columns 5 and 6
    product_length_cm, product_height_cm, product_width_cm -- CSV columns 7, 8 and 9
)
FROM '/data/olist_products_dataset.csv'                   -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line; empty unquoted fields become NULL

COPY olist.sellers (                                      -- bulk-load rows from a CSV file into the sellers table
    seller_id, seller_zip_code_prefix,                    -- CSV columns 1 and 2
    seller_city, seller_state                             -- CSV columns 3 and 4
)
FROM '/data/olist_sellers_dataset.csv'                    -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line; empty unquoted fields become NULL

COPY olist.product_category_name_translation (            -- bulk-load rows from a CSV file into the category translation table
    product_category_name,                                -- CSV column 1 (Portuguese name)
    product_category_name_english                         -- CSV column 2 (English name)
)
FROM '/data/product_category_name_translation.csv'        -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line (the hidden BOM mark sits inside it and is skipped)

COPY olist.geolocation (                                  -- bulk-load rows from a CSV file into the geolocation table (geolocation_id is left out: Postgres fills it in)
    geolocation_zip_code_prefix,                          -- CSV column 1
    geolocation_lat, geolocation_lng,                     -- CSV columns 2 and 3
    geolocation_city, geolocation_state                   -- CSV columns 4 and 5
)
FROM '/data/olist_geolocation_dataset.csv'                -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line

COPY olist.order_items (                                  -- bulk-load rows from a CSV file into the order_items table (needs orders, products and sellers loaded above)
    order_id, order_item_id,                              -- CSV columns 1 and 2
    product_id, seller_id,                                -- CSV columns 3 and 4
    shipping_limit_date,                                  -- CSV column 5
    price, freight_value                                  -- CSV columns 6 and 7
)
FROM '/data/olist_order_items_dataset.csv'                -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line

COPY olist.order_payments (                               -- bulk-load rows from a CSV file into the order_payments table (needs orders loaded above)
    order_id, payment_sequential,                         -- CSV columns 1 and 2
    payment_type, payment_installments,                   -- CSV columns 3 and 4
    payment_value                                         -- CSV column 5
)
FROM '/data/olist_order_payments_dataset.csv'             -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line

COPY olist.order_reviews (                                -- bulk-load rows from a CSV file into the order_reviews table (needs orders loaded above)
    review_id, order_id,                                  -- CSV columns 1 and 2
    review_score,                                         -- CSV column 3
    review_comment_title, review_comment_message,         -- CSV columns 4 and 5 (often empty, loaded as NULL)
    review_creation_date, review_answer_timestamp         -- CSV columns 6 and 7
)
FROM '/data/olist_order_reviews_dataset.csv'              -- path inside the container
WITH (FORMAT csv, HEADER true);                           -- CSV with a header line; quoted comments may span several lines

COMMIT;                                                   -- save everything permanently
