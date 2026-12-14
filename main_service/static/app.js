"use strict";

const $ = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name, extra = "") =>
  `<svg aria-hidden="true" class="icon ${extra}"><use href="#i-${name}"/></svg>`;

const reportUrl = new URL(location.origin);
reportUrl.port = "8001";
$("report-docs").href = new URL("/docs", reportUrl);
const fullDate = (value) => new Date(`${value}T12:00:00`).toLocaleDateString("ru-RU",
  { day: "numeric", month: "long", year: "numeric" });
const months = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];

let page = "events";
let events = [];
let selectedId = null;
let roster = [];
let people = [];
let listRequest = 0;
let rosterRequest = 0;
let peopleRequest = 0;
let reportRequest = 0;
let noticeTimer;
let searchTimer;

async function api(url, method = "GET", body) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Не удалось связаться с сервисом. Проверьте подключение и повторите попытку.");
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const message = typeof error.detail === "string" ? error.detail : `Ошибка сервиса (HTTP ${response.status}).`;
    throw Object.assign(new Error(message), { status: response.status });
  }
  return response.status === 204 ? null : response.json();
}

function notice(message) {
  clearTimeout(noticeTimer);
  $("notice").textContent = message;
  $("notice").hidden = false;
  noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 3000);
}

function showError(id, error) {
  $(id).innerHTML = `<p class="error" role="alert">${escapeHtml(error.message)}</p>`;
}

function empty(message) {
  return `<p class="empty">${message}</p>`;
}

function dateTile(value) {
  const [, month, day] = value.split("-");
  return `<span class="date-tile" aria-hidden="true"><b>${day}</b><small>${months[Number(month) - 1]}</small></span>`;
}

function renderEvents() {
  $("event-count").textContent = events.length;
  $("event-list").innerHTML = events.map((event) =>
    `<button type="button" class="event-row" data-id="${event.id}" aria-pressed="${event.id === selectedId}"
      aria-label="${escapeHtml(event.title)}, ${fullDate(event.date)}">
      ${dateTile(event.date)}
      <span class="row-copy"><strong>${escapeHtml(event.title)}</strong>
        <span class="subline">${icon("pin")}${escapeHtml(event.location)}</span></span>
      ${icon("next", "row-arrow")}
    </button>`).join("") || empty("Мероприятия не найдены.");
}

function updateFilterLabel() {
  const day = $("filter-date").value;
  $("filter-label").textContent = day ? new Date(`${day}T12:00:00`).toLocaleDateString("ru-RU") : "Все даты";
}

async function loadEvents(preferredId) {
  const request = ++listRequest;
  const query = new URLSearchParams();
  if ($("search").value.trim()) query.set("search", $("search").value.trim());
  if ($("filter-date").value) query.set("date", $("filter-date").value);
  try {
    const result = await api(`/api/events?${query}`);
    if (request !== listRequest || page !== "events") return;
    events = result;
    const next = events.find((event) => event.id === (preferredId ?? selectedId)) || events[0];
    selectedId = next?.id ?? null;
    renderEvents();
    await showEvent(next);
  } catch (error) {
    if (request !== listRequest || page !== "events") return;
    events = [];
    selectedId = null;
    ++rosterRequest;
    $("event-count").textContent = "—";
    $("event-detail").replaceChildren();
    showError("event-list", error);
  }
}

function personRow(person, directory = false) {
  const initials = person.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toLocaleUpperCase("ru");
  const action = directory ? "Изменить участника" : "Отменить регистрацию";
  const label = `${action} · ${escapeHtml(person.name)}`;
  return `<div class="person-row">
    <span class="avatar tone-${person.id % 5}" aria-hidden="true">${escapeHtml(initials)}</span>
    <span class="row-copy"><strong>${escapeHtml(person.name)}</strong><span class="email">${escapeHtml(person.email)}</span></span>
    <button type="button" class="icon-button" data-person="${person.id}" aria-label="${label}" title="${action}">
      ${icon(directory ? "edit" : "person-minus")}
    </button></div>`;
}

async function showEvent(event) {
  const request = ++rosterRequest;
  roster = [];
  if (!event) {
    $("event-detail").innerHTML = `<div class="panel">${empty("Выберите другую дату, измените поисковый запрос или создайте мероприятие.")}</div>`;
    return;
  }
  $("event-detail").innerHTML = `
    <article class="event-card">
      <div class="card-top"><time class="date-chip" datetime="${event.date}">${icon("calendar")}${fullDate(event.date)}</time>
        <button type="button" class="edit-event" id="edit-event">${icon("edit")}Изменить</button></div>
      <h2>${escapeHtml(event.title)}</h2>
      <p class="card-location">${icon("pin")}${escapeHtml(event.location)}</p>
      <p class="description">${escapeHtml(event.description)}</p>
    </article>
    <section class="panel" aria-label="Участники мероприятия">
      <div class="roster-heading"><div class="panel-title"><h2>Участники</h2><span id="roster-count" class="count">…</span></div>
        <button type="button" class="secondary" id="register" disabled>${icon("person-add")}Записать</button></div>
      <div id="roster">${empty("Загрузка участников…")}</div>
    </section>`;
  $("edit-event").onclick = () => eventForm(event);
  $("register").onclick = () => registrationForm(event);
  $("roster").onclick = (e) => {
    const button = e.target.closest("button[data-person]");
    if (button) cancelForm(event, roster.find((p) => p.id === Number(button.dataset.person)));
  };
  try {
    const result = await api(`/api/events/${event.id}/participants`);
    if (request !== rosterRequest || page !== "events") return;
    roster = result;
    $("roster-count").textContent = roster.length;
    $("roster").innerHTML = roster.map((p) => personRow(p)).join("") || empty("Пока никто не записан.");
    $("register").disabled = false;
  } catch (error) {
    if (request !== rosterRequest || page !== "events") return;
    $("roster-count").textContent = "—";
    showError("roster", error);
  }
}

async function loadPeople() {
  const request = ++peopleRequest;
  $("people-list").innerHTML = empty("Загрузка участников…");
  $("people-count").textContent = "…";
  try {
    const result = await api("/api/participants");
    if (request !== peopleRequest || page !== "participants") return;
    people = result;
    $("people-count").textContent = people.length;
    $("people-list").innerHTML = people.map((p) => personRow(p, true)).join("") || empty("Пока нет участников.");
  } catch (error) {
    if (request !== peopleRequest || page !== "participants") return;
    $("people-count").textContent = "—";
    showError("people-list", error);
  }
}

async function loadReport() {
  const request = ++reportRequest;
  $("report-list").innerHTML = empty("Загрузка отчёта…");
  try {
    const rows = await api(new URL("/api/reports/attendance", reportUrl));
    if (request !== reportRequest || page !== "report") return;
    if (!rows.length) {
      $("report-list").innerHTML = empty("Пока нет мероприятий для отчёта.");
      return;
    }
    $("report-list").innerHTML = `<div class="table-scroll"><table aria-label="Регистрации по мероприятиям">
      <thead><tr><th scope="col">Мероприятие</th><th scope="col">Дата</th><th scope="col" class="number">Участники</th></tr></thead>
      <tbody>${rows.map((row) => `<tr><td>${escapeHtml(row.title)}</td><td>${fullDate(row.date)}</td>
        <td class="number">${row.participant_count}</td></tr>`).join("")}</tbody></table></div>`;
  } catch (error) {
    if (request === reportRequest && page === "report") showError("report-list", error);
  }
}

const dialog = $("editor");
const form = $("editor-form");
let saveForm;
let refreshAfterConflict;
let saving = false;
let dialogVersion = 0;

function openForm(title, fields, buttonText, save, refresh) {
  ++dialogVersion;
  saveForm = save;
  refreshAfterConflict = refresh;
  $("dialog-title").textContent = title;
  $("fields").innerHTML = fields;
  $("form-error").hidden = true;
  $("submit-dialog").disabled = false;
  $("submit-dialog").textContent = buttonText;
  dialog.showModal();
  const firstField = $("fields").querySelector("input, textarea, select");
  if (firstField) firstField.focus();
}

function formError(error) {
  $("form-error").textContent = error.message;
  $("form-error").hidden = false;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (saving || $("submit-dialog").disabled) return;
  saving = true;
  $("submit-dialog").disabled = true;
  $("form-error").hidden = true;
  let stale = false;
  try {
    await saveForm(Object.fromEntries(new FormData(form)));
    dialog.close();
  } catch (error) {
    formError(error);
    stale = error.status === 409 && Boolean(refreshAfterConflict);
    if (stale) await refreshAfterConflict();
  } finally {
    saving = false;
    $("submit-dialog").disabled = stale;
  }
});
$("close-dialog").onclick = $("dismiss-dialog").onclick = () => { if (!saving) dialog.close(); };
dialog.addEventListener("cancel", (e) => { if (saving) e.preventDefault(); });

function eventForm(event) {
  openForm(event ? "Изменить мероприятие" : "Создать мероприятие", `
    <label>Название<input name="title" required maxlength="150"></label>
    <label>Описание<textarea name="description" required maxlength="2000"></textarea></label>
    <label>Дата проведения<input type="date" name="date" required max="9999-12-31"></label>
    <label>Место проведения<input name="location" required maxlength="200"></label>`,
    event ? "Сохранить" : "Создать", async (data) => {
      if (event) data.version = event.version;
      const item = await api(event ? `/api/events/${event.id}` : "/api/events", event ? "PUT" : "POST", data);
      if (!item.title.toLocaleLowerCase("ru").includes($("search").value.trim().toLocaleLowerCase("ru"))) $("search").value = "";
      if ($("filter-date").value !== item.date) $("filter-date").value = "";
      updateFilterLabel();
      await loadEvents(item.id);
      notice(event ? "Мероприятие изменено." : "Мероприятие создано.");
    }, loadEvents);
  if (event) {
    for (const name of ["title", "description", "date", "location"]) form.elements.namedItem(name).value = event[name];
  }
}

function personForm(person) {
  openForm(person ? "Изменить участника" : "Добавить участника", `
    <label>Имя<input name="name" required maxlength="100" autocomplete="name"></label>
    <label>Электронная почта<input type="email" name="email" required maxlength="254" autocomplete="email"></label>`,
    person ? "Сохранить" : "Добавить", async (data) => {
      if (person) {
        data.version = person.version;
        if (data.email === person.email) delete data.email;
      }
      await api(person ? `/api/participants/${person.id}` : "/api/participants", person ? "PUT" : "POST", data);
      await loadPeople();
      notice(person ? "Сведения об участнике изменены." : "Участник добавлен.");
    }, loadPeople);
  if (person) {
    form.elements.namedItem("name").value = person.name;
    const email = form.elements.namedItem("email");
    email.value = person.email;
    if (email.validity.typeMismatch) {
      // Разрешаем оставить старый адрес как есть. Новый адрес проверяет браузер.
      const checkLegacyEmail = () => { email.type = email.value === person.email ? "text" : "email"; };
      email.type = "text";
      email.value = person.email;
      email.addEventListener("input", checkLegacyEmail);
    }
  }
}

async function registrationForm(event) {
  openForm("Записать участника", empty("Загрузка справочника…"), "Записать", async (data) => {
    await api(`/api/events/${event.id}/registrations`, "POST", { participant_id: Number(data.participant_id) });
    await showEvent(event);
    notice("Участник записан на мероприятие.");
  });
  const version = dialogVersion;
  $("submit-dialog").disabled = true;
  try {
    const all = await api("/api/participants");
    if (!dialog.open || version !== dialogVersion) return;
    const registered = new Set(roster.map((p) => p.id));
    const available = all.filter((p) => !registered.has(p.id));
    if (!available.length) {
      $("fields").innerHTML = `<p>${all.length ? "Все участники справочника уже записаны." : "Справочник пуст."} Нового участника можно добавить в разделе «Участники».</p>`;
      return;
    }
    $("fields").innerHTML = `<p>${escapeHtml(event.title)}</p><label>Участник<select name="participant_id" required>
      <option value="">Выберите участника</option>
      ${available.map((p) => `<option value="${p.id}">${escapeHtml(p.name)} · ${escapeHtml(p.email)}</option>`).join("")}
      </select></label>`;
    $("submit-dialog").disabled = false;
    form.elements.namedItem("participant_id").focus();
  } catch (error) {
    if (dialog.open && version === dialogVersion) {
      $("fields").replaceChildren();
      formError(error);
    }
  }
}

function cancelForm(event, person) {
  openForm("Отменить регистрацию?", `<p>Удалить запись участника <strong>${escapeHtml(person.name)}</strong> на мероприятие «${escapeHtml(event.title)}»?</p>`,
    "Отменить регистрацию", async () => {
      await api(`/api/events/${event.id}/registrations/${person.id}`, "DELETE");
      await showEvent(event);
      notice("Регистрация отменена.");
    });
}

function navigate() {
  const hash = location.hash.slice(1);
  page = ["events", "participants", "report"].includes(hash) ? hash : "events";
  document.querySelectorAll("main > section").forEach((section) => { section.hidden = section.id !== page; });
  document.querySelectorAll("nav a").forEach((link) => {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = `${$(page).querySelector("h1").textContent} · Перекличка`;
  $("date-filter").open = false;
  if (dialog.open && !saving) dialog.close();
  window.scrollTo(0, 0);
  if (page === "events") loadEvents();
  if (page === "participants") loadPeople();
  if (page === "report") loadReport();
}

$("new-event").onclick = () => eventForm();
$("new-person").onclick = () => personForm();
$("refresh-report").onclick = loadReport;
$("people-list").onclick = (e) => {
  const button = e.target.closest("button[data-person]");
  if (button) personForm(people.find((p) => p.id === Number(button.dataset.person)));
};
$("event-list").onclick = (e) => {
  const button = e.target.closest("button[data-id]");
  if (!button) return;
  selectedId = Number(button.dataset.id);
  for (const row of $("event-list").querySelectorAll("button")) row.setAttribute("aria-pressed", String(row === button));
  showEvent(events.find((event) => event.id === selectedId));
  if (window.matchMedia("(max-width: 760px)").matches) $("event-detail").scrollIntoView({ block: "start" });
};
$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  ++listRequest;
  searchTimer = setTimeout(() => loadEvents(), 150);
});
function applyDate() {
  updateFilterLabel();
  $("date-filter").open = false;
  loadEvents();
}
$("filter-date").addEventListener("change", applyDate);
$("clear-date").onclick = () => { $("filter-date").value = ""; applyDate(); };
document.addEventListener("click", (e) => {
  if (!$("date-filter").contains(e.target)) $("date-filter").open = false;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("date-filter").open) {
    $("date-filter").open = false;
    $("date-filter").querySelector("summary").focus();
  }
});
window.addEventListener("hashchange", navigate);
navigate();
