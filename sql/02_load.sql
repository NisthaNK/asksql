BEGIN;                                                    -- start a transaction: everything below succeeds together or nothing changes

TRUNCATE olist.customers, olist.orders;                   -- empty the tables first so re-running the script never creates duplicates (listed together because orders points to customers)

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

COMMIT;                                                   -- save everything permanently
