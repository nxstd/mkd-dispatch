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

function control(parent, label, action, id, crew) {
  const btn = el('button', label);
  btn.onclick = () => update({action, id, crew});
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
      const requested = t.requested !== null;
      right.append(el('strong', requested ? 'Запрошен резерв' : 'Нужен резерв', 'warn'), el('p', reason));
      if (requested) {
        const available = data.backups.filter(option => option.ticket_id === t.id);
        if (!available.length) right.append(el('small', 'Свободного резерва нет'));
        for (const option of available) {
          const late = option.minutes - due;
          right.append(el('small', 'Прогноз ' + clock(data.minute + option.minutes) +
            (late > 0 ? ' · опоздание на ' + late + ' мин' : ' · в срок'), late > 0 ? 'warn' : ''));
          control(right, 'Направить ' + option.name, 'backup', t.id, option.crew_id);
        }
      } else {
        control(right, 'Запросить резерв', 'reserve', t.id);
      }
    }
    $('#queue').append(row);
  } else {
    right.append(el('b', t.name + ' с ' + clock(t.dispatched)));
    if (t.backup) right.append(el('small', 'Резервная бригада'));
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
    row.append(el('b', crew.name), el('p', crew.backup ? 'Резерв по запросу' : skills.join(', ')),
      el('span', active ? '№' + active.id : 'Свободна'));
    $('#crews').append(row);
  }
  const labels = {register: 'Регистрация', dispatch: 'Выезд', reserve: 'Запрос резерва', localize: 'Локализация'};
  const crewsByTicket = new Map(data.tickets.map(t => [t.id, t.name]));
  for (const event of data.events) {
    const row = el('div', '', 'event');
    const label = event.action === 'dispatch' ?
      'Выезд ' + crewsByTicket.get(event.ticket_id) : labels[event.action];
    row.append(el('time', clock(event.minute)), el('span', label + ', №' + event.ticket_id));
    $('#events').append(row);
  }
  form.elements.building.replaceChildren(...data.buildings.map(b => new Option(b.address, b.id)));
  form.elements.system.replaceChildren(...Object.entries(data.systems).map(([v, name]) => new Option(name, v)));
  renderReports();
}

async function update(body) {
  if (sending) return;
  sending = true;
  document.querySelectorAll('button').forEach(button => { button.disabled = true; });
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
    document.querySelectorAll('button').forEach(button => { button.disabled = false; });
    $('#dispatch').disabled = !current || Object.keys(current.plan).length === 0;
    $('#csv').disabled = !current;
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
const explanations = [
  'Время отсчитывается от регистрации. Ровно 30 минут считается выполнением в срок.',
  'Ошибка равна фактической длительности выезда за вычетом прогноза. Отрицательный запас означает опоздание.',
  'Сначала показаны обращения с ближайшим сроком. Отрицательное значение означает просрочку.',
  'Здесь видны и открытые, и завершённые заявки с нарушением срока.',
  'Занятость включает текущие выезды. Среднее время рассчитано только по завершённым.',
  'В статистику входят все дома, даже если на них не было заявок.',
  'Время до выезда и до локализации усредняется от регистрации по известным отметкам.',
  'Наличие запроса не гарантирует выезд резерва. До выезда может освободиться штатная бригада.',
  'Все свободные бригады подходящего профиля до отбора по времени. Резерв назначается вручную.',
  'Пауза между соседними событиями одной заявки. Минута смены отсчитывается от полуночи.'
];
const select = $('#report-select');

function renderReports() {
  const [total, pending, active, done, onTime, late, percent] = current.reports[0].rows[0];
  const metrics = [['Заявок', total], ['Открыто', pending + active], ['Завершено', done],
    ['В срок', onTime], ['С опозданием', late], ['Доля в срок', percent === null ? '—' :
      percent.toLocaleString('ru-RU') + ' %']];
  $('#metrics').replaceChildren(...metrics.map(([label, value], i) => {
    const group = el('div');
    group.append(el('dt', label), el('dd', value, i === 4 && late ? 'warn' : ''));
    return group;
  }));
  $('#progress').replaceChildren(...[onTime, late, pending + active].map(count => {
    const bar = el('span');
    bar.style.flexGrow = count;
    return bar;
  }));
  const previous = select.value || '1';
  select.replaceChildren(...current.reports.map((report, index) =>
    new Option((index + 1) + '. ' + report.title, String(index))));
  select.value = previous;
  renderTable();
}

function renderTable() {
  const {title, columns, rows, sql} = current.reports[select.value];
  $('#description').textContent = explanations[select.value];
  $('#query').textContent = sql;
  const table = $('#result');
  table.replaceChildren();
  table.setAttribute('aria-label', title);
  const head = table.createTHead().insertRow();
  for (const column of columns) {
    const th = el('th', column);
    th.scope = 'col';
    head.append(th);
  }
  const body = table.createTBody();
  if (!rows.length) {
    const empty = body.insertRow().insertCell();
    empty.colSpan = columns.length;
    empty.textContent = 'Для этого отчёта пока нет записей.';
  }
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((v, index) => {
      const cell = tr.insertCell();
      cell.dataset.label = columns[index];
      cell.textContent = typeof v === 'number' ? String(v).replace('.', ',') : v ?? '—';
      if (columns[index] === 'Запас, мин' && v < 0) cell.className = 'warn';
    });
  }
}

function csvCell(value) {
  if (value === null) return '';
  if (typeof value === 'number') return String(value).replace('.', ',');
  const safe = /^[\s]*[=+@-]/.test(value) ? "'" + value : value;
  return '"' + safe.replaceAll('"', '""') + '"';
}

$('#csv').onclick = () => {
  const report = current.reports[select.value];
  const lines = [report.columns, ...report.rows].map(row => row.map(csvCell).join(';'));
  const url = URL.createObjectURL(new Blob(['\uFEFF', lines.join('\r\n')], {type:'text/csv;charset=utf-8'}));
  const link = el('a');
  link.href = url;
  link.download = report.title + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
select.onchange = renderTable;
$('#refresh').onclick = () => update();

function switchPage() {
  const showReports = location.hash === '#reports';
  $('#journal').hidden = showReports;
  $('#reports').hidden = !showReports;
  document.querySelectorAll('nav a').forEach(a => {
    if (a.hash === (showReports ? '#reports' : '#journal')) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', switchPage);
switchPage();
update();
