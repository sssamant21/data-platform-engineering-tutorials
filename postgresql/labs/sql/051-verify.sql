\set ON_ERROR_STOP on
-- Included from 051-provision.sql only. All SQL here uses the same open transaction.
SELECT 1 / CASE WHEN :'source_guard'='1' AND current_user='lab_admin'
 AND current_database()='ops_lab' THEN 1 ELSE 0 END AS guarded \gset
DO $verify$
DECLARE
  principal text;
  grp text;
  tbl text;
  priv text;
  wanted boolean;
BEGIN
  IF (SELECT count(*) FROM pg_roles WHERE left(rolname,6)='ch051_') <> 5
     OR EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch051_'
       AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
            OR rolcanlogin <> (rolname IN ('ch051_reader','ch051_writer'))))
     OR (SELECT nspowner FROM pg_namespace WHERE nspname='ch051')
        IS DISTINCT FROM 'ch051_owner'::regrole::oid THEN
    RAISE EXCEPTION 'Unexpected role attributes or schema owner';
  END IF;
  FOREACH principal IN ARRAY ARRAY['ch051_reader','ch051_writer'] LOOP
    grp := principal || '_group';
    IF (SELECT count(*) FROM pg_auth_members WHERE member=principal::regrole) <> 1
       OR NOT EXISTS (SELECT FROM pg_auth_members WHERE member=principal::regrole
          AND roleid=grp::regrole AND inherit_option AND NOT set_option AND NOT admin_option)
       OR NOT pg_has_role(principal::name,grp,'USAGE')
       OR pg_has_role(principal::name,grp,'SET')
       OR pg_has_role(principal::name,'ch051_owner','MEMBER')
       OR NOT has_schema_privilege(principal::name,'ch051','USAGE')
       OR has_schema_privilege(principal::name,'ch051','CREATE')
       OR has_sequence_privilege(principal::name,'ch051.events_id_seq','USAGE,SELECT,UPDATE') THEN
      RAISE EXCEPTION 'Unexpected effective access for %', principal;
    END IF;
    FOREACH tbl IN ARRAY ARRAY['ch051.events','ch051.after_default_grants'] LOOP
      IF (SELECT relowner FROM pg_class WHERE oid=tbl::regclass)
         IS DISTINCT FROM 'ch051_owner'::regrole::oid THEN
        RAISE EXCEPTION 'Wrong table owner for %', tbl;
      END IF;
      FOREACH priv IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'] LOOP
        wanted := priv='SELECT' OR (principal='ch051_writer' AND priv IN ('INSERT','UPDATE','DELETE'));
        IF has_table_privilege(principal::name,tbl,priv) IS DISTINCT FROM wanted THEN
          RAISE EXCEPTION 'Unexpected % privilege for % on %',priv,principal,tbl;
        END IF;
      END LOOP;
    END LOOP;
  END LOOP;
END
$verify$;
SELECT 'matrix-ok';
SELECT json_build_object('member',r.rolname,'group',g.rolname,'inherit',m.inherit_option,
 'set',m.set_option,'admin',m.admin_option)
FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member JOIN pg_roles g ON g.oid=m.roleid
WHERE r.rolname IN ('ch051_reader','ch051_writer') ORDER BY r.rolname;
SELECT json_build_object('creator',defaclrole::regrole::text,'schema',defaclnamespace::regnamespace::text,
 'kind',defaclobjtype,'grants',(SELECT json_agg(json_build_array(g.grantee::regrole::text,
    g.privilege_type,g.is_grantable,g.grantor::regrole::text)
    ORDER BY g.grantee::regrole::text COLLATE "C",g.privilege_type COLLATE "C")
    FROM aclexplode(defaclacl) AS g)) FROM pg_default_acl
WHERE defaclrole='ch051_owner'::regrole AND defaclnamespace='ch051'::regnamespace AND defaclobjtype='r';

SET LOCAL ROLE ch051_reader;
DO $reader$
DECLARE
  statement_text text;
BEGIN
  IF current_user <> 'ch051_reader' OR session_user <> 'lab_admin'
     OR (SELECT payload FROM ch051.events WHERE id=1) IS DISTINCT FROM 'seed'
     OR (SELECT payload FROM ch051.after_default_grants WHERE id=1) IS DISTINCT FROM 'seed' THEN
    RAISE EXCEPTION 'Reader context or visibility mismatch';
  END IF;
  FOREACH statement_text IN ARRAY ARRAY[
    'INSERT INTO ch051.events(payload) VALUES (''unexpected'')',
    'UPDATE ch051.events SET payload=''unexpected'' WHERE id=1',
    'DELETE FROM ch051.events WHERE id=1',
    'INSERT INTO ch051.after_default_grants VALUES (2,''unexpected'')',
    'CREATE TABLE ch051.unexpected(id integer)'
  ] LOOP
    BEGIN
      EXECUTE statement_text;
      RAISE EXCEPTION 'Unexpected reader success for %',statement_text;
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
  END LOOP;
END
$reader$;
SELECT 'reader-ok';
RESET ROLE;

SET LOCAL ROLE ch051_writer;
DO $writer$
DECLARE
  new_id bigint;
  statement_text text;
BEGIN
  IF current_user <> 'ch051_writer' OR session_user <> 'lab_admin'
     OR (SELECT payload FROM ch051.events WHERE id=1) IS DISTINCT FROM 'seed' THEN
    RAISE EXCEPTION 'Writer context or visibility mismatch';
  END IF;
  INSERT INTO ch051.events(payload) VALUES ('created') RETURNING id INTO STRICT new_id;
  UPDATE ch051.events SET payload='updated' WHERE id=new_id AND payload='created';
  IF NOT FOUND THEN RAISE EXCEPTION 'Writer update failed'; END IF;
  DELETE FROM ch051.events WHERE id=new_id AND payload='updated';
  IF NOT FOUND THEN RAISE EXCEPTION 'Writer delete failed'; END IF;
  INSERT INTO ch051.after_default_grants VALUES (2,'future');
  UPDATE ch051.after_default_grants SET payload='changed' WHERE id=2;
  IF NOT FOUND THEN RAISE EXCEPTION 'Future update failed'; END IF;
  DELETE FROM ch051.after_default_grants WHERE id=2 AND payload='changed';
  IF NOT FOUND THEN RAISE EXCEPTION 'Future delete failed'; END IF;
  FOREACH statement_text IN ARRAY ARRAY[
    'CREATE TABLE ch051.unexpected(id integer)',
    'TRUNCATE ch051.events',
    'DROP TABLE ch051.events',
    'SELECT nextval(''ch051.events_id_seq'')'
  ] LOOP
    BEGIN
      EXECUTE statement_text;
      RAISE EXCEPTION 'Unexpected writer success for %',statement_text;
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
  END LOOP;
END
$writer$;
SELECT 'writer-ok';
RESET ROLE;
