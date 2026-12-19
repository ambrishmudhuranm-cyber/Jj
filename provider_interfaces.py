from abc import ABC, abstractmethod


class SmsProvider(ABC):
    @abstractmethod
    def send_otp(self, mobile, otp):
        raise NotImplementedError


class IdentityProvider(ABC):
    @abstractmethod
    def start_verification(self, subject):
        raise NotImplementedError

    @abstractmethod
    def verify_result(self, reference):
        raise NotImplementedError


class PaymentProvider(ABC):
    @abstractmethod
    def create_payment_request(self, amount, currency, reference, beneficiary):
        raise NotImplementedError

    @abstractmethod
    def verify_webhook(self, headers, body):
        raise NotImplementedError


class MeetingProvider(ABC):
    @abstractmethod
    def create_room(self, title, scheduled_at):
        raise NotImplementedError


class MediaProvider(ABC):
    @abstractmethod
    def upload(self, local_path, mime_type):
        raise NotImplementedError

    @abstractmethod
    def signed_url(self, object_key, expires_seconds=3600):
        raise NotImplementedError
