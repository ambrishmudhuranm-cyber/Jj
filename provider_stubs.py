from provider_interfaces import SmsProvider, IdentityProvider, PaymentProvider, MeetingProvider, MediaProvider


class DemoSmsProvider(SmsProvider):
    def send_otp(self, mobile, otp):
        return {"status": "demo", "mobile": mobile[-4:], "otp": otp}


class DemoIdentityProvider(IdentityProvider):
    def start_verification(self, subject):
        return {"status": "demo", "reference": "demo-identity"}

    def verify_result(self, reference):
        return {"status": "demo-not-verified", "reference": reference}


class DemoPaymentProvider(PaymentProvider):
    def create_payment_request(self, amount, currency, reference, beneficiary):
        return {"status": "demo", "amount": amount, "currency": currency, "reference": reference}

    def verify_webhook(self, headers, body):
        return False


class DemoMeetingProvider(MeetingProvider):
    def create_room(self, title, scheduled_at):
        return {"status": "demo", "title": title, "scheduled_at": scheduled_at}


class DemoMediaProvider(MediaProvider):
    def upload(self, local_path, mime_type):
        return {"status": "demo", "object_key": local_path}

    def signed_url(self, object_key, expires_seconds=3600):
        return "/uploads/" + object_key
