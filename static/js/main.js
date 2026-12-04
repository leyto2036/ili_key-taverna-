
let _orderSubmissionInFlight = false;
let _completedOrderSignature = '';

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

function addToCart(name, priceStr, itemId = null) {
    let price = parseFloat(String(priceStr).replace('€', '').replace(',', '.').trim());
    if (Number.isNaN(price)) price = 0;
    const parsedId = itemId !== null && itemId !== '' && !Number.isNaN(Number(itemId)) ? Number(itemId) : null;
    let existing = cart.find(i => i.name === name);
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
                        <button type="button" class="cart-dec-btn" title="Уменьшить количество" onclick="event.stopPropagation(); if (typeof removeCartItem === 'function') removeCartItem(${idx}, false);">−</button>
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
    let text = `🪑 Innen: ${indoor}/10 | Terrasse: ${terrace}/10 frei`;
    document.getElementById('tablesBadgeText').innerText = text;
    document.getElementById('modalTablesInfoText').innerText = `Innenbereich: 10 Tische (${indoor} frei). Außen / Terrasse: 10 Tische (${terrace} frei).`;
    
    let modal = bootstrap.Modal.getInstance(document.getElementById('editTablesModal'));
    modal.hide();
}

let toolsVisible = true;
function toggleEditorTools() {
    toolsVisible = !toolsVisible;
    let editTools = document.querySelectorAll('.edit-tool');
    editTools.forEach(el => {
        el.style.display = toolsVisible ? '' : 'none';
    });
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

async function reserveTable(event) {
    if (event) event.preventDefault();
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

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;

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
                guest_email: (document.getElementById('resEmail')?.value || '').trim()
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
        const modalEl = document.getElementById('tablesModal');
        const modal = modalEl && window.bootstrap ? bootstrap.Modal.getInstance(modalEl) : null;
        if (modal) modal.hide();
    } catch (err) {
        alert('Ошибка сети при отправке брони.');
    }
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
    const discount = isPickup ? subtotal * 0.10 : 0;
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
};

let _lastReceiptPlainText = '';

function completeOrderAndGenerateReceipt() {
    if (_orderSubmissionInFlight) {
        return;
    }
    if (!cart || cart.length === 0) {
        alert(yamasT('Warenkorb ist leer', 'Cart is empty', 'Корзина пуста'));
        return;
    }
    const signature = cart.map(i => `${i.id || i.name}:${i.qty}`).join('|');
    if (_completedOrderSignature && _completedOrderSignature === signature) {
        alert(yamasT('Diese Bestellung wurde bereits aufgegeben.', 'This order has already been submitted.', 'Этот заказ уже оформлен.'));
        return;
    }
    _orderSubmissionInFlight = true;
    const checkoutBtns = document.querySelectorAll('[onclick*="openMockPaymentModal"], [onclick*="completeOrderAndGenerateReceipt"]');
    checkoutBtns.forEach(b => { b.disabled = true; });
    const subtotal = cart.reduce((sum, i) => sum + (i.price * i.qty), 0);
    const isPickup = true;
    const discount = subtotal * 0.10;
    const total = Math.max(0, subtotal - discount);
    const paySel = document.getElementById('paymentMethodSelect');
    const payMethod = paySel ? paySel.value : 'Online';
    const orderId = 'TY-' + String(Date.now()).slice(-6);
    const nowStr = new Date().toLocaleString('de-DE');

    const rowsHtml = cart.map(i =>
        `<div class="d-flex justify-content-between mb-1"><span>${i.name} × ${i.qty}</span><strong>${(i.price * i.qty).toFixed(2)} €</strong></div>`
    ).join('');

    const demoEmail = window.TAVERNA_DEMO_EMAIL || '';
    const wantsOnlineStripe = /online|karte|stripe/i.test(payMethod);
    const itemsWithDbId = cart.filter(i => i.id !== null && i.id !== undefined && !Number.isNaN(Number(i.id)));

    const orderSummaryText = [
        `Taverna Yamas — Beleg ${orderId} (Demo)`,
        `Benachrichtigung an: ${demoEmail}`,
        `Datum: ${nowStr}`,
        `Art: ${isPickup ? 'Selbstabholung (-10%)' : 'Lieferung'} | Zahlung: ${payMethod}`,
        ...cart.map(i => `- ${i.name} x${i.qty}: ${(i.price * i.qty).toFixed(2)} €`),
        isPickup ? `Rabatt (-10%): -${discount.toFixed(2)} €` : null,
        `Gesamt: ${total.toFixed(2)} €`
    ].filter(Boolean).join('\n');

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json' };
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;

    fetch('/api/demo/notify', {
        method: 'POST',
        headers,
        body: JSON.stringify({
            kind: isPickup ? 'pickup_order' : 'order',
            recipient: demoEmail,
            order_id: orderId,
            subtotal: subtotal.toFixed(2),
            discount: discount.toFixed(2),
            total: total.toFixed(2),
            summary: orderSummaryText
        })
    })
    .then(async res => {
        const info = await res.json().catch(() => ({}));
        const statusEl = document.getElementById('emailNotifyStatus');
        if (!res.ok || !info.email_sent) {
            const errMsg = info.error || ('HTTP ' + res.status);
            console.warn('Order email not sent:', info.channel || '', errMsg);
            if (statusEl) {
                statusEl.className = 'alert alert-warning py-1 px-2 small mb-2';
                statusEl.textContent = 'E-Mail nicht gesendet (' + (info.channel || 'fehler') + '): ' + errMsg;
            }
        } else if (statusEl) {
            statusEl.className = 'alert alert-success py-1 px-2 small mb-2';
            statusEl.textContent = 'E-Mail gesendet an: ' + (info.recipient || demoEmail);
        }
    })
    .catch(err => {
        console.warn('Order notify request failed:', err);
    });

    if (wantsOnlineStripe && isPickup && itemsWithDbId.length === cart.length && cart.length > 0) {
        fetch('/api/checkout', {
            method: 'POST',
            headers,
            body: JSON.stringify({
                pickup: true,
                items: cart.map(i => ({ id: Number(i.id), quantity: Number(i.qty) }))
            })
        })
        .then(async res => {
            const payload = await res.json().catch(() => ({}));
            if (res.status === 201 && payload.checkout_url) {
                window.location.href = payload.checkout_url;
            }
        })
        .catch(() => {});
    }

    const htmlBody = `
        <div class="mb-2"><strong>Beleg-Nr.:</strong> ${orderId}<br><strong>Datum:</strong> ${nowStr}<br><strong>Taverna Yamas</strong> • Dollmannstr. 27, 81541 München<br><strong>Steuernummer:</strong> 145/205/01127</div>
        <div id="emailNotifyStatus" class="alert alert-secondary py-1 px-2 small mb-2">E-Mail-Versand wird geprüft (${demoEmail})...</div>
        <hr class="my-2">
        <div class="mb-2"><strong>Art:</strong> ${isPickup ? 'Selbstabholung (-10%)' : 'Lieferung'}<br><strong>Zahlung:</strong> ${payMethod}</div>
        <hr class="my-2">
        <div class="mb-2">${rowsHtml}</div>
        <div class="d-flex justify-content-between small text-muted"><span>Zwischensumme:</span><span>${subtotal.toFixed(2)} €</span></div>
        ${isPickup ? `<div class="d-flex justify-content-between small text-success fw-bold"><span>Rabatt Selbstabholung (-10%):</span><span>-${discount.toFixed(2)} €</span></div>` : ''}
        <div class="d-flex justify-content-between fs-6 fw-bold border-top pt-2 mt-1"><span>Gesamtbetrag:</span><span>${total.toFixed(2)} €</span></div>
    `;

    _lastReceiptPlainText = [
        `Taverna Yamas — Beleg ${orderId} (${nowStr})`,
        `Dollmannstr. 27, 81541 München | Steuernummer: 145/205/01127`,
        `Art: ${isPickup ? 'Selbstabholung (-10%)' : 'Lieferung'} | Zahlung: ${payMethod}`,
        ...cart.map(i => `- ${i.name} x${i.qty}: ${(i.price * i.qty).toFixed(2)} €`),
        isPickup ? `Rabatt (-10%): -${discount.toFixed(2)} €` : null,
        `Gesamt: ${total.toFixed(2)} €`
    ].filter(Boolean).join('\n');

    const bodyContainer = document.getElementById('receiptBodyContent');
    if (bodyContainer) bodyContainer.innerHTML = htmlBody;

    const cartModalEl = document.getElementById('cartModal');
    if (cartModalEl && window.bootstrap) {
        const inst = bootstrap.Modal.getInstance(cartModalEl);
        if (inst) inst.hide();
    }
    const receiptModalEl = document.getElementById('receiptModal');
    if (receiptModalEl && window.bootstrap) {
        bootstrap.Modal.getOrCreateInstance(receiptModalEl).show();
    }
    _completedOrderSignature = signature;
    _orderSubmissionInFlight = false;
    checkoutBtns.forEach(b => { b.disabled = false; });
}

function copyReceiptText() {
    if (!_lastReceiptPlainText) return;
    navigator.clipboard?.writeText(_lastReceiptPlainText);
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
            qtyMap.set(item.name, (qtyMap.get(item.name) || 0) + item.qty);
        });
    }
    document.querySelectorAll('[data-dish-qty]').forEach(el => {
        const dishName = el.getAttribute('data-dish-qty');
        const q = qtyMap.get(dishName) || 0;
        el.textContent = String(q);
        el.classList.toggle('is-empty', q === 0);
    });
}

function changeDishQty(name, priceStr, delta) {
    if (Number(delta) > 0 && (typeof _isItemOutOfStock === 'function' && _isItemOutOfStock(name) || typeof _matchesOutOfStockText === 'function' && _matchesOutOfStockText(name))) {
        return;
    }
    const price = parseFloat(String(priceStr).replace('€', '').replace(',', '.').trim()) || 0;
    const idx = cart.findIndex(i => i.name === name);
    if (delta > 0) {
        if (idx >= 0) cart[idx].qty += delta;
        else cart.push({ name, price, qty: delta });
    } else if (delta < 0 && idx >= 0) {
        cart[idx].qty += delta;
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
    const pickupTotal = Math.max(0, subtotal * 0.90);
    const isPickup = typeof getFulfillmentMode === 'function' && getFulfillmentMode() === 'pickup';

    countEl.textContent = String(totalQty);
    subEl.textContent = `${subtotal.toFixed(2)} €`;
    pickupEl.textContent = `${pickupTotal.toFixed(2)} €`;

    if (modeBadgeEl) {
        modeBadgeEl.textContent = isPickup ? 'Abholung (-10%) aktiv' : 'Abholung -10% möglich';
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

function toggleMenuCategory(cat, btnEl) {
    if (activeMenuCategories.has(cat)) {
        activeMenuCategories.delete(cat);
        if (btnEl) {
            btnEl.classList.remove('active', 'btn-warning');
            btnEl.classList.add('btn-outline-warning');
        }
    } else {
        activeMenuCategories.add(cat);
        if (btnEl) {
            btnEl.classList.add('active', 'btn-warning');
            btnEl.classList.remove('btn-outline-warning');
        }
    }
    applyMenuCombinedSort();
}

function applyMenuCombinedSort() {
    const grid = document.getElementById('menuItemsGrid');
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll('.menu-dish-item'));
    cards.sort((a, b) => {
        const aCat = a.dataset.category || 'food';
        const bCat = b.dataset.category || 'food';
        const aMatch = activeMenuCategories.size === 0 ? 1 : (activeMenuCategories.has(aCat) ? 1 : 0);
        const bMatch = activeMenuCategories.size === 0 ? 1 : (activeMenuCategories.has(bCat) ? 1 : 0);
        if (aMatch !== bMatch) return bMatch - aMatch;
        return Number(a.dataset.origIndex || 0) - Number(b.dataset.origIndex || 0);
    });
    cards.forEach((card, idx) => {
        const isMatched = activeMenuCategories.size === 0 || activeMenuCategories.has(card.dataset.category);
        card.style.order = isMatched ? String(idx) : String(1000 + idx);
        card.classList.toggle('d-none', activeMenuCategories.size > 0 && !isMatched);
        card.classList.remove('opacity-50');
        grid.appendChild(card);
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
    const cards = Array.from(grid.querySelectorAll('.menu-dish-item'));
    cards.sort((a, b) => {
        const diff = getDemandScore(b) - getDemandScore(a);
        if (diff !== 0) return diff;
        return Number(a.dataset.origIndex || 0) - Number(b.dataset.origIndex || 0);
    });
    cards.forEach((card, idx) => {
        card.style.order = String(idx);
        grid.appendChild(card);
    });
}

document.addEventListener('DOMContentLoaded', () => {
    sortMenuByDemand();
});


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
    const mockWait = document.getElementById('mockPayWaitLabel');
    if (mockWait) mockWait.textContent = est.text;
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

function openMockPaymentModal() {
    if (!cart || cart.length === 0) {
        alert(yamasT('Warenkorb ist leer', 'Cart is empty', 'Корзина пуста'));
        return;
    }
    const subtotal = cart.reduce((sum, i) => sum + (i.price * i.qty), 0);
    const isPickup = typeof getFulfillmentMode === 'function' ? (getFulfillmentMode() === 'pickup') : false;
    const discount = isPickup ? subtotal * 0.10 : 0;
    const total = Math.max(0, subtotal - discount);
    const paySel = document.getElementById('paymentMethodSelect');
    const payMethod = paySel ? paySel.value : 'Online (Demo)';
    const est = estimateWaitTimeMinutes(cart, isPickup);

    _pendingMockOrder = {
        subtotal,
        isPickup,
        discount,
        total,
        payMethod,
        waitText: est.text,
        orderId: 'TY-' + String(Date.now()).slice(-6),
        nowStr: new Date().toLocaleString('de-DE'),
    };

    const mLabel = document.getElementById('mockPayMethodLabel');
    const dLabel = document.getElementById('mockPayDiscountLabel');
    const wLabel = document.getElementById('mockPayWaitLabel');
    const tLabel = document.getElementById('mockPayTotalLabel');
    if (mLabel) mLabel.textContent = payMethod;
    if (dLabel) dLabel.textContent = isPickup ? `-${discount.toFixed(2)} €` : '0.00 €';
    if (wLabel) wLabel.textContent = est.text;
    if (tLabel) tLabel.textContent = `${total.toFixed(2)} €`;

    const modalEl = document.getElementById('mockPaymentModal');
    if (modalEl && window.bootstrap) {
        const inst = bootstrap.Modal.getOrCreateInstance(modalEl);
        inst.show();
    } else {
        confirmMockPayment();
    }
}

function confirmMockPayment() {
    if (!_pendingMockOrder) {
        openMockPaymentModal();
        return;
    }
    const { subtotal, isPickup, discount, total, payMethod, waitText, orderId, nowStr } = _pendingMockOrder;
    const customerName = (document.getElementById('mockCustomerName')?.value || '').trim() || 'Demo-Gast';
    const demoEmail = window.TAVERNA_DEMO_EMAIL || '';
    const paymentTag = `${payMethod} [FAKE/DEMO PAID]`;

    const payModalEl = document.getElementById('mockPaymentModal');
    if (payModalEl && window.bootstrap) {
        const inst = bootstrap.Modal.getInstance(payModalEl);
        if (inst) inst.hide();
    }

    const orderSummaryText = [
        `Taverna Yamas & Bar — Beleg ${orderId} (Demo-Zahlung)`,
        `Kunde: ${customerName}`,
        `Benachrichtigung an: ${demoEmail}`,
        `Datum: ${nowStr}`,
        `Art: ${isPickup ? 'Selbstabholung (-10%)' : 'Lieferung'} | Zahlung: ${paymentTag}`,
        `Geschätzte Wartezeit: ${waitText}`,
        `Altersbestätigung 18+: ${_ageVerifiedDemo ? 'Ja (ohne Speicherung personenbezogener Daten)' : 'Nicht erforderlich / Standard'}`,
        ...cart.map(i => `- ${i.name} x${i.qty}: ${(i.price * i.qty).toFixed(2)} €`),
        isPickup ? `Rabatt (-10%): -${discount.toFixed(2)} €` : null,
        `Gesamt: ${total.toFixed(2)} €`
    ].filter(Boolean).join('\n');

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const headers = { 'Content-Type': 'application/json' };
    if (csrfMeta && csrfMeta.content) headers['X-CSRFToken'] = csrfMeta.content;

    fetch('/api/demo/notify', {
        method: 'POST',
        headers,
        body: JSON.stringify({
            kind: isPickup ? 'pickup_order' : 'demo_order',
            recipient: demoEmail,
            order_id: orderId,
            subtotal: subtotal.toFixed(2),
            discount: discount.toFixed(2),
            total: total.toFixed(2),
            wait_time: waitText,
            summary: orderSummaryText
        })
    })
    .then(r => r.json().catch(() => ({})))
    .then(info => {
        if (info && info.email_sent) {
            alert(yamasT(`Demo-Zahlung erfolgreich! Bestellung und Beleg an ${demoEmail} gesendet. Voraussichtliche Wartezeit: ${waitText}.`, `Demo payment succeeded! Order and receipt sent to ${demoEmail}. Estimated wait: ${waitText}.`, `Демо-оплата прошла! Заказ и квитанция отправлены на ${demoEmail}. Ориентировочное ожидание: ${waitText}.`));
        }
    })
    .catch(() => {});

    const rowsHtml = cart.map(i =>
        `<div class="d-flex justify-content-between mb-1"><span>${i.name} × ${i.qty}</span><strong>${(i.price * i.qty).toFixed(2)} €</strong></div>`
    ).join('');

    const htmlBody = `
        <div class="mb-2"><strong>Beleg-Nr.:</strong> ${orderId}<br><strong>Datum:</strong> ${nowStr}<br><strong>Kunde:</strong> ${customerName}<br><strong>Taverna Yamas &amp; Bar</strong> • Dollmannstr. 27, 81541 München</div>
        <div class="alert alert-success py-1 px-2 small mb-2">Demo-Zahlung bestätigt • Почта: <strong>${demoEmail}</strong> • Ожидание: <strong>${waitText}</strong></div>
        <hr class="my-2">
        <div class="mb-2"><strong>Art:</strong> ${isPickup ? 'Selbstabholung (-10%)' : 'Lieferung'}<br><strong>Zahlung:</strong> ${paymentTag}</div>${_ageVerifiedDemo ? '<br><strong>18+ Check:</strong> Отмечено (данные не сохраняются)' : ''}
        <hr class="my-2">
        ${rowsHtml}
        <hr class="my-2">
        <div class="d-flex justify-content-between small"><span>Zwischensumme</span><span>${subtotal.toFixed(2)} €</span></div>
        ${isPickup ? `<div class="d-flex justify-content-between small text-success fw-bold"><span>Rabatt Selbstabholung (-10%)</span><span>-${discount.toFixed(2)} €</span></div>` : ''}
        <div class="d-flex justify-content-between fs-6 fw-bold mt-1"><span>Gesamt</span><span>${total.toFixed(2)} €</span></div>
    `;

    _lastReceiptPlainText = orderSummaryText;
    const bodyEl = document.getElementById('receiptBodyContent');
    if (bodyEl) bodyEl.innerHTML = htmlBody;
    const recEl = document.getElementById('receiptModal');
    if (recEl && window.bootstrap) {
        bootstrap.Modal.getOrCreateInstance(recEl).show();
    }
        try {
            if (typeof cart !== 'undefined' && Array.isArray(cart)) {
                cart.length = 0;
            } else {
                cart = [];
            }
            window.cart = cart;
            ['taverna_cart', 'taverna_cart_backup', 'taverna_cart_ts', 'cart'].forEach(k => {
                try { localStorage.removeItem(k); } catch (e) {}
                try { sessionStorage.removeItem(k); } catch (e) {}
            });
            if (typeof updateCartUI === 'function') updateCartUI();
            if (typeof syncDishQtyBadges === 'function') syncDishQtyBadges();
        } catch (e) {}
    _pendingMockOrder = null;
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
    steuernummer: '145/205/01127',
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

        const parsedId = (itemId !== null && itemId !== '' && !Number.isNaN(Number(itemId))) ? Number(itemId) : null;
        const cleanName = String(name || yamasT('Gericht', 'Dish', 'Блюдо')).trim();
        if (_isItemOutOfStock(cleanName) || _matchesOutOfStockText(cleanName)) {
            return;
        }

        const existing = targetCart.find(i => i && i.name === cleanName);
        if (existing) {
            existing.qty = (Number(existing.qty) || 1) + 1;
            if (existing.id == null && parsedId != null) existing.id = parsedId;
        } else {
            targetCart.push({ id: parsedId, name: cleanName, price, qty: 1 });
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
                        <button type="button" class="btn btn-sm btn-outline-danger py-0 px-2" data-remove-cart-idx="${idx}" data-remove-whole="1" onclick="removeCartItem(${idx}, true)" title="Удалить блюдо">&times;</button>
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
function applyTavernaThemeMode(mode) {
    const targetMode = mode === 'dark' ? 'dark' : 'light';
    document.body.setAttribute('data-theme', targetMode);
    document.body.classList.toggle('dark-theme', targetMode === 'dark');
    document.body.classList.toggle('light-theme', targetMode === 'light');
    try {
        tavernaStorageSet('taverna_theme_mode', targetMode);
    } catch (e) {}
    const bulb = document.getElementById('themeBulbToggle');
    if (bulb) {
        bulb.textContent = targetMode === 'dark' ? '💡' : '🌙';
        bulb.title = targetMode === 'dark' ? 'Включить светлую тему (День)' : 'Включить тёмную тему (Ночь)';
    }
}

function toggleTavernaTheme() {
    const current = document.body.getAttribute('data-theme') || 'light';
    applyTavernaThemeMode(current === 'light' ? 'dark' : 'light');
}

function syncAllPositionCountersFromCart() {
    const qtyByName = new Map();
    if (Array.isArray(typeof cart !== 'undefined' ? cart : null)) {
        cart.forEach((item) => {
            const key = String(item.name || '').trim();
            if (!key) return;
            qtyByName.set(key, (qtyByName.get(key) || 0) + (Number(item.qty) || 0));
        });
    }

    document.querySelectorAll('[data-dish-qty]').forEach((el) => {
        const key = String(el.getAttribute('data-dish-qty') || '').trim();
        const q = qtyByName.get(key) || 0;
        el.textContent = String(q);
        el.classList.toggle('is-empty', q === 0);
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
        let saved = null;
        try {
            saved = tavernaStorageGet('taverna_theme_mode');
        } catch (e) {}
        applyTavernaThemeMode(saved === 'dark' ? 'dark' : 'light');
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

    if (typeof window.openMockPaymentModal === 'function' && !window.__tyOpenPaySynced) {
        window.__tyOpenPaySynced = true;
        const origOpenPay = window.openMockPaymentModal;
        window.openMockPaymentModal = async function(...args) {
            try {
                const res = await fetch('/api/menu/availability', { cache: 'no-store' });
                if (res && res.ok) {
                    const data = await res.json();
                    const outList = (data && data.ok && Array.isArray(data.out_of_stock)) ? data.out_of_stock : [];
                    if (typeof applyOutOfStockList === 'function') {
                        applyOutOfStockList(outList);
                    }
                    window.__tyOutOfStockNames = new Set(
                        outList.map(x => String(x || '').trim().toLowerCase()).filter(Boolean)
                    );

                    if (Array.isArray(typeof cart !== 'undefined' ? cart : null) && cart.length > 0) {
                        const removedNames = [];
                        for (let i = cart.length - 1; i >= 0; i--) {
                            if (isItemMarkedUnavailable(cart[i].name)) {
                                removedNames.push(cart[i].name);
                                cart.splice(i, 1);
                            }
                        }
                        if (removedNames.length > 0) {
                            if (typeof saveCart === 'function') saveCart();
                            if (typeof updateCartUI === 'function') updateCartUI();
                            alert(
                                yamasT(
                                    'Folgende Artikel sind nicht mehr verfügbar und wurden aus dem Warenkorb entfernt: ',
                                    'The following items are no longer available and were removed from the cart: ',
                                    'Следующие позиции сейчас недоступны и убраны из корзины: '
                                ) + removedNames.join(', ')
                            );
                            if (cart.length === 0) return;
                        }
                    }
                }
            } catch (e) {
                console.warn('Availability check before checkout failed:', e);
            }
            return origOpenPay.apply(this, args);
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
