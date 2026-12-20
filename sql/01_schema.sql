CREATE SCHEMA IF NOT EXISTS olist;                                     -- folder (schema) that holds the Olist dataset tables, created only if missing
CREATE SCHEMA IF NOT EXISTS app;                                       -- folder (schema) for the app's own tables (jobs, conversations later)

CREATE TABLE IF NOT EXISTS olist.customers (                           -- create the customers table in the olist schema, only if it doesn't exist yet
    customer_id TEXT PRIMARY KEY,                                      -- id of the customer for ONE order; PRIMARY KEY = no duplicates, never empty
    customer_unique_id TEXT NOT NULL,                                  -- id of the real person; the same person has many customer_ids (one per order)
    customer_zip_code_prefix TEXT,                                     -- first 5 digits of the zip code; TEXT (not number) so leading zeros survive
    customer_city TEXT NOT NULL,                                       -- city name, lower case and without accents in the source data
    customer_state CHAR(2) NOT NULL                                    -- two-letter Brazilian state code, e.g. SP
);                                                                     -- end of the customers table definition

CREATE TABLE IF NOT EXISTS olist.orders (                              -- create the orders table in the olist schema, only if it doesn't exist yet
    order_id TEXT PRIMARY KEY,                                         -- unique id of each order; PRIMARY KEY = no duplicates, never empty
    customer_id TEXT NOT NULL REFERENCES olist.customers(customer_id), -- who placed the order; FOREIGN KEY: must match an existing customers row
    order_status TEXT NOT NULL,                                        -- where the order is now (delivered, shipped, canceled, ...)
    order_purchase_timestamp TIMESTAMP NOT NULL,                       -- when the customer placed the order (no time zone, as decided)
    order_approved_at TIMESTAMP,                                       -- when payment was approved; can be empty if never approved
    order_delivered_carrier_date TIMESTAMP,                            -- when the seller handed it to the courier; empty if not yet
    order_delivered_customer_date TIMESTAMP,                           -- when the customer received it; empty if not delivered
    order_estimated_delivery_date TIMESTAMP NOT NULL                   -- delivery date promised to the customer at purchase
);                                                                     -- end of the orders table definition

CREATE TABLE IF NOT EXISTS olist.products (                            -- create the products table in the olist schema, only if it doesn't exist yet
    product_id TEXT PRIMARY KEY,                                       -- unique id of each product; PRIMARY KEY = no duplicates, never empty
    product_category_name TEXT,                                        -- category in Portuguese; can be empty (NULL) for some products
    product_name_lenght INTEGER,                                       -- number of characters in the product name (spelling "lenght" kept from the source CSV)
    product_description_lenght INTEGER,                                -- number of characters in the product description (same source spelling)
    product_photos_qty INTEGER,                                        -- how many photos the listing has
    product_weight_g INTEGER,                                          -- weight in grams
    product_length_cm INTEGER,                                         -- package length in centimetres
    product_height_cm INTEGER,                                         -- package height in centimetres
    product_width_cm INTEGER                                           -- package width in centimetres
);                                                                     -- end of the products table definition

CREATE TABLE IF NOT EXISTS olist.sellers (                             -- create the sellers table in the olist schema, only if it doesn't exist yet
    seller_id TEXT PRIMARY KEY,                                        -- unique id of each seller; PRIMARY KEY = no duplicates, never empty
    seller_zip_code_prefix TEXT,                                       -- first 5 digits of the seller's zip code; TEXT so leading zeros survive
    seller_city TEXT NOT NULL,                                         -- city the seller is based in
    seller_state CHAR(2) NOT NULL                                      -- two-letter Brazilian state code, e.g. SP
);                                                                     -- end of the sellers table definition

CREATE TABLE IF NOT EXISTS olist.product_category_name_translation (   -- create the category translation table, only if it doesn't exist yet
    product_category_name TEXT PRIMARY KEY,                            -- category name in Portuguese; PRIMARY KEY = each category appears once
    product_category_name_english TEXT NOT NULL                        -- the same category in English
);                                                                     -- end of the product_category_name_translation table definition

CREATE TABLE IF NOT EXISTS olist.geolocation (                         -- create the geolocation table in the olist schema, only if it doesn't exist yet
    geolocation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,    -- row id that Postgres fills in itself (1, 2, 3...); the CSV has no unique column to use
    geolocation_zip_code_prefix TEXT NOT NULL,                         -- first 5 digits of the zip code; repeats on many rows; TEXT so leading zeros survive
    geolocation_lat DOUBLE PRECISION NOT NULL,                         -- latitude (north-south position), a decimal number
    geolocation_lng DOUBLE PRECISION NOT NULL,                         -- longitude (east-west position), a decimal number
    geolocation_city TEXT NOT NULL,                                    -- city name for this point
    geolocation_state CHAR(2) NOT NULL                                 -- two-letter Brazilian state code, e.g. SP
);                                                                     -- end of the geolocation table definition

CREATE TABLE IF NOT EXISTS olist.order_items (                         -- create the order_items table in the olist schema, only if it doesn't exist yet
    order_id TEXT NOT NULL REFERENCES olist.orders(order_id),          -- which order this item belongs to; FOREIGN KEY: must match an existing orders row
    order_item_id INTEGER NOT NULL,                                    -- item number inside the order (1, 2, 3...); only unique together with order_id
    product_id TEXT NOT NULL REFERENCES olist.products(product_id),    -- which product was bought; FOREIGN KEY to products
    seller_id TEXT NOT NULL REFERENCES olist.sellers(seller_id),       -- which seller sold it; FOREIGN KEY to sellers
    shipping_limit_date TIMESTAMP NOT NULL,                            -- last date/time the seller may hand the item to the courier
    price NUMERIC(10,2) NOT NULL,                                      -- item price; NUMERIC (exact decimal) because float can round money wrongly
    freight_value NUMERIC(10,2) NOT NULL,                              -- shipping cost charged for this item
    PRIMARY KEY (order_id, order_item_id)                              -- the pair is the key: one row per item per order, no repeated pair
);                                                                     -- end of the order_items table definition

CREATE TABLE IF NOT EXISTS olist.order_payments (                      -- create the order_payments table in the olist schema, only if it doesn't exist yet
    order_id TEXT NOT NULL REFERENCES olist.orders(order_id),          -- which order was paid; FOREIGN KEY: must match an existing orders row
    payment_sequential INTEGER NOT NULL,                               -- payment number inside the order (1, 2, 3...) when paid in several parts
    payment_type TEXT NOT NULL,                                        -- how it was paid: credit_card, boleto, voucher, debit_card or not_defined
    payment_installments INTEGER NOT NULL,                             -- in how many installments the customer chose to pay
    payment_value NUMERIC(10,2) NOT NULL,                              -- amount of this payment; NUMERIC (exact decimal) for money
    PRIMARY KEY (order_id, payment_sequential)                         -- the pair is the key: one row per payment part per order
);                                                                     -- end of the order_payments table definition

CREATE TABLE IF NOT EXISTS olist.order_reviews (                       -- create the order_reviews table in the olist schema, only if it doesn't exist yet
    review_id TEXT NOT NULL,                                           -- id of the review; NOT unique alone (789 ids are reused for different orders)
    order_id TEXT NOT NULL REFERENCES olist.orders(order_id),          -- which order was reviewed; FOREIGN KEY: must match an existing orders row
    review_score SMALLINT NOT NULL CHECK (review_score BETWEEN 1 AND 5), -- stars given, 1 to 5; CHECK makes Postgres reject any other number
    review_comment_title TEXT,                                         -- optional short title; empty (NULL) when the customer wrote none
    review_comment_message TEXT,                                       -- optional free-text comment; may contain line breaks; NULL when none
    review_creation_date TIMESTAMP NOT NULL,                           -- when the satisfaction survey was sent to the customer
    review_answer_timestamp TIMESTAMP NOT NULL,                        -- when the customer answered the survey
    PRIMARY KEY (review_id, order_id)                                  -- the pair is the key: it is unique in the data, review_id alone is not
);                                                                     -- end of the order_reviews table definition