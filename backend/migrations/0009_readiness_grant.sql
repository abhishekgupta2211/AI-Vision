-- 0009 readiness: runtime roles may read which migrations are applied (version, name, checksum, time; no data).
-- Header: expand
GRANT SELECT ON platform.schema_migrations TO app_api, app_worker;
