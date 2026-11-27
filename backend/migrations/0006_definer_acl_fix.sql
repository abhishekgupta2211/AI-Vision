-- 0006 fix definer function privileges. Header: expand
-- 0003-0005 ran REVOKE/GRANT after ALTER ... OWNER TO app_definer; as a non-owner app_owner's REVOKE FROM PUBLIC was a
-- silent no-op, so every SECURITY DEFINER function stayed executable by PUBLIC (found by
-- backend/tests/test_migrations_catalog.py::test_definer_functions_owned_by_app_definer_and_not_public).
-- Fix as the owner: switch to app_definer for this transaction, set the ACLs, switch back.

SET LOCAL ROLE app_definer;

DO $$
DECLARE f record;
BEGIN
    FOR f IN SELECT p.oid::regprocedure::text AS sig, n.nspname AS schema
             FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
             WHERE p.prosecdef AND pg_get_userbyid(p.proowner) = 'app_definer'
    LOOP
        EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f.sig);
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO app_api', f.sig);
        IF f.schema = 'audit' THEN
            EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO app_worker', f.sig);
        END IF;
    END LOOP;
END $$;

SET LOCAL ROLE app_owner;
