"""Super Admin (platform operator) API package.

A separate FastAPI app, a separate database role (app_platform), a separate cookie (__Host-aiv_adm) and its own TOTP
second factor, strictly isolated from tenants: it reaches data only through the platform_adm SECURITY DEFINER functions,
which return the D-035 column allowlist and aggregate counts and never tenant video/camera/event content.
"""
