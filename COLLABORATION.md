# Coder and Lawyer Review Access

The project is intended for local/private review only.

## Environment

Set separate values for:

- `TALENT_FINDER_ADMIN_TOKEN`
- `TALENT_FINDER_CODER_TOKEN`
- `TALENT_FINDER_LAWYER_TOKEN`

Do not commit real tokens.

## Coder or lawyer status

```text
GET /api/review/status
X-Coder-Token: <coder token>
```

or:

```text
X-Lawyer-Token: <lawyer token>
```

## Review notes

```text
POST /api/review/notes
X-Coder-Token: <coder token>
Content-Type: application/json

{"area":"security","note":"Review note"}
```

Coder/lawyer routes are loopback-only in this demo. Real deployment should use a separate private management network/process and stronger SSO/MFA authentication. Review access does not activate providers or payout execution.

## Scope endpoints

Coder:

```text
GET /api/review/coder
X-Coder-Token: <coder token>
```

Lawyer:

```text
GET /api/review/lawyer
X-Lawyer-Token: <lawyer token>
```

Coder scope provides launch/provider configuration flags and readiness-related project configuration. Lawyer scope provides launch configuration, legal review areas and lawyer notes. Sensitive UPI IDs and payout execution remain excluded.

Coder and lawyer can update supported non-sensitive review configuration through `/api/review/config`. Public-safe values can be read through `/api/public-config` and are intended for app-wide non-secret settings. Provider secrets, Author commission/UPI/payout policy, and payout execution remain outside these roles.

## Private AI and statistics dashboards

- `GET /api/review/dashboard` — role, data counts, booking estimate and traffic-by-day statistics.
- `POST /api/review/nlp` — heuristic keyword/risk/sentiment analysis.
- `POST /api/review/cv` — metadata/dimension heuristic; no trained object/face model.
- Media uploads receive CV and NLP analyses when applicable.

Use coder/lawyer role tokens and loopback access. These are heuristic/demo capabilities, not production face/object recognition or clinical/legal NLP.

## Assistant model

- A local TF-IDF + multinomial Naive Bayes pipeline routes text to app intents.
- The training examples are in `assistant_model.py`.
- The trained pipeline is stored in `assistant_intent.joblib`.
- `POST /api/assistant` returns intent, confidence, response text and page action.
- The browser assistant uses Web Speech API for recognition and speech synthesis when supported.
- Voice recognition availability depends on browser/device; text chat is the fallback.

## Recommended India-first stack

- Managed container hosting
- Managed PostgreSQL
- MSG91 for India SMS/OTP subject to account and regulatory approval
- Authorized UIDAI provider for Aadhaar eKYC only; do not store raw Aadhaar
- Razorpay for authorized Indian payment/UPI/escrow or settlement workflows subject to account/provider approval
- Daily or comparable meeting provider for live seminars
- AWS S3/CloudFront or equivalent for media/CDN
- TWA for Android first phase, native Android later if required
- Persona or Onfido for appropriate international document verification subject to jurisdiction/provider approval

These are recommendations, not endorsements or proof of onboarding/compliance. A qualified India/payment/privacy lawyer and provider accounts must approve production use.

For coder access, this planning stack is available through `/api/review/coder` under `recommendedIndianStack` and is marked planning-only. Coder/lawyer roles must not treat it as provider approval or legal endorsement.

## Role editing scope

Coder may review/update non-sensitive operational launch configuration: domain, company/deployment, country/data region, grievance contact, and provider selections. Coder cannot view or edit Author commission/UPI/payout policy.

Lawyer may review/update legal and Play Store policy text: terms, refunds, privacy, governing law, jurisdiction, consumer-rights notice, child-safety policy and policy checklist. Lawyer cannot view or edit Author commission/UPI/payout policy.

Protected review configuration:

```text
GET /api/review/config
X-Coder-Token: <coder token>

POST /api/review/config
X-Coder-Token: <coder token>
Content-Type: application/json

{"domain":"example.com","companyName":"Example Ltd"}
```

Lawyer uses `X-Lawyer-Token` and legal keys. Prohibited guarantee and consumer-rights-waiver language is rejected. Final Play Store and legal review remain approvals, not automatic live activation.
