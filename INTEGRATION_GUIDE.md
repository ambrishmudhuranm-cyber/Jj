# Provider integration guide

## Architecture

Implement each provider in `provider_interfaces.py` and register the real implementation in `server.py`.
The demo implementations in `provider_stubs.py` must not be used for real identity, payment or live-service operations.

## SMS/OTP

- Implement `SmsProvider.send_otp`.
- Keep OTP generation/rate limiting server-side.
- Add DLT/template approval for India.
- Never return real OTP values to the public API or browser.

## Identity/document

- Implement `IdentityProvider.start_verification` and `verify_result`.
- Use authorized UIDAI/identity providers for target jurisdictions.
- Never store raw Aadhaar/document numbers or files unless legally required and secured.

## Payment/UPI/escrow

- Implement `PaymentProvider.create_payment_request` and `verify_webhook`.
- Verify webhook signatures.
- Use provider references and idempotency keys.
- Payout execution is intentionally not enabled.

## Meetings

- Implement `MeetingProvider.create_room`.
- Use provider-scoped credentials and short-lived join links.

## Media

- Implement `MediaProvider.upload` and `signed_url`.
- Prefer object storage/CDN signed URLs.
- Add malware scan, transcoding, moderation and copyright review.

## Readiness

Set provider environment flags only after provider onboarding and credentials are validated:

```text
SMS_PROVIDER=
IDENTITY_PROVIDER=
PAYMENT_PROVIDER=
MEETING_PROVIDER=
MEDIA_STORAGE_PROVIDER=
```

Check `/api/providers/status` and `/api/readiness`. Provider flags are not approval proof.
