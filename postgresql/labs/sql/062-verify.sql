\set ON_ERROR_STOP on
BEGIN;
\ir 062-guard.sql
DO $verify$
DECLARE
 seq_oid regclass;
 new_id bigint;
BEGIN
 IF (SELECT count(*) FROM ch062.orders)<>3 OR EXISTS (
   SELECT * FROM (VALUES
     (1::bigint,'ORD-001',10.25,'2026-01-01 00:00:01+00'::timestamptz),
     (2,'ORD-002',20.50,'2026-01-01 00:00:02+00'::timestamptz),
     (3,'ORD-003',30.75,'2026-01-01 00:00:03+00'::timestamptz)) v
   EXCEPT SELECT order_id,order_ref,amount,created_at FROM ch062.orders
 ) THEN RAISE EXCEPTION 'Wrong order data'; END IF;

 seq_oid := pg_get_serial_sequence('ch062.orders','order_id')::regclass;
 IF seq_oid IS DISTINCT FROM to_regclass('ch062.orders_order_id_seq') OR seq_oid IS NULL
 OR NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid='ch062.orders'::regclass
      AND attname='order_id' AND attidentity='d' AND atttypid='bigint'::regtype)
 OR (SELECT count(*) FROM pg_attribute WHERE attrelid='ch062.orders'::regclass
      AND attnum>0 AND NOT attisdropped AND attnotnull)<>4
 OR NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid='ch062.orders'::regclass
      AND contype='p' AND conkey=ARRAY[1]::smallint[])
 OR NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid='ch062.orders'::regclass
      AND contype='u' AND conkey=ARRAY[2]::smallint[])
 THEN RAISE EXCEPTION 'Unexpected identity or constraints'; END IF;

 IF EXISTS (SELECT FROM pg_class WHERE oid IN ('ch062.orders'::regclass,seq_oid)
            AND relowner<>'ch062_owner'::regrole)
 OR (SELECT nspowner FROM pg_namespace WHERE nspname='ch062')<>'ch062_owner'::regrole
 OR NOT EXISTS (SELECT FROM pg_namespace n CROSS JOIN LATERAL aclexplode(n.nspacl) a
               WHERE n.nspname='ch062' AND a.grantee='ch062_reader'::regrole
               AND a.privilege_type='USAGE' AND NOT a.is_grantable)
 OR NOT EXISTS (SELECT FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a
               WHERE c.oid='ch062.orders'::regclass AND a.grantee='ch062_reader'::regrole
               AND a.privilege_type='SELECT' AND NOT a.is_grantable)
 OR NOT has_schema_privilege('ch062_reader','ch062','USAGE')
 OR has_schema_privilege('ch062_reader','ch062','CREATE')
 OR NOT has_table_privilege('ch062_reader','ch062.orders','SELECT')
 OR has_table_privilege('ch062_reader','ch062.orders','DELETE,TRUNCATE,TRIGGER,REFERENCES,MAINTAIN')
 OR has_any_column_privilege('ch062_reader','ch062.orders','INSERT,UPDATE,REFERENCES')
 OR has_sequence_privilege('ch062_reader',seq_oid,'USAGE,UPDATE')
 OR EXISTS (SELECT FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a
            WHERE c.oid='ch062.orders'::regclass AND a.grantee=0)
 THEN RAISE EXCEPTION 'Unexpected owner or privileges'; END IF;

 IF NOT (SELECT last_value=3 AND is_called FROM ch062.orders_order_id_seq)
 THEN RAISE EXCEPTION 'Sequence state mismatch'; END IF;
 IF current_database()<>'ch062_source' THEN
   BEGIN
     INSERT INTO ch062.orders(order_id,order_ref,amount) VALUES (99,'NEGATIVE',-1);
     RAISE EXCEPTION 'Negative amount accepted';
   EXCEPTION WHEN check_violation THEN NULL;
   END;
   INSERT INTO ch062.orders(order_ref,amount) VALUES ('ORD-004',1) RETURNING order_id INTO new_id;
   IF new_id IS DISTINCT FROM 4 THEN RAISE EXCEPTION 'Expected generated ID 4'; END IF;
 END IF;
END
$verify$;
ROLLBACK;
-- The target's nextval call survives rollback. Never repeat on the same target.
SELECT 'source-verified' WHERE current_database()='ch062_source';
SELECT 'target-verified' WHERE current_database()<>'ch062_source'
 AND (SELECT count(*) FROM ch062.orders)=3
 AND (SELECT last_value=4 AND is_called FROM ch062.orders_order_id_seq);
