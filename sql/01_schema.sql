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