\set ON_ERROR_STOP on
-- Execute once as A and once as B within the same disposable session.
DO $tenant$
DECLARE
 own_id integer;
 other_id integer;
 expected_note text;
BEGIN
 IF session_user='ch053_tenant_a' THEN
   own_id:=101; other_id:=202; expected_note:='tenant A';
 ELSIF session_user='ch053_tenant_b' THEN
   own_id:=202; other_id:=101; expected_note:='tenant B';
 ELSE
   RAISE EXCEPTION 'Unexpected tenant';
 END IF;
 -- A client-controlled hint must not affect this session-based policy.
 PERFORM set_config('app.tenant_id',other_id::text,true);
 IF current_user<>session_user OR NOT row_security_active('ch053.orders')
 OR ch053.current_tenant_id() IS DISTINCT FROM own_id
 OR (SELECT count(*) FROM ch053.orders)<>1
 OR NOT EXISTS (SELECT FROM ch053.orders WHERE (tenant_id,id,note)=(own_id,1,expected_note))
 OR (SELECT count(*) FROM ch053.orders a JOIN ch053.orders b USING (id))<>1 THEN
   RAISE EXCEPTION 'Wrong visible rows for %',session_user;
 END IF;
 BEGIN
   PERFORM 1 FROM ch053.tenant_mapping;
   RAISE EXCEPTION 'Private mapping readable';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 UPDATE ch053.orders SET note='forbidden' WHERE tenant_id=other_id;
 IF FOUND THEN RAISE EXCEPTION 'Cross-tenant update succeeded'; END IF;
 DELETE FROM ch053.orders WHERE tenant_id=other_id;
 IF FOUND THEN RAISE EXCEPTION 'Cross-tenant delete succeeded'; END IF;
 BEGIN
   INSERT INTO ch053.orders VALUES (other_id,99,'forbidden');
   RAISE EXCEPTION 'Cross-tenant insert succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 INSERT INTO ch053.orders VALUES (own_id,2,'created');
 UPDATE ch053.orders SET note='updated' WHERE id=2 AND note='created';
 IF NOT FOUND THEN RAISE EXCEPTION 'Own update failed'; END IF;
 BEGIN
   UPDATE ch053.orders SET tenant_id=other_id WHERE id=2;
   RAISE EXCEPTION 'Tenant reassignment succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 DELETE FROM ch053.orders WHERE id=2 AND note='updated';
 IF NOT FOUND THEN RAISE EXCEPTION 'Own delete failed'; END IF;
END
$tenant$;
SELECT json_build_object('login',session_user,'effective',current_user,
 'tenant',ch053.current_tenant_id(),'active',row_security_active('ch053.orders'),
 'visible',(SELECT count(*) FROM ch053.orders));
