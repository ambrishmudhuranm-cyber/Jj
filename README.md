# Talent Finder

## Run on Windows

Double-click `start.bat`, or run:

```bat
cd /d "D:\talent finder"
start.bat
```

Then open http://127.0.0.1:3000.

The server uses Python 3 and the standard library; no third-party packages are required.

## Suitability status

This is a suitable local/prototype demo when run with `start.bat`. It is not production-ready for real identity, SMS, payment, escrow or live-meeting services. Run `python test_smoke.py` for the included smoke test.

The server defaults to demo mode and binds to `127.0.0.1:3000`. Override with `PORT`, `TALENT_FINDER_HOST`, `TALENT_FINDER_DEMO_MODE`, and `TALENT_FINDER_ADMIN_TOKEN`.

Readiness and operations:

- `GET /health` — process/database availability
- `GET /api/readiness` — sanitized production readiness blockers
- `python backup.py` — create a SQLite backup
- `python restore.py <backup.db>` — restore a SQLite backup

Provider readiness variables are `SMS_PROVIDER`, `IDENTITY_PROVIDER`, `PAYMENT_PROVIDER`, `MEETING_PROVIDER`, and `MEDIA_STORAGE_PROVIDER`. Values indicate an integration is configured; real credentials belong in a secret manager.

Data is stored in `talent_finder.db` (SQLite). The project provides HTTP APIs for OTP demo sign-in, sessions, bookings, seminar registrations, profiles, waitlist entries and reports.

Booking payments use a UPI ID entered in the booking modal. This is currently a demo payment-request flow only; no payment is collected or transferred.

Sign-in uses residence-aware demo 2-factor identity verification. Indian users provide Aadhaar-format proof plus mobile OTP; international users provide country, identity-document type/reference and a proof document, plus mobile OTP. Proof documents are hashed in the browser and no raw document or Aadhaar number is stored. This is not official UIDAI or international identity validation and requires authorized providers for production.

UPI requests require separate transaction-time re-authentication: the account identity proof must match again and a fresh mobile OTP must be supplied. Account sign-in does not replace UPI transaction verification.

Creator Studio supports signed-in registerers uploading photos, audio, video and seminar media (up to 50 MB). Uploads are stored locally under `uploads/` and metadata is stored in SQLite. The demo does not provide transcoding, moderation, copyright checks or production CDN/storage.

Platform authority can change `PLATFORM_COMMISSION_BASE` and `COMMISSION_VIEWER_TIERS` in `server.py`. The default base is ₹200, with audience uplifts configured for live/session viewer tiers.

Traffic monetization is represented by sponsored placements and SQLite impression/click events. `/api/traffic` provides demo RPM-based revenue estimates; real earnings require approved advertisers or an ad network and policy/compliance review.

Business partners can be configured through the protected backend REST endpoint:

```text
POST /api/admin/partners
X-Admin-Token: <TALENT_FINDER_ADMIN_TOKEN>
Content-Type: application/json

{"name":"Partner name","upiId":"name@bank","sharePercent":50}
```

Set `TALENT_FINDER_ADMIN_TOKEN` in the server environment. Public `/api/partners` does not expose UPI IDs and the browser UI cannot create partner records. A maximum of 10 active partners is enforced and combined shares cannot exceed 100%. This API creates partner records only; it does not initiate payouts.

Protected backend launch setup:

- `GET /api/admin/launch-questions` lists the launch questionnaire.
- `GET /api/admin/launch-config` reads saved non-secret values.
- `POST /api/admin/launch-config` saves supported non-secret values.
- Both require `X-Admin-Token: <TALENT_FINDER_ADMIN_TOKEN>`.
- Provider credentials/secrets must be configured through environment variables or a secret manager, never in launch-config or public UI.
- Configuration changes are stored separately and do not change application source/UI behavior by themselves.
- Automatic live activation is not performed merely by completing the questionnaire.

Terms and refund policy:

- Do not represent a no-refund clause as guaranteeing court outcomes or waiving non-waivable consumer rights.
- Publish cancellation/refund eligibility, timelines, evidence requirements and escalation/dispute procedures.
- Have governing law, jurisdiction and mandatory consumer procedures reviewed by qualified counsel for the launch jurisdiction.

Backend isolation:

- `/api/admin/*` is intended only for the local coding/operations environment (loopback).
- It must not be exposed on a public server/router or reverse-proxy path.
- In a deployed production environment, use a separate private management network/process and stronger authenticated admin identity (MFA/SSO), not only a shared static token.
- Public UI contains no backend administration controls or instructions.

Daily settlement previews treat 15% of gross earnings as Author commission for server-policy UPI `7022168870-2@ibl`; this commission is not distributable profit. Gross earnings minus the Author commission form the distributable-profit pool, which is divided equally among active background business-partner UPI IDs. If no background partners exist, the remaining profit is recorded as undistributed rather than assigned. Authorized source/deployment operators can change server constants, so "fixed" means protected by normal app APIs, not mathematically impossible for operators/developers to alter. Settlement previews are not transfers.

## Demo sign-in

Enter a valid Indian 10-digit mobile number and use demo OTP `123456`.

This is a front-end demo. Real SMS delivery, payments, escrow, accounts and production identity verification require backend/provider integrations.
