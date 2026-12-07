const byId = (id) => document.getElementById(id);
const form = byId("analysis-form");
const message = byId("message");
const fileInput = byId("csv-file");
const labelNames = {
  positive: "Положительная",
  neutral: "Нейтральная",
  negative: "Отрицательная",
};
const dateFormat = new Intl.DateTimeFormat("ru", { dateStyle: "short", timeStyle: "short" });
const percentFormat = new Intl.NumberFormat("ru", { style: "percent", maximumFractionDigits: 1 });
const maxBytes = 2 * 1024 * 1024;
const maxTextLength = 3000;
const pageSize = 20;
let currentRun = null;
let historyOffset = 0;
let working = false;

function element(tag, value = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

async function api(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Запрос не выполнен. Повторите попытку.");
  }
  return response.status === 204 ? null : response.json();
}

function setStatus(text, error = false) {
  byId("status").textContent = text;
  byId("status").classList.toggle("error", error);
}

function showRows() {
  const filter = byId("filter").value;
  const rows = currentRun.predictions.filter((item) => filter === "all" || item.label === filter);
  const fragment = document.createDocumentFragment();
  for (const item of rows) {
    const row = element("tr");
    const label = element("td");
    label.append(element("span", labelNames[item.label], `badge ${item.label}`));
    const details = element("details");
    const list = element("ul", "", "score-list");
    for (const [name, title] of Object.entries(labelNames)) {
      list.append(element("li", `${title} — ${percentFormat.format(item.scores[name])}`));
    }
    details.append(element("summary", percentFormat.format(item.scores[item.label])), list);
    const scores = element("td");
    scores.append(details);
    row.append(element("td", item.position), element("td", item.text), label, scores);
    fragment.append(row);
  }
  byId("predictions").replaceChildren(fragment);
  byId("filter-empty").hidden = rows.length > 0;
}

function showRun(run) {
  currentRun = run;
  byId("run-meta").textContent = `Запуск №${run.id} · ${run.total} текст(ов) · модель ${run.model_version}`;
  byId("download").href = `/api/runs/${run.id}/export`;
  byId("filter").value = "all";
  byId("totals").replaceChildren(...Object.entries(labelNames).map(([key, title]) => {
    const tile = element("div", title, `total ${key}`);
    tile.append(element("strong", run.counts[key]));
    return tile;
  }));
  showRows();
  byId("results").hidden = false;
  updateHistorySelection();
}

function updateHistorySelection() {
  for (const button of byId("history-list").querySelectorAll("button")) {
    button.setAttribute("aria-current", String(button.dataset.id === String(currentRun?.id)));
  }
}

async function loadHistory(reset = true) {
  const offset = reset ? 0 : historyOffset;
  const runs = await api(`/api/runs?limit=${pageSize}&offset=${offset}`);
  const list = byId("history-list");
  if (reset) list.replaceChildren();
  for (const run of runs) {
    const item = element("li");
    const button = element("button");
    button.type = "button";
    button.dataset.id = run.id;
    button.append(
      element("strong", `${run.source === "csv" ? "CSV" : "Текст"} №${run.id}`),
      element("span", `${run.total} шт.`),
      element("small", dateFormat.format(new Date(run.created_at))),
    );
    item.append(button);
    list.append(item);
  }
  historyOffset = offset + runs.length;
  byId("history-empty").hidden = historyOffset > 0;
  byId("history-more").hidden = runs.length !== pageSize;
  updateHistorySelection();
}

async function runAction(action, pending) {
  if (working) return;
  working = true;
  byId("submit").disabled = true;
  byId("delete-run").disabled = true;
  byId("history-more").disabled = true;
  setStatus(pending);
  try {
    await action();
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    working = false;
    byId("submit").disabled = false;
    byId("delete-run").disabled = false;
    byId("history-more").disabled = false;
  }
}

const selectedMode = () => new FormData(form).get("mode");
const textLength = (text) => Array.from(text).length;

function countChars() {
  const length = textLength(message.value.trim());
  byId("text-count").textContent = `${length} / ${maxTextLength}`;
  message.setAttribute("aria-invalid", String(length > maxTextLength));
}

form.addEventListener("change", (event) => {
  if (event.target.name !== "mode") return;
  const isCsv = selectedMode() === "csv";
  byId("text-input").hidden = isCsv;
  byId("csv-input").hidden = !isCsv;
  setStatus("");
});

message.addEventListener("input", countChars);
byId("sample-text").addEventListener("click", () => {
  message.value = "Спасибо, всё получилось! Очень удобно и быстро.";
  countChars();
  message.focus();
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const isCsv = selectedMode() === "csv";
  const file = fileInput.files[0];
  const text = message.value.trim();
  if (isCsv && !file) return setStatus("Выберите CSV-файл.", true);
  if (isCsv && file.size > maxBytes) return setStatus("CSV-файл превышает 2 МиБ.", true);
  if (!isCsv && !text) return setStatus("Введите текст для анализа.", true);
  if (!isCsv && textLength(text) > maxTextLength) {
    return setStatus(`Текст должен содержать не более ${maxTextLength} символов.`, true);
  }
  return runAction(async () => {
    const endpoint = isCsv ? "/api/analyze/csv" : "/api/analyze";
    const run = await api(endpoint, {
      method: "POST",
      headers: { "Content-Type": isCsv ? "text/csv" : "application/json" },
      body: isCsv ? file : JSON.stringify({ text }),
    });
    showRun(run);
    await loadHistory();
    setStatus("Анализ завершён.");
  }, "Анализируем…");
});

byId("filter").addEventListener("change", showRows);
byId("history-list").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-id]");
  if (!button) return;
  runAction(async () => {
    showRun(await api(`/api/runs/${button.dataset.id}`));
    setStatus("Запуск открыт.");
  }, "Загружаем результат…");
});
byId("history-more").addEventListener("click", () => runAction(async () => {
  await loadHistory(false);
  setStatus("");
}, "Загружаем историю…"));
byId("delete-run").addEventListener("click", () => {
  if (!currentRun || !window.confirm(`Удалить запуск №${currentRun.id} и его результаты?`)) return;
  runAction(async () => {
    await api(`/api/runs/${currentRun.id}`, { method: "DELETE" });
    currentRun = null;
    byId("results").hidden = true;
    await loadHistory();
    setStatus("Запуск удалён.");
  }, "Удаляем запуск…");
});

countChars();
loadHistory().catch((error) => setStatus(error.message, true));
