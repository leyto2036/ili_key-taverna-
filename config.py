import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///taverna.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    VENUE_NAME = os.environ.get("VENUE_NAME", "Taverna Yamas")
    VENUE_ADDRESS = os.environ.get("VENUE_ADDRESS", "Dollmannstraße 27, 81541 München")
    VENUE_PHONE = os.environ.get("VENUE_PHONE", "089 4483787")
    VENUE_EMAIL = os.environ.get("VENUE_EMAIL", "")
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    VENUE_TIMEZONE = os.environ.get("VENUE_TIMEZONE", "Europe/Berlin")
    VENUE_HOURS_MON = os.environ.get("VENUE_HOURS_MON", "11:00-14:00,17:00-23:00")
    VENUE_HOURS_TUE = os.environ.get("VENUE_HOURS_TUE", "")
    VENUE_HOURS_WED = os.environ.get("VENUE_HOURS_WED", "")
    VENUE_HOURS_THU = os.environ.get("VENUE_HOURS_THU", "")
    VENUE_HOURS_FRI = os.environ.get("VENUE_HOURS_FRI", "11:00-23:00")
    VENUE_HOURS_SAT = os.environ.get("VENUE_HOURS_SAT", "11:00-23:00")
    VENUE_HOURS_SUN = os.environ.get("VENUE_HOURS_SUN", "11:00-23:00")
    KITCHEN_CUTOFF_MINUTES = os.environ.get("KITCHEN_CUTOFF_MINUTES", "30")
    RESERVATION_DURATION_MINUTES = os.environ.get("RESERVATION_DURATION_MINUTES", "60")
    TERRACE_WINTER_WARNING = os.environ.get("TERRACE_WINTER_WARNING", "true").strip().lower() in {"1", "true", "yes", "on"}
    GOOGLE_MAPS_URL = os.environ.get("GOOGLE_MAPS_URL", "")
    GOOGLE_MAPS_EMBED_URL = os.environ.get("GOOGLE_MAPS_EMBED_URL", "")

    LEGAL_COMPANY_NAME = os.environ.get("LEGAL_COMPANY_NAME", "Taverna Yamas")
    LEGAL_OWNER = os.environ.get("LEGAL_OWNER", "Anush Melikyan")
    LEGAL_ADDRESS = os.environ.get("LEGAL_ADDRESS", "Dollmannstraße 27, 81541 München")
    LEGAL_FAX = os.environ.get("LEGAL_FAX", "0800 202 07 702")
    LEGAL_REGISTER = os.environ.get("LEGAL_REGISTER", "")
    LEGAL_TAX_NUMBER = os.environ.get("LEGAL_TAX_NUMBER", "")
    LEGAL_VAT_ID = os.environ.get("LEGAL_VAT_ID", "")
    VAT_RATE_DISPLAY = os.environ.get("VAT_RATE_DISPLAY", "")
    CASH_REGISTER_NUMBER = os.environ.get("CASH_REGISTER_NUMBER", "")
    TSE_SERIAL_NUMBER = os.environ.get("TSE_SERIAL_NUMBER", "")

    CURRENCY = os.environ.get("CURRENCY", "eur").lower()

    STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
    STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")

    PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
    PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
    PAYPAL_API_BASE = os.environ.get("PAYPAL_API_BASE", "https://api-m.sandbox.paypal.com")

    TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
    TELEGRAM_BOOKING_CHAT_ID = os.environ.get("TELEGRAM_BOOKING_CHAT_ID", "")
    TELEGRAM_ALLOWED_USER_IDS = os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "")
    STAFF_API_TOKEN = os.environ.get("STAFF_API_TOKEN", "")
    TAVERNA_API_BASE_URL = os.environ.get("TAVERNA_API_BASE_URL", "")
    DISABLE_EMBEDDED_BOT = os.environ.get("DISABLE_EMBEDDED_BOT", "")
    COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "")

    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    DEMO_NOTIFY_EMAIL = os.environ.get("DEMO_NOTIFY_EMAIL", "")
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
    RESEND_FROM = os.environ.get("RESEND_FROM", "")
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = os.environ.get("SMTP_PORT", "587")
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM = os.environ.get("SMTP_FROM", "")
