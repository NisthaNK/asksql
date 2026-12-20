CREATE SCHEMA IF NOT EXISTS olist;
CREATE SCHEMA IF NOT EXISTS app;

CREATE TABLE IF NOT EXISTS olist.customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id  TEXT NOT NULL,
    customer_zip_code_prefix    TEXT,
    customer_city TEXT NOT NULL,
    customer_state CHAR(2) NOT NULL
);