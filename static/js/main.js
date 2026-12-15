
let _orderSubmissionInFlight = false;
let _reservationSubmissionInFlight = false;
const MAX_CART_ITEM_QUANTITY = 20;

function createRequestKey() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID();
    if (window.crypto?.getRandomValues) {
        const bytes = window.crypto.getRandomValues(new Uint8Array(24));
        return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
    }
    return `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}

function getRequestKey(storageKey) {
    try {
        const existing = window.sessionStorage.getItem(storageKey);
        if (existing) return existing;
        const generated = createRequestKey();
        window.sessionStorage.setItem(storageKey, generated);
        return generated;
    } catch (error) {
        return createRequestKey();
    }
}

function rotateRequestKey(storageKey) {
    try {
        window.sessionStorage.removeItem(storageKey);
    } catch (error) {
        // Continue with an in-memory key when storage is unavailable.
    }
    return getRequestKey(storageKey);
}

let _checkoutRequestKey = getRequestKey('taverna_checkout_request_key');
let _reservationRequestKey = getRequestKey('taverna_reservation_request_key');

function openPartnerWithCart(event, baseUrl) {
    try {
        if (typeof copyCartToClipboard === 'function') {
            copyCartToClipboard();
        }
        if (Array.isArray(typeof cart !== 'undefined' ? cart : null) && cart.length > 0 && baseUrl) {
            const summary = cart.map(i => `${i.qty}x ${i.name}`).join(', ');
            const sep = baseUrl.includes('?') ? '&' : '?';
            const targetUrl = `${baseUrl}${sep}taverna_cart=${encodeURIComponent(summary)}`;
            if (event) event.preventDefault();
            window.open(targetUrl, '_blank', 'noopener,noreferrer');
            return false;
        }
    } catch (_) {}
    return true;
}


function yamasGetLang() {
    const htmlLang = (document.documentElement && document.documentElement.lang || '').toLowerCase();
    if (['de', 'en', 'ru'].includes(htmlLang)) return htmlLang;
    const saved = (window.sessionStorage && sessionStorage.getItem('yamas_lang')) || (window.localStorage && localStorage.getItem('yamas_lang')) || '';
    if (['de', 'en', 'ru'].includes(saved.toLowerCase())) return saved.toLowerCase();
    return 'de';
}
function yamasT(deText, enText, ruText) {
    const l = yamasGetLang();
    if (l === 'ru') return ruText;
    if (l === 'en') return enText;
    return deText;
}


const __tavernaMemStorage = {};
function tavernaStorageGet(key) {
    try {
        if (window.localStorage) return window.tavernaStorageGet(key);
    } catch (e) {}
    return Object.prototype.hasOwnProperty.call(__tavernaMemStorage, key) ? __tavernaMemStorage[key] : null;
}
function tavernaStorageSet(key, val) {
    try {
        if (window.localStorage) {
            window.tavernaStorageSet(key, val);
            return true;
        }
    } catch (e) {}
    __tavernaMemStorage[key] = String(val);
    return false;
}

let cart = [];

window.__tavernaAlbumAdultConfirmed = false;
window.__tavernaAlbumAdultNames = new Set();

function getAlbumComboState() {
    const items = Array.isArray(cart) ? cart : [];
    const distinctCount = new Set(items.map(item => item.id ?? item.name)).size;
    const hasAdultItem = items.some(item => window.__tavernaAlbumAdultNames.has(item.name));
    const active = distinctCount >= 6 &&
        (!hasAdultItem || window.__tavernaAlbumAdultConfirmed === true);
    return { active, distinctCount: Math.min(distinctCount, 6), hasAdultItem };
}

function getAlbumDiscountRate() {
    return getAlbumComboState().active ? 0.12 : 0.10;
}

function updateAlbumComboStatus() {
    const status = document.getElementById('albumComboStatus');
    if (!status) return;
    const combo = getAlbumComboState();
    const progress = status.querySelector('.album-combo-progress');
    if (progress) progress.textContent = `${combo.distinctCount} / 6`;
    status.classList.toggle('is-active', combo.active);
}

function albumAddDish(event, name, priceStr, itemId, isAdult) {
    event?.stopPropagation();
    if (isAdult === true) {
        window.__tavernaAlbumAdultNames.add(name);
        if (window.__tavernaAlbumAdultConfirmed !== true) {
            const confirmed = window.confirm(yamasT(
                'Bitte bestätige: Du bist mindestens 18 Jahre alt.',
                'Please confirm: you are at least 18 years old.',
                'Подтверди, что тебе уже исполнилось 18 лет.'
            ));
            if (!confirmed) return;
            window.__tavernaAlbumAdultConfirmed = true;
        }
    }
    changeDishQty(name, priceStr, 1, itemId);
    updateAlbumComboStatus();
}

function cartItemMatches(item, name, price, itemId) {
    if (!item) return false;
    if (itemId !== null) {
        return Number.isInteger(Number(item.id)) && Number(item.id) === itemId;
    }
    return (item.id === null || item.id === undefined)
        && item.name === name
        && Number(item.price) === price;
}

function cartQtyKey(item) {
    const id = Number(item && item.id);
    return Number.isInteger(id) && id > 0 ? `id:${id}` : `name:${item && item.name}`;
}

function addToCart(name, priceStr, itemId = null) {
    let price = parseFloat(String(priceStr).replace('€', '').replace(',', '.').trim());
    if (Number.isNaN(price)) price = 0;
    const parsedId = itemId !== null && itemId !== '' && Number.isInteger(Number(itemId)) && Number(itemId) > 0
        ? Number(itemId)
        : null;
    let existing = cart.find(i => cartItemMatches(i, name, price, parsedId));
    if (existing) {
        existing.qty += 1;
        if (existing.id == null && parsedId != null) existing.id = parsedId;
    } else {
        cart.push({ id: parsedId, name, price, qty: 1 });
    }
    updateCartUI();
}

function addToCartFromBack(id) {
    let name = document.getElementById(`back-name-${id}`).value;
    let priceStr = document.getElementById(`back-price-${id}`).value;
    addToCart(name, priceStr);
}

function updateCartUI() {
    let totalQty = cart.reduce((sum, i) => sum + i.qty, 0);
    let totalPrice = cart.reduce((sum, i) => sum + (i.price * i.qty), 0);

    document.getElementById('floatingCartCount').innerText = totalQty;
    document.getElementById('floatingCartSum').innerText = totalPrice.toFixed(2) + ' €';
    document.getElementById('cartTotalPrice').innerText = totalPrice.toFixed(2) + ' €';

    let list = document.getElementById('cartItemsList');
    if (cart.length === 0) {
        list.innerHTML = 'Добавьте блюда для заказа';
    } else {
        list.innerHTML = cart.map((i, idx) => `
            <div class="d-flex justify-content-between align-items-center gap-2 mb-2">
                <span class="text-break">${i.name} (x${i.qty})</span>
                <div class="d-flex align-items-center gap-2 flex-shrink-0">
                    <strong>${(i.price * i.qty).toFixed(2)} €</strong>
                    <span class="cart-row-actions">
                    <button type="button" class="cart-dec-btn" title="Уменьшить количество" onclick="event.stopPropagation(); changeCartItemQty(${idx}, -1);">−</button>
                    <button type="button" class="cart-inc-btn" title="Увеличить количество" ${i.qty >= MAX_CART_ITEM_QUANTITY ? 'disabled' : ''} onclick="event.stopPropagation(); changeCartItemQty(${idx}, 1);">+</button>
                        <button type="button" class="cart-del-btn" title="Удалить блюдо" onclick="event.stopPropagation(); if (typeof removeCartItem === 'function') removeCartItem(${idx}, true);">×</button>
                    </span>
                </div>
            </div>
        `).join('');
    }
}

function copyCartToClipboard() {
    try {
        const lines = (typeof cart !== 'undefined' && Array.isArray(cart) ? cart : []).map(
            i => `${i.name} x${i.qty} (${(i.price * i.qty).toFixed(2)} €)`
        );
        const text = lines.length ? lines.join('\n') : 'Taverna Yamas Bestellung';
        if (navigator && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
            navigator.clipboard.writeText(text).catch(() => {});
        }
    } catch (e) {}
}

function syncName(id) {
    let val = document.getElementById(`front-name-${id}`).value;
    document.getElementById(`back-name-${id}`).value = val;
}

function syncFrontName(id) {
    let val = document.getElementById(`back-name-${id}`).value;
    document.getElementById(`front-name-${id}`).value = val;
}

function syncPrice(id) {
    let val = document.getElementById(`back-price-${id}`).value;
    document.getElementById(`front-price-${id}`).innerText = val;
}

function flipCard(event, cardElement) {
    cardElement.classList.toggle('flipped');
}

function toggleHeroFit() {
    let hero = document.getElementById('heroHeader');
    if (hero.style.backgroundSize === 'contain') {
        hero.style.backgroundSize = 'cover';
    } else {
        hero.style.backgroundSize = 'contain';
    }
}

function updateHeroBg(event) {
    let file = event.target.files[0];
    if (file) {
        let reader = new FileReader();
        reader.onload = function(e) {
            document.getElementById('heroHeader').style.backgroundImage = `url('${e.target.result}')`;
        }
        reader.readAsDataURL(file);
    }
}

let blockCounter = 0;

function addMovableBlock() {
    blockCounter++;
    let area = document.getElementById('customDescriptionArea');
    
    let blockDiv = document.createElement('div');
    blockDiv.className = 'movable-block p-3 bg-light rounded-4 shadow-sm border mb-3 position-relative';
    blockDiv.id = `block-${blockCounter}`;
    blockDiv.style.cursor = 'move';
    
    blockDiv.innerHTML = `
        <div class="d-flex justify-content-between align-items-center mb-2">
            <span class="fw-bold text-primary small"><i class="fas fa-arrows-alt me-1"></i> Блок описания</span>
            <div class="d-flex gap-1">
                <button class="btn btn-sm btn-success fw-bold px-2 py-0" onclick="saveBlock(${blockCounter})" title="${yamasT('Block speichern', 'Save block', 'Сохранить блок')}"><i class="fas fa-check me-1"></i> Сохранить</button>
                <button class="btn btn-sm btn-outline-danger py-0 px-2" onclick="this.closest('.movable-block').remove()"><i class="fas fa-times"></i></button>
            </div>
        </div>
        <div class="clearfix">
            <img src="" class="block-preview-img float-start me-3 mb-2 rounded border" style="max-width: 150px; display: none;" alt="Preview">
            <textarea class="form-control mb-2" rows="3" placeholder="${yamasT('Beschreibungstext eingeben...', 'Enter description text...', 'Введите текст описания...')}"></textarea>
            <input type="file" class="form-control form-control-sm block-file-input" accept="image/*" onchange="previewBlockImage(event, ${blockCounter})">
        </div>
    `;
    
    makeElementDraggable(blockDiv);
    area.appendChild(blockDiv);
}

function previewBlockImage(event, id) {
    let file = event.target.files[0];
    if (file) {
        let reader = new FileReader();
        reader.onload = function(e) {
            let block = document.getElementById(`block-${id}`);
            let img = block.querySelector('.block-preview-img');
            img.src = e.target.result;
            img.style.display = 'block';
        }
        reader.readAsDataURL(file);
    }
}

function saveBlock(id) {
    let block = document.getElementById(`block-${id}`);
    let textarea = block.querySelector('textarea');
    let img = block.querySelector('.block-preview-img');
    
    let savedContainer = document.getElementById('savedBlocksContainer');
    let savedCard = document.createElement('div');
    savedCard.className = 'p-3 bg-white rounded-4 shadow-sm border mb-3 clearfix position-relative';
    
    let imgSrc = img.style.display !== 'none' ? img.src : '';
    let textVal = textarea.value;
    
    savedCard.innerHTML = `
        <button class="position-absolute top-0 end-0 m-2 btn btn-sm btn-outline-danger border-0" onclick="this.closest('div').remove()"><i class="fas fa-times"></i></button>
        ${imgSrc ? `<img src="${imgSrc}" class="float-start me-3 mb-2 rounded shadow-sm" style="max-width: 180px; object-fit: cover;" alt="Photo">` : ''}
        <p class="text-muted lh-lg mb-0" style="white-space: pre-wrap;">${textVal}</p>
    `;
    
    savedContainer.appendChild(savedCard);
    block.remove();

    if (textVal.trim() || imgSrc) {
        const csrfMeta = document.querySelector('meta[name="csrf-token"]');
        const headers = { 'Content-Type': 'application/json' };
        if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;

        fetch('/api/content-blocks', {
            method: 'POST',
            headers,
            body: JSON.stringify({
                text: textVal.trim(),
                image_url: imgSrc || null,
                position: savedContainer.children.length
            })
        }).catch(() => {});
    }
}

function makeElementDraggable(elmnt) {
    let pos1 = 0, pos2 = 0, pos3 = 0, pos4 = 0;
    elmnt.onmousedown = dragMouseDown;

    function dragMouseDown(e) {
        if (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON' || e.target.closest('button')) {
            return;
        }
        e.preventDefault();
        pos3 = e.clientX;
        pos4 = e.clientY;
        document.onmouseup = closeDragElement;
        document.onmousemove = elementDrag;
    }

    function elementDrag(e) {
        e.preventDefault();
        pos1 = pos3 - e.clientX;
        pos2 = pos4 - e.clientY;
        pos3 = e.clientX;
        pos4 = e.clientY;
        elmnt.style.top = (elmnt.offsetTop - pos2) + "px";
        elmnt.style.left = (elmnt.offsetLeft - pos1) + "px";
        elmnt.style.position = 'relative';
    }

    function closeDragElement() {
        document.onmouseup = null;
        document.onmousemove = null;
    }
}

function saveTableSeats() {
    let indoor = document.getElementById('inputIndoorFree').value;
    let terrace = document.getElementById('inputTerraceFree').value;
    let text = `Innen: ${indoor} frei | Terrasse: ${terrace} frei`;
    const badge = document.getElementById('tablesBadgeText');
    const summary = document.getElementById('modalTablesInfoText');
    if (badge) badge.innerText = text;
    if (summary) summary.innerText = `Taverna-Hauptsaal: ${indoor} frei. Terrasse: ${terrace} frei.`;
    

    modal.hide();
}

function toggleTheme() {
    let body = document.body;
    let icon = document.getElementById('themeIcon');
    if (body.getAttribute('data-theme') === 'light') {
        body.setAttribute('data-theme', 'dark');
        body.classList.add('bg-dark', 'text-white');
        icon.className = 'fas fa-lightbulb text-warning';
    } else {
        body.setAttribute('data-theme', 'light');
        body.classList.remove('bg-dark', 'text-white');
        icon.className = 'fas fa-lightbulb text-secondary';
    }
}

function getVenueLocalDateTime() {
    const timeZone = window.TAVERNA_TIMEZONE || 'Europe/Berlin';
    const parts = new Intl.DateTimeFormat('en-GB', {
        timeZone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23'
    }).formatToParts(new Date()).reduce((result, part) => {
        if (part.type !== 'literal') result[part.type] = part.value;
        return result;
    }, {});
    return {
        date: `${parts.year}-${parts.month}-${parts.day}`,
        minutes: Number(parts.hour) * 60 + Number(parts.minute)
    };
}

function getReservationTimeSlots(dateValue) {
    if (!dateValue) return [];
    const day = new Date(`${dateValue}T00:00:00Z`).getUTCDay();
    const mondayIndex = (day + 6) % 7;
    const intervals = (window.TAVERNA_RESERVATION_HOURS || {})[String(mondayIndex)] || [];
    const duration = Number(window.TAVERNA_RESERVATION_DURATION_MINUTES) || 60;
    const now = getVenueLocalDateTime();
    if (dateValue < now.date) return [];
    const slots = [];

    intervals.forEach(({ open, close }) => {
        const [openHour, openMinute] = open.split(':').map(Number);
        const [closeHour, closeMinute] = close.split(':').map(Number);
        const openAt = openHour * 60 + openMinute;
        const closeAt = closeHour * 60 + closeMinute;
        for (let time = openAt; time + duration <= closeAt; time += 15) {
            if (dateValue === now.date && time <= now.minutes) continue;
            slots.push(`${String(Math.floor(time / 60)).padStart(2, '0')}:${String(time % 60).padStart(2, '0')}`);
        }
    });
    return slots;
}

function updateReservationTimeOptions() {
    const dateEl = document.getElementById('resDate');
    const timeEl = document.getElementById('resTime');
    if (!dateEl || !timeEl) return [];

    const messageEl = document.getElementById('reservationHoursMessage');
    const submitBtn = dateEl.form?.querySelector('button[type="submit"]');
    const dateValue = dateEl.value;
    const selectedValue = timeEl.value;
    dateEl.min = getVenueLocalDateTime().date;
    const slots = getReservationTimeSlots(dateValue);
    const language = window.TAVERNA_LANGUAGE || 'de';
    const text = (de, en, ru) => language === 'ru' ? ru : language === 'en' ? en : de;
    const placeholder = document.createElement('option');
    placeholder.value = '';
    placeholder.disabled = true;
    placeholder.selected = true;

    if (!dateValue) {
        placeholder.textContent = text('Bitte zuerst ein Datum wählen', 'Select a date first', 'Сначала выберите дату');
    } else if (!slots.length) {
        placeholder.textContent = text('Keine Reservierungszeiten verfügbar', 'No reservation times available', 'Нет доступного времени для брони');
    } else {
        placeholder.textContent = text('Uhrzeit auswählen', 'Select a time', 'Выберите время');
    }

    timeEl.replaceChildren(placeholder);
    slots.forEach((slot) => {
        const option = document.createElement('option');
        option.value = slot;
        option.textContent = slot;
        timeEl.appendChild(option);
    });
    timeEl.disabled = slots.length === 0;
    if (selectedValue && slots.includes(selectedValue)) timeEl.value = selectedValue;
    if (submitBtn) submitBtn.disabled = slots.length === 0;

    if (messageEl) {
        messageEl.textContent = !dateValue
            ? text('Wählen Sie ein Datum, um verfügbare Zeiten anzuzeigen.', 'Choose a date to see available times.', 'Выберите дату, чтобы увидеть доступное время.')
            : slots.length
                ? text(
                    `Die Reservierung muss innerhalb der Öffnungszeiten enden (Dauer: ${window.TAVERNA_RESERVATION_DURATION_MINUTES} Min.).`,
                    `The reservation must fit within opening hours (duration: ${window.TAVERNA_RESERVATION_DURATION_MINUTES} min).`,
                    `Бронь должна укладываться в часы работы (длительность: ${window.TAVERNA_RESERVATION_DURATION_MINUTES} мин.).`
                )
                : text('An diesem Tag sind keine Reservierungszeiten verfügbar.', 'No reservation times are available on this date.', 'На эту дату нет доступного времени для брони.');
    }
    return slots;
}

function initReservationTimePicker() {
    const dateEl = document.getElementById('resDate');
    if (!dateEl) return;
    dateEl.min = getVenueLocalDateTime().date;
    dateEl.addEventListener('change', updateReservationTimeOptions);
    updateReservationTimeOptions();
    window.setInterval(updateReservationTimeOptions, 60000);
}

const reservationZoneSchema = {
    indoor: {
        title: 'Внутри',
        is_bookable: true,
        resources: Array.from({ length: 3 }, (_, i) => ({
            id: i + 1,
            label: `Стол ${i + 1} • 4 места`,
            short: `Стол ${i + 1}`,
            seats: 4,
            is_bookable: true
        })),
        capacity: 12
    },
    indoor_extra: {
        title: 'Дополнительные места',
        is_bookable: false,
        resources: Array.from({ length: 5 }, (_, i) => ({
            id: 201 + i,
            label: `Доп. место ${i + 1}`,
            short: `D${i + 1}`,
            is_bookable: false
        })),
        capacity: 5
    },
    arcade: {
        title: 'Игровые автоматы',
        is_bookable: false,
        resources: Array.from({ length: 4 }, (_, i) => ({
            id: 301 + i,
            label: `Место у автомата ${i + 1}`,
            short: `A${i + 1}`,
            is_bookable: false
        })),
        capacity: 4
    },
    upper_arcade: {
        title: 'Верхний отсек',
        is_bookable: false,
        resources: [{
            id: 501,
            label: 'Стол верхнего отсека • до 3 мест',
            short: 'Верхний стол',
            seats: 3,
            is_bookable: false
        }],
        capacity: 3
    },
    bar: {
        title: 'Барная стойка',
        is_bookable: false,
        resources: Array.from({ length: 3 }, (_, i) => ({
            id: 401 + i,
            label: `Барный стул ${i + 1}`,
            short: `B${i + 1}`,
            is_bookable: false
        })),
        capacity: 3
    },
    bar_hall: {
        title: 'Бар зал',
        is_bookable: false,
        resources: Array.from({ length: 4 }, (_, i) => ({
            id: 601 + i,
            label: `Место в барном зале ${i + 1}`,
            short: `BH${i + 1}`,
            is_bookable: false
        })),
        capacity: 4
    },
    terrace: {
        title: 'Терраса',
        is_bookable: true,
        resources: Array.from({ length: 6 }, (_, i) => ({
            id: i + 1,
            label: `Стол ${i + 1} • 4 места`,
            short: `Стол ${i + 1}`,
            seats: 4,
            is_bookable: true
        })),
        capacity: 24
    }
};

let reservationAvailability = null;
let reservationAvailabilityRequest = 0;

function getSelectedReservationResource() {
    return document.getElementById('resTable')?.value || 'auto';
}

function setSelectedReservationResource(value) {
    const select = document.getElementById('resTable');
    if (!select) return;
    let option = Array.from(select.options).find((item) => item.value === String(value));
    if (!option) {
        option = document.createElement('option');
        option.value = String(value);
        select.appendChild(option);
    }
    option.textContent = value === 'auto' ? 'Любое свободное место' : `Место ${value}`;
    select.value = String(value);
}

async function fetchReservationAvailability() {
    const dateEl = document.getElementById('resDate');
    const timeEl = document.getElementById('resTime');
    const zoneEl = document.getElementById('resZone');
    const statusEl = document.getElementById('reservationOccupancyStatus');
    if (!dateEl || !timeEl || !zoneEl) return;

    if (!dateEl.value || !timeEl.value) {
        reservationAvailability = null;
        renderReservationScheme();
        if (statusEl) statusEl.textContent = 'Выберите дату и время, чтобы увидеть занятость.';
        return;
    }

    const requestId = ++reservationAvailabilityRequest;
    if (statusEl) statusEl.textContent = 'Проверяем занятость…';
    try {
        const params = new URLSearchParams({ date: dateEl.value, time: timeEl.value });
        const response = await fetch(`/api/reservations/availability?${params.toString()}`, {
            headers: { 'Accept': 'application/json' },
            credentials: 'same-origin'
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error('availability unavailable');
        if (requestId !== reservationAvailabilityRequest) return;
        reservationAvailability = data;
        renderReservationScheme();
        if (statusEl) {
            const zone = reservationAvailability.zones?.[zoneEl.value];
            statusEl.textContent = zone
                ? `${zone.free} свободно из ${reservationZoneSchema[zoneEl.value].resources.length} позиций. Время Europe/Berlin.`
                : 'Данные занятости обновлены.';
        }
    } catch (error) {
        if (requestId !== reservationAvailabilityRequest) return;
        reservationAvailability = null;
        renderReservationScheme();
        if (statusEl) statusEl.textContent = 'Не удалось загрузить занятость. Повторите попытку.';
    }
}

function renderReservationScheme() {
    const zoneEl = document.getElementById('resZone');
    const schemeEl = document.getElementById('reservationScheme');
    const listEl = document.getElementById('reservationSeatList');
    if (!zoneEl || !schemeEl || !listEl) return;
    const winterNotice = document.getElementById('terraceWinterNotice');
    if (winterNotice) winterNotice.classList.toggle('d-none', zoneEl.value !== 'terrace');

    const zone = zoneEl.value;
    const schema = reservationZoneSchema[zone] || reservationZoneSchema.indoor;
    const busyRecords = reservationAvailability?.zones?.[zone]?.busy_tables || [];
    const busyMap = new Map(busyRecords.map((record) => [Number(record.table_number), record]));
    const selectedValue = getSelectedReservationResource();

    schemeEl.replaceChildren();
    listEl.replaceChildren();
    const layout = document.createElement('div');
    layout.className = 'reservation-zone-layout';

    const language = window.TAVERNA_LANGUAGE || 'de';
    const text = (de, en, ru) => language === 'ru' ? ru : language === 'en' ? en : de;

    const createResourceButton = (resource, chip = false) => {
        const id = Number(resource.id);
        if (resource.is_bookable === false) {
            const unavailable = document.createElement('button');
            unavailable.type = 'button';
            unavailable.disabled = true;
            unavailable.className = chip ? 'reservation-seat-chip occupied' : 'reservation-resource occupied';
            unavailable.textContent = chip
                ? `${resource.label} • Nur vor Ort`
                : resource.short;
            unavailable.title = 'Keine Online-Reservierung';
            unavailable.setAttribute('aria-label', 'Keine Online-Reservierung');
            return unavailable;
        }
        const busy = busyMap.get(id);
        const isSelected = selectedValue !== 'auto' && String(selectedValue) === String(id);
        const button = document.createElement('button');
        button.type = 'button';
        button.className = chip
            ? `reservation-seat-chip ${busy ? 'occupied' : isSelected ? 'selected' : ''}`
            : `reservation-resource ${busy ? 'occupied' : isSelected ? 'selected' : 'free'}`;
        button.dataset.resourceId = String(id);

        if (busy) {
            button.disabled = true;
            button.title = text(
                `Занято с ${busy.booked_from || '?'} до ${busy.free_from || '?'}`,
                `Occupied from ${busy.booked_from || '?'} until ${busy.free_from || '?'}`,
                `Занято с ${busy.booked_from || '?'} до ${busy.free_from || '?'}`
            );
            button.setAttribute('aria-label', button.title);
            if (chip) {
                button.textContent = busy.booked_from
                    ? `${resource.label} • ${busy.booked_from}–${busy.free_from}`
                    : resource.label;
            } else {
                button.innerHTML = `<strong>${resource.short}</strong><small>${busy.booked_from || ''}–${busy.free_from || ''}</small>`;
            }
        } else {
            button.setAttribute('aria-label', resource.label);
            if (chip) {
                button.textContent = isSelected ? `✓ ${resource.label}` : resource.label;
            } else {
                button.innerHTML = `<strong>${resource.short}</strong>`;
            }
            button.addEventListener('click', () => {
                setSelectedReservationResource(id);
                renderReservationScheme();
            });
        }
        return button;
    };

    layout.className = 'reservation-zone-layout reservation-floor-layout';
    const floor = document.createElement('div');
    floor.className = 'reservation-floorplan';
    floor.setAttribute('aria-label', text('Схема рассадки Taverna Yamas', 'Taverna Yamas seating plan', 'Схема рассадки Taverna Yamas'));

    const busyMapForZone = (zoneName) => {
        const records = reservationAvailability?.zones?.[zoneName]?.busy_tables || [];
        return new Map(records.map((record) => [Number(record.table_number), record]));
    };

    const makeMapResource = (resource, zoneName, className, labelHtml) => {
        const busy = busyMapForZone(zoneName).get(Number(resource.id));
        if (resource.is_bookable === false) {
            const unavailable = document.createElement('button');
            unavailable.type = 'button';
            unavailable.disabled = true;
            unavailable.className = `reservation-resource plan-not-bookable ${className}`;
            unavailable.textContent = 'Nur vor Ort';
            unavailable.title = 'Keine Online-Reservierung';
            unavailable.setAttribute('aria-label', 'Keine Online-Reservierung');
            return unavailable;
        }
        const isSelected = zoneName === zone && selectedValue !== 'auto'
            && String(selectedValue) === String(resource.id);
        const button = document.createElement('button');
        button.type = 'button';
        button.className = `reservation-resource ${busy ? 'occupied' : isSelected ? 'selected' : 'free'} ${className}`;
        button.dataset.resourceId = String(resource.id);
        if (busy) {
            button.disabled = true;
            const title = text(
                `Занято с ${busy.booked_from || '?'} до ${busy.free_from || '?'}`,
                `Occupied from ${busy.booked_from || '?'} until ${busy.free_from || '?'}`,
                `Занято с ${busy.booked_from || '?'} до ${busy.free_from || '?'}`
            );
            button.title = title;
            button.setAttribute('aria-label', title);
            button.innerHTML = `${labelHtml}<small>${busy.booked_from || ''}–${busy.free_from || ''}</small>`;
        } else {
            button.setAttribute('aria-label', resource.label);
            button.innerHTML = labelHtml;
            button.addEventListener('click', (event) => {
                event.stopPropagation();
                zoneEl.value = zoneName;
                setSelectedReservationResource(resource.id);
                renderReservationScheme();
                fetchReservationAvailability();
            });
        }
        return button;
    };

    const addZoneClick = (element, zoneName) => {
        const activeZone = (zone === 'bar_hall' && zoneName === 'bar') || zone === zoneName;
        element.classList.toggle('is-active', activeZone);
        if (zoneName === 'bar' || zoneName === 'bar_hall') {
            element.classList.add('plan-bar-not-bookable');
            element.setAttribute('aria-disabled', 'true');
            element.title = 'Бронирование бара недоступно';
            return element;
        }
        element.addEventListener('click', () => {
            zoneEl.value = zoneName;
            setSelectedReservationResource('auto');
            renderReservationScheme();
            fetchReservationAvailability();
        });
        return element;
    };

    floor.innerHTML = `
        <div class="plan-wall wall-top-left"></div>
        <div class="plan-wall wall-top-right"></div>
        <div class="plan-wall wall-hall-bottom"></div>
        <div class="plan-wall wall-center"></div>
        <div class="plan-wall wall-bar-divider"></div>
    `;

    const toiletM = document.createElement('div');
    toiletM.className = 'plan-toilet';
    toiletM.style.left = '67%';
    toiletM.style.top = '1.8%';
    toiletM.textContent = 'ТУАЛЕТ M';

    const toiletW = document.createElement('div');
    toiletW.className = 'plan-toilet';
    toiletW.style.left = '77%';
    toiletW.style.top = '1.8%';
    toiletW.textContent = 'ТУАЛЕТ Ж';

    const upperArcade = addZoneClick(document.createElement('div'), 'upper_arcade');
    upperArcade.className = 'plan-zone plan-upper-arcade';
    upperArcade.innerHTML = '<strong>Keine Online-Reservierung</strong>';
    upperArcade.classList.add('plan-not-bookable');

    const hallArcade = addZoneClick(document.createElement('div'), 'arcade');
    hallArcade.className = 'plan-zone plan-hall-arcade';
    hallArcade.innerHTML = '<strong>Keine Online-Reservierung</strong>';
    hallArcade.classList.add('plan-not-bookable');

    const indoor = addZoneClick(document.createElement('div'), 'indoor');
    indoor.className = 'plan-zone plan-hall';
    indoor.innerHTML = '';
    reservationZoneSchema.indoor.resources.forEach((resource, index) => {
        const table = makeMapResource(resource, 'indoor', 'plan-table plan-hall-table', `<strong>Стол ${resource.id}</strong><small>4 Plätze</small>`);
        table.dataset.tableIndex = String(index);
        indoor.appendChild(table);
    });

    const kitchen = document.createElement('div');
    kitchen.className = 'plan-kitchen';
    kitchen.innerHTML = '<small>Nur Personal</small>';

    const bar = addZoneClick(document.createElement('div'), 'bar');
    bar.className = 'plan-zone plan-bar';
    bar.innerHTML = '<strong>Keine Online-Reservierung</strong>';
    bar.classList.add('plan-not-bookable');

    const extra = addZoneClick(document.createElement('div'), 'indoor_extra');
    extra.className = 'plan-zone plan-extra';
    extra.innerHTML = '';

    const terrace = addZoneClick(document.createElement('div'), 'terrace');
    terrace.className = 'plan-zone plan-terrace';
    terrace.innerHTML = '';
    reservationZoneSchema.terrace.resources.forEach((resource, index) => {
        const table = makeMapResource(resource, 'terrace', 'plan-table plan-terrace-table', `<strong>Table T${resource.id}</strong><small>Frei</small>`);
        const row = Math.floor(index / 3);
        const column = index % 3;
        table.style.left = `${7 + column * 18}%`;
        table.style.top = row === 0 ? '47%' : 'auto';
        table.style.bottom = row === 1 ? '-3%' : 'auto';
        terrace.appendChild(table);
    });

    const entranceLeft = document.createElement('div');
    entranceLeft.className = 'plan-entrance plan-entrance-left';
    entranceLeft.textContent = 'ВХОД';
    const entranceRight = document.createElement('div');
    entranceRight.className = 'plan-entrance plan-entrance-right';
    entranceRight.textContent = 'ВХОД';
    const garden = document.createElement('div');
    garden.className = 'plan-garden';
    garden.textContent = 'Gehweg / Fußgängerbereich';

    floor.append(toiletM, toiletW, upperArcade, hallArcade, indoor, kitchen, bar, extra, terrace, entranceLeft, entranceRight, garden);
    layout.appendChild(floor);

    schemeEl.appendChild(layout);
    schema.resources.forEach((resource) => listEl.appendChild(createResourceButton(resource, true)));

    if (selectedValue !== 'auto') {
        const selectedBusy = busyMap.get(Number(selectedValue));
        if (selectedBusy) setSelectedReservationResource('auto');
    }
}

function initReservationScheme() {
    const dateEl = document.getElementById('resDate');
    const timeEl = document.getElementById('resTime');
    const zoneEl = document.getElementById('resZone');
    if (!dateEl || !timeEl || !zoneEl) return;
    const winterNotice = document.getElementById('terraceWinterNotice');

    const updateWinterNotice = () => {
        if (winterNotice) {
            winterNotice.classList.toggle('d-none', zoneEl.value !== 'terrace');
        }
    };
    updateWinterNotice();

    document.querySelectorAll('[data-zone-option]').forEach((button) => {
        button.addEventListener('click', () => {
            const zoneName = button.dataset.zoneOption;
            zoneEl.value = zoneName;
            document.querySelectorAll('[data-zone-option]').forEach((item) => {
                const active = item === button;
                item.classList.toggle('active', active);
                item.setAttribute('aria-checked', active ? 'true' : 'false');
            });
            setSelectedReservationResource('auto');
            renderReservationScheme();
            fetchReservationAvailability();
            updateWinterNotice();
        });
    });

    zoneEl.addEventListener('change', () => {
        setSelectedReservationResource('auto');
        renderReservationScheme();
        fetchReservationAvailability();
    });
    dateEl.addEventListener('change', () => {
        setSelectedReservationResource('auto');
        window.setTimeout(fetchReservationAvailability, 50);
    });
    timeEl.addEventListener('change', () => {
        setSelectedReservationResource('auto');
        fetchReservationAvailability();
    });
    setSelectedReservationResource('auto');
    renderReservationScheme();
}

async function reserveTable(event) {
    if (event) event.preventDefault();
    if (_reservationSubmissionInFlight) return;
    const form = event && event.target && event.target.tagName === 'FORM'
        ? event.target
        : document.querySelector('#tablesModal form');
    const dateVal = form?.querySelector('#resDate, input[type="date"], input[name="date"]')?.value || '';
    const timeVal = form?.querySelector('#resTime, input[type="time"], input[name="time"]')?.value || '';
    const guestsVal = form?.querySelector('#resPersons, input[type="number"], input[name="guests"], input[name="persons"]')?.value || '2';
    const zoneVal = form?.querySelector('#resZone, select[name="zone"]')?.value || 'indoor';
    const tableVal = form?.querySelector('#resTable, select[name="table_number"]')?.value || 'auto';
    const feedbackEl = document.getElementById('reserveFeedback');
    if (feedbackEl) feedbackEl.textContent = '';
    const availableTimes = updateReservationTimeOptions();
    if (!availableTimes.includes(timeVal)) {
        const msg = yamasT(
            'Bitte wählen Sie eine Uhrzeit innerhalb der Öffnungszeiten.',
            'Please select a time within opening hours.',
            'Выберите время в пределах часов работы.'
        );
        if (feedbackEl) feedbackEl.textContent = msg;
        alert(msg);
        return;
    }

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;
    const submitButton = form?.querySelector('button[type="submit"]');
    _reservationSubmissionInFlight = true;
    if (submitButton) {
        submitButton.disabled = true;
        submitButton.setAttribute('aria-busy', 'true');
    }

    try {
        const resp = await fetch('/api/reservations', {
            method: 'POST',
            headers,
            credentials: 'same-origin',
            body: JSON.stringify({
                date: dateVal,
                time: timeVal,
                guests: Number(guestsVal) || 2,
                zone: zoneVal,
                table_number: tableVal,
                guest_email: (document.getElementById('resEmail')?.value || '').trim(),
                request_key: _reservationRequestKey
            })
        });

        const contentType = resp.headers.get('content-type') || '';
        const data = contentType.includes('application/json')
            ? await resp.json().catch(() => ({}))
            : {};

        if (!contentType.includes('application/json')) {
            const msg = 'Неожиданный ответ сервера при бронировании.';
            if (feedbackEl) feedbackEl.textContent = msg;
            alert(msg);
            return;
        }

        if (resp.status === 409) {
            const msg = data.error || 'Этот столик на выбранную дату и время уже забронирован. Выберите другой столик, дату или время.';
            if (feedbackEl) feedbackEl.textContent = msg;
            alert(msg);
            return;
        }

        if (!resp.ok || !data.id) {
            const msg = data.error || 'Не удалось оформить бронь.';
            if (feedbackEl) feedbackEl.textContent = msg;
            alert(msg);
            return;
        }

        alert(`Бронь #${data.id} подтверждена! Столик №${data.table_number ?? tableVal} (${data.zone ?? zoneVal}), ${dateVal} ${timeVal}.`);
        _reservationRequestKey = rotateRequestKey('taverna_reservation_request_key');
        const modalEl = document.getElementById('tablesModal');
        const modal = modalEl && window.bootstrap ? bootstrap.Modal.getInstance(modalEl) : null;
        if (modal) modal.hide();
    } catch (err) {
        const msg = yamasT(
            'Netzwerkfehler beim Senden der Reservierung. Bitte versuchen Sie es erneut.',
            'Network error while sending the reservation. Please try again.',
            'Ошибка сети при отправке брони. Попробуйте ещё раз.'
        );
        if (feedbackEl) feedbackEl.textContent = msg;
        alert(msg);
    } finally {
        _reservationSubmissionInFlight = false;
        if (submitButton) {
            submitButton.disabled = !availableTimes.includes(timeVal);
            submitButton.removeAttribute('aria-busy');
        }
    }
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        initReservationTimePicker();
        initReservationScheme();
    });
} else {
    initReservationTimePicker();
    initReservationScheme();
}

async function cancelBookingById(bookingIdArg) {
    const inputEl = document.getElementById('cancelBookingId');
    const id = bookingIdArg || (inputEl ? inputEl.value.trim() : '');
    if (!id) {
        alert('Введите номер брони для отмены.');
        return;
    }
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json' };
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;

    try {
        const resp = await fetch(`/api/reservations/${encodeURIComponent(id)}/cancel`, {
            method: 'POST',
            headers
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            alert(data.error || 'Не удалось отменить бронь.');
            return;
        }
        alert(data.message || `Бронь #${id} отменена.`);
        if (inputEl) inputEl.value = '';
    } catch (err) {
        alert('Ошибка сети при отмене брони.');
    }
}

function toggleMenuColumn() {
    let leftCol = document.getElementById('leftColumn');
    let menuSec = document.getElementById('menuSection');
    
    if (menuSec.classList.contains('d-none')) {
        menuSec.classList.remove('d-none');
        leftCol.classList.remove('col-lg-12');
        leftCol.classList.add('col-lg-6');
    } else {
        menuSec.classList.add('d-none');
        leftCol.classList.remove('col-lg-6');
        leftCol.classList.add('col-lg-12');
    }
}

function getFulfillmentMode() {
    const picked = document.querySelector('input[name="fulfillmentMode"]:checked');
    return picked ? picked.value : 'delivery';
}

function selectFulfillmentAndOpenCart(mode) {
    const radio = document.getElementById(mode === 'pickup' ? 'modePickup' : 'modeDelivery');
    if (radio) radio.checked = true;
    updateCartUI();
    const modalEl = document.getElementById('cartModal');
    if (modalEl && window.bootstrap) {
        bootstrap.Modal.getOrCreateInstance(modalEl).show();
    }
}

const _origUpdateCartUI = typeof updateCartUI === 'function' ? updateCartUI : null;
updateCartUI = function () {
    if (_origUpdateCartUI) _origUpdateCartUI();
    const subtotal = cart.reduce((sum, i) => sum + (i.price * i.qty), 0);
    const isPickup = getFulfillmentMode() === 'pickup';
    const discountRate = isPickup ? getAlbumDiscountRate() : 0;
    const discount = subtotal * discountRate;
    const finalSum = Math.max(0, subtotal - discount);

    const discRow = document.getElementById('pickupDiscountRow');
    const discAmt = document.getElementById('cartDiscountAmount');
    if (discRow && discAmt) {
        discRow.classList.toggle('d-none', !isPickup || subtotal <= 0);
        discAmt.innerText = `-${discount.toFixed(2)} €`;
    }
    const totalEl = document.getElementById('cartTotalPrice');
    const floatSumEl = document.getElementById('floatingCartSum');
    if (totalEl) totalEl.innerText = `${finalSum.toFixed(2)} €`;
    if (floatSumEl) floatSumEl.innerText = `${finalSum.toFixed(2)} €`;
    updateAlbumComboStatus();
};

async function completeOrderAndGenerateReceipt() {
    if (_orderSubmissionInFlight) return;
    const feedback = document.getElementById('checkoutFeedback');
    const checkoutButtons = document.querySelectorAll('#checkoutSubmitBtn');
    const showError = message => {
        if (!feedback) return;
        feedback.className = 'alert alert-danger small mt-2 mb-0';
        feedback.textContent = message;
        feedback.classList.remove('d-none');
    };
    if (!Array.isArray(cart) || cart.length === 0) {
        showError(yamasT('Der Warenkorb ist leer.', 'Your cart is empty.', 'Корзина пуста.'));
        return;
    }
    const items = cart.map(item => ({
        id: Number(item.id),
        quantity: Number(item.qty)
    }));
    if (items.some(item => !Number.isSafeInteger(item.id) || item.id < 1)) {
        showError(yamasT(
            'Einige Getränke können derzeit nicht online bestellt werden. Bitte entfernen Sie diese aus dem Warenkorb.',
            'Some bar items cannot currently be ordered online. Please remove them from your cart.',
            'Некоторые напитки пока нельзя заказать онлайн. Удалите их из корзины.'
        ));
        return;
    }
    if (items.some(item => !Number.isSafeInteger(item.quantity) || item.quantity < 1)) {
        showError(yamasT('Ungültige Menge im Warenkorb.', 'The cart contains an invalid quantity.', 'В корзине указано неверное количество.'));
        return;
    }
    const quantityById = new Map();
    items.forEach(item => quantityById.set(item.id, (quantityById.get(item.id) || 0) + item.quantity));
    if (Array.from(quantityById.values()).some(quantity => quantity > MAX_CART_ITEM_QUANTITY)) {
        showError(yamasT(
            `Maximal ${MAX_CART_ITEM_QUANTITY} Stück pro Artikel.`,
            `Maximum ${MAX_CART_ITEM_QUANTITY} units per item.`,
            `Не более ${MAX_CART_ITEM_QUANTITY} шт. одного товара.`
        ));
        return;
    }
    if (feedback) {
        feedback.textContent = '';
        feedback.classList.add('d-none');
    }
    _orderSubmissionInFlight = true;
    checkoutButtons.forEach(button => {
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
    });
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json' };
    headers['Idempotency-Key'] = _checkoutRequestKey;
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;
    try {
        const response = await fetch('/api/checkout', {
            method: 'POST',
            headers,
            credentials: 'same-origin',
            body: JSON.stringify({
                pickup: true,
                items,
                album_combo: getAlbumComboState().active,
                adult_confirmed: window.__tavernaAlbumAdultConfirmed === true
            })
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
            if (response.status === 502) _checkoutRequestKey = rotateRequestKey('taverna_checkout_request_key');
            throw new Error(payload.error || `HTTP ${response.status}`);
        }
        if (!payload.checkout_url) {
            throw new Error(yamasT(
                'Der sichere Zahlungsvorgang konnte nicht gestartet werden.',
                'Secure checkout could not be started.',
                'Не удалось начать защищённую оплату.'
            ));
        }
        _checkoutRequestKey = rotateRequestKey('taverna_checkout_request_key');
        window.location.assign(payload.checkout_url);
    } catch (error) {
        const message = error instanceof TypeError
            ? yamasT(
                'Netzwerkfehler beim Starten der Zahlung. Ihre Warenkorbpositionen bleiben erhalten.',
                'Network error while starting checkout. Your cart has been kept.',
                'Ошибка сети при оформлении. Корзина сохранена.'
            )
            : (error.message || yamasT(
                'Die Bestellung konnte nicht übermittelt werden. Bitte versuchen Sie es erneut.',
                'The order could not be submitted. Please try again.',
                'Не удалось отправить заказ. Попробуйте ещё раз.'
            ));
        showError(message);
    } finally {
        _orderSubmissionInFlight = false;
        checkoutButtons.forEach(button => {
            button.disabled = false;
            button.removeAttribute('aria-busy');
        });
    }
}

function syncDishQtyBadges() {
    if (Array.isArray(cart) && typeof _tavernaOutOfStock !== 'undefined' && Array.isArray(_tavernaOutOfStock) && _tavernaOutOfStock.length) {
        for (let i = cart.length - 1; i >= 0; i--) {
            const it = cart[i];
            if (it && ((typeof _isItemOutOfStock === 'function' && _isItemOutOfStock(it.name)) || (typeof _matchesOutOfStockText === 'function' && _matchesOutOfStockText(it.name)))) {
                cart.splice(i, 1);
            }
        }
    }
    const qtyMap = new Map();
    if (Array.isArray(cart)) {
        cart.forEach(item => {
            const key = cartQtyKey(item);
            qtyMap.set(key, (qtyMap.get(key) || 0) + item.qty);
        });
    }
    document.querySelectorAll('[data-dish-qty]').forEach(el => {
        const dishName = el.getAttribute('data-dish-qty');
        const dishId = Number(el.getAttribute('data-dish-id'));
        const key = Number.isInteger(dishId) && dishId > 0 ? `id:${dishId}` : `name:${dishName}`;
        const q = qtyMap.get(key) || 0;
        el.textContent = String(q);
        el.classList.toggle('is-empty', q === 0);
    });
}

function changeDishQty(name, priceStr, delta, itemId = null) {
    if (Number(delta) > 0 && (typeof _isItemOutOfStock === 'function' && _isItemOutOfStock(name) || typeof _matchesOutOfStockText === 'function' && _matchesOutOfStockText(name))) {
        return;
    }
    const price = parseFloat(String(priceStr).replace('€', '').replace(',', '.').trim()) || 0;
    const parsedId = Number.isInteger(Number(itemId)) && Number(itemId) > 0 ? Number(itemId) : null;
    const idx = cart.findIndex(i => cartItemMatches(i, name, price, parsedId));
    if (delta > 0) {
        if (!Number.isSafeInteger(delta)) return;
        const currentQty = cart
            .filter(item => cartItemMatches(item, name, price, parsedId))
            .reduce((sum, item) => sum + (Number(item.qty) || 0), 0);
        if (currentQty + delta > MAX_CART_ITEM_QUANTITY) return;
        if (idx >= 0) cart[idx].qty = (Number(cart[idx].qty) || 0) + delta;
        else cart.push({
            id: parsedId,
            name,
            price,
            qty: delta
        });
    } else if (delta < 0 && idx >= 0) {
        cart[idx].qty = (Number(cart[idx].qty) || 0) + delta;
        if (cart[idx].qty <= 0) cart.splice(idx, 1);
    }
    updateCartUI();
    syncDishQtyBadges();
}

const _prevUpdateCartUI = typeof updateCartUI === 'function' ? updateCartUI : null;
updateCartUI = function () {
    if (_prevUpdateCartUI) _prevUpdateCartUI();
    syncDishQtyBadges();
};

document.addEventListener('DOMContentLoaded', () => {
    syncDishQtyBadges();
});

function syncRouteCardSummary() {
    const countEl = document.getElementById('routeSummaryCount');
    const itemsEl = document.getElementById('routeSummaryItems');
    const subEl = document.getElementById('routeSummarySubtotal');
    const pickupEl = document.getElementById('routeSummaryPickupTotal');
    const modeBadgeEl = document.getElementById('routeSummaryModeBadge');
    if (!countEl || !itemsEl || !subEl || !pickupEl) return;

    const list = Array.isArray(cart) ? cart : [];
    const totalQty = list.reduce((sum, i) => sum + i.qty, 0);
    const subtotal = list.reduce((sum, i) => sum + (i.price * i.qty), 0);
    const discountRate = typeof getAlbumDiscountRate === 'function' ? getAlbumDiscountRate() : 0.10;
    const pickupTotal = Math.max(0, subtotal * (1 - discountRate));
    const isPickup = typeof getFulfillmentMode === 'function' && getFulfillmentMode() === 'pickup';

    countEl.textContent = String(totalQty);
    subEl.textContent = `${subtotal.toFixed(2)} €`;
    pickupEl.textContent = `${pickupTotal.toFixed(2)} €`;

    if (modeBadgeEl) {
        modeBadgeEl.textContent = isPickup
            ? `Abholung (-${Math.round(discountRate * 100)}%) aktiv`
            : `Abholung -${Math.round(discountRate * 100)}% möglich`;
    }

    if (list.length === 0) {
        itemsEl.textContent = '—';
    } else {
        itemsEl.innerHTML = list
            .map(i => `<div class="d-flex justify-content-between"><span>${i.name} × ${i.qty}</span><strong>${(i.price * i.qty).toFixed(2)} €</strong></div>`)
            .join('');
    }
}

const _beforeRouteSummaryUpdate = typeof updateCartUI === 'function' ? updateCartUI : null;
updateCartUI = function () {
    if (_beforeRouteSummaryUpdate) _beforeRouteSummaryUpdate();
    syncRouteCardSummary();
};

document.addEventListener('DOMContentLoaded', () => {
    syncRouteCardSummary();
});


function clearCart() {
    cart = [];
    updateCartUI();
}

const activeMenuCategories = new Set();
let activeAlbumCategory = null;
let activeAlbumCategoryTitle = null;

function toggleMenuCategory(cat, btnEl) {
    activeAlbumCategoryTitle = null;
    if (activeMenuCategories.size === 1 && activeMenuCategories.has(cat)) {
        activeMenuCategories.clear();
        activeAlbumCategory = null;
        if (btnEl) {
            btnEl.classList.remove('active', 'btn-warning');
            btnEl.classList.add('btn-outline-warning');
        }
    } else {
        activeMenuCategories.clear();
        activeMenuCategories.add(cat);
        activeAlbumCategory = cat;
        if (btnEl) {
            btnEl.classList.add('active', 'btn-warning');
            btnEl.classList.remove('btn-outline-warning');
        }
    }
    document.querySelectorAll('[data-album-category-title]').forEach(button => {
        button.classList.remove('active', 'btn-warning');
        button.classList.add('btn-outline-warning');
    });
    applyMenuCombinedSort();
}

function applyMenuCombinedSort() {
    const grid = document.getElementById('menuItemsGrid');
    if (!grid) return;
    if (typeof window.applyAlbumCategoryFilter === 'function') {
        window.applyAlbumCategoryFilter({
            broadCategory: activeAlbumCategory,
            title: activeAlbumCategoryTitle
        });
    }
    grid.querySelectorAll('.menu-category-grid').forEach(categoryGrid => {
        const cards = Array.from(categoryGrid.querySelectorAll(':scope > .menu-dish-item'));
        cards.forEach((card, idx) => {
            const isMatched = activeMenuCategories.size === 0 || activeMenuCategories.has(card.dataset.category);
            card.style.order = String(idx);
            card.classList.toggle('d-none', !isMatched);
            card.classList.remove('opacity-50');
        });
        const section = categoryGrid.closest('.menu-category-section');
        if (section) {
            section.classList.toggle('d-none', cards.length > 0 && cards.every(card => card.classList.contains('d-none')));
        }
    });
}


function goToMenuForPickup(event) {
    if (event) event.preventDefault();
    try {
        tavernaStorageSet('taverna_fulfillment', 'pickup');
    } catch (e) {}

    const pickupRadio = document.getElementById('modePickup');
    if (pickupRadio) {
        pickupRadio.checked = true;
        pickupRadio.dispatchEvent(new Event('change', { bubbles: true }));
    }
    if (typeof updateCartUI === 'function') {
        updateCartUI();
    }

    const orderModalEl = document.getElementById('orderModal');
    if (orderModalEl && window.bootstrap) {
        const inst = bootstrap.Modal.getInstance(orderModalEl);
        if (inst) inst.hide();
    }

    const currentCart = Array.isArray(window.cart) ? window.cart : (typeof cart !== 'undefined' ? cart : []);
    const hasItems = Array.isArray(currentCart) && currentCart.length > 0;

    if (!hasItems) {
        const menuSec = document.getElementById('menuSection') || document.getElementById('menuItemsGrid');
        if (menuSec) {
            menuSec.classList.remove('d-none');
            menuSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        let hint = document.getElementById('pickupEmptyHint');
        if (!hint && menuSec) {
            hint = document.createElement('div');
            hint.id = 'pickupEmptyHint';
            hint.className = 'alert alert-warning fw-bold mb-3';
            hint.textContent = yamasT('Warenkorb ist leer — wählen Sie Gerichte aus dem Menü für die Abholung (-10%).', 'Cart is empty — select and add dishes from the menu for pickup (-10%).', 'Корзина пуста — выберите и добавьте блюда из меню для самовывоза (-10%).');
            menuSec.prepend(hint);
        } else if (hint) {
            hint.classList.remove('d-none');
        }
        return;
    }

    const confirmed = window.confirm(yamasT('Haben Sie bereits alles für die Abholung (-10%) ausgewählt?', 'Have you already selected everything needed for pickup (-10%)?', 'Вы уже выбрали всё необходимое для заказа на самовывоз (-10%)?'));
    if (confirmed) {
        const cartModalEl = document.getElementById('cartModal');
        if (cartModalEl && window.bootstrap) {
            bootstrap.Modal.getOrCreateInstance(cartModalEl).show();
        }
    }
}

function focusSection(sectionId, event) {
    if (event) event.preventDefault();
    if (sectionId === 'menuSection') {
        const menuSec = document.getElementById('menuSection');
        const leftCol = document.getElementById('leftColumn');
        if (menuSec && menuSec.classList.contains('d-none')) {
            menuSec.classList.remove('d-none');
            if (leftCol) {
                leftCol.classList.remove('col-lg-12');
                leftCol.classList.add('col-lg-6');
            }
        }
        if (typeof sortMenuByDemand === 'function') {
            sortMenuByDemand();
        }
    }
    const el = document.getElementById(sectionId);
    if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

function getDemandScore(card) {
    const baseDemand = Number(card.dataset.demand || 50);
    const name = (card.querySelector('.card-title, h5, h6')?.textContent || '').trim();
    let boosts = 0;
    try {
        const stats = JSON.parse(tavernaStorageGet('taverna_item_demand') || '{}');
        if (name && stats[name]) boosts = Number(stats[name]) * 10;
    } catch (e) {}
    return baseDemand + boosts;
}

function sortMenuByDemand() {
    const grid = document.getElementById('menuItemsGrid');
    if (!grid) return;
    grid.querySelectorAll('.menu-category-grid').forEach(categoryGrid => {
        const cards = Array.from(categoryGrid.querySelectorAll(':scope > .menu-dish-item'));
        cards.sort((a, b) => {
            const diff = getDemandScore(b) - getDemandScore(a);
            if (diff !== 0) return diff;
            return Number(a.dataset.origIndex || 0) - Number(b.dataset.origIndex || 0);
        });
        cards.forEach((card, idx) => {
            card.style.order = String(idx);
            categoryGrid.appendChild(card);
        });
    });
}

document.addEventListener('DOMContentLoaded', () => {
    sortMenuByDemand();
});

function initMainMenuAlbumStacks() {
    const cards = document.querySelectorAll('.menu-album-card');
    if (!cards.length) return;

    const isAlbumControlTarget = target => Boolean(target?.closest?.(
        'button, a, input, select, textarea, [role="button"], .dish-qty-slot, [data-dish-qty], [data-no-album-swipe]'
    ));

    let focusCard = null;
    let focusSlides = [];
    let focusIndex = 0;

    function ensureFocusOverlay() {
        let overlay = document.querySelector('.album-focus-overlay');
        if (overlay) return overlay;
        overlay = document.createElement('div');
        overlay.className = 'album-focus-overlay';
        overlay.setAttribute('role', 'dialog');
        overlay.setAttribute('aria-modal', 'true');
        overlay.innerHTML = `
            <article class="album-focus-card">
                <button type="button" class="album-focus-close" aria-label="Close">×</button>
                <button type="button" class="album-focus-arrow album-focus-up" aria-label="Previous">↑</button>
                <div class="album-focus-photo"></div>
                <div class="album-focus-copy"><h2></h2><p></p></div>
                <button type="button" class="album-focus-arrow album-focus-down" aria-label="Next">↓</button>
            </article>
        `;
        document.body.appendChild(overlay);
        overlay.querySelector('.album-focus-close').addEventListener('click', closeFocus);
        overlay.querySelector('.album-focus-up').addEventListener('click', () => showFocusSlide(focusIndex - 1));
        overlay.querySelector('.album-focus-down').addEventListener('click', () => showFocusSlide(focusIndex + 1));
        overlay.addEventListener('click', event => {
            if (event.target === overlay) closeFocus();
        });
        let startY = null;
        overlay.addEventListener('pointerdown', event => { startY = event.clientY; });
        overlay.addEventListener('pointerup', event => {
            if (startY === null) return;
            const deltaY = startY - event.clientY;
            if (deltaY > 42) showFocusSlide(focusIndex + 1);
            if (deltaY < -42) showFocusSlide(focusIndex - 1);
            startY = null;
        });
        overlay.addEventListener('wheel', event => {
            event.preventDefault();
            showFocusSlide(focusIndex + (event.deltaY > 0 ? 1 : -1));
        }, { passive: false });
        return overlay;
    }

    function closeFocus() {
        const overlay = document.querySelector('.album-focus-overlay');
        if (!overlay) return;
        overlay.classList.remove('is-open');
        document.body.style.overflow = '';
    }

    function showFocusSlide(index) {
        if (!focusSlides.length) return;
        focusIndex = Math.max(0, Math.min(index, focusSlides.length - 1));
        const slide = focusSlides[focusIndex];
        const overlay = ensureFocusOverlay();
        const photo = slide.querySelector('.album-photo');
        const copy = slide.querySelector('.album-copy');
        const styleText = photo?.getAttribute('style') || '';
        const match = styleText.match(/url\(['"]?([^'"]+)['"]?\)/);
        const photoEl = overlay.querySelector('.album-focus-photo');
        photoEl.style.backgroundImage = match ? `url('${match[1]}')` : 'none';
        photoEl.classList.toggle('album-photo-empty', photo?.classList.contains('album-photo-empty') === true);
        overlay.querySelector('.album-focus-copy h2').textContent =
            copy?.querySelector('.album-dish-name, h6')?.textContent || '';
        overlay.querySelector('.album-focus-copy p').textContent =
            copy?.querySelector('.album-tease')?.textContent || '';
        overlay.querySelector('.album-focus-up').disabled = focusIndex === 0;
        overlay.querySelector('.album-focus-down').disabled = focusIndex === focusSlides.length - 1;
    }

    function openFocus(card, index) {
        focusCard = card;
        focusSlides = Array.from(card.querySelectorAll('.album-slide'));
        const overlay = ensureFocusOverlay();
        overlay.classList.add('is-open');
        document.body.style.overflow = 'hidden';
        showFocusSlide(index);
    }

    function toRoman(number) {
        const values = [[1000, 'M'], [900, 'CM'], [500, 'D'], [400, 'CD'], [100, 'C'], [90, 'XC'], [50, 'L'], [40, 'XL'], [10, 'X'], [9, 'IX'], [5, 'V'], [4, 'IV'], [1, 'I']];
        let result = '';
        values.forEach(([value, numeral]) => {
            while (number >= value) {
                result += numeral;
                number -= value;
            }
        });
        return result;
    }

    cards.forEach(card => {
        const slides = Array.from(card.querySelectorAll('.album-slide'));
        const dots = Array.from(card.querySelectorAll('.album-roman-dot'));
        const surface = card.querySelector('.album-card-surface');
        if (card.dataset.adult === 'true') {
            slides.forEach(slide => {
                const name = slide.dataset.dishName;
                if (name) window.__tavernaAlbumAdultNames.add(name);
            });
        }
        let activeIndex = 0;
        let pointerStart = null;
        let wheelLocked = false;

        dots.forEach((dot, index) => {
            dot.textContent = toRoman(index + 1);
            dot.addEventListener('click', event => {
                event.stopPropagation();
                showSlide(index);
            });
        });

        function showSlide(index) {
            if (!slides.length) return;
            const nextIndex = (index + slides.length) % slides.length;
            if (nextIndex === activeIndex) return;

            const oldSlide = slides[activeIndex];
            const nextSlide = slides[nextIndex];
            card.__albumTransitionSequence = Number(card.__albumTransitionSequence || 0) + 1;
            const transitionToken = String(Date.now()) + '-' + String(card.__albumTransitionSequence);
            oldSlide.dataset.animToken = transitionToken;
            nextSlide.dataset.animToken = transitionToken;
            oldSlide.classList.add('is-leaving-up');
            nextSlide.classList.remove('is-leaving-up');
            nextSlide.classList.add('is-active');
            nextSlide.setAttribute('aria-hidden', 'false');

            const finishOldSlide = () => {
                if (oldSlide.dataset.animToken !== transitionToken) return;
                oldSlide.classList.remove('is-active', 'is-leaving-up');
                oldSlide.setAttribute('aria-hidden', 'true');
                oldSlide.removeEventListener('animationend', finishOldSlide);
                oldSlide.removeEventListener('transitionend', finishOldSlide);
            };
            oldSlide.addEventListener('animationend', finishOldSlide, { once: true });
            oldSlide.addEventListener('transitionend', finishOldSlide, { once: true });

            activeIndex = nextIndex;
            dots.forEach((dot, dotIndex) => {
                dot.classList.toggle('is-active', dotIndex === activeIndex);
                dot.setAttribute('aria-current', dotIndex === activeIndex ? 'true' : 'false');
            });
            card.dataset.dishName = nextSlide.dataset.dishName || '';
            dots[activeIndex]?.scrollIntoView({ block: 'nearest', inline: 'center' });
        }

        card.querySelector('.album-page-hint')?.addEventListener('click', event => {
            event.stopPropagation();
            showSlide(activeIndex + 1);
        });
        surface?.querySelectorAll('.album-photo').forEach((photo, slideIndex) => {
            photo.style.cursor = 'zoom-in';
            photo.addEventListener('click', event => {
                event.stopPropagation();
                openFocus(card, slideIndex);
            });
        });

        surface?.addEventListener('pointerdown', event => {
            if (isAlbumControlTarget(event.target)) {
                pointerStart = null;
                event.stopPropagation();
                return;
            }
            pointerStart = { x: event.clientX, y: event.clientY, id: event.pointerId };
            surface.setPointerCapture?.(event.pointerId);
        });
        surface?.addEventListener('pointerup', event => {
            event.stopPropagation();
            if (isAlbumControlTarget(event.target)) {
                pointerStart = null;
                return;
            }
            if (!pointerStart || pointerStart.id !== event.pointerId) return;
            const deltaY = pointerStart.y - event.clientY;
            const deltaX = Math.abs(pointerStart.x - event.clientX);
            if (deltaY > 42 && deltaY > deltaX * 1.2) showSlide(activeIndex + 1);
            if (deltaY < -42 && -deltaY > deltaX * 1.2) showSlide(activeIndex - 1);
            pointerStart = null;
        });
        surface?.addEventListener('pointercancel', () => { pointerStart = null; });
        surface?.addEventListener('touchstart', event => {
            if (!isAlbumControlTarget(event.target)) return;
            pointerStart = null;
            event.stopPropagation();
        }, { passive: true });
        surface?.addEventListener('touchend', event => {
            if (isAlbumControlTarget(event.target)) {
                pointerStart = null;
                event.stopPropagation();
            }
        }, { passive: true });
        surface?.addEventListener('click', event => {
            if (isAlbumControlTarget(event.target)) event.stopPropagation();
        });
        surface?.addEventListener('wheel', event => {
            if (isAlbumControlTarget(event.target)) return;
            event.stopPropagation();
            event.preventDefault();
            if (wheelLocked || Math.abs(event.deltaY) < 18) return;
            wheelLocked = true;
            showSlide(activeIndex + (event.deltaY > 0 ? 1 : -1));
            window.setTimeout(() => { wheelLocked = false; }, 420);
        }, { passive: false });
        surface?.addEventListener('keydown', event => {
            if (isAlbumControlTarget(event.target)) return;
            event.stopPropagation();
            if (event.key === 'ArrowUp' || event.key === 'PageUp') showSlide(activeIndex + 1);
            if (event.key === 'ArrowDown' || event.key === 'PageDown') showSlide(activeIndex - 1);
        });
    });

    let albumPages = Array.from(document.querySelectorAll('#menuItemsGrid .album-menu-pages:not(.gallery-album-pages) .album-menu-page'));
    const albumContainer = document.querySelector('#menuItemsGrid .album-menu-pages:not(.gallery-album-pages)');
    const originalAlbumPages = albumPages.map(page => Array.from(page.querySelectorAll(':scope > .menu-album-card')));
    let albumPageIndex = 0;
    let albumPageLocked = false;

    function romanNumber(number) {
        const values = [[10, 'X'], [9, 'IX'], [5, 'V'], [4, 'IV'], [1, 'I']];
        let result = '';
        values.forEach(([value, numeral]) => {
            while (number >= value) {
                result += numeral;
                number -= value;
            }
        });
        return result;
    }

    function showAlbumPage(index, directionOverride) {
        if (!albumPages.length) return;
        if (albumPageLocked) return;
        const nextIndex = Math.max(0, Math.min(index, albumPages.length - 1));
        if (nextIndex === albumPageIndex) return;
        albumPageLocked = true;
        const direction = directionOverride || (nextIndex > albumPageIndex ? 'down' : 'up');
        const oldPage = albumPages[albumPageIndex];
        const nextPage = albumPages[nextIndex];
        const pageTransitionToken = String(Date.now()) + '-' + String((Number(oldPage.__albumPageTransitionSequence || 0) + 1));
        oldPage.__albumPageTransitionSequence = Number(oldPage.__albumPageTransitionSequence || 0) + 1;
        oldPage.dataset.animToken = pageTransitionToken;
        nextPage.dataset.animToken = pageTransitionToken;
        oldPage.classList.remove('is-active');
        oldPage.classList.add(direction === 'down' ? 'is-leaving-up' : 'is-leaving-down');
        nextPage.classList.remove('is-leaving-up', 'is-leaving-down');
        nextPage.classList.add(direction === 'down' ? 'is-entering-down' : 'is-entering-up');
        nextPage.classList.add('is-active');
        nextPage.setAttribute('aria-hidden', 'false');
        albumPageIndex = nextIndex;
        let finishTimer = null;
        const finishPageTransition = () => {
            if (oldPage.dataset.animToken !== pageTransitionToken) return;
            albumPageLocked = false;
            oldPage.classList.remove('is-leaving-up', 'is-leaving-down');
            oldPage.setAttribute('aria-hidden', 'true');
            nextPage.classList.remove('is-entering-down', 'is-entering-up');
            if (finishTimer) window.clearTimeout(finishTimer);
            oldPage.removeEventListener('animationend', finishPageTransition);
        };
        oldPage.addEventListener('animationend', finishPageTransition, { once: true });
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            finishTimer = window.setTimeout(finishPageTransition, 20);
        } else {
            finishTimer = window.setTimeout(finishPageTransition, 480);
        }
        const hash = new URLSearchParams(location.hash.slice(1));
        hash.set('menuPage', String(albumPageIndex + 1));
        history.replaceState(null, '', `${location.pathname}${location.search}#${hash.toString()}`);
        const prev = document.getElementById('albumTopPrev');
        const bottomNext = document.getElementById('albumBottomNext');
        if (prev) prev.disabled = albumPageIndex === 0;
        if (bottomNext) bottomNext.disabled = albumPageIndex === albumPages.length - 1;
    }

    window.applyAlbumCategoryFilter = function(filter) {
        if (!albumContainer) return;
        const allCards = originalAlbumPages.flat();
        let matchedCards = allCards;
        if (filter && filter.title) {
            const matchingCards = allCards.filter(card =>
                card.dataset.categoryTitle === filter.title
            );
            const standaloneCards = [];
            matchingCards.forEach(templateCard => {
                templateCard.querySelectorAll('.album-slide').forEach(slideTemplate => {
                    const standalone = templateCard.cloneNode(true);
                    const surface = standalone.querySelector('.album-card-surface');
                    if (!surface) return;
                    surface.querySelectorAll('.album-slide').forEach(slide => slide.remove());
                    const slide = slideTemplate.cloneNode(true);
                    slide.classList.remove('is-leaving-up');
                    slide.classList.add('is-active');
                    slide.setAttribute('aria-hidden', 'false');
                    surface.insertBefore(slide, surface.querySelector('.album-page-hint'));
                    standalone.querySelectorAll('.album-roman-dot').forEach(dot => dot.remove());
                    const nav = standalone.querySelector('.album-roman-nav');
                    if (nav) {
                        nav.innerHTML = '<button type="button" class="album-roman-dot is-active" aria-current="true" aria-label="Page I">I</button>';
                    }
                    const heading = standalone.querySelector('.album-card-header h5');
                    if (heading) {
                        heading.textContent = filter.title;
                        if (templateCard.dataset.adult === 'true') {
                            const badge = document.createElement('span');
                            badge.className = 'album-adult-badge';
                            badge.textContent = '18+';
                            heading.appendChild(badge);
                        }
                    }
                    standalone.dataset.categoryTitle = filter.title;
                    standalone.dataset.dishName = slide.dataset.dishName || '';
                    const standalonePhoto = standalone.querySelector('.album-photo');
                    if (standalonePhoto) {
                        standalonePhoto.style.cursor = 'zoom-in';
                        standalonePhoto.addEventListener('click', event => {
                            event.stopPropagation();
                            openFocus(standalone, 0);
                        });
                    }
                    standaloneCards.push(standalone);
                });
            });
            matchedCards = standaloneCards;
        } else if (filter && filter.broadCategory) {
            matchedCards = allCards.filter(card =>
                card.dataset.category === filter.broadCategory
            );
        }

        albumPages.forEach(page => page.remove());
        albumPages = [];
        const chunks = [];
        for (let index = 0; index < matchedCards.length; index += 6) {
            chunks.push(matchedCards.slice(index, index + 6));
        }
        if (chunks.length === 0) {
            const emptyPage = document.createElement('div');
            emptyPage.className = 'menu-category-grid menu-album-grid album-menu-page is-active';
            emptyPage.dataset.albumPage = '0';
            emptyPage.setAttribute('aria-hidden', 'false');
            const empty = document.createElement('div');
            empty.className = 'album-empty-category';
            empty.textContent = 'Keine Positionen in dieser Kategorie';
            emptyPage.appendChild(empty);
            albumContainer.appendChild(emptyPage);
            albumPages = [emptyPage];
        } else {
            chunks.forEach((cardsChunk, pageIndex) => {
                const page = document.createElement('div');
                page.className = 'menu-category-grid menu-album-grid album-menu-page';
                page.dataset.albumPage = String(pageIndex);
                page.setAttribute('aria-hidden', pageIndex === 0 ? 'false' : 'true');
                cardsChunk.forEach(card => {
                    card.classList.remove('d-none', 'opacity-50');
                    page.appendChild(card);
                });
                if (pageIndex === 0) page.classList.add('is-active');
                albumContainer.appendChild(page);
                albumPages.push(page);
            });
        }
        albumPageIndex = 0;
        albumPageLocked = false;
        const top = document.getElementById('albumTopPrev');
        const bottom = document.getElementById('albumBottomNext');
        if (top) top.disabled = true;
        if (bottom) bottom.disabled = albumPages.length <= 1;
        const hash = new URLSearchParams(location.hash.slice(1));
        hash.set('menuPage', '1');
        history.replaceState(null, '', `${location.pathname}${location.search}#${hash.toString()}`);
    };

    document.getElementById('albumTopPrev')?.addEventListener('click', () => showAlbumPage(albumPageIndex - 1, 'up'));
    document.getElementById('albumBottomNext')?.addEventListener('click', () => showAlbumPage(albumPageIndex + 1, 'down'));
    {
        const albumMenuPages = document.querySelector('.album-menu-pages');
        let pagePointerStart = null;
        albumMenuPages?.addEventListener('pointerdown', event => {
            pagePointerStart = null;
            if (event.target.closest('.album-card-surface, button, a, .dish-qty-slot, [data-dish-qty]')) return;
            pagePointerStart = { x: event.clientX, y: event.clientY };
            albumMenuPages.setPointerCapture?.(event.pointerId);
        });
        albumMenuPages?.addEventListener('pointerup', event => {
            if (!pagePointerStart) return;
            if (event.target.closest('.album-card-surface, button, a, .dish-qty-slot, [data-dish-qty]')) {
                pagePointerStart = null;
                return;
            }
            const deltaY = pagePointerStart.y - event.clientY;
            const deltaX = Math.abs(pagePointerStart.x - event.clientX);
            if (deltaY > 48 && deltaY > deltaX * 1.2) showAlbumPage(albumPageIndex + 1);
            if (deltaY < -48 && -deltaY > deltaX * 1.2) showAlbumPage(albumPageIndex - 1);
            pagePointerStart = null;
        });
        albumMenuPages?.addEventListener('pointercancel', () => { pagePointerStart = null; });
    }
    const initialHash = new URLSearchParams(location.hash.slice(1));
    const initialPage = Number(initialHash.get('menuPage') || 1);
    albumPageIndex = Math.max(0, Math.min(initialPage - 1, albumPages.length - 1));
    albumPages.forEach((page, pageIndex) => {
        page.classList.toggle('is-active', pageIndex === albumPageIndex);
        page.setAttribute('aria-hidden', pageIndex === albumPageIndex ? 'false' : 'true');
    });
    const initialPrev = document.getElementById('albumTopPrev');
    const initialBottomNext = document.getElementById('albumBottomNext');
    if (initialPrev) initialPrev.disabled = albumPageIndex === 0;
    if (initialBottomNext) initialBottomNext.disabled = albumPageIndex === albumPages.length - 1;
    const initialHashState = new URLSearchParams(location.hash.slice(1));
    initialHashState.set('menuPage', String(albumPageIndex + 1));
    history.replaceState(null, '', `${location.pathname}${location.search}#${initialHashState.toString()}`);
    updateAlbumComboStatus();
    document.addEventListener('keydown', event => {
        const overlay = document.querySelector('.album-focus-overlay.is-open');
        if (event.key === 'Escape' && overlay) {
            closeFocus();
            return;
        }
        if (event.target.closest('input, textarea, select') || overlay) return;
        if (event.key === 'ArrowDown' || event.key === 'PageDown') showAlbumPage(albumPageIndex + 1);
        if (event.key === 'ArrowUp' || event.key === 'PageUp') showAlbumPage(albumPageIndex - 1);
    });
    document.querySelectorAll('.gallery-album-pages').forEach(container => {
        const section = container.closest('section');
        const pages = Array.from(container.querySelectorAll(':scope > .album-menu-page'));
        const nav = section?.querySelector('[data-gallery-page-nav]');
        const dots = nav ? Array.from(nav.querySelectorAll('[data-gallery-page]')) : [];
        let galleryIndex = 0;
        let galleryLocked = false;
        pages.forEach((page, pageIndex) => {
            page.classList.toggle('is-active', pageIndex === 0);
            page.setAttribute('aria-hidden', pageIndex === 0 ? 'false' : 'true');
        });

        function setGalleryPage(index, direction) {
            if (!pages.length || galleryLocked) return;
            const nextIndex = Math.max(0, Math.min(index, pages.length - 1));
            if (nextIndex === galleryIndex) return;
            galleryLocked = true;
            const moveDown = nextIndex > galleryIndex;
            const oldPage = pages[galleryIndex];
            const nextPage = pages[nextIndex];
            oldPage.classList.remove('is-active');
            oldPage.classList.add(moveDown ? 'is-leaving-up' : 'is-leaving-down');
            nextPage.classList.remove('is-leaving-up', 'is-leaving-down');
            nextPage.classList.add(moveDown ? 'is-entering-down' : 'is-entering-up');
            nextPage.classList.add('is-active');
            galleryIndex = nextIndex;
            dots.forEach((dot, dotIndex) => {
                dot.textContent = romanNumber(dotIndex + 1);
                dot.classList.toggle('is-active', dotIndex === galleryIndex);
            });
            container.parentElement?.querySelector('[data-gallery-top-prev]') &&
                (container.parentElement.querySelector('[data-gallery-top-prev]').disabled = galleryIndex === 0);
            container.parentElement?.querySelector('[data-gallery-bottom-next]') &&
                (container.parentElement.querySelector('[data-gallery-bottom-next]').disabled = galleryIndex === pages.length - 1);
            window.setTimeout(() => {
                oldPage.classList.remove('is-leaving-up', 'is-leaving-down');
                nextPage.classList.remove('is-entering-down', 'is-entering-up');
                galleryLocked = false;
            }, 420);
        }

        container.parentElement?.querySelector('[data-gallery-top-prev]')?.addEventListener('click', () => setGalleryPage(galleryIndex - 1, 'up'));
        container.parentElement?.querySelector('[data-gallery-bottom-next]')?.addEventListener('click', () => setGalleryPage(galleryIndex + 1, 'down'));
        dots.forEach((dot, dotIndex) => dot.addEventListener('click', () => setGalleryPage(dotIndex)));
        dots.forEach((dot, dotIndex) => { dot.textContent = romanNumber(dotIndex + 1); });
        let galleryStartY = null;
        container.addEventListener('pointerdown', event => {
            galleryStartY = null;
            if (event.target.closest('.album-card-surface, button, a, .dish-qty-slot, [data-dish-qty]')) return;
            galleryStartY = event.clientY;
        });
        container.addEventListener('pointerup', event => {
            if (galleryStartY === null) return;
            if (event.target.closest('.album-card-surface, button, a, .dish-qty-slot, [data-dish-qty]')) {
                galleryStartY = null;
                return;
            }
            const deltaY = galleryStartY - event.clientY;
            if (deltaY > 48) setGalleryPage(galleryIndex + 1, 'down');
            if (deltaY < -48) setGalleryPage(galleryIndex - 1, 'up');
            galleryStartY = null;
        });
    });
}

document.addEventListener('DOMContentLoaded', initMainMenuAlbumStacks);


function chooseCartPickup() {
    const pickupRadio = document.getElementById('modePickup');
    if (pickupRadio) {
        pickupRadio.checked = true;
        pickupRadio.dispatchEvent(new Event('change', { bubbles: true }));
    }
    try { tavernaStorageSet('taverna_fulfillment', 'pickup'); } catch (e) {}
    if (typeof updateCartUI === 'function') updateCartUI();
}

document.addEventListener('DOMContentLoaded', () => {
    const cartModalEl = document.getElementById('cartModal');
    if (cartModalEl) {
        cartModalEl.addEventListener('show.bs.modal', () => {
            const promptEl = document.getElementById('cartFulfillmentPrompt');
            const currentCart = Array.isArray(window.cart) ? window.cart : (typeof cart !== 'undefined' ? cart : []);
            if (promptEl) {
                if (Array.isArray(currentCart) && currentCart.length > 0) {
                    promptEl.classList.remove('d-none');
                } else {
                    promptEl.classList.add('d-none');
                }
            }
        });
    }
});


function toggleFloatingModesDrawer() {
    const drawer = document.getElementById('floatingModesDrawer');
    if (drawer) drawer.classList.toggle('d-none');
}

function selectAlbumCategoryTitle(title, btnEl) {
    activeMenuCategories.clear();
    activeAlbumCategory = null;
    activeAlbumCategoryTitle = title;
    document.querySelectorAll('[data-cat]').forEach(button => {
        button.classList.remove('active', 'btn-warning');
        button.classList.add('btn-outline-warning');
    });
    document.querySelectorAll('[data-album-category-title]').forEach(button => {
        const active = button === btnEl;
        button.classList.toggle('active', active);
        button.classList.toggle('btn-warning', active);
        button.classList.toggle('btn-outline-warning', !active);
    });
    if (typeof window.applyAlbumCategoryFilter === 'function') {
        window.applyAlbumCategoryFilter({ broadCategory: null, title });
    }
    const drawer = document.getElementById('floatingModesDrawer');
    if (drawer) drawer.classList.add('d-none');
}

function selectModeAndJump(cat, btnEl) {
    const menuSec = document.getElementById('menuSection');
    if (menuSec) {
        menuSec.classList.remove('d-none');
    }
    if (typeof toggleMenuCategory === 'function') {
        toggleMenuCategory(cat, btnEl);
    }
    const targetEl = menuSec || document.getElementById('menuCategoryFilters');
    if (targetEl) {
        const headerOffset = (document.getElementById('stickyTopHeader')?.offsetHeight || 90) + 12;
        const y = targetEl.getBoundingClientRect().top + window.scrollY - headerOffset;
        window.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
    }
    const drawer = document.getElementById('floatingModesDrawer');
    if (drawer) drawer.classList.add('d-none');
}


function estimateWaitTimeMinutes(items, isPickup) {
    if (!Array.isArray(items) || items.length === 0) {
        return { text: '—', minMinutes: 0, maxMinutes: 0 };
    }
    let totalPrep = 0;
    let totalQty = 0;
    items.forEach(item => {
        const name = String(item.name || '').toLowerCase();
        const qty = Math.max(1, Number(item.qty) || 1);
        totalQty += qty;
        let perUnit = 16;
        if (/pizza|пицц/i.test(name)) perUnit = 18;
        else if (/pasta|паст|nudel/i.test(name)) perUnit = 16;
        else if (/gyros|souvlaki|grill|teller|lamm|fisch|steak|мяс|рыб|гриль/i.test(name)) perUnit = 22;
        else if (/drink|spritz|negroni|beer|bier|ouzo|wein|коктейл|пив|напит|sauce|соус|tzatziki|meze|закус/i.test(name)) perUnit = 8;
        totalPrep += perUnit * qty;
    });
    const baseMin = Math.max(10, Math.min(45, Math.round(totalPrep / Math.max(1, totalQty * 0.85)) + (isPickup ? 0 : 5)));
    const maxMin = baseMin + 8;
    return { text: `~${baseMin}–${maxMin} Min.`, minMinutes: baseMin, maxMinutes: maxMin };
}

function refreshWaitTimeBadges() {
    const isPickup = typeof getFulfillmentMode === 'function' ? (getFulfillmentMode() === 'pickup') : false;
    const est = estimateWaitTimeMinutes(typeof cart !== 'undefined' ? cart : [], isPickup);
    const badge = document.getElementById('cartWaitTimeBadge');
    if (badge) badge.textContent = est.text;
}

function addBarItemToCart(name, price, prepMinutes, isAlcohol) {
    const doAdd = () => {
        if (typeof addToCart === 'function') {
            addToCart(name, Number(price).toFixed(2));
        }
        if (typeof refreshWaitTimeBadges === 'function') {
            refreshWaitTimeBadges();
        }
    };
    if (isAlcohol && !_ageVerifiedDemo) {
        openAgeVerifyModal(doAdd);
        return;
    }
    doAdd();
}

function switchPlatformZone(zone) {
    if (zone === 'bar') {
        const barSec = document.getElementById('neighborBarSection');
        if (barSec) barSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
        const menuSec = document.getElementById('menuSection');
        if (menuSec) menuSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

function copyVenuePhone(phoneStr) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(phoneStr).catch(() => {});
    }
    alert(yamasT(`Nummer kopiert: ${phoneStr}`, `Number copied: ${phoneStr}`, `Номер скопирован: ${phoneStr}`));
}

let _ageVerifiedDemo = false;
let _pendingBarAction = null;

function updateAgeBadgeUI() {
    const badge = document.getElementById('ageStatusBadge');
    if (!badge) return;
    if (_ageVerifiedDemo) {
        badge.className = 'badge bg-success text-white px-3 py-2';
        badge.innerHTML = `<i class="fas fa-check-circle me-1"></i>${yamasT('18+ bestätigt (ohne Datenspeicherung)', '18+ confirmed (no data stored)', '18+ отмечено (без хранения данных)')}`;
    } else {
        badge.className = 'badge bg-secondary text-light px-3 py-2';
        badge.innerHTML = `<i class="fas fa-shield-halved me-1"></i>${yamasT('18+-Bestätigung erforderlich', '18+ confirmation required', 'Требуется отметка 18+')}`;
    }
}

function openAgeVerifyModal(onVerifiedCallback) {
    _pendingBarAction = typeof onVerifiedCallback === 'function' ? onVerifiedCallback : null;
    const cbEl = document.getElementById('ageConfirmCheckbox');
    if (cbEl) cbEl.checked = false;
    const modalEl = document.getElementById('ageVerifyModal');
    if (modalEl && window.bootstrap) {
        bootstrap.Modal.getOrCreateInstance(modalEl).show();
    } else {
        confirmAgeVerification();
    }
}

function confirmAgeVerification() {
    const cbEl = document.getElementById('ageConfirmCheckbox');
    if (cbEl && !cbEl.checked) {
        alert(yamasT('Bitte bestätigen Sie, dass der Besteller mindestens 18 Jahre alt ist.', 'Please confirm that the customer is at least 18 years old.', 'Отметьте, что заказчику исполнилось 18 лет.'));
        return;
    }
    _ageVerifiedDemo = true;
    updateAgeBadgeUI();

    const modalEl = document.getElementById('ageVerifyModal');
    if (modalEl && window.bootstrap) {
        const inst = bootstrap.Modal.getInstance(modalEl);
        if (inst) inst.hide();
    }

    const action = _pendingBarAction;
    _pendingBarAction = null;
    if (typeof action === 'function') {
        action();
    }
}

function filterBarItems(category, btnEl) {
    const cards = document.querySelectorAll('#neighborBarCards .bar-item-card');
    cards.forEach(card => {
        const c = card.getAttribute('data-bar-cat');
        if (category === 'all' || c === category) {
            card.classList.remove('d-none');
        } else {
            card.classList.add('d-none');
        }
    });
    const btns = document.querySelectorAll('#barFilterButtons button');
    btns.forEach(b => {
        b.classList.remove('btn-warning', 'text-dark', 'active');
        b.classList.add('btn-outline-warning');
    });
    if (btnEl) {
        btnEl.classList.remove('btn-outline-warning');
        btnEl.classList.add('btn-warning', 'text-dark', 'active');
    }
}



function openDrinkPhotoPreview(src, title) {
    const imgEl = document.getElementById('drinkPhotoImg');
    const titleEl = document.getElementById('drinkPhotoTitle');
    if (imgEl) imgEl.src = src;
    if (titleEl) titleEl.textContent = title || yamasT('Getränk', 'Drink', 'Напиток');
    const modalEl = document.getElementById('drinkPhotoModal');
    if (modalEl && window.bootstrap) {
        bootstrap.Modal.getOrCreateInstance(modalEl).show();
    }
}

function setCookieConsent(mode) {
    try {
        localStorage.setItem('taverna_cookie_consent', mode);
        document.cookie = 'taverna_cookie_consent=' + encodeURIComponent(mode) + '; path=/; max-age=2592000; SameSite=Lax';
    } catch (e) {}
    const banner = document.getElementById('cookieConsentBanner');
    if (banner) banner.style.display = 'none';
}

function initCookieConsentBanner() {
    let saved = '';
    try {
        saved = localStorage.getItem('taverna_cookie_consent') || '';
    } catch (e) {}
    if (!saved && typeof document.cookie === 'string') {
        const m = document.cookie.match(/(?:^|;\s*)taverna_cookie_consent=([^;]+)/);
        if (m) saved = decodeURIComponent(m[1]);
    }
    const banner = document.getElementById('cookieConsentBanner');
    if (banner && !saved) {
        banner.style.display = 'block';
    }
}

function transferCartToPartner(platformName, baseUrl) {
    const items = (typeof cart !== 'undefined' && Array.isArray(cart)) ? cart : [];
    const lines = items.map(i => `${i.name} x${i.qty} (${(Number(i.price) * Number(i.qty)).toFixed(2)} €)`);
    const payloadText = lines.length
        ? `Taverna Yamas / Yamas Lounge & Bar (${platformName}):\n` + lines.join('\n')
        : `Taverna Yamas / Yamas Lounge & Bar (${platformName})`;
    try {
        if (navigator && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
            navigator.clipboard.writeText(payloadText).catch(() => {});
        }
    } catch (e) {}
    alert(`Состав заказа скопирован в буфер обмена для ${platformName} (внешние платформы не позволяют автоматически заполнить чужую корзину по ссылке — вставьте список при оформлении).`);
    const sep = baseUrl.includes('?') ? '&' : '?';
    window.open(`${baseUrl}${sep}utm_source=taverna_yamas&utm_medium=partner_transfer`, '_blank', 'noopener,noreferrer');
}

document.addEventListener('DOMContentLoaded', function() {
    initCookieConsentBanner();
});



const CART_RECOVERY_TTL_MS = 2 * 60 * 1000; // 2 минуты
const CART_RECOVERY_KEY = 'taverna_cart_recovery_v1';
let _cartRecoveryMemory = null;

function _getCurrentCartArray() {
    if (Array.isArray(window.cart)) return window.cart;
    if (typeof cart !== 'undefined' && Array.isArray(cart)) return cart;
    return null;
}

function saveCartTwoMinuteBackup() {
    const arr = _getCurrentCartArray();
    if (!arr) return;
    const payload = {
        savedAt: Date.now(),
        items: arr.map(i => ({
            name: String(i.name || ''),
            price: Number(i.price) || 0,
            qty: Number(i.qty) || 1
        })).filter(i => i.name && i.qty > 0)
    };
    _cartRecoveryMemory = payload;
    try {
        if (window.sessionStorage) {
            window.sessionStorage.setItem(CART_RECOVERY_KEY, JSON.stringify(payload));
        }
    } catch (e) {}
    try {
        if (window.localStorage) {
            window.localStorage.setItem(CART_RECOVERY_KEY, JSON.stringify(payload));
        }
    } catch (e) {}
}

function _readCartTwoMinuteBackup() {
    let raw = '';
    try {
        if (window.sessionStorage) {
            raw = window.sessionStorage.getItem(CART_RECOVERY_KEY) || '';
        }
    } catch (e) {}
    if (!raw) {
        try {
            if (window.localStorage) {
                raw = window.localStorage.getItem(CART_RECOVERY_KEY) || '';
            }
        } catch (e) {}
    }
    if (raw) {
        try {
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed.savedAt === 'number' && Array.isArray(parsed.items)) {
                return parsed;
            }
        } catch (e) {}
    }
    return _cartRecoveryMemory;
}

function _clearCartTwoMinuteBackup() {
    _cartRecoveryMemory = null;
    try { if (window.sessionStorage) window.sessionStorage.removeItem(CART_RECOVERY_KEY); } catch (e) {}
    try { if (window.localStorage) window.localStorage.removeItem(CART_RECOVERY_KEY); } catch (e) {}
}

function restoreCartWithinTwoMinutes() {
    const backup = _readCartTwoMinuteBackup();
    if (!backup || typeof backup.savedAt !== 'number' || !Array.isArray(backup.items)) {
        return false;
    }
    const ageMs = Date.now() - backup.savedAt;
    if (ageMs < 0 || ageMs > CART_RECOVERY_TTL_MS) {
        _clearCartTwoMinuteBackup();
        return false;
    }
    const arr = _getCurrentCartArray();
    if (!arr || backup.items.length === 0) return false;

    arr.length = 0;
    backup.items.forEach(i => {
        arr.push({
            name: String(i.name),
            price: Number(i.price) || 0,
            qty: Number(i.qty) || 1
        });
    });
    if (Array.isArray(window.cart) && window.cart !== arr) {
        window.cart = arr;
    }
    if (typeof updateCartUI === 'function') {
        try { updateCartUI(); } catch (e) {}
    }
    if (typeof refreshWaitTimeBadges === 'function') {
        try { refreshWaitTimeBadges(); } catch (e) {}
    }
    return true;
}

(function installTwoMinuteCartPersistence() {
    if (window.__tavernaCart2MinInstalled) return;
    window.__tavernaCart2MinInstalled = true;

    const wrapFn = (fnName) => {
        const orig = window[fnName];
        if (typeof orig === 'function') {
            window[fnName] = function(...args) {
                const res = orig.apply(this, args);
                saveCartTwoMinuteBackup();
                return res;
            };
        }
    };

    ['addToCart', 'addBarItemToCart', 'updateCartUI', 'changeQty', 'removeFromCart', 'clearCart'].forEach(wrapFn);

    window.addEventListener('beforeunload', saveCartTwoMinuteBackup);
    window.addEventListener('pagehide', saveCartTwoMinuteBackup);
    window.addEventListener('online', () => {
        restoreCartWithinTwoMinutes();
    });

    document.addEventListener('DOMContentLoaded', () => {
        restoreCartWithinTwoMinutes();
        setInterval(() => {
            const b = _readCartTwoMinuteBackup();
            if (b && (Date.now() - b.savedAt) > CART_RECOVERY_TTL_MS) {
                _clearCartTwoMinuteBackup();
            }
        }, 15000);
    });
})();



const TAVERNA_TAX_INFO = {
    steuernummer: '',
    mwstRate: 0.19,
    kassenseriennummer: 'WO-3ED7FA44AF2EA20FFBA23DA4F38',
    tseSeriennummer: '883ECE8AA6B2B4AC70E3E678C2E2CD08E7ED171C8BD7A4BB6C088437B7EC0DB5'
};



let _tavernaOutOfStock = [];

function _isItemOutOfStock(name) {
    const n = String(name || '').trim().toLowerCase();
    if (!n) return false;
    return _tavernaOutOfStock.some(o => String(o).trim().toLowerCase() === n);
}

function _matchesOutOfStockText(text) {
    const t = String(text || '').toLowerCase();
    if (!t.trim()) return false;
    return _tavernaOutOfStock.some(o => {
        const item = String(o || '').trim().toLowerCase();
        if (!item) return false;
        return t.includes(item);
    });
}

function applyOutOfStockStateToDom(outList) {
    _tavernaOutOfStock = Array.isArray(outList) ? outList : [];
    const cards = document.querySelectorAll('.menu-dish-item, .bar-item-card, [data-dish-name], [data-item-name], .menu-item, .bar-item, .dish-card');
    cards.forEach(card => {
        const canonEl = card.querySelector('[data-ty-canon-name], [data-canonical-name]');
        const explicitName = card.getAttribute('data-dish-name') || card.getAttribute('data-item-name') || (canonEl ? (canonEl.getAttribute('data-ty-canon-name') || canonEl.getAttribute('data-canonical-name') || '') : '');
        const heading = card.querySelector('h6, h5, .card-title');
        const nameText = (explicitName || (heading ? heading.textContent : '') || card.textContent || '').trim();
        const isOut = _matchesOutOfStockText(nameText);
        const innerCard = card.querySelector('.card') || card;
        let badge = innerCard.querySelector('.taverna-oos-badge');

        if (isOut) {
            card.setAttribute('data-out-of-stock', '1');
            innerCard.classList.add('opacity-50');
            innerCard.style.filter = 'grayscale(75%)';
            if (!badge) {
                badge = document.createElement('span');
                badge.className = 'badge bg-danger taverna-oos-badge position-absolute top-0 end-0 m-2';
                badge.style.zIndex = '5';
                if (getComputedStyle(innerCard).position === 'static') {
                    innerCard.style.position = 'relative';
                }
                innerCard.appendChild(badge);
            }
            badge.textContent = yamasT('Ausverkauft', 'Sold out', 'Нет в наличии');
        } else {
            card.removeAttribute('data-out-of-stock');
            innerCard.classList.remove('opacity-50');
            innerCard.style.filter = '';
            if (badge) badge.remove();
        }
    });

    const cardsOrButtons = document.querySelectorAll('button');
    cardsOrButtons.forEach(el => {
        const explicitName = el.getAttribute('data-dish-name') || el.getAttribute('data-item-name') || '';
        const text = (explicitName || el.textContent || '').trim();
        if (!text) return;
        const matched = _tavernaOutOfStock.find(o => text.toLowerCase().includes(String(o).trim().toLowerCase()));
        if (el.tagName === 'BUTTON' && (el.onclick || (el.getAttribute('onclick') || '').includes('Cart') || (el.getAttribute('onclick') || '').includes('cart'))) {
            const parentCard = el.closest('.card, .menu-item, .bar-item, .dish-card, li, .col, .col-md-6, .col-lg-4');
            const cardText = (parentCard ? parentCard.textContent : '') + ' ' + explicitName;
            const isOut = _tavernaOutOfStock.some(o => cardText.toLowerCase().includes(String(o).trim().toLowerCase()));
            if (isOut) {
                if (!el.dataset.origHtml) el.dataset.origHtml = el.innerHTML;
                el.disabled = true;
                el.classList.add('disabled', 'opacity-50');
                el.innerHTML = yamasT('Ausverkauft', 'Sold out', 'Нет в наличии');
            } else if (el.dataset.origHtml) {
                el.disabled = false;
                el.classList.remove('disabled', 'opacity-50');
                el.innerHTML = el.dataset.origHtml;
                delete el.dataset.origHtml;
            }
        }
        if (matched && el.tagName !== 'BUTTON') {
            el.setAttribute('data-out-of-stock', '1');
        } else if (el.hasAttribute('data-out-of-stock')) {
            el.removeAttribute('data-out-of-stock');
        }
    });
}

async function fetchTavernaAvailability() {
    try {
        const resp = await fetch('/api/menu/availability', { cache: 'no-store' });
        if (!resp.ok) return;
        const data = await resp.json();
        if (data && data.ok) {
            applyOutOfStockStateToDom(data.out_of_stock || []);
        }
    } catch (e) {}
}

document.addEventListener('DOMContentLoaded', () => {
    fetchTavernaAvailability();
    setInterval(fetchTavernaAvailability, 5000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) fetchTavernaAvailability();
    });

    if (typeof MutationObserver !== 'undefined' && document.body) {
        let _oosDomTimer = null;
        const _oosObserver = new MutationObserver(() => {
            if (!_tavernaOutOfStock.length) return;
            clearTimeout(_oosDomTimer);
            _oosDomTimer = setTimeout(() => {
                applyOutOfStockStateToDom(_tavernaOutOfStock);
            }, 120);
        });
        _oosObserver.observe(document.body, { childList: true, subtree: true });
    }
});





(function hardenTavernaCartFunctions() {
    if (window.__tavernaCartHardened) return;
    window.__tavernaCartHardened = true;

    function _setTextIfExists(id, text) {
        const el = document.getElementById(id);
        if (el) el.innerText = text;
    }

    window.addToCart = function(name, priceStr, itemId = null) {
        if (typeof cart === 'undefined' || !Array.isArray(cart)) {
            window.cart = window.cart || [];
        }
        const targetCart = (typeof cart !== 'undefined' && Array.isArray(cart)) ? cart : window.cart;
        let cleaned = String(priceStr ?? '0').replace('€', '').replace(',', '.').replace(/[^0-9.-]/g, '').trim();
        let price = parseFloat(cleaned);
        if (Number.isNaN(price)) price = 0;

        const parsedId = (itemId !== null && itemId !== '' && Number.isInteger(Number(itemId)) && Number(itemId) > 0)
            ? Number(itemId)
            : null;
        const cleanName = String(name || yamasT('Gericht', 'Dish', 'Блюдо')).trim();
        if (_isItemOutOfStock(cleanName) || _matchesOutOfStockText(cleanName)) {
            return;
        }

        const numericPrice = Number.isFinite(price) ? price : 0;
        const existing = targetCart.find(i => cartItemMatches(i, cleanName, numericPrice, parsedId));
        const currentQty = targetCart
            .filter(i => cartItemMatches(i, cleanName, numericPrice, parsedId))
            .reduce((sum, i) => sum + (Number(i.qty) || 0), 0);
        if (currentQty >= MAX_CART_ITEM_QUANTITY) return;
        if (existing) {
            existing.qty = (Number(existing.qty) || 0) + 1;
            if (existing.id == null && parsedId != null) existing.id = parsedId;
        } else {
            targetCart.push({ id: parsedId, name: cleanName, price: numericPrice, qty: 1 });
        }
        window.cart = targetCart;

        if (typeof updateCartUI === 'function') {
            updateCartUI();
        }
    };

    const _rawUpdateCartUI = typeof updateCartUI === 'function' ? updateCartUI : null;
    window.updateCartUI = function() {
        const targetCart = (typeof cart !== 'undefined' && Array.isArray(cart)) ? cart : (Array.isArray(window.cart) ? window.cart : []);
        const totalQty = targetCart.reduce((sum, i) => sum + (Number(i.qty) || 0), 0);
        const totalPrice = targetCart.reduce((sum, i) => sum + ((Number(i.price) || 0) * (Number(i.qty) || 0)), 0);

        _setTextIfExists('floatingCartCount', String(totalQty));
        _setTextIfExists('floatingCartSum', totalPrice.toFixed(2) + ' €');
        _setTextIfExists('cartTotalPrice', totalPrice.toFixed(2) + ' €');

        const list = document.getElementById('cartItemsList');
        if (list) {
            if (targetCart.length === 0) {
                list.innerHTML = yamasT('Добавьте блюда для заказа', 'Your cart is empty', 'Ваша корзина пуста');
            } else {
                list.innerHTML = targetCart.map((i, idx) => `
                    <div class="d-flex justify-content-between align-items-center gap-2 mb-2 pb-2 border-bottom">
                        <div class="flex-grow-1">
                            <div>${i.name} (x${i.qty})</div>
                            <strong>${((Number(i.price) || 0) * (Number(i.qty) || 0)).toFixed(2)} €</strong>
                        </div>
                        <div class="cart-row-actions">
                            <button type="button" class="cart-dec-btn" onclick="changeCartItemQty(${idx}, -1)" title="Decrease quantity">−</button>
                            <button type="button" class="cart-inc-btn" onclick="changeCartItemQty(${idx}, 1)" title="Increase quantity" ${cartItemQuantity(targetCart, i) >= MAX_CART_ITEM_QUANTITY ? 'disabled' : ''}>+</button>
                            <button type="button" class="cart-del-btn" data-remove-cart-idx="${idx}" data-remove-whole="1" onclick="removeCartItem(${idx}, true)" title="Remove item">&times;</button>
                        </div>
                    </div>
                `).join('');
            }
        }

        if (_rawUpdateCartUI) {
            try { _rawUpdateCartUI(); } catch (e) {}
        }
    };

    window.addBarItemToCart = function(name, price, prepMinutes, isAlcohol) {
        const doAdd = () => {
            const numPrice = Number(price);
            const priceFormatted = Number.isNaN(numPrice) ? '0.00' : numPrice.toFixed(2);
            window.addToCart(name, priceFormatted);
            if (typeof refreshWaitTimeBadges === 'function') {
                try { refreshWaitTimeBadges(); } catch (e) {}
            }
        };
        if (isAlcohol && typeof _ageVerifiedDemo !== 'undefined' && !_ageVerifiedDemo && typeof openAgeVerifyModal === 'function') {
            openAgeVerifyModal(doAdd);
            return;
        }
        doAdd();
    };
})();


(function ensureHomeReloadScrollsToTop() {
    if (window.__tavernaHomeScrollTopInstalled) return;
    window.__tavernaHomeScrollTopInstalled = true;

    const isHomePage = window.location.pathname === '/' || window.location.pathname === '/index.html';
    if (!isHomePage) return;

    const hasExplicitCartHash = window.location.hash === '#cartOffcanvas' || window.location.hash === '#cartModal';
    if (!hasExplicitCartHash) {
        try {
            if ('scrollRestoration' in window.history) {
                window.history.scrollRestoration = 'manual';
            }
        } catch (e) {}
        window.scrollTo(0, 0);
        window.addEventListener('DOMContentLoaded', () => {
            window.scrollTo(0, 0);
        });
        window.addEventListener('load', () => {
            setTimeout(() => window.scrollTo(0, 0), 0);
        });
    }
})();

/* === DELIVERY & PICKUP RANDOMIZER === */
(function initDeliveryPickupLine() {
    function shuffleArray(arr) {
        const copy = arr.slice();
        for (let i = copy.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [copy[i], copy[j]] = [copy[j], copy[i]];
        }
        return copy;
    }

    function arrangeDeliveryLine() {
        const line = document.getElementById('deliveryPickupLine');
        if (!line) return;
        const pickup = line.querySelector('[data-pickup-center="1"]');
        const deliveries = Array.from(line.querySelectorAll('[data-delivery-item="1"]'));
        if (!pickup || deliveries.length === 0) return;

        const shuffled = shuffleArray(deliveries);
        const splitIdx = Math.max(1, Math.floor(shuffled.length / 2));
        const frontItems = shuffled.slice(0, splitIdx);
        const backItems = shuffled.slice(splitIdx);

        const ordered = [...frontItems, pickup, ...backItems];
        ordered.forEach(el => line.appendChild(el));
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', arrangeDeliveryLine);
    } else {
        arrangeDeliveryLine();
    }
})();

function _getActiveCartArray() {
    if (typeof cart !== 'undefined' && Array.isArray(cart)) return cart;
    if (Array.isArray(window.cart)) return window.cart;
    return [];
}

function cartItemQuantity(items, target) {
    return items
        .filter(item => cartItemMatches(item, target.name, Number(target.price), target.id == null ? null : Number(target.id)))
        .reduce((sum, item) => sum + (Number(item.qty) || 0), 0);
}

function changeCartItemQty(index, delta) {
    const activeCart = _getActiveCartArray();
    const idx = Number(index);
    if (!Number.isSafeInteger(idx) || idx < 0 || idx >= activeCart.length || !Number.isSafeInteger(delta) || ![-1, 1].includes(delta)) return;
    const item = activeCart[idx];
    const currentQuantity = Number(item.qty);
    if (!Number.isSafeInteger(currentQuantity) || currentQuantity < 1) return;
    if (delta > 0 && cartItemQuantity(activeCart, item) >= MAX_CART_ITEM_QUANTITY) return;
    item.qty = currentQuantity + delta;
    if (item.qty < 1) activeCart.splice(idx, 1);
    window.cart = activeCart;
    if (typeof updateCartUI === 'function') updateCartUI();
}

function removeCartItem(index, removeWholeRow = true) {
    const activeCart = _getActiveCartArray();
    const idx = Number(index);
    if (!Array.isArray(activeCart) || Number.isNaN(idx) || idx < 0 || idx >= activeCart.length) return;
    if (!removeWholeRow && (Number(activeCart[idx].qty) || 1) > 1) {
        activeCart[idx].qty = Number(activeCart[idx].qty) - 1;
    } else {
        activeCart.splice(idx, 1);
    }
    if (typeof cart !== 'undefined' && Array.isArray(cart)) {
        window.cart = cart;
    } else {
        window.cart = activeCart;
    }
    if (typeof updateCartUI === 'function') {
        updateCartUI();
    }
}

(function bindCartItemRemovalDelegation() {
    if (window.__tavernaCartRemovalDelegated) return;
    window.__tavernaCartRemovalDelegated = true;

    document.addEventListener('click', function(event) {
        const btn = event.target.closest('[data-remove-cart-idx]');
        if (!btn) return;
        event.preventDefault();
        event.stopPropagation();
        const idx = btn.getAttribute('data-remove-cart-idx');
        const wholeRow = btn.getAttribute('data-remove-whole') !== '0';
        removeCartItem(idx, wholeRow);
    });
})();






/* === TAVERNA MOBILE UX, PICKUP/WOLT SWAP, THEME BULB, BAR & CART CONTROLS === */
const TAVERNA_THEME_OVERRIDE_KEY = 'taverna_theme_override';
const TAVERNA_THEME_DAY_START_MINUTE = 6 * 60;
const TAVERNA_BERLIN_CLOCK = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Europe/Berlin',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23'
});

function getTavernaBerlinClock(date) {
    const parts = {};
    TAVERNA_BERLIN_CLOCK.formatToParts(date).forEach(({ type, value }) => {
        parts[type] = value;
    });
    return {
        year: Number(parts.year),
        month: Number(parts.month),
        day: Number(parts.day),
        hour: Number(parts.hour),
        minute: Number(parts.minute)
    };
}

function getTavernaBerlinDateKey(year, month, day) {
    return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function getTavernaApproxNightfallMinute(year, month, day) {
    const dayOfYear = Math.floor(
        (Date.UTC(year, month - 1, day) - Date.UTC(year, 0, 1)) / 86400000
    ) + 1;
    const daysInYear = (Date.UTC(year + 1, 0, 1) - Date.UTC(year, 0, 1)) / 86400000;
    const angle = 2 * Math.PI * (dayOfYear - 1) / daysInYear;
    const equationOfTime = 229.18 * (
        0.000075
        + 0.001868 * Math.cos(angle)
        - 0.032077 * Math.sin(angle)
        - 0.014615 * Math.cos(2 * angle)
        - 0.040849 * Math.sin(2 * angle)
    );
    const solarDeclination = (
        0.006918
        - 0.399912 * Math.cos(angle)
        + 0.070257 * Math.sin(angle)
        - 0.006758 * Math.cos(2 * angle)
        + 0.000907 * Math.sin(2 * angle)
        - 0.002697 * Math.cos(3 * angle)
        + 0.00148 * Math.sin(3 * angle)
    );
    const latitude = 48.137 * Math.PI / 180;
    const zenith = 90.833 * Math.PI / 180;
    const cosineHourAngle = (
        Math.cos(zenith) - Math.sin(latitude) * Math.sin(solarDeclination)
    ) / (Math.cos(latitude) * Math.cos(solarDeclination));
    const hourAngleDegrees = Math.acos(
        Math.max(-1, Math.min(1, cosineHourAngle))
    ) * 180 / Math.PI;

    // Estimate Munich sunset in UTC; Intl applies the Berlin winter/summer offset.
    const sunsetUtcMinute = 720 + 4 * (hourAngleDegrees - 11.575) - equationOfTime;
    const sunsetDate = new Date(
        Date.UTC(year, month - 1, day) + sunsetUtcMinute * 60 * 1000
    );
    const sunset = getTavernaBerlinClock(sunsetDate);
    return sunset.hour * 60 + sunset.minute + 10; // Allow a short twilight buffer.
}

function getTavernaThemeSchedule(now = new Date()) {
    const clock = getTavernaBerlinClock(now);
    const minuteOfDay = clock.hour * 60 + clock.minute;
    const sunsetMinute = getTavernaApproxNightfallMinute(
        clock.year,
        clock.month,
        clock.day
    );
    const isDark = minuteOfDay < TAVERNA_THEME_DAY_START_MINUTE
        || minuteOfDay >= sunsetMinute;
    let periodDate = getTavernaBerlinDateKey(clock.year, clock.month, clock.day);
    let period = isDark ? 'night' : 'day';

    if (minuteOfDay < TAVERNA_THEME_DAY_START_MINUTE) {
        const previousDate = new Date(Date.UTC(clock.year, clock.month - 1, clock.day - 1));
        periodDate = getTavernaBerlinDateKey(
            previousDate.getUTCFullYear(),
            previousDate.getUTCMonth() + 1,
            previousDate.getUTCDate()
        );
    }

    return {
        mode: isDark ? 'dark' : 'light',
        periodKey: `${periodDate}:${period}`
    };
}

function getTavernaThemeOverride(periodKey) {
    const storedValue = tavernaStorageGet(TAVERNA_THEME_OVERRIDE_KEY);
    if (!storedValue) return null;

    let override;
    try {
        override = JSON.parse(storedValue);
    } catch (error) {
        console.warn('Ignoring invalid saved theme override.', error);
        tavernaStorageSet(TAVERNA_THEME_OVERRIDE_KEY, '');
        return null;
    }

    if (
        !override
        || !['dark', 'light'].includes(override.mode)
        || override.periodKey !== periodKey
    ) {
        tavernaStorageSet(TAVERNA_THEME_OVERRIDE_KEY, '');
        return null;
    }
    return override;
}

function applyTavernaThemeMode(mode) {
    const targetMode = mode === 'dark' ? 'dark' : 'light';
    document.body.setAttribute('data-theme', targetMode);
    document.body.classList.toggle('dark-theme', targetMode === 'dark');
    document.body.classList.toggle('light-theme', targetMode === 'light');
    const bulb = document.getElementById('themeBulbToggle');
    if (bulb) {
        bulb.textContent = targetMode === 'dark' ? '💡' : '🌙';
        bulb.title = targetMode === 'dark' ? 'Включить светлую тему (День)' : 'Включить тёмную тему (Ночь)';
    }
}

function syncTavernaThemeToSchedule() {
    const schedule = getTavernaThemeSchedule();
    const override = getTavernaThemeOverride(schedule.periodKey);
    applyTavernaThemeMode(override ? override.mode : schedule.mode);
}

function toggleTavernaTheme() {
    const current = document.body.getAttribute('data-theme') || 'light';
    const mode = current === 'light' ? 'dark' : 'light';
    const schedule = getTavernaThemeSchedule();
    tavernaStorageSet(TAVERNA_THEME_OVERRIDE_KEY, JSON.stringify({
        mode,
        periodKey: schedule.periodKey
    }));
    applyTavernaThemeMode(mode);
}

function syncAllPositionCountersFromCart() {
    const qtyByName = new Map();
    if (Array.isArray(typeof cart !== 'undefined' ? cart : null)) {
        cart.forEach((item) => {
            const key = cartQtyKey(item);
            qtyByName.set(key, (qtyByName.get(key) || 0) + (Number(item.qty) || 0));
        });
    }

    document.querySelectorAll('[data-dish-qty]').forEach((el) => {
        const dishId = Number(el.getAttribute('data-dish-id'));
        const key = Number.isInteger(dishId) && dishId > 0
            ? `id:${dishId}`
            : `name:${String(el.getAttribute('data-dish-qty') || '').trim()}`;
        const q = qtyByName.get(key) || 0;
        el.textContent = String(q);
        el.classList.toggle('is-empty', q === 0);
    });
}

function mountBarCardMediaAndCategories() {
    const language = window.TAVERNA_LANGUAGE || 'de';
    const categoryLabels = {
        cocktails: { de: 'Cocktails & Spirituosen', en: 'Cocktails & Spirits', ru: 'Коктейли и крепкие напитки' },
        beer_wine: { de: 'Bier & Wein', en: 'Beer & Wine', ru: 'Пиво и вино' },
        meze_na: { de: 'Bar-Meze & alkoholfrei', en: 'Bar meze & non-alcoholic', ru: 'Барные закуски и безалкогольное' }
    };

    document.querySelectorAll('#neighborBarCards .bar-item-card').forEach((card) => {
        const body = card.querySelector('.card-body');
        if (!body) return;

        if (!body.querySelector('.bar-card-photo')) {
            const existingImage = body.querySelector('img');
            const image = existingImage || document.createElement('img');
            const oldWrapper = existingImage?.parentElement;
            image.src = '/static/images/logo_yamas.png';
            image.alt = 'Taverna Yamas';
            image.loading = 'lazy';
            image.className = 'bar-card-photo-image';
            image.removeAttribute('style');
            const media = document.createElement('div');
            media.className = 'bar-card-photo';
            media.appendChild(image);
            body.prepend(media);
            if (oldWrapper && oldWrapper !== body) oldWrapper.remove();
        }

        if (!body.querySelector('.bar-category-label')) {
            const category = categoryLabels[card.dataset.barCat];
            if (category) {
                const label = document.createElement('span');
                label.className = 'badge bg-dark text-warning border border-warning bar-category-label';
                label.textContent = category[language] || category.de;
                body.insertBefore(label, body.querySelector('.bar-card-photo')?.nextSibling || body.firstChild);
            }
        }
    });
}

function mountBarPositionControls() {
    const barCards = document.querySelectorAll('#neighborBarCards .bar-item-card');
    barCards.forEach((card) => {
        const body = card.querySelector('.card-body');
        if (!body || body.querySelector('.bar-qty-slot')) return;

        const titleEl = card.querySelector('h6, .card-title');
        const rawTitle = (titleEl && titleEl.textContent ? titleEl.textContent : '').trim();
        if (!rawTitle) return;
        const fullName = rawTitle.startsWith('Bar:') ? rawTitle : `Bar: ${rawTitle}`;

        let priceVal = 0;
        card.querySelectorAll('.badge').forEach((b) => {
            const txt = (b.textContent || '').trim();
            if (txt.includes('€')) {
                const parsed = parseFloat(txt.replace('€', '').replace(',', '.').trim());
                if (!Number.isNaN(parsed)) priceVal = parsed;
            }
        });

        const slot = document.createElement('div');
        slot.className = 'dish-qty-slot bar-qty-slot';
        slot.addEventListener('click', (ev) => ev.stopPropagation());

        const minusBtn = document.createElement('button');
        minusBtn.type = 'button';
        minusBtn.className = 'btn btn-sm btn-outline-secondary py-0 px-2 fw-bold';
        minusBtn.textContent = '−';
        minusBtn.title = '-1';
        minusBtn.addEventListener('click', (ev) => {
            ev.stopPropagation();
            if (typeof removeCartItem === 'function' && Array.isArray(cart)) {
                const idx = cart.findIndex((i) => i.name === fullName || i.name === rawTitle);
                if (idx !== -1) {
                    removeCartItem(idx, false);
                    syncAllPositionCountersFromCart();
                }
            }
        });

        const qtySpan = document.createElement('span');
        qtySpan.className = 'dish-qty-big is-empty text-warning';
        qtySpan.setAttribute('data-dish-qty', fullName);
        qtySpan.textContent = '0';

        const plusBtn = document.createElement('button');
        plusBtn.type = 'button';
        plusBtn.className = 'btn btn-sm btn-outline-secondary py-0 px-2 fw-bold';
        plusBtn.textContent = '+';
        plusBtn.title = '+1';
        plusBtn.addEventListener('click', (ev) => {
            ev.stopPropagation();
            if (typeof addBarItemToCart === 'function') {
                addBarItemToCart(fullName, priceVal, 8, Boolean(card.querySelector('.badge.bg-danger')));
            } else if (typeof addToCart === 'function') {
                addToCart(fullName, priceVal.toFixed(2));
            }
            setTimeout(syncAllPositionCountersFromCart, 30);
        });

        slot.appendChild(minusBtn);
        slot.appendChild(qtySpan);
        slot.appendChild(plusBtn);
        body.appendChild(slot);
    });

    syncAllPositionCountersFromCart();
}

(function initTavernaUiControls() {
    function runInit() {
        syncTavernaThemeToSchedule();
        if (!window.__tavernaThemeScheduleInterval) {
            window.__tavernaThemeScheduleInterval = window.setInterval(
                syncTavernaThemeToSchedule,
                60 * 1000
            );
            document.addEventListener('visibilitychange', () => {
                if (!document.hidden) syncTavernaThemeToSchedule();
            });
        }
        mountBarCardMediaAndCategories();
        mountBarPositionControls();

        if (typeof updateCartUI === 'function' && !window.__tavernaCartCounterWrapped) {
            window.__tavernaCartCounterWrapped = true;
            const origUpdateCartUI = updateCartUI;
            window.updateCartUI = function(...args) {
                const res = origUpdateCartUI.apply(this, args);
                const listEl = document.getElementById('cartItemsList');
                if (listEl && Array.isArray(typeof cart !== 'undefined' ? cart : null) && cart.length === 0) {
                    listEl.textContent = 'Добавьте блюда для заказа';
                }
                syncAllPositionCountersFromCart();
                return res;
            };
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', runInit);
    } else {
        runInit();
    }
})();


/* === BAR ITEM QTY HANDLER === */
function adjustBarItemQty(btnEl, delta) {
    const card = btnEl ? btnEl.closest('.bar-item-card') : null;
    if (!card) return;
    const titleEl = card.querySelector('h6, .card-title');
    const rawTitle = (titleEl && titleEl.textContent ? titleEl.textContent : '').trim();
    if (!rawTitle) return;
    const fullName = rawTitle.startsWith('Bar:') ? rawTitle : `Bar: ${rawTitle}`;

    let priceVal = 0;
    card.querySelectorAll('.badge').forEach((b) => {
        const txt = (b.textContent || '').trim();
        if (txt.includes('€')) {
            const parsed = parseFloat(txt.replace('€', '').replace(',', '.').trim());
            if (!Number.isNaN(parsed)) priceVal = parsed;
        }
    });

    if (delta > 0) {
        if (typeof addBarItemToCart === 'function') {
            addBarItemToCart(fullName, priceVal, 8, Boolean(card.querySelector('.badge.bg-danger')));
        } else if (typeof addToCart === 'function') {
            addToCart(fullName, priceVal.toFixed(2));
        }
    } else if (delta < 0 && typeof removeCartItem === 'function' && Array.isArray(cart)) {
        const idx = cart.findIndex((i) => i.name === fullName || i.name === rawTitle);
        if (idx !== -1) {
            removeCartItem(idx, false);
        }
    }

    setTimeout(() => {
        const qtySpan = card.querySelector('[data-bar-qty]');
        if (qtySpan && Array.isArray(cart)) {
            const found = cart.find((i) => i.name === fullName || i.name === rawTitle);
            const q = found ? (Number(found.qty) || 0) : 0;
            qtySpan.textContent = String(q);
            qtySpan.classList.toggle('is-empty', q === 0);
        }
        if (typeof syncAllPositionCountersFromCart === 'function') {
            syncAllPositionCountersFromCart();
        }
    }, 40);
}


/* === KEEP DELIVERY FOLDER OPEN === */
(function ensureDeliveryFolderOpen() {
    function openFolder() {
        const folder = document.getElementById('deliveryPartnersFolder');
        if (folder) {
            folder.setAttribute('open', '');
            folder.open = true;
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', openFolder);
    } else {
        openFolder();
    }
})();


/* === KEEP DELIVERY FOLDER ALWAYS OPEN === */
(function keepDeliveryFolderOpen() {
    function lockOpen() {
        const folder = document.getElementById('deliveryPartnersFolder');
        if (folder && !folder.open) {
            folder.open = true;
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', lockOpen);
    } else {
        lockOpen();
    }
    document.addEventListener('click', (e) => {
        if (e.target && e.target.closest('#deliveryPartnersFolder summary')) {
            e.preventDefault();
        }
        setTimeout(lockOpen, 10);
    }, true);
})();


/* === TRANSLATION-SAFE UNAVAILABLE GUARD & CHECKOUT AVAILABILITY SYNC === */
function isItemMarkedUnavailable(itemName) {
    const clean = String(itemName || '').replace(/^Bar:\s*/i, '').trim().toLowerCase();
    if (!clean) return false;
    const setRef = window.__tyOutOfStockNames;
    if (!setRef || typeof setRef.forEach !== 'function') return false;
    let blocked = false;
    setRef.forEach((outName) => {
        const outClean = String(outName || '').replace(/^Bar:\s*/i, '').trim().toLowerCase();
        if (!outClean) return;
        if (clean === outClean || (outClean.length >= 3 && clean.includes(outClean))) {
            blocked = true;
        }
    });
    return blocked;
}

(function wrapCartGuards() {
    if (typeof window.addToCart === 'function' && !window.__tyAddToCartGuarded) {
        window.__tyAddToCartGuarded = true;
        const origAddToCart = window.addToCart;
        window.addToCart = function(name, priceStr, itemId = null) {
            if (isItemMarkedUnavailable(name)) {
                alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
                return;
            }
            return origAddToCart.apply(this, arguments);
        };
    }

    if (typeof window.changeDishQty === 'function' && !window.__tyChangeDishQtyGuarded) {
        window.__tyChangeDishQtyGuarded = true;
        const origChangeDishQty = window.changeDishQty;
        window.changeDishQty = function(name, priceStr, delta) {
            if (Number(delta) > 0 && isItemMarkedUnavailable(name)) {
                alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
                return;
            }
            return origChangeDishQty.apply(this, arguments);
        };
    }

    if (typeof window.adjustBarItemQty === 'function' && !window.__tyAdjustBarGuarded) {
        window.__tyAdjustBarGuarded = true;
        const origAdjustBar = window.adjustBarItemQty;
        window.adjustBarItemQty = function(btnEl, delta) {
            if (Number(delta) > 0 && btnEl) {
                const card = btnEl.closest('.bar-item-card');
                const titleEl = card ? card.querySelector('h6, .card-title') : null;
                const rawTitle = titleEl ? (titleEl.textContent || '').trim() : '';
                if (isItemMarkedUnavailable(rawTitle)) {
                    alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Эта позиция сейчас недоступна для заказа.'));
                    return;
                }
            }
            return origAdjustBar.apply(this, arguments);
        };
    }

})();


/* === CAPTURE-PHASE UNAVAILABLE ITEM BLOCKER === */
function normalizeMenuItemKey(val) {
    return String(val || '')
        .replace(/^Bar:\s*/i, '')
        .replace(/\s+/g, ' ')
        .trim()
        .toLowerCase();
}

function isCanonicalUnavailable(nameOrEl) {
    let rawName = '';
    if (typeof nameOrEl === 'string') {
        rawName = nameOrEl;
    } else if (nameOrEl && nameOrEl.closest) {
        const host = nameOrEl.closest('[data-canonical-name], .menu-item-card, .bar-item-card, .card');
        if (host) {
            if (host.dataset && host.dataset.canonicalName) {
                rawName = host.dataset.canonicalName;
            } else if (host.dataset && host.dataset.tyUnavailable === '1') {
                return true;
            } else {
                const capBtn = host.querySelector('[data-canonical-name]');
                if (capBtn && capBtn.dataset.canonicalName) {
                    rawName = capBtn.dataset.canonicalName;
                } else {
                    const h = host.querySelector('h5, h6, .card-title');
                    if (h) rawName = h.textContent || '';
                }
            }
        }
    }

    const key = normalizeMenuItemKey(rawName);
    if (!key) return false;

    const setRef = window.__tyOutOfStockNames;
    if (!setRef || typeof setRef.forEach !== 'function') return false;

    let isOut = false;
    setRef.forEach((item) => {
        const outKey = normalizeMenuItemKey(item);
        if (!outKey) return;
        if (key === outKey || (outKey.length >= 3 && key.includes(outKey))) {
            isOut = true;
        }
    });
    return isOut;
}

document.addEventListener('click', function(event) {
    const target = event.target;
    if (!target || !target.closest) return;

    const actionEl = target.closest(
        'button[onclick*="changeDishQty"], button[onclick*="addToCart"], button[onclick*="adjustBarItemQty"], button[onclick*="addBarItemToCart"], .btn-add-cart'
    );
    if (!actionEl) return;

    const txt = (actionEl.textContent || '').trim();
    const isAddAction = txt.includes('+') || /add|hinzufügen|добав/i.test(txt) || actionEl.matches('button[onclick*="addToCart"], button[onclick*="addBarItemToCart"], .btn-add-cart');
    if (!isAddAction) return;

    if (isCanonicalUnavailable(actionEl)) {
        event.preventDefault();
        event.stopPropagation();
        if (typeof event.stopImmediatePropagation === 'function') {
            event.stopImmediatePropagation();
        }
        if (typeof yamasT === 'function') {
            alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
        } else {
            alert('Это блюдо сейчас недоступно для заказа.');
        }
    }
}, true);


/* === STRICT BOT-SIGNAL UNAVAILABILITY LOCK (TRANSLATION-PROOF) === */
window.__tyLockedOutKeys = window.__tyLockedOutKeys instanceof Set ? window.__tyLockedOutKeys : new Set();

function tyCanonicalKey(val) {
    return String(val || '')
        .replace(/^Bar:\s*/i, '')
        .replace(/\s+/g, ' ')
        .trim()
        .toLowerCase();
}

function tyIsKeyUnavailable(keyOrEl) {
    let raw = '';
    if (typeof keyOrEl === 'string') {
        raw = keyOrEl;
    } else if (keyOrEl && keyOrEl.closest) {
        const card = keyOrEl.closest('[data-canonical-name], .menu-item-card, .bar-item-card, .card');
        if (card) {
            if (card.dataset && card.dataset.canonicalName) {
                raw = card.dataset.canonicalName;
            } else {
                const cap = card.querySelector('[data-canonical-name]');
                if (cap && cap.dataset.canonicalName) {
                    raw = cap.dataset.canonicalName;
                } else {
                    const h = card.querySelector('h5, h6, .card-title');
                    if (h) raw = h.textContent || '';
                }
            }
        }
    }
    const targetKey = tyCanonicalKey(raw);
    if (!targetKey) return false;
    for (const outKey of window.__tyLockedOutKeys) {
        if (!outKey) continue;
        if (targetKey === outKey || (outKey.length >= 3 && targetKey.includes(outKey))) {
            return true;
        }
    }
    return false;
}

function tySyncLockedUnavailableState(outList) {
    const nextLocked = new Set();
    (outList || []).forEach((item) => {
        const k = tyCanonicalKey(item);
        if (k) nextLocked.add(k);
    });
    window.__tyLockedOutKeys = nextLocked;
    window.__tyOutOfStockNames = nextLocked;

    // Если недоступная позиция попала в корзину — убираем её, пока не придёт сигнал возврата в наличии
    if (Array.isArray(typeof cart !== 'undefined' ? cart : null) && cart.length > 0) {
        let changed = false;
        for (let i = cart.length - 1; i >= 0; i--) {
            if (tyIsKeyUnavailable(cart[i].name)) {
                cart.splice(i, 1);
                changed = true;
            }
        }
        if (changed) {
            if (typeof saveCart === 'function') saveCart();
            if (typeof updateCartUI === 'function') updateCartUI();
            if (typeof syncAllPositionCountersFromCart === 'function') syncAllPositionCountersFromCart();
        }
    }

    // Блокируем кнопки добавления на всех карточках, которые сейчас помечены недоступными
    document.querySelectorAll('.menu-item-card, .bar-item-card, .card').forEach((card) => {
        const locked = tyIsKeyUnavailable(card);
        const addBtns = card.querySelectorAll(
            'button[onclick*="changeDishQty"][onclick*=", 1)"], button[onclick*="addToCart"], button[onclick*="adjustBarItemQty"][onclick*=", 1)"], button[onclick*="addBarItemToCart"], .btn-add-cart'
        );
        addBtns.forEach((btn) => {
            if (locked) {
                btn.disabled = true;
                btn.setAttribute('aria-disabled', 'true');
                btn.classList.add('disabled', 'opacity-50');
            } else {
                btn.disabled = false;
                btn.removeAttribute('aria-disabled');
                btn.classList.remove('disabled', 'opacity-50');
            }
        });
    });
}

(function installStrictBotAvailabilityEnforcement() {
    if (typeof window.applyOutOfStockList === 'function' && !window.__tyWrappedApplyOut) {
        window.__tyWrappedApplyOut = true;
        const origApply = window.applyOutOfStockList;
        window.applyOutOfStockList = function(list) {
            const res = origApply.apply(this, arguments);
            tySyncLockedUnavailableState(list || []);
            return res;
        };
    }

    // Перехват любых попыток увеличить/добавить недоступную позицию даже при включённом автопереводе
    document.addEventListener('click', function(e) {
        const btn = e.target && e.target.closest ? e.target.closest('button') : null;
        if (!btn) return;
        const onclickAttr = btn.getAttribute('onclick') || '';
        const isPlusOrAdd =
            /changeDishQty\([^)]*,\s*1\s*\)/.test(onclickAttr) ||
            /adjustBarItemQty\([^)]*,\s*1\s*\)/.test(onclickAttr) ||
            /addToCart|addBarItemToCart|btn-add-cart/.test(onclickAttr) ||
            btn.classList.contains('btn-add-cart');
        if (!isPlusOrAdd) return;

        if (tyIsKeyUnavailable(btn)) {
            e.preventDefault();
            e.stopPropagation();
            if (typeof e.stopImmediatePropagation === 'function') {
                e.stopImmediatePropagation();
            }
            if (typeof yamasT === 'function') {
                alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
            } else {
                alert('Это блюдо сейчас недоступно для заказа.');
            }
        }
    }, true);

    // Наблюдаем за DOM: если автопереводчик браузера меняет разметку, повторно применяем блокировку
    if (typeof MutationObserver !== 'undefined' && document.body && !window.__tyTranslateObserver) {
        let scheduled = null;
        window.__tyTranslateObserver = new MutationObserver(() => {
            if (!window.__tyLockedOutKeys || window.__tyLockedOutKeys.size === 0) return;
            clearTimeout(scheduled);
            scheduled = setTimeout(() => {
                tySyncLockedUnavailableState(Array.from(window.__tyLockedOutKeys));
            }, 60);
        });
        window.__tyTranslateObserver.observe(document.body, {
            childList: true,
            subtree: true,
            characterData: true
        });
    }
})();


/* === CORE BOT UNAVAILABILITY ENFORCEMENT IN CART & QTY === */
if (!(window.__tyBotUnavailableSet instanceof Set)) {
    window.__tyBotUnavailableSet = new Set();
}

function tyNormKey(v) {
    return String(v || '').replace(/^Bar:\s*/i, '').replace(/\s+/g, ' ').trim().toLowerCase();
}

function tyIsBlockedByBot(nameOrEl) {
    let raw = '';
    if (typeof nameOrEl === 'string') {
        raw = nameOrEl;
    } else if (nameOrEl && nameOrEl.closest) {
        const elWithCanon = nameOrEl.closest('[data-ty-canon-name], [data-canonical-name]');
        if (elWithCanon) {
            raw = elWithCanon.getAttribute('data-ty-canon-name') || elWithCanon.getAttribute('data-canonical-name') || '';
        }
        if (!raw) {
            const card = nameOrEl.closest('.menu-item-card, .bar-item-card, .card');
            if (card) {
                const innerCanon = card.querySelector('[data-ty-canon-name], [data-canonical-name]');
                if (innerCanon) {
                    raw = innerCanon.getAttribute('data-ty-canon-name') || innerCanon.getAttribute('data-canonical-name') || '';
                } else {
                    const h = card.querySelector('h5, h6, .card-title');
                    if (h) raw = h.textContent || '';
                }
            }
        }
    }
    const k = tyNormKey(raw);
    if (!k || !window.__tyBotUnavailableSet || window.__tyBotUnavailableSet.size === 0) return false;
    for (const bad of window.__tyBotUnavailableSet) {
        const bKey = tyNormKey(bad);
        if (!bKey) continue;
        if (k === bKey || (bKey.length >= 3 && k.includes(bKey))) {
            return true;
        }
    }
    return false;
}

function tyPurgeBlockedFromCartAndLockButtons() {
    const setRef = window.__tyBotUnavailableSet;
    if (Array.isArray(typeof cart !== 'undefined' ? cart : null) && cart.length > 0 && setRef && setRef.size > 0) {
        for (let i = cart.length - 1; i >= 0; i--) {
            if (tyIsBlockedByBot(cart[i].name)) {
                cart.splice(i, 1);
            }
        }
    }

    document.querySelectorAll('[data-ty-canon-name], [data-canonical-name], .menu-item-card, .bar-item-card, .card').forEach((node) => {
        const blocked = tyIsBlockedByBot(node);
        const plusBtns = node.matches && node.matches('button[onclick*=", 1)"], button[onclick*="addToCart"], button[onclick*="addBarItemToCart"], .btn-add-cart')
            ? [node]
            : Array.from(node.querySelectorAll ? node.querySelectorAll('button[onclick*=", 1)"], button[onclick*="addToCart"], button[onclick*="addBarItemToCart"], .btn-add-cart') : []);
        plusBtns.forEach((b) => {
            if (blocked) {
                b.disabled = true;
                b.setAttribute('aria-disabled', 'true');
                b.classList.add('disabled', 'opacity-50');
            } else {
                b.disabled = false;
                b.removeAttribute('aria-disabled');
                b.classList.remove('disabled', 'opacity-50');
            }
        });
    });
}

if (typeof window.changeDishQty === 'function' && !window.__tyCoreChangeDishWrapped) {
    window.__tyCoreChangeDishWrapped = true;
    const _origChangeDishQty = window.changeDishQty;
    window.changeDishQty = function(name, priceStr, delta) {
        if (Number(delta) > 0 && tyIsBlockedByBot(name)) {
            tyPurgeBlockedFromCartAndLockButtons();
            if (typeof yamasT === 'function') {
                alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
            } else {
                alert('Это блюдо сейчас недоступно для заказа.');
            }
            return;
        }
        const res = _origChangeDishQty.apply(this, arguments);
        tyPurgeBlockedFromCartAndLockButtons();
        return res;
    };
}

if (typeof window.addToCart === 'function' && !window.__tyCoreAddToCartWrapped) {
    window.__tyCoreAddToCartWrapped = true;
    const _origAddToCart = window.addToCart;
    window.addToCart = function(name, priceStr, itemId = null) {
        if (tyIsBlockedByBot(name)) {
            tyPurgeBlockedFromCartAndLockButtons();
            if (typeof yamasT === 'function') {
                alert(yamasT('Dieser Artikel ist derzeit ausverkauft.', 'This item is currently sold out.', 'Это блюдо сейчас недоступно для заказа.'));
            } else {
                alert('Это блюдо сейчас недоступно для заказа.');
            }
            return;
        }
        const res = _origAddToCart.apply(this, arguments);
        tyPurgeBlockedFromCartAndLockButtons();
        return res;
    };
}

if (typeof window.updateCartUI === 'function' && !window.__tyCoreUpdateCartWrapped) {
    window.__tyCoreUpdateCartWrapped = true;
    const _origUpdateCartUI = window.updateCartUI;
    window.updateCartUI = function() {
        tyPurgeBlockedFromCartAndLockButtons();
        const res = _origUpdateCartUI.apply(this, arguments);
        tyPurgeBlockedFromCartAndLockButtons();
        return res;
    };
}


/* === STRICT CART ARRAY SANITIZER AGAINST BOT UNAVAILABLE ITEMS (V3) === */
function tySanitizeCartNow() {
    if (typeof cart === 'undefined' || !Array.isArray(cart)) return false;
    const setRef = window.__tyBotUnavailableSet;
    if (!setRef || typeof setRef.size !== 'number' || setRef.size === 0) return false;
    let removed = false;
    for (let i = cart.length - 1; i >= 0; i--) {
        const item = cart[i];
        if (!item) continue;
        if (typeof tyIsBlockedByBot === 'function' && tyIsBlockedByBot(item.name)) {
            cart.splice(i, 1);
            removed = true;
        }
    }
    return removed;
}

if (typeof window.syncDishQtyBadges === 'function' && !window.__tySyncBadgesSanitized) {
    window.__tySyncBadgesSanitized = true;
    const _origSyncBadges = window.syncDishQtyBadges;
    window.syncDishQtyBadges = function() {
        tySanitizeCartNow();
        return _origSyncBadges.apply(this, arguments);
    };
}

setInterval(() => {
    if (tySanitizeCartNow()) {
        if (typeof updateCartUI === 'function') updateCartUI();
        if (typeof syncDishQtyBadges === 'function') syncDishQtyBadges();
    }
}, 250);
