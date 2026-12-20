CREATE SCHEMA IF NOT EXISTS olist;
CREATE SCHEMA IF NOT EXISTS app;

CREATE TABLE IF NOT EXISTS olist.customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id  TEXT NOT NULL,
    customer_zip_code_prefix    TEXT,
    customer_city TEXT NOT NULL,
    customer_state CHAR(2) NOT NULL
);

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