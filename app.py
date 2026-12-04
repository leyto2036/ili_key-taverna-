"""Flask backend for Taverna Yamas. Payment success is trusted only after a verified Stripe webhook."""
from __future__ import annotations
import threading

import hashlib
import hmac
import os
import re
import time
from datetime import date, datetime, time as datetime_time, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from functools import wraps
from pathlib import Path

import requests
from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   render_template_string,
                   send_from_directory, request, session, url_for)
from flask_login import (LoginManager, current_user, login_required, login_user,
                         logout_user)
from flask_wtf.csrf import CSRFProtect, generate_csrf
from werkzeug.utils import secure_filename

from extensions import db
from models import ContentBlock, MenuItem, Order, OrderItem, Reservation, User
import json

BASE_DIR = Path(__file__).resolve().parent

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
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret-key"),
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///taverna.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    UPLOAD_FOLDER=str(BASE_DIR / "static" / "uploads"),
    WTF_CSRF_TIME_LIMIT=3600,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)
db.init_app(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to continue."

TRANSLATIONS = {
    'de': {
        'title': 'Taverna Yamas | Griechisches Restaurant in München',
        'subtitle': 'Traditionelle griechische Küche im Herzen von München',
        'about_title': 'Taverna Yamas München',
        'about_text': 'Willkommen in der Taverna Yamas! Genießen Sie authentische griechische Spezialitäten, frisch zubereitete Grillgerichte und erlesene Weine in gemütlicher Atmosphäre im Herzen von München.',
        'address_label': 'Dollmannstr. 27, 81541 München',
        'menu_btn': 'Speisekarte öffnen',
        'menu_photos_btn': 'Speisekarte Fotos',
        'menu_title': 'Unsere Speisekarte',
        'order_btn': 'Essen bestellen',
        'to_order': 'Bestellen',
        'back_to_menu': 'Zurück',
        'tables_btn': '🪑 Innen: 5/10 | Terrasse: 5/10 frei',
        'tables_edit': 'Plätze bearbeiten',
        'tables_modal_title': 'Tischreservierung & Verwaltung',
        'tables_info': 'Innenbereich: 10 Tische (5 frei). Außen / Terrasse: 10 Tische (5 frei).',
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
        'legal_name': 'Taverna Yamas GmbH',
        'legal_address': 'Dollmannstr. 27, 81541 München',
        'legal_tax': 'Steuernummer: 145/205/01127',
        'privacy_policy': 'Datenschutzerklärung',
        'dev_by': 'Developed by ili key'
    },
    'en': {
        'title': 'Taverna Yamas | Greek Restaurant in Munich',
        'subtitle': 'Traditional Greek cuisine in the heart of Munich',
        'about_title': 'Taverna Yamas Munich',
        'about_text': 'Welcome to Taverna Yamas! Enjoy authentic Greek specialties, freshly grilled dishes, and fine wines in a cozy atmosphere in the heart of Munich.',
        'address_label': 'Dollmannstr. 27, 81541 München',
        'menu_btn': 'Open Menu',
        'menu_photos_btn': 'Menu Photos',
        'menu_title': 'Our Menu',
        'order_btn': 'Order Food',
        'to_order': 'Order',
        'back_to_menu': 'Back',
        'tables_btn': '🪑 Indoor: 5/10 | Terrace: 5/10 free',
        'tables_edit': 'Edit seats',
        'tables_modal_title': 'Table Reservation & Management',
        'tables_info': 'Indoor: 10 tables (5 free). Terrace: 10 tables (5 free).',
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
        'legal_name': 'Taverna Yamas GmbH',
        'legal_address': 'Dollmannstr. 27, 81541 München',
        'legal_tax': 'Steuernummer: 145/205/01127',
        'privacy_policy': 'Privacy Policy (DSGVO)',
        'dev_by': 'Developed by ili key'
    },
    'ru': {
        'title': 'Taverna Yamas | Греческий ресторан в Мюнхене',
        'subtitle': 'Традиционная греческая кухня в сердце Мюнхена',
        'about_title': 'Taverna Yamas München',
        'about_text': 'Добро пожаловать в Таверну Ямас! Насладитесь аутентичными греческими блюдами, свежими кушаньями на гриле и уютной атмосферой в самом центре Мюнхена.',
        'address_label': 'Dollmannstr. 27, 81541 München',
        'menu_btn': 'Открыть меню',
        'menu_photos_btn': 'Фото меню',
        'menu_title': 'Наше меню',
        'order_btn': 'Заказать еду',
        'to_order': 'Заказать',
        'back_to_menu': 'Назад',
        'tables_btn': '🪑 В зале: 5/10 | Терраса: 5/10 свободно',
        'tables_edit': 'Изменить места',
        'tables_modal_title': 'Бронирование столиков и управление',
        'tables_info': 'В зале: 10 столов (свободно 5). На улице (терраса): 10 столов (свободно 5).',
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
        'legal_name': 'Taverna Yamas GmbH',
        'legal_address': 'Dollmannstr. 27, 81541 München',
        'legal_tax': 'Steuernummer: 145/205/01127',
        'privacy_policy': 'Политика конфиденциальности (DSGVO)',
        'dev_by': 'Developed by ili key'
    }
}

MENU_ITEMS = [
    {"id": 1, "name": "Gyros Plate", "desc": "Zartes Fleisch vom Spieß mit Tzatziki, Pommes und Salat.", "price": "15.90 €", "img": "/static/images/dishes/WhatsApp Image 20-04-23 at 19.26.48.jpeg", "demand": 100},
    {"id": 2, "name": "Souvlaki Spieße", "desc": "Gegrillte Fleischspieße nach traditioneller Art mit Kräutern.", "price": "14.90 €", "img": "/static/images/dishes/WhatsApp Image 202-04-23 at 19.26.48.jpeg", "demand": 95},
    {"id": 3, "name": "Moussaka Classic", "desc": "Traditioneller Auflauf mit Auberginen, Hackfleisch und Béchamelsauce.", "price": "16.20 €", "img": "/static/images/dishes/WhatsApp Image 2026-0-23 at 19.26.48.jpeg", "demand": 90},
    {"id": 4, "name": "Bifteki Feta", "desc": "Gefülltes Hacksteak mit Schafskäse, dazu aromatischer Reis.", "price": "15.50 €", "img": "/static/images/dishes/WhatsApp Image 2026-04 at 19.26.48.jpeg", "demand": 85},
    {"id": 5, "name": "Griechischer Bauernsalat", "desc": "Tomaten, Gurken, Oliven, original Schafskäse und Olivenöl.", "price": "9.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-2 at 19.26.48.jpeg", "demand": 80},
    {"id": 6, "name": "Tzatziki & Warme Pita", "desc": "Hausgemachter Joghurtdip mit frischem Knoblauch und Pita.", "price": "5.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 1.26.48.jpeg", "demand": 75},
    {"id": 7, "name": "Suflaki Special", "desc": "Zarte Spieße vom Grill mit Spezialmarinade.", "price": "16.50 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 19.26.4.jpeg", "demand": 70},
    {"id": 8, "name": "Keftedakia", "desc": "Griechische Hackbällchen in Tomatensoße.", "price": "12.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 19.26.47.jpeg", "demand": 65},
    {"id": 9, "name": "Bifteki Special", "desc": "Gegrilltes Hacksteak mit Kräuterbutter.", "price": "14.50 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 19.26.48.jpeg", "demand": 60},
    {"id": 10, "name": "Calamares", "desc": "Knusprig frittierte Tintenfischringe mit Zitrone und Aioli.", "price": "16.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 19.26.jpeg", "demand": 55},
    {"id": 11, "name": "Exklusiver Grillteller", "desc": "Auswahl an verschiedenen Fleischsorten vom Grill.", "price": "19.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 19.6.48.jpeg", "demand": 50},
    {"id": 12, "name": "Gyros Special", "desc": "Gyros mit Metaxasoße und Käse überbacken.", "price": "17.20 €", "img": "/static/images/dishes/WhatsApp Image 2026-04-23 at 9.26.48.jpeg", "demand": 45},
    {"id": 13, "name": "Gemista", "desc": "Gefüllte Tomaten und Paprika mit Reis und Kräutern.", "price": "13.90 €", "img": "/static/images/dishes/WhatsApp Image 2026-4-23 at 19.26.48.jpeg", "demand": 40},
    {"id": 14, "name": "Santorini Platte", "desc": "Große Auswahl für 2 Personen mit diversen Spezialitäten.", "price": "36.00 €", "img": "/static/images/dishes/WhatsApp Image 206-04-23 at 19.26.48.jpeg", "demand": 35},
    {"id": 15, "name": "Greek Dessert", "desc": "Traditionelles Gebäck mit Honig und Nüssen.", "price": "6.50 €", "img": "/static/images/dishes/WhatsApp Image 26-04-23 at 19.26.48.jpeg", "demand": 30}
]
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
LINKS = {
    "maps": "https://www.google.com/maps/place//data=!4m2!3m1!19sChIJoaYxZBTfnUcRTbUsyCEoArQ",
    "lieferando": "https://www.lieferando.de/en/menu/taverna-yamas-munchen",
    "wolt": "https://wolt.com/de/deu/munich/restaurant/taverna-yamas-dstr",
    "uber": "https://www.ubereats.com/de/store/taverna-yamas",
    "uber_code": "eats-34arbu6yk1", "phone": "tel:+49894483787",
}

TRANSLATIONS = {
    "de": {"title":"Taverna Yamas | Griechisches Restaurant in München", "subtitle":"Traditionelle griechische Küche im Herzen von München", "about_title":"Taverna Yamas München", "about_text":"Willkommen in der Taverna Yamas! Genießen Sie authentische griechische Spezialitäten, frisch zubereitete Grillgerichte und erlesene Weine in gemütlicher Atmosphäre im Herzen von München.", "address_label":"Dollmannstr. 27, 81541 München", "menu_btn":"Speisekarte öffnen", "menu_photos_btn":"Speisekarte Fotos", "menu_title":"Unsere Speisekarte", "order_btn":"Essen bestellen", "to_order":"Bestellen", "back_to_menu":"Zurück", "tables_btn":"🪑 Innen: 5/10 | Terrasse: 5/10 frei", "tables_edit":"Plätze bearbeiten", "tables_modal_title":"Tischreservierung & Verwaltung", "tables_info":"Innenbereich: 10 Tische (5 frei). Außen / Terrasse: 10 Tische (5 frei).", "date_label":"Datum", "time_label":"Uhrzeit", "persons_label":"Personenanzahl", "reserve_submit":"Verbindlich reservieren", "reserve_success":"Vielen Dank! Ihre Reservierung war erfolgreich.", "order_modal_title":"Wählen Sie Ihre Bestellmethode", "pickup_title":"Selbstabholung (-10%)", "pickup_sub":"Abholung in ca. 20–25 Min. Telefon: 089 4483787", "partners_title":"Oder über Lieferpartner:", "clipboard_copied":"Bestellung in die Zwischenablage kopiert!", "delivery_info":"Lieferinformationen", "min_order":"Mindestbestellwert:", "del_cost":"Lieferkosten:", "del_time":"Ca. Lieferzeit:", "min_unit":"Min.", "pcs_unit":"Stk.", "cart_title":"Warenkorb", "cart_empty":"Ihr Warenkorb ist leer", "total_sum":"Gesamtsumme:", "checkout_btn":"Bestellung absenden", "sidebar_header":"Information & Impressum", "toggle_tools":"🛠️ Editor-Werkzeuge umschalten", "block_btn":"+ Block", "hours_title":"Öffnungszeiten", "hours_mon":"Mo: Geschlossen", "hours_tue":"Di - Do: 11:00–14:00, 17:00–23:00", "hours_fri":"Fr - So: 11:00–23:00 (durchgehend)", "contact_venue":"Kontakt zum Restaurant", "contact_dev":"Kontakt zum Entwickler", "legal_title":"Impressum & Rechtliches (DSGVO)", "legal_name":"Taverna Yamas GmbH", "legal_address":"Dollmannstr. 27, 81541 München", "legal_tax":"Steuernummer: 145/205/01127", "privacy_policy":"Datenschutzerklärung", "dev_by":"Developed by ili key", "reserve_btn": "Reservierung", "clear_cart_btn": "Warenkorb leeren", "sort_label": "Sortieren & Filtern", "cat_food": "Essen", "cat_drinks": "Getränke", "cat_sauces": "Soßen & Dip", "mode_food":"Essen", "mode_drinks":"Getränke", "mode_pizza":"Pizza", "mode_pasta":"Pasta", "mode_sauces":"Soßen"},
    "en": {"title":"Taverna Yamas | Greek Restaurant in Munich", "subtitle":"Traditional Greek cuisine in the heart of Munich", "about_title":"Taverna Yamas Munich", "about_text":"Welcome to Taverna Yamas! Enjoy authentic Greek specialties, freshly grilled dishes, and fine wines in a cozy atmosphere in the heart of Munich.", "address_label":"Dollmannstr. 27, 81541 München", "menu_btn":"Open Menu", "menu_photos_btn":"Menu Photos", "menu_title":"Our Menu", "order_btn":"Order Food", "to_order":"Order", "back_to_menu":"Back", "tables_btn":"🪑 Indoor: 5/10 | Terrace: 5/10 free", "tables_edit":"Edit seats", "tables_modal_title":"Table Reservation & Management", "tables_info":"Indoor: 10 tables (5 free). Terrace: 10 tables (5 free).", "date_label":"Date", "time_label":"Time", "persons_label":"Number of guests", "reserve_submit":"Book Table", "reserve_success":"Thank you! Your reservation was successful.", "order_modal_title":"Select Ordering Method", "pickup_title":"Self-Pickup (-10%)", "pickup_sub":"Ready in ~20–25 min. Phone: 089 4483787", "partners_title":"Or via delivery partners:", "clipboard_copied":"Order copied to the clipboard!", "delivery_info":"Delivery Information", "min_order":"Min. order:", "del_cost":"Delivery fee:", "del_time":"Est. delivery time:", "min_unit":"min", "pcs_unit":"pcs", "cart_title":"Cart", "cart_empty":"Your cart is empty", "total_sum":"Total:", "checkout_btn":"Send Order", "sidebar_header":"Information & Impressum", "toggle_tools":"🛠️ Toggle Editor Tools", "block_btn":"+ Block", "hours_title":"Opening Hours", "hours_mon":"Mon: Closed", "hours_tue":"Tue - Thu: 11:00–14:00, 17:00–23:00", "hours_fri":"Fri - Sun: 11:00–23:00 (non-stop)", "contact_venue":"Contact Venue", "contact_dev":"Contact Developer", "legal_title":"Impressum & Legal Info", "legal_name":"Taverna Yamas GmbH", "legal_address":"Dollmannstr. 27, 81541 München", "legal_tax":"Steuernummer: 145/205/01127", "privacy_policy":"Privacy Policy (DSGVO)", "dev_by":"Developed by ili key", "mode_food":"Food", "mode_drinks":"Drinks", "mode_pizza":"Pizza", "mode_pasta":"Pasta", "mode_sauces":"Sauces"},
    "ru": {"title":"Taverna Yamas | Греческий ресторан в Мюнхене", "subtitle":"Традиционная греческая кухня в сердце Мюнхена", "about_title":"Taverna Yamas München", "about_text":"Добро пожаловать в Таверну Ямас! Насладитесь аутентичными греческими блюдами и уютной атмосферой в самом сердце Мюнхена.", "address_label":"Dollmannstr. 27, 81541 München", "menu_btn":"Открыть меню", "menu_photos_btn":"Фото меню", "menu_title":"Наше меню", "order_btn":"Заказать еду", "to_order":"Заказать", "back_to_menu":"Назад", "tables_btn":"🪑 В зале: 5/10 | Терраса: 5/10 свободно", "tables_edit":"Изменить места", "tables_modal_title":"Бронирование столика и управление", "tables_info":"В зале: 10 столов (свободно 5). На террасе: 10 столов (свободно 5).", "date_label":"Дата", "time_label":"Время", "persons_label":"Количество гостей", "reserve_submit":"Забронировать столик", "reserve_success":"Спасибо! Бронирование успешно.", "order_modal_title":"Выберите способ заказа", "pickup_title":"Самовывоз (-10%)", "pickup_sub":"Готовность через ~20–25 мин. Телефон: 089 4483787", "partners_title":"Или через партнеров доставки:", "clipboard_copied":"Заказ скопирован в буфер обмена!", "delivery_info":"Информация о доставке", "min_order":"Мин. сумма:", "del_cost":"Стоимость доставки:", "del_time":"Время доставки:", "min_unit":"мин", "pcs_unit":"шт.", "cart_title":"Корзина заказа", "cart_empty":"Корзина пуста", "total_sum":"Итого к оплате:", "checkout_btn":"Оформить заказ", "sidebar_header":"Информация и Impressum", "toggle_tools":"🛠️ Включить/Выключить инструменты", "block_btn":"+ Блок", "hours_title":"График работы", "hours_mon":"Пн: Закрыто", "hours_tue":"Вт - Чт: 11:00–14:00, 17:00–23:00", "hours_fri":"Пт - Вс: 11:00–23:00 (без перерыва)", "contact_venue":"Связь с заведением", "contact_dev":"Связь с разработчиком", "legal_title":"Impressum & Юр. информация (DSGVO)", "legal_name":"Taverna Yamas GmbH", "legal_address":"Dollmannstr. 27, 81541 München", "legal_tax":"Steuernummer: 145/205/01127", "privacy_policy":"Политика конфиденциальности (DSGVO)", "dev_by":"Developed by ili key", "mode_food":"Еда", "mode_drinks":"Напитки", "mode_pizza":"Пицца", "mode_pasta":"Паста", "mode_sauces":"Соусы"},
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
    items = MenuItem.query.order_by(MenuItem.id).all()
    menu = [{"id": i.id, "name": i.name, "desc": i.description,
             "price": f"{i.price:.2f} €", "img": i.image_url} for i in items]
    return {"t": TRANSLATIONS[lang], "current_lang": lang, "menu": menu,
            "menu_images": MENU_IMAGES, "links": LINKS, "csrf_token": generate_csrf}

@app.template_filter("money")
def money(value):
    return f"€{Decimal(value):.2f}"

@app.route("/")
def index():
    return render_template('index.html')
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
            user = User(username=username, email=email,
                        is_admin=bool(os.environ.get("ADMIN_EMAIL")) and email == os.environ.get("ADMIN_EMAIL", "").lower())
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
            return redirect(request.args.get("next") if request.args.get("next", "").startswith("/") else url_for('account'))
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


def _send_telegram_booking_alert(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    allowed_raw = (
        os.environ.get("TELEGRAM_BOOKING_CHAT_ID", "").strip()
        or os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()
    )
    if not token or not allowed_raw:
        return
    chat_id = allowed_raw.split(",")[0].strip()
    if not chat_id:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=10,
        )
    except Exception as exc:
        app.logger.warning("Telegram booking alert failed: %s", exc)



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
        existing_end = existing_dt + timedelta(minutes=buffer_after_minutes)
        if target_start < existing_end and target_end > existing_start:
            return True
    return False


@app.post("/api/reservations")
def create_reservation():
    _ensure_reservation_table_number_column()
    data = request.get_json(silent=True) or request.form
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
        guests = int(data.get("guests", data.get("persons", "")))
    except (TypeError, ValueError):
        return jsonify(error="Укажите корректные дату, время и количество гостей."), 400

    zone = (data.get("zone") or "indoor").strip().lower()
    if reservation_date < date.today() or not 1 <= guests <= 10 or zone not in {"indoor", "terrace"}:
        return jsonify(error="Неверная дата, число гостей или зона."), 400

    raw_table = data.get("table_number")
    if raw_table not in (None, "", "auto"):
        try:
            table_number = int(raw_table)
        except (TypeError, ValueError):
            return jsonify(error="Некорректный номер столика."), 400
        if not 1 <= table_number <= 10:
            return jsonify(error="Номер столика должен быть от 1 до 10."), 400
        if _is_table_busy(reservation_date, reservation_time, zone, table_number):
            return jsonify(
                error="Этот столик на выбранную дату и время уже забронирован. Выберите другой столик, другое время или дату.",
                code="TABLE_BUSY",
            ), 409
    else:
        table_number = next(
            (n for n in range(1, 11) if not _is_table_busy(reservation_date, reservation_time, zone, n)),
            None,
        )
        if table_number is None:
            return jsonify(
                error="На выбранную дату и время в этой зоне свободных столиков нет. Выберите другую дату, время или зону.",
                code="NO_TABLES_AVAILABLE",
            ), 409

    raw_stay_until = (data.get("stay_until") or data.get("until_time") or "").strip()
    stay_until_str = ""
    if raw_stay_until:
        try:
            parsed_until = datetime_time.fromisoformat(raw_stay_until)
            start_dt_check = _dt.combine(reservation_date, reservation_time)
            end_dt_check = _dt.combine(reservation_date, parsed_until)
            if end_dt_check <= start_dt_check:
                return jsonify(error="Время окончания пребывания должно быть позже времени начала брони."), 400
            stay_until_str = parsed_until.strftime("%H:%M")
        except ValueError:
            return jsonify(error="Некорректный формат времени окончания пребывания (ожидается ЧЧ:ММ)."), 400

    guest_name = (data.get("guest_name") or data.get("name") or "Gast").strip()[:80] or "Gast"
    guest_email = (data.get("guest_email") or data.get("email") or "").strip()[:120]
    guest_contact = f"{guest_name} ({guest_email})" if guest_email else guest_name
    reservation = Reservation(
        user_id=current_user.id if getattr(current_user, "is_authenticated", False) else None,
        reservation_date=reservation_date,
        reservation_time=reservation_time,
        guests=guests,
        zone=zone,
        table_number=table_number,
        status="confirmed",
    )
    db.session.add(reservation)
    db.session.commit()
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
    reservation = Reservation.query.get_or_404(reservation_id)
    if reservation.status == "cancelled":
        return jsonify(id=reservation.id, status=reservation.status, message="Бронь уже отменена.")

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
    """Return table availability, busy windows (±60 min), and estimated wait times per zone."""
    from datetime import timedelta
    _ensure_reservation_table_number_column()
    try:
        day = date.fromisoformat(request.args.get("date", date.today().isoformat()))
    except ValueError:
        return jsonify(error="Invalid date."), 400
    raw_time = (request.args.get("time") or "").strip()
    try:
        ref_time = datetime_time.fromisoformat(raw_time) if raw_time else _dt.now().time().replace(second=0, microsecond=0)
    except ValueError:
        ref_time = _dt.now().time().replace(second=0, microsecond=0)
    ref_dt = _dt.combine(day, ref_time)

    zones_info = {}
    for zone in ("indoor", "terrace"):
        confirmed = Reservation.query.filter_by(reservation_date=day, zone=zone, status="confirmed").all()
        busy_tables = []
        busy_table_nums = set()
        for t_num in range(1, 11):
            matching = [r for r in confirmed if r.table_number == t_num]
            relevant = [
                r for r in matching
                if (ref_dt - timedelta(minutes=60)) < (_dt.combine(r.reservation_date, r.reservation_time) + timedelta(minutes=60))
                and (ref_dt + timedelta(minutes=60)) > (_dt.combine(r.reservation_date, r.reservation_time) - timedelta(minutes=60))
            ]
            if relevant:
                busy_table_nums.add(t_num)
                latest_free = max(
                    _dt.combine(r.reservation_date, r.reservation_time) + timedelta(minutes=60)
                    for r in relevant
                )
                wait_mins = max(5, int((latest_free - ref_dt).total_seconds() // 60))
                busy_tables.append({
                    "table_number": t_num,
                    "reservation_id": relevant[0].id,
                    "free_from": latest_free.strftime("%H:%M"),
                    "wait_minutes": wait_mins,
                })
        free_count = max(0, 10 - len(busy_table_nums))
        next_free_mins = min([b["wait_minutes"] for b in busy_tables], default=0) if free_count == 0 else 0
        zones_info[zone] = {
            "free": free_count,
            "busy_tables": busy_tables,
            "estimated_wait_minutes": next_free_mins,
        }

    return jsonify(
        date=day.isoformat(),
        time=ref_time.strftime("%H:%M"),
        buffer_minutes=60,
        indoor_free=zones_info["indoor"]["free"],
        terrace_free=zones_info["terrace"]["free"],
        zones=zones_info,
    )


@app.post("/api/staff/reservations/<int:res_id>/release")
def api_staff_release_reservation(res_id: int):
    """Mark a table reservation as completed/freed early by staff."""
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "", 1).strip() if auth_header.startswith("Bearer ") else request.headers.get("X-Staff-Token", "").strip()
    expected = os.environ.get("STAFF_API_TOKEN", "").strip()
    if not expected or token != expected:
        return jsonify(error="Unauthorized"), 401
    reservation = Reservation.query.get_or_404(res_id)
    reservation.status = "completed"
    db.session.commit()
    return jsonify(
        ok=True,
        id=reservation.id,
        table_number=reservation.table_number,
        zone=reservation.zone,
        status=reservation.status,
    )

DEMO_NOTIFY_EMAIL = os.environ.get("DEMO_NOTIFY_EMAIL", "lehanefodov@gmail.com")

def _send_demo_email(subject: str, body: str, recipient: str = DEMO_NOTIFY_EMAIL) -> tuple[bool, str, str]:
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    if resend_key:
        try:
            resend_from = os.environ.get("RESEND_FROM", "Taverna Yamas Demo <onboarding@resend.dev>").strip()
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
            smtp_from = os.environ.get("SMTP_FROM", smtp_user or "noreply@taverna-yamas.demo")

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
    subject = f"[Taverna Yamas Demo] {'Tischreservierung' if kind == 'reservation' else 'Selbstabholung (-10%)'}"
    body = summary or f"Demo event ({kind}) received at {datetime.now(timezone.utc).isoformat()}"
    email_sent, channel, error_detail = _send_demo_email(subject, body, recipient)
    app.logger.info("Demo notify (%s) -> %s | sent=%s via %s", kind, recipient, email_sent, channel)
    return jsonify(
        ok=True,
        recipient=recipient,
        email_sent=email_sent,
        channel=channel,
        subject=subject,
        error=error_detail,
    ), 200

@app.get("/api/csrf-token")
def csrf_token_endpoint():
    return jsonify(csrf_token=generate_csrf())

@app.post("/api/checkout")
def create_checkout():
    """Create a pending order and Stripe Checkout session; never marks it paid."""
    stripe_key = os.environ.get("STRIPE_SECRET_KEY")
    if not stripe_key:
        return jsonify(error="Online payment is not configured."), 503
    data = request.get_json(silent=True) or request.form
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
            item_id = int(entry.get("id"))
            quantity = int(entry.get("quantity", entry.get("qty", 0)))
            if quantity < 1 or quantity > 50:
                raise ValueError
            quantity_by_id[item_id] = quantity_by_id.get(item_id, 0) + quantity
    except (AttributeError, TypeError, ValueError):
        return jsonify(error="Invalid cart item."), 400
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
    discount = (subtotal * PICKUP_DISCOUNT).quantize(CENT, rounding=ROUND_HALF_UP) if pickup else Decimal("0.00")
    total = subtotal - discount
    if total <= 0:
        return jsonify(error="Order total must be positive."), 400
    customer_name = (data.get("customer_name") or data.get("name") or "Gast").strip()[:80] or "Gast"
    customer_email = (data.get("customer_email") or data.get("email") or "").strip()[:120]
    customer_label = f"{customer_name} ({customer_email})" if customer_email else customer_name
    order = Order(user_id=current_user.id if getattr(current_user, "is_authenticated", False) else None, subtotal=subtotal, discount=discount, total=total,
                  pickup=pickup, status="pending_payment", payment_status="unpaid")
    db.session.add(order)
    db.session.flush()
    for item_id, quantity in quantity_by_id.items():
        item = menu_items[item_id]
        unit = Decimal(item.price)
        if pickup:
            unit = (unit * (Decimal("1") - PICKUP_DISCOUNT)).quantize(CENT, rounding=ROUND_HALF_UP)
        db.session.add(OrderItem(order=order, menu_item_id=item.id, name=item.name,
                                 quantity=quantity, unit_price=unit))
    db.session.commit()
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
        response = requests.post("https://api.stripe.com/v1/checkout/sessions", data=payload,
                                 auth=(stripe_key, ""), timeout=15)
        response.raise_for_status()
        stripe_session = response.json()
        if not stripe_session.get("id") or not stripe_session.get("url"):
            raise ValueError("Stripe did not return a checkout session.")
        order.payment_session_id = stripe_session["id"]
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
    if order.payment_status != "paid":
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

def initialize_database():
    with app.app_context():
        db.create_all()
        for entry in MENU_ITEMS:
            item_id = entry["id"]
            existing = db.session.get(MenuItem, item_id)
            expected_img = entry.get("img") or f"/static/images/dishes/dish-{item_id}.jpg"
            if existing is None:
                raw_price = str(entry["price"]).replace("€", "").replace(",", ".").strip()
                db.session.add(
                    MenuItem(
                        id=item_id,
                        name=entry["name"],
                        description=entry["desc"],
                        price=Decimal(raw_price),
                        image_url=expected_img,
                        is_available=True,
                    )
                )
            elif not existing.image_url or not os.path.exists(os.path.join("static", existing.image_url.lstrip("/").replace("static/", "", 1))):
                existing.image_url = expected_img
        db.session.commit()

@app.cli.command("init-db")
def init_db_command():
    initialize_database()
    print("Database tables and default menu are ready.")

try:
    initialize_database()
except Exception as exc:
    app.logger.warning("Startup DB initialization skipped/deferred: %s", exc)


@app.route("/map")
def map_directions():
    lang = session.get("lang", "de")
    t = TRANSLATIONS.get(lang, TRANSLATIONS["de"])
    return render_template("map.html", t=t, links=LINKS, lang=lang)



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
    return _jsonify({"ok": True, "out_of_stock": items})



@app.get("/api/staff/reservations")
def api_staff_reservations():
    expected_token = os.environ.get("STAFF_API_TOKEN", "").strip()
    provided_token = (
        request.headers.get("X-Staff-Token", "").strip()
        or str(request.args.get("token", "") or "").strip()
    )
    if not expected_token or provided_token != expected_token:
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
    expected_token = os.environ.get("STAFF_API_TOKEN", "").strip()
    provided_token = (
        request.headers.get("X-Staff-Token", "").strip()
        or str(request.args.get("token", "") or "").strip()
    )
    if not expected_token or provided_token != expected_token:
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
    m_path = _Path(app.root_path) / "photo_manifest.json"
    photos = []
    if m_path.exists():
        data = _json.loads(m_path.read_text(encoding="utf-8"))
        for idx, item in enumerate(data.get("items", []), start=1):
            if item.get("target") in ("skip", "unassigned") or item.get("page_slug") == "menu-photos":
                continue
            ext = _Path(item["file"]).suffix.lower()
            f_slug = re.sub(r"[^a-z0-9]+", "-", item.get("folder", "misc").lower()).strip("-") or "img"
            s_slug = re.sub(r"[^a-z0-9]+", "-", _Path(item["file"]).stem.lower()).strip("-") or "photo"
            fname = f"{idx:03d}-{f_slug}-{s_slug}{ext}"
            rel_url = f"/static/images/imported/{item.get('target')}/{fname}"
            if (_Path(app.root_path) / rel_url.lstrip("/")).exists():
                photos.append({"url": rel_url, "folder": item.get("folder", ""), "note": item.get("note", "")})
    return render_template("photo_gallery.html", photos=photos, current_lang=session.get("lang", "de"))

@app.route("/menu-photos")
def menu_photos_page():
    m_path = _Path(app.root_path) / "photo_manifest.json"
    photos = []
    if m_path.exists():
        data = _json.loads(m_path.read_text(encoding="utf-8"))
        for idx, item in enumerate(data.get("items", []), start=1):
            if item.get("page_slug") != "menu-photos":
                continue
            ext = _Path(item["file"]).suffix.lower()
            f_slug = re.sub(r"[^a-z0-9]+", "-", item.get("folder", "misc").lower()).strip("-") or "img"
            s_slug = re.sub(r"[^a-z0-9]+", "-", _Path(item["file"]).stem.lower()).strip("-") or "photo"
            fname = f"{idx:03d}-{f_slug}-{s_slug}{ext}"
            rel_url = f"/static/images/imported/{item.get('target')}/{fname}"
            if (_Path(app.root_path) / rel_url.lstrip("/")).exists():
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


try:
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
except Exception as _pf_err:
    app.logger.warning("ProxyFix not applied: %s", _pf_err)


def _get_client_ip() -> str:
    xff = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if xff:
        return xff
    xri = (request.headers.get("X-Real-IP") or "").strip()
    if xri:
        return xri
    return (request.remote_addr or "unknown").strip()


_WAITER_CALL_COOLDOWNS: dict[str, float] = {}



def _notify_staff_waiter_call(msg: str) -> tuple[bool, str]:
    """Send waiter call alert via existing Telegram helper or Bot API env vars."""
    for fn_name in ("_send_telegram_booking_alert", "_send_telegram_alert", "_send_tg_message", "send_telegram_message"):
        fn = globals().get(fn_name)
        if callable(fn):
            try:
                fn(msg)
                return True, f"sent via {fn_name}"
            except Exception as exc:
                app.logger.warning("Helper %s failed: %s", fn_name, exc)

    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("BOT_TOKEN") or "").strip()
    raw_chats = (
        os.environ.get("TELEGRAM_STAFF_CHAT_IDS")
        or os.environ.get("TELEGRAM_CHAT_ID")
        or os.environ.get("TELEGRAM_ALLOWED_USER_IDS")
        or ""
    )
    chat_ids = [c.strip() for c in raw_chats.replace(";", ",").split(",") if c.strip()]
    if token and chat_ids:
        import urllib.request
        import urllib.parse
        sent_any = False
        for cid in chat_ids:
            try:
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                payload = urllib.parse.urlencode({"chat_id": cid, "text": msg}).encode("utf-8")
                req = urllib.request.Request(url, data=payload, method="POST")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    if 200 <= resp.status < 300:
                        sent_any = True
            except Exception as exc:
                app.logger.warning("Direct TG send to %s failed: %s", cid, exc)
        if sent_any:
            return True, "sent via Telegram Bot API"

    return False, "Telegram уведомление не настроено на сервере"

@app.post("/api/waiter-call")
def api_waiter_call():
    """Notify staff when a guest calls a waiter from a required table number."""
    import time as _time
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            data = request.form.to_dict() if request.form else {}
        raw_table = str(data.get("table_number") or "").strip()
        if not raw_table:
            return jsonify(error="Укажите номер столика — это обязательное поле."), 400
        try:
            table_num = int(raw_table)
        except (ValueError, TypeError):
            return jsonify(error="Номер столика должен быть числом."), 400
        if not 1 <= table_num <= 20:
            return jsonify(error="Укажите номер столика от 1 до 20."), 400

        zone = str(data.get("zone") or "indoor").strip().lower()
        if zone not in {"indoor", "terrace"}:
            zone = "indoor"
        note = str(data.get("note") or "").strip()[:120]
        client_ip = _get_client_ip() if "_get_client_ip" in globals() else (request.remote_addr or "unknown")

        key = f"{zone}:{table_num}"
        now_ts = _time.monotonic()
        last_ts = _WAITER_CALL_COOLDOWNS.get(key, 0.0)
        if now_ts - last_ts < 20.0:
            remain = int(20.0 - (now_ts - last_ts)) + 1
            return jsonify(error=f"Вызов для столика №{table_num} уже отправлен. Повторите через {remain} сек."), 429
        _WAITER_CALL_COOLDOWNS[key] = now_ts

        zone_label = "Зал (Indoor)" if zone == "indoor" else "Терраса (Terrace)"
        nl = chr(10)
        msg = f"🔔 Вызов официанта!{nl}Столик: №{table_num} ({zone_label}){nl}IP: {client_ip}"
        if note:
            msg += f"{nl}Комментарий: {note}"

        sent_ok, detail = _notify_staff_waiter_call(msg)
        app.logger.info("Waiter call table=%s zone=%s ip=%s ok=%s (%s)", table_num, zone, client_ip, sent_ok, detail)
        if sent_ok:
            return jsonify(ok=True, table_number=table_num, zone=zone, message=f"Официант вызван к столику №{table_num}."), 200
        return jsonify(ok=True, table_number=table_num, zone=zone, message=f"Вызов столика №{table_num} принят ({detail})."), 200
    except Exception as exc:
        app.logger.exception("Waiter call error: %s", exc)
        return jsonify(error=f"Ошибка вызова: {exc}"), 500
if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG", "0") == "1")
