// Заготовка проверки интерфейса в Google Chrome без окна — когда MCP playwright недоступен или нужен сценарий целиком.
// Скопировать в scratchpad, дописать шаги в steps(), запустить:
//   TMPDIR=/opt/projects/movie_db/tmp node ui.mjs                       # тестовая копия, «дома»
//   OUTSIDE=1 TOKEN=$(… testsite.py token Гость) TMPDIR=… node ui.mjs   # «снаружи» под учёткой
//   BASE=http://127.0.0.1:8080 TMPDIR=… node ui.mjs                     # живой сайт — только смотреть, POST заглушены
// TMPDIR — профиль Chrome в tmp/ проекта, а не в /tmp (там оперативная память). Снимки — в tmp/ui-*.png.
import { createRequire } from "module";
import fs from "fs";

const npx = "/root/.npm/_npx";
const dir = fs.readdirSync(npx).map((d) => `${npx}/${d}/node_modules/`).find((d) => fs.existsSync(d + "playwright-core"));
if (!dir) throw new Error("playwright-core не найден в ~/.npm/_npx — один раз: npx -y playwright-core --version");
const { chromium } = createRequire(dir)("playwright-core");

const BASE = process.env.BASE || "http://127.0.0.1:8095";
const OUT = "/opt/projects/movie_db/tmp";
const UA = {
  win: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
  android: "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36",
};

const browser = await chromium.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox"] });
async function open(name, { ua = UA.win, w = 1280, h = 800 } = {}) {
  const headers = process.env.OUTSIDE ? { "X-Forwarded-For": "203.0.113.24" } : {};  // адрес «вне дома»
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, userAgent: ua, extraHTTPHeaders: headers });
  if (process.env.TOKEN) await ctx.addCookies([{ name: "kino_user", value: process.env.TOKEN, url: BASE }]);
  const page = await ctx.newPage();
  page.on("console", (m) => m.type() === "error" && console.log(`  [${name}] console: ${m.text()}`));
  page.on("pageerror", (e) => console.log(`  [${name}] ОШИБКА JS: ${e.message}`));
  // До первого нажатия: POST к API и sendBeacon не доходят до сервера — данные не меняются (правило CLAUDE.md).
  await page.route(/\/api\//, (r) => (r.request().method() === "POST"
    ? r.fulfill({ status: 200, contentType: "application/json", body: "{}" }) : r.continue()));
  await page.addInitScript(() => { navigator.sendBeacon = () => true; });
  return { ctx, page, shot: (tag) => page.screenshot({ path: `${OUT}/ui-${name}-${tag}.png` }) };
}

async function steps() {
  // Пример: каталог на компьютере и на телефоне. Дописать свои шаги.
  for (const [name, opts] of [["desktop", {}], ["phone", { ua: UA.android, w: 390, h: 844 }]]) {
    const { ctx, page, shot } = await open(name, opts);
    await page.goto(BASE + "/#/");
    await page.waitForSelector(".card, .grid, main", { timeout: 15000 });
    await page.waitForTimeout(800);
    await shot("catalog");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    console.log(`[${name}] карточек: ${await page.locator(".card").count()}, горизонтальная прокрутка: ${overflow}`);
    await page.keyboard.press("Escape");  // закрыть плеер, если открыт, до закрытия вкладки
    await ctx.close();
  }
}

try { await steps(); } finally { await browser.close(); }
