const $ = id => document.getElementById(id);
let tokens;
try { tokens = JSON.parse(sessionStorage.getItem('medibox-session')); } catch { tokens = null; }
let tab = 'kit';
let page = 1;
let next = null;
let previous = null;
let requestNumber = 0;
const kinds = {expiring: 'Термін спливає', expired: 'Термін минув', low_stock: 'Малий залишок'};
const actions = {add: 'Додавання', edit: 'Редагування', use: 'Використання', delete: 'Видалення'};
const date = value => new Date(value).toLocaleString('uk-UA', {dateStyle: 'short', timeStyle: 'short'});

function saveSession() {
  if (tokens) sessionStorage.setItem('medibox-session', JSON.stringify(tokens));
  else sessionStorage.removeItem('medibox-session');
}

function logout(message = '') {
  tokens = null;
  saveSession();
  requestNumber++;
  $('workspace').hidden = true;
  $('account').hidden = true;
  $('login-panel').hidden = false;
  $('password').value = '';
  $('content').replaceChildren();
  for (const dialog of $('workspace').querySelectorAll('dialog')) dialog.close();
  for (const form of $('workspace').querySelectorAll('form')) form.reset();
  for (const text of $('workspace').querySelectorAll('form p')) text.textContent = '';
  fillMedicines([]);
  $('assistant-result').replaceChildren();
  $('login-error').textContent = message;
}

async function api(url, options = {}, retry = true) {
  const session = tokens;
  const json = options.body ? {'Content-Type': 'application/json'} : {};
  const response = await fetch(url, {...options, headers: {...options.headers, ...json, Authorization: `Bearer ${tokens?.access}`}});
  if (tokens !== session) throw new Error('Сесію змінено.');
  if (response.status === 401 && retry && tokens?.refresh) {
    const refreshed = await fetch('/api/token/refresh/', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({refresh: tokens.refresh})});
    if (refreshed.ok && tokens === session && tokens) {
      const data = await refreshed.json();
      if (tokens !== session) throw new Error('Сесію змінено.');
      tokens.access = data.access;
      saveSession();
      return api(url, options, false);
    }
  }
  if (response.status === 401) {
    logout('Сесію завершено. Увійдіть ще раз.');
    throw new Error('Потрібно увійти знову.');
  }
  if (!response.ok) {
    const details = [400, 403, 409, 503].includes(response.status) ? errorText(await response.json().catch(() => null)) : '';
    const fallback = {404: 'Запис не знайдено або доступ втрачено.', 429: 'Порадник приймає до 10 запитів на годину. Спробуйте пізніше.'}[response.status];
    throw new Error(details || fallback || 'Не вдалося виконати запит. Спробуйте ще раз.');
  }
  return response.json();
}

function errorText(data) {
  if (!data || typeof data !== 'object') return '';
  const text = Object.values(data).flat().filter(value => typeof value === 'string').join(' ');
  return data.available === undefined ? text : `${text} Доступно: ${data.available}.`;
}

const post = (url, body = {}) => api(url, {method: 'POST', body: JSON.stringify(body)});

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function renderHistory(items) {
  const wrapper = node('div', undefined, 'table-wrap');
  const table = node('table');
  const head = node('thead');
  const headings = node('tr');
  for (const title of ['Дата', 'Дія', 'Препарат', 'Зміна', 'Залишок упаковки', 'Користувач', 'Коментар']) headings.append(node('th', title));
  head.append(headings);
  const body = node('tbody');
  for (const item of items) {
    const row = node('tr');
    const values = [date(item.created_at), actions[item.type] || item.type, item.medicine_name || 'Без препарату', item.delta > 0 ? `+${item.delta}` : item.delta, item.quantity_after ?? '—', item.user ? `№${item.user}` : 'Видалений', item.comment || '—'];
    values.forEach((value, index) => row.append(node('td', value, index === 2 || index === 6 ? 'wrap' : '')));
    body.append(row);
  }
  table.append(head, body);
  wrapper.append(table);
  return wrapper;
}

function renderNotifications(items) {
  const list = node('div');
  for (const item of items) {
    const card = node('article', undefined, `notice ${item.kind}${item.is_read ? ' read' : ''}`);
    const info = node('div');
    info.append(node('span', kinds[item.kind] || item.kind, `badge ${item.kind}`), node('h2', item.message), node('p', `${date(item.created_at)}, ${optionText('kit', String(item.kit))}`, 'meta'));
    card.append(info);
    if (item.is_read) card.append(node('span', 'Прочитано', 'badge read'));
    else {
      const button = node('button', 'Позначити прочитаним', 'ghost');
      button.addEventListener('click', async () => {
        button.disabled = true;
        try {
          await api(`/api/notifications/${item.id}/read/`, {method: 'POST'});
          await load();
        } catch (error) { $('error').textContent = error.message; button.disabled = false; }
      });
      card.append(button);
    }
    list.append(card);
  }
  return list;
}

const today = () => new Date().toLocaleDateString('sv');
const optionText = (select, value) => [...$(select).options].find(option => option.value === value)?.textContent || value;

const day = iso => iso.split('-').reverse().join('.');

function openDialog(id, medicine) {
  const select = $(id).querySelector('select');
  if (medicine) select.value = medicine.id;
  $(id).showModal();
  $(id).querySelector(medicine ? 'input' : 'input, select').focus();
}

function stockCell(left, medicine) {
  const low = !left || left < medicine.min_quantity;
  const cell = node('div', undefined, low ? 'low' : '');
  cell.append(node('span', `${left} ${optionText('medicine-unit', medicine.unit)}`, 'amount'));
  if (low) cell.append(node('span', left ? 'мало' : 'закінчились', 'badge low'));
  if (medicine.min_quantity) {
    const scale = Math.max(left, medicine.min_quantity * 2);
    const gauge = node('div', undefined, 'gauge');
    const fill = node('span');
    const mark = node('i');
    fill.style.width = `${left / scale * 100}%`;
    mark.style.left = `${medicine.min_quantity / scale * 100}%`;
    gauge.append(fill, mark);
    cell.append(gauge, node('span', `мінімум ${medicine.min_quantity}`, 'sub'));
  }
  return cell;
}

function expiryCell(usable, all) {
  const cell = node('div');
  const soon = new Date(Date.now() + 7 * 864e5).toLocaleDateString('sv');
  if (usable[0]) cell.append(node('span', day(usable[0].expires_on)));
  if (usable[0]?.expires_on <= soon) cell.append(node('span', 'скоро спливає', 'badge'));
  if (all.some(item => item.quantity > 0 && item.expires_on < today())) cell.append(node('span', 'є прострочені', 'badge expired'));
  if (!cell.childNodes.length) cell.append(node('span', '—', 'muted'));
  return cell;
}

function renderMedicines(medicines, packages) {
  const list = node('div', undefined, 'stock');
  const head = node('div', undefined, 'stock-row head');
  for (const title of ['Ліки', 'Залишок', 'Найближчий термін', '']) head.append(node('span', title));
  list.append(head);
  const buy = [];
  const expired = [];
  medicines.forEach((medicine, index) => {
    const usable = packages[index].filter(item => item.expires_on >= today() && item.quantity > 0);
    const left = usable.reduce((sum, item) => sum + item.quantity, 0);
    const row = node('div', undefined, 'stock-row');
    const name = node('div', medicine.name, 'name');
    name.append(node('span', optionText('medicine-type', medicine.form), 'sub'));
    const buttons = node('div', undefined, 'row-actions');
    const take = node('button', 'Взяти');
    take.disabled = !left;
    take.setAttribute('aria-label', `Взяти ${medicine.name}`);
    take.addEventListener('click', () => openDialog('use-dialog', medicine));
    const add = node('button', '+ упаковка', 'ghost');
    add.setAttribute('aria-label', `Додати упаковку ${medicine.name}`);
    add.addEventListener('click', () => openDialog('package-dialog', medicine));
    buttons.append(take, add);
    row.append(name, stockCell(left, medicine), expiryCell(usable, packages[index]), buttons);
    list.append(row);
    if (!left || left < medicine.min_quantity) buy.push(medicine.name);
    if (packages[index].some(item => item.quantity > 0 && item.expires_on < today())) expired.push(medicine.name);
  });
  const hints = [];
  if (buy.length) hints.push(node('p', `Варто докупити: ${buy.join(', ')}.`, 'hint'));
  if (expired.length) hints.push(node('p', `Є прострочені упаковки: ${expired.join(', ')}. Не приймайте їх.`, 'hint expired'));
  return [...hints, list];
}

function renderInvitation(invitation) {
  const card = node('article', undefined, 'notice invite');
  const info = node('div');
  info.append(node('span', 'Запрошення', 'badge'), node('h2', `Аптечка «${invitation.kit_name}»`));
  const buttons = node('div', undefined, 'actions-row');
  for (const [answer, title] of [['accept', 'Прийняти'], ['decline', 'Відхилити']]) {
    const button = node('button', title, answer === 'accept' ? '' : 'ghost');
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await post(`/api/invitations/${invitation.id}/${answer}/`);
        await loadKits(answer === 'accept' ? invitation.kit : $('kit').value);
        await load();
      } catch (error) { $('error').textContent = error.message; button.disabled = false; }
    });
    buttons.append(button);
  }
  card.append(info, buttons);
  return card;
}

function fillMedicines(medicines) {
  for (const id of ['package-medicine', 'use-medicine']) {
    const selected = $(id).value;
    $(id).replaceChildren(...medicines.map(medicine => {
      const option = node('option', `${medicine.name} (${optionText('medicine-type', medicine.form).toLowerCase()})`);
      option.value = medicine.id;
      return option;
    }));
    if (medicines.some(medicine => String(medicine.id) === selected)) $(id).value = selected;
  }
}

async function renderKit(current) {
  const kit = $('kit').value;
  const invitations = (await api('/api/invitations/')).filter(item => item.status === 'pending');
  if (current !== requestNumber) return;
  invitations.forEach(item => $('content').append(renderInvitation(item)));
  $('package-expires').min = $('medicine-expires').min = today();
  const medicines = kit ? await api(`/api/kits/${kit}/medicines/`) : [];
  const packages = await Promise.all(medicines.map(medicine => api(`/api/kits/${kit}/medicines/${medicine.id}/packages/`)));
  if (current !== requestNumber) return;
  $('status').textContent = '';
  fillMedicines(medicines);
  if (!kit) $('content').append(node('div', 'У вас ще немає аптечки. Створіть її в розділі «Нова аптечка» або попросіть близьких запросити вас.', 'empty'));
  else if (!medicines.length) {
    const empty = node('div', 'Тут поки порожньо. Додайте перші ліки: назву, скільки є і до якого числа вони придатні.', 'empty');
    const start = node('button', '+ Додати ліки');
    start.addEventListener('click', () => openDialog('medicine-dialog'));
    empty.append(start);
    $('content').append(empty);
  } else $('content').append(...renderMedicines(medicines, packages));
}

async function load() {
  const current = ++requestNumber;
  $('assistant').hidden = $('add-medicine').hidden = tab !== 'kit' || !$('kit').value;
  if ($('assistant-result').dataset.kit !== $('kit').value) $('assistant-result').replaceChildren();
  $('error').textContent = '';
  $('status').textContent = 'Завантаження…';
  $('pagination').hidden = true;
  $('content').setAttribute('aria-busy', 'true');
  $('content').replaceChildren();
  try {
    if (tab === 'kit') {
      await renderKit(current);
      return;
    }
    if (tab === 'history' && !$('kit').value) {
      $('content').append(node('div', 'Немає доступних аптечок. Власник може запросити вас до аптечки.', 'empty'));
      $('status').textContent = '';
      return;
    }
    const url = tab === 'history' ? `/api/kits/${$('kit').value}/operations/?page=${page}` : `/api/notifications/?page=${page}`;
    const data = await api(url);
    if (current !== requestNumber) return;
    next = data.next;
    previous = data.previous;
    $('status').textContent = `Усього записів: ${data.count}`;
    if (data.results.length) $('content').append(tab === 'history' ? renderHistory(data.results) : renderNotifications(data.results));
    else $('content').append(node('div', tab === 'history' ? 'Історія поки порожня. Тут з’являться зміни препаратів, упаковок і списання.' : 'Сповіщень поки немає.', 'empty'));
    $('pagination').hidden = !next && !previous;
    $('previous').disabled = !previous;
    $('next').disabled = !next;
    $('page-label').textContent = `Сторінка ${page}`;
  } catch (error) {
    if (current === requestNumber) { $('status').textContent = ''; $('error').textContent = error.message; }
  } finally {
    if (current === requestNumber) $('content').setAttribute('aria-busy', 'false');
  }
}

async function openWorkspace() {
  $('login-panel').hidden = true;
  $('workspace').hidden = false;
  $('account').hidden = false;
  const userId = JSON.parse(atob(tokens.access.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).user_id;
  $('username').textContent = tokens.username;
  $('user-id').textContent = `ID ${userId}`;
  $('user-id').title = 'Назвіть цей номер власнику аптечки, щоб він вас запросив.';
  $('error').textContent = '';
  $('kit').replaceChildren(node('option', 'Завантаження…'));
  $('kit').firstChild.value = '';
  try {
    await loadKits();
    await load();
  } catch (error) { $('error').textContent = error.message; }
}

async function loadKits(selected) {
  const kits = await api('/api/kits/');
  if (!tokens) return;
  $('kit').replaceChildren(node('option', 'Оберіть аптечку'));
  $('kit').firstChild.value = '';
  for (const kit of kits) {
    const option = node('option', kit.name);
    option.value = kit.id;
    $('kit').append(option);
  }
  const found = kits.find(kit => String(kit.id) === String(selected)) || kits[0];
  if (found) $('kit').value = found.id;
}

function kitId() {
  if (!$('kit').value) throw new Error('Спочатку створіть або оберіть аптечку.');
  return $('kit').value;
}

function onSubmit(id, send) {
  const form = $(id);
  const message = node('p', '', 'error');
  message.setAttribute('role', 'status');
  const dialog = form.closest('dialog');
  if (dialog) form.querySelector('.dialog-actions').before(message);
  else form.append(message);
  dialog?.addEventListener('close', () => { form.reset(); message.textContent = ''; });
  dialog?.addEventListener('cancel', event => { if (form.dataset.busy) event.preventDefault(); });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('[type=submit]');
    const cancel = form.querySelector('.dialog-actions .ghost');
    button.disabled = true;
    if (cancel) cancel.disabled = true;
    form.dataset.busy = '1';
    message.textContent = '';
    try {
      const done = await send();
      form.reset();
      dialog?.close();
      await load();
      if (dialog) $('status').textContent = done;
      else {
        message.className = 'muted';
        message.textContent = done;
      }
    } catch (error) {
      message.className = 'error';
      message.textContent = error.message;
    } finally {
      button.disabled = false;
      if (cancel) cancel.disabled = false;
      delete form.dataset.busy;
    }
  });
}

onSubmit('kit-form', async () => {
  const kit = await post('/api/kits/', {name: $('kit-name').value});
  await loadKits(kit.id);
  return 'Аптечку створено.';
});
onSubmit('invite-form', async () => {
  const value = $('invite-username').value.trim();
  await post(`/api/kits/${kitId()}/invite/`, /^\d+$/.test(value) ? {user_id: Number(value)} : {username: value});
  return 'Запрошення надіслано.';
});
onSubmit('medicine-form', async () => {
  const kit = kitId();
  const pack = {quantity: Number($('medicine-quantity').value), expires_on: $('medicine-expires').value};
  const medicine = await post(`/api/kits/${kit}/medicines/`, {
    name: $('medicine-name').value.trim(), form: $('medicine-type').value,
    unit: $('medicine-unit').value, min_quantity: Number($('medicine-min').value),
  });
  try {
    await post(`/api/kits/${kit}/medicines/${medicine.id}/packages/`, pack);
  } catch {
    return `${medicine.name}: ліки додано, а упаковку ні. Додайте її кнопкою «+ упаковка».`;
  }
  return `${medicine.name}: ліки додано.`;
});
const units = {syrup: 'ml', drops: 'ml', spray: 'ml', injection: 'ml', ointment: 'g', powder: 'g'};
$('medicine-type').addEventListener('change', () => { $('medicine-unit').value = units[$('medicine-type').value] || 'pcs'; });
$('add-medicine').addEventListener('click', () => openDialog('medicine-dialog'));
for (const cancel of document.querySelectorAll('dialog .ghost')) cancel.addEventListener('click', () => cancel.closest('dialog').close());
onSubmit('package-form', async () => {
  await post(`/api/kits/${kitId()}/medicines/${$('package-medicine').value}/packages/`, {
    quantity: Number($('package-quantity').value), expires_on: $('package-expires').value,
  });
  return 'Упаковку додано.';
});
onSubmit('use-form', async () => {
  const name = optionText('use-medicine', $('use-medicine').value);
  const result = await post(`/api/kits/${kitId()}/medicines/${$('use-medicine').value}/use/`, {
    amount: Number($('use-amount').value), comment: $('use-comment').value,
  });
  return `${name}: взято ${result.amount}, залишилось ${result.remaining}.`;
});

$('register-button').addEventListener('click', async () => {
  if (!$('login-form').reportValidity()) return;
  $('register-button').disabled = true;
  $('login-error').textContent = '';
  try {
    const response = await fetch('/api/auth/register/', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: $('login').value.trim(), password: $('password').value})});
    const data = await response.json().catch(() => null);
    if (!response.ok) throw new Error(errorText(data) || 'Не вдалося зареєструватися.');
    $('login').value = data.username;
    $('login-form').requestSubmit();
  } catch (error) { $('login-error').textContent = error.message; }
  finally { $('register-button').disabled = false; }
});

$('login-form').addEventListener('submit', async event => {
  event.preventDefault();
  $('login-button').disabled = true;
  $('login-error').textContent = '';
  try {
    const username = $('login').value.trim();
    const response = await fetch('/api/token/', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username, password: $('password').value})});
    if (!response.ok) throw new Error(response.status === 401 ? 'Неправильне ім’я користувача або пароль.' : 'Не вдалося увійти. Спробуйте ще раз.');
    tokens = {...await response.json(), username};
    saveSession();
    $('password').value = '';
    page = 1;
    await openWorkspace();
  } catch (error) { $('login-error').textContent = error.message; }
  finally { $('login-button').disabled = false; }
});
$('logout').addEventListener('click', () => logout());
function selectTab(value) {
  tab = value;
  page = 1;
  for (const name of ['kit', 'history', 'notifications']) $(`${name}-tab`).setAttribute('aria-pressed', String(value === name));
  $('history-controls').hidden = value === 'notifications';
  $('kit-panel').hidden = value !== 'kit';
  $('page-title').textContent = $(`${value}-tab`).textContent;
  load();
}
$('kit-tab').addEventListener('click', () => selectTab('kit'));
$('history-tab').addEventListener('click', () => selectTab('history'));
$('notifications-tab').addEventListener('click', () => selectTab('notifications'));
$('kit').addEventListener('change', () => { page = 1; load(); });

function adviceNodes(advice) {
  const items = [];
  if (advice.urgent) items.push(node('p', ['Зверніться по допомогу негайно.', ...advice.red_flags].join(' '), 'urgent'));
  else if (advice.see_doctor) items.push(node('p', 'Варто показатися лікарю.', 'urgent'));
  items.push(node('p', advice.summary));
  for (const match of advice.matches) {
    const item = node('p');
    item.append(node('strong', match.name), `: ${match.reason}`, node('span', match.cautions, 'sub'));
    items.push(item);
  }
  if (advice.ask_pharmacist.length) items.push(node('p', `Можна запитати в аптеці: ${advice.ask_pharmacist.join(', ')}.`, 'muted'));
  items.push(node('p', advice.disclaimer, 'muted'));
  return items;
}

for (const chip of document.querySelectorAll('.chips button')) {
  chip.addEventListener('click', () => { $('assistant-symptoms').value = chip.textContent; $('assistant-symptoms').focus(); });
}

$('assistant-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = $('assistant-form').querySelector('[type=submit]');
  const result = $('assistant-result');
  const kit = $('kit').value;
  const session = tokens;
  const show = (...items) => { if (kit === $('kit').value && session === tokens) result.replaceChildren(...items); };
  button.disabled = true;
  button.textContent = 'Шукаю пораду…';
  result.dataset.kit = kit;
  show(node('p', 'Добираю ліки з аптечки. Це може зайняти до 30 секунд.', 'muted'));
  try {
    const advice = await post(`/api/kits/${kitId()}/assistant/`, {
      symptoms: $('assistant-symptoms').value, for_child: $('assistant-child').checked,
    });
    show(...adviceNodes(advice));
    result.scrollIntoView({behavior: 'smooth', block: 'nearest'});
  } catch (error) {
    show(node('p', error.message, 'error'));
  } finally {
    button.disabled = false;
    button.textContent = 'Отримати пораду';
  }
});
$('refresh').addEventListener('click', () => loadKits($('kit').value).then(load, load));
$('previous').addEventListener('click', () => { if (previous) { page--; load(); } });
$('next').addEventListener('click', () => { if (next) { page++; load(); } });
if (tokens?.access && tokens?.refresh) openWorkspace();
else logout();
