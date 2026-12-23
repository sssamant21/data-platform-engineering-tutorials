\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SELECT json_build_object('system_id',system_identifier::text,
 'database',current_database(),'recovering',pg_is_in_recovery(),
 'state',pg_get_wal_replay_pause_state(),'point',current_setting('recovery_target_name'),
 'timeline',current_setting('recovery_target_timeline'),'action',current_setting('recovery_target_action'),
 'replay_lsn',pg_last_wal_replay_lsn(),
 'markers',(SELECT json_object_agg(phase,point_name) FROM ch045.recovery_markers),
 'orders',(SELECT json_agg(json_build_array(order_id,status,amount::text) ORDER BY order_id)
           FROM ch045.orders))
FROM pg_control_system();
COMMIT;
