# Production readiness plan

This project is currently not production-ready for real identity, payments, payouts or app-store distribution. The files in this repository are a deployment/readiness foundation only.

## Required external decisions

- Public domain and DNS
- Legal company, grievance and jurisdiction details
- Authorized provider accounts and agreements
- Provider credential and secret-manager setup
- PostgreSQL migration target
- Android TWA/native wrapper and signing
- Play Store account/listing/declarations
- Legal/compliance review

## Deployment checklist

1. Create `.env.production` from `.env.production.example`.
2. Put secrets in the container platform secret manager.
3. Replace SQLite for multi-user production or deploy only as a documented single-node pilot.
4. Put Caddy behind DNS/TLS and configure the real domain.
5. Restrict `/api/admin/*` and review routes to a separate private management network.
6. Run `/health` and `/api/readiness`.
7. Configure backups/restores and test recovery.
8. Configure monitoring, incident response and audit logs.
9. Complete Play Store, legal and provider readiness gates.

No provider flag or readiness check is proof of provider onboarding or approval.
