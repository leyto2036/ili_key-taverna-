"""Flask backend for Taverna Yamas. Payment success is trusted only after a verified Stripe webhook."""
from __future__ import annotations
import threading

import csv
import hashlib
import hmac
import io
import os
import re
import time
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from functools import lru_cache, wraps
from pathlib import Path
from urllib.parse import quote_plus, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import click
import requests
from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   render_template_string,
                   send_from_directory, request, session, url_for, Response)
from flask_login import (LoginManager, current_user, login_required, login_user,
                         logout_user)
from flask_wtf.csrf import CSRFProtect, generate_csrf
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

from extensions import db
from models import ContentBlock, MenuItem, Order, OrderItem, Reservation, ReservationTableLock, User
import json

BASE_DIR = Path(__file__).resolve().parent

CENT = Decimal("0.01")
PICKUP_DISCOUNT = Decimal("0.10")
MAX_ORDER_ITEM_QUANTITY = 20
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}

env_file = BASE_DIR / ".env"
if env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file, override=False)
    except ImportError:
        for _line in env_file.read_text(encoding="utf-8").splitlines():
            _s = _line.strip()
            if not _s or _s.startswith("#") or "=" not in _s:
                continue
            _k, _v = _s.split("=", 1)
            _k = _k.strip()
            _v = _v.strip().strip('"').strip("'")
            if _k and _k not in os.environ:
                os.environ[_k] = _v
secret_key = os.environ.get("SECRET_KEY", "").strip()
if len(secret_key) < 32:
    raise RuntimeError("SECRET_KEY must be configured with at least 32 characters.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secret_key,
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///taverna.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/"),
    GOOGLE_MAPS_URL=os.environ.get("GOOGLE_MAPS_URL", "").strip(),
    GOOGLE_MAPS_EMBED_URL=os.environ.get("GOOGLE_MAPS_EMBED_URL", "").strip(),
    VENUE_NAME=(os.environ.get("VENUE_NAME") or "Taverna Yamas").strip(),
    VENUE_ADDRESS=(os.environ.get("VENUE_ADDRESS") or "Dollmannstraße 27, 81541 München").strip(),
    VENUE_PHONE=(os.environ.get("VENUE_PHONE") or "089 4483787").strip(),
    VENUE_EMAIL=os.environ.get("VENUE_EMAIL", "").strip(),
    LEGAL_COMPANY_NAME=(os.environ.get("LEGAL_COMPANY_NAME") or "Taverna Yamas").strip(),
    LEGAL_OWNER=(os.environ.get("LEGAL_OWNER") or "Anush Melikyan").strip(),
    LEGAL_ADDRESS=(os.environ.get("LEGAL_ADDRESS") or "Dollmannstraße 27, 81541 München").strip(),
    LEGAL_FAX=(os.environ.get("LEGAL_FAX") or "0800 202 07 702").strip(),
    LEGAL_REGISTER=os.environ.get("LEGAL_REGISTER", "").strip(),
    LEGAL_TAX_NUMBER=os.environ.get("LEGAL_TAX_NUMBER", "").strip(),
    LEGAL_VAT_ID=os.environ.get("LEGAL_VAT_ID", "").strip(),
    VAT_RATE_DISPLAY=os.environ.get("VAT_RATE_DISPLAY", "").strip(),
    CASH_REGISTER_NUMBER=os.environ.get("CASH_REGISTER_NUMBER", "").strip(),
    TSE_SERIAL_NUMBER=os.environ.get("TSE_SERIAL_NUMBER", "").strip(),
    VENUE_TIMEZONE=os.environ.get("VENUE_TIMEZONE", "Europe/Berlin").strip() or "Europe/Berlin",
    VENUE_HOURS_MON=os.environ.get("VENUE_HOURS_MON", "11:00-14:00,17:00-23:00"),
    VENUE_HOURS_TUE=os.environ.get("VENUE_HOURS_TUE", ""),
    VENUE_HOURS_WED=os.environ.get("VENUE_HOURS_WED", ""),
    VENUE_HOURS_THU=os.environ.get("VENUE_HOURS_THU", ""),
    VENUE_HOURS_FRI=os.environ.get("VENUE_HOURS_FRI", "11:00-23:00"),
    VENUE_HOURS_SAT=os.environ.get("VENUE_HOURS_SAT", "11:00-23:00"),
    VENUE_HOURS_SUN=os.environ.get("VENUE_HOURS_SUN", "11:00-23:00"),
    KITCHEN_CUTOFF_MINUTES=os.environ.get("KITCHEN_CUTOFF_MINUTES", "30"),
    RESERVATION_DURATION_MINUTES=os.environ.get("RESERVATION_DURATION_MINUTES", "60"),
    TERRACE_WINTER_WARNING=os.environ.get("TERRACE_WINTER_WARNING", "true").strip().lower() in {"1", "true", "yes", "on"},
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    UPLOAD_FOLDER=str(BASE_DIR / "static" / "uploads"),
    WTF_CSRF_TIME_LIMIT=3600,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
        or (
            not os.environ.get("COOKIE_SECURE")
            and (
                bool(os.environ.get("RENDER") or os.environ.get("WEBSITE_HOSTNAME"))
                or os.environ.get("PUBLIC_BASE_URL", "").strip().lower().startswith("https://")
            )
        )
    ),
)
try:
    _trusted_proxy_count = max(0, int(os.environ.get("TRUSTED_PROXY_COUNT", "0")))
except (TypeError, ValueError):
    _trusted_proxy_count = 0
if _trusted_proxy_count:
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=_trusted_proxy_count,
        x_proto=_trusted_proxy_count,
        x_host=_trusted_proxy_count,
        x_prefix=_trusted_proxy_count,
    )
db.init_app(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to continue."

try:
    _VENUE_TIMEZONE = ZoneInfo(app.config["VENUE_TIMEZONE"])
except (ZoneInfoNotFoundError, ValueError):
    app.logger.error("Invalid VENUE_TIMEZONE; falling back to Europe/Berlin.")
    _VENUE_TIMEZONE = ZoneInfo("Europe/Berlin")


def _read_bounded_minutes(config_key: str, default: int, maximum: int) -> int:
    try:
        value = int(app.config[config_key])
    except (TypeError, ValueError):
        app.logger.error("Invalid %s; using %s.", config_key, default)
        return default
    if not 0 <= value <= maximum:
        app.logger.error("%s must be between 0 and %s; using %s.", config_key, maximum, default)
        return default
    return value


def _strict_int(value) -> int:
    if isinstance(value, bool):
        raise ValueError("Boolean is not an integer quantity.")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value.strip()):
        return int(value.strip())
    raise ValueError("Expected an integer.")


def _request_idempotency_key(data, field_name: str) -> str | None:
    value = request.headers.get("Idempotency-Key") or data.get(field_name) or ""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not 16 <= len(value) <= 128 or not re.fullmatch(r"[A-Za-z0-9._:-]+", value):
        return None
    return value


def _bounded_input_text(value, default: str, max_length: int) -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValueError("Expected text input.")
    return value.strip()[:max_length]


def _request_payload_hash(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


_KITCHEN_CUTOFF_MINUTES = _read_bounded_minutes("KITCHEN_CUTOFF_MINUTES", 30, 180)
_RESERVATION_DURATION_MINUTES = _read_bounded_minutes("RESERVATION_DURATION_MINUTES", 60, 360)
RESERVATION_ZONE_CAPACITY = {
    "indoor": {
        resource: {"is_bookable": True, "capacity": 4}
        for resource in range(1, 4)
    },
    "indoor_extra": {
        resource: {"is_bookable": False, "capacity": 1}
        for resource in range(201, 206)
    },
    "arcade": {
        resource: {"is_bookable": False, "capacity": 1}
        for resource in range(301, 305)
    },
    "upper_arcade": {
        resource: {"is_bookable": False, "capacity": 3}
        for resource in range(501, 502)
    },
    "bar": {
        resource: {"is_bookable": False, "capacity": 1}
        for resource in range(401, 404)
    },
    "bar_hall": {
        resource: {"is_bookable": False, "capacity": 1}
        for resource in range(601, 605)
    },
    "terrace": {
        resource: {"is_bookable": True, "capacity": 4}
        for resource in range(1, 7)
    },
}
RESERVATION_ZONE_ALIASES = {
    "indoor": "indoor",
    "indoor_extra": "indoor_extra",
    "arcade": "arcade",
    "upper_arcade": "upper_arcade",
    "bar": "bar",
    "bar_hall": "bar_hall",
    "terrace": "terrace",
}
RESERVATION_BOOKABLE_ZONES = {
    zone
    for zone, resources in RESERVATION_ZONE_CAPACITY.items()
    if any(resource["is_bookable"] for resource in resources.values())
}

def reservation_resource_is_bookable(zone: str, resource_number: int) -> bool:
    resource = RESERVATION_ZONE_CAPACITY.get(zone, {}).get(resource_number)
    return bool(resource and resource["is_bookable"])
_HOURS_ENV_KEYS = (
    "VENUE_HOURS_MON", "VENUE_HOURS_TUE", "VENUE_HOURS_WED",
    "VENUE_HOURS_THU", "VENUE_HOURS_FRI", "VENUE_HOURS_SAT", "VENUE_HOURS_SUN",
)


def _parse_venue_hours() -> dict[int, tuple[tuple[datetime_time, datetime_time], ...]]:
    schedule = {}
    for day, config_key in enumerate(_HOURS_ENV_KEYS):
        intervals = []
        raw_value = str(app.config.get(config_key, "") or "").strip()
        if raw_value:
            for raw_interval in raw_value.split(","):
                try:
                    start_text, end_text = raw_interval.strip().split("-", 1)
                    start_time = datetime_time.fromisoformat(start_text.strip())
                    end_time = datetime_time.fromisoformat(end_text.strip())
                except ValueError as exc:
                    raise ValueError(f"{config_key} has an invalid time interval.") from exc
                if start_time >= end_time or start_time.second or end_time.second:
                    raise ValueError(f"{config_key} must contain increasing HH:MM intervals.")
                intervals.append((start_time, end_time))
        intervals.sort()
        if any(current[0] < previous[1] for previous, current in zip(intervals, intervals[1:])):
            raise ValueError(f"{config_key} contains overlapping intervals.")
        schedule[day] = tuple(intervals)
    return schedule


try:
    _VENUE_HOURS = _parse_venue_hours()
except ValueError as exc:
    app.logger.error("Invalid venue opening hours; online services are closed: %s", exc)
    _VENUE_HOURS = {day: () for day in range(7)}


def _venue_now() -> datetime:
    return datetime.now(_VENUE_TIMEZONE)


def _is_venue_open(now: datetime | None = None) -> bool:
    local_now = (now or _venue_now()).astimezone(_VENUE_TIMEZONE)
    local_time = local_now.time().replace(tzinfo=None)
    return any(
        opening <= local_time < closing
        for opening, closing in _VENUE_HOURS.get(local_now.weekday(), ())
    )


def _reservation_fits_open_hours(
    reservation_date: date,
    reservation_time: datetime_time,
    duration_minutes: int | None = None,
) -> bool:
    duration = duration_minutes or _RESERVATION_DURATION_MINUTES
    start = datetime.combine(reservation_date, reservation_time)
    end = start + timedelta(minutes=duration)
    return any(
        start >= datetime.combine(reservation_date, opening)
        and end <= datetime.combine(reservation_date, closing)
        for opening, closing in _VENUE_HOURS.get(reservation_date.weekday(), ())
    )


def _is_kitchen_accepting_orders(now: datetime | None = None) -> bool:
    local_now = (now or _venue_now()).astimezone(_VENUE_TIMEZONE)
    local_time = local_now.time().replace(tzinfo=None)
    for opening, closing in _VENUE_HOURS.get(local_now.weekday(), ()):
        kitchen_close = (
            datetime.combine(local_now.date(), closing)
            - timedelta(minutes=_KITCHEN_CUTOFF_MINUTES)
        ).time()
        if opening <= local_time < kitchen_close:
            return True
    return False


def _format_schedule_for_language(lang: str) -> dict[str, str]:
    language_data = {
        "de": {
            "days": ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
            "closed": "geschlossen",
            "unknown": "Online derzeit geschlossen; Öffnungszeiten bitte bestätigen",
            "kitchen": "Küche/Online-Bestellungen",
            "last_order": "Letzte Bestellannahme",
            "cutoff": f"{_KITCHEN_CUTOFF_MINUTES} Min. vor Schließung",
            "reservation": f"Reservierungen müssen in die Öffnungszeiten passen (Dauer: {_RESERVATION_DURATION_MINUTES} Min.).",
        },
        "en": {
            "days": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
            "closed": "closed",
            "unknown": "Online service currently closed; hours need confirmation",
            "kitchen": "Kitchen / online orders",
            "last_order": "Last order",
            "cutoff": f"{_KITCHEN_CUTOFF_MINUTES} min before closing",
            "reservation": f"Reservations must fit within opening hours (duration: {_RESERVATION_DURATION_MINUTES} min).",
        },
        "ru": {
            "days": ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"),
            "closed": "закрыто",
            "unknown": "онлайн-заказы закрыты до подтверждения графика",
            "kitchen": "Кухня / онлайн-заказы",
            "last_order": "Последний заказ",
            "cutoff": f"за {_KITCHEN_CUTOFF_MINUTES} мин. до закрытия",
            "reservation": f"Бронь должна закончиться до закрытия (длительность: {_RESERVATION_DURATION_MINUTES} мин.).",
        },
    }
    data = language_data.get(lang, language_data["de"])
    days = data["days"]

    def interval_text(day: int) -> str:
        return ", ".join(
            f"{opening.strftime('%H:%M')}–{closing.strftime('%H:%M')}"
            for opening, closing in _VENUE_HOURS.get(day, ())
        ) or data["closed"]

    mon = f"{days[0]}: {interval_text(0)}"
    tue_thu = [interval_text(day) for day in (1, 2, 3)]
    if not any(_VENUE_HOURS.get(day) for day in (1, 2, 3)):
        tue = f"{days[1]}–{days[3]}: {data['unknown']}"
    elif len(set(tue_thu)) == 1:
        tue = f"{days[1]}–{days[3]}: {tue_thu[0]}"
    else:
        tue = " · ".join(f"{days[day]}: {interval_text(day)}" for day in (1, 2, 3))
    fri_sun = [interval_text(day) for day in (4, 5, 6)]
    if len(set(fri_sun)) == 1:
        fri = f"{days[4]}–{days[6]}: {fri_sun[0]}"
    else:
        fri = " · ".join(f"{days[day]}: {interval_text(day)}" for day in (4, 5, 6))

    last_orders = {}
    for day, intervals in _VENUE_HOURS.items():
        if intervals:
            last_orders[day] = ", ".join(
                (datetime.combine(date.today(), closing) - timedelta(minutes=_KITCHEN_CUTOFF_MINUTES))
                .strftime("%H:%M")
                for _, closing in intervals
            )
    grouped = []
    for day in range(7):
        value = last_orders.get(day)
        if not value:
            continue
        if grouped and grouped[-1][2] == value and grouped[-1][1] == day - 1:
            grouped[-1] = (grouped[-1][0], day, value)
        else:
            grouped.append((day, day, value))
    kitchen_details = "; ".join(
        f"{days[start] if start == end else f'{days[start]}–{days[end]}'}: {times}"
        for start, end, times in grouped
    )
    kitchen = (
        f"{data['kitchen']}: {kitchen_details} ({data['cutoff']})"
        if kitchen_details
        else f"{data['kitchen']}: {data['unknown']}"
    )
    return {
        "hours_mon": mon,
        "hours_tue": tue,
        "hours_fri": fri,
        "hours_kitchen": f"{data['last_order']}: {kitchen}",
        "hours_reservation": data["reservation"],
    }

TRANSLATIONS = {
    'de': {
        'title': 'Taverna Yamas | Griechisches Restaurant in München',
        'subtitle': 'Traditionelle griechische Küche im Herzen von München',
        'about_title': 'Taverna Yamas München',
        'about_text': 'Willkommen in der Taverna Yamas! Genießen Sie authentische griechische Spezialitäten, frisch zubereitete Grillgerichte und erlesene Weine in gemütlicher Atmosphäre im Herzen von München.',
        'address_label': 'Dollmannstraße 27, 81541 München',
        'menu_btn': 'Speisekarte öffnen',
        'menu_photos_btn': 'Speisekarte Fotos',
        'menu_title': 'Unsere Speisekarte',
        'order_btn': 'Essen bestellen',
        'to_order': 'Bestellen',
        'back_to_menu': 'Zurück',
        'tables_btn': 'Tisch reservieren',
        'tables_edit': 'Plätze bearbeiten',
        'tables_modal_title': 'Tischreservierung & Sitzplan',
        'tables_info': 'Online buchbar: Taverna-Hauptsaal und Terrasse.',
        'date_label': 'Datum',
        'time_label': 'Uhrzeit',
        'persons_label': 'Personenanzahl',
        'reserve_submit': 'Verbindlich reservieren',
        'reserve_success': 'Vielen Dank! Ihre Reservierung war erfolgreich.',
        'order_modal_title': 'Wählen Sie Ihre Bestellmethode',
        'pickup_title': 'Selbstabholung (-10%)',
        'pickup_sub': 'Abholung in ca. 20–25 Min. Telefon: 089 4483787',
        'partners_title': 'Oder über Lieferpartner:',
        'clipboard_copied': 'Bestellung in die Zwischenablage kopiert!',
        'delivery_info': 'Lieferinformationen',
        'min_order': 'Mindestbestellwert:',
        'del_cost': 'Lieferkosten:',
        'del_time': 'Ca. Lieferzeit:',
        'min_unit': 'Min.',
        'pcs_unit': 'Stk.',
        'cart_title': 'Warenkorb',
        'cart_empty': 'Ihr Warenkorb ist leer',
        'total_sum': 'Gesamtsumme:',
        'checkout_btn': 'Bestellung absenden',
        'sidebar_header': 'Information & Impressum',
        'toggle_tools': '🛠️ Editor-Werkzeuge umschalten',
        'block_btn': '+ Block',
        'hours_title': 'Öffnungszeiten',
        'hours_mon': 'Mo: Geschlossen',
        'hours_tue': 'Di - Do: 11:00–14:00, 17:00–23:00',
        'hours_fri': 'Fr - So: 11:00–23:00 (durchgehend)',
        'contact_venue': 'Kontakt zum Restaurant',
        'contact_dev': 'Kontakt zum Entwickler',
        'legal_title': 'Impressum & Rechtliches (DSGVO)',
        'legal_name': 'Taverna Yamas',
        'legal_address': 'Dollmannstraße 27, 81541 München',
        'legal_tax': 'Steuernummer: [eintragen]',
        'privacy_policy': 'Datenschutzerklärung',
        'dev_by': 'Developed by ili key'
    },
    'en': {
        'title': 'Taverna Yamas | Greek Restaurant in Munich',
        'subtitle': 'Traditional Greek cuisine in the heart of Munich',
        'about_title': 'Taverna Yamas Munich',
        'about_text': 'Welcome to Taverna Yamas! Enjoy authentic Greek specialties, freshly grilled dishes, and fine wines in a cozy atmosphere in the heart of Munich.',
        'address_label': 'Dollmannstraße 27, 81541 München',
        'menu_btn': 'Open Menu',
        'menu_photos_btn': 'Menu Photos',
        'menu_title': 'Our Menu',
        'order_btn': 'Order Food',
        'to_order': 'Order',
        'back_to_menu': 'Back',
        'tables_btn': 'Reserve a table',
        'tables_edit': 'Edit seats',
        'tables_modal_title': 'Table Reservation & Seating Plan',
        'tables_info': 'Online booking: Taverna hall and terrace.',
        'date_label': 'Date',
        'time_label': 'Time',
        'persons_label': 'Number of guests',
        'reserve_submit': 'Book Table',
        'reserve_success': 'Thank you! Your reservation was successful.',
        'order_modal_title': 'Select Ordering Method',
        'pickup_title': 'Self-Pickup (-10%)',
        'pickup_sub': 'Ready in ~20–25 min. Phone: 089 4483787',
        'partners_title': 'Or via delivery partners:',
        'clipboard_copied': 'Order copied to clipboard!',
        'delivery_info': 'Delivery Information',
        'min_order': 'Min. order:',
        'del_cost': 'Delivery fee:',
        'del_time': 'Est. delivery time:',
        'min_unit': 'min',
        'pcs_unit': 'pcs',
        'cart_title': 'Cart',
        'cart_empty': 'Your cart is empty',
        'total_sum': 'Total:',
        'checkout_btn': 'Send Order',
        'sidebar_header': 'Information & Impressum',
        'toggle_tools': '🛠️ Toggle Editor Tools',
        'block_btn': '+ Block',
        'hours_title': 'Opening Hours',
        'hours_mon': 'Mon: Closed',
        'hours_tue': 'Tue - Thu: 11:00–14:00, 17:00–23:00',
        'hours_fri': 'Fri - Sun: 11:00–23:00 (non-stop)',
        'contact_venue': 'Contact Venue',
        'contact_dev': 'Contact Developer',
        'legal_title': 'Impressum & Legal Info',
        'legal_name': 'Taverna Yamas',
        'legal_address': 'Dollmannstraße 27, 81541 München',
        'legal_tax': 'Steuernummer: [eintragen]',
        'privacy_policy': 'Privacy Policy (DSGVO)',
        'dev_by': 'Developed by ili key'
    },
    'ru': {
        'title': 'Taverna Yamas | Греческий ресторан в Мюнхене',
        'subtitle': 'Традиционная греческая кухня в сердце Мюнхена',
        'about_title': 'Taverna Yamas München',
        'about_text': 'Добро пожаловать в Таверну Ямас! Насладитесь аутентичными греческими блюдами, свежими кушаньями на гриле и уютной атмосферой в самом центре Мюнхена.',
        'address_label': 'Dollmannstraße 27, 81541 München',
        'menu_btn': 'Открыть меню',
        'menu_photos_btn': 'Фото меню',
        'menu_title': 'Наше меню',
        'order_btn': 'Заказать еду',
        'to_order': 'Заказать',
        'back_to_menu': 'Назад',
        'tables_btn': 'Забронировать столик',
        'tables_edit': 'Изменить места',
        'tables_modal_title': 'Бронирование столика и схема зала',
        'tables_info': 'Онлайн-бронирование: зал Taverna и терраса.',
        'date_label': 'Дата',
        'time_label': 'Время',
        'persons_label': 'Количество гостей',
        'reserve_submit': 'Забронировать столик',
        'reserve_success': 'Спасибо! Бронирование успешное, мы с вами свяжемся в ближайшее время.',
        'order_modal_title': 'Выберите способ заказа',
        'pickup_title': 'Самовывоз (-10%)',
        'pickup_sub': 'Готовность через ~20-25 мин. Телефон: 089 4483787',
        'partners_title': 'Или через партнеров доставки:',
        'clipboard_copied': 'Состав заказа скопирован в буфер обмена!',
        'delivery_info': 'Информация о доставке',
        'min_order': 'Мин. сумма:',
        'del_cost': 'Стоимость доставки:',
        'del_time': 'Время доставки:',
        'min_unit': 'мин',
        'pcs_unit': 'шт.',
        'cart_title': 'Корзина заказа',
        'cart_empty': 'Корзина пуста',
        'total_sum': 'Итого к оплате:',
        'checkout_btn': 'Оформить заказ',
        'sidebar_header': 'Информация и Impressum',
        'toggle_tools': '🛠️ Включить/Выключить инструменты',
        'block_btn': '+ Блок',
        'hours_title': 'График работы',
        'hours_mon': 'Пн: Закрыто',
        'hours_tue': 'Вт - Чт: 11:00–14:00, 17:00–23:00',
        'hours_fri': 'Пт - Вс: 11:00–23:00 (без перерыва)',
        'contact_venue': 'Связь с заведением',
        'contact_dev': 'Связь с разработчиком',
        'legal_title': 'Impressum & Юр. информация (DSGVO)',
        'legal_name': 'Taverna Yamas',
        'legal_address': 'Dollmannstraße 27, 81541 München',
        'legal_tax': 'Steuernummer: [eintragen]',
        'privacy_policy': 'Политика конфиденциальности (DSGVO)',
        'dev_by': 'Developed by ili key'
    }
}

MENU_CATEGORIES = [
    ("Kalte Vorspeisen", "food", [
        ("Tsatsiki", "Joghurt-Dip mit Gurke und Knoblauch.", "6.20"),
        ("Tirokafteri", "Pikanter griechischer Käse-Dip.", "6.70"),
        ("Piperies ke Elies", "Peperoni und Oliven.", "6.50"),
        ("Dolmadakia", "Gefüllte Weinblätter.", "7.50"),
        ("Gigantes", "Griechische Riesenbohnen.", "6.50"),
        ("Kria Orektika (klein)", "Gemischte kalte Vorspeisen, kleine Portion.", "9.50"),
        ("Kria Orektika (groß)", "Gemischte kalte Vorspeisen, große Portion.", "14.50"),
    ]),
    ("Warme Vorspeisen", "food", [
        ("Tiropitakia", "Griechische Käse-Blätterteigtaschen.", "7.50"),
        ("Melintzanes kai Kolokithakia", "Auberginen und Zucchini.", "8.50"),
        ("Florines Gemistes", "Gefüllte Florina-Paprika.", "9.20"),
        ("Gavros", "Griechische Sardellen.", "10.90"),
        ("Kefalakia", "Warme griechische Fischvorspeise.", "10.90"),
    ]),
    ("Gyros & Pita", "food", [
        ("Pita Gyros", "Gyros im Pitabrot.", "7.00"),
        ("Pita Gyros Hähnchen", "Hähnchen-Gyros im Pitabrot.", "7.00"),
        ("Gyros", "Gyrosgericht.", "14.90"),
        ("Gyros Hähnchen", "Gyrosgericht mit Hähnchen.", "14.90"),
        ("Gyros-Calamari", "Gyros mit Calamari.", "19.00"),
        ("Gyros mit Metaxasauce", "Gyros mit Metaxasauce.", "16.50"),
    ]),
    ("Grillgerichte", "food", [
        ("Suzukaki", "Griechisches Hackfleischgericht vom Grill.", "13.90"),
        ("Bifteki", "Griechisches Hacksteak vom Grill.", "16.50"),
        ("Souvlaki", "Gegrillte Fleischspieße.", "15.90"),
        ("Souvlaki Galopoula", "Gegrillte Putenfleischspieße.", "15.90"),
    ]),
    ("Fischgerichte", "food", [
        ("Kalamaria", "Calamari.", "18.90"),
        ("Kalamaria Skaras", "Gegrillte Calamari.", "19.90"),
        ("Garides Sakaras", "Gegrillte Garnelen.", "26.90"),
        ("Tsipoura", "Gegrillte Dorade.", "23.90"),
        ("Fischplatte für 2 Personen", "Dorade, Baby-Calamari, Scampi und Zanderfilet.", "68.00"),
    ]),
    ("Weitere Hauptgerichte", "food", [
        ("Lachanika Tigania", "Griechisches Gemüsegericht aus der Pfanne.", "13.90"),
        ("Lachanika Tigania Feta", "Gemüsegericht aus der Pfanne mit Feta.", "14.90"),
        ("Calamari Gemisto", "Gefüllte Calamari.", "22.90"),
        ("Kotsi", "Gegrillte Schweinshaxe.", "22.90"),
        ("Kreas Panaristo (Kinderportion)", "Paniertes Fleisch, Kinderportion.", "8.70"),
    ]),
    ("Salate", "food", [
        ("Mikri Salata", "Kleiner Salat.", "4.50"),
        ("Mikri Salata Feta", "Kleiner Salat mit Feta.", "5.90"),
        ("Tomata", "Tomatensalat.", "5.60"),
        ("Anguri", "Gurkensalat.", "5.60"),
        ("Mikri Choriatiki", "Kleiner griechischer Bauernsalat.", "7.90"),
        ("Choriatiki", "Griechischer Bauernsalat.", "10.90"),
        ("Salata Galopoula", "Salat mit Pute.", "13.90"),
    ]),
    ("Pita & Käse", "food", [
        ("Pita", "Griechisches Pitabrot.", "2.90"),
        ("Pita Knoblauch", "Pitabrot mit Knoblauch.", "3.50"),
        ("Feta", "Griechischer Feta.", "8.90"),
        ("Feta Saganaki", "Gebackener Feta.", "9.50"),
    ]),
    ("Desserts", "food", [
        ("Jaogurti me Meli", "Griechischer Joghurt mit Honig.", "4.90"),
        ("Pagoto", "Eis.", "5.50"),
        ("Kadaifi", "Griechisches Kadaifi-Gebäck.", "6.90"),
        ("Milfei", "Griechisches Mille-feuille.", "6.90"),
    ]),
    ("Alkoholfreie Getränke", "drinks", [
        ("Orangensaft 0,2 l", "0,2 l", "3.00"),
        ("Kirschsaft 0,2 l", "0,2 l", "3.00"),
        ("Apfelsaft 0,2 l", "0,2 l", "3.00"),
        ("Cola 0,33 l", "0,33 l", "3.50"),
        ("Spezi 0,33 l", "0,33 l", "3.50"),
        ("Schorle 0,25 l", "0,25 l", "4.00"),
        ("Red Bull 0,25 l", "0,25 l", "5.00"),
        ("Mineralwasser 0,25 l", "0,25 l", "2.00"),
        ("Mineralwasser 0,75 l", "0,75 l", "4.50"),
    ]),
    ("Bier", "drinks", [
        ("Helles 0,5 l", "0,5 l", "4.00"),
        ("Radler 0,5 l", "0,5 l", "4.00"),
        ("Dunkel 0,5 l", "0,5 l", "4.50"),
        ("Weißbier 0,5 l", "0,5 l", "4.50"),
        ("Heineken 0,33 l", "0,33 l", "4.00"),
        ("Desperados 0,33 l", "0,33 l", "5.00"),
    ]),
    ("Wein", "drinks", [
        ("Weinschorle 0,4 l", "0,4 l", "6.00"),
        ("Weißwein 0,2 l", "0,2 l", "5.50"),
        ("Rotwein 0,2 l", "0,2 l", "5.50"),
    ]),
    ("Shots & Cocktails", "drinks", [
        ("Standard Shot", "Ein Shot.", "3.50"),
        ("Special Shot", "Ein Special Shot.", "5.00"),
        ("B52", "Cocktail-Shot.", "5.00"),
        ("Aperol Spritz", "Cocktail.", "8.50"),
        ("Gin Tonic", "Longdrink.", "9.00"),
        ("Hugo", "Cocktail.", "6.00"),
        ("Vodka Limonade", "Longdrink.", "8.00"),
        ("Wodka Red Bull", "Longdrink.", "10.00"),
        ("Rum Cola", "Longdrink.", "10.00"),
        ("Jack Cola", "Longdrink.", "10.00"),
    ]),
    ("Spirituosen (4 cl)", "drinks", [
        ("Whiskey 4 cl (Standard)", "4 cl, Standard.", "8.00"),
        ("Whiskey 4 cl (Premium)", "4 cl, Premium.", "14.00"),
        ("Wodka 4 cl (Standard)", "4 cl, Standard.", "8.00"),
        ("Wodka 4 cl (Premium)", "4 cl, Premium.", "14.00"),
        ("Rum/Gin 4 cl (Standard)", "4 cl, Standard.", "8.00"),
        ("Rum/Gin 4 cl (Premium)", "4 cl, Premium.", "14.00"),
    ]),
    ("Kaffee", "drinks", [
        ("Cappuccino", "Kaffee.", "3.50"),
        ("Griechischer Kaffee", "Kaffee.", "3.50"),
        ("Latte Macchiato", "Kaffee.", "4.00"),
        ("Tasse Kaffee", "Kaffee.", "3.00"),
        ("Frappé", "Kaffee.", "3.50"),
        ("Espresso", "Kaffee.", "2.50"),
        ("Freddo Espresso", "Kaffee.", "3.50"),
        ("Freddo Cappuccino", "Kaffee.", "4.00"),
    ]),
]
MENU_ITEMS = [
    {
        "name": name,
        "desc": description,
        "price": price,
        "img": "",
        "category": category,
        "demand": 50,
    }
    for title, category, items in MENU_CATEGORIES
    for name, description, price in items
]
LEGACY_MENU_ITEM_NAMES = (
    "Gyros Plate", "Souvlaki Spieße", "Moussaka Classic", "Bifteki Feta",
    "Griechischer Bauernsalat", "Tzatziki & Warme Pita", "Suflaki Special",
    "Keftedakia", "Bifteki Special", "Calamares", "Exklusiver Grillteller",
    "Gyros Special", "Gemista", "Santorini Platte", "Greek Dessert",
)
MENU_PHOTO_ASSIGNMENTS = {
    "Garides Sakaras": (
        "/static/media/dishes/available/whatsapp-image-20-04-23-at-19-26-48-9387b247.jpeg",
        "Gyros Plate",
    ),
    "Gyros": (
        "/static/media/dishes/available/whatsapp-image-2026-04-23-at-19-6-48-d9e9c937.jpeg",
        "Exklusiver Grillteller",
    ),
    "Tsipoura": (
        "/static/media/dishes/available/whatsapp-image-2026-0-23-at-19-26-48-75e7ba1f.jpeg",
        "Moussaka Classic",
    ),
    "Souvlaki": (
        "/static/media/dishes/available/whatsapp-image-2026-04-at-19-26-48-697d8267.jpeg",
        "Bifteki Feta",
    ),
    "Melintzanes kai Kolokithakia": (
        "/static/media/dishes/available/whatsapp-image-2026-04-2-at-19-26-48-349b1873.jpeg",
        "Griechischer Bauernsalat",
    ),
}
MENU_IMAGES = [
    "/static/images/sorted/showcase/menu-drinks-part1-01.jpg",
    "/static/images/sorted/showcase/menu-drinks-part2-01.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-45.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-47.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-49.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-51.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-53.jpg",
    "/static/images/menu/photo_2026-04-26_17-39-56.jpg",
    "/static/images/menu/photo_2026-04-27_14-07-52 (2).jpg",
]
GALLERY_PHOTOS = (
    {
        "filename": "images/about/taverna-interior.jpg",
        "title": "Heller Gastraum mit gedeckten Tischen",
        "folder": "Innenraum",
    },
    {
        "filename": "images/about/taverna-terrace.jpg",
        "title": "Sitzplätze auf der Terrasse",
        "folder": "Terrasse",
    },
    {
        "filename": "images/about/taverna-exterior.jpg",
        "title": "Taverna Yamas und Außenbereich am Tag",
        "folder": "Außenansicht",
    },
    {
        "filename": "images/sorted/showcase/hall-dining-area-01.jpg",
        "title": "Blick durch den Gastraum zum Tresen",
        "folder": "Innenraum",
    },
    {
        "filename": "images/sorted/showcase/hall-interior-wide-01.jpg",
        "title": "Gastraum mit Sitzplätzen und Tresen",
        "folder": "Innenraum",
    },
    {
        "filename": "images/sorted/details/hall-dining-alt-01.jpg",
        "title": "Heller Gastraum mit mehreren Sitzbereichen",
        "folder": "Innenraum",
    },
    {
        "filename": "images/sorted/details/hall-arch-table-01.jpg",
        "title": "Tische und Durchgang zum Thekenbereich",
        "folder": "Innenraum",
    },
    {
        "filename": "images/sorted/showcase/taverna-terrace-wide-01.jpg",
        "title": "Terrasse mit langen Holztischen",
        "folder": "Terrasse",
    },
    {
        "filename": "images/sorted/details/taverna-terrace-reserve-01.jpg",
        "title": "Sitzplätze auf der überdachten Terrasse",
        "folder": "Terrasse",
    },
)

GALLERY_EXCLUDED_PHOTO_PATHS = {
    "images/opening-hours/taverna-delivery/photo_2026-04-26_17-41-32.jpg",
}


@lru_cache(maxsize=1024)
def _cached_photo_digest(path: str, modified_ns: int, size: int, changed_ns: int) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as image_file:
        for chunk in iter(lambda: image_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


LINKS = {
    "maps": "https://www.google.com/maps/place//data=!4m2!3m1!19sChIJoaYxZBTfnUcRTbUsyCEoArQ",
    "lieferando": "https://www.lieferando.de/en/menu/taverna-yamas-munchen",
    "wolt": "https://wolt.com/de/deu/munich/restaurant/taverna-yamas-dstr",
    "uber": "https://www.ubereats.com/de/store/taverna-yamas",
    "uber_code": "eats-34arbu6yk1", "phone": "tel:+49894483787",
}

TRANSLATIONS = {
    "de": {"title":"Taverna Yamas | Griechisches Restaurant in München", "subtitle":"Traditionelle griechische Küche im Herzen von München", "about_title":"Taverna Yamas München", "about_text":"Willkommen in der Taverna Yamas! Genießen Sie authentische griechische Spezialitäten, frisch zubereitete Grillgerichte und erlesene Weine in gemütlicher Atmosphäre im Herzen von München.", "address_label":"Dollmannstraße 27, 81541 München", "menu_btn":"Speisekarte öffnen", "menu_photos_btn":"Speisekarte Fotos", "menu_title":"Unsere Speisekarte", "order_btn":"Essen bestellen", "to_order":"Bestellen", "back_to_menu":"Zurück", "tables_btn":"🪑 Innen: 5/10 | Terrasse: 5/10 frei", "tables_edit":"Plätze bearbeiten", "tables_modal_title":"Tischreservierung & Verwaltung", "tables_info":"Innenbereich: 10 Tische (5 frei). Außen / Terrasse: 10 Tische (5 frei).", "date_label":"Datum", "time_label":"Uhrzeit", "persons_label":"Personenanzahl", "reserve_submit":"Verbindlich reservieren", "reserve_success":"Vielen Dank! Ihre Reservierung war erfolgreich.", "order_modal_title":"Wählen Sie Ihre Bestellmethode", "pickup_title":"Selbstabholung (-10%)", "pickup_sub":"Abholung in ca. 20–25 Min. Telefon: 089 4483787", "partners_title":"Oder über Lieferpartner:", "clipboard_copied":"Bestellung in die Zwischenablage kopiert!", "delivery_info":"Lieferinformationen", "min_order":"Mindestbestellwert:", "del_cost":"Lieferkosten:", "del_time":"Ca. Lieferzeit:", "min_unit":"Min.", "pcs_unit":"Stk.", "cart_title":"Warenkorb", "cart_empty":"Ihr Warenkorb ist leer", "total_sum":"Gesamtsumme:", "checkout_btn":"Bestellung absenden", "sidebar_header":"Information & Impressum", "toggle_tools":"🛠️ Editor-Werkzeuge umschalten", "block_btn":"+ Block", "hours_title":"Öffnungszeiten", "hours_mon":"Mo: Geschlossen", "hours_tue":"Di - Do: 11:00–14:00, 17:00–23:00", "hours_fri":"Fr - So: 11:00–23:00 (durchgehend)", "contact_venue":"Kontakt zum Restaurant", "contact_dev":"Kontakt zum Entwickler", "legal_title":"Impressum & Rechtliches (DSGVO)",     "legal_name":"Taverna Yamas", "legal_address":"Dollmannstraße 27, 81541 München", "legal_tax":"Steuernummer: [eintragen]", "privacy_policy":"Datenschutzerklärung", "dev_by":"Developed by ili key", "reserve_btn": "Reservierung", "clear_cart_btn": "Warenkorb leeren", "sort_label": "Sortieren & Filtern", "cat_food": "Essen", "cat_drinks": "Getränke", "cat_sauces": "Soßen & Dip", "mode_food":"Essen", "mode_drinks":"Getränke", "mode_pizza":"Pizza", "mode_pasta":"Pasta", "mode_sauces":"Soßen"},
    "en": {"title":"Taverna Yamas | Greek Restaurant in Munich", "subtitle":"Traditional Greek cuisine in the heart of Munich", "about_title":"Taverna Yamas Munich", "about_text":"Welcome to Taverna Yamas! Enjoy authentic Greek specialties, freshly grilled dishes, and fine wines in a cozy atmosphere in the heart of Munich.", "address_label":"Dollmannstraße 27, 81541 München", "menu_btn":"Open Menu", "menu_photos_btn":"Menu Photos", "menu_title":"Our Menu", "order_btn":"Order Food", "to_order":"Order", "back_to_menu":"Back", "tables_btn":"🪑 Indoor: 5/10 | Terrace: 5/10 free", "tables_edit":"Edit seats", "tables_modal_title":"Table Reservation & Management", "tables_info":"Indoor: 10 tables (5 free). Terrace: 10 tables (5 free).", "date_label":"Date", "time_label":"Time", "persons_label":"Number of guests", "reserve_submit":"Book Table", "reserve_success":"Thank you! Your reservation was successful.", "order_modal_title":"Select Ordering Method", "pickup_title":"Self-Pickup (-10%)", "pickup_sub":"Ready in ~20–25 min. Phone: 089 4483787", "partners_title":"Or via delivery partners:", "clipboard_copied":"Order copied to the clipboard!", "delivery_info":"Delivery Information", "min_order":"Min. order:", "del_cost":"Delivery fee:", "del_time":"Est. delivery time:", "min_unit":"min", "pcs_unit":"pcs", "cart_title":"Cart", "cart_empty":"Your cart is empty", "total_sum":"Total:", "checkout_btn":"Send Order", "sidebar_header":"Information & Impressum", "toggle_tools":"🛠️ Toggle Editor Tools", "block_btn":"+ Block", "hours_title":"Opening Hours", "hours_mon":"Mon: Closed", "hours_tue":"Tue - Thu: 11:00–14:00, 17:00–23:00", "hours_fri":"Fri - Sun: 11:00–23:00 (non-stop)", "contact_venue":"Contact Venue", "contact_dev":"Contact Developer", "legal_title":"Impressum & Legal Info", "legal_name":"Taverna Yamas", "legal_address":"Dollmannstraße 27, 81541 München", "legal_tax":"Steuernummer: [eintragen]", "privacy_policy":"Privacy Policy (DSGVO)", "dev_by":"Developed by ili key", "mode_food":"Food", "mode_drinks":"Drinks", "mode_pizza":"Pizza", "mode_pasta":"Pasta", "mode_sauces":"Sauces"},
    "ru": {"title":"Taverna Yamas | Греческий ресторан в Мюнхене", "subtitle":"Традиционная греческая кухня в сердце Мюнхена", "about_title":"Taverna Yamas München", "about_text":"Добро пожаловать в Таверну Ямас! Насладитесь аутентичными греческими блюдами и уютной атмосферой в самом центре Мюнхена.", "address_label":"Dollmannstraße 27, 81541 München", "menu_btn":"Открыть меню", "menu_photos_btn":"Фото меню", "menu_title":"Наше меню", "order_btn":"Заказать еду", "to_order":"Заказать", "back_to_menu":"Назад", "tables_btn":"🪑 В зале: 5/10 | Терраса: 5/10 свободно", "tables_edit":"Изменить места", "tables_modal_title":"Бронирование столика и управление", "tables_info":"В зале: 10 столов (свободно 5). На террасе: 10 столов (свободно 5).", "date_label":"Дата", "time_label":"Время", "persons_label":"Количество гостей", "reserve_submit":"Забронировать столик", "reserve_success":"Спасибо! Бронирование успешно.", "order_modal_title":"Выберите способ заказа", "pickup_title":"Самовывоз (-10%)", "pickup_sub":"Готовность через ~20–25 мин. Телефон: 089 4483787", "partners_title":"Или через партнеров доставки:", "clipboard_copied":"Заказ скопирован в буфер обмена!", "delivery_info":"Информация о доставке", "min_order":"Мин. сумма:", "del_cost":"Стоимость доставки:", "del_time":"Время доставки:", "min_unit":"мин", "pcs_unit":"шт.", "cart_title":"Корзина заказа", "cart_empty":"Корзина пуста", "total_sum":"Итого к оплате:", "checkout_btn":"Оформить заказ", "sidebar_header":"Информация и Impressum", "toggle_tools":"🛠️ Включить/Выключить инструменты", "block_btn":"+ Блок", "hours_title":"График работы", "hours_mon":"Пн: Закрыто", "hours_tue":"Вт - Чт: 11:00–14:00, 17:00–23:00", "hours_fri":"Пт - Вс: 11:00–23:00 (без перерыва)", "contact_venue":"Связь с заведением", "contact_dev":"Связь с разработчиком", "legal_title":"Impressum & Юр. информация (DSGVO)", "legal_name":"Taverna Yamas", "legal_address":"Dollmannstraße 27, 81541 München", "legal_tax":"Steuernummer: [eintragen]", "privacy_policy":"Политика конфиденциальности (DSGVO)", "dev_by":"Developed by ili key", "mode_food":"Еда", "mode_drinks":"Напитки", "mode_pizza":"Пицца", "mode_pasta":"Паста", "mode_sauces":"Соусы"},
        "mode_food": "Essen",
        "mode_drinks": "Getränke",
        "mode_pizza": "Pizza",
        "mode_pasta": "Pasta",
        "mode_sauces": "Soßen & Dips",
        "cart_choose_method": "Selbstabholung (-10%) oder über Lieferplattformen bestellen?"
    }

@login_manager.user_loader
def load_user(user_id: str):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None

@app.context_processor
def inject_globals():
    lang = session.get("lang", "de")
    if lang not in TRANSLATIONS:
        lang = "de"
    translations = dict(TRANSLATIONS[lang])
    reservation_labels = {
        "de": {
            "tables_btn": "Tisch reservieren",
            "tables_modal_title": "Tischreservierung & Sitzplan",
            "tables_info": "Online buchbar: Taverna-Hauptsaal und Terrasse.",
        },
        "en": {
            "tables_btn": "Reserve a table",
            "tables_modal_title": "Table Reservation & Seating Plan",
            "tables_info": "Online booking: Taverna hall and terrace.",
        },
        "ru": {
            "tables_btn": "Забронировать столик",
            "tables_modal_title": "Бронирование столика и схема зала",
            "tables_info": "Онлайн-бронирование: зал Taverna и терраса.",
        },
    }
    translations.update(reservation_labels.get(lang, reservation_labels["de"]))
    translations.update(_format_schedule_for_language(lang))
    legal_company_name = (app.config["LEGAL_COMPANY_NAME"] or "").strip()
    if legal_company_name.strip("[] ").casefold() == "firma / betreiber eintragen":
        legal_company_name = ""
    translations["legal_name"] = legal_company_name or "Taverna Yamas"
    translations["legal_address"] = (
        app.config["LEGAL_ADDRESS"] or "[Vollständige Geschäftsanschrift eintragen]"
    )
    translations["pickup_sub"] = translations["pickup_sub"].replace(
        "089 4483787", app.config["VENUE_PHONE"]
    )
    available_items = MenuItem.query.filter_by(is_available=True).order_by(MenuItem.id).all()
    items_by_name = {}
    for db_item in available_items:
        items_by_name.setdefault(db_item.name, []).append(db_item)

    static_root = Path(app.static_folder or "static").resolve()

    def has_product_photo(db_item):
        image_url = (db_item.image_url or "").strip()
        if not image_url.startswith("/static/") or Path(image_url).name.lower() == "logo_yamas.png":
            return False
        image_path = (static_root / image_url.removeprefix("/static/")).resolve()
        return image_path.is_relative_to(static_root) and image_path.is_file()

    def present_menu_item(db_item, category):
        return {
            "id": db_item.id,
            "name": db_item.name,
            "desc": db_item.description,
            "price": f"{db_item.price:.2f} €",
            "img": db_item.image_url if has_product_photo(db_item) else "/static/images/logo_yamas.png",
            "category": category,
            "demand": 50,
        }

    menu_photo_groups = []
    catalog_item_ids_with_menu = set()
    for title, category, catalog_items in MENU_CATEGORIES:
        category_items = []
        for name, _, _ in catalog_items:
            for db_item in items_by_name.get(name, ()):
                catalog_item_ids_with_menu.add(db_item.id)
                presented = present_menu_item(db_item, category)
                category_items.append(presented)
        if category_items:
            is_adult = category in {"drinks"} and title in {
                "Bier",
                "Wein",
                "Shots & Cocktails",
                "Spirituosen (4 cl)",
            }
            for chunk_index in range(0, len(category_items), 5):
                chunk = category_items[chunk_index:chunk_index + 5]
                menu_photo_groups.append({
                    "title": title if len(category_items) <= 5 else f"{title} · {chunk_index // 5 + 1}",
                    "title_key": title,
                    "category": category,
                    "adult": is_adult,
                    "items": chunk,
                })

    moved_legacy_photo_ids = set()
    for item_name, (image_url, legacy_name) in MENU_PHOTO_ASSIGNMENTS.items():
        if any(item.image_url == image_url for item in items_by_name.get(item_name, ())):
            moved_legacy_photo_ids.update(
                item.id for item in items_by_name.get(legacy_name, ())
                if not (item.image_url or "").strip()
            )

    extra_photo_items = []
    for db_item in available_items:
        if (
            db_item.id not in catalog_item_ids_with_menu
            and db_item.id not in moved_legacy_photo_ids
        ):
            presented = present_menu_item(db_item, "food")
            extra_photo_items.append(presented)
    for chunk_index in range(0, len(extra_photo_items), 5):
        chunk = extra_photo_items[chunk_index:chunk_index + 5]
        menu_photo_groups.append({
            "title": "Weitere Gerichte",
            "title_key": "Weitere Gerichte",
            "category": "food",
            "adult": False,
            "items": chunk,
        })

    menu_photo_pages = [
        menu_photo_groups[index:index + 6]
        for index in range(0, len(menu_photo_groups), 6)
    ] or [[]]
    menu_photo_category_titles = []
    for group in menu_photo_groups:
        title_key = group["title_key"]
        if title_key not in menu_photo_category_titles:
            menu_photo_category_titles.append(title_key)
    menu_photo_items = [
        item
        for group in menu_photo_groups
        for item in group["items"]
    ]
    menu_groups = []
    menu = []
    catalog_item_ids = set()
    for title, category, catalog_items in MENU_CATEGORIES:
        group_items = []
        for name, _, _ in catalog_items:
            for db_item in items_by_name.get(name, ()):
                catalog_item_ids.add(db_item.id)
                if not has_product_photo(db_item):
                    presented = present_menu_item(db_item, category)
                    group_items.append(presented)
                    menu.append(presented)
        if group_items:
            menu_groups.append({"title": title, "items": group_items})

    extra_items = [
        present_menu_item(db_item, "food")
        for db_item in available_items
        if db_item.id not in catalog_item_ids and not has_product_photo(db_item)
    ]
    if extra_items:
        menu_groups.append({"title": "Weitere Artikel", "items": extra_items})
        menu.extend(extra_items)

    links = dict(LINKS)
    links["phone"] = "tel:" + app.config["VENUE_PHONE"].replace(" ", "")
    maps_query = quote_plus(app.config["VENUE_ADDRESS"])
    links["maps"] = app.config["GOOGLE_MAPS_URL"] or (
        f"https://www.google.com/maps/dir/?api=1&destination={maps_query}"
    )
    links["maps_embed"] = app.config["GOOGLE_MAPS_EMBED_URL"] or (
        f"https://www.google.com/maps?q={maps_query}&output=embed"
    )
    return {
        "t": translations,
        "current_lang": lang,
        "menu": menu,
        "menu_groups": menu_groups,
        "menu_photo_items": menu_photo_items,
        "menu_photo_groups": menu_photo_groups,
        "menu_photo_pages": menu_photo_pages,
        "menu_photo_category_titles": menu_photo_category_titles,
        "kitchen_open_now": _is_kitchen_accepting_orders(),
        "reservation_hours": {
            str(day): [
                {"open": opening.strftime("%H:%M"), "close": closing.strftime("%H:%M")}
                for opening, closing in intervals
            ]
            for day, intervals in _VENUE_HOURS.items()
        },
        "reservation_duration_minutes": _RESERVATION_DURATION_MINUTES,
        "terrace_winter_warning": app.config["TERRACE_WINTER_WARNING"],
        "venue_timezone": _VENUE_TIMEZONE.key,
        "menu_images": MENU_IMAGES,
        "links": links,
        "csrf_token": generate_csrf,
        "venue_name": app.config["VENUE_NAME"],
        "venue_address": app.config["VENUE_ADDRESS"],
        "venue_phone": app.config["VENUE_PHONE"],
        "venue_email": app.config["VENUE_EMAIL"],
        "legal_owner": app.config["LEGAL_OWNER"],
        "legal_address": app.config["LEGAL_ADDRESS"],
        "legal_fax": app.config["LEGAL_FAX"],
        "legal_register": app.config["LEGAL_REGISTER"],
        "legal_tax_number": app.config["LEGAL_TAX_NUMBER"],
        "legal_vat_id": app.config["LEGAL_VAT_ID"],
        "vat_rate_display": app.config["VAT_RATE_DISPLAY"],
        "cash_register_number": app.config["CASH_REGISTER_NUMBER"],
        "tse_serial_number": app.config["TSE_SERIAL_NUMBER"],
    }

@app.template_filter("money")
def money(value):
    return f"€{Decimal(value):.2f}"

@app.route("/")
def index():
    return render_template('index.html')

@app.route("/quest-menu")
def quest_menu():
    items = []
    for db_item in MenuItem.query.filter_by(is_available=True).order_by(MenuItem.id).all():
        image_url = (db_item.image_url or "").strip()
        if image_url.startswith("/static/"):
            static_root = Path(app.static_folder or "static").resolve()
            image_path = (static_root / image_url.removeprefix("/static/")).resolve()
            if not image_path.is_relative_to(static_root) or not image_path.is_file():
                image_url = ""
        else:
            image_url = ""
        items.append({
            "id": db_item.id,
            "name": db_item.name,
            "desc": db_item.description,
            "price": f"{db_item.price:.2f} €",
            "img": image_url or "/static/images/logo_yamas.png",
            "tease": "A small mystery waits behind this dish.",
        })
    pages = [[item] for item in items] or [[]]
    return render_template(
        "quest_menu.html",
        pages=pages,
        grid_size=1,
        current_lang=session.get("lang", "de"),
    )

@app.route('/about')
def about():
    return render_template('about.html')

@app.route("/set_language/<lang>")
def set_language(lang):
    if lang not in ("de", "en", "ru"):
        lang = "de"
    if lang in TRANSLATIONS:
        session["lang"] = lang
    return redirect(request.referrer or url_for("index"))

AUTH_TEMPLATE = """<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>{{ title }}</title><body><main style='max-width:440px;margin:4rem auto;font:16px sans-serif'><h1>{{ title }}</h1>{% with messages=get_flashed_messages() %}{% for message in messages %}<p role='alert'>{{ message }}</p>{% endfor %}{% endwith %}<form method='post'><input type='hidden' name='csrf_token' value='{{ csrf_token() }}'>{{ fields|safe }}<button type='submit'>{{ submit }}</button></form><p><a href='{{ url_for("index") }}'>Taverna Yamas</a></p></main></body></html>"""

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 2 or len(username) > 80 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid username and email address.")
        elif len(password) < 10:
            flash("Password must be at least 10 characters long.")
        elif User.query.filter(db.or_(User.username == username, User.email == email)).first():
            flash("That username or email is already registered.")
        else:
            user = User(username=username, email=email, is_admin=False)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for('index'))
    fields = "<label>Username <input name='username' required minlength='2' maxlength='80'></label><br><label>Email <input type='email' name='email' required maxlength='254'></label><br><label>Password <input type='password' name='password' required minlength='10' autocomplete='new-password'></label>"
    return render_template_string(AUTH_TEMPLATE, title="Create account", fields=fields, submit="Register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        user = User.query.filter(db.or_(User.email == identifier.lower(), User.username == identifier)).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=bool(request.form.get("remember")))
            next_url = request.args.get("next", "")
            parsed_next = urlsplit(next_url)
            if (
                next_url.startswith("/")
                and not next_url.startswith("//")
                and "\\" not in next_url
                and not parsed_next.netloc
                and not parsed_next.scheme
            ):
                return redirect(next_url)
            return redirect(url_for('account'))
        flash("Invalid username/email or password.")
    fields = "<label>Username or email <input name='identifier' required autocomplete='username'></label><br><label>Password <input type='password' name='password' required autocomplete='current-password'></label><br><label><input type='checkbox' name='remember'> Remember me</label>"
    return render_template_string(AUTH_TEMPLATE, title="Sign in", fields=fields, submit="Login")

@app.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))

@app.route("/account")
@login_required
def account():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    reservations = Reservation.query.filter_by(user_id=current_user.id).order_by(Reservation.reservation_date.desc()).all()
    return render_template_string("""<!doctype html><meta charset='utf-8'><title>My account</title><h1>My account</h1><p>{{ user.username }} · {{ user.email }}</p><form method='post' action='{{ url_for("logout") }}'><input type='hidden' name='csrf_token' value='{{ csrf_token() }}'><button>Log out</button></form><h2>Orders</h2>{% for o in orders %}<p>Order #{{ o.id }} — {{ o.status }} / {{ o.payment_status }} — {{ o.total|money }}{% for item in o.items %}<br>{{ item.quantity }} × {{ item.name }}{% endfor %}</p>{% else %}<p>No orders yet.</p>{% endfor %}<h2>Reservations</h2>{% for r in reservations %}<p>{{ r.reservation_date }} {{ r.reservation_time }} · {{ r.guests }} guests · {{ r.zone }} — {{ r.status }}</p>{% else %}<p>No reservations yet.</p>{% endfor %}<p><a href='{{ url_for("index") }}'>Back to restaurant</a></p>""", user=current_user, orders=orders, reservations=reservations)

from datetime import datetime as _dt, timedelta as _td


def _send_telegram_booking_alert(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    allowed_raw = (
        os.environ.get("TELEGRAM_BOOKING_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()
    )
    if not token or not allowed_raw:
        return False
    chat_id = allowed_raw.split(",")[0].strip()
    if not chat_id:
        return False
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=10,
        )
        response.raise_for_status()
        return response.json().get("ok") is True
    except Exception as exc:
        app.logger.warning("Telegram booking alert failed: %s", exc)
        return False


def _is_staff_request() -> bool:
    expected = os.environ.get("STAFF_API_TOKEN", "").strip()
    if not expected:
        return False
    provided = request.headers.get("X-Staff-Token", "").strip()
    authorization = request.headers.get("Authorization", "")
    if not provided and authorization.startswith("Bearer "):
        provided = authorization[7:].strip()
    return bool(provided and hmac.compare_digest(provided, expected))



def _ensure_guest_nullable_user_id() -> None:
    if db.engine.dialect.name != "sqlite":
        return

    from sqlalchemy import inspect, text

    try:
        insp = inspect(db.engine)
        tables = set(insp.get_table_names())
        if "reservation" in tables:
            with db.engine.begin() as conn:
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.execute(text("DROP TABLE IF EXISTS reservation__new"))
                existing_cols = [
                    str(row[1]) for row in conn.execute(text("PRAGMA table_info(reservation)")).fetchall()
                ]
                user_id_not_null = any(
                    str(row[1]) == "user_id" and int(row[3] or 0) == 1
                    for row in conn.execute(text("PRAGMA table_info(reservation)")).fetchall()
                )
                if user_id_not_null:
                    conn.execute(
                        text(
                            """CREATE TABLE reservation__new (
                                id INTEGER PRIMARY KEY,
                                user_id INTEGER REFERENCES "user"(id) ON DELETE CASCADE,
                                reservation_date DATE NOT NULL,
                                reservation_time TIME NOT NULL,
                                guests INTEGER NOT NULL,
                                zone VARCHAR(16) NOT NULL,
                                table_number INTEGER,
                                status VARCHAR(24) NOT NULL DEFAULT 'confirmed',
                                created_at DATETIME NOT NULL
                            )"""
                        )
                    )
                    target_cols = [
                        "id",
                        "user_id",
                        "reservation_date",
                        "reservation_time",
                        "guests",
                        "zone",
                        "table_number",
                        "status",
                        "created_at",
                    ]
                    select_exprs = [
                        col if col in existing_cols else "NULL"
                        for col in target_cols
                    ]
                    conn.execute(
                        text(
                            f"""INSERT INTO reservation__new ({", ".join(target_cols)})
                            SELECT {", ".join(select_exprs)} FROM reservation"""
                        )
                    )
                    conn.execute(text("DROP TABLE reservation"))
                    conn.execute(text("ALTER TABLE reservation__new RENAME TO reservation"))
                elif "table_number" not in existing_cols:
                    conn.execute(text("ALTER TABLE reservation ADD COLUMN table_number INTEGER"))
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    except Exception as exc:
        app.logger.warning("Could not ensure nullable user_id on reservation: %s", exc)

    try:
        insp = inspect(db.engine)
        tables = set(insp.get_table_names())
        if "order" in tables:
            with db.engine.begin() as conn:
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.execute(text("DROP TABLE IF EXISTS order__new"))
                pragma_order = conn.execute(text('PRAGMA table_info("order")')).fetchall()
                order_cols = {str(row[1]) for row in pragma_order}
                order_user_not_null = any(
                    str(row[1]) == "user_id" and int(row[3] or 0) == 1
                    for row in pragma_order
                )
                if order_user_not_null:
                    conn.execute(
                        text(
                            """CREATE TABLE order__new (
                                id INTEGER PRIMARY KEY,
                                user_id INTEGER REFERENCES "user"(id) ON DELETE CASCADE,
                                status VARCHAR(24) NOT NULL DEFAULT 'pending_payment',
                                payment_status VARCHAR(24) NOT NULL DEFAULT 'unpaid',
                                payment_provider VARCHAR(30) NOT NULL DEFAULT 'stripe',
                                payment_session_id VARCHAR(255),
                                subtotal NUMERIC(10, 2) NOT NULL DEFAULT 0,
                                discount NUMERIC(10, 2) NOT NULL DEFAULT 0,
                                total NUMERIC(10, 2) NOT NULL DEFAULT 0,
                                currency VARCHAR(3) NOT NULL DEFAULT 'EUR',
                                pickup BOOLEAN NOT NULL DEFAULT 1,
                                telegram_status VARCHAR(24) NOT NULL DEFAULT 'not_sent',
                                telegram_error VARCHAR(500),
                                created_at DATETIME NOT NULL,
                                paid_at DATETIME
                            )"""
                        )
                    )
                    col_defaults = {
                        "id": "id" if "id" in order_cols else "NULL",
                        "user_id": "user_id" if "user_id" in order_cols else "NULL",
                        "status": "status" if "status" in order_cols else "'pending_payment'",
                        "payment_status": "payment_status" if "payment_status" in order_cols else "'unpaid'",
                        "payment_provider": "payment_provider" if "payment_provider" in order_cols else "'stripe'",
                        "payment_session_id": "payment_session_id" if "payment_session_id" in order_cols else "NULL",
                        "subtotal": "subtotal" if "subtotal" in order_cols else "0",
                        "discount": "discount" if "discount" in order_cols else "0",
                        "total": "total" if "total" in order_cols else "0",
                        "currency": "currency" if "currency" in order_cols else "'EUR'",
                        "pickup": "pickup" if "pickup" in order_cols else "1",
                        "telegram_status": "telegram_status" if "telegram_status" in order_cols else "'not_sent'",
                        "telegram_error": "telegram_error" if "telegram_error" in order_cols else "NULL",
                        "created_at": "created_at" if "created_at" in order_cols else "CURRENT_TIMESTAMP",
                        "paid_at": "paid_at" if "paid_at" in order_cols else "NULL",
                    }
                    t_cols = list(col_defaults.keys())
                    s_cols = [col_defaults[c] for c in t_cols]
                    conn.execute(
                        text(
                            f'''INSERT INTO order__new ({", ".join(t_cols)})
                            SELECT {", ".join(s_cols)} FROM "order"'''
                        )
                    )
                    conn.execute(text('DROP TABLE "order"'))
                    conn.execute(text('ALTER TABLE order__new RENAME TO "order"'))
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    except Exception as exc:
        app.logger.warning("Could not ensure nullable user_id on order: %s", exc)


def _ensure_reservation_table_number_column() -> None:
    _ensure_guest_nullable_user_id()
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        if "reservation" in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns("reservation")}
            if "table_number" not in cols:
                with db.engine.begin() as conn:
                    conn.execute(text("ALTER TABLE reservation ADD COLUMN table_number INTEGER"))
            if "stay_until" not in cols:
                with db.engine.begin() as conn:
                    conn.execute(text("ALTER TABLE reservation ADD COLUMN stay_until VARCHAR(16)"))
    except Exception as exc:
        app.logger.warning("Could not ensure table_number column: %s", exc)


def _ensure_idempotency_columns() -> None:
    try:
        from sqlalchemy import inspect, text

        with db.engine.begin() as conn:
            tables = set(inspect(conn).get_table_names())
            columns_to_add = {
                "order": {
                    "idempotency_key": "VARCHAR(128)",
                    "idempotency_hash": "VARCHAR(64)",
                    "checkout_url": "VARCHAR(500)",
                },
                "reservation": {
                    "request_key": "VARCHAR(128)",
                    "request_hash": "VARCHAR(64)",
                },
            }
            for table, columns in columns_to_add.items():
                if table not in tables:
                    continue
                existing = {column["name"] for column in inspect(conn).get_columns(table)}
                for column, column_type in columns.items():
                    if column not in existing:
                        conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN {column} {column_type}'))
            if "order" in tables:
                conn.execute(text(
                    'CREATE UNIQUE INDEX IF NOT EXISTS uq_order_idempotency_key '
                    'ON "order" (idempotency_key)'
                ))
            if "reservation" in tables:
                conn.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_reservation_request_key "
                    "ON reservation (request_key)"
                ))
    except Exception as exc:
        app.logger.error("Could not ensure request idempotency columns: %s", exc)
        raise


def _table_busy_window(r) -> tuple:
    from datetime import timedelta
    start_dt = _dt.combine(r.reservation_date, r.reservation_time) - timedelta(minutes=60)
    end_dt = _dt.combine(r.reservation_date, r.reservation_time) + timedelta(minutes=60)
    return start_dt, end_dt


def _is_table_busy(
    reservation_date: date,
    reservation_time: datetime_time,
    zone: str,
    table_number: int,
    buffer_before_minutes: int = 60,
    buffer_after_minutes: int = 60,
) -> bool:
    from datetime import timedelta
    target_dt = _dt.combine(reservation_date, reservation_time)
    target_start = target_dt - timedelta(minutes=buffer_before_minutes)
    target_end = target_dt + timedelta(minutes=buffer_after_minutes)
    existing = Reservation.query.filter_by(
        reservation_date=reservation_date,
        zone=zone,
        table_number=table_number,
        status="confirmed",
    ).all()
    for r in existing:
        existing_dt = _dt.combine(r.reservation_date, r.reservation_time)
        existing_start = existing_dt - timedelta(minutes=buffer_before_minutes)
        if getattr(r, "stay_until", None):
            try:
                existing_end = _dt.combine(r.reservation_date, datetime_time.fromisoformat(r.stay_until))
            except (ValueError, TypeError):
                existing_end = existing_dt + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
        else:
            existing_end = existing_dt + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
        if target_start < existing_end and target_end > existing_start:
            return True
    return False


@app.post("/api/reservations")
def create_reservation():
    _ensure_reservation_table_number_column()
    _ensure_idempotency_columns()
    data = request.get_json(silent=True) or request.form
    if not hasattr(data, "get"):
        return jsonify(error="Invalid reservation request."), 400
    request_key = _request_idempotency_key(data, "request_key")
    if not request_key:
        return jsonify(error="A valid request idempotency key is required."), 400
    existing_order_id = data.get("order_id")
    if existing_order_id is not None and str(existing_order_id).strip().isdigit():
        existing_order = Order.query.get(int(str(existing_order_id).strip()))
        if existing_order and (existing_order.payment_status == "paid" or existing_order.status in {"paid", "completed", "confirmed"}):
            return jsonify(error="Этот заказ уже оформлен и не может быть оформлен повторно.", code="ALREADY_COMPLETED"), 409
        if existing_order and existing_order.payment_session_id:
            return jsonify(error="Оплата по этому заказу уже инициирована.", code="ORDER_IN_PROGRESS"), 409
    try:
        reservation_date = date.fromisoformat(data.get("date", ""))
        reservation_time = datetime_time.fromisoformat(data.get("time", ""))
        guests = _strict_int(data.get("guests", data.get("persons", "")))
    except (TypeError, ValueError):
        return jsonify(error="Укажите корректные дату, время и количество гостей."), 400

    try:
        zone = _bounded_input_text(data.get("zone"), "indoor", 32).lower() or "indoor"
        raw_stay_until = _bounded_input_text(data.get("stay_until") or data.get("until_time"), "", 16)
        guest_name = _bounded_input_text(data.get("guest_name") or data.get("name"), "Gast", 80) or "Gast"
        guest_email = _bounded_input_text(data.get("guest_email") or data.get("email"), "", 120)
    except ValueError:
        return jsonify(error="Invalid reservation contact or zone details."), 400
    raw_table = data.get("table_number")
    requested_table = None
    if raw_table not in (None, "", "auto"):
        try:
            requested_table = _strict_int(raw_table)
        except (TypeError, ValueError):
            return jsonify(error="Некорректный номер столика."), 400
    request_hash = _request_payload_hash({
        "date": reservation_date.isoformat(),
        "time": reservation_time.isoformat(),
        "guests": guests,
        "zone": zone,
        "table_number": requested_table,
        "stay_until": raw_stay_until,
        "guest_name": guest_name,
        "guest_email": guest_email,
    })
    existing_reservation = Reservation.query.filter_by(request_key=request_key).first()
    if existing_reservation:
        if existing_reservation.request_hash != request_hash:
            return jsonify(error="This request key was already used for different reservation details.", code="IDEMPOTENCY_KEY_REUSED"), 409
        return jsonify(
            id=existing_reservation.id,
            status=existing_reservation.status,
            table_number=existing_reservation.table_number,
            zone=existing_reservation.zone,
            message="Бронирование уже подтверждено.",
            idempotent_replay=True,
        ), 200

    local_now = _venue_now()
    if (
        reservation_date < local_now.date()
        or not 1 <= guests <= 25
        or zone not in RESERVATION_BOOKABLE_ZONES
        or reservation_time.minute % 15 != 0
        or reservation_time.second != 0
        or reservation_time.microsecond != 0
        or reservation_time.tzinfo is not None
    ):
        return jsonify(error="Неверная дата, число гостей или зона."), 400
    requested_start = datetime.combine(reservation_date, reservation_time)
    if requested_start < local_now.replace(tzinfo=None):
        return jsonify(error="Выберите время в будущем."), 400

    stay_until_str = ""
    reservation_duration = _RESERVATION_DURATION_MINUTES
    if raw_stay_until:
        try:
            parsed_until = datetime_time.fromisoformat(raw_stay_until)
            start_dt_check = _dt.combine(reservation_date, reservation_time)
            end_dt_check = _dt.combine(reservation_date, parsed_until)
            if end_dt_check <= start_dt_check:
                return jsonify(error="Время окончания пребывания должно быть позже времени начала брони."), 400
            reservation_duration = (end_dt_check - start_dt_check).total_seconds() / 60
            if reservation_duration > _RESERVATION_DURATION_MINUTES:
                return jsonify(error="Die Reservierungsdauer überschreitet das zulässige Zeitfenster.", code="DURATION_EXCEEDED"), 400
            stay_until_str = parsed_until.strftime("%H:%M")
        except ValueError:
            return jsonify(error="Некорректный формат времени окончания пребывания (ожидается ЧЧ:ММ)."), 400

    if not _reservation_fits_open_hours(reservation_date, reservation_time, reservation_duration):
        language = session.get("lang", "de")
        messages = {
            "de": "Für diese Uhrzeit ist keine Reservierung möglich. Die Reservierung muss vollständig innerhalb der Öffnungszeiten liegen.",
            "en": "Reservations are unavailable at this time. The full reservation must fit within opening hours.",
            "ru": "На выбранное время бронирование недоступно. Бронь должна полностью укладываться в часы работы.",
        }
        return jsonify(
            error=messages.get(language, messages["de"]),
            code="OUTSIDE_OPENING_HOURS",
        ), 400

    if requested_table is not None:
        if not reservation_resource_is_bookable(zone, requested_table):
            return jsonify(error="Выбранное место недоступно для онлайн-бронирования.", code="NOT_BOOKABLE"), 400
        resource_capacity = RESERVATION_ZONE_CAPACITY[zone][requested_table]["capacity"]
        if guests > resource_capacity:
            return jsonify(
                error=f"Для выбранного места доступно максимум {resource_capacity} гостей.",
                code="CAPACITY_EXCEEDED",
            ), 400
    candidate_tables = (
        [requested_table]
        if requested_table is not None
        else [
            resource_number
            for resource_number, resource in RESERVATION_ZONE_CAPACITY[zone].items()
            if resource["is_bookable"] and guests <= resource["capacity"]
        ]
    )

    guest_contact = f"{guest_name} ({guest_email})" if guest_email else guest_name
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError, OperationalError

    def reservation_lock_error(de, en, ru):
        return {"de": de, "en": en, "ru": ru}.get(session.get("lang", "de"), de)

    try:
        for candidate in candidate_tables:
            lock_result = db.session.execute(
                update(ReservationTableLock)
                .where(
                    ReservationTableLock.zone == zone,
                    ReservationTableLock.table_number == candidate,
                )
                .values(lock_version=ReservationTableLock.lock_version + 1)
            )
            if lock_result.rowcount != 1:
                db.session.rollback()
                app.logger.error("Reservation lock row is missing for %s table %s", zone, candidate)
                return jsonify(error=reservation_lock_error(
                    "Das Reservierungssystem ist vorübergehend nicht verfügbar.",
                    "The reservation system is temporarily unavailable.",
                    "Система бронирования временно недоступна.",
                )), 503

        if requested_table is not None:
            if _is_table_busy(reservation_date, reservation_time, zone, requested_table):
                db.session.rollback()
                return jsonify(
                    error="Этот столик на выбранную дату и время уже забронирован. Выберите другой столик, другое время или дату.",
                    code="TABLE_BUSY",
                ), 409
            table_number = requested_table
        else:
            table_number = next(
                (
                    candidate for candidate in candidate_tables
                    if not _is_table_busy(reservation_date, reservation_time, zone, candidate)
                ),
                None,
            )
            if table_number is None:
                db.session.rollback()
                return jsonify(
                    error="На выбранную дату и время в этой зоне свободных столиков нет. Выберите другую дату, время или зону.",
                    code="NO_TABLES_AVAILABLE",
                ), 409

        reservation = Reservation(
            user_id=current_user.id if getattr(current_user, "is_authenticated", False) else None,
            reservation_date=reservation_date,
            reservation_time=reservation_time,
            stay_until=stay_until_str or None,
            guests=guests,
            zone=zone,
            table_number=table_number,
            request_key=request_key,
            request_hash=request_hash,
            status="confirmed",
        )
        db.session.add(reservation)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing_reservation = Reservation.query.filter_by(request_key=request_key).first()
        if existing_reservation and existing_reservation.request_hash == request_hash:
            return jsonify(
                id=existing_reservation.id,
                status=existing_reservation.status,
                table_number=existing_reservation.table_number,
                zone=existing_reservation.zone,
                message="Бронирование уже подтверждено.",
                idempotent_replay=True,
            ), 200
        if existing_reservation:
            return jsonify(error="This request key was already used.", code="IDEMPOTENCY_KEY_REUSED"), 409
        app.logger.exception("Database integrity error while creating reservation.")
        return jsonify(error="The reservation could not be saved."), 500
    except OperationalError:
        db.session.rollback()
        app.logger.warning("Database was busy while creating a reservation.")
        return jsonify(error=reservation_lock_error(
            "Das Reservierungssystem ist ausgelastet. Bitte versuchen Sie es erneut.",
            "The reservation system is busy. Please try again.",
            "Система бронирования занята. Попробуйте ещё раз.",
        )), 503

    res_id = reservation.id
    res_table = reservation.table_number
    res_zone = reservation.zone
    res_status = reservation.status
    res_date_str = reservation_date.isoformat()
    res_time_str = reservation_time.strftime("%H:%M")
    res_guests = guests
    res_guest_name = guest_name
    res_guest_email = guest_email
    res_guest_contact = guest_contact

    def _dispatch_reservation_alerts() -> None:
        try:
            booking_summary = (
                f"Taverna Yamas — Tischreservierung #{res_id}\n"
                f"Gast: {res_guest_contact}\n"
                f"Bereich: {res_zone} | Tisch Nr.: {res_table}\n"
                f"Datum: {res_date_str} | Uhrzeit: {res_time_str} | Gäste: {res_guests}"
            )
            _send_demo_email(f"[Taverna Yamas] Reservierung #{res_id}", booking_summary, DEMO_NOTIFY_EMAIL)
            if res_guest_email and "@" in res_guest_email and "." in res_guest_email.split("@")[-1]:
                guest_msg = (
                    f"Guten Tag {res_guest_name},\n\n"
                    f"Ihre Tischreservierung bei Taverna Yamas ist bestätigt:\n"
                    f"• Reservierungsnummer: #{res_id}\n"
                    f"• Bereich: {res_zone} | Tisch Nr.: {res_table}\n"
                    f"• Datum: {res_date_str} um {res_time_str}\n"
                    f"• Personen: {res_guests}\n\n"
                    f"Wir freuen uns auf Ihren Besuch!\nTaverna Yamas"
                )
                _send_demo_email(
                    f"Bestätigung Ihrer Tischreservierung #{res_id} — Taverna Yamas",
                    guest_msg,
                    res_guest_email,
                )

            zone_label = "Зал (Indoor)" if res_zone == "indoor" else "Терраса (Terrace)"
            _send_telegram_booking_alert(
                f"🍽 Новая бронь #{res_id}\n"
                f"Столик: №{res_table} ({zone_label})\n"
                f"Дата: {res_date_str}\n"
                f"Время: {res_time_str}\n"
                f"Гостей: {res_guests}\n"
                f"Клиент: {res_guest_contact}"
            )

            subj = f"[Taverna Yamas] Tischreservierung #{res_id} ({res_date_str} {res_time_str})"
            body = (
                f"Neue Tischreservierung #{res_id}\n"
                f"Gast: {res_guest_contact}\n"
                f"Datum: {res_date_str}\n"
                f"Uhrzeit: {res_time_str}\n"
                f"Personen: {res_guests}\n"
                f"Bereich: {res_zone} (Tisch #{res_table})\n"
                f"Status: {res_status}"
            )
            _send_demo_email(subj, body)
        except Exception as exc:
            app.logger.warning("Background reservation alert error for #%s: %s", res_id, exc)

    threading.Thread(target=_dispatch_reservation_alerts, daemon=True).start()
    return jsonify(
        id=res_id,
        table_number=res_table,
        zone=res_zone,
        status=res_status,
        email_sent=True,
        email_channel="async",
        email_error="",
    ), 201


@app.post("/api/reservations/<int:reservation_id>/cancel")
def cancel_reservation(reservation_id: int):
    is_staff = _is_staff_request()
    if not is_staff and not current_user.is_authenticated:
        return jsonify(error="Sign in or contact the restaurant to cancel this reservation."), 401
    reservation = Reservation.query.get_or_404(reservation_id)
    if not is_staff and reservation.user_id != current_user.id:
        return jsonify(error="You are not authorized to cancel this reservation."), 403
    if reservation.status == "cancelled":
        return jsonify(id=reservation.id, status=reservation.status, message="Бронь уже отменена.")
    if reservation.status != "confirmed":
        return jsonify(error="Only confirmed reservations can be cancelled.", code="INVALID_RESERVATION_STATUS"), 409

    reservation.status = "cancelled"
    db.session.commit()

    zone_label = "Зал (Indoor)" if reservation.zone == "indoor" else "Терраса (Terrace)"
    _send_telegram_booking_alert(
        f"❌ Отмена брони #{reservation.id}\n"
        f"Столик: №{reservation.table_number or '-'} ({zone_label})\n"
        f"Дата: {reservation.reservation_date.isoformat()}\n"
        f"Время: {reservation.reservation_time.strftime('%H:%M')}\n"
        f"Клиент: {current_user.username if getattr(current_user, 'is_authenticated', False) else 'Gast'}"
    )
    return jsonify(id=reservation.id, status=reservation.status, message="Бронирование отменено.")


@app.get("/api/reservations/availability")
def reservation_availability():
    """Return resource availability and occupied windows for one date/time without guest data."""
    from datetime import timedelta
    _ensure_reservation_table_number_column()
    try:
        day = date.fromisoformat(request.args.get("date", _venue_now().date().isoformat()))
    except ValueError:
        return jsonify(error="Invalid date."), 400
    raw_time = (request.args.get("time") or "").strip()
    try:
        ref_time = datetime_time.fromisoformat(raw_time) if raw_time else _venue_now().time().replace(second=0, microsecond=0, tzinfo=None)
    except ValueError:
        return jsonify(error="Invalid time."), 400
    ref_dt = _dt.combine(day, ref_time)

    local_now = _venue_now()
    if (
        day < local_now.date()
        or _dt.combine(day, ref_time) < local_now.replace(tzinfo=None)
        or not _reservation_fits_open_hours(day, ref_time)
    ):
        zones_info = {
            zone: {"free": 0, "busy_tables": [], "estimated_wait_minutes": 0}
            for zone in RESERVATION_ZONE_CAPACITY
        }
        return jsonify(
            date=day.isoformat(),
            time=ref_time.strftime("%H:%M"),
            open_for_reservations=False,
            buffer_minutes=60,
            indoor_free=0,
            terrace_free=0,
            zones=zones_info,
            message="Reservations are unavailable at this time.",
        )

    zones_info = {}
    for zone, resource_config in RESERVATION_ZONE_CAPACITY.items():
        resource_numbers = list(resource_config)
        confirmed = Reservation.query.filter_by(reservation_date=day, zone=zone, status="confirmed").all()
        busy_tables = []
        busy_table_nums = set()
        for t_num in resource_numbers:
            matching = [r for r in confirmed if r.table_number == t_num]
            relevant = []
            for r in matching:
                start = _dt.combine(r.reservation_date, r.reservation_time)
                if getattr(r, "stay_until", None):
                    try:
                        end = _dt.combine(r.reservation_date, datetime_time.fromisoformat(r.stay_until))
                    except (ValueError, TypeError):
                        end = start + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
                else:
                    end = start + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
                if (ref_dt - timedelta(minutes=60)) < end and (ref_dt + timedelta(minutes=60)) > (start - timedelta(minutes=60)):
                    relevant.append(r)
            if relevant:
                busy_table_nums.add(t_num)
                booked_starts = []
                free_ends = []
                for r in relevant:
                    start = _dt.combine(r.reservation_date, r.reservation_time)
                    booked_starts.append(start)
                    if getattr(r, "stay_until", None):
                        try:
                            free = _dt.combine(r.reservation_date, datetime_time.fromisoformat(r.stay_until))
                        except (ValueError, TypeError):
                            free = start + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
                    else:
                        free = start + timedelta(minutes=_RESERVATION_DURATION_MINUTES)
                    free_ends.append(free)
                earliest_start = min(booked_starts)
                latest_free = max(free_ends)
                wait_mins = max(5, int((latest_free - ref_dt).total_seconds() // 60))
                busy_tables.append({
                    "table_number": t_num,
                    "booked_from": earliest_start.strftime("%H:%M"),
                    "free_from": latest_free.strftime("%H:%M"),
                    "wait_minutes": wait_mins,
                    "is_bookable": resource_config[t_num]["is_bookable"],
                    "capacity": resource_config[t_num]["capacity"],
                })
        bookable_numbers = [
            resource_number
            for resource_number in resource_numbers
            if resource_config[resource_number]["is_bookable"]
        ]
        free_count = max(0, len(bookable_numbers) - len(set(busy_table_nums).intersection(bookable_numbers)))
        next_free_mins = min([b["wait_minutes"] for b in busy_tables], default=0) if free_count == 0 else 0
        zones_info[zone] = {
            "free": free_count,
            "busy_tables": busy_tables,
            "estimated_wait_minutes": next_free_mins,
            "resources": [
                {
                    "table_number": resource_number,
                    "is_bookable": resource["is_bookable"],
                    "capacity": resource["capacity"],
                }
                for resource_number, resource in resource_config.items()
            ],
        }

    return jsonify(
        date=day.isoformat(),
        time=ref_time.strftime("%H:%M"),
        open_for_reservations=True,
        buffer_minutes=60,
        indoor_free=zones_info["indoor"]["free"],
        terrace_free=zones_info["terrace"]["free"],
        zones=zones_info,
    )


@app.post("/api/staff/reservations/<int:res_id>/release")
def api_staff_release_reservation(res_id: int):
    """Mark a table reservation as completed/freed early by staff."""
    if not _is_staff_request():
        return jsonify(error="Unauthorized"), 401
    reservation = Reservation.query.get_or_404(res_id)
    if reservation.status != "confirmed":
        return jsonify(error="Only confirmed reservations can be released.", code="INVALID_RESERVATION_STATUS"), 409
    reservation.status = "completed"
    db.session.commit()
    return jsonify(
        ok=True,
        id=reservation.id,
        table_number=reservation.table_number,
        zone=reservation.zone,
        status=reservation.status,
    )

DEMO_NOTIFY_EMAIL = (
    os.environ.get("DEMO_NOTIFY_EMAIL", "").strip()
    or app.config["VENUE_EMAIL"]
)

def _send_demo_email(subject: str, body: str, recipient: str = DEMO_NOTIFY_EMAIL) -> tuple[bool, str, str]:
    if not recipient.strip():
        return False, "unconfigured", "Set DEMO_NOTIFY_EMAIL or VENUE_EMAIL."
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    if resend_key:
        resend_from = os.environ.get("RESEND_FROM", "").strip()
        if not resend_from:
            return False, "unconfigured", "Set RESEND_FROM to a verified sender address."
        try:
            resp = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": resend_from,
                    "to": [recipient],
                    "subject": subject,
                    "text": body,
                },
                timeout=12,
            )
            if 200 <= resp.status_code < 300:
                return True, "resend", ""
            err_msg = f"Resend HTTP {resp.status_code}: {resp.text[:200]}"
            app.logger.warning("Demo Resend send failed: %s", err_msg)
            return False, "resend", err_msg
        except Exception as exc:
            err_msg = str(exc)[:200]
            app.logger.warning("Demo Resend exception: %s", err_msg)
            return False, "resend", err_msg

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    if smtp_host:
        try:
            import smtplib
            from email.message import EmailMessage

            smtp_port = int(os.environ.get("SMTP_PORT", "587"))
            smtp_user = os.environ.get("SMTP_USER", "").strip()
            smtp_pass = os.environ.get("SMTP_PASSWORD", "")
            smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user or app.config["VENUE_EMAIL"]

            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_from
            msg["To"] = recipient
            msg.set_content(body)

            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=12) as server:
                    if smtp_user:
                        server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=12) as server:
                    server.starttls()
                    if smtp_user:
                        server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            return True, "smtp", ""
        except Exception as exc:
            err_msg = str(exc)[:200]
            app.logger.warning("Demo SMTP send failed: %s", err_msg)
            return False, "smtp", err_msg

    return False, "unconfigured", "Set RESEND_API_KEY or SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD for live email delivery."

@app.post("/api/demo/notify")
def demo_notify():
    data = request.get_json(silent=True) or request.form or {}
    kind = str(data.get("kind", "order")).strip()
    recipient = DEMO_NOTIFY_EMAIL
    summary = str(data.get("summary", "")).strip()[:4000]
    if not current_user.is_authenticated or not current_user.is_admin:
        return jsonify(error="Forbidden"), 403
    if not recipient:
        return jsonify(error="Restaurant notification email is not configured."), 503
    if kind not in {"reservation", "pickup_order", "order", "demo_order"}:
        return jsonify(error="Unsupported notification type."), 400
    if kind != "reservation" and not _is_kitchen_accepting_orders():
        return jsonify(error="Die Küche nimmt derzeit keine Online-Bestellungen an."), 409
    subject = f"[Taverna Yamas Demo] {'Tischreservierung' if kind == 'reservation' else 'Selbstabholung (-10%)'}"
    body = summary or f"Demo event ({kind}) received at {datetime.now(timezone.utc).isoformat()}"
    email_sent, channel, error_detail = _send_demo_email(subject, body, recipient)
    app.logger.info("Demo notify (%s) -> %s | sent=%s via %s", kind, recipient, email_sent, channel)
    return jsonify(
        ok=email_sent,
        recipient=recipient,
        email_sent=email_sent,
        channel=channel,
        subject=subject,
        error=error_detail,
    ), 200 if email_sent else 502

@app.get("/api/csrf-token")
def csrf_token_endpoint():
    return jsonify(csrf_token=generate_csrf())

@app.post("/api/checkout")
def create_checkout():
    """Create a pending order and Stripe Checkout session; never marks it paid."""
    if not _is_kitchen_accepting_orders():
        return jsonify(error="Die Küche nimmt derzeit keine Online-Bestellungen an."), 409
    stripe_key = os.environ.get("STRIPE_SECRET_KEY")
    if not stripe_key:
        return jsonify(error="Online payment is not configured."), 503
    _ensure_idempotency_columns()
    data = request.get_json(silent=True) or request.form
    if not hasattr(data, "get"):
        return jsonify(error="Invalid checkout request."), 400
    idempotency_key = _request_idempotency_key(data, "idempotency_key")
    if not idempotency_key:
        return jsonify(error="A valid request idempotency key is required."), 400
    raw_items = data.get("items", [])
    if isinstance(raw_items, str):
        try:
            import json
            raw_items = json.loads(raw_items)
        except (ValueError, TypeError):
            return jsonify(error="Items must be a list."), 400
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 30:
        return jsonify(error="Cart is empty or too large."), 400
    quantity_by_id = {}
    try:
        for entry in raw_items:
            if not isinstance(entry, dict):
                raise ValueError
            item_id = _strict_int(entry.get("id"))
            quantity = _strict_int(entry.get("quantity", entry.get("qty", 0)))
            if item_id < 1 or quantity < 1 or quantity > MAX_ORDER_ITEM_QUANTITY:
                raise ValueError
            accumulated = quantity_by_id.get(item_id, 0) + quantity
            if accumulated > MAX_ORDER_ITEM_QUANTITY:
                return jsonify(error=f"Maximum quantity per menu item is {MAX_ORDER_ITEM_QUANTITY}.", code="QUANTITY_LIMIT_EXCEEDED"), 400
            quantity_by_id[item_id] = accumulated
    except (AttributeError, TypeError, ValueError):
        return jsonify(error="Invalid cart item."), 400

    adult_confirmed = data.get("adult_confirmed") is True or str(data.get("adult_confirmed", "")).strip().lower() in {"true", "1", "yes", "on"}
    album_combo = data.get("album_combo") is True or str(data.get("album_combo", "")).strip().lower() in {"true", "1", "yes", "on"}
    try:
        customer_name = _bounded_input_text(data.get("customer_name") or data.get("name"), "Gast", 80) or "Gast"
        customer_email = _bounded_input_text(data.get("customer_email") or data.get("email"), "", 120)
    except ValueError:
        return jsonify(error="Invalid customer details."), 400
    request_hash = _request_payload_hash({
        "items": sorted(quantity_by_id.items()),
        "adult_confirmed": adult_confirmed,
        "album_combo": album_combo,
        "customer_name": customer_name,
        "customer_email": customer_email,
    })
    existing_order = Order.query.filter_by(idempotency_key=idempotency_key).first()
    if existing_order:
        if existing_order.idempotency_hash != request_hash:
            return jsonify(error="This request key was already used for different order details.", code="IDEMPOTENCY_KEY_REUSED"), 409
        if existing_order.checkout_url:
            return jsonify(order_id=existing_order.id, checkout_url=existing_order.checkout_url, idempotent_replay=True), 200
        return jsonify(error="This order is already being processed.", code="ORDER_IN_PROGRESS"), 409

    menu_items = {item.id: item for item in MenuItem.query.filter(MenuItem.id.in_(quantity_by_id), MenuItem.is_available.is_(True)).all()}
    if set(menu_items) != set(quantity_by_id):
        return jsonify(error="One or more menu items are unavailable."), 400
    out_of_stock_set = {str(x).strip().lower() for x in _load_out_of_stock() if str(x).strip()}
    if out_of_stock_set:
        for m_item in menu_items.values():
            m_name = (m_item.name or "").strip().lower()
            if m_name in out_of_stock_set or str(m_item.id) in out_of_stock_set:
                return jsonify(error="One or more menu items are currently out of stock."), 400
    pickup = True
    subtotal = sum((Decimal(menu_items[i].price) * qty for i, qty in quantity_by_id.items()), Decimal("0")).quantize(CENT)
    adult_names = {
        name
        for title, category, catalog_items in MENU_CATEGORIES
        if category == "drinks" and title in {"Bier", "Wein", "Shots & Cocktails", "Spirituosen (4 cl)"}
        for name, _, _ in catalog_items
    }
    has_adult_item = any((menu_items[item_id].name or "").strip() in adult_names for item_id in quantity_by_id)
    album_combo = album_combo and len(quantity_by_id) >= 6
    if has_adult_item and not adult_confirmed:
        return jsonify(error="Adult confirmation is required for alcoholic items."), 400
    discount_rate = Decimal("0.12") if album_combo else (PICKUP_DISCOUNT if pickup else Decimal("0.00"))
    discount = (subtotal * discount_rate).quantize(CENT, rounding=ROUND_HALF_UP)
    total = subtotal - discount
    if total <= 0:
        return jsonify(error="Order total must be positive."), 400
    customer_label = f"{customer_name} ({customer_email})" if customer_email else customer_name
    order = Order(user_id=current_user.id if getattr(current_user, "is_authenticated", False) else None, subtotal=subtotal, discount=discount, total=total,
                  pickup=pickup, status="pending_payment", payment_status="unpaid", payment_provider="stripe",
                  idempotency_key=idempotency_key, idempotency_hash=request_hash)
    from sqlalchemy.exc import IntegrityError
    try:
        db.session.add(order)
        db.session.flush()
        for item_id, quantity in quantity_by_id.items():
            item = menu_items[item_id]
            unit = Decimal(item.price)
            if pickup:
                unit = (unit * (Decimal("1") - discount_rate)).quantize(CENT, rounding=ROUND_HALF_UP)
            db.session.add(OrderItem(order=order, menu_item_id=item.id, name=item.name,
                                     quantity=quantity, price_at_order=Decimal(item.price).quantize(CENT),
                                     unit_price=unit))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing_order = Order.query.filter_by(idempotency_key=idempotency_key).first()
        if existing_order and existing_order.idempotency_hash == request_hash and existing_order.checkout_url:
            return jsonify(order_id=existing_order.id, checkout_url=existing_order.checkout_url, idempotent_replay=True), 200
        if existing_order:
            return jsonify(error="This request key was already used or is still processing.", code="IDEMPOTENCY_KEY_REUSED"), 409
        app.logger.exception("Database integrity error while creating order.")
        return jsonify(error="The order could not be saved."), 500
    items_lines = "\n".join(
        f"- {quantity}x {menu_items[i_id].name}" for i_id, quantity in quantity_by_id.items()
    )
    order_subj = f"[Taverna Yamas] Neue Bestellung #{order.id} ({'Abholung -10%' if pickup else 'Bestellung'})"
    order_body = (
        f"Neue Bestellung #{order.id}\n"
        f"Kunde: {customer_label}\n"
        f"Art: {'Abholung (-10%)' if pickup else 'Lieferung / Vor Ort'}\n"
        f"Zwischensumme: {subtotal} EUR\n"
        f"Rabatt: {discount} EUR\n"
        f"Gesamt: {total} EUR\n"
        f"Positionen:\n{items_lines}"
    )
    email_sent, email_channel, email_error = _send_demo_email(order_subj, order_body)
    # Stripe receives the server-calculated final amount; client-supplied prices are ignored.
    if app.config["PUBLIC_BASE_URL"]:
        success_url = app.config["PUBLIC_BASE_URL"] + url_for("payment_success", order_id=order.id) + "?session_id={CHECKOUT_SESSION_ID}"
        cancel_url = app.config["PUBLIC_BASE_URL"] + url_for("payment_cancel", order_id=order.id)
    else:
        success_url = url_for("payment_success", order_id=order.id, _external=True) + "?session_id={CHECKOUT_SESSION_ID}"
        cancel_url = url_for("payment_cancel", order_id=order.id, _external=True)
    payload = {
        "mode": "payment", "success_url": success_url, "cancel_url": cancel_url,
        **({"customer_email": customer_email} if customer_email else {}),
        "client_reference_id": str(order.id),
        "metadata[order_id]": str(order.id),
        "line_items[0][price_data][currency]": "eur",
        "line_items[0][price_data][unit_amount]": str(int(total * 100)),
        "line_items[0][price_data][product_data][name]": f"Taverna Yamas order #{order.id}" + (" (10% pickup discount)" if pickup else ""),
        "line_items[0][quantity]": "1",
    }
    try:
        response = requests.post(
            "https://api.stripe.com/v1/checkout/sessions",
            data=payload,
            auth=(stripe_key, ""),
            headers={"Idempotency-Key": f"order-{order.id}"},
            timeout=15,
        )
        response.raise_for_status()
        stripe_session = response.json()
        if not stripe_session.get("id") or not stripe_session.get("url"):
            raise ValueError("Stripe did not return a checkout session.")
        order.payment_session_id = stripe_session["id"]
        order.checkout_url = stripe_session["url"]
        db.session.commit()
    except (requests.RequestException, ValueError, KeyError) as exc:
        app.logger.exception("Stripe checkout creation failed for order %s", order.id)
        order.status = "payment_setup_failed"
        db.session.commit()
        return jsonify(error="Could not start secure checkout. Please try again."), 502
    return jsonify(order_id=order.id, checkout_url=stripe_session["url"]), 201

@app.get("/payment/success/<int:order_id>")
def payment_success(order_id):
    order = Order.query.get_or_404(order_id)
    # A browser redirect is not proof of payment. The verified webhook updates the order.
    return render_template_string("<h1>Payment processing</h1><p>Order #{{ order.id }} status: {{ order.payment_status }}. Please refresh your account in a moment.</p><a href='{{ url_for('index') }}'>Back to restaurant</a>", order=order)

@app.get("/payment/cancel/<int:order_id>")
def payment_cancel(order_id):
    order = Order.query.get_or_404(order_id)
    if (
        getattr(current_user, "is_authenticated", False)
        and order.user_id == current_user.id
        and order.payment_status != "paid"
    ):
        order.status = "payment_cancelled"
        db.session.commit()
    return redirect(url_for('index'))

def valid_stripe_signature(payload: bytes, header: str, secret: str, tolerance: int = 300) -> bool:
    timestamp = None
    signatures = []
    for part in header.split(","):
        key, sep, value = part.partition("=")
        if sep and key == "t":
            timestamp = value
        elif sep and key == "v1":
            signatures.append(value)
    try:
        stamp = int(timestamp or "")
    except ValueError:
        return False
    if abs(int(time.time()) - stamp) > tolerance:
        return False
    signed_payload = f"{stamp}.".encode("ascii") + payload
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, signature) for signature in signatures)

def finalize_paid_order(order: Order, provider: str = "stripe") -> bool:
    """Mark order paid on the server only after verified payment confirmation."""
    changed = False
    if order.payment_status != "paid":
        order.payment_status = "paid"
        order.status = "paid"
        order.paid_at = datetime.now(timezone.utc)
        changed = True
    if changed:
        db.session.commit()
    if order.telegram_status != "sent":
        notify_restaurant_telegram(order)
    if changed:
        try:
            cust_name = getattr(order.user, "username", None) or "Gast"
            cust_email = (getattr(order.user, "email", None) or "").strip()
            lines = [
                f"Bestellung #{order.id} wurde bezahlt ({provider}).",
                f"Kunde: {cust_name}" + (f" ({cust_email})" if cust_email else ""),
                f"Gesamtbetrag: EUR {order.total}",
            ]
            for item in order.items:
                lines.append(f"- {item.name} x {item.quantity}")
            body = "\n".join(lines)
            subj = f"[Taverna Yamas] Zahlungsbestaetigung Bestellung #{order.id}"
            _send_demo_email(subj, body, DEMO_NOTIFY_EMAIL)
            if cust_email and cust_email.lower() != DEMO_NOTIFY_EMAIL.lower():
                _send_demo_email(subj, body, cust_email)
        except Exception as exc:
            app.logger.warning("Failed to send payment email for order #%s: %s", order.id, exc)
    app.logger.info("Order #%s finalized via %s (changed=%s)", order.id, provider, changed)
    return True


def _get_paypal_access_token(client_id: str, client_secret: str, api_base: str) -> str:
    """Request an OAuth2 access token from PayPal using server-side credentials."""
    token_resp = requests.post(
        f"{api_base.rstrip('/')}/v1/oauth2/token",
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        timeout=15,
    )
    token_resp.raise_for_status()
    token_data = token_resp.json()
    access_token = (token_data.get("access_token") or "").strip()
    if not access_token:
        raise ValueError("PayPal did not return an access token.")
    return access_token


def _verify_paypal_capture_payload(capture_data: dict, expected_total: Decimal, expected_currency: str = "eur") -> bool:
    """Verify capture status, currency, and exact amount against the server-side order total."""
    if (capture_data.get("status") or "").upper() != "COMPLETED":
        return False
    expected_str = expected_total.quantize(CENT, rounding=ROUND_HALF_UP)
    expected_curr = expected_currency.strip().lower()
    for unit in capture_data.get("purchase_units") or []:
        payments = (unit or {}).get("payments") or {}
        for cap in payments.get("captures") or []:
            if (cap.get("status") or "").upper() != "COMPLETED":
                continue
            amt = (cap or {}).get("amount") or {}
            curr = (amt.get("currency_code") or "").strip().lower()
            raw_val = amt.get("value")
            if curr != expected_curr or raw_val is None:
                continue
            try:
                paid_val = Decimal(str(raw_val)).quantize(CENT, rounding=ROUND_HALF_UP)
            except (ArithmeticError, ValueError):
                continue
            if paid_val == expected_str:
                return True
    return False


@app.post("/api/payments/paypal/capture")
@login_required
def capture_paypal_order():
    """Capture and verify a PayPal order on the server before marking the local order paid."""
    client_id = (os.environ.get("PAYPAL_CLIENT_ID") or "").strip()
    client_secret = (os.environ.get("PAYPAL_CLIENT_SECRET") or "").strip()
    api_base = (os.environ.get("PAYPAL_API_BASE") or "https://api-m.sandbox.paypal.com").strip()
    if not client_id or not client_secret:
        return jsonify(error="PayPal payment is not configured."), 503

    data = request.get_json(silent=True) or request.form or {}
    paypal_order_id = str(data.get("paypal_order_id") or data.get("orderID") or "").strip()
    try:
        order_id = int(data.get("order_id", ""))
    except (TypeError, ValueError):
        return jsonify(error="Missing or invalid order_id."), 400

    if not paypal_order_id or len(paypal_order_id) > 64:
        return jsonify(error="Missing or invalid paypal_order_id."), 400

    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first()
    if not order:
        return jsonify(error="Order not found."), 404

    if order.payment_status == "paid":
        return jsonify(order_id=order.id, status=order.status, payment_status=order.payment_status), 200

    try:
        access_token = _get_paypal_access_token(client_id, client_secret, api_base)
        cap_resp = requests.post(
            f"{api_base.rstrip('/')}/v2/checkout/orders/{paypal_order_id}/capture",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={},
            timeout=15,
        )
        cap_resp.raise_for_status()
        capture_data = cap_resp.json()
    except (requests.RequestException, ValueError, KeyError):
        app.logger.exception("PayPal capture failed for order #%s (paypal_order_id=%s)", order.id, paypal_order_id)
        return jsonify(error="Could not verify PayPal payment."), 502

    if not _verify_paypal_capture_payload(capture_data, Decimal(str(order.total)), "eur"):
        app.logger.warning("PayPal verification mismatch for order #%s (paypal_order_id=%s)", order.id, paypal_order_id)
        return jsonify(error="Payment status, currency, or amount does not match order."), 400

    if not order.payment_session_id:
        order.payment_session_id = paypal_order_id
    finalize_paid_order(order, provider="paypal")
    return jsonify(order_id=order.id, status=order.status, payment_status=order.payment_status), 200


@csrf.exempt
@app.post("/payments/stripe/webhook")
def stripe_webhook():
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    signature = request.headers.get("Stripe-Signature", "")
    raw = request.get_data(cache=False)
    if not secret or not valid_stripe_signature(raw, signature, secret):
        return jsonify(error="Invalid webhook signature."), 400
    try:
        event = request.get_json(force=True)
        event_type = event.get("type")
        checkout = event.get("data", {}).get("object", {})
    except (ValueError, AttributeError):
        return jsonify(error="Malformed event."), 400
    if event_type not in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
        return jsonify(received=True)
    if checkout.get("payment_status") != "paid":
        return jsonify(received=True)
    try:
        order_id = int(checkout.get("metadata", {}).get("order_id", ""))
    except (TypeError, ValueError):
        return jsonify(error="Missing order reference."), 400
    order = db.session.get(Order, order_id)
    if not order or order.payment_session_id != checkout.get("id"):
        return jsonify(error="Unknown checkout session."), 400
    if checkout.get("currency", "").lower() != "eur" or int(checkout.get("amount_total", -1)) != int(order.total * 100):
        return jsonify(error="Payment amount or currency does not match order."), 400
    finalize_paid_order(order, provider="stripe")
    return jsonify(received=True)

def notify_restaurant_telegram(order: Order) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    raw_chat = (
        os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_BOOKING_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()
    )
    chat_id = raw_chat.split(",")[0].strip() if raw_chat else ""
    if not token or not chat_id:
        order.telegram_status = "not_configured"
        order.telegram_error = "Telegram bot credentials are not configured."
        db.session.commit()
        app.logger.error("Telegram notification is not configured for paid order %s", order.id)
        return False
    cust_name = getattr(order.user, "username", None) or "Gast"
    cust_email = getattr(order.user, "email", None) or ""
    cust_label = f"{cust_name} ({cust_email})" if cust_email else cust_name
    item_lines = [f"• {item.name} × {item.quantity} — €{Decimal(item.unit_price) * item.quantity:.2f}" for item in order.items]
    message = (f"✅ PAID ORDER #{order.id}\nCustomer: {cust_label}\n"
               f"Pickup: {'Yes' if order.pickup else 'No'}\n" + "\n".join(item_lines) +
               f"\nSubtotal: €{order.subtotal:.2f}\nDiscount: €{order.discount:.2f}\nTOTAL PAID: €{order.total:.2f}")
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                 json={"chat_id": chat_id, "text": message}, timeout=10)
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError("Telegram API rejected the message.")
        order.telegram_status = "sent"
        order.telegram_error = None
        db.session.commit()
        return True
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        order.telegram_status = "failed"
        order.telegram_error = str(exc)[:500]
        db.session.commit()
        app.logger.exception("Telegram notification failed for paid order %s", order.id)
        return False

@app.post("/api/content-blocks")
@login_required
def save_content_block():
    data = request.get_json(silent=True) or request.form
    text = str(data.get("text", "")).strip()
    if len(text) > 10000:
        return jsonify(error="Block text is too long."), 400
    block = ContentBlock(user_id=current_user.id, text=text,
                         image_url=data.get("image_url") or None,
                         position=int(data.get("position", 0) or 0))
    db.session.add(block)
    db.session.commit()
    return jsonify(id=block.id, text=block.text, image_url=block.image_url), 201

@app.route("/admin/menu/<int:item_id>", methods=["PATCH", "POST"])
@login_required
def edit_menu_item(item_id):
    if not current_user.is_admin:
        abort(403)
    item = db.session.get(MenuItem, item_id)
    if item is None:
        abort(404)
    if request.is_json:
        data = request.get_json()
    else:
        data = request.form
    if "name" in data:
        name = str(data["name"]).strip()
        if not name or len(name) > 160:
            return jsonify(error="Invalid name."), 400
        item.name = name
    if "price" in data:
        try:
            price = Decimal(str(data["price"]).replace("€", "").strip()).quantize(CENT)
            if price <= 0 or price > Decimal("9999.99"):
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            return jsonify(error="Invalid price."), 400
        item.price = price
    upload = request.files.get("image")
    if upload and upload.filename:
        filename = secure_filename(upload.filename)
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension not in ALLOWED_IMAGE_EXTENSIONS:
            return jsonify(error="Unsupported image format."), 400
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        filename = f"menu-{item.id}-{int(time.time())}.{extension}"
        upload.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        item.image_url = f"/static/uploads/{filename}"
    db.session.commit()
    return jsonify(id=item.id, name=item.name, price=f"{item.price:.2f}", image_url=item.image_url)


@app.get("/admin/orders/export.csv")
@login_required
def export_orders_csv():
    if not current_user.is_admin:
        abort(403)

    start_value = request.args.get("from", "")
    end_value = request.args.get("to", "")
    try:
        if len(start_value) != 10 or len(end_value) != 10:
            raise ValueError
        start_date = date.fromisoformat(start_value)
        end_date = date.fromisoformat(end_value)
        if start_date > end_date or end_date == date.max:
            raise ValueError
    except ValueError:
        return jsonify(error="Provide a valid date range using from=YYYY-MM-DD and to=YYYY-MM-DD."), 400

    start_utc = datetime.combine(start_date, datetime_time.min).replace(
        tzinfo=_VENUE_TIMEZONE
    ).astimezone(timezone.utc)
    end_utc = datetime.combine(end_date + timedelta(days=1), datetime_time.min).replace(
        tzinfo=_VENUE_TIMEZONE
    ).astimezone(timezone.utc)
    rows = (
        db.session.query(Order, OrderItem)
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.created_at >= start_utc, Order.created_at < end_utc)
        .order_by(Order.created_at, Order.id, OrderItem.id)
        .all()
    )

    def safe_spreadsheet_text(value):
        text_value = str(value or "")
        if text_value.lstrip(" \t\r").startswith(("=", "+", "-", "@")):
            return "'" + text_value
        return text_value

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "order_id", "created_at_utc", "status", "payment_status", "payment_method",
        "currency", "pickup", "item_id", "item_name", "quantity",
        "price_at_order", "unit_price_charged", "line_total",
        "subtotal", "discount", "total",
    ])
    for order, item in rows:
        created_at = order.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        writer.writerow([
            order.id,
            created_at.astimezone(timezone.utc).isoformat(),
            order.status,
            order.payment_status,
            order.payment_provider,
            order.currency,
            "true" if order.pickup else "false",
            item.menu_item_id if item else "",
            safe_spreadsheet_text(item.name) if item else "",
            item.quantity if item else "",
            f"{item.price_at_order:.2f}" if item and item.price_at_order is not None else "",
            f"{item.unit_price:.2f}" if item else "",
            f"{Decimal(item.unit_price) * item.quantity:.2f}" if item else "",
            f"{order.subtotal:.2f}",
            f"{order.discount:.2f}",
            f"{order.total:.2f}",
        ])

    filename = f"orders_{start_date.isoformat()}_{end_date.isoformat()}.csv"
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


def _ensure_order_item_price_at_order_column() -> None:
    from sqlalchemy import inspect

    inspector = inspect(db.engine)
    if "order_item" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("order_item")}
    if "price_at_order" not in columns:
        with db.engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE order_item ADD COLUMN price_at_order NUMERIC(8, 2)"
            )


def initialize_database():
    with app.app_context():
        db.create_all()
        _ensure_order_item_price_at_order_column()
        legacy_items = MenuItem.query.filter(MenuItem.name.in_(LEGACY_MENU_ITEM_NAMES)).all()
        for item in legacy_items:
            item.is_available = True

        for entry in MENU_ITEMS:
            existing = MenuItem.query.filter_by(name=entry["name"]).first()
            if existing is None:
                db.session.add(
                    MenuItem(
                        name=entry["name"],
                        description=entry["desc"],
                        price=Decimal(entry["price"]),
                        image_url="",
                        is_available=True,
                    )
                )
            elif (existing.image_url or "").strip() == "/static/images/logo_yamas.png":
                existing.image_url = ""
        for item_name, (image_url, legacy_name) in MENU_PHOTO_ASSIGNMENTS.items():
            item = MenuItem.query.filter_by(name=item_name).first()
            if item is None:
                continue
            if (item.image_url or "").strip() in {"", "/static/images/logo_yamas.png"}:
                item.image_url = image_url
            if (item.image_url or "").strip() != image_url:
                continue
            legacy_item = MenuItem.query.filter_by(name=legacy_name).first()
            if legacy_item and (legacy_item.image_url or "").strip() == image_url:
                legacy_item.image_url = ""
        for zone, resource_config in RESERVATION_ZONE_CAPACITY.items():
            for table_number, config in resource_config.items():
                if not config["is_bookable"]:
                    continue
                if db.session.get(ReservationTableLock, (zone, table_number)) is None:
                    db.session.add(
                        ReservationTableLock(zone=zone, table_number=table_number)
                    )
        db.session.commit()

@app.cli.command("init-db")
def init_db_command():
    initialize_database()
    print("Database tables and default menu are ready.")


@app.cli.command("grant-admin")
@click.argument("email")
def grant_admin_command(email):
    """Grant admin access to the configured owner account."""
    target_email = email.strip().lower()
    configured_admin = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    if not configured_admin or target_email != configured_admin:
        raise click.ClickException("Email must match the configured ADMIN_EMAIL.")
    user = User.query.filter_by(email=target_email).first()
    if user is None:
        raise click.ClickException("Register the owner account before granting admin access.")
    user.is_admin = True
    db.session.commit()
    click.echo(f"Admin access granted to {target_email}.")

try:
    initialize_database()
except Exception as exc:
    app.logger.warning("Startup DB initialization skipped/deferred: %s", exc)


@app.route("/map")
def map_directions():
    lang = session.get("lang", "de")
    return render_template("map.html", lang=lang)



@app.route('/favicon.ico')
def favicon():
    for candidate in ('favicon.ico', 'images/favicon.png', 'images/dishes/gyros.jpg'):
        full_path = os.path.join(app.static_folder or 'static', candidate)
        if os.path.isfile(full_path):
            return send_from_directory(app.static_folder or 'static', candidate)
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="#ffc107"/><text x="32" y="42" text-anchor="middle" font-size="30" fill="#212529">Y</text></svg>'
    return Response(svg, mimetype='image/svg+xml')


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    return response


# --- 24/7 Menu Availability & Quiet Missing Video Handler ---
import json as _json
from flask import request as _request, jsonify as _jsonify

_AVAILABILITY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance", "out_of_stock.json")
_MEMORY_OUT_OF_STOCK = []

def _sync_menu_items_from_out_of_stock(out_items: list[str]) -> None:
    """Keep MenuItem.is_available in sync with the 24/7 out-of-stock list."""
    try:
        out_lower = {str(x).strip().lower() for x in (out_items or []) if str(x).strip()}
        all_items = MenuItem.query.all()
        changed = False
        for m in all_items:
            m_name = (m.name or "").strip().lower()
            should_be_out = any(
                m_name == o or (len(o) >= 3 and o in m_name)
                for o in out_lower
            )
            desired_avail = not should_be_out
            if m.is_available != desired_avail:
                m.is_available = desired_avail
                changed = True
        if changed:
            db.session.commit()
    except Exception:
        db.session.rollback()


def _load_out_of_stock() -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()

    def _add_name(raw_name):
        name = str(raw_name or "").strip()
        if not name:
            return
        key = name.lower()
        if key not in seen:
            seen.add(key)
            merged.append(name)

    try:
        unavailable = MenuItem.query.filter(MenuItem.is_available.is_(False)).order_by(MenuItem.id).all()
        for m in unavailable:
            _add_name(m.name)
    except Exception:
        pass

    path = os.path.join(app.instance_path, "out_of_stock.json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                for item in data:
                    _add_name(item)
        except Exception:
            pass

    return merged


def _save_out_of_stock(items: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in items or []:
        name = str(raw).strip()
        if not name:
            continue
        key = name.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(name)
    os.makedirs(app.instance_path, exist_ok=True)
    path = os.path.join(app.instance_path, "out_of_stock.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, ensure_ascii=False, indent=2)
    _sync_menu_items_from_out_of_stock(cleaned)
    return cleaned


_load_out_of_stock()

@app.route("/static/videos/anfahrt.mp4", methods=["GET", "HEAD"])
def _quiet_missing_anfahrt_video():
    video_path = os.path.join(app.static_folder or "static", "videos", "anfahrt.mp4")
    if os.path.exists(video_path):
        from flask import send_from_directory
        return send_from_directory(os.path.join(app.static_folder or "static", "videos"), "anfahrt.mp4")
    return ("", 204)


@app.get("/api/menu")
def api_get_full_menu():
    items = MenuItem.query.order_by(MenuItem.id).all()
    return jsonify({
        "ok": True,
        "count": len(items),
        "items": [
            {
                "id": m.id,
                "name": m.name,
                "description": m.description or "",
                "price": f"{m.price:.2f}",
                "is_available": bool(m.is_available),
            }
            for m in items
        ],
    })

@app.route("/api/menu/availability", methods=["GET"])
def api_get_menu_availability():
    items = _load_out_of_stock()
    return _jsonify({
        "ok": True,
        "out_of_stock": items,
        "kitchen_open": _is_kitchen_accepting_orders(),
    })



@app.get("/api/staff/reservations")
def api_staff_reservations():
    if not _is_staff_request():
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    _ensure_reservation_table_number_column()
    try:
        limit = min(max(int(request.args.get("limit", 25) or 25), 1), 100)
    except (TypeError, ValueError):
        limit = 25

    try:
        rows = (
            Reservation.query.filter(Reservation.status != "cancelled")
            .order_by(Reservation.reservation_date.asc(), Reservation.reservation_time.asc(), Reservation.id.desc())
            .limit(limit)
            .all()
        )
        items = []
        for r in rows:
            u = getattr(r, "user", None)
            u_email = getattr(u, "email", None) if u else None
            u_name = getattr(u, "username", None) or getattr(u, "name", None) if u else None
            contact_parts = [p for p in [u_name, u_email] if p]
            guest_contact = " · ".join(contact_parts) if contact_parts else "Гость (без аккаунта)"
            items.append(
                {
                    "id": r.id,
                    "date": r.reservation_date.isoformat() if getattr(r, "reservation_date", None) else "",
                    "time": r.reservation_time.strftime("%H:%M") if getattr(r, "reservation_time", None) else "",
                    "guests": getattr(r, "guests", 0),
                    "zone": getattr(r, "zone", "indoor"),
                    "table_number": getattr(r, "table_number", None),
                    "status": getattr(r, "status", "confirmed"),
                    "guest_contact": guest_contact,
                }
            )
        return jsonify({"ok": True, "reservations": items}), 200
    except Exception as exc:
        app.logger.exception("Failed to load staff reservations: %s", exc)
        return jsonify({"ok": False, "error": "Failed to load reservations"}), 500


@app.route("/api/staff/availability", methods=["POST"])
def api_update_menu_availability():
    expected_token = os.environ.get("STAFF_API_TOKEN", "").strip()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raw_body = request.get_data(as_text=True) or ""
        try:
            parsed = json.loads(raw_body) if raw_body.strip() else {}
            data = parsed if isinstance(parsed, dict) else {}
        except Exception:
            data = {}
    if not data and request.form:
        data = dict(request.form)

    provided_token = (
        request.headers.get("X-Staff-Token", "").strip()
        or str(data.get("token", "") or "").strip()
    )
    if not expected_token or provided_token != expected_token:
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    action = str(data.get("action", "mark_out") or "mark_out").strip().lower()
    current = _load_out_of_stock()

    def _resolve_canonical_name(query_val) -> str:
        q = str(query_val if query_val is not None else "").strip()
        ql = q.lower()
        try:
            all_m = MenuItem.query.order_by(MenuItem.id).all()
            if q.isdigit():
                by_id = next((m for m in all_m if m.id == int(q)), None)
                if by_id:
                    return by_id.name
            for m in all_m:
                if (m.name or "").strip().lower() == ql:
                    return m.name
            for m in all_m:
                if ql and ql in (m.name or "").strip().lower():
                    return m.name
        except Exception:
            pass
        return q

    if action == "clear":
        updated = _save_out_of_stock([])
        return jsonify({"ok": True, "out_of_stock": updated})

    if action == "set":
        raw_list = data.get("items") or []
        resolved = [_resolve_canonical_name(x) for x in raw_list if str(x).strip()]
        updated = _save_out_of_stock(resolved)
        return jsonify({"ok": True, "out_of_stock": updated})

    raw_item_val = data.get("item") if "item" in data else data.get("id")
    raw_item = str(raw_item_val if raw_item_val is not None else "").strip()

    if action == "mark_in":
        if not raw_item:
            return jsonify({"ok": False, "error": "Missing item name"}), 400
        canon_name = _resolve_canonical_name(raw_item)
        canon = canon_name.lower()
        rl = raw_item.lower()
        filtered = [
            x for x in current
            if x.lower() != canon and x.lower() != rl and rl not in x.lower()
        ]
        updated = _save_out_of_stock(filtered)
        return jsonify({"ok": True, "item": canon_name, "out_of_stock": updated})

    # mark_out
    if not raw_item:
        return jsonify({"ok": False, "error": "Missing item name"}), 400
    canon = _resolve_canonical_name(raw_item)
    if canon.lower() not in {x.lower() for x in current}:
        current.append(canon)
    updated = _save_out_of_stock(current)
    return jsonify({"ok": True, "item": canon, "out_of_stock": updated})


@app.delete("/api/staff/reservations/<int:res_id>")
def api_staff_delete_reservation(res_id: int):
    if not _is_staff_request():
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    reservation = Reservation.query.get(res_id)
    if not reservation:
        return jsonify({"ok": False, "error": "Reservation not found"}), 404

    reservation.status = "cancelled"
    db.session.commit()
    return jsonify({"ok": True, "id": reservation.id, "status": reservation.status}), 200


try:
    csrf.exempt(api_update_menu_availability)
except Exception:
    pass
@app.route("/gallery")
def photo_gallery_page():
    gallery_sections = [
        {"key": "logo", "title": "Logo und Beschilderung", "items": []},
        {"key": "bar", "title": "Ansichten der Bar", "items": []},
        {"key": "bar-interior", "title": "Innenraum der Bar", "items": []},
        {"key": "interior", "title": "Innenraum der Taverna", "items": []},
        {"key": "terrace-facade", "title": "Terrasse und Außenansicht", "items": []},
        {"key": "opening-hours", "title": "Öffnungszeiten und Lieferpartner", "items": []},
        {"key": "dishes-available", "title": "Gerichte mit Foto", "items": []},
        {"key": "dishes-questionable", "title": "Gerichte mit unbestätigter Verfügbarkeit", "items": []},
    ]
    sections_by_key = {section["key"]: section for section in gallery_sections}
    static_root = Path(app.static_folder or "static").resolve()
    site_photo_paths = {
        item["filename"] for item in GALLERY_PHOTOS
    }
    site_photo_paths.add("images/sorted/showcase/hall-table-setting-01.jpg")
    site_photo_paths.update(
        image_path.removeprefix("/static/")
        for image_path in MENU_IMAGES
        if image_path.startswith("/static/")
    )
    site_photo_urls = {f"/static/{path}" for path in site_photo_paths}
    for (image_url,) in MenuItem.query.filter_by(is_available=True).with_entities(
        MenuItem.image_url
    ):
        if image_url:
            site_photo_urls.add(image_url.strip())
    for (image_url,) in ContentBlock.query.filter(
        ContentBlock.is_published.is_(True),
        ContentBlock.image_url.isnot(None),
    ).with_entities(ContentBlock.image_url):
        if image_url:
            site_photo_urls.add(image_url.strip())

    def resolve_static_photo(image_url):
        image_url = (image_url or "").strip()
        if image_url.startswith("/static/"):
            image_url = image_url.removeprefix("/static/")
        else:
            image_url = image_url.lstrip("/")
        image_path = (static_root / image_url).resolve()
        if image_path.is_relative_to(static_root) and image_path.is_file():
            return image_path
        return None

    def photo_digest(image_path):
        stat = image_path.stat()
        return _cached_photo_digest(
            str(image_path), stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns
        )

    excluded_photo_digests = set()
    for filename in GALLERY_EXCLUDED_PHOTO_PATHS:
        image_path = resolve_static_photo(filename)
        if image_path:
            excluded_photo_digests.add(photo_digest(image_path))

    site_photo_digests = set()
    for image_url in site_photo_urls:
        if Path(image_url).name.lower() == "logo_yamas.png":
            continue
        image_path = resolve_static_photo(image_url)
        if image_path:
            site_photo_digests.add(photo_digest(image_path))

    gallery_photo_digests = set()
    logo_photo_digests = set()
    existing_section_by_folder = {
        "Innenraum": "interior",
        "Terrasse": "terrace-facade",
        "Außenansicht": "terrace-facade",
    }

    def add_photo(section_key, filename, folder, title):
        image_path = resolve_static_photo(filename)
        if not image_path:
            return
        image_url = url_for("static", filename=filename)
        items = sections_by_key[section_key]["items"]
        if any(item.get("kind") == "photo" and item.get("url") == image_url for item in items):
            return

        digest = photo_digest(image_path)
        if digest in excluded_photo_digests:
            return
        if section_key == "logo":
            if digest in logo_photo_digests:
                return
            logo_photo_digests.add(digest)
        else:
            if (
                digest in site_photo_digests
                or digest in gallery_photo_digests
                or digest in logo_photo_digests
            ):
                return
            gallery_photo_digests.add(digest)

        items.append({
            "kind": "photo",
            "url": image_url,
            "folder": folder,
            "note": title,
        })

    def add_video(section_key, filename, folder, title):
        media_path = static_root / filename
        if not media_path.is_file():
            return
        media_url = url_for("static", filename=filename)
        sections_by_key[section_key]["items"].append({
            "kind": "video",
            "url": media_url,
            "folder": folder,
            "note": title,
        })

    for item in GALLERY_PHOTOS:
        add_photo(
            existing_section_by_folder.get(item["folder"], "interior"),
            item["filename"],
            item["folder"],
            item["title"],
        )

    add_photo("logo", "images/logo_yamas.png", "Logo", "Logo der Taverna Yamas")
    media_folders = (
        ("bar", "images/venue/bar", "Baransicht"),
        ("bar-interior", "images/venue/bar-interior", "Bar-Innenraum"),
        ("interior", "images/venue/interior", "Taverna-Innenraum"),
        ("terrace-facade", "images/venue/terrace-facade", "Terrasse und Außenansicht"),
        ("opening-hours", "images/opening-hours/taverna-delivery", "Öffnungszeiten / Lieferpartner"),
        ("dishes-available", "images/dishes/available", "Gerichte mit bestätigtem Foto"),
        ("dishes-questionable", "images/dishes/questionable", "Verfügbarkeit noch bestätigen"),
    )
    image_extensions = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    for section_key, relative_folder, label in media_folders:
        folder_path = static_root / relative_folder
        if folder_path.is_dir():
            for image_path in sorted(folder_path.iterdir()):
                if image_path.is_file() and image_path.suffix.lower() in image_extensions:
                    add_photo(
                        section_key,
                        image_path.relative_to(static_root).as_posix(),
                        label,
                        image_path.stem,
                    )

    new_media_folders = (
        ("logo", "media/logo", "Logo und Beschilderung"),
        ("bar", "media/spaces/bar_view", "Ansichten der Bar"),
        ("bar-interior", "media/spaces/bar_interior", "Innenraum der Bar"),
        ("interior", "media/spaces/taverna_interior", "Innenraum der Taverna"),
        ("terrace-facade", "media/spaces/street_terrace", "Terrasse und Außenansicht"),
        ("opening-hours", "media/schedule/bar", "Öffnungszeiten der Bar"),
        ("opening-hours", "media/schedule/taverna_delivery", "Taverna und Lieferpartner"),
        ("dishes-available", "media/dishes/available", "Gerichte mit bestätigtem Foto"),
        ("dishes-questionable", "media/dishes/maybe_available", "Verfügbarkeit noch bestätigen"),
        ("bar", "media/videos", "Videos"),
        ("interior", "media/other", "Weitere Medien"),
    )
    for section_key, relative_folder, label in new_media_folders:
        folder_path = static_root / relative_folder
        if not folder_path.is_dir():
            continue
        for media_path in sorted(folder_path.rglob("*")):
            if not media_path.is_file():
                continue
            suffix = media_path.suffix.lower()
            if suffix in {".mp4", ".mov", ".webm", ".m4v"}:
                add_video(
                    section_key,
                    media_path.relative_to(static_root).as_posix(),
                    label,
                    media_path.stem,
                )
                continue
            if suffix not in image_extensions:
                continue
            add_photo(
                section_key,
                media_path.relative_to(static_root).as_posix(),
                label,
                media_path.stem,
            )

    slots_path = static_root / "media_slots.json"
    if slots_path.is_file():
        slots = json.loads(slots_path.read_text(encoding="utf-8"))
        for slot in slots:
            target_path = static_root / slot["target"]
            if target_path.is_file():
                add_photo(slot["section"], slot["target"], slot["source_folder"], slot["title"])
            else:
                sections_by_key[slot["section"]]["items"].append({
                    "kind": "slot",
                    "title": slot["title"],
                    "source_folder": slot["source_folder"],
                    "source_file": slot["source_file"],
                    "description": slot["description"],
                    "target": slot["target"],
                })

    gallery_sections = [section for section in gallery_sections if section["items"]]
    for section in gallery_sections:
        photo_items = [item for item in section["items"] if item.get("kind") == "photo"]
        if not photo_items:
            section["pages"] = []
            continue
        stacks = [
            photo_items[index:index + 6]
            for index in range(0, len(photo_items), 6)
        ]
        section["album_pages"] = [
            stacks[index:index + 6]
            for index in range(0, len(stacks), 6)
        ] or [[]]
    return render_template(
        "photo_gallery.html",
        gallery_sections=gallery_sections,
        gallery_media_count=sum(len(section["items"]) for section in gallery_sections),
        current_lang=session.get("lang", "de"),
    )

@app.route("/menu-photos")
def menu_photos_page():
    m_path = Path(app.root_path) / "photo_manifest.json"
    photos = []
    if m_path.exists():
        data = _json.loads(m_path.read_text(encoding="utf-8"))
        for idx, item in enumerate(data.get("items", []), start=1):
            if item.get("page_slug") != "menu-photos":
                continue
            ext = Path(item["file"]).suffix.lower()
            f_slug = re.sub(r"[^a-z0-9]+", "-", item.get("folder", "misc").lower()).strip("-") or "img"
            s_slug = re.sub(r"[^a-z0-9]+", "-", Path(item["file"]).stem.lower()).strip("-") or "photo"
            fname = f"{idx:03d}-{f_slug}-{s_slug}{ext}"
            rel_url = f"/static/images/imported/{item.get('target')}/{fname}"
            if (Path(app.root_path) / rel_url.lstrip("/")).exists():
                photos.append({"url": rel_url, "folder": item.get("folder", ""), "note": item.get("note", "")})
    return render_template("menu_photos_page.html", photos=photos, current_lang=session.get("lang", "de"))

@app.get("/health")
def health_check():
    return jsonify({"ok": True, "service": "taverna"}), 200

# === Embedded Telegram Staff Bot Launcher ===
import fcntl as _fcntl
import threading as _threading

_BOT_LOCK_HANDLE = None

def _start_embedded_staff_bot() -> None:
    global _BOT_LOCK_HANDLE
    if os.environ.get("DISABLE_EMBEDDED_BOT", "0").strip() == "1":
        return
    if not os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        return
    lock_path = "/tmp/taverna_staff_bot.lock"
    try:
        fh = open(lock_path, "w", encoding="utf-8")
        _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        _BOT_LOCK_HANDLE = fh
    except OSError:
        return

    if not os.environ.get("TAVERNA_API_BASE_URL", "").strip():
        port_val = os.environ.get("PORT", "5000").strip() or "5000"
        os.environ["TAVERNA_API_BASE_URL"] = f"http://127.0.0.1:{port_val}"

    def _run_bot_loop() -> None:
        try:
            import staff_availability_bot as _bot_mod
            _bot_mod.main()
        except Exception as _exc:
            print("Embedded staff bot stopped with error:", _exc)

    def _delayed_start() -> None:
        time.sleep(2.5)
        _run_bot_loop()

    t = _threading.Thread(target=_delayed_start, name="taverna-staff-bot", daemon=True)
    t.start()

_start_embedded_staff_bot()


def _get_client_ip() -> str:
    xff = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if xff:
        return xff
    xri = (request.headers.get("X-Real-IP") or "").strip()
    if xri:
        return xri
    return (request.remote_addr or "unknown").strip()


_WAITER_CALL_COOLDOWNS: dict[str, float] = {}
_WAITER_CALL_LOCK = threading.Lock()






def _send_waiter_telegram_alert(msg: str) -> bool:
    sender = globals().get("_send_telegram_booking_alert")
    if not callable(sender):
        return False
    try:
        return sender(msg) is True
    except Exception as exc:
        app.logger.warning("Waiter alert delivery failed: %s", exc)
        return False


@app.post("/api/waiter-call")
def api_waiter_call():
    """Handle waiter call with a required table number and anti-spam cooldown."""
    import time as _time
    try:
        raw_body = request.get_json(silent=True)
        if isinstance(raw_body, dict):
            data = raw_body
        elif request.form:
            data = request.form.to_dict()
        else:
            data = {}

        raw_table = str(data.get("table_number") or data.get("table") or "").strip()
        if not re.fullmatch(r"[1-9]\d*", raw_table):
            return jsonify(error="Укажите целый номер столика от 1 до 10."), 400
        table_num = int(raw_table)
        if not 1 <= table_num <= 10:
            return jsonify(error="Номер столика должен быть от 1 до 10."), 400

        zone = str(data.get("zone") or "indoor").strip().lower()
        if zone not in {"indoor", "terrace"}:
            return jsonify(error="Выберите корректную зону столика."), 400
        if not _is_venue_open():
            return jsonify(error="Сейчас заведение закрыто, вызов официанта недоступен."), 409
        note = str(data.get("note") or "").strip()[:120]
        client_ip = _get_client_ip() if "_get_client_ip" in globals() else (request.remote_addr or "unknown")

        key = f"{zone}:{table_num}"
        now_ts = _time.monotonic()
        with _WAITER_CALL_LOCK:
            last_ts = _WAITER_CALL_COOLDOWNS.get(key, 0.0)
            if now_ts - last_ts < 20.0:
                remain = int(20.0 - (now_ts - last_ts)) + 1
                return jsonify(error=f"Вызов для столика №{table_num} уже отправлен. Повторите через {remain} сек."), 429
            _WAITER_CALL_COOLDOWNS[key] = now_ts

        zone_label = "Зал (Indoor)" if zone == "indoor" else "Терраса (Terrace)"
        nl = chr(10)
        msg = f"🔔 Вызов официанта!{nl}Столик: №{table_num} ({zone_label})"
        if note:
            msg += f"{nl}Пожелание: {note}"

        sent = _send_waiter_telegram_alert(msg)
        if not sent:
            with _WAITER_CALL_LOCK:
                if _WAITER_CALL_COOLDOWNS.get(key) == now_ts:
                    _WAITER_CALL_COOLDOWNS.pop(key, None)
            app.logger.warning("Waiter call notification could not be delivered for %s/%s.", zone, table_num)
            return jsonify(error="Не удалось передать вызов персоналу. Попробуйте позже или позвоните в ресторан."), 503

        masked_ip = ".".join(client_ip.split(".")[:2] + ["x", "x"]) if "." in client_ip else ("ip_masked" if client_ip and client_ip != "unknown" else "unknown")
        app.logger.info("Waiter call delivered table=%s zone=%s ip=%s", table_num, zone, masked_ip)
        return jsonify(ok=True, table_number=table_num, zone=zone, message=f"Официант вызван к столику №{table_num}."), 200
    except Exception as exc:
        app.logger.exception("Waiter call error: %s", exc)
        return jsonify(error="Не удалось обработать вызов официанта."), 500

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG", "0") == "1")
