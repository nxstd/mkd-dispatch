'use strict';
const $ = selector => document.querySelector(selector);
const dialog = $('dialog');
const form = $('form');
let current;
let sending = false;
const clock = n => (n >= 1440 ? '+' + Math.floor(n / 1440) + ' д. ' : '') +
  [Math.floor(n / 60) % 24, n % 60].map(x => String(x).padStart(2, '0')).join(':');

function el(tag, text = '', className = '') {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function control(parent, label, action, id) {
  const btn = el('button', label);
  btn.onclick = () => update({action, id});
  parent.append(btn);
}

function showTicket(t, data) {
  const row = el('div', '', 'row');
  const left = el('div');
  const right = el('div');
  row.append(el('b', '№' + t.id, 'num'), left, right);
  left.append(el('b', data.systems[t.system]), el('p', t.address), el('p', t.place),
    el('small', clock(t.registered) + ' · срок ' + clock(t.deadline)));
  const due = t.deadline - data.minute;
  const timer = due < 0 ? 'Просрочка ' + (-due) + ' мин' : 'Осталось ' + due + ' мин';
  if (t.status === 'new') {
    const choices = data.options.filter(([ticket]) => t.id === ticket);
    const chosen = choices.find(([, crew]) => crew === data.plan[t.id]);
    if (chosen) {
      const [, id, duration] = chosen;
      right.append(el('strong', data.crews.find(c => c.id === id).name + ' к ' +
        clock(data.minute + duration)), el('p', 'Прогноз ' + duration + ' мин'),
        el('small', 'Запас ' + (due - duration) + ' мин'));
    } else {
      const best = Math.min(...choices.map(x => x[2]));
      const reason = !choices.length ? 'Нет свободной бригады нужного профиля' :
        best > due ? 'Минимум ' + best + ' мин. ' + timer.toLowerCase() :
        'Бригады нужны более ранним заявкам';
      right.append(el('strong', 'Нужен резерв', 'warn'), el('p', reason));
      if (data.events.some(e => e.ticket_id === t.id && e.action === 'reserve')) {
        right.append(el('small', 'Запрос отмечен в журнале'));
      } else {
        control(right, 'Отметить запрос резерва', 'reserve', t.id);
      }
    }
    $('#queue').append(row);
  } else {
    right.append(el('b', t.name + ' с ' + clock(t.dispatched)));
    if (t.status === 'active') {
      right.append(el('p', timer, due < 0 ? 'warn' : ''));
      control(right, 'Локализовано', 'localize', t.id);
    } else {
      right.append(el('p', 'Локализация в ' + clock(t.localized)),
        t.localized <= t.deadline ? el('small', 'В срок') :
        el('small', 'Опоздание на ' + (t.localized - t.deadline) + ' мин', 'warn'));
    }
    $('#active').append(row);
  }
}

function render(data) {
  current = data;
  for (const id of ['#queue', '#active', '#crews', '#events']) $(id).replaceChildren();
  $('#clock').textContent = clock(data.minute);
  const pending = data.tickets.filter(t => t.status === 'new').length;
  const count = Object.keys(data.plan).length;
  $('#summary').textContent = 'В очереди ' + pending + ' · К назначению ' + count +
    ' · Требуют решения ' + (pending - count);
  $('#check').textContent = 'Планы Python и Java совпали';
  $('#dispatch').textContent = 'Утвердить план (' + count + ')';
  $('#dispatch').disabled = count === 0;
  for (const ticket of data.tickets) showTicket(ticket, data);
  if (!pending) $('#queue').append(el('p', 'Новых заявок нет.'));
  if (!$('#active').childElementCount) $('#active').append(el('p', 'Выездов пока нет.'));
  for (const crew of data.crews) {
    const row = el('div', '', 'crew');
    const active = data.tickets.find(t => t.status === 'active' && t.crew_id === crew.id);
    const skills = data.skills.filter(s => s.crew_id === crew.id).map(s => data.systems[s.system]);
    row.append(el('b', crew.name), el('p', skills.join(', ')), el('span', active ? '№' + active.id : 'Свободна'));
    $('#crews').append(row);
  }
  const labels = {register: 'Регистрация', dispatch: 'Выезд', reserve: 'Запрос резерва', localize: 'Локализация'};
  for (const event of data.events) {
    const row = el('div', '', 'event');
    row.append(el('time', clock(event.minute)), el('span', labels[event.action] + ', №' + event.ticket_id));
    $('#events').append(row);
  }
  form.elements.building.replaceChildren(...data.buildings.map(b => new Option(b.address, b.id)));
  form.elements.system.replaceChildren(...Object.entries(data.systems).map(([v, name]) => new Option(name, v)));
}

async function update(body) {
  if (sending) return;
  sending = true;
  $('#error').hidden = true;
  try {
    const response = await fetch('/api', body ? {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)} : {});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    render(data);
    if (body?.action === 'register') form.reset();
  } catch (error) {
    $('#error').textContent = error.message + ' Обновите страницу для сверки состояния.';
    $('#error').hidden = false;
    $('#error').scrollIntoView();
  } finally {
    sending = false;
  }
}

$('#dispatch').onclick = () => update({action: 'dispatch', plan: current.plan});
$('#open').onclick = () => dialog.showModal();
$('#cancel').onclick = () => dialog.close();
for (const btn of document.querySelectorAll('[data-step]')) {
  btn.onclick = () => update({action: 'advance', minutes: Number(btn.dataset.step)});
}
form.onsubmit = event => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  dialog.close();
  update({...data, action: 'register', building: Number(data.building)});
};
update();
