-- 0002 catalog: roles, permissions, regions (seeded; global read-only data). Header: expand

CREATE TABLE catalog.permissions (
    key   text PRIMARY KEY CHECK (key ~ '^[a-z_]+\.[a-z_]+$'),
    level char(1) NOT NULL CHECK (level IN ('T', 'S', 'C'))
);
CREATE TABLE catalog.roles (
    key  text PRIMARY KEY,
    name text NOT NULL
);
CREATE TABLE catalog.role_permissions (
    role_key       text NOT NULL REFERENCES catalog.roles(key),
    permission_key text NOT NULL REFERENCES catalog.permissions(key),
    PRIMARY KEY (role_key, permission_key)
);
CREATE TABLE catalog.regions (
    key     text PRIMARY KEY,
    name    text NOT NULL,
    country char(2) NOT NULL,
    signup_enabled boolean NOT NULL DEFAULT true
);

GRANT SELECT ON catalog.permissions, catalog.roles, catalog.role_permissions, catalog.regions
    TO app_api, app_worker, app_platform, app_definer, app_backup;

-- Seed (must equal aivision_contracts.permissions; checked by backend/tests/test_contracts.py)
INSERT INTO catalog.permissions (key, level) VALUES
    ('ai.manage', 'C'),
    ('ai.read', 'C'),
    ('audit.read', 'T'),
    ('camera.manage', 'C'),
    ('camera.read', 'C'),
    ('company.read', 'T'),
    ('company.update', 'T'),
    ('edge.manage', 'S'),
    ('edge.pair', 'S'),
    ('edge.read', 'S'),
    ('edge.revoke', 'S'),
    ('event.ack', 'C'),
    ('event.read', 'C'),
    ('evidence.read', 'C'),
    ('live.view', 'C'),
    ('notification.read', 'C'),
    ('recorder.manage', 'S'),
    ('recorder.read', 'S'),
    ('site.create', 'T'),
    ('site.delete', 'T'),
    ('site.read', 'S'),
    ('site.update', 'S'),
    ('support_ticket.create', 'T'),
    ('user.manage', 'T'),
    ('user.read', 'T');
INSERT INTO catalog.roles (key, name) VALUES
    ('company_admin', 'Company admin'),
    ('site_manager', 'Site manager'),
    ('security_operator', 'Security operator'),
    ('viewer', 'Viewer');
INSERT INTO catalog.role_permissions (role_key, permission_key) VALUES
    ('company_admin', 'ai.manage'),
    ('company_admin', 'ai.read'),
    ('company_admin', 'audit.read'),
    ('company_admin', 'camera.manage'),
    ('company_admin', 'camera.read'),
    ('company_admin', 'company.read'),
    ('company_admin', 'company.update'),
    ('company_admin', 'edge.manage'),
    ('company_admin', 'edge.pair'),
    ('company_admin', 'edge.read'),
    ('company_admin', 'edge.revoke'),
    ('company_admin', 'event.ack'),
    ('company_admin', 'event.read'),
    ('company_admin', 'evidence.read'),
    ('company_admin', 'live.view'),
    ('company_admin', 'notification.read'),
    ('company_admin', 'recorder.manage'),
    ('company_admin', 'recorder.read'),
    ('company_admin', 'site.create'),
    ('company_admin', 'site.delete'),
    ('company_admin', 'site.read'),
    ('company_admin', 'site.update'),
    ('company_admin', 'support_ticket.create'),
    ('company_admin', 'user.manage'),
    ('company_admin', 'user.read'),
    ('site_manager', 'ai.manage'),
    ('site_manager', 'ai.read'),
    ('site_manager', 'camera.manage'),
    ('site_manager', 'camera.read'),
    ('site_manager', 'company.read'),
    ('site_manager', 'edge.manage'),
    ('site_manager', 'edge.pair'),
    ('site_manager', 'edge.read'),
    ('site_manager', 'edge.revoke'),
    ('site_manager', 'event.ack'),
    ('site_manager', 'event.read'),
    ('site_manager', 'evidence.read'),
    ('site_manager', 'live.view'),
    ('site_manager', 'notification.read'),
    ('site_manager', 'recorder.manage'),
    ('site_manager', 'recorder.read'),
    ('site_manager', 'site.read'),
    ('site_manager', 'site.update'),
    ('site_manager', 'support_ticket.create'),
    ('security_operator', 'ai.read'),
    ('security_operator', 'camera.read'),
    ('security_operator', 'company.read'),
    ('security_operator', 'edge.read'),
    ('security_operator', 'event.ack'),
    ('security_operator', 'event.read'),
    ('security_operator', 'evidence.read'),
    ('security_operator', 'live.view'),
    ('security_operator', 'notification.read'),
    ('security_operator', 'recorder.read'),
    ('security_operator', 'site.read'),
    ('security_operator', 'support_ticket.create'),
    ('viewer', 'camera.read'),
    ('viewer', 'company.read'),
    ('viewer', 'event.read'),
    ('viewer', 'live.view'),
    ('viewer', 'notification.read'),
    ('viewer', 'site.read');
INSERT INTO catalog.regions (key, name, country) VALUES ('in-mum', 'India (Mumbai)', 'IN'), ('us-east', 'United States (East)', 'US');
