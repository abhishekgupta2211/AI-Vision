# Technobren AI Vision

International multi-tenant AI CCTV SaaS. Customers keep their DVR/NVR; a Windows Edge Connector pushes selected channels outbound to the cloud for live view, AI analytics, events, evidence, notifications, reports and billing, with a separate Super Admin panel.

**Status: Phase 0 done, G0-core closed (2026-11-27). No product feature is implemented yet; Phase 1 has not started.** See [PROJECT_STATUS.md](PROJECT_STATUS.md) and the [Phase 0 report](docs/phases/phase-0.md).

## Documentation

- [Documentation index](docs/README.md)
- [Master architecture](docs/MASTER_ARCHITECTURE.md)
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Decision log](docs/DECISIONS_LOG.md)
- [Gap matrix](docs/delivery/GAP_MATRIX.md)
- [Owner decisions](docs/delivery/OWNER_DECISIONS.md)
- [Change log](CHANGELOG.md)

## Quick start

Available now (Phase 0 tooling):

```powershell
scripts\aiv.ps1 doctor -Strict
```

`scripts\aiv.ps1 up A` (dev Profile A) arrives with Phase 1 (WP 1.3) and does not exist yet.
