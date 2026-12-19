# Google Play Store Submission Checklist

## Cannot be completed locally as one step

This web project is not yet an Android package. It needs a native Android wrapper or Trusted Web Activity (TWA), public HTTPS hosting, signing credentials and Play Console setup.

## Required before submission

1. Deploy the public web app to an HTTPS domain with a valid certificate.
2. Configure Digital Asset Links for TWA at `/.well-known/assetlinks.json`, or build a native Android app.
3. Create and sign an Android App Bundle (`.aab`) using Android Studio/JDK/Gradle.
4. Complete Google Play Console listing, screenshots, icon/feature graphics and privacy declarations.
5. Publish a public privacy policy and terms/cancellation policy.
6. Declare permissions and data safety accurately.
7. Complete real Aadhaar/document, SMS, payment, escrow, live-video and media provider integrations if those features are offered.
8. Remove demo identity/payment content or clearly label it as unavailable.
9. Test target SDK, 16 KB page-size, back navigation, offline behavior and Android 15/16 requirements.
10. Complete Google Play reviewer, identity, business, and content-policy checks.

## PWA files included

- `manifest.webmanifest`
- `sw.js`
- `offline.html`
- 192 px and 512 px PNG icons
- SVG icon

PWA installability alone is not a Play Store-ready Android package.
