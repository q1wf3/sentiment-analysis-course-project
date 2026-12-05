import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_EXECUTABLE || undefined,
  headless: true,
});
const origin = process.env.TEST_URL ?? "http://127.0.0.1:8000";
const evidence = fileURLToPath(new URL("../evidence/", import.meta.url));
const steps = [];
const createdRuns = [];

try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 980 } });
  await page.goto(origin);
  await page.getByRole("button", { name: "Анализировать" }).click();
  assert.match(await page.getByRole("status").innerText(), /Введите текст/);
  steps.push("Пустой одиночный ввод");

  await page.getByRole("button", { name: "Подставить пример" }).click();
  await page.getByRole("button", { name: "Анализировать" }).click();
  await page.getByRole("heading", { name: "Результаты анализа" }).waitFor();
  await page.getByText("Анализ завершён.").waitFor();
  assert.equal(await page.locator("tbody tr").count(), 1);
  const singleId = Number((await page.locator("#run-meta").innerText()).match(/№(\d+)/)[1]);
  createdRuns.push(singleId);
  await page.locator("summary").click();
  assert.equal(await page.locator(".score-list:visible li").count(), 3);
  await page.screenshot({ path: join(evidence, "single.png"), fullPage: true });
  steps.push("Одиночный анализ и три оценки");

  await page.getByText("CSV-файл", { exact: true }).click();
  const example = await page.getByRole("link", { name: "Скачать пример" }).getAttribute("href");
  assert.match((await (await page.request.get(origin + example)).text()), /^text\n/);
  await page.locator("#csv-file").setInputFiles(fileURLToPath(new URL("../app/static/demo.csv", import.meta.url)));
  await page.getByRole("button", { name: "Анализировать" }).click();
  await page.getByText("Анализ завершён.").waitFor();
  assert.equal(await page.locator("tbody tr").count(), 6);
  const batchId = Number((await page.locator("#run-meta").innerText()).match(/№(\d+)/)[1]);
  createdRuns.push(batchId);
  await page.getByLabel("Тональность", { exact: true }).selectOption("negative");
  const filtered = await page.locator("tbody tr").count();
  assert(filtered > 0 && filtered < 6);
  assert.equal(await page.locator("tbody .badge.negative").count(), filtered);

  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("link", { name: "Экспорт CSV" }).click();
  const exported = await readFile(await (await downloadEvent).path(), "utf8");
  assert.equal(exported.trim().split(/\r?\n/).length, 7);
  await page.screenshot({ path: join(evidence, "batch.png"), fullPage: true });
  steps.push("Скачивание примера, пакет, фильтр и полный экспорт");

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await mobile.goto(origin);
  await mobile.getByRole("button", { name: new RegExp(`CSV №${batchId}`) }).click();
  await mobile.getByText("Запуск открыт.").waitFor();
  assert(await mobile.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await mobile.screenshot({ path: join(evidence, "mobile.png") });
  await mobile.close();
  await page.reload();
  await page.keyboard.press("Tab");
  assert.equal(await page.locator(":focus").getAttribute("class"), "wordmark");
  await page.getByRole("button", { name: new RegExp(`CSV №${batchId}`) }).click();
  await page.getByText("Запуск открыт.").waitFor();
  assert.equal(await page.locator("tbody tr").count(), 6);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Удалить запуск" }).click();
  await page.getByText("Запуск удалён.").waitFor();
  assert.equal((await page.request.get(`${origin}/api/runs/${batchId}`)).status(), 404);
  steps.push("Мобильная вёрстка, клавиатура, повторное открытие и удаление");

  await page.getByLabel("Текст отзыва или комментария").fill("<strong>Проверка</strong>");
  await page.getByRole("button", { name: "Анализировать" }).click();
  await page.getByText("Анализ завершён.").waitFor();
  createdRuns.push(Number((await page.locator("#run-meta").innerText()).match(/№(\d+)/)[1]));
  assert.equal(await page.locator("tbody td:nth-child(2)").innerText(), "<strong>Проверка</strong>");
  assert.equal(await page.locator("tbody td:nth-child(2) strong").count(), 0);
  steps.push("Пользовательский ввод отображается как текст");
  const result = { browser: browser.version(), steps };
  await writeFile(join(evidence, "browser.json"), JSON.stringify(result, null, 2) + "\n");
  console.log(result);
} finally {
  const request = await browser.newContext();
  for (const id of createdRuns) await request.request.delete(`${origin}/api/runs/${id}`);
  await browser.close();
}
