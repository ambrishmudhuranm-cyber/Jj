# Production Architecture

## Recommended India-first baseline

- Public reverse proxy/load balancer with HTTPS and WAF/DDoS protection.
- Stateless application containers in one India region.
- Managed PostgreSQL with encrypted backups and PITR.
- Redis or managed equivalent for OTP throttling, sessions and jobs.
- Object storage/CDN for media.
- Private management network for admin/coder/lawyer review endpoints.
- Secrets manager for provider credentials.
- Observability: centralized logs, metrics, traces and alerting.

## Provider selection

- SMS: MSG91 or another approved DLT-compliant provider.
- Aadhaar: only an authorized UIDAI KUA/ASA/eKYC integration; never store raw Aadhaar.
- International identity: provider approved for target jurisdictions (for example Persona/Onfido subject to contract and legal review).
- Payments: RBI-authorized/payment-aggregator account such as Razorpay or equivalent, subject to product and regulatory eligibility.
- Meetings: approved provider for target region and privacy/security requirements.
- Media: object storage/CDN with signed URLs and moderation/transcoding.
- Android: TWA for an initial PWA wrapper only after HTTPS and asset links are correct; native Android if policy/features require.

## Security boundaries

- Public API exposes only user-facing operations.
- Admin/review routes live in a separate private service/network.
- Separate admin, coder and lawyer identities; MFA/SSO.
- Never expose provider secrets, UPI payout identifiers or Author policy to coder/lawyer/public roles.
- Real payout execution requires separate privileged approval and provider authorization.

## Readiness gates

Go-live requires:

1. Provider accounts/onboarding/agreements.
2. Domain, DNS, TLS and public/private network separation.
3. Database migrations/backups/recovery test.
4. Legal/privacy/consumer/compliance review.
5. Security review and penetration test.
6. Android/Play policy and signing submission if applicable.
7. Monitoring, incident response and support/grievance process.
8. Explicit dual approval for payout execution.

Nothing in this repository is considered live until these gates pass.
