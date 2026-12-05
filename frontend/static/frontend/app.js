const $ = id => document.getElementById(id);
let tokens;
try { tokens = JSON.parse(sessionStorage.getItem('medibox-session')); } catch { tokens = null; }
let tab = 'history';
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
  $('login-error').textContent = message;
}

async function api(url, options = {}, retry = true) {
  const session = tokens;
  const response = await fetch(url, {...options, headers: {...options.headers, Authorization: `Bearer ${tokens?.access}`}});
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
  if (!response.ok) throw new Error(response.status === 404 ? 'Запис не знайдено або доступ втрачено.' : 'Не вдалося виконати запит. Спробуйте ще раз.');
  return response.json();
}

function errorText(data) {
  if (!data || typeof data !== 'object') return '';
  return Object.values(data).flat().filter(value => typeof value === 'string').join(' ');
}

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
    const card = node('article', undefined, `card notice${item.is_read ? ' read' : ''}`);
    const info = node('div');
    info.append(node('span', kinds[item.kind] || item.kind, `badge ${item.kind}`), node('h2', item.message), node('p', `${date(item.created_at)} · Аптечка №${item.kit}`, 'meta'));
    card.append(info);
    if (item.is_read) card.append(node('span', 'Прочитано', 'badge read'));
    else {
      const button = node('button', 'Прочитано', 'secondary');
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

async function load() {
  const current = ++requestNumber;
  $('error').textContent = '';
  $('status').textContent = 'Завантаження…';
  $('pagination').hidden = true;
  $('content').setAttribute('aria-busy', 'true');
  $('content').replaceChildren();
  try {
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
  $('username').textContent = tokens.username;
  $('error').textContent = '';
  $('kit').replaceChildren(node('option', 'Завантаження…'));
  $('kit').firstChild.value = '';
  try {
    const kits = await api('/api/kits/');
    if (!tokens) return;
    $('kit').replaceChildren(node('option', 'Оберіть аптечку'));
    $('kit').firstChild.value = '';
    for (const kit of kits) {
      const option = node('option', kit.name);
      option.value = kit.id;
      $('kit').append(option);
    }
    if (kits.length) $('kit').value = kits[0].id;
    await load();
  } catch (error) { $('error').textContent = error.message; }
}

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
  $('history-tab').setAttribute('aria-pressed', String(value === 'history'));
  $('notifications-tab').setAttribute('aria-pressed', String(value === 'notifications'));
  $('history-controls').hidden = value !== 'history';
  load();
}
$('history-tab').addEventListener('click', () => selectTab('history'));
$('notifications-tab').addEventListener('click', () => selectTab('notifications'));
$('kit').addEventListener('change', () => { page = 1; load(); });
$('refresh').addEventListener('click', () => load());
$('previous').addEventListener('click', () => { if (previous) { page--; load(); } });
$('next').addEventListener('click', () => { if (next) { page++; load(); } });
if (tokens?.access && tokens?.refresh) openWorkspace();
else logout();
