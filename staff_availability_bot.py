import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API_BASE_URL = os.environ.get("TAVERNA_API_BASE_URL", "https://ili-key-taverna.onrender.com").strip().rstrip("/")
STAFF_API_TOKEN = os.environ.get("STAFF_API_TOKEN", "").strip()
ALLOWED_IDS_RAW = os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()

ALLOWED_USER_IDS = {
    int(x.strip())
    for x in ALLOWED_IDS_RAW.split(",")
    if x.strip().lstrip("-").isdigit()
}

FALLBACK_MENU = [
    "1. Tsatsiki", "2. Tirokafteri", "3. Piperies ke Elies", "4. Dolmadakia", "5. Gigantes",
    "6. Kria Orektika (klein)", "7. Kria Orektika (groß)",
    "11. Tiropitakia", "12. Melintzanes Kai Kolokithakia", "13. Florines Gemistes", "14. Gavros", "15. Kefalakia",
    "21. Pita Gyros", "22. Pita Gyros Hähnchen", "23. Gyros", "24. Gyros Hähnchen", "25. Gyros-Calamari", "26. Gyros mit Metaxasauce",
    "31. Suzukaki", "32. Bifteki", "33. Souvlaki", "34. Souvlaki Galopoula",
    "35. Kalamaria", "36. Kalamaria Skaras", "37. Garides Sakaras", "38. Tsipoura", "39. Fischplatte (für 2 Personen)",
    "41. Lachanika Tigania", "42. Lachanika Tigania Feta", "43. Calamari Gemisto", "44. Kotsi", "45. Kreas Panaristo (Kinderteller)",
    "51. Mikri Salata", "52. Mikri Salata Feta", "53. Tomata", "54. Anguri", "55. Mikri Choriatiki", "56. Choriatiki", "57. Salata Galopoula",
    "48. Pita", "49. Pita Knoblauch",
    "61. Feta", "62. Feta Sagnaki",
    "65. Jaogurti me Meli", "66. Pagoto", "67. Kadaifi", "68. Milfei",
    "Orangensaft 0,2 l", "Kirschsaft 0,2 l", "Apfelsaft 0,2 l", "Cola 0,33 l", "Spezi 0,33 l", "Schorle 0,25 l", "Red Bull 0,25 l",
    "Mineralwasser 0,25 l", "Mineralwasser 0,75 l",
    "Helles 0,5 l", "Radler 0,5 l", "Dunkel / Weißbier 0,5 l", "Heineken 0,33 l", "Desperados 0,33 l",
    "Weinschorle 0,4 l", "Weißwein Glas 0,2 l", "Rotwein Glas 0,2 l",
    "Standard Shot", "Special Shot", "B52",
    "Aperol Spritz", "Gin Tonic", "Hugo", "Vodka Limonade", "Wodka Red Bull", "Rum Cola", "Jack Cola",
    "Whiskey (Standard, 4 cl)", "Whiskey (Premium, 4 cl)", "Wodka (Standard, 4 cl)", "Wodka (Premium, 4 cl)",
    "Rum / Gin (Standard, 4 cl)", "Rum / Gin (Premium, 4 cl)",
    "Cappuccino", "Griechischer Kaffee", "Latte Macchiato", "Tasse Kaffee", "Frappé",
    "Espresso", "Freddo Espresso", "Freddo Cappuccino",
]


def tg_request(method: str, params: dict | None = None) -> dict:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    payload = {}
    for k, v in (params or {}).items():
        payload[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=35) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(chat_id: int | str, text: str, reply_markup: dict | None = None) -> None:
    try:
        params: dict = {"chat_id": chat_id, "text": text}
        if reply_markup:
            params["reply_markup"] = reply_markup
        tg_request("sendMessage", params)
    except Exception as exc:
        print("Failed to send Telegram message:", exc)


def edit_message(chat_id: int | str, message_id: int, text: str, reply_markup: dict | None = None) -> None:
    try:
        safe_text = (text or "")[:3900]
        params: dict = {"chat_id": chat_id, "message_id": message_id, "text": safe_text}
        if reply_markup is not None:
            params["reply_markup"] = reply_markup
        tg_request("editMessageText", params)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        if "message is not modified" in body.lower():
            return
        print(f"Failed to edit Telegram message ({exc.code}): {body or exc}")
    except Exception as exc:
        print("Failed to edit Telegram message:", exc)


def answer_callback(callback_query_id: str, text: str = "") -> None:
    try:
        tg_request("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text[:180]})
    except Exception:
        pass


def fetch_full_menu() -> list[dict]:
    try:
        url = f"{API_BASE_URL}/api/menu"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
              return data["items"]
    except Exception:
        pass
    return [
        {"id": i + 1, "name": name, "price": "", "is_available": True}
        for i, name in enumerate(FALLBACK_MENU)
    ]


def call_staff_api(action: str, item: str = "") -> dict:
    url = f"{API_BASE_URL}/api/staff/availability"
    body = json.dumps({"action": action, "item": item}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "X-Staff-Token": STAFF_API_TOKEN,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_get_availability() -> list[str]:
    url = f"{API_BASE_URL}/api/menu/availability"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("out_of_stock", []) if isinstance(data, dict) else []


def is_authorized(user_id: int | None) -> bool:
    if not ALLOWED_USER_IDS:
        return False
    return user_id in ALLOWED_USER_IDS


def build_menu_page_keyboard(page: int = 0, page_size: int = 8) -> tuple[str, dict]:
    menu = fetch_full_menu()
    out_set = {x.strip().lower() for x in call_get_availability()}
    total_pages = max(1, (len(menu) + page_size - 1) // page_size)
    page = max(0, min(page, total_pages - 1))
    start = page * page_size
    chunk = menu[start:start + page_size]

    lines = [f"Меню кухни и бара ({len(menu)} поз.) - стр. {page + 1}/{total_pages}:"]
    rows: list[list[dict]] = []
    for m in chunk:
        name = str(m.get("name") or "")
        item_id = m.get("id")
        price = str(m.get("price") or "")
        is_out = name.strip().lower() in out_set or (m.get("is_available") is False)
        status_icon = "[НЕТ]" if is_out else "[OK]"
        price_part = f" ({price} EUR)" if price else ""
        lines.append(f"{status_icon} {name}{price_part}")
        if is_out:
            rows.append([{
              "text": f"Вернуть: {name[:22]}",
              "callback_data": f"i:{item_id}:{page}"[:60],
            }])
        else:
            rows.append([{
              "text": f"Отменить: {name[:22]}",
              "callback_data": f"o:{item_id}:{page}"[:60],
            }])

    nav_row: list[dict] = []
    if page > 0:
        nav_row.append({"text": "<- Назад", "callback_data": f"p:{page - 1}"})
    if page < total_pages - 1:
        nav_row.append({"text": "Далее ->", "callback_data": f"p:{page + 1}"})
    if nav_row:
        rows.append(nav_row)
    rows.append([{"text": "Снять все отмены (/clear)", "callback_data": f"c:{page}"}])

    return "\n".join(lines), {"inline_keyboard": rows}




def build_main_menu_keyboard() -> tuple[str, dict]:
    text_out = (
        "Taverna Yamas — Главное меню:\n"
        "Выберите действие:"
    )
    markup = {
        "inline_keyboard": [
            [{"text": "🍽 Отменить блюда на сайте", "callback_data": "m:menu:0"}],
            [{"text": "🪑 Показать бронь столов", "callback_data": "m:res"}],
        ]
    }
    return text_out, markup


def fetch_reservations_view() -> tuple[str, dict | None]:
    url = f"{API_BASE_URL}/api/staff/reservations?limit=20"
    req = urllib.request.Request(
        url,
        headers={"X-Staff-Token": STAFF_API_TOKEN},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    items = data.get("reservations") if isinstance(data, dict) else []
    if not items:
        return "Активных броней столов пока нет.", {
            "inline_keyboard": [[{"text": "⬅️ В меню", "callback_data": "m:home"}]]
        }
    blocks = ["🪑 Актуальная бронь столов:"]
    rows_kb: list[list[dict]] = []
    for r in items:
        res_id = r.get("id")
        zone_label = "Зал (Indoor)" if r.get("zone") == "indoor" else "Терраса (Terrace)"
        tbl = r.get("table_number") or "авто"
        contact = r.get("guest_contact") or "Гость (без аккаунта)"
        blocks.append(
            f"• Бронь #{res_id}\n"
            f"  Когда: {r.get('date')} в {r.get('time')}\n"
            f"  Столик: №{tbl} ({zone_label}), гостей: {r.get('guests')}\n"
            f"  Кто / контакты: {contact}"
        )
        if res_id is not None:
            rows_kb.append([{"text": f"🗑 Удалить бронь #{res_id}", "callback_data": f"r:del:{res_id}"}])
    rows_kb.append([{"text": "⬅️ В меню", "callback_data": "m:home"}])
    return "\n\n".join(blocks), {"inline_keyboard": rows_kb}


def delete_reservation_by_id(res_id: int) -> bool:
    url = f"{API_BASE_URL}/api/staff/reservations/{res_id}"
    req = urllib.request.Request(
        url,
        headers={"X-Staff-Token": STAFF_API_TOKEN},
        method="DELETE",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return bool(isinstance(data, dict) and data.get("ok"))


def fetch_reservations_summary() -> str:
    txt, _ = fetch_reservations_view()
    return txt


def handle_message(msg: dict) -> None:
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    sender = msg.get("from") or {}
    user_id = sender.get("id")
    text = (msg.get("text") or "").strip()

    if chat_id is None or not text:
        return

    if not is_authorized(user_id):
        send_message(chat_id, f"Доступ запрещён. Ваш Telegram ID: {user_id}")
        return

    parts = text.split(maxsplit=1)
    cmd = parts[0].lower().split("@")[0]
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in ("/start", "/help"):
        txt, kb = build_main_menu_keyboard()
        send_message(chat_id, txt, reply_markup=kb)
        return

    if cmd == "/menu":
        txt, kb = build_main_menu_keyboard()
        send_message(chat_id, txt, reply_markup=kb)
        return

    if cmd == "/list":
        items = call_get_availability()
        if not items:
            send_message(chat_id, "Отменённых позиций нет — всё меню доступно.")
        else:
            send_message(chat_id, "Сейчас отменены (нет в наличии):\n- " + "\n- ".join(items))
        return

    if cmd == "/out":
        if not arg:
            send_message(chat_id, "Укажите название или номер: /out 32 или /out Bifteki")
            return
        res = call_staff_api("mark_out", arg)
        canon = res.get("item") or arg
        items = res.get("out_of_stock", [])
        send_message(chat_id, f"Позиция отменена: {canon}\nОтменено всего: {len(items)}")
        return

    if cmd == "/in":
        if not arg:
            send_message(chat_id, "Укажите название или номер: /in 32 или /in Bifteki")
            return
        res = call_staff_api("mark_in", arg)
        canon = res.get("item") or arg
        items = res.get("out_of_stock", [])
        send_message(chat_id, f"Отмена снята: {canon}\nОсталось отменённых: {len(items)}")
        return

    if cmd == "/clear":
        call_staff_api("clear")
        send_message(chat_id, "Все отмены сняты — все позиции кухни и бара снова доступны.")
        return

    send_message(chat_id, "Неизвестная команда. Используйте /menu или /help.")



PERSISTENT_REPLY_KEYBOARD = {
    "keyboard": [
        [{"text": "/menu"}, {"text": "🪑 Бронь столов"}],
        [{"text": "🧹 Снять все отмены"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}


def _release_reservation_via_api(res_id: int) -> dict:
    base = os.environ.get("TAVERNA_API_BASE_URL", "https://ili-key-taverna.onrender.com").strip().rstrip("/")
    token = os.environ.get("STAFF_API_TOKEN", "").strip()
    req = urllib.request.Request(
        f"{base}/api/staff/reservations/{res_id}/release",
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        data=b"{}",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def handle_callback(cq: dict) -> None:
    cq_id = cq.get("id")
    sender = cq.get("from") or {}
    user_id = sender.get("id")
    msg = cq.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    data = str(cq.get("data") or "")

    if not is_authorized(user_id):
        if cq_id:
            answer_callback(cq_id, "Доступ запрещён")
        return

    sep = ":" if ":" in data else "|"
    parts = data.split(sep)
    kind = parts[0] if parts else ""
    page = int(parts[-1]) if len(parts) >= 2 and parts[-1].lstrip("-").isdigit() else 0

    try:
        if kind == "m" and len(parts) >= 2:
            sub = parts[1]
            if sub == "menu":
                txt, kb = build_menu_page_keyboard(page)
                if chat_id and message_id:
                    edit_message(chat_id, message_id, txt, reply_markup=kb)
                if cq_id:
                    answer_callback(cq_id)
                return
            if sub == "res":
                res_txt = fetch_reservations_summary()
                back_kb = {"inline_keyboard": [[{"text": "⬅️ В меню", "callback_data": "m:home"}]]}
                if chat_id and message_id:
                    edit_message(chat_id, message_id, res_txt, reply_markup=back_kb)
                if cq_id:
                    answer_callback(cq_id)
                return
            if sub == "home":
                txt, kb = build_main_menu_keyboard()
                if chat_id and message_id:
                    edit_message(chat_id, message_id, txt, reply_markup=kb)
                if cq_id:
                    answer_callback(cq_id)
                return
        if kind in ("pg", "p"):
            txt, kb = build_menu_page_keyboard(page)
            if chat_id and message_id:
              edit_message(chat_id, message_id, txt, reply_markup=kb)
            if cq_id:
              answer_callback(cq_id)
        elif kind in ("out", "o") and len(parts) >= 2:
            call_staff_api("mark_out", parts[1])
            txt, kb = build_menu_page_keyboard(page)
            if chat_id and message_id:
              edit_message(chat_id, message_id, txt, reply_markup=kb)
            if cq_id:
              answer_callback(cq_id, "Позиция отменена")
        elif kind in ("in", "i") and len(parts) >= 2:
            call_staff_api("mark_in", parts[1])
            txt, kb = build_menu_page_keyboard(page)
            if chat_id and message_id:
              edit_message(chat_id, message_id, txt, reply_markup=kb)
            if cq_id:
              answer_callback(cq_id, "Отмена снята")
        elif kind in ("clr", "c"):
            call_staff_api("clear")
            txt, kb = build_menu_page_keyboard(page)
            if chat_id and message_id:
              edit_message(chat_id, message_id, txt, reply_markup=kb)
            if cq_id:
              answer_callback(cq_id, "Все отмены сняты")
        elif kind == "rel" and len(parts) >= 2 and parts[1].isdigit():
            res_id = int(parts[1])
            confirm_txt = (
                f"⚠️ Подтвердите досрочное освобождение стола по брони #{res_id}.\n"
                f"Нажмите «Да, освободить», только если гости уже ушли."
            )
            confirm_kb = {
                "inline_keyboard": [
                    [
                        {"text": "✅ Да, освободить", "callback_data": f"rel_ok:{res_id}"},
                        {"text": "❌ Отмена", "callback_data": "m:res"},
                    ]
                ]
            }
            if chat_id and message_id:
                edit_message(chat_id, message_id, confirm_txt, reply_markup=confirm_kb)
            if cq_id:
                answer_callback(cq_id, "Подтвердите освобождение стола")
        elif kind == "rel_ok" and len(parts) >= 2 and parts[1].isdigit():
            res_id = int(parts[1])
            _release_reservation_via_api(res_id)
            res_txt = fetch_reservations_summary()
            back_kb = {"inline_keyboard": [[{"text": "⬅️ В меню", "callback_data": "m:home"}]]}
            if chat_id and message_id:
                edit_message(chat_id, message_id, res_txt, reply_markup=back_kb)
            if cq_id:
                answer_callback(cq_id, f"Столик по брони #{res_id} освобождён")
    except Exception as exc:
        if cq_id:
            answer_callback(cq_id, f"Ошибка: {exc}")


def main() -> None:
    if not BOT_TOKEN:
        print("Error: set TELEGRAM_BOT_TOKEN environment variable.")
        return
    if not STAFF_API_TOKEN:
        print("Error: set STAFF_API_TOKEN environment variable.")
        return
    if not ALLOWED_USER_IDS:
        print("Error: set TELEGRAM_ALLOWED_USER_IDS (comma-separated Telegram user IDs).")
        return

    print("Taverna 24/7 availability bot started...")
    try:
        tg_request("deleteWebhook", {"drop_pending_updates": "false"})
    except Exception as _wh_err:
        print("Webhook clear notice:", _wh_err)
    offset = 0
    while True:
        try:
            res = tg_request("getUpdates", {"offset": offset, "timeout": 25})
            if res.get("ok"):
              for upd in res.get("result", []):
                  offset = int(upd["update_id"]) + 1
                  if upd.get("callback_query"):
                      try:
                          handle_callback(upd["callback_query"])
                      except Exception as e:
                          print("Callback error:", e)
                      continue
                  message = upd.get("message") or upd.get("edited_message")
                  if message:
                      try:
                          handle_message(message)
                      except Exception as e:
                          chat_id = (message.get("chat") or {}).get("id")
                          if chat_id is not None:
                              send_message(chat_id, f"Ошибка при обращении к серверу: {e}")
        except urllib.error.URLError as e:
            print("Network error in bot polling:", e)
            time.sleep(3)
        except Exception as e:
            print("Unexpected error in bot loop:", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
