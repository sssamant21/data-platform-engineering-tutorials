\set ON_ERROR_STOP on
-- Require the current fixture session and its committed before marker.
BEGIN;
SELECT 1 / count(*) AS ok FROM pg_temp.drill_045 d
JOIN ch045.recovery_markers m USING (point_name)
WHERE d.point_name=:'point' AND phase='before' AND :'target_lsn'::pg_lsn > '0/0'::pg_lsn \gset
UPDATE ch045.orders SET status='corrupted'
WHERE order_id BETWEEN 1 AND 100 AND status='valid';
SELECT 1 / CASE WHEN :ROW_COUNT = 100 THEN 1 ELSE 0 END AS ok \gset
INSERT INTO ch045.recovery_markers VALUES ('after', :'point');
COMMIT;
SELECT pg_current_wal_flush_lsn() AS incident_flush \gset
-- Separate legitimate order committed after the bad update.
INSERT INTO ch045.orders VALUES (1001,'valid',12.34);
SELECT pg_current_wal_flush_lsn() AS late_flush \gset
SELECT pg_switch_wal() AS switch_lsn \gset
SELECT json_build_object('system_id',system_identifier::text,'point',:'point',
 'primary_start',extract(epoch FROM pg_postmaster_start_time())::text,
 'target_lsn',:'target_lsn','segment',pg_walfile_name(:'target_lsn'::pg_lsn - 1::numeric),
 'segment_bytes',pg_size_bytes(current_setting('wal_segment_size')),
 'incident_flush',:'incident_flush','late_flush',:'late_flush','switch_lsn',:'switch_lsn',
 'markers',(SELECT json_object_agg(phase,point_name) FROM ch045.recovery_markers),
 'orders',(SELECT json_agg(json_build_array(order_id,status,amount::text) ORDER BY order_id)
           FROM ch045.orders))
FROM pg_control_system();
