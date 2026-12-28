-- Fresh, disposable PostgreSQL 17 database only. Run with psql -X -v ON_ERROR_STOP=1.
BEGIN;
DO $$
BEGIN
  IF current_database() <> 'orders_lab'
     OR current_setting('server_version_num')::int / 10000 <> 17
     OR current_setting('wal_level') <> 'logical' THEN
    RAISE EXCEPTION 'Expected orders_lab on PostgreSQL 17 with logical WAL';
  END IF;
END $$;

CREATE SCHEMA checkout;
CREATE TABLE checkout.orders (
    order_id text PRIMARY KEY CHECK (order_id <> ''),
    amount_cents bigint NOT NULL CHECK (amount_cents >= 0),
    currency text NOT NULL CHECK (currency = 'USD'),
    UNIQUE (order_id, amount_cents, currency)
);
CREATE TABLE checkout.outbox (
    event_id text PRIMARY KEY CHECK (event_id <> ''),
    order_id text NOT NULL UNIQUE,
    amount_cents bigint NOT NULL,
    currency text NOT NULL,
    FOREIGN KEY (order_id, amount_cents, currency)
        REFERENCES checkout.orders (order_id, amount_cents, currency)
);
CREATE FUNCTION checkout.accept_order(p_order text, p_event text, p_cents bigint)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO checkout.orders VALUES (p_order, p_cents, 'USD');
    INSERT INTO checkout.outbox VALUES (p_event, p_order, p_cents, 'USD');
END $$;
REVOKE ALL ON FUNCTION checkout.accept_order(text, text, bigint) FROM PUBLIC;
CREATE PUBLICATION orders_acceptance FOR TABLE checkout.outbox WITH (publish = 'insert');
COMMIT;
