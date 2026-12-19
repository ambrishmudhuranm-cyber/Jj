import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
from email import policy
from email.parser import BytesParser
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ai_modules import computer_vision_analyze, nlp_analyze
from assistant_model import classify as classify_assistant
from provider_stubs import (
    DemoSmsProvider,
    DemoIdentityProvider,
    DemoPaymentProvider,
    DemoMeetingProvider,
    DemoMediaProvider,
)


ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("TALENT_FINDER_DATABASE", str(ROOT / "talent_finder.db"))).resolve()
DATABASE.parent.mkdir(parents=True, exist_ok=True)
HOST = os.environ.get("TALENT_FINDER_HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "3000"))
AADHAAR_KEY_FILE = ROOT / ".aadhaar-demo.key"
ADMIN_TOKEN = os.environ.get("TALENT_FINDER_ADMIN_TOKEN", "")
DEMO_MODE = os.environ.get("TALENT_FINDER_DEMO_MODE", "1") == "1"
RECOMMENDED_INDIAN_STACK = {
    "hosting": "Managed container",
    "database": "Managed PostgreSQL",
    "smsProvider": "MSG91",
    "identityProvider": "Authorized UIDAI provider",
    "paymentProvider": "Razorpay",
    "meetingProvider": "Daily",
    "mediaProvider": "AWS S3",
    "androidDelivery": "TWA",
    "foreignIdentityProvider": "Persona or Onfido",
}
CODER_TOKEN = os.environ.get("TALENT_FINDER_CODER_TOKEN", "")
LAWYER_TOKEN = os.environ.get("TALENT_FINDER_LAWYER_TOKEN", "")
OWNER_UPI_ID = "7022168870-2@ibl"
AUTHOR_COMMISSION_PERCENT = 15
MAX_BACKGROUND_PARTNERS = 10
PLATFORM_COMMISSION_BASE = 200
COMMISSION_VIEWER_TIERS = (
    (100, 0),
    (500, 200),
    (2000, 500),
    (10000, 1000),
)

PROVIDERS = {
    "sms": DemoSmsProvider(),
    "identity": DemoIdentityProvider(),
    "payment": DemoPaymentProvider(),
    "meeting": DemoMeetingProvider(),
    "media": DemoMediaProvider(),
}


def commission_for_viewers(viewers):
    viewers = max(0, int(viewers or 0))
    uplift = 0
    for limit, amount in COMMISSION_VIEWER_TIERS:
        if viewers <= limit:
            uplift = amount
            break
    else:
        uplift = 2500
    return PLATFORM_COMMISSION_BASE + uplift


def admin_authorized(handler):
    if not ADMIN_TOKEN:
        return False
    supplied = handler.headers.get("X-Admin-Token", "")
    return hmac.compare_digest(supplied, ADMIN_TOKEN)


def admin_request_allowed(handler):
    if not handler.path.startswith("/api/admin/"):
        return True
    client = handler.client_address[0] if handler.client_address else ""
    return client in ("127.0.0.1", "::1")


def local_request_allowed(handler):
    client = handler.client_address[0] if handler.client_address else ""
    return client in ("127.0.0.1", "::1")


def review_role(handler):
    coder = handler.headers.get("X-Coder-Token", "")
    lawyer = handler.headers.get("X-Lawyer-Token", "")
    if CODER_TOKEN and hmac.compare_digest(coder, CODER_TOKEN):
        return "coder"
    if LAWYER_TOKEN and hmac.compare_digest(lawyer, LAWYER_TOKEN):
        return "lawyer"
    return None
UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)


def aadhaar_key():
    if not AADHAAR_KEY_FILE.exists():
        AADHAAR_KEY_FILE.write_bytes(secrets.token_bytes(32))
    return AADHAAR_KEY_FILE.read_bytes()


def identity_fingerprint(proof):
    proof = str(proof or "")
    if len(proof) != 64:
        return None
    try:
        bytes.fromhex(proof)
    except ValueError:
        return None
    return hmac.new(aadhaar_key(), proof.encode("ascii"), hashlib.sha256).hexdigest()


def database():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with database() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                mobile TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference TEXT UNIQUE NOT NULL,
                mobile TEXT NOT NULL,
                talent_id INTEGER NOT NULL,
                talent_name TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                hours INTEGER NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'requested',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS seminar_registrations (
                mobile TEXT NOT NULL,
                seminar_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (mobile, seminar_id)
            );
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                district TEXT,
                talent TEXT NOT NULL,
                rate REAL NOT NULL,
                age_group TEXT NOT NULL,
                guardian_mobile TEXT,
                consent INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS waitlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                details TEXT,
                reference TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(bookings)")}
        if "upi_id" not in columns:
            connection.execute("ALTER TABLE bookings ADD COLUMN upi_id TEXT")
        session_columns = {row["name"] for row in connection.execute("PRAGMA table_info(sessions)")}
        if "aadhaar_fingerprint" not in session_columns:
            connection.execute("ALTER TABLE sessions ADD COLUMN aadhaar_fingerprint TEXT")
        if "residence" not in session_columns:
            connection.execute("ALTER TABLE sessions ADD COLUMN residence TEXT")
        if "transaction_token" not in session_columns:
            connection.execute("ALTER TABLE sessions ADD COLUMN transaction_token TEXT")
        if "transaction_expires" not in session_columns:
            connection.execute("ALTER TABLE sessions ADD COLUMN transaction_expires TEXT")
        profile_columns = {row["name"] for row in connection.execute("PRAGMA table_info(profiles)")}
        if "license_type" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN license_type TEXT")
        if "license_number" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN license_number TEXT")
        if "license_filename" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN license_filename TEXT")
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                title TEXT NOT NULL,
                media_type TEXT NOT NULL,
                category TEXT NOT NULL,
                latest INTEGER NOT NULL DEFAULT 0,
                original INTEGER NOT NULL DEFAULT 0,
                filename TEXT NOT NULL,
                mime_type TEXT,
                seminar_title TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS published_seminars (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mobile TEXT NOT NULL,
                title TEXT NOT NULL,
                mode TEXT NOT NULL,
                schedule TEXT NOT NULL,
                venue TEXT,
                price REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS traffic_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                placement TEXT,
                advertiser TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS business_partners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                upi_id TEXT NOT NULL,
                share_percent REAL NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS settlement_previews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                settlement_date TEXT NOT NULL,
                pool_amount REAL NOT NULL,
                partner_count INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'preview',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(settlement_date)
            );
            CREATE TABLE IF NOT EXISTS settlement_preview_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                preview_id INTEGER NOT NULL,
                partner_id INTEGER NOT NULL,
                partner_name TEXT NOT NULL,
                upi_id TEXT NOT NULL,
                amount REAL NOT NULL,
                FOREIGN KEY(preview_id) REFERENCES settlement_previews(id)
            );
            CREATE TABLE IF NOT EXISTS launch_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS review_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                area TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS review_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                role TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS ai_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_id TEXT,
                analysis_type TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)


initialize_database()


class TalentFinderHandler(SimpleHTTPRequestHandler):
    server_version = "TalentFinderPython/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                return None
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return None

    def read_multipart(self):
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            return None
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        message = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: " + content_type.encode("ascii") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
        )
        fields = {}
        files = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if filename:
                files[name] = {"filename": filename, "content": payload, "mime": part.get_content_type()}
            elif name:
                fields[name] = payload.decode("utf-8", "replace")
        return fields, files

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def cookie_token(self):
        cookie = self.headers.get("Cookie", "")
        for item in cookie.split(";"):
            key, separator, value = item.strip().partition("=")
            if separator and key == "tf_session":
                return value
        return None

    def current_mobile(self):
        token = self.cookie_token()
        if not token:
            return None
        with database() as connection:
            row = connection.execute(
                "SELECT mobile FROM sessions WHERE token = ? AND aadhaar_fingerprint IS NOT NULL AND aadhaar_fingerprint != ''",
                (token,),
            ).fetchone()
        return row["mobile"] if row else None

    def require_mobile(self):
        mobile = self.current_mobile()
        if not mobile:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Please sign in."})
            return None
        return mobile

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/admin/") and not admin_request_allowed(self):
            self.send_json(403, {"error": "Admin endpoints are available only to the local coding/operations environment."})
            return
        if path == "/health":
            self.send_json(200, {"status": "ok", "demoMode": DEMO_MODE})
            return
        if path == "/api/readiness":
            with database() as connection:
                rows = connection.execute("SELECT key,value FROM launch_config").fetchall()
            config = {row["key"]: row["value"] for row in rows}
            required = ["domain", "companyName", "deploymentTarget", "country", "grievanceEmail", "dataRegion"]
            checks = {
                "businessConfiguration": all(config.get(key) for key in required),
                "ownerUpiVerified": config.get("ownerUpiVerified") == "true",
                "legalReviewComplete": config.get("legalReviewComplete") == "true",
                "smsProviderConfigured": bool(os.environ.get("SMS_PROVIDER")),
                "identityProviderConfigured": bool(os.environ.get("IDENTITY_PROVIDER")),
                "paymentProviderConfigured": bool(os.environ.get("PAYMENT_PROVIDER")),
                "meetingProviderConfigured": bool(os.environ.get("MEETING_PROVIDER")),
                "mediaStorageConfigured": bool(os.environ.get("MEDIA_STORAGE_PROVIDER")),
                "adminTokenConfigured": bool(ADMIN_TOKEN),
            }
            checks["ready"] = all(checks.values())
            self.send_json(200, checks)
            return
        if path == "/api/session":
            mobile = self.current_mobile()
            token = self.cookie_token()
            verified = False
            residence = None
            if token:
                with database() as connection:
                    row = connection.execute(
                        "SELECT aadhaar_fingerprint,residence FROM sessions WHERE token = ?", (token,)
                    ).fetchone()
                    verified = bool(row and row["aadhaar_fingerprint"])
                    residence = row["residence"] if row else None
            self.send_json(200, {"mobile": mobile, "identityVerified": verified, "aadhaarVerified": verified, "residence": residence})
            return

        if path == "/api/pricing":
            self.send_json(200, {
                "baseCommission": PLATFORM_COMMISSION_BASE,
                "viewerTiers": [{"upTo": limit, "uplift": amount} for limit, amount in COMMISSION_VIEWER_TIERS],
                "overTierUplift": 2500,
            })
            return

        if path == "/api/providers/status":
            self.send_json(200, {
                "sms": {"configured": bool(os.environ.get("SMS_PROVIDER")), "mode": "demo" if not os.environ.get("SMS_PROVIDER") else "configured"},
                "identity": {"configured": bool(os.environ.get("IDENTITY_PROVIDER")), "mode": "demo" if not os.environ.get("IDENTITY_PROVIDER") else "configured"},
                "payment": {"configured": bool(os.environ.get("PAYMENT_PROVIDER")), "mode": "demo" if not os.environ.get("PAYMENT_PROVIDER") else "configured"},
                "meeting": {"configured": bool(os.environ.get("MEETING_PROVIDER")), "mode": "demo" if not os.environ.get("MEETING_PROVIDER") else "configured"},
                "media": {"configured": bool(os.environ.get("MEDIA_STORAGE_PROVIDER")), "mode": "demo" if not os.environ.get("MEDIA_STORAGE_PROVIDER") else "configured"},
                "payoutExecution": False,
            })
            return

        if path == "/api/traffic":
            with database() as connection:
                impressions = connection.execute(
                    "SELECT COUNT(*) FROM traffic_events WHERE event_type = 'impression'"
                ).fetchone()[0]
                clicks = connection.execute(
                    "SELECT COUNT(*) FROM traffic_events WHERE event_type = 'click'"
                ).fetchone()[0]
                placements = [dict(row) for row in connection.execute(
                    "SELECT placement, COUNT(*) AS events FROM traffic_events GROUP BY placement"
                )]
            rpm = 80
            estimated_revenue = impressions / 1000 * rpm
            self.send_json(200, {"impressions": impressions, "clicks": clicks, "estimatedRevenue": round(estimated_revenue, 2), "placements": placements})
            return

        if path == "/api/partners":
            with database() as connection:
                partners = [dict(row) for row in connection.execute(
                    "SELECT id,name,share_percent,active FROM business_partners WHERE active = 1 ORDER BY id"
                )]
            self.send_json(200, {"partners": partners})
            return

        if path == "/api/admin/partners":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            with database() as connection:
                partners = [dict(row) for row in connection.execute(
                    "SELECT id,name,upi_id,share_percent,active FROM business_partners ORDER BY id"
                )]
            self.send_json(200, {"partners": partners})
            return

        if path == "/api/admin/launch-config":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            with database() as connection:
                rows = connection.execute("SELECT key,value FROM launch_config ORDER BY key").fetchall()
            self.send_json(200, {"config": {row["key"]: row["value"] for row in rows}})
            return

        if path == "/api/admin/launch-questions":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            questions = [
                {"key":"domain","label":"Production domain","type":"string","required":True},
                {"key":"companyName","label":"Legal company name","type":"string","required":True},
                {"key":"deploymentTarget","label":"Deployment target","type":"choice","choices":["Windows server","Linux VPS","Cloud VM","Managed container"],"required":True},
                {"key":"country","label":"Primary launch country","type":"choice","choices":["India","United States","United Kingdom","Other"],"required":True},
                {"key":"grievanceEmail","label":"Grievance Officer email","type":"email","required":True},
                {"key":"dataRegion","label":"Primary data region","type":"choice","choices":["India","United States","European Union","United Kingdom","Other"],"required":True},
                {"key":"smsProvider","label":"SMS OTP provider","type":"choice","choices":["None","Twilio","MSG91","AWS SNS","Other"],"required":False},
                {"key":"identityProvider","label":"Identity/document verification provider","type":"choice","choices":["None","UIDAI authorized provider","Persona","Onfido","Other"],"required":False},
                {"key":"paymentProvider","label":"Payment/UPI provider","type":"choice","choices":["None","Razorpay","Cashfree","PayU","PhonePe","Other"],"required":False},
                {"key":"meetingProvider","label":"Live seminar provider","type":"choice","choices":["None","Zoom","Teams","Daily","Whereby","Other"],"required":False},
                {"key":"mediaStorageProvider","label":"Media storage/CDN provider","type":"choice","choices":["Local demo","AWS S3","Azure Blob","Cloudinary","Other"],"required":False},
                {"key":"adNetwork","label":"Advertising/network provider","type":"choice","choices":["None","Google AdSense","Direct advertisers","Other"],"required":False},
                {"key":"ownerUpiVerified","label":"Owner UPI settlement account verified","type":"boolean","required":True},
                {"key":"legalReviewComplete","label":"Legal/privacy launch review complete","type":"boolean","required":True},
                {"key":"autoLiveEnabled","label":"Enable automatic go-live after readiness checks","type":"boolean","required":True},
            ]
            self.send_json(200, {"questions": questions})
            return

        if path == "/api/review/status":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            self.send_json(200, {
                "role": role,
                "scope": "local project review",
                "publicAccess": False,
                "payoutExecution": False,
            })
            return

        if path == "/api/review/coder":
            role = review_role(self)
            if role != "coder" or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder review access required."})
                return
            with database() as connection:
                launch = {row["key"]: row["value"] for row in connection.execute(
                    "SELECT key,value FROM launch_config"
                )}
            self.send_json(200, {
                "scope": "coder",
                "launchConfig": launch,
                "recommendedIndianStack": RECOMMENDED_INDIAN_STACK,
                "recommendationStatus": "planning only; not provider onboarding, approval or legal endorsement",
                "providerEnvironmentVariables": [
                    "SMS_PROVIDER","IDENTITY_PROVIDER","PAYMENT_PROVIDER","MEETING_PROVIDER","MEDIA_STORAGE_PROVIDER"
                ],
                "configuredProviderFlags": {key: bool(os.environ.get(key)) for key in (
                    "SMS_PROVIDER","IDENTITY_PROVIDER","PAYMENT_PROVIDER","MEETING_PROVIDER","MEDIA_STORAGE_PROVIDER"
                )},
                "payoutExecution": False,
            })
            return

        if path == "/api/review/lawyer":
            role = review_role(self)
            if role != "lawyer" or not local_request_allowed(self):
                self.send_json(403, {"error": "Lawyer review access required."})
                return
            with database() as connection:
                launch = {row["key"]: row["value"] for row in connection.execute(
                    "SELECT key,value FROM launch_config"
                )}
                notes = [dict(row) for row in connection.execute(
                    "SELECT role,area,note,created_at FROM review_notes WHERE role = 'lawyer' ORDER BY id DESC LIMIT 100"
                )]
            self.send_json(200, {
                "scope": "lawyer",
                "launchConfig": launch,
                "termsAreas": ["terms","refunds","privacy","consumer rights","identity","payments","child safety","disputes"],
                "notes": notes,
                "payoutExecution": False,
                "restricted": ["Author commission", "Author UPI", "payout execution"],
            })
            return

        if path == "/api/review/dashboard":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer dashboard access required."})
                return
            with database() as connection:
                counts = {
                    "profiles": connection.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],
                    "bookings": connection.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                    "seminarRegistrations": connection.execute("SELECT COUNT(*) FROM seminar_registrations").fetchone()[0],
                    "media": connection.execute("SELECT COUNT(*) FROM media").fetchone()[0],
                    "reports": connection.execute("SELECT COUNT(*) FROM reports").fetchone()[0],
                    "trafficEvents": connection.execute("SELECT COUNT(*) FROM traffic_events").fetchone()[0],
                }
                bookingRevenue = connection.execute("SELECT COALESCE(SUM(total),0) FROM bookings").fetchone()[0]
                trafficByDay = [dict(row) for row in connection.execute(
                    "SELECT substr(created_at,1,10) AS day, COUNT(*) AS events FROM traffic_events GROUP BY day ORDER BY day DESC LIMIT 30"
                )]
            self.send_json(200, {
                "role": role,
                "computerVision": "Format/dimension metadata heuristics; no trained face/object model",
                "naturalLanguageProcessing": "Keyword/risk and basic sentiment heuristics",
                "statistics": {
                    "counts": counts,
                    "bookingRevenueEstimate": bookingRevenue,
                    "trafficByDay": trafficByDay,
                },
            })
            return

        if path == "/api/review/config":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            with database() as connection:
                rows = connection.execute(
                    "SELECT key,value,role,updated_at FROM review_config ORDER BY key"
                ).fetchall()
            if role == "coder":
                rows = [row for row in rows if row["role"] != "lawyer"]
            self.send_json(200, {"role": role, "config": {row["key"]: row["value"] for row in rows}})
            return

        if path == "/api/public-config":
            public_keys = {
                "domain","companyName","country","grievanceEmail",
                "termsText","refundText","privacyText","governingLaw","jurisdiction",
                "consumerRightsNotice","childSafetyPolicy"
            }
            with database() as connection:
                rows = connection.execute(
                    "SELECT key,value FROM review_config WHERE key IN (" + ",".join("?" for _ in public_keys) + ")",
                    tuple(sorted(public_keys)),
                ).fetchall()
            self.send_json(200, {"config": {row["key"]: row["value"] for row in rows}})
            return

        if path == "/api/admin/settlement-preview":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            with database() as connection:
                partners = [dict(row) for row in connection.execute(
                    "SELECT id,name,upi_id FROM business_partners WHERE active = 1 ORDER BY id LIMIT 10"
                )]
                partners = [row for row in partners if row["upi_id"] != OWNER_UPI_ID]
                impressions = connection.execute(
                    "SELECT COUNT(*) FROM traffic_events WHERE event_type = 'impression'"
                ).fetchone()[0]
            gross_earnings = round(impressions / 1000 * 80, 2)
            author_commission = round(gross_earnings * AUTHOR_COMMISSION_PERCENT / 100, 2)
            distributable_profit = round(gross_earnings - author_commission, 2)
            background_share = round(distributable_profit / len(partners), 2) if partners else 0
            allocations = [{"partnerId": 0, "name": "Author", "upiId": OWNER_UPI_ID, "amount": author_commission, "allocationType": "commission"}]
            allocations.extend(
                {"partnerId": row["id"], "name": row["name"], "upiId": row["upi_id"], "amount": background_share, "allocationType": "profit"}
                for row in partners
            )
            remainder = round(distributable_profit - background_share * len(partners), 2)
            self.send_json(200, {
                "grossEarnings": gross_earnings,
                "authorCommissionPercent": AUTHOR_COMMISSION_PERCENT,
                "authorCommission": author_commission,
                "distributableProfit": distributable_profit,
                "backgroundPartnerCount": len(partners),
                "backgroundEqualShare": background_share,
                "remainder": remainder,
                "allocations": allocations,
                "automaticTransfers": False,
            })
            return

        if path == "/api/profiles/public":
            with database() as connection:
                profiles = [dict(row) for row in connection.execute(
                    "SELECT id,name,district,talent,rate,status FROM profiles WHERE status = 'active' ORDER BY id DESC"
                )]
            self.send_json(200, {"profiles": profiles})
            return

        if path == "/api/my-data":
            mobile = self.require_mobile()
            if not mobile:
                return
            with database() as connection:
                bookings = [dict(row) for row in connection.execute(
                    "SELECT * FROM bookings WHERE mobile = ? ORDER BY id DESC", (mobile,)
                )]
                registrations = [row["seminar_id"] for row in connection.execute(
                    "SELECT seminar_id FROM seminar_registrations WHERE mobile = ?", (mobile,)
                )]
            self.send_json(200, {"bookings": bookings, "registrations": registrations})
            return

        if path == "/api/media":
            with database() as connection:
                media = [dict(row) for row in connection.execute(
                    "SELECT id,mobile,title,media_type,category,latest,original,filename,mime_type,seminar_title,created_at FROM media ORDER BY id DESC"
                )]
            self.send_json(200, {"media": media})
            return

        if path == "/api/seminars/published":
            with database() as connection:
                seminars = [dict(row) for row in connection.execute(
                    "SELECT id,title,mode,schedule,venue,price,created_at FROM published_seminars ORDER BY id DESC"
                )]
            self.send_json(200, {"seminars": seminars})
            return

        if path in ("/", "/index.html"):
            path = "/index.html"
        file_path = (ROOT / path.lstrip("/")).resolve()
        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_json(403, {"error": "Forbidden"})
            return
        if not file_path.is_file():
            self.send_error(404)
            return
        content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/assistant":
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            text = str(data.get("text", "")).strip()
            if not text:
                self.send_json(400, {"error": "Say or type a request."})
                return
            intent, confidence = classify_assistant(text)
            actions = {
                "find_talent": ("#talent", "I found the talent section. I can also help search by category."),
                "seminars": ("#seminars", "I opened the seminars section."),
                "creator": ("#creator", "I opened Creator Studio for photos, audio, video and seminars."),
                "booking": ("#talent", "For a booking, choose a talent, enter date, UPI ID and complete transaction re-authentication."),
                "profile": ("#join", "I opened the talent profile form."),
                "help": ("#top", "I can help find talent, show seminars, open Creator Studio, explain booking or create a profile."),
            }
            target, response = actions[intent]
            self.send_json(200, {
                "intent": intent,
                "confidence": round(confidence, 3),
                "response": response,
                "action": target,
            })
            return
        if path == "/api/review/cv":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            try:
                width = int(data.get("width", 0))
                height = int(data.get("height", 0))
            except (TypeError, ValueError):
                width = height = 0
            analysis = {
                "method": "metadata heuristic",
                "dimensions": {"width": width, "height": height} if width and height else None,
                "orientation": ("landscape" if width >= height and width and height else "portrait" if width and height else "unknown"),
                "estimatedPixels": width * height,
                "safetyStatus": "review-required",
            }
            with database() as connection:
                connection.execute(
                    "INSERT INTO ai_analyses(source_type,source_id,analysis_type,payload) VALUES (?, ?, ?, ?)",
                    ("review", None, "computer-vision", json.dumps(analysis)),
                )
            self.send_json(200, analysis)
            return
        if path == "/api/review/nlp":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            analysis = nlp_analyze(data.get("text", ""))
            with database() as connection:
                connection.execute(
                    "INSERT INTO ai_analyses(source_type,source_id,analysis_type,payload) VALUES (?, ?, ?, ?)",
                    ("review", None, "nlp", json.dumps(analysis)),
                )
            self.send_json(200, analysis)
            return
        if path == "/api/review/config":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            coder_keys = {
                "domain","companyName","deploymentTarget","country","grievanceEmail","dataRegion",
                "smsProvider","identityProvider","paymentProvider","meetingProvider","mediaStorageProvider","adNetwork"
            }
            lawyer_keys = {
                "termsText","refundText","privacyText","governingLaw","jurisdiction",
                "consumerRightsNotice","playStorePolicyChecklist","childSafetyPolicy"
            }
            protected_keys = {"authorCommission","authorUpi","ownerUpi","payoutPolicy","ownerShare"}
            allowed = coder_keys if role == "coder" else lawyer_keys
            values = {str(key): str(value).strip() for key, value in data.items()
                      if key in allowed and str(value).strip()}
            if any(key in protected_keys for key in data):
                self.send_json(403, {"error": "Author commission/UPI/payout policy is private."})
                return
            if not values:
                self.send_json(400, {"error": "No supported review configuration fields provided."})
                return
            if role == "lawyer":
                combined = " ".join(values.values()).lower()
                forbidden = ("never lose", "guarantee court", "waive consumer rights", "no refund under any circumstances")
                if any(fragment in combined for fragment in forbidden):
                    self.send_json(400, {"error": "Prohibited guarantee or rights-waiver language."})
                    return
            with database() as connection:
                for key, value in values.items():
                    connection.execute(
                        "INSERT INTO review_config(key,value,role) VALUES (?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value,role=excluded.role",
                        (key, value, role),
                    )
            self.send_json(200, {"saved": sorted(values.keys()), "role": role})
            return
        if path == "/api/review/notes":
            role = review_role(self)
            if not role or not local_request_allowed(self):
                self.send_json(403, {"error": "Coder/lawyer review access required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            area = str(data.get("area", "")).strip()
            note = str(data.get("note", "")).strip()
            if not area or not note:
                self.send_json(400, {"error": "Area and note are required."})
                return
            with database() as connection:
                connection.execute(
                    "INSERT INTO review_notes(role,area,note) VALUES (?, ?, ?)",
                    (role, area[:100], note[:5000]),
                )
                notes = [dict(row) for row in connection.execute(
                    "SELECT role,area,note,created_at FROM review_notes ORDER BY id DESC LIMIT 100"
                )]
            self.send_json(201, {"saved": True, "notes": notes})
            return
        if self.headers.get("X-Terms-Agreed") != "1":
            self.send_json(403, {"error": "Terms and conditions must be accepted before using app actions."})
            return
        if path.startswith("/api/admin/") and not admin_request_allowed(self):
            self.send_json(403, {"error": "Admin endpoints are available only to the local coding/operations environment."})
            return
        if path == "/api/traffic/event":
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            event_type = str(data.get("type", "")).lower()
            if event_type not in ("impression", "click"):
                self.send_json(400, {"error": "Invalid traffic event."})
                return
            with database() as connection:
                connection.execute(
                    "INSERT INTO traffic_events(event_type,placement,advertiser) VALUES (?, ?, ?)",
                    (event_type, str(data.get("placement", ""))[:100], str(data.get("advertiser", ""))[:100]),
                )
            self.send_json(201, {"tracked": True})
            return

        if path == "/api/admin/partners":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            name = str(data.get("name", "")).strip()
            upi_id = str(data.get("upiId", "")).strip()
            try:
                share = float(data.get("sharePercent", -1))
            except (TypeError, ValueError):
                share = -1
            if not name or "@" not in upi_id or not 0 < share <= 100:
                self.send_json(400, {"error": "Add a partner name, UPI ID and share from 0 to 100%."})
                return
            with database() as connection:
                count = connection.execute("SELECT COUNT(*) FROM business_partners WHERE active = 1").fetchone()[0]
                total = connection.execute("SELECT COALESCE(SUM(share_percent),0) FROM business_partners WHERE active = 1").fetchone()[0]
                if count >= 10:
                    self.send_json(400, {"error": "A maximum of 10 active business partners is allowed."})
                    return
                if float(total) + share > 100:
                    self.send_json(400, {"error": "Combined partner shares cannot exceed 100%."})
                    return
                connection.execute(
                    "INSERT INTO business_partners(name,upi_id,share_percent) VALUES (?, ?, ?)",
                    (name, upi_id, share),
                )
            self.send_json(201, {"added": True})
            return

        if path == "/api/admin/launch-config":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            allowed = {
                "domain","companyName","deploymentTarget","country","grievanceEmail","dataRegion",
                "smsProvider","identityProvider","paymentProvider","meetingProvider","mediaStorageProvider","adNetwork",
                "ownerUpiVerified","legalReviewComplete","autoLiveEnabled"
            }
            values = {}
            for key, value in data.items():
                if key not in allowed:
                    continue
                if isinstance(value, bool):
                    values[key] = "true" if value else "false"
                elif value is not None:
                    values[key] = str(value).strip()
            if not values:
                self.send_json(400, {"error": "No supported launch configuration fields provided."})
                return
            with database() as connection:
                for key, value in values.items():
                    connection.execute(
                        "INSERT INTO launch_config(key,value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, value),
                    )
            self.send_json(200, {"saved": sorted(values.keys())})
            return

        if path == "/api/admin/settlement-preview":
            if not admin_authorized(self):
                self.send_json(403, {"error": "Administrator token required."})
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            try:
                pool_amount = float(data.get("poolAmount", 0))
            except (TypeError, ValueError):
                pool_amount = -1
            if pool_amount < 0:
                self.send_json(400, {"error": "Pool amount must be zero or more."})
                return
            settlement_date = str(data.get("date", date.today().isoformat()))
            with database() as connection:
                partners = [dict(row) for row in connection.execute(
                    "SELECT id,name,upi_id FROM business_partners WHERE active = 1 ORDER BY id LIMIT 10"
                )]
                partners = [row for row in partners if row["upi_id"] != OWNER_UPI_ID]
                existing = connection.execute(
                    "SELECT id FROM settlement_previews WHERE settlement_date = ?", (settlement_date,)
                ).fetchone()
                if existing:
                    self.send_json(409, {"error": "A preview already exists for this date."})
                    return
                author_commission = round(pool_amount * AUTHOR_COMMISSION_PERCENT / 100, 2)
                distributable_profit = round(pool_amount - author_commission, 2)
                background_share = round(distributable_profit / len(partners), 2) if partners else 0
                cursor = connection.execute(
                    "INSERT INTO settlement_previews(settlement_date,pool_amount,partner_count,status) VALUES (?, ?, ?, 'preview')",
                    (settlement_date, pool_amount, len(partners) + 1),
                )
                preview_id = cursor.lastrowid
                connection.execute(
                    "INSERT INTO settlement_preview_items(preview_id,partner_id,partner_name,upi_id,amount) VALUES (?, ?, ?, ?, ?)",
                    (preview_id, 0, "Author", OWNER_UPI_ID, author_commission),
                )
                for partner in partners:
                    connection.execute(
                        "INSERT INTO settlement_preview_items(preview_id,partner_id,partner_name,upi_id,amount) VALUES (?, ?, ?, ?, ?)",
                        (preview_id, partner["id"], partner["name"], partner["upi_id"], background_share),
                    )
            self.send_json(201, {
                "previewId": preview_id,
                "partnerCount": len(partners) + 1,
                "grossEarnings": pool_amount,
                "authorCommission": author_commission,
                "distributableProfit": distributable_profit,
                "backgroundEqualShare": background_share,
                "undistributedProfit": round(distributable_profit - background_share * len(partners), 2),
                "automaticTransfers": False,
            })
            return

        if path == "/api/seminars/publish":
            mobile = self.require_mobile()
            if not mobile:
                return
            data = self.read_json()
            if data is None:
                self.send_json(400, {"error": "Invalid JSON request."})
                return
            title = str(data.get("title", "")).strip()
            mode = str(data.get("mode", ""))
            schedule = str(data.get("schedule", "")).strip()
            if not title or mode not in ("online", "in") or not schedule:
                self.send_json(400, {"error": "Add title, format and schedule."})
                return
            try:
                price = float(data.get("price", 0))
            except (TypeError, ValueError):
                price = -1
            if price < 0:
                self.send_json(400, {"error": "Price must be zero or more."})
                return
            with database() as connection:
                cursor = connection.execute(
                    "INSERT INTO published_seminars(mobile,title,mode,schedule,venue,price) VALUES (?, ?, ?, ?, ?, ?)",
                    (mobile, title, mode, schedule, str(data.get("venue", "")).strip() or None, price),
                )
            self.send_json(201, {"id": cursor.lastrowid})
            return

        if path == "/api/media":
            mobile = self.require_mobile()
            if not mobile:
                return
            parsed = self.read_multipart()
            if not parsed:
                self.send_json(400, {"error": "Upload requires multipart form data."})
                return
            fields, files = parsed
            upload = files.get("file")
            title = str(fields.get("title", "")).strip()
            category = str(fields.get("category", "creation"))
            if not upload or not title or category not in ("photo", "audio", "video", "seminar"):
                self.send_json(400, {"error": "Add a title and valid media file/category."})
                return
            if len(upload["content"]) > 50 * 1024 * 1024:
                self.send_json(413, {"error": "Media must be 50 MB or smaller."})
                return
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", upload["filename"])
            stored_name = f"{secrets.token_hex(12)}_{safe_name}"
            (UPLOADS / stored_name).write_bytes(upload["content"])
            media_type = upload["mime"].split("/", 1)[0]
            cv = computer_vision_analyze(upload["filename"], upload["mime"], upload["content"]) if media_type == "image" else {
                "method": "non-image metadata",
                "safetyStatus": "review-required",
            }
            nlp = nlp_analyze(title)
            with database() as connection:
                connection.execute(
                    "INSERT INTO media(mobile,title,media_type,category,latest,original,filename,mime_type,seminar_title) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (mobile, title, media_type, category, int(fields.get("latest") == "1"), int(fields.get("original") == "1"), stored_name, upload["mime"], str(fields.get("seminarTitle", "")).strip() or None),
                )
                source_id = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
                connection.execute(
                    "INSERT INTO ai_analyses(source_type,source_id,analysis_type,payload) VALUES (?, ?, ?, ?)",
                    ("media", str(source_id), "computer-vision", json.dumps(cv)),
                )
                connection.execute(
                    "INSERT INTO ai_analyses(source_type,source_id,analysis_type,payload) VALUES (?, ?, ?, ?)",
                    ("media", str(source_id), "nlp", json.dumps(nlp)),
                )
            self.send_json(201, {"uploaded": True, "filename": stored_name, "computerVision": cv, "nlp": nlp})
            return

        data = self.read_json()
        if data is None:
            self.send_json(400, {"error": "Invalid JSON request."})
            return

        if path == "/api/otp/send":
            mobile = "".join(filter(str.isdigit, str(data.get("mobile", ""))))
            residence = str(data.get("residence", "india"))
            valid_mobile = (len(mobile) == 10 and mobile[0] in "6789") if residence == "india" else 8 <= len(mobile) <= 15
            if not valid_mobile:
                self.send_json(400, {"error": "Enter a valid mobile number."})
                return
            if residence == "india":
                fingerprint = identity_fingerprint(data.get("aadhaarHash"))
                if fingerprint is None:
                    self.send_json(400, {"error": "Complete Aadhaar-format verification."})
                    return
            else:
                combined = str(data.get("identityHash", "")) + str(data.get("documentHash", ""))
                fingerprint = identity_fingerprint(hashlib.sha256(combined.encode("ascii")).hexdigest())
                if fingerprint is None or not str(data.get("country", "")).strip():
                    self.send_json(400, {"error": "Complete international identity proof."})
                    return
            self.send_json(200, {"sent": True, "demoOtp": "123456"})
            return

        if path == "/api/otp/verify":
            mobile = "".join(filter(str.isdigit, str(data.get("mobile", ""))))
            otp = str(data.get("otp", ""))
            residence = str(data.get("residence", "india"))
            if residence == "india":
                proof = str(data.get("aadhaarHash", "")).lower()
            else:
                proof = hashlib.sha256((str(data.get("identityHash", "")) + str(data.get("documentHash", ""))).encode("ascii")).hexdigest()
            fingerprint = identity_fingerprint(proof)
            if otp != "123456" or not (8 <= len(mobile) <= 15) or fingerprint is None:
                self.send_json(401, {"error": "Identity or OTP verification failed."})
                return
            token = secrets.token_urlsafe(32)
            with database() as connection:
                connection.execute("DELETE FROM sessions WHERE mobile = ?", (mobile,))
                connection.execute(
                    "INSERT INTO sessions(token, mobile, aadhaar_fingerprint, residence) VALUES (?, ?, ?, ?)",
                    (token, mobile, fingerprint, residence),
                )
            body = json.dumps({"mobile": mobile, "aadhaarVerified": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", f"tf_session={token}; HttpOnly; SameSite=Lax; Path=/")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/logout":
            token = self.cookie_token()
            if token:
                with database() as connection:
                    connection.execute("DELETE FROM sessions WHERE token = ?", (token,))
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", "tf_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/upi/reauth":
            mobile = self.require_mobile()
            if not mobile:
                return
            if str(data.get("otp", "")) != "123456":
                self.send_json(401, {"error": "UPI transaction OTP failed."})
                return
            residence = str(data.get("residence", ""))
            if residence == "india":
                proof = str(data.get("aadhaarHash", "")).lower()
            else:
                proof = hashlib.sha256((str(data.get("identityHash", "")) + str(data.get("documentHash", ""))).encode("ascii")).hexdigest()
            fingerprint = identity_fingerprint(proof)
            token = self.cookie_token()
            with database() as connection:
                row = connection.execute(
                    "SELECT aadhaar_fingerprint,residence FROM sessions WHERE token = ?", (token,)
                ).fetchone()
                if not row or fingerprint is None or not hmac.compare_digest(fingerprint, row["aadhaar_fingerprint"] or "") or residence != (row["residence"] or ""):
                    self.send_json(401, {"error": "UPI transaction identity proof does not match your account."})
                    return
                transaction_token = secrets.token_urlsafe(24)
                expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
                connection.execute(
                    "UPDATE sessions SET transaction_token = ?, transaction_expires = ? WHERE token = ?",
                    (transaction_token, expires, token),
                )
            self.send_json(200, {"transactionToken": transaction_token})
            return

        if path == "/api/bookings":
            mobile = self.require_mobile()
            if not mobile:
                return
            transaction_token = str(data.get("transactionToken", ""))
            session_token = self.cookie_token()
            with database() as connection:
                row = connection.execute(
                    "SELECT transaction_token,transaction_expires FROM sessions WHERE token = ?", (session_token,)
                ).fetchone()
                valid = bool(row and transaction_token and hmac.compare_digest(transaction_token, row["transaction_token"] or ""))
                if valid:
                    try:
                        valid = datetime.now(timezone.utc) < datetime.fromisoformat(row["transaction_expires"])
                    except (TypeError, ValueError):
                        valid = False
            if not valid:
                self.send_json(401, {"error": "Fresh identity and OTP re-authentication is required for UPI."})
                return
            talent_id = int(data.get("talentId", 0))
            talent_name = str(data.get("talentName", ""))[:100]
            booking_date = str(data.get("date", ""))
            hours = int(data.get("hours", 0))
            total = float(data.get("total", 0))
            upi_id = str(data.get("upiId", "")).strip()
            if talent_id <= 0 or not talent_name or not booking_date or hours < 1 or total < 0:
                self.send_json(400, {"error": "Invalid booking details."})
                return
            if not upi_id or "@" not in upi_id or len(upi_id) > 100:
                self.send_json(400, {"error": "Enter a valid UPI ID."})
                return
            try:
                viewers = int(data.get("viewerCount", 0))
            except (TypeError, ValueError):
                viewers = 0
            expected_commission = commission_for_viewers(viewers)
            reference = "TF-" + secrets.token_hex(3).upper()
            with database() as connection:
                connection.execute(
                    "INSERT INTO bookings(reference, mobile, talent_id, talent_name, booking_date, hours, total, upi_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (reference, mobile, talent_id, talent_name, booking_date, hours, total, upi_id),
                )
            self.send_json(201, {"reference": reference, "status": "requested", "commission": expected_commission})
            return

        if path == "/api/seminars/register":
            mobile = self.require_mobile()
            if not mobile:
                return
            seminar_id = int(data.get("seminarId", 0))
            if seminar_id <= 0:
                self.send_json(400, {"error": "Invalid seminar."})
                return
            with database() as connection:
                connection.execute(
                    "INSERT OR IGNORE INTO seminar_registrations(mobile, seminar_id) VALUES (?, ?)",
                    (mobile, seminar_id),
                )
            self.send_json(200, {"registered": True})
            return

        if path == "/api/seminars/cancel":
            mobile = self.require_mobile()
            if not mobile:
                return
            seminar_id = int(data.get("seminarId", 0))
            with database() as connection:
                connection.execute(
                    "DELETE FROM seminar_registrations WHERE mobile = ? AND seminar_id = ?",
                    (mobile, seminar_id),
                )
            self.send_json(200, {"cancelled": True})
            return

        if path == "/api/profiles":
            name = str(data.get("name", "")).strip()
            talent = str(data.get("talent", "")).strip()
            rate = float(data.get("rate", -1))
            age_group = str(data.get("ageGroup", ""))
            guardian_mobile = "".join(filter(str.isdigit, str(data.get("guardianMobile", ""))))
            consent = bool(data.get("consent"))
            if len(name) < 2 or not talent or rate < 0 or not consent:
                self.send_json(400, {"error": "Complete the required profile fields and consent."})
                return
            if age_group == "minor" and (len(guardian_mobile) != 10 or guardian_mobile[0] not in "6789"):
                self.send_json(400, {"error": "Guardian's valid mobile number is required."})
                return
            status = "pending_guardian_consent" if age_group == "minor" else "active"
            with database() as connection:
                connection.execute(
                    "INSERT INTO profiles(name,district,talent,rate,age_group,guardian_mobile,consent,status,license_type,license_number,license_filename) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                    (name, str(data.get("district", "")), talent, rate, age_group, guardian_mobile or None, status, str(data.get("licenseType", "none")), str(data.get("licenseNumber", "")), str(data.get("licenseFilename", ""))),
                )
            self.send_json(201, {"status": status})
            return

        if path == "/api/waitlist":
            email = str(data.get("email", "")).strip().lower()
            if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
                self.send_json(400, {"error": "Enter a valid email."})
                return
            with database() as connection:
                connection.execute("INSERT OR IGNORE INTO waitlist(email) VALUES (?)", (email,))
            self.send_json(200, {"added": True})
            return

        if path == "/api/reports":
            report_type = str(data.get("type", "")).strip()
            if not report_type:
                self.send_json(400, {"error": "Select a report type."})
                return
            reference = "TF-R-" + secrets.token_hex(3).upper()
            with database() as connection:
                connection.execute(
                    "INSERT INTO reports(type, details, reference) VALUES (?, ?, ?)",
                    (report_type, str(data.get("details", "")), reference),
                )
            self.send_json(201, {"reference": reference})
            return

        self.send_json(404, {"error": "Unknown API endpoint."})


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), TalentFinderHandler)
    print(f"Talent Finder running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
