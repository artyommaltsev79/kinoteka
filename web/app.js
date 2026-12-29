// Кинотека — каталог, карточки фильмов и персон, обновление каталога. Данные — /api/catalog (cache/catalog.json).

import { norm, queryVariants, filmHay, scoreFilm, scorePerson } from "./search.js";

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const collator = new Intl.Collator("ru", { sensitivity: "base", numeric: true });

const ICON = {
  check: '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.2 4.2L19 7"/></svg>',
  play: '<svg viewBox="0 0 24 24"><path d="M8 5.5v13l10-6.5z"/></svg>',
  ext: '<svg viewBox="0 0 24 24"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  refresh: '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v4.5h-4.5"/></svg>',
  copy: '<svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg>',
  edit: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  vlc: '<svg viewBox="0 0 24 24"><path d="M9.5 4h5l4.5 15H5z"/><path d="M7.5 11.5h9M6.3 15.5h11.4"/></svg>',
  folder: '<svg viewBox="0 0 24 24"><path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4l2 2h8A1.5 1.5 0 0 1 20.5 9v8.5A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  down: '<svg viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>',
  ring: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/></svg>',
  half: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7.5"/><path class="dot" d="M12 4.5a7.5 7.5 0 0 1 0 15z"/></svg>',
  coll: '<svg viewBox="0 0 24 24"><rect x="4" y="9" width="16" height="11" rx="1.5"/><path d="M6.5 6h11M9 3h6"/></svg>',
  heart: '<svg viewBox="0 0 24 24"><path class="h" d="M12 21s-7.6-4.9-9.3-9.6C1.5 8.1 3.6 4.6 7 4.6c2.1 0 3.6 1.1 5 3 1.4-1.9 2.9-3 5-3 3.4 0 5.5 3.5 4.3 6.8C19.6 16.1 12 21 12 21z"/>'
    + '<ellipse class="hl" cx="7.4" cy="8.4" rx="2.1" ry="1.3" transform="rotate(-35 7.4 8.4)"/></svg>',
  grid: '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/></svg>',
  list: '<svg viewBox="0 0 24 24"><path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/></svg>',
  small: '<svg viewBox="0 0 24 24"><rect x="8" y="6.5" width="8" height="11.5" rx="1"/></svg>',
  big: '<svg viewBox="0 0 24 24"><rect x="5.5" y="3" width="13" height="18" rx="1.5"/></svg>',
  pc: '<svg viewBox="0 0 24 24"><rect x="3" y="4.5" width="18" height="12" rx="1.5"/><path d="M9 20h6M12 16.5V20"/></svg>',
  eye: '<svg viewBox="0 0 24 24"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/></svg>',
  up: '<svg viewBox="0 0 24 24"><path d="m6 15 6-6 6 6"/></svg>',
};
const NO_PHOTO = "data:image/svg+xml," + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 80"><rect width="60" height="80" fill="#221d16"/>' +
  '<circle cx="30" cy="30" r="12" fill="#3d3427"/><path d="M8 80c2-18 12-26 22-26s20 8 22 26z" fill="#3d3427"/></svg>');

const CREW_LABELS = { d: ["Режиссёр", "Режиссёры"], w: ["Сценарий", "Сценарий"], o: ["Оператор", "Операторы"], c: ["Композитор", "Композиторы"], p: ["Продюсер", "Продюсеры"] };
const PROF = {
  ACTOR: "Актёр", DIRECTOR: "Режиссёр", WRITER: "Сценарист", PRODUCER: "Продюсер", PRODUCER_USSR: "Продюсер",
  OPERATOR: "Оператор", COMPOSER: "Композитор", DESIGN: "Художник", EDITOR: "Монтажёр",
  HIMSELF: "Играет себя", HERSELF: "Играет себя", HRONO_TITR_MALE: "Хроника", HRONO_TITR_FEMALE: "Хроника",
  VOICE_MALE: "Озвучка", VOICE_FEMALE: "Озвучка", VOICE_DIRECTOR: "Режиссёр дубляжа", TRANSLATOR: "Переводчик",
};
const SORTS = [
  ["", "По релевантности"], ["title", "По названию"], ["year", "Сначала новые"], ["year-asc", "Сначала старые"],
  ["kp", "По рейтингу КП"], ["imdb", "По рейтингу IMDb"], ["added", "Недавно добавленные"],
];
const MARKS = [["", "Все фильмы"], ["fav", "Избранное"], ["unseen", "Не смотрел"], ["progress", "Начатые"], ["seen", "Просмотрено"], ["new", "Новые поступления"]];
const RATINGS = [["", "Любой рейтинг"], ["8", "КП 8+"], ["7", "КП 7+"], ["6", "КП 6+"]];
const NEW_DAYS = 30;

const state = {
  cat: null, films: [], series: [], byKey: new Map(), byId: new Map(), persons: {}, personFilms: new Map(),
  hay: new Map(), personHay: [], marks: {}, positions: {}, overrides: null,
  colls: {}, collSets: new Map(),  // свои коллекции (data/collections.json): id → {name, items}; id → Set(key)
  picking: false, picked: new Set(),  // режим выбора в каталоге: выбранные записи (key)
  // kind — раздел: "" — фильмы, "series" — сериалы (поиск и выбранная коллекция — по обоим)
  filter: { kind: "", q: "", src: "", genre: "", country: "", decade: "", rating: "", mark: "", coll: "", sort: "" },
  view: store("view") || "grid",
  shown: [], catalogHash: "#/", catalogScroll: 0, built: false,
  scan: null, quota: null, scanTotal: 0,
};

function store(k, v) {
  try {
    if (v === undefined) return localStorage.getItem("kino." + k);
    localStorage.setItem("kino." + k, v);
  } catch { /* приватный режим — без запоминания */ }
}

// ---------------------------------------------------------------- данные

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (r.status === 401 && r.headers.get("X-Kino-Login")) toLogin();
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || `Ошибка ${r.status}`), { status: r.status });
  return data;
}

/** Вне домашней сети вход истёк или сброшен («Выйти везде», новый пароль) — на страницу входа и потом обратно сюда
 *  (#… страницы она переносит сама). */
function toLogin() {
  location.assign(`/login?next=${encodeURIComponent(location.pathname + location.search)}${location.hash}`);
}

/** Вне домашней сети (вошли по учётке, /api/me): в шапке — «Выйти»; шестерёнка — только учётке с флагом «Админка»;
 *  кнопки, которым нужна домашняя сеть (VLC, плейлист, «Открыть» файл с шары), скрывает body.outside в style.css. */
function applyOutside(me) {
  document.body.classList.add("outside");
  const b = $("#logout-btn");
  b.hidden = false;
  b.title = `Выйти: ${me.user} (вход вне домашней сети${me.own ? "; своя история просмотра" : ""})`;
  b.addEventListener("click", async () => {
    await api("/api/logout", {}).catch(() => {});
    location.replace("/login");
  });
  $("#admin-btn").hidden = !me.admin;
}

/** POST /api/marks — по одному: ответ — вся запись, и ответ на старый запрос не должен затереть более новый
 *  (при закрытии плеера на титрах одновременно уходят «просмотрено» и «Последний просмотр»). */
let marksQueue = Promise.resolve();
function postMark(body) {
  const send = () => api("/api/marks", body);
  return (marksQueue = marksQueue.then(send, send));
}

async function loadCatalog() {
  const [cat, marks, positions, colls] = await Promise.all([api("/api/catalog"), api("/api/marks"),
    api("/api/positions").catch(() => ({})), api("/api/collections").catch(() => ({}))]);
  setColls(colls);
  state.positions = positions;
  state.cat = cat;
  state.marks = marks;
  state.persons = cat.persons || {};
  state.films = cat.films;
  state.series = cat.series || [];
  const all = [...state.films, ...state.series];
  state.byKey = new Map(all.map((e) => [e.key, e]));
  state.byId = new Map();
  state.personFilms = new Map();
  for (const e of all) {
    e._title = e.ru || e.orig || e.files[0]?.rel || "";
    e._added = e.added || "";
    e._mtime = Math.max(0, ...e.files.map((f) => f.mtime || 0));
    if (e.id) {
      if (!state.byId.has(e.id) || e.key === String(e.id)) state.byId.set(e.id, e);
    }
    for (const [g, list] of Object.entries(e.crew || {})) {
      for (const x of list) {
        const [pid, role] = g === "a" ? x : [x, null];
        if (!state.personFilms.has(pid)) state.personFilms.set(pid, []);
        state.personFilms.get(pid).push({ e, g, role });
      }
    }
  }
  // В индекс — оба имени персоны: «Сильвестр» и «Sylvester» находят одни и те же фильмы.
  state.hay = new Map(all.map((e) => [e.key, filmHay(e, (pid) => (state.persons[pid] || []).filter(Boolean).join(" "))]));
  $$(".kinds a").forEach((a) => ($("b", a).textContent = a.dataset.kind === "series" ? state.series.length : state.films.length));
  state.personHay = [...state.personFilms.keys()].map((pid) => {
    const [ru, en] = state.persons[pid] || [];
    return { pid, hay: ` ${norm(ru)} ${norm(en)} ` };
  });
  state.built = false;
}

const personName = (pid) => {
  const p = state.persons[pid];
  return p ? p[0] || p[1] || "" : "";
};

const isNew = (e) => e.added && (Date.now() - Date.parse(e.added)) / 864e5 <= NEW_DAYS;
const mark = (key) => state.marks[key] || {};
const posterUrl = (e) => (e.poster && e.id ? `/posters/${e.id}.jpg` : null);
const isSeries = (e) => e.type === "series";
const filmHref = (e) => `#/${isSeries(e) ? "series" : "film"}/${encodeURIComponent(e.key)}`;

// ---------------------------------------------------------------- форматирование

const plural = (n, one, few, many) => {
  const m10 = n % 10, m100 = n % 100;
  return m10 === 1 && m100 !== 11 ? one : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? few : many;
};
const filmsWord = (n) => `${n} ${plural(n, "фильм", "фильма", "фильмов")}`;
const fmtLen = (m) => (m ? (m >= 60 ? `${Math.floor(m / 60)} ч ${m % 60 ? `${m % 60} мин` : ""}`.trim() : `${m} мин`) : "");
const fmtSize = (b) => (b == null ? "" : b >= 2 ** 30 ? `${(b / 2 ** 30).toFixed(1)} ГБ` : `${Math.round(b / 2 ** 20)} МБ`);
const fmtDate = (iso) => (iso ? iso.split("-").reverse().join(".") : "");
const fmtTs = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString("ru-RU") : "");
const fmtRating = (v) => (v ? Number(v).toFixed(1) : "—");
const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
const fmtBirth = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : (iso || "").replace(/^(\d{4})-(\d{2})$/, "$2.$1");
};
// Даты — с Кинопоиска, иначе из Wikidata (bio.wd — server.py, wd_persons): там бывает только месяц или год.
const deathOf = (bio) => bio.death || bio.wd?.death || "";
const birthOf = (bio) => bio.birthday || bio.wd?.birth || "";
// Возраст — по дате рождения на сегодня (у умерших — на дату смерти). age от Кинопоиска — на день, когда
// карточку собрал API, и хранится в persons.json с первой загрузки: у живых обычно отстаёт на год, бывает 0.
// Он — только если даты рождения нет нигде. Дата известна до года или месяца — «(84–85 лет)».
const ageText = (bio) => {
  const [by, bm, bd] = birthOf(bio).split("-").map(Number);
  let lo = bio.age || 0, hi = lo;
  if (by) {
    const t = new Date();
    const [y, m, d] = deathOf(bio) ? deathOf(bio).split("-").map(Number) : [t.getFullYear(), t.getMonth() + 1, t.getDate()];
    const age = (m1, d1, m2, d2) => y - by - (m1 < m2 || (m1 === m2 && d1 < d2) ? 1 : 0);  // на m1.d1, родился m2.d2
    [lo, hi] = [age(m || 1, d || 1, bm || 12, bd || 31), age(m || 12, d || 31, bm || 1, bd || 1)];
  }
  return hi ? `(${lo < hi ? `${lo}–` : ""}${hi} ${plural(hi, "год", "года", "лет")})` : "";
};
const uncPath = (f) => `\\\\${state.cat.server}\\${f.src}\\${f.rel.replaceAll("/", "\\")}`;
const smbUrl = (f) => `smb://${state.cat.server}/${encodeURI(`${f.src}/${f.rel}`)}`;
// «Открыть» на Windows — файл с шары открывается, как двойным щелчком в проводнике: плеером, который в Windows назначен
// для формата. Сайт сам так не может (браузер не пускает страницы к локальным и сетевым файлам) — ссылка
// kinoteka:<источник>/<путь>, её обработчик ставится на компьютер один раз (web/kinoteka-setup.txt — вставить в окно
// PowerShell; подсказка — openHelp).
// Не Windows — по-старому: плейлист VLC и smb://.
const IS_WIN = /Windows/.test(navigator.userAgent);
const openLink = (e, f, cls, inner, title = "Открыть в плеере компьютера — как двойной щелчок в проводнике") =>
  `<a class="${cls}" href="kinoteka:${encodeURIComponent(fileKey(f))}" data-open="${esc(e.key)}" title="${esc(title)}">${inner}</a>`;
const encodePath = (p) => encodeURI(p).replaceAll("#", "%23").replaceAll("?", "%3F");
const VIDEO_OK = /\.(mkv|mp4|m4v|avi|mov|wmv|mpg|mpeg|ts|m2ts|vob)$/i;
// Папки дисков — тоже: Blu-ray сервер играет по плейлисту (ISO — нет).
const playable = (e) => e.files.filter((f) => f.disc || VIDEO_OK.test(f.rel));

// -- версии фильма. Файлы одной записи — либо части одной версии (CD1/CD2, «Extended.1…4», «1 серия», «(1 of 3)»),
// либо разные версии (UHD-диск и 1080p-файл у «Титаника»; BDRemux и расширенная в 4 частях у «Омерзительной
// восьмёрки»). Части — файлы одной папки, имена которых отличаются только одним небольшим числом (номером части);
// папка диска — версия целиком. Без этого версии играли бы подряд, как части одного фильма.
const EDITIONS = [[/extended|\[ext\]|\bext\b|расширенн/i, "Расширенная"], [/director'?s[ ._-]?cut|режисс[её]рск/i, "Режиссёрская"],
  [/unrated|uncut/i, "Без цензуры"], [/theatrical|театральн/i, "Театральная"], [/imax/i, "IMAX"]];
const SOURCES = [[/bd-?remux|remux/i, "BDRemux", 3], [/web-?dl/i, "WEB-DL", 2], [/bd-?rip|blu-?ray/i, "BDRip", 2],
  [/web-?rip/i, "WEBRip", 1], [/hdtv|dvb/i, "HDTV", 1], [/dvd-?rip/i, "DVDRip", 0]];
const RESOLUTIONS = [[/2160p|\buhd\b|\b4k\b/i, "2160p", 3], [/1080[pi]/i, "1080p", 2], [/720p/i, "720p", 1]];

function splitParts(files) {
  const groups = new Map();
  for (const f of files) {
    const t = f.rel.split("/").pop().split(/(\d+)/);  // текст и числа вперемежку: числа — на нечётных местах
    const shape = t.filter((_, i) => i % 2 === 0).join("#");
    if (!groups.has(shape)) groups.set(shape, []);
    groups.get(shape).push({ f, nums: t.filter((_, i) => i % 2 === 1).map(Number) });
  }
  const out = [];
  for (const g of groups.values()) {
    const vary = g[0].nums.map((_, i) => i).filter((i) => g.some((x) => x.nums[i] !== g[0].nums[i]));
    const n = vary[0];
    if (g.length > 1 && vary.length === 1 && g.every((x) => x.nums[n] <= 20) && new Set(g.map((x) => x.nums[n])).size === g.length) {
      out.push(g.sort((a, b) => a.nums[n] - b.nums[n]).map((x) => x.f));
    } else {
      g.forEach((x) => out.push([x.f]));
    }
  }
  return out;
}

function versionsOf(e) {
  if (e._versions) return e._versions;
  // Части ищутся среди соседей по папке — и среди файлов, и среди папок дисков («JESUS_F_NTH_D1…D4» — 4 части).
  const groups = [], dirs = new Map();
  for (const f of playable(e)) {
    const dir = `${f.disc ? "disc:" : ""}${f.src}/${f.rel.slice(0, Math.max(0, f.rel.lastIndexOf("/")))}`;
    if (!dirs.has(dir)) dirs.set(dir, []);
    dirs.get(dir).push(f);
  }
  for (const files of dirs.values()) groups.push(...splitParts(files));
  const vs = groups.map((files) => {
    const text = files[0].rel, disc = files[0].disc;
    const find = (list) => list.find(([re]) => re.test(text));
    const ed = find(EDITIONS), src = find(SOURCES), res = find(RESOLUTIONS);
    const size = files.reduce((a, f) => a + (f.size || 0), 0);
    const source = disc && (!src || src[1] !== "BDRemux") ? "Blu-ray" : src?.[1];
    return {
      files, disc, size, uhd: res?.[2] === 3,
      label: [ed?.[1], source, res?.[1]].filter(Boolean).join(" "),
      info: [disc ? "диск Blu-ray" : (files[0].rel.split(".").pop() || "").toUpperCase(),
        files.length > 1 ? `${files.length} ${plural(files.length, "часть", "части", "частей")}` : "", size ? fmtSize(size) : ""].filter(Boolean).join(" · "),
      rank: (res?.[2] || 0) * 10 + (src?.[2] || 0) + (disc ? 1 : 0),
    };
  }).sort((a, b) => b.rank - a.rank || b.size - a.size);
  // Без меток качества — по имени («04. Jurassic World (2015) - By Wild Cat»); одинаковые подписи — с именем
  // («…TRINITY_T_BD…» и «…TRINITY_U_BD…» у «Блэйда 3» — театральная и без цензуры).
  const name = (v) => {
    const n = v.files[0].rel.split("/").pop().replace(/\.[a-z0-9]{2,4}$/i, "").replace(/[._]+/g, " ").trim();
    return n.length > 48 ? n.slice(0, 46) + "…" : n;
  };
  const labels = vs.map((v) => v.label);
  vs.forEach((v, i) => {
    if (!v.label) v.label = name(v);
    else if (labels.filter((l) => l === labels[i]).length > 1) v.label += ` · ${name(v)}`;
  });
  return (e._versions = vs);
}

/** Какую версию открыть: ту, где остановились; иначе лучшую, которую браузер покажет без перекодирования
 *  (нет HEVC — 1080p, а не UHD через медленное совместимое видео); иначе — лучшую. */
function defaultVersion(e, vs = versionsOf(e)) {
  const r = state.positions[e.key];
  const resumed = r && vs.find((v) => v.files.some((f) => fileKey(f) === r.file));
  if (resumed) return resumed;
  if (!canDecode({ codec: "hevc", bits: 10 })) return vs.find((v) => !v.uhd) || vs[0];
  return vs[0];
}

const m3uUrl = (e, v) => `/play/${encodeURIComponent(e.key)}.m3u` + (v ? "?" + v.files.map((f) => `f=${encodeURIComponent(fileKey(f))}`).join("&") : "");

// -- сериалы. Файл серии: s — сезон (null — не определён), e — номера серий (обычно одна; [] — доп. материал без
// номера), t — название из имени файла. e.eps — список серий с Кинопоиска {сезон: [[серия, ru, en, дата]]} или null.

const pad2 = (n) => String(n).padStart(2, "0");
const epCode = (s, n) => (s == null ? `Серия ${n}` : `S${pad2(s)}E${pad2(n)}`);
const fileCode = (f) => (f.e?.length ? epCode(f.s, f.e[0]) + (f.e.length > 1 ? `–${pad2(f.e[f.e.length - 1])}` : "") : f.t || "Доп. материал");

function seriesYears(e) {
  if (!e.year) return "";
  if (e.endYear && e.endYear !== e.year) return `${e.year}–${e.endYear}`;
  return e.completed === false ? `с ${e.year}` : String(e.year);
}

/** Качество файла серии: разрешение и источник; UHD — ниже, если браузер не умеет HEVC (иначе совместимое видео). */
function fileRank(f) {
  const res = RESOLUTIONS.find(([re]) => re.test(f.rel)), src = SOURCES.find(([re]) => re.test(f.rel));
  return (res?.[2] === 3 && !canDecode({ codec: "hevc", bits: 10 }) ? -100 : 0) + (res?.[2] || 0) * 10 + (src?.[2] || 0);
}
const fileTag = (f) => [f.src, RESOLUTIONS.find(([re]) => re.test(f.rel))?.[1] || f.rel.split(".").pop().toUpperCase(), fmtSize(f.size)].filter(Boolean).join(" · ");

/** Сезоны → серии (список Кинопоиска + файлы; у серии — файлы, лучший первым), доп. материалы без номера и
 *  порядок просмотра: лучший файл каждой серии по сезонам (файл на две серии — один раз). */
function seriesModel(e) {
  if (e._model) return e._model;
  const seasons = new Map();
  const ep = (s, n) => {
    if (!seasons.has(s)) seasons.set(s, new Map());
    const m = seasons.get(s);
    if (!m.has(n)) m.set(n, { s, n, ru: null, en: null, date: null, files: [] });
    return m.get(n);
  };
  for (const [s, list] of Object.entries(e.eps || {})) {
    for (const [n, ru, en, date] of list) Object.assign(ep(+s, n), { ru, en, date });
  }
  const extras = [];
  for (const f of playable(e)) {
    if (f.e?.length) f.e.forEach((n) => ep(f.s ?? null, n).files.push(f));
    else extras.push(f);
  }
  const list = [...seasons].sort(([a], [b]) => (a ?? 1e9) - (b ?? 1e9)).map(([s, m]) => ({
    s, eps: [...m.values()].sort((a, b) => a.n - b.n).map((x) => ({ ...x, files: x.files.sort((a, b) => fileRank(b) - fileRank(a)) })),
  }));
  const order = [];
  for (const { eps } of list) for (const x of eps) if (x.files[0] && !order.includes(x.files[0])) order.push(x.files[0]);
  // Что играет «Смотреть» и подряд в плеере: серии; у цикла без номеров («Города мира») — его файлы по порядку.
  return (e._model = { seasons: list, extras, order, play: order.length ? order : extras });
}

/** Серия файла в модели: названия с Кинопоиска. */
const episodeOf = (e, f) => f.e?.length && seriesModel(e).seasons.find((x) => x.s === (f.s ?? null))?.eps.find((x) => x.n === f.e[0]);
const epTitle = (e, f) => { const x = episodeOf(e, f); return x?.ru || x?.en || f.t || ""; };
const epLine = (e, f) => [fileCode(f), f.e?.length ? epTitle(e, f) : ""].filter(Boolean).join(" · ");
/** «6 сезон, 1 серия из 22» (в заголовке плеера); «из N» — только если у сезона есть список Кинопоиска (по одним
 *  файлам не узнать, сколько серий в сезоне), N — как на вкладке сезона. */
function epNumber(e, f) {
  if (!f.e?.length) return "доп. материал";
  const total = f.s != null && e.eps?.[f.s] ? seriesModel(e).seasons.find((x) => x.s === f.s)?.eps.length : 0;
  return (f.s != null ? `${f.s} сезон, ` : "") + (f.e.length > 1 ? `серии ${f.e[0]}–${f.e[f.e.length - 1]}` : `${f.e[0]} серия`)
    + (total ? ` из ${total}` : "");
}

// Просмотренные серии — в отметках сериала (marks.eps): «1-3» — 1 сезон, 3 серия («x-3» — сезон не определён).
const epKey = (s, n) => `${s ?? "x"}-${n}`;
const fileEps = (f) => (f.e || []).map((n) => epKey(f.s, n));
const seenEps = (e) => new Set(mark(e.key).eps || []);
/** Серия вышла (для серий без файла — можно отметить просмотренной): дата прошла; без даты — если в её сезоне есть
 *  вышедшие (сезон с датой-заглушкой и сериями без дат, как 4 сезон «Укрытия», — не вышел). */
function aired(season, x) {
  const today = new Date().toLocaleDateString("sv");  // ГГГГ-ММ-ДД по часам браузера
  return x.date ? x.date <= today : season.eps.some((y) => y.date && y.date <= today);
}
/** Серии, которые есть в коллекции (с файлами). */
const haveEps = (e) => seriesModel(e).seasons.flatMap((t) => t.eps.filter((x) => x.files.length).map((x) => epKey(x.s, x.n)));
async function markEps(e, codes, seen) {
  if (!codes.length) return;
  try {
    let m = await postMark({ key: e.key, eps: codes, seen });
    // Просмотрены все серии из коллекции (досмотрена последняя или отмечены вручную) — просмотрен и сериал.
    // Снятие отметки с серии отметку сериала не снимает.
    const have = haveEps(e);
    if (seen && !m.watched && have.length && have.every((c) => m.eps?.includes(c))) {
      m = await postMark({ key: e.key, watched: true });
      toast("Все серии просмотрены — сериал отмечен как просмотренный");
    }
    if (Object.keys(m).length) state.marks[e.key] = m;
    else delete state.marks[e.key];
    cards.delete(e.key);
    state.redrawSeries?.();  // из плеера ответ приходит уже после перерисовки страницы при его закрытии
  } catch (err) {
    toast(err.message, true);
  }
}

// -- состояние просмотра (решение пользователя 22.10): «Не смотрел» / «Просмотр начат» / «Просмотрено полностью».
// Само: 30 с просмотра — «начат» (у «полностью» не меняется: пересмотреть фрагмент); титры фильма или все серии —
// «полностью»; сняли отметку с серии или появились новые серии — уже не «полностью». Вручную — setViewState.
const VIEW_STATES = [["none", "Не смотрел"], ["started", "Просмотр начат"], ["full", "Просмотрено полностью"]];
function viewState(e) {
  const m = mark(e.key);
  if (m.watched) return "full";
  return m.started || m.eps?.length || state.positions[e.key] ? "started" : "none";
}
const epText = (code) => { const [s, n] = code.split("-"); return `${s === "x" ? "" : `${s} сезон, `}${n} серия`; };
const fmtAt = (at) => { const [d, t = ""] = at.split(" "); return `${fmtDate(d)} ${t}`.trim(); };
/** Последний просмотр: когда открывался или закрывался плеер (у сериала — какая серия) и на каком компьютере (pc — имя
 *  из админки, иначе имя в сети или IP); до 22.10 — время последней позиции. */
function lastView(e) {
  const m = mark(e.key), r = state.positions[e.key];
  if (m.last) return m.last;
  const f = r?.file && isSeries(e) && e.files.find((x) => fileKey(x) === r.file);
  return r?.at ? { at: r.at, ep: f ? fileEps(f)[0] : null } : null;
}
/** Кнопка состояния — на месте прежней «Просмотрено», с меню из трёх (как «Смотреть ▾» у версий). */
function stateBtnHtml(e) {
  const m = mark(e.key), st = viewState(e), series = isSeries(e);
  const label = st === "full" ? `Просмотрено${m.watched ? ` ${fmtDate(m.watched)}` : ""}` : VIEW_STATES.find(([k]) => k === st)[1];
  const hint = {
    none: series ? "Снимет отметки серий и забудет, где остановились" : "Забудет, где остановились",
    started: "Ставится само через 30 с просмотра",
    full: series ? "Отметит все серии, которые есть на шаре" : "Ставится само на титрах",
  };
  return `<button class="btn ghost vbtn ${st}" data-act="state" aria-haspopup="true" aria-expanded="false" title="Состояние просмотра">${{ none: ICON.ring, started: ICON.half, full: ICON.check }[st]}<span>${esc(label)}</span>${ICON.down}</button>
    <div class="vmenu narrow" hidden>${VIEW_STATES.map(([k, l]) => `<button data-state="${k}" class="${k === st ? "cur" : ""}"><b>${l}</b><span>${hint[k]}</span></button>`).join("")}</div>`;
}
const lastViewHtml = (e) => {
  const last = lastView(e);
  return last ? `Последний просмотр: <b>${esc(fmtAt(last.at))}${last.ep ? ` · ${esc(epText(last.ep))}` : ""}</b>`
    + (last.pc ? ` <span class="pc" title="Компьютер">${ICON.pc}${esc(last.pc)}</span>` : "") : "";
};
/** Кнопка состояния и «Последний просмотр» на открытой карточке — заново (после плеера, отметок серий). */
function refreshViewing(e) {
  if (location.hash !== filmHref(e)) return;
  const pick = $("#view-page .vpick"), last = $("#view-page .lastview");
  if (pick) pick.innerHTML = stateBtnHtml(e);
  if (last) {
    last.innerHTML = lastViewHtml(e);
    last.hidden = !last.innerHTML;
  }
}
/** Меню состояния: кнопка открывает / закрывает, пункт — setViewState, клик мимо — закрыть. */
function bindStatePick(page, e) {
  const pick = $(".vpick", page);
  const shut = (ev) => {
    if (ev?.target.closest(".vpick")) return;
    $(".vmenu", pick).hidden = true;
    $('[data-act="state"]', pick).setAttribute("aria-expanded", "false");
    document.removeEventListener("click", shut);
  };
  pick.addEventListener("click", (ev) => {
    const opt = ev.target.closest("[data-state]"), btn = ev.target.closest('[data-act="state"]');
    if (opt) {
      shut();
      setViewState(e, opt.dataset.state);
    } else if (btn) {
      const menu = $(".vmenu", pick);
      menu.hidden = !menu.hidden;
      btn.setAttribute("aria-expanded", String(!menu.hidden));
      if (!menu.hidden) setTimeout(() => document.addEventListener("click", shut));
    }
  });
}

/** Вручную: «Не смотрел» — снимаются отметки и позиции (с вопросом); «Просмотрено полностью» у сериала — отмечаются все
 *  серии; «Просмотр начат» у сериала из «полностью» — отметки серий снимаются (с вопросом). */
async function setViewState(e, st) {
  const m = mark(e.key), cur = viewState(e), n = m.eps?.length || 0, pos = state.positions[e.key];
  if (st === cur) return;
  const body = { key: e.key, state: st };
  if (st === "none" && (m.watched || n || pos)) {
    const lose = [m.watched ? "снимется «Просмотрено полностью»" : "", n ? `снимутся отметки с ${n} ${plural(n, "серии", "серий", "серий")}` : "",
      pos ? "забудется, где остановились" : ""].filter(Boolean);
    if (!confirm(`Отметить «Не смотрел»?${lose.length ? ` ${lose.join(", ").replace(/^./, (c) => c.toUpperCase())}.` : ""}`)) return;
  }
  if (st === "started" && cur === "full" && n) {
    if (!confirm(`Снять отметки со всех серий (${n})? Они снова станут непросмотренными, а сериал — «Просмотр начат».`)) return;
    body.reset = true;
  }
  try {
    const out = await postMark(body);
    if (Object.keys(out).length) state.marks[e.key] = out;
    else delete state.marks[e.key];
    if (st === "none") delete state.positions[e.key];
    cards.delete(e.key);
    if (isSeries(e)) showSeries(e.key);
    else showFilm(e.key);
    toast(`Отмечено: ${VIEW_STATES.find(([k]) => k === st)[1].toLowerCase()}`);
  } catch (err) {
    toast(err.message, true);
  }
}

function seasonsWord(e) {
  const n = seriesModel(e).seasons.filter((x) => x.s != null && x.eps.some((y) => y.files.length)).length;
  return n ? `${n} ${plural(n, "сезон", "сезона", "сезонов")}` : `${seriesModel(e).play.length} сер.`;
}

/** Что играть: все серии по порядку; f — с этим файлом вместо лучшего у его серии (другое качество),
 *  доп. материал — сам по себе. */
function seriesPlaylist(e, f = null) {
  const { play } = seriesModel(e);
  let files = play;
  if (f && !play.includes(f)) {
    files = f.e?.length ? [...new Set(play.map((x) => (x.s === f.s && x.e.some((n) => f.e.includes(n)) ? f : x)))] : [f];
  }
  return { files, label: "", info: "", series: true };
}

function toast(msg, bad = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("bad", bad);
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 3600);
}

function copyText(text) {
  // По http (сайт до 31.10; кроме localhost) navigator.clipboard недоступен — запасной способ через textarea.
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const ta = Object.assign(document.createElement("textarea"), { value: text });
  ta.style.cssText = "position:fixed;opacity:0";
  document.body.append(ta);
  ta.select();
  document.execCommand("copy");
  ta.remove();
  return Promise.resolve();
}

// ---------------------------------------------------------------- каталог

const catalogView = $("#view-catalog");
const pageView = $("#view-page");

// Размер постеров (ползунок у переключателя вида): CSS zoom у .grid — постер, подписи и значки крупнее вместе,
// столбцов меньше. Запоминается в браузере — у 4K-монитора и ноутбука свой.
const ZOOMS = [0.8, 0.9, 1, 1.15, 1.3, 1.5, 1.75, 2];
let zoomAt = Math.max(0, ZOOMS.indexOf(+store("zoom") || 1));
function setZoom(i, save = false) {
  zoomAt = Math.max(0, Math.min(ZOOMS.length - 1, i));
  document.documentElement.style.setProperty("--zoom", ZOOMS[zoomAt]);
  if (save) store("zoom", ZOOMS[zoomAt]);
  const box = $(".poster-size", catalogView);
  if (!box) return;
  $("input", box).value = zoomAt;
  box.title = `Размер постеров: ${Math.round(ZOOMS[zoomAt] * 100)} % (двойной щелчок — 100 %)`;
  $('[data-zoom="-1"]', box).disabled = zoomAt === 0;
  $('[data-zoom="1"]', box).disabled = zoomAt === ZOOMS.length - 1;
}
setZoom(zoomAt);

function readFilter(params) {
  for (const k of Object.keys(state.filter)) state.filter[k] = params.get(k) || "";
  $("#q").value = state.filter.q;
}

function writeFilter() {
  const p = new URLSearchParams(Object.entries(state.filter).filter(([, v]) => v));
  state.catalogHash = "#/" + (p.toString() ? "?" + p : "");
  if (location.hash !== state.catalogHash && (location.hash.startsWith("#/?") || ["", "#", "#/"].includes(location.hash))) {
    history.replaceState(null, "", state.catalogHash);
  }
}

function options(list, value) {
  return list.map(([v, label]) => `<option value="${esc(v)}"${String(v) === String(value) ? " selected" : ""}>${esc(label)}</option>`).join("");
}

// -- свои коллекции (решение пользователя 22.10): «Marvel», «James Bond», «Русские фильмы» — фильмы и сериалы
// вперемешку (data/collections.json). Создать — «＋ Новая коллекция…» в фильтре или в меню «Коллекции» карточки;
// добавить — из карточки, в режиме выбора (галочки на постерах) или все показанные; переименовать / удалить —
// полоса над выбранной коллекцией.
const NEW_COLL = "+new";
function setColls(colls) {
  state.colls = colls || {};
  state.collSets = new Map(Object.entries(state.colls).map(([id, c]) => [id, new Set(c.items)]));
  if (state.filter.coll && !state.colls[state.filter.coll]) state.filter.coll = "";
}
const sortedColls = () => Object.entries(state.colls).sort(([, a], [, b]) => a.name.localeCompare(b.name, "ru"));
const collEntries = (id) => (state.colls[id]?.items || []).map((k) => state.byKey.get(k)).filter(Boolean);
const collsOf = (key) => sortedColls().filter(([id]) => state.collSets.get(id).has(key));
function collOptions() {
  return options([["", "Все коллекции"], ...sortedColls().map(([id, c]) => [id, `${c.name} · ${collEntries(id).length}`]),
    [NEW_COLL, "＋ Новая коллекция…"]], state.filter.coll);
}
/** Пункты меню «в коллекцию»: key — запись карточки (её коллекции отмечены точкой), null — для панели выбора. */
function collMenuItems(key) {
  return sortedColls().map(([id, c]) => `<button data-coll="${esc(id)}" class="${key && state.collSets.get(id).has(key) ? "cur" : ""}">`
    + `<b>${esc(c.name)}</b><span>в коллекции: ${collEntries(id).length}</span></button>`).join("")
    + `<button data-coll="${NEW_COLL}"><b>＋ Новая коллекция…</b></button>`;
}
async function collsApi(body) {
  try {
    const r = await api("/api/collections", body);
    setColls(r.collections);
    const sel = $('select[data-f="coll"]', catalogView);
    if (sel) sel.innerHTML = collOptions();
    return r;
  } catch (err) {
    toast(err.message, true);
    return null;
  }
}
async function newCollection() {
  const name = prompt("Название новой коллекции — например, «Marvel» или «James Bond»")?.trim();
  if (!name) return null;
  const r = await collsApi({ action: "create", name });
  if (r) toast(`Коллекция «${name}» создана`);
  return r?.id || null;
}

/** Полоса над выбранной коллекцией: название, сколько фильмов и сериалов, «Переименовать» / «Удалить». */
function drawCollBar() {
  const bar = $("#coll-bar"), c = state.colls[state.filter.coll];
  bar.hidden = !c;
  if (!c) return;
  const list = collEntries(state.filter.coll), nf = list.filter((e) => !isSeries(e)).length, ns = list.length - nf;
  const what = [nf ? `${nf} ${plural(nf, "фильм", "фильма", "фильмов")}` : "", ns ? `${ns} ${plural(ns, "сериал", "сериала", "сериалов")}` : ""]
    .filter(Boolean).join(" и ");
  bar.innerHTML = `${ICON.coll}<b>${esc(c.name)}</b><span>${what || "пока пусто"}</span>
    ${list.length ? "" : `<span class="hint">Добавляйте из карточки фильма («В коллекцию ▾») или кнопкой «Выбрать» над каталогом</span>`}
    <span class="spacer"></span>
    <button class="btn ghost small" data-coll-act="rename">${ICON.edit}<span>Переименовать</span></button>
    <button class="btn ghost small" data-coll-act="delete">${ICON.x}<span>Удалить</span></button>`;
}
async function collBarClick(ev) {
  const b = ev.target.closest("[data-coll-act]"), id = state.filter.coll, c = state.colls[id];
  if (!b || !c) return;
  if (b.dataset.collAct === "rename") {
    const name = prompt("Новое название коллекции", c.name)?.trim();
    if (name && name !== c.name && await collsApi({ action: "rename", id, name })) applyFilters();
  } else if (confirm(`Удалить коллекцию «${c.name}»? Фильмы и сериалы останутся в каталоге.`)) {
    if (await collsApi({ action: "delete", id })) {
      toast(`Коллекция «${c.name}» удалена`);
      applyFilters();
    }
  }
}

// Режим выбора: «Выбрать» над каталогом — на постерах (и в таблице) клик выбирает; внизу панель: добавить выбранные
// или все показанные в коллекцию, убрать выбранные из открытой коллекции.
function setPicking(on) {
  state.picking = on;
  if (!on) clearPicked();
  catalogView.classList.toggle("picking", on);
  applyFilters();
}
function clearPicked() {
  for (const k of state.picked) cards.get(k)?.classList.remove("picked");
  state.picked.clear();
}
function pickClick(ev) {
  const el = state.picking && ev.target.closest("[data-key]");
  if (!el) return;
  ev.preventDefault();
  ev.stopPropagation();
  const k = el.dataset.key;
  if (!state.picked.delete(k)) state.picked.add(k);
  el.classList.toggle("picked", state.picked.has(k));
  drawPickbar();
}
function drawPickbar() {
  const bar = $("#pickbar");
  bar.hidden = !state.picking;
  $("#pick-btn").classList.toggle("on", state.picking);
  if (!state.picking) return void (bar.innerHTML = "");
  const n = state.picked.size, shown = state.shown.length, id = state.filter.coll, c = state.colls[id];
  const inColl = c ? [...state.picked].filter((k) => state.collSets.get(id).has(k)).length : 0;
  bar.innerHTML = `<span class="pb-n">${n ? `Выбрано: <b>${n}</b>` : "Отметьте фильмы и сериалы"}</span>
    ${n ? `<button class="btn ghost small" data-pb="clear">Снять выбор</button>` : ""}
    <span class="cpick"><button class="btn small" data-pb="menu"${n || shown ? "" : " disabled"}>${ICON.coll}<span>${n ? `Добавить выбранные (${n})` : `Добавить все показанные (${shown})`}</span>${ICON.down}</button>
      <div class="vmenu narrow up auto-close" hidden>${collMenuItems(null)}</div></span>
    ${inColl ? `<button class="btn ghost small" data-pb="remove">${ICON.x}<span>Убрать из «${esc(c.name)}» (${inColl})</span></button>` : ""}
    <button class="btn ghost small" data-pb="done">Готово</button>`;
}
async function pickbarClick(ev) {
  const b = ev.target.closest("[data-pb], [data-coll]");
  if (!b) return;
  const act = b.dataset.pb;
  if (act === "menu") return void ($("#pickbar .vmenu").hidden = !$("#pickbar .vmenu").hidden);
  if (act === "clear") return void (clearPicked(), drawPickbar());
  if (act === "done") return setPicking(false);
  if (act === "remove") {
    const id = state.filter.coll, c = state.colls[id], keys = [...state.picked].filter((k) => state.collSets.get(id).has(k));
    if (!confirm(`Убрать из коллекции «${c.name}»: ${keys.length}? Из каталога они не пропадут.`)) return;
    if (await collsApi({ action: "remove", id, keys })) {
      toast(`Из «${c.name}» убрано: ${keys.length}`);
      setPicking(false);
    }
    return;
  }
  const keys = state.picked.size ? [...state.picked] : state.shown.map((e) => e.key);  // выбранные или все показанные
  const id = b.dataset.coll === NEW_COLL ? await newCollection() : b.dataset.coll;
  if (!id) return;
  const before = state.collSets.get(id).size;
  if (await collsApi({ action: "add", id, keys })) {
    const added = state.collSets.get(id).size - before;
    toast(`В «${state.colls[id].name}» добавлено: ${added}${added < keys.length ? ` (ещё ${keys.length - added} там уже были)` : ""}`);
    setPicking(false);
  }
}

/** Карточка: «В коллекцию ▾» — коллекции с отметкой (клик — добавить / убрать), «＋ Новая коллекция…»; строка ссылок. */
function collBtnHtml(e) {
  const n = collsOf(e.key).length;
  return `<button class="btn ghost${n ? " on" : ""}" data-act="colls" aria-haspopup="true" title="Свои коллекции">${ICON.coll}<span>${n ? `В коллекциях · ${n}` : "В коллекцию"}</span>${ICON.down}</button>
    <div class="vmenu narrow auto-close" hidden>${collMenuItems(e.key)}</div>`;
}
const collsLineHtml = (e) => {
  const list = collsOf(e.key);
  return list.length ? `Коллекции: ${list.map(([id, c]) => `<a href="#/?coll=${encodeURIComponent(id)}">${esc(c.name)}</a>`).join(", ")}` : "";
};
function bindCollPick(page, e) {
  const pick = $(".cpick", page), line = $(".colls-line", page);
  pick.addEventListener("click", async (ev) => {
    if (ev.target.closest('[data-act="colls"]')) return void ($(".vmenu", pick).hidden = !$(".vmenu", pick).hidden);
    const opt = ev.target.closest("[data-coll]");
    if (!opt) return;
    const id = opt.dataset.coll === NEW_COLL ? await newCollection() : opt.dataset.coll;
    if (!id) return;
    const has = state.collSets.get(id).has(e.key);
    if (!await collsApi({ action: has ? "remove" : "add", id, keys: [e.key] })) return;
    toast(has ? `Убрано из «${state.colls[id].name}»` : `Добавлено в «${state.colls[id].name}»`);
    pick.innerHTML = collBtnHtml(e);
    $(".vmenu", pick).hidden = false;  // меню остаётся открытым: можно отметить несколько коллекций
    line.innerHTML = collsLineHtml(e);
    line.hidden = !line.innerHTML;
  });
}
// Меню «в коллекцию» закрываются кликом мимо
document.addEventListener("click", (ev) => {
  $$(".vmenu.auto-close:not([hidden])").forEach((m) => { if (!m.parentElement.contains(ev.target)) m.hidden = true; });
});

/** Записи раздела: без поиска — фильмы или сериалы (вкладки в шапке), с поиском — и те и другие;
 *  выбрана своя коллекция — её фильмы и сериалы вместе (решение пользователя 22.10). */
const kindPool = () => (state.filter.kind === "series" ? state.series : state.films);
const pool = (words) => (state.colls[state.filter.coll] ? collEntries(state.filter.coll) : words ? [...state.films, ...state.series] : kindPool());

// Фильтр «Страна» (решение пользователя 26.12): первым — «Отечественные»: СССР или Россия в странах и нет
// иностранного названия. По одной стране нельзя: у «Миссии невыполнимой 4», «РЭД 2», «Хитмэна» Россия — среди стран
// производства, а у «Брата 2» первой стоят США.
const OURS = "ours";
const isOurs = (e) => !e.orig && (e.countries || []).some((c) => c === "СССР" || c === "Россия");
const inCountry = (e, c) => (c === OURS ? isOurs(e) : (e.countries || []).includes(c));

function markKind(kind) {
  $$(".kinds a").forEach((a) => a.classList.toggle("active", a.dataset.kind === kind));
}

function buildCatalog() {
  const series = state.filter.kind === "series", films = kindPool();
  const genres = new Map();
  const countries = new Map();
  const decades = new Map();
  for (const e of films) {
    for (const g of e.genres) genres.set(g, (genres.get(g) || 0) + 1);
    for (const c of e.countries || []) countries.set(c, (countries.get(c) || 0) + 1);
    if (e.year) decades.set(Math.floor(e.year / 10) * 10, (decades.get(Math.floor(e.year / 10) * 10) || 0) + 1);
  }
  const genreOpts = [["", "Все жанры"], ...[...genres].sort((a, b) => b[1] - a[1]).map(([g, n]) => [g, `${g[0].toUpperCase() + g.slice(1)} · ${n}`])];
  const ours = films.filter(isOurs).length;
  const countryOpts = [["", "Все страны"], ...(ours ? [[OURS, `Отечественные · ${ours}`]] : []),
    ...[...countries].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "ru")).map(([c, n]) => [c, `${c} · ${n}`])];
  const decadeOpts = [["", "Все годы"], ...[...decades].sort((a, b) => b[0] - a[0]).map(([d, n]) => [d, `${d}-е · ${n}`])];
  const sources = state.cat.sources;
  catalogView.innerHTML = `
    <div class="marquee">
      <div>
        <h1>Сегодня в зале <em>${esc(films.length)}</em> ${series ? plural(films.length, "сериал", "сериала", "сериалов") : plural(films.length, "фильм", "фильма", "фильмов")}</h1>
        <div class="sub">Каталог обновлён ${esc(state.cat.time)} · \\\\${esc(state.cat.server)}</div>
      </div>
      <div class="sources" role="tablist">
        <button data-src="" class="active">Все<b>${films.length}</b></button>
        ${sources.filter((s) => (series ? s.series : s.count)).map((s) => `<button data-src="${esc(s.share)}">${esc(s.share)}<b>${series ? s.series : s.count}</b></button>`).join("")}
      </div>
    </div>
    <div class="filters">
      <span class="sel"><select data-f="genre" aria-label="Жанр">${options(genreOpts, state.filter.genre)}</select></span>
      <span class="sel"><select data-f="country" aria-label="Страна">${options(countryOpts, state.filter.country)}</select></span>
      <span class="sel"><select data-f="decade" aria-label="Годы">${options(decadeOpts, state.filter.decade)}</select></span>
      <span class="sel"><select data-f="rating" aria-label="Рейтинг">${options(RATINGS, state.filter.rating)}</select></span>
      <span class="sel"><select data-f="mark" aria-label="Отметки">${options(MARKS, state.filter.mark)}</select></span>
      <span class="sel"><select data-f="coll" aria-label="Коллекция">${collOptions()}</select></span>
      <button class="reset" id="reset" hidden>Сбросить</button>
      <span class="spacer"></span>
      <span class="count" id="count"></span>
      <button class="btn ghost small" id="pick-btn" title="Выбрать фильмы и сериалы — добавить в коллекцию">${ICON.check}<span>Выбрать</span></button>
      <span class="sel"><select data-f="sort" aria-label="Сортировка">${options(SORTS, state.filter.sort)}</select></span>
      <span class="view-tools">
        <span class="poster-size" role="group">
          <button data-zoom="-1" aria-label="Постеры мельче">${ICON.small}</button>
          <input type="range" min="0" max="${ZOOMS.length - 1}" step="1" aria-label="Размер постеров">
          <button data-zoom="1" aria-label="Постеры крупнее">${ICON.big}</button>
        </span>
        <span class="seg" role="group" aria-label="Вид">
          <button data-view="grid" title="Постеры">${ICON.grid}</button>
          <button data-view="table" title="Таблица">${ICON.list}</button>
        </span>
      </span>
    </div>
    <div class="coll-bar" id="coll-bar" hidden></div>
    <section class="hits-people" id="people-hits" hidden></section>
    <h2 class="res-h" id="films-h" hidden></h2>
    <div id="results"></div>
    <div class="pickbar" id="pickbar" hidden></div>`;

  $$(".sources button", catalogView).forEach((b) => b.addEventListener("click", () => {
    state.filter.src = b.dataset.src;
    applyFilters();
  }));
  $$("select[data-f]", catalogView).forEach((s) => s.addEventListener("change", async () => {
    if (s.dataset.f === "coll" && s.value === NEW_COLL) {  // «＋ Новая коллекция…» — создать и сразу открыть
      s.value = state.filter.coll;
      const id = await newCollection();
      if (id) state.filter.coll = id;
    } else {
      state.filter[s.dataset.f] = s.value;
    }
    applyFilters();
  }));
  $("#pick-btn").addEventListener("click", () => setPicking(!state.picking));
  $("#results").addEventListener("click", pickClick, true);  // в режиме выбора клик выбирает, а не открывает
  $("#coll-bar").addEventListener("click", collBarClick);
  $("#pickbar").addEventListener("click", pickbarClick);
  $$(".seg button", catalogView).forEach((b) => b.addEventListener("click", () => {
    state.view = b.dataset.view;
    store("view", state.view);
    applyFilters();
  }));
  const size = $(".poster-size", catalogView), range = $("input", size);
  range.addEventListener("input", () => setZoom(+range.value, true));
  range.addEventListener("dblclick", () => setZoom(ZOOMS.indexOf(1), true));
  $$("button", size).forEach((b) => b.addEventListener("click", () => setZoom(zoomAt + +b.dataset.zoom, true)));
  setZoom(zoomAt);
  $("#reset").addEventListener("click", () => {
    Object.assign(state.filter, { q: "", src: "", genre: "", country: "", decade: "", rating: "", mark: "", coll: "", sort: "" });
    $("#q").value = "";
    syncControls();
    applyFilters();
  });
  state.built = state.filter.kind;  // жанры, годы, папки — свои у каждого раздела
  state.firstPaint = true;
}

function syncControls() {
  $$(".sources button", catalogView).forEach((b) => b.classList.toggle("active", b.dataset.src === state.filter.src));
  $$("select[data-f]", catalogView).forEach((s) => {
    s.value = state.filter[s.dataset.f];
    s.classList.toggle("set", s.dataset.f !== "sort" && !!s.value);
  });
  $$(".seg button", catalogView).forEach((b) => b.classList.toggle("active", b.dataset.view === state.view));
  $(".poster-size", catalogView).hidden = state.view === "table";  // в таблице постеров нет
  const sortSel = $('select[data-f="sort"]', catalogView);
  sortSel.options[0].hidden = !state.filter.q;  // «по релевантности» — только при поиске
  sortSel.value = state.filter.sort || (state.filter.q ? "" : "title");
  const any = Object.entries(state.filter).some(([k, v]) => k !== "sort" && k !== "kind" && v);
  $("#reset").hidden = !any;
  markKind(state.filter.kind);
}

// Поиск под включёнными фильтрами (жанр, годы, отметки, папка) находит меньше — и фильтры легко забыть, они
// сохраняются в адресе. Тогда под заголовком «Фильмы» — сколько скрыто и кнопка «Искать без фильтров».
const FILTER_NAMES = { src: "папка", genre: "жанр", country: "страна", decade: "годы", rating: "рейтинг", mark: "отметки", coll: "коллекция" };
function hiddenByFilters(words, shown) {
  $("#filter-hint")?.remove();
  const f = state.filter, on = Object.keys(FILTER_NAMES).filter((k) => f[k]);
  if (!words || !on.length) return;
  const saved = { ...f };
  on.forEach((k) => (f[k] = ""));
  const all = filterBy(words).list.length;
  Object.assign(f, saved);
  if (all <= shown) return;
  const what = on.map((k) => {
    const sel = $(`select[data-f="${k}"]`, catalogView);
    const label = k === "src" ? f.src : sel?.selectedOptions[0]?.textContent.split(" · ")[0];
    return `${FILTER_NAMES[k]} «${label}»`;
  }).join(", ");
  const hint = document.createElement("div");
  hint.id = "filter-hint";
  hint.className = "filter-hint";
  hint.innerHTML = `Ещё ${all - shown} по запросу — скрыто фильтрами (${esc(what)}). <button class="btn ghost small">Искать без фильтров</button>`;
  $("button", hint).addEventListener("click", () => {
    on.forEach((k) => (state.filter[k] = ""));
    applyFilters();
  });
  $("#films-h").after(hint);
}

function filtered() {
  const { typed, swapped } = state.filter.q.trim() ? queryVariants(state.filter.q) : {};
  const res = filterBy(typed);
  if (typed && !res.list.length && swapped) {
    // Другая раскладка — только если по ней что-то нашлось; иначе остаётся набранное (и подсказки людей по нему).
    const alt = filterBy(swapped);
    if (alt.list.length) return { ...alt, alt: swapped.join(" ") };
  }
  return res;
}

function filterBy(words) {
  const f = state.filter;
  const out = [];
  for (const e of pool(words)) {
    if (f.src && !e.files.some((x) => x.src === f.src)) continue;
    if (f.genre && !e.genres.includes(f.genre)) continue;
    if (f.country && !inCountry(e, f.country)) continue;
    if (f.decade && !(e.year >= +f.decade && e.year < +f.decade + 10)) continue;
    if (f.rating && !((e.kp || 0) >= +f.rating)) continue;
    const m = mark(e.key);
    if (f.mark === "fav" && !m.fav) continue;
    if (f.mark === "seen" && !m.watched) continue;
    if (f.mark === "unseen" && viewState(e) !== "none") continue;
    if (f.mark === "new" && !e.added) continue;
    if (f.mark === "progress" && (viewState(e) !== "started" || (!isSeries(e) && filmDone(e)))) continue;
    let s = 1;
    if (words) {
      s = scoreFilm(state.hay.get(e.key), words);
      if (!s) continue;
    }
    out.push({ e, s });
  }
  const by = {
    "": (a, b) => b.s - a.s || (b.e.kp || 0) - (a.e.kp || 0),
    title: (a, b) => collator.compare(a.e._title, b.e._title),
    year: (a, b) => (b.e.year || 0) - (a.e.year || 0) || collator.compare(a.e._title, b.e._title),
    "year-asc": (a, b) => (a.e.year || 9999) - (b.e.year || 9999) || collator.compare(a.e._title, b.e._title),
    kp: (a, b) => (b.e.kp || 0) - (a.e.kp || 0),
    imdb: (a, b) => (b.e.imdb || 0) - (a.e.imdb || 0),
    added: (a, b) => b.e._added.localeCompare(a.e._added) || b.e._mtime - a.e._mtime,
  };
  const sort = f.sort || (words ? "" : "title");
  out.sort(by[sort] || by.title);
  return { list: out.map((x) => x.e), words };
}

const cards = new Map();

/** Значки на постере — «просмотрено» (вверху справа) и «избранное» (сердце внизу справа) — и полоска прогресса;
 *  каталог и «В нашей коллекции» у персоны. */
const posterMarks = (e, m = mark(e.key)) => `<div class="badges">${m.watched ? `<span class="badge seen" title="Просмотрено">${ICON.check}</span>` : ""}</div>`
  + `${m.fav ? `<span class="badge fav" title="Избранное">${ICON.heart}</span>` : ""}${progressBar(e)}`;

function cardEl(e) {
  let el = cards.get(e.key);
  if (el) return el;
  const m = mark(e.key);
  const p = posterUrl(e);
  const sub = e.orig && e.orig !== e.ru ? e.orig : "";
  el = document.createElement("a");
  el.className = "card" + (m.watched ? " seen-it" : "") + (state.picked.has(e.key) ? " picked" : "");
  el.href = filmHref(e);
  el.dataset.key = e.key;
  el.innerHTML = `
    <div class="frame">
      ${p ? `<img class="poster" src="${p}" alt="" loading="lazy" decoding="async">`
          : `<div class="slate"><b>${esc(e._title)}</b><span>${esc(e.year || "")}</span></div>`}
      ${isNew(e) ? '<span class="new">новинка</span>' : ""}
      ${posterMarks(e, m)}
    </div>
    <div class="t">${esc(e.ru || e.orig || e._title)}</div>
    <div class="o">${esc(sub) || "&nbsp;"}</div>
    <div class="m"><span>${esc(isSeries(e) ? seriesYears(e) : e.year || "")}</span>${e.kp ? `<span class="r${e.kp < 6 ? " low" : ""}">${fmtRating(e.kp)}</span>` : ""}${isSeries(e) ? `<span class="sn">${esc(seasonsWord(e))}</span>` : ""}</div>`;
  cards.set(e.key, el);
  return el;
}

const PERSON_ROLES = [["d", "режиссёр"], ["a", "в ролях"], ["w", "сценарист"], ["o", "оператор"], ["c", "композитор"], ["p", "продюсер"]];
const PEOPLE_SHOWN = 12;

function personCard(pid, n) {
  const [ru, en] = state.persons[pid] || [];
  const groups = new Set(state.personFilms.get(pid).map((x) => x.g));
  const what = PERSON_ROLES.filter(([g]) => groups.has(g)).map(([, label]) => label).slice(0, 2).join(", ");
  return `<a class="person-card" href="#/person/${pid}">
    <div class="ph-wrap"><img src="/photos/${pid}.jpg" alt="" loading="lazy"></div>
    <b>${esc(ru || en)}</b>${ru && en ? `<span class="en">${esc(en)}</span>` : ""}
    <span class="what">${what} · ${filmsWord(n)}</span></a>`;
}

/** Блок «Люди» в результатах поиска: персоны из коллекции, чьё имя (русское или английское) подходит под запрос. */
function renderPeopleHits(words) {
  const box = $("#people-hits");
  const hits = words ? state.personHay.map((p) => ({ pid: p.pid, s: scorePerson(p.hay, words) })).filter((p) => p.s)
    .map((p) => ({ ...p, n: new Set(state.personFilms.get(p.pid).map((x) => x.e.key)).size }))
    .sort((a, b) => b.s - a.s || b.n - a.n) : [];
  box.hidden = !hits.length;
  if (!hits.length) return (box.innerHTML = "");
  const draw = (limit) => {
    box.innerHTML = `
      <h2 class="res-h">Люди <small>${hits.length}</small></h2>
      <div class="people-grid">${hits.slice(0, limit).map(({ pid, n }) => personCard(pid, n)).join("")}</div>
      ${hits.length > limit ? `<button class="btn ghost small more-btn" id="more-people">Показать всех ${hits.length}</button>` : ""}`;
    $("#more-people", box)?.addEventListener("click", () => draw(hits.length));
  };
  draw(PEOPLE_SHOWN);
}

function applyFilters() {
  if (state.built !== state.filter.kind) buildCatalog();
  syncControls();
  writeFilter();
  const { list, words, alt } = filtered();
  state.shown = list;
  const total = pool(words).length;
  drawCollBar();
  drawPickbar();
  $("#count").innerHTML = (alt ? `по запросу «${esc(alt)}» · ` : "")
    + (list.length === total ? `<b>${list.length}</b>` : `<b>${list.length}</b> из ${total}`);
  renderPeopleHits(words);
  const filmsH = $("#films-h");
  filmsH.hidden = !words;
  filmsH.innerHTML = `${state.series.length ? "Фильмы и сериалы" : "Фильмы"} <small>${list.length}</small>`;
  hiddenByFilters(words, list.length);
  const box = $("#results");
  if (!state.films.length && !state.series.length) {  // каталог пуст: новая установка — в мастер, иначе в сетевых папках ничего не нашлось
    box.innerHTML = state.cat.empty
      ? '<div class="empty"><b>Каталог пока пуст</b>Укажите сетевые папки с фильмами и ключ Кинопоиска — <a href="#/setup">настройка</a></div>'
      : '<div class="empty"><b>В каталоге ничего нет</b>Проверьте <a href="#/admin/sources">сетевые папки</a> и <a href="#/updates">обновите каталог</a></div>';
    return;
  }
  if (!list.length) {
    const people = !$("#people-hits").hidden;
    box.innerHTML = `<div class="empty${people ? " small" : ""}"><b>${people ? "Фильмов не нашлось" : "Ничего не нашлось"}</b>`
      + `${people ? "Есть люди с таким именем — выше" : "Попробуйте другое название или сбросьте фильтры"}</div>`;
    return;
  }
  if (state.view === "table") return renderTable(box, list);
  let grid = $(".grid", box);
  if (!grid) {
    box.innerHTML = "";
    grid = Object.assign(document.createElement("div"), { className: "grid" });
    box.append(grid);
  }
  const els = list.map(cardEl);
  if (state.firstPaint) {
    els.slice(0, 36).forEach((el, i) => {
      el.classList.add("reveal");
      el.style.setProperty("--i", i);
      el.addEventListener("animationend", () => el.classList.remove("reveal"), { once: true });
    });
    state.firstPaint = false;
  }
  grid.replaceChildren(...els);
}

function renderTable(box, list) {
  const sorted = state.filter.sort;
  const th = (key, label) => `<th data-sort="${key}" class="${sorted === key ? "sorted" : ""}">${label}</th>`;
  box.innerHTML = `<div class="table-wrap"><table class="films">
    <thead><tr><th>№</th><th></th>${th("title", "Название")}${th("year", "Год")}<th>Жанр</th><th>Страна</th><th>Время</th>${th("kp", "КП")}${th("imdb", "IMDb")}<th>Где</th></tr></thead>
    <tbody>${list.map((e, i) => {
      const p = posterUrl(e);
      return `<tr data-key="${esc(e.key)}"${state.picked.has(e.key) ? ' class="picked"' : ""}>
        <td class="n">${i + 1}</td>
        <td class="p">${p ? `<img src="${p}" alt="" loading="lazy">` : '<div class="ph"></div>'}</td>
        <td class="ttl"><b>${esc(e.ru || e._title)}</b>${e.orig && e.orig !== e.ru ? `<span>${esc(e.orig)}</span>` : ""}</td>
        <td class="num">${esc(e.year || "")}</td>
        <td class="g">${esc(e.genres.slice(0, 3).join(", "))}</td>
        <td class="g">${esc((e.countries || []).slice(0, 2).join(", "))}</td>
        <td class="num">${esc(fmtLen(e.len))}</td>
        <td class="num kp">${fmtRating(e.kp)}</td>
        <td class="num">${fmtRating(e.imdb)}</td>
        <td class="src">${esc([...new Set(e.files.map((f) => f.src))].join(" · "))}</td></tr>`;
    }).join("")}</tbody></table></div>`;
  $$("tbody tr", box).forEach((tr) => tr.addEventListener("click", () => (location.hash = filmHref(state.byKey.get(tr.dataset.key)))));
  $$("th[data-sort]", box).forEach((h) => h.addEventListener("click", () => {
    state.filter.sort = h.dataset.sort;
    applyFilters();
  }));
}

function showCatalog(params) {
  readFilter(params);
  pageView.hidden = true;
  catalogView.hidden = false;
  document.title = "Кинотека";
  applyFilters();
  requestAnimationFrame(() => window.scrollTo(0, state.catalogScroll));
}

// ---------------------------------------------------------------- карточка фильма

/** «Назад» и «Вперёд» возвращают страницу такой, какой её оставили (жалоба пользователя 29.12: из карточки актёра —
 *  то наверх, то к списку актёров). visit — состояние открытой страницы: y — прокрутка, season — сезон, cast / coll —
 *  раскрытые сетки, facts, filmo; у каждой записи истории браузера своё. Новый переход — сверху и с начала. Прокрутку
 *  браузера отключаем: он возвращал её до того, как сайт нарисует страницу, и они перебивали друг друга.
 *  Каталог — отдельно (catalogScroll): туда возвращает и ссылка «Каталог». */
history.scrollRestoration = "manual";
const visits = new Map();  // id записи истории (history.state.visit) → visit
let visit = {};
function enterVisit() {
  if (!pageView.hidden) visit.y = window.scrollY;  // страница, с которой уходим
  let id = history.state?.visit;
  if (!id) history.replaceState({ visit: (id = Math.random()) }, "");
  if (!visits.has(id)) visits.set(id, {});
  return (visit = visits.get(id));
}

function openPage(html, title) {
  if (!catalogView.hidden) state.catalogScroll = window.scrollY;
  catalogView.hidden = true;
  pageView.hidden = false;
  pageView.innerHTML = html;
  document.title = title ? `${title} — Кинотека` : "Кинотека";
  window.scrollTo(0, 0);
}

const crumbs = (extra = "") => `<nav class="crumbs"><a href="${esc(state.catalogHash)}">${ICON.back}<span>Каталог</span></a>${extra}</nav>`;

function personLinks(ids) {
  return ids.map((pid) => `<a href="#/person/${pid}">${esc(personName(pid))}</a>`).join(", ");
}

function castHtml(list) {
  return list.map(([pid, role]) => `
    <a href="#/person/${pid}">
      <div class="ph-wrap"><img src="/photos/${pid}.jpg" alt="" loading="lazy"></div>
      <b>${esc(personName(pid))}</b>${role ? `<span>${esc(role)}</span>` : ""}
    </a>`).join("");
}

/** Чего нет в карточке. ext — карточка запрошена целиком (полное описание, страна, длительность, слоган, возраст);
 *  без него — только краткое описание из старых прогонов (для MD-отчётов). staff — загружена съёмочная группа. */
function missingData(e) {
  if (!e.id) return [];
  return [
    ...(e.ext === false ? ["полное описание, страна, длительность, слоган, возраст"] : []),
    ...(e.staff === false ? ["актёры и съёмочная группа"] : []),
    ...(isSeries(e) && !e.eps ? ["список серий"] : []),
  ];
}

/** Файлы карточки по версиям (по порядку версий); то, что не версия (не видео), — в конце без заголовка. */
function fileGroups(e, vs) {
  const used = new Set(vs.flatMap((v) => v.files));
  const idx = (f) => e.files.indexOf(f);
  return [
    ...vs.map((v, n) => ({ v, n, list: v.files.map((f) => ({ f, i: idx(f) })) })),
    ...(e.files.some((f) => !used.has(f)) ? [{ v: null, n: -1, list: e.files.filter((f) => !used.has(f)).map((f) => ({ f, i: idx(f) })) }] : []),
  ];
}

function showFilm(key) {
  const e = state.byKey.get(key);
  if (!e) return openPage(`${crumbs()}<div class="empty"><b>Фильм не найден</b>Возможно, файл удалили или переименовали — обновите каталог</div>`);
  markKind("");
  const m = mark(key);
  const p = posterUrl(e);
  const gaps = missingData(e);
  const vs = versionsOf(e), defVer = defaultVersion(e, vs);
  const crew = e.crew || {};
  const files = playable(e);
  const meta = [
    (e.countries || []).join(", "), fmtLen(e.len),
    e.age ? `<span class="age">${esc(e.age)}</span>` : "",
  ].filter(Boolean);
  const sub = [e.orig && e.orig !== e.ru ? esc(e.orig) : "", esc(e.year || "")].filter(Boolean).join(", ");
  const slogan = e.slogan && e.slogan !== "-" ? e.slogan : "";
  const kpLink = e.id ? `https://www.kinopoisk.ru/film/${e.id}/` : null;
  const crewRows = Object.entries(CREW_LABELS).filter(([g]) => crew[g]?.length)
    .map(([g, [one, many]]) => `<div><dt>${crew[g].length > 1 ? many : one}</dt><dd>${personLinks(crew[g])}</dd></div>`).join("");
  const cast = crew.a || [];

  openPage(`
    <article class="page">
      ${p ? `<div class="backdrop"><img src="${p}" alt=""></div>` : ""}
      ${crumbs()}
      <div class="hero">
        ${posterBig(p, "film", e.id) || `<div class="poster-big"><div class="slate"><b>${esc(e._title)}</b><span>${esc(e.year || "")}</span></div></div>`}
        <div>
          <div class="kicker">${esc(e.genres.join(" · ") || "фильм")}</div>
          <h1>${esc(e.ru || e.orig || e._title)}</h1>
          ${sub ? `<div class="orig">${sub}</div>` : ""}
          ${meta.length ? `<div class="meta-line">${meta.map((x) => `<span>${x.startsWith("<") ? x : esc(x)}</span>`).join("")}</div>` : ""}
          <div class="ratings">
            <div class="rating${e.kp ? "" : " none"}"><b>${fmtRating(e.kp)}</b><span>Кинопоиск</span></div>
            <div class="rating${e.imdb ? "" : " none"}"><b>${fmtRating(e.imdb)}</b><span>IMDb</span></div>
          </div>
          ${slogan ? `<p class="slogan">${esc(slogan)}</p>` : ""}
          <div class="actions">
            ${files.length ? `<span class="split">
                <button class="btn" data-act="play">${ICON.play}<span>${esc(playLabel(e))}</span></button>
                ${vs.length > 1 ? `<button class="btn split-more" data-act="versions" aria-haspopup="true" aria-expanded="false" title="Выбрать версию">${ICON.down}</button>
                <div class="vmenu" hidden>${vs.map((v, i) => `<button data-ver="${i}" class="${v === defVer ? "cur" : ""}"><b>${esc(v.label)}</b><span>${esc(v.info)}</span></button>`).join("")}</div>` : ""}
              </span>
              ${IS_WIN ? openLink(e, defVer.files[0], "btn ghost", `${ICON.ext}<span>Открыть</span>`, `Открыть в плеере компьютера — как двойной щелчок в проводнике${vs.length > 1 ? ` (${defVer.label})` : ""}${defVer.files.length > 1 ? "; это первая часть, остальные — в «Файлах»" : ""}`)
                : `<a class="btn ghost" href="${m3uUrl(e, defVer)}" title="Плейлист для VLC${vs.length > 1 ? `: ${esc(defVer.label)}` : ""} (все части)">${ICON.vlc}<span>VLC</span></a>`}` : ""}
            <button class="btn ghost fav${m.fav ? " on" : ""}" data-act="fav">${ICON.heart}<span>${m.fav ? "В избранном" : "В избранное"}</span></button>
            <span class="vpick">${stateBtnHtml(e)}</span>
            <span class="cpick">${collBtnHtml(e)}</span>
            ${kpLink ? `<a class="btn ghost" href="${kpLink}" target="_blank" rel="noopener">${ICON.ext}<span>Кинопоиск</span></a>` : ""}
            ${e.id ? `<button class="btn ghost${gaps.length ? " attn" : ""}" data-act="refresh" title="Запросить карточку и съёмочную группу заново (2 запроса к API)">${ICON.refresh}<span>Обновить</span></button>` : ""}
            <button class="btn ghost" data-act="fix" title="Неверно определён фильм">${ICON.edit}<span>Исправить</span></button>
          </div>
          <p class="lastview"${lastView(e) ? "" : " hidden"}>${lastViewHtml(e)}</p>
          <p class="colls-line"${collsOf(e.key).length ? "" : " hidden"}>${collsLineHtml(e)}</p>
          ${gaps.length ? `<p class="gaps">${ICON.refresh}<span><b>Краткие данные.</b> Не загружено: ${esc(gaps.join(", "))}.
            Подгрузится ночью само (автодогрузка) или сразу — кнопкой «Обновить», 2 запроса к Кинопоиску.</span></p>` : ""}
          <div id="fix"></div>
          ${e.desc ? `<p class="desc">${esc(e.desc)}</p>` : ""}
        </div>
      </div>
      ${crewRows ? `
        <section class="section"><h2>Съёмочная группа</h2><dl class="crew">${crewRows}</dl></section>` : e.id && !cast.length ? `
        <section class="section"><h2>Съёмочная группа</h2>
          <p class="note">Актёры и съёмочная группа ещё не загружены: догрузятся при следующих обновлениях каталога или сразу — кнопкой «Обновить».</p></section>` : ""}
      ${cast.length ? `
        <section class="section"><h2>В ролях <small>${cast.length}</small></h2>
          <div class="cast" id="cast">${castHtml(cast)}</div>
          <button class="btn ghost small more-btn" id="more-cast" hidden></button>
        </section>` : ""}
      <section class="section"><h2>Файлы <small>${e.files.length}</small></h2>
        <div class="files">${fileGroups(e, vs).map(({ v, n, list }) => `
          ${v && vs.length > 1 ? `<div class="ver"><div><b>${esc(v.label)}</b><span>${esc(v.info)}</span></div>
            <button class="btn ghost small" data-pver="${n}">${ICON.play}<span>Смотреть эту версию</span></button></div>` : ""}
          ${list.map(({ f, i }) => `
          <div class="file">
            <span class="src">${esc(f.src)}</span>
            <div class="path">${esc(f.rel)}${f.disc ? "/" : ""}
              <small>${[f.disc ? `папка диска${f.size ? ` · ${fmtSize(f.size)}` : ""}` : fmtSize(f.size), f.mtime ? `файл от ${fmtTs(f.mtime)}` : "", f.seen ? `в каталоге с ${fmtDate(f.seen)}` : ""].filter(Boolean).join(" · ")}</small></div>
            <div class="ops">
              <button class="btn ghost small" data-copy="${i}" title="${esc(uncPath(f))}">${ICON.copy}<span>Путь</span></button>
              ${IS_WIN ? openLink(e, f, "btn ghost small", `${ICON.ext}<span>Открыть</span>`)
                : `<a class="btn ghost small" href="${esc(smbUrl(f))}" title="Открыть через smb:// (если система умеет)">${ICON.folder}<span>smb</span></a>`}
              ${f.disc || VIDEO_OK.test(f.rel) ? `<button class="btn ghost small" data-play="${i}">${ICON.play}<span>В браузере</span></button>` : ""}
            </div>
          </div>`).join("")}`).join("")}
        </div>
      </section>
    </article>`, e.ru || e.orig);

  const page = pageView;
  if (cast.length) foldCast(page);
  $$("[data-copy]", page).forEach((b) => b.addEventListener("click", () => {
    const path = uncPath(e.files[+b.dataset.copy]);
    copyText(path).then(() => toast(`Скопировано: ${path}`), () => toast("Не удалось скопировать", true));
  }));
  $$("[data-play]", page).forEach((b) => b.addEventListener("click", () => openPlayer(e, e.files[+b.dataset.play])));
  page.querySelector('[data-act="play"]')?.addEventListener("click", () => openPlayer(e));  // с места, где остановились
  warmPlay(e);
  const menu = $(".vmenu", page), more = page.querySelector('[data-act="versions"]');
  const shut = (ev) => { if (!ev || !ev.target.closest(".split")) { menu.hidden = true; more.setAttribute("aria-expanded", "false"); document.removeEventListener("click", shut); } };
  more?.addEventListener("click", () => {
    menu.hidden = !menu.hidden;
    more.setAttribute("aria-expanded", String(!menu.hidden));
    if (!menu.hidden) setTimeout(() => document.addEventListener("click", shut));
  });
  $$("[data-ver]", page).forEach((b) => b.addEventListener("click", () => { shut(); openPlayer(e, null, vs[+b.dataset.ver]); }));
  $$("[data-pver]", page).forEach((b) => b.addEventListener("click", () => openPlayer(e, null, vs[+b.dataset.pver])));
  page.querySelector('[data-act="fav"]').addEventListener("click", () => setMark(e, { fav: !mark(key).fav }));
  bindStatePick(page, e);
  bindCollPick(page, e);
  page.querySelector('[data-act="refresh"]')?.addEventListener("click", (ev) => refreshFilm(e, ev.currentTarget));
  page.querySelector('[data-act="fix"]').addEventListener("click", () => toggleFix(e));
}

// -- страница сериала: шапка как у фильма, сезоны вкладками, серии списком (с Кинопоиска; каких файлов нет — серым)

function showSeries(key) {
  const e = state.byKey.get(key);
  if (!e || !isSeries(e)) return openPage(`${crumbs()}<div class="empty"><b>Сериал не найден</b>Возможно, папку удалили или переименовали — обновите каталог</div>`);
  markKind("series");
  const m = mark(key), p = posterUrl(e), model = seriesModel(e), gaps = missingData(e);
  const crew = e.crew || {}, cast = crew.a || [];
  const have = model.play.length, total = model.seasons.reduce((a, x) => a + x.eps.length, 0);
  const sub = [e.orig && e.orig !== e.ru ? esc(e.orig) : "", esc(seriesYears(e))].filter(Boolean).join(", ");
  const hasSeasons = model.seasons.some((x) => x.s != null && x.eps.some((y) => y.files.length));
  const meta = [(e.countries || []).join(", "), hasSeasons ? seasonsWord(e) : "",  // без сезонов seasonsWord — то же число серий
    total ? `${have} из ${total} ${plural(total, "серии", "серий", "серий")}` : `${have} ${plural(have, "серия", "серии", "серий")}`,
    e.len ? `серия ~${fmtLen(e.len)}` : ""].filter(Boolean);
  const kpLink = e.id ? `https://www.kinopoisk.ru/film/${e.id}/` : null;
  const crewRows = Object.entries(CREW_LABELS).filter(([g]) => crew[g]?.length)
    .map(([g, [one, many]]) => `<div><dt>${crew[g].length > 1 ? many : one}</dt><dd>${personLinks(crew[g])}</dd></div>`).join("");
  // Открыть сезон, где остановились; иначе первый с файлами.
  const r = state.positions[key], rf = r && e.files.find((f) => fileKey(f) === r.file);
  const tabs = [...model.seasons.map((x) => ({ s: x.s, eps: x.eps })), ...(model.extras.length ? [{ extras: true }] : [])];
  let cur = visit.season ?? tabs.findIndex((t) => !t.extras && rf && t.s === (rf.s ?? null));
  if (cur < 0 || cur >= tabs.length) cur = Math.max(0, tabs.findIndex((t) => t.extras || t.eps.some((x) => x.files.length)));

  openPage(`
    <article class="page">
      ${p ? `<div class="backdrop"><img src="${p}" alt=""></div>` : ""}
      ${crumbs()}
      <div class="hero">
        ${posterBig(p, "film", e.id) || `<div class="poster-big"><div class="slate"><b>${esc(e._title)}</b><span>${esc(seriesYears(e))}</span></div></div>`}
        <div>
          <div class="kicker">${esc(["сериал", ...e.genres].join(" · "))}</div>
          <h1>${esc(e.ru || e.orig || e._title)}</h1>
          ${sub ? `<div class="orig">${sub}</div>` : ""}
          <div class="meta-line">${meta.map((x) => `<span>${esc(x)}</span>`).join("")}${e.age ? `<span><span class="age">${esc(e.age)}</span></span>` : ""}</div>
          ${e.id ? `<div class="ratings">
            <div class="rating${e.kp ? "" : " none"}"><b>${fmtRating(e.kp)}</b><span>Кинопоиск</span></div>
            <div class="rating${e.imdb ? "" : " none"}"><b>${fmtRating(e.imdb)}</b><span>IMDb</span></div>
          </div>` : ""}
          <div class="actions">
            ${have ? `<button class="btn" data-act="play">${ICON.play}<span>${esc(playLabel(e))}</span></button>` : ""}
            <button class="btn ghost fav${m.fav ? " on" : ""}" data-act="fav">${ICON.heart}<span>${m.fav ? "В избранном" : "В избранное"}</span></button>
            <span class="vpick">${stateBtnHtml(e)}</span>
            <span class="cpick">${collBtnHtml(e)}</span>
            ${kpLink ? `<a class="btn ghost" href="${kpLink}" target="_blank" rel="noopener">${ICON.ext}<span>Кинопоиск</span></a>` : ""}
            ${e.id ? `<button class="btn ghost${gaps.length ? " attn" : ""}" data-act="refresh" title="Запросить карточку, съёмочную группу и список серий заново (3 запроса к API)">${ICON.refresh}<span>Обновить</span></button>` : ""}
          </div>
          <p class="lastview"${lastView(e) ? "" : " hidden"}>${lastViewHtml(e)}</p>
          <p class="colls-line"${collsOf(e.key).length ? "" : " hidden"}>${collsLineHtml(e)}</p>
          ${gaps.length ? `<p class="gaps">${ICON.refresh}<span><b>Краткие данные.</b> Не загружено: ${esc(gaps.join(", "))}.
            Подгрузится ночью само (автодогрузка) или сразу — кнопкой «Обновить», 3 запроса к Кинопоиску.</span></p>` : ""}
          ${e.id ? "" : `<p class="gaps">${ICON.refresh}<span><b>Ещё не сопоставлен с Кинопоиском</b> — название из имени папки.
            Список серий, описание и актёры появятся после ближайшего обновления каталога (когда будет лимит запросов).</span></p>`}
          ${e.desc ? `<p class="desc">${esc(e.desc)}</p>` : ""}
        </div>
      </div>
      <section class="section"><h2>Серии <small>${have}</small></h2>
        <div class="sources seasons" role="tablist">${tabs.map((t, i) => {
          const n = t.extras ? model.extras.length : t.eps.filter((x) => x.files.length).length;
          const label = t.extras ? "Доп. материалы" : t.s == null ? "Без сезона" : `${t.s} сезон`;
          return `<button data-tab="${i}" class="${i === cur ? "active" : ""}">${label}<b>${n}${!t.extras && e.eps && n < t.eps.length ? `/${t.eps.length}` : ""}</b></button>`;
        }).join("")}</div>
        <div id="eps"></div>
      </section>
      ${crewRows ? `<section class="section"><h2>Съёмочная группа</h2><dl class="crew">${crewRows}</dl></section>` : ""}
      ${cast.length ? `
        <section class="section"><h2>В ролях <small>${cast.length}</small></h2>
          <div class="cast" id="cast">${castHtml(cast)}</div>
          <button class="btn ghost small more-btn" id="more-cast" hidden></button>
        </section>` : ""}
    </article>`, e.ru || e.orig);

  const page = pageView;
  const drawEps = () => {
    const t = tabs[cur], r = state.positions[key];
    const rows = t.extras ? model.extras.map((f) => ({ n: "", ru: f.t || f.rel.split("/").pop(), files: [f] })) : t.eps;
    const seasonFiles = t.extras ? [] : model.order.filter((f) => (f.s ?? null) === t.s);
    const seen = seenEps(e);
    refreshViewing(e);  // состояние сериала могло смениться само — после последней серии или снятой отметки
    // Отмечать можно и вышедшие серии, которых нет на шаре (смотрели раньше где-то ещё; решение пользователя 22.10).
    // «Сезон просмотрен» — по сериям с файлами (у сезона без файлов — по вышедшим); «Отметить сезон» — все вышедшие.
    const markable = (x) => x.files.length || aired(t, x);
    const seasonCodes = t.extras ? [] : t.eps.filter(markable).map((x) => epKey(x.s, x.n));
    const doneEps = t.extras ? [] : t.eps.some((x) => x.files.length) ? t.eps.filter((x) => x.files.length) : t.eps.filter(markable);
    const allSeen = doneEps.length && doneEps.every((x) => seen.has(epKey(x.s, x.n)));
    $("#eps", page).innerHTML = `
      ${seasonFiles.length || seasonCodes.length ? `<div class="eps-ops">
        ${seasonFiles.length ? `<a class="btn ghost small" href="${m3uUrl(e, { files: seasonFiles })}" title="Плейлист сезона для VLC">${ICON.vlc}<span>Сезон в VLC</span></a>` : ""}
        ${seasonCodes.length ? `<button class="btn ghost small${allSeen ? " on" : ""}" data-seen-season>${ICON.check}<span>${allSeen ? "Сезон просмотрен" : "Отметить сезон"}</span></button>` : ""}</div>` : ""}
      <div class="eps">${rows.map((x) => {
        const f0 = x.files[0], here = r && x.files.find((f) => fileKey(f) === r.file);
        const title = x.ru || x.en || f0?.t || (x.n ? `Серия ${x.n}` : "");
        const info = [x.en && x.en !== title ? x.en : "", fmtDate(x.date), f0 ? "" : "нет файла"].filter(Boolean).join(" · ");
        const code = x.n !== "" ? epKey(x.s, x.n) : null, w = code && seen.has(code);
        const at = x.files.map((f) => epPos(e, f)).find(Boolean);  // где остановились в этой серии
        return `<div class="ep${f0 ? "" : " missing"}${here ? " cur" : ""}${w ? " watched" : ""}">
          <span class="ep-n">${esc(x.n)}</span>
          <div class="ep-t"><b>${esc(title)}</b>${info ? `<small>${esc(info)}</small>` : ""}</div>
          <div class="ops">${x.files.map((f) => `<button class="btn ghost small" data-play="${e.files.indexOf(f)}" title="${esc(f.rel)}">${ICON.play}<span>${esc(x.files.length > 1 ? fileTag(f) : fmtSize(f.size) || "Смотреть")}</span></button>`).join("")}
            ${f0 ? `<button class="btn ghost small" data-copy="${e.files.indexOf(f0)}" title="${esc(uncPath(f0))}">${ICON.copy}<span>Путь</span></button>` : ""}
            ${f0 && IS_WIN ? openLink(e, f0, "btn ghost small", ICON.ext) : ""}
            ${code && (f0 || aired(t, x)) ? `<button class="btn ghost small ep-seen${w ? " on" : ""}" data-seen="${esc(code)}" title="${w ? "Просмотрено — снять отметку" : "Отметить просмотренной"}">${ICON.check}</button>` : ""}</div>
          ${at?.dur ? `<i class="ep-bar" style="width:${Math.min(100, (at.pos / at.dur) * 100).toFixed(1)}%" title="Остановились на ${clock(at.pos)}"></i>` : ""}
        </div>`;
      }).join("")}</div>`;
    $$("[data-seen]", page).forEach((b) => b.addEventListener("click", async () => {
      await markEps(e, [b.dataset.seen], !seen.has(b.dataset.seen));
      drawEps();
    }));
    $("[data-seen-season]", page)?.addEventListener("click", async () => {
      await markEps(e, seasonCodes, !allSeen);
      drawEps();
    });
    $$("[data-play]", page).forEach((b) => b.addEventListener("click", () => openPlayer(e, e.files[+b.dataset.play])));
    $$("[data-copy]", page).forEach((b) => b.addEventListener("click", () => {
      const path = uncPath(e.files[+b.dataset.copy]);
      copyText(path).then(() => toast(`Скопировано: ${path}`), () => toast("Не удалось скопировать", true));
    }));
  };
  drawEps();
  state.redrawSeries = () => {  // после плеера: «Продолжить · S02E05», отметка текущей серии
    if (location.hash !== filmHref(e)) return;
    const label = $('[data-act="play"] span', page);
    if (label) label.textContent = playLabel(e);
    drawEps();
  };
  $$("[data-tab]", page).forEach((b) => b.addEventListener("click", () => {
    cur = visit.season = +b.dataset.tab;
    $$("[data-tab]", page).forEach((x) => x.classList.toggle("active", x === b));
    drawEps();
  }));
  if (cast.length) foldCast(page);
  page.querySelector('[data-act="play"]')?.addEventListener("click", () => openPlayer(e));
  warmPlay(e);
  page.querySelector('[data-act="fav"]').addEventListener("click", () => setMark(e, { fav: !mark(key).fav }));
  bindStatePick(page, e);
  bindCollPick(page, e);
  page.querySelector('[data-act="refresh"]')?.addEventListener("click", (ev) => refreshFilm(e, ev.currentTarget));
}

/** Из плеера, молча и без перерисовки карточки (под ней плеер): «Последний просмотр», «просмотр начат».
 *  beacon — вкладка закрывается: обычный запрос браузер может оборвать. */
async function noteMark(e, change, beacon = false) {
  const body = { key: e.key, ...change };
  if (beacon) return navigator.sendBeacon?.("/api/marks", new Blob([JSON.stringify(body)], { type: "application/json" }));
  try {
    state.marks[e.key] = await postMark(body);
    cards.delete(e.key);
    refreshViewing(e);
  } catch {
    // не мешать просмотру
  }
}

/** Фильм досмотрен до титров — отметка «просмотрено» (без перерисовки карточки: под ней плеер). */
async function markWatched(e) {
  try {
    state.marks[e.key] = await postMark({ key: e.key, watched: true });
    cards.delete(e.key);
    toast("Отмечено как просмотренное");
  } catch (err) {
    toast(err.message, true);
  }
}

async function setMark(e, change) {
  try {
    const m = await postMark({ key: e.key, ...change });
    if (Object.keys(m).length) state.marks[e.key] = m;
    else delete state.marks[e.key];
    cards.delete(e.key);
    if (isSeries(e)) showSeries(e.key);
    else showFilm(e.key);
    toast(change.fav ? "Добавлено в избранное" : "Убрано из избранного");
  } catch (err) {
    toast(err.message, true);
  }
}

async function refreshFilm(e, btn) {
  btn.classList.add("busy");
  btn.disabled = true;
  try {
    await api("/api/refresh/film", { key: e.key });
    await loadCatalog();
    cards.clear();
    if (isSeries(e)) showSeries(e.key);
    else showFilm(e.key);
    toast("Карточка обновлена с Кинопоиска");
    pollStatus();
  } catch (err) {
    toast(err.message, true);
    btn.classList.remove("busy");
    btn.disabled = false;
  }
}

// -- ручное исправление сопоставления (overrides.json)

async function toggleFix(e) {
  const box = $("#fix");
  if (box.innerHTML) return (box.innerHTML = "");
  if (!state.overrides) state.overrides = await api("/api/overrides").catch(() => ({}));
  const keys = e.files.map((f) => `${f.src}/${f.rel}`);
  const current = keys.map((k) => state.overrides[k]).filter((v) => v !== undefined);
  box.innerHTML = `
    <div class="panel">
      <h3>Исправить сопоставление</h3>
      <p>Сейчас: ${e.id ? `<a class="note" href="https://www.kinopoisk.ru/film/${e.id}/" target="_blank" rel="noopener">${esc(e._title)}${e.year ? ` (${e.year})` : ""} — kinopoisk.ru/film/${e.id}</a>` : "не найден на Кинопоиске"}.
        ${current.length ? `Есть ручное исправление: <code>${esc(JSON.stringify(current[0]))}</code>.` : ""}</p>
      <p>Вставьте ссылку на нужный фильм с kinopoisk.ru или его id. Запись попадёт в <code>overrides.json</code> для ${keys.length > 1 ? `всех ${keys.length} файлов` : "этого файла"}.</p>
      <div class="row">
        <input class="field" id="fix-in" placeholder="https://www.kinopoisk.ru/film/301/" autocomplete="off">
        <button class="btn small" id="fix-check">Проверить</button>
      </div>
      <div id="fix-found"></div>
      <div class="row">
        <button class="btn ghost small" id="fix-skip">Не включать в каталог</button>
        ${current.length ? `<button class="btn ghost small" id="fix-reset">Убрать ручное исправление</button>` : ""}
      </div>
      <div id="fix-msg"></div>
    </div>`;
  const msg = (html) => ($("#fix-msg").innerHTML = html);
  const save = async (value, label) => {
    try {
      const res = await api("/api/override", { keys, value });
      Object.entries(res).forEach(([k, v]) => (v === null ? delete state.overrides[k] : (state.overrides[k] = v)));
      msg(`<p class="note">${esc(label)} Изменение появится после обновления каталога.</p>
        <div class="row"><button class="btn small" id="fix-scan">${ICON.refresh}<span>Обновить каталог сейчас</span></button></div>`);
      $("#fix-scan").addEventListener("click", () => startScan());
    } catch (err) {
      msg(`<p class="err">${esc(err.message)}</p>`);
    }
  };
  $("#fix-check").addEventListener("click", async () => {
    const v = $("#fix-in").value.trim();
    const id = +(/\/(?:film|series)\/(\d+)/.exec(v)?.[1] || (/^\d+$/.test(v) ? v : 0));
    if (!id) return msg('<p class="err">Нужна ссылка вида kinopoisk.ru/film/301/ или число</p>');
    msg('<div class="loading-line">Ищу на Кинопоиске…</div>');
    try {
      const f = await api(`/api/kpfilm/${id}`);
      msg("");
      $("#fix-found").innerHTML = `<div class="found">
        ${f.poster ? `<img src="${esc(f.poster)}" alt="">` : ""}
        <div><b>${esc(f.nameRu || f.nameOriginal || f.nameEn)}</b>${f.year ? ` (${f.year})` : ""}
          <div class="note">${esc(f.nameOriginal || f.nameEn || "")}</div></div>
        <span class="spacer" style="flex:1"></span>
        <button class="btn small" id="fix-save">Это он — сохранить</button></div>`;
      $("#fix-save").addEventListener("click", () => save(id, `Сохранено: ${f.nameRu || f.nameOriginal} (id ${id}).`));
      pollStatus();  // проверка могла потратить запрос — обновить остаток лимита
    } catch (err) {
      msg(`<p class="err">${esc(err.message)}</p>`);
    }
  });
  $("#fix-in").addEventListener("keydown", (ev) => ev.key === "Enter" && $("#fix-check").click());
  $("#fix-skip").addEventListener("click", () => save("skip", "Файлы помечены «не включать»."));
  $("#fix-reset")?.addEventListener("click", () => save(null, "Ручное исправление убрано."));
  $("#fix-in").focus();
}

// -- встроенный плеер
// Поток — /transcode у сервера: видео как есть, выбранная звуковая дорожка — в AAC (браузер не умеет AC3/DTS
// и не даёт выбрать дорожку в MKV). Перемотка — новый поток с нужной секунды, поэтому шкала и время — свои.

const LANGS = {
  rus: "Русский", eng: "English", ukr: "Українська", fre: "Français", fra: "Français", ger: "Deutsch", deu: "Deutsch",
  spa: "Español", ita: "Italiano", jpn: "日本語", chi: "中文", zho: "中文", kor: "한국어", pol: "Polski",
};
const CHANNELS = { 1: "1.0", 2: "2.0", 6: "5.1", 7: "6.1", 8: "7.1" };
const SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];  // как на YouTube
const ZOOM_STEP = 0.0025;  // плеер, + / −: 0,25 % — около 2 точек с каждой стороны по высоте экрана 1440
const PL = {
  play: '<svg viewBox="0 0 24 24"><path d="M8 5.5v13l10-6.5z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M8 5v14M16 5v14"/></svg>',
  back10: '<svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 1 0 2.34-5.66"/><path d="M4 4v4.5h4.5"/><text x="12" y="15.5" text-anchor="middle" font-size="7.5" font-weight="700" fill="currentColor" stroke="none">10</text></svg>',
  prev: '<svg viewBox="0 0 24 24"><path d="M7 5v14"/><path d="M18 6v12l-8.5-6z"/></svg>',
  next: '<svg viewBox="0 0 24 24"><path d="M17 5v14"/><path d="M6 6v12l8.5-6z"/></svg>',
  fwd10: '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v4.5h-4.5"/><text x="12" y="15.5" text-anchor="middle" font-size="7.5" font-weight="700" fill="currentColor" stroke="none">10</text></svg>',
  vol: '<svg viewBox="0 0 24 24"><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/></svg>',
  mute: '<svg viewBox="0 0 24 24"><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/></svg>',
  audio: '<svg viewBox="0 0 24 24"><path d="M9 17V6l10-2v11"/><circle cx="6.5" cy="17" r="2.5"/><circle cx="16.5" cy="15" r="2.5"/></svg>',
  full: '<svg viewBox="0 0 24 24"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>',
  wide: '<svg viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 12h10M9.5 9.5 7 12l2.5 2.5M14.5 9.5 17 12l-2.5 2.5"/></svg>',
  zin: '<svg viewBox="0 0 24 24"><path d="M7 12h10M12 7v10"/></svg>',
  zout: '<svg viewBox="0 0 24 24"><path d="M7 12h10"/></svg>',
  more: '<svg viewBox="0 0 24 24"><circle cx="12" cy="5.5" r="1.7" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.7" fill="currentColor" stroke="none"/><circle cx="12" cy="18.5" r="1.7" fill="currentColor" stroke="none"/></svg>',
  cc: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2.5"/><text x="12" y="15.2" text-anchor="middle" font-size="7.5" font-weight="700" fill="currentColor" stroke="none">CC</text></svg>',
  back: '<svg viewBox="0 0 24 24"><path d="m14.5 6-6 6 6 6"/></svg>',
  subs: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 11h4M13 11h4M7 15h7M16 15h1"/></svg>',
  speed: '<svg viewBox="0 0 24 24"><path d="M4.5 16.5a8 8 0 1 1 15 0"/><path d="m12 13 4-5"/><circle cx="12" cy="13.2" r="1.2" fill="currentColor"/></svg>',
};
const clock = (s) => {
  s = Math.max(0, Math.floor(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
};
const CODECS = { truehd: "TrueHD", pcm_bluray: "LPCM", pcm_s16le: "PCM", pcm_s24le: "PCM", eac3: "E-AC3", mp2: "MP2", mp3: "MP3", opus: "Opus", vorbis: "Vorbis", flac: "FLAC" };
const codecLabel = (a) => {
  const p = a.profile || "";
  if (p.includes("Atmos")) return a.codec === "truehd" ? "TrueHD Atmos" : "E-AC3 Atmos";
  if (a.codec === "dts") return p.includes("MA") ? "DTS-HD MA" : p.includes("HRA") || p.includes("HD") ? "DTS-HD" : p.includes("X") ? "DTS:X" : "DTS";
  return CODECS[a.codec] || (a.codec || "").toUpperCase();
};
const audioLabel = (a) => [
  LANGS[a.lang] || (a.lang && a.lang !== "und" ? a.lang.toUpperCase() : ""),
  `${codecLabel(a)} ${CHANNELS[a.channels] || ""}`.trim(),
  a.title,
].filter(Boolean).join(" · ") || `Дорожка ${a.i + 1}`;
// Русская по умолчанию → любая русская → помеченная «по умолчанию» → первая.
const pickAudio = (list) => (list.find((a) => a.lang === "rus" && a.default) || list.find((a) => a.lang === "rus")
  || list.find((a) => a.default) || list[0])?.i ?? 0;
const subsLabel = (s) => [
  LANGS[s.lang] || (s.lang && s.lang !== "und" ? s.lang.toUpperCase() : ""), s.title, s.forced ? "форсированные" : "",
].filter(Boolean).join(" · ") || `Субтитры ${s.i + 1}`;
// Форсированные (только надписи) и для слабослышащих: флаг forced у дорожек ставят редко — смотрим и название
// («Forced», «Forc», «Rus (Forced)», «русские, форсированные», «Надписи»; «SDH», «для слабослышащих»).
const subsKind = (s) => ({
  lang: s.lang || "und", forced: !!s.forced || /forc|форс|надпис/i.test(s.title || ""),
  sdh: /sdh|слабослыш/i.test(s.title || ""), title: s.title || "",
});
// Дорожка, похожая на выбранную раньше (want — subsKind или только {lang}): тот же язык, дальше — те же форсированные
// или полные, SDH или нет, то же название. Номера и названия дорожек у сезонов разные. Такого языка нет — null.
function matchSubs(list, want) {
  let best = null, top = -1;
  for (const s of list) {
    const k = subsKind(s);
    if (k.lang !== want.lang) continue;
    const score = (k.forced === !!want.forced) * 4 + (k.sdh === !!want.sdh) * 2 + (k.title === want.title);
    if (score > top) [best, top] = [s, score];
  }
  return best;
}

/** Реплики WebVTT: [{start, end, html}]; в тексте оставляем только <i>, <b>, <u>. */
function parseCues(text) {
  const t = (s) => { const p = s.split(":").map(Number); return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p[0] * 60 + p[1]; };
  const cues = [];
  for (const block of text.split(/\r?\n\r?\n/)) {
    const lines = block.split(/\r?\n/);
    const i = lines.findIndex((l) => l.includes("-->"));
    if (i < 0) continue;
    const [a, b] = lines[i].split("-->").map((x) => x.trim().split(/\s/)[0]);
    const raw = lines.slice(i + 1).join("\n").replace(/\{\\[^}]*\}/g, "").replace(/<(?!\/?[ibu]>)[^>]*>/g, "");
    if (raw.trim()) cues.push({ start: t(a), end: t(b), html: esc(raw).replace(/&lt;(\/?[ibu])&gt;/g, "<$1>").replace(/\n/g, "<br>") });
  }
  return cues;
}

// -- где остановился просмотр (data/positions.json на сервере — продолжить можно с любого устройства)

const RESUME_MIN = 30;  // секунд: остановился раньше — не запоминаем
const fileKey = (f) => `${f.src}/${f.rel}`;
// Последние 10 % — титры: просмотрено, но позиция остаётся (по решению пользователя). По главам коллекции (21.10)
// титры — медиана 6,8 % фильма, у 90 % фильмов ≤ 10,8 %; у серий Amazon / Netflix 8–10 %, у HBO и ситкомов 2–3 %.
const nearEnd = (pos, dur) => dur > 0 && dur - pos <= dur * 0.1;
const atEnd = (pos, dur) => dur > 0 && dur - pos < 30;  // досмотрено до конца — позицию забыть
/** Фильм остановлен на титрах последней части — в «Начатых» его нет. */
function filmDone(e) {
  const r = state.positions[e.key], v = r && versionsOf(e).find((x) => x.files.some((f) => fileKey(f) === r.file));
  return !!v && fileKey(v.files[v.files.length - 1]) === r.file && nearEnd(r.pos, r.dur);
}

/** С какой серии «Смотреть» у сериала (решение пользователя 22.10): первая непросмотренная, начиная с той, на которой
 *  остановились (нигде — с начала); дальше все просмотрены — первая непросмотренная с начала; просмотрены все —
 *  первая серия сначала. Отметил серии или сезон вручную — кнопка сразу предлагает следующую непросмотренную.
 *  У цикла без номеров серий — где остановились. → {f, resume} (resume — позиция в этой серии или null). */
function seriesStart(e) {
  const { play } = seriesModel(e), r = state.positions[e.key], seen = seenEps(e);
  const cur = r && e.files.find((x) => fileKey(x) === r.file);
  if (!play.some((f) => f.e?.length)) {
    const f = cur || play[0];
    return { f, resume: f ? epPos(e, f) : null };
  }
  const same = (a, b) => !!b && (a === b || (a.s === b.s && a.e.some((n) => b.e?.includes(n))));
  const unseen = (f) => fileEps(f).some((c) => !seen.has(c));
  const from = Math.max(0, play.findIndex((f) => same(f, cur)));
  const next = [...play.slice(from), ...play.slice(0, from)].find(unseen);
  if (!next) return { f: play[0], resume: null };
  const f = same(next, cur) ? cur : next;  // та же серия — тем файлом (качеством), который смотрели
  return { f, resume: epPos(e, f) };
}

function playLabel(e) {
  if (isSeries(e)) {
    const { f, resume } = seriesStart(e);
    if (!f) return "Смотреть";
    return resume ? `Продолжить · ${fileCode(f)} · ${clock(resume.pos)}` : `Смотреть · ${fileCode(f)}`;
  }
  const vs = versionsOf(e), v = defaultVersion(e, vs);
  if (!v) return "Смотреть";
  const which = vs.length > 1 ? ` · ${v.label}` : "";
  const r = state.positions[e.key], n = r ? v.files.findIndex((f) => fileKey(f) === r.file) : -1;
  if (n < 0) return `Смотреть${which}`;
  return `Продолжить${which} · ${v.files.length > 1 ? `часть ${n + 1} · ` : ""}${clock(r.pos)}`;
}

function progressBar(e) {
  if (isSeries(e)) {  // у сериала — сколько серий просмотрено
    const eps = seriesModel(e).seasons.flatMap((x) => x.eps.filter((y) => y.files.length)), seen = seenEps(e);
    const n = eps.filter((x) => seen.has(epKey(x.s, x.n))).length;
    return n ? `<div class="progress" title="Просмотрено серий: ${n} из ${eps.length}"><i style="width:${((n / eps.length) * 100).toFixed(1)}%"></i></div>` : "";
  }
  const r = state.positions[e.key];
  return r?.dur ? `<div class="progress" title="Остановились на ${clock(r.pos)}"><i style="width:${Math.min(100, (r.pos / r.dur) * 100).toFixed(1)}%"></i></div>` : "";
}

/** Позиция в серии f (у сериала у каждой серии своя): {pos, dur, pl} или null — досмотрена / не начата. */
function epPos(e, f) {
  const r = state.positions[e.key];
  const x = r?.eps ? r.eps[fileKey(f)] : r?.file === fileKey(f) ? r : null;  // r без eps — запись до позиций по сериям
  return x && x.pos > 1 && !atEnd(x.pos, x.dur) ? x : null;
}

function savePosition(e, body, beacon = false) {
  if (isSeries(e)) {  // как series_position в server.py: позиция серии + на какой серии остановились (cur)
    const eps = { ...(state.positions[e.key]?.eps || {}) };
    if (body.pos) eps[body.file] = { pos: body.pos, dur: body.dur, pl: body.pl };
    else delete eps[body.file];
    const p = body.cur && eps[body.cur];
    if (!body.cur && !Object.keys(eps).length) delete state.positions[e.key];
    else state.positions[e.key] = { eps, ...(body.cur ? { file: body.cur, pl: p?.pl ?? null, pos: p?.pos || 1, dur: p?.dur ?? null } : {}) };
  } else if (body.pos === null) delete state.positions[e.key];
  else state.positions[e.key] = { file: body.file, pl: body.pl, pos: body.pos, dur: body.dur };
  cards.delete(e.key);
  if (beacon) return navigator.sendBeacon?.("/api/position", new Blob([JSON.stringify(body)], { type: "application/json" }));
  api("/api/position", body).catch(() => {});
}

// -- умеет ли браузер видео как есть. Нет — сервер даёт совместимое (H.264 1080p, SDR): иначе звук есть,
// а вместо картинки чёрный экран (HEVC в браузере — только с аппаратным декодером, и не везде).
const CODEC_TYPES = {
  hevc: ['video/mp4; codecs="hvc1.1.6.L153.B0"', 'video/mp4; codecs="hvc1.2.4.L153.B0"'],
  av1: ['video/mp4; codecs="av01.0.08M.08"', 'video/mp4; codecs="av01.0.08M.10"'],
  vp9: ['video/mp4; codecs="vp09.00.40.08"', 'video/mp4; codecs="vp09.02.40.10"'],
  h264: ['video/mp4; codecs="avc1.640028"', 'video/mp4; codecs="avc1.6E0028"'],
};
const videoKind = (v) => `${v.codec}${v.bits > 8 ? v.bits : ""}${v.hdr ? "hdr" : ""}`;
const plainVideo = (v) => !v || (v.codec === "h264" && (v.bits || 8) === 8 && !v.hdr);
function canDecode(v) {
  const types = CODEC_TYPES[v.codec];
  if (!types) return true;  // MPEG-2, VC-1… — сервер и так перекодирует
  try { return !!document.createElement("video").canPlayType(types[(v.bits || 8) > 8 ? 1 : 0]); } catch { return true; }
}
/** Совместимое видео: выбрано вручную для такого видео, или браузер его не умеет, или уже показал чёрный экран.
 *  HDR при запущенном прокси ПК (pc) — всегда совместимое: прокси переводит его в SDR без потери 4K (решение
 *  пользователя 26.10; ручной выбор тогда — только на этот просмотр, см. vsel). */
function wantCompat(v, pc = false) {
  if (plainVideo(v)) return false;
  if (pc && v.hdr) return true;
  const choice = store(`vmode:${videoKind(v)}`);
  return choice ? choice === "compat" : !canDecode(v);
}

// -- Прокси ПК (web/kinoteka-proxy.py; в админке у компьютера — «Новый + прокси ПК»): совместимое видео делает
// видеокарта этого компьютера — в исходном размере (4K). Адрес — компьютера в сети, каким его видит сервер, а не
// 127.0.0.1: к нему Chrome страницы http:// с адресов сети не пускает (Local Network Access), между адресами сети — пускает.
// Со страницы по https http:// к адресу сети — смешанное содержимое, но Chrome 142+ пускает к IP из частных сетей (в
// консоли — предупреждение Mixed Content; проверено 31.10 в Chrome 156). Firefox такое блокирует.
const PC_ENC = { h264_nvenc: "NVENC", h264_qsv: "Quick Sync", h264_amf: "AMF", libx264: "процессор" };
const PC_PIPE = { opencl: "OpenCL", placebo: "libplacebo", cpu: "процессор" };
/** Прокси ПК по адресу компьютера: {base, enc, pipe} или {err} — почему нет (в плеере под названием). */
async function findPc({ ip, port, tok }) {
  if (!ip || !port) return { err: "прокси ПК: сервер не сообщил адрес компьютера" };
  const base = `http://${ip.includes(":") ? `[${ip}]` : ip}:${port}`;
  let r;
  try {
    r = await fetch(`${base}/hello`, { cache: "no-store", signal: AbortSignal.timeout(1500) });
  } catch (err) {  // не запущен, брандмауэр, браузер не пустил (тогда причина — в консоли)
    return { err: `прокси ПК не отвечает на ${ip}:${port}${err.name === "TimeoutError" ? " (нет ответа за 1,5 с)" : ""}`, missing: true };
  }
  const h = await r.json().catch(() => ({}));
  // tok — вне домашней сети (/api/player отдаёт тогда 127.0.0.1 и токен): прокси передаёт параметры запроса серверу как
  // есть, сервер кладёт токен в ссылки на файлы для его ffmpeg (https; cookie у ffmpeg нет)
  if (h.enc && h.pipe) return { base, enc: h.enc, pipe: h.pipe, tok };
  return { err: `прокси ПК: ${r.status === 403 ? "отказ — не этот компьютер" : h.error || `ответ ${r.status}`}` };
}
/** Размер совместимого видео: прокси с видеокартой — исходный, процессор (сервер, кодер или перевод HDR прокси) — до 1080p. */
const compatSize = (v, pc) => (pc && pc.enc !== "libx264" && !(v.hdr && pc.pipe === "cpu") && v.width > 1920 ? "4K" : "1080p");

// -- Новый плеер (MSE; какой плеер у компьютера — в админке, пока по умолчанию текущий). Поток /transcode читает сам
// сайт (fetch) и кладёт в SourceBuffer: запас впереди и просмотренное держит браузер, перемотка внутри скачанного —
// без нового потока, как на YouTube. Системному загрузчику видео размер файла не нужен — поэтому и iPhone: там
// ManagedMediaSource (iOS 17.1+; обычного MediaSource нет), а бесконечный поток в <video src> iPhone не играет.
const MSE = window.ManagedMediaSource || window.MediaSource;
const MSE_KIND = window.ManagedMediaSource ? "MMS" : window.MediaSource ? "MSE" : "";
// Запас впереди — побольше (перематывают чаще вперёд, на 10–20 с; решение пользователя 26.10): до 2 минут и ~110 МБ,
// но не меньше 20 с; позади — 20 с, старше — выбрасываем сами: место в буфере (у Chrome ~150 МБ на SourceBuffer,
// сверх — сам выбрасывает самое старое) нужнее впереди. Запас набран — поток не читаем (ffmpeg ждёт на записи);
// буфер полон раньше — тоже ждём. На iPhone (MMS) места меньше: начинаем с 60 МБ и 10 с; браузер всё равно выбросил
// скачанное впереди — запас уменьшается (mseSource, evicted).
const MSE_AHEAD = 120, MSE_BACK = 20;
const MSE_AHEAD_MIN = MSE_KIND === "MMS" ? 10 : 20, MSE_AHEAD_MB = MSE_KIND === "MMS" ? 60 : 110;
// Скачанное, но ещё не отданное браузеру (копится, пока он разбирает предыдущее): на iPhone меньше — иначе поток
// перескакивает потолок запаса на несколько секунд, а места у браузера мало
const MSE_QUEUE = (MSE_KIND === "MMS" ? 2 : 8) << 20;
const IS_IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

const u8cat = (list) => {
  const out = new Uint8Array(list.reduce((n, x) => n + x.byteLength, 0));
  list.reduce((o, x) => (out.set(x, o), o + x.byteLength), 0);
  return out;
};
/** Боксы MP4 в b с s до e: [тип, начало содержимого, конец]. */
function* mp4Boxes(b, s, e) {
  for (let o = s; o + 8 <= e;) {
    const n = ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
    if (n < 8) return;
    yield [String.fromCharCode(...b.subarray(o + 4, o + 8)), o + 8, o + n];
    o += n;
  }
}
const mp4Box = (b, box, type) => { for (const x of mp4Boxes(b, box[1], Math.min(box[2], b.length))) if (x[0] === type) return x; return null; };
/** Начало потока целиком содержит заголовок (moov)? */
const mp4HeadDone = (b) => [...mp4Boxes(b, 0, b.length)].some(([t, , e]) => t === "moov" && e <= b.length);
/** Тип для addSourceBuffer из заголовка fMP4 — 'video/mp4; codecs="avc1.640028,mp4a.40.2"' (строки — ISO 14496-15, AV1, VP9). */
function mp4Mime(b) {
  const hex = (x) => x.toString(16).padStart(2, "0"), dd = (x) => String(x).padStart(2, "0");
  const codecs = [], moov = [...mp4Boxes(b, 0, b.length)].find(([t]) => t === "moov");
  for (const trak of mp4Boxes(b, moov[1], moov[2])) {
    const stsd = trak[0] === "trak" && ["mdia", "minf", "stbl", "stsd"].reduce((box, t) => box && mp4Box(b, box, t), trak);
    const entry = stsd && mp4Boxes(b, stsd[1] + 8, stsd[2]).next().value;  // первое описание сэмплов
    if (!entry) continue;
    const [fmt, s, e] = entry;
    if (fmt === "mp4a") { codecs.push("mp4a.40.2"); continue; }  // звук ffmpeg всегда делает AAC LC
    const c = (t) => mp4Box(b, [fmt, s + 78, e], t);  // у видео до вложенных боксов 78 байт полей
    let x;
    if ((x = c("avcC"))) codecs.push(`${fmt}.${hex(b[x[1] + 1])}${hex(b[x[1] + 2])}${hex(b[x[1] + 3])}`);
    else if ((x = c("hvcC"))) {
      const o = x[1], p = b[o + 1];
      let f = ((b[o + 2] << 24) | (b[o + 3] << 16) | (b[o + 4] << 8) | b[o + 5]) >>> 0, rev = 0;
      for (let i = 0; i < 32; i++, f >>>= 1) rev = ((rev << 1) | (f & 1)) >>> 0;  // флаги совместимости — задом наперёд
      const cons = [...b.subarray(o + 6, o + 12)];
      while (cons.length && !cons.at(-1)) cons.pop();
      codecs.push([`${fmt}.${["", "A", "B", "C"][p >> 6]}${p & 31}`, rev.toString(16), `${p & 32 ? "H" : "L"}${b[o + 12]}`,
        ...cons.map((v) => v.toString(16).toUpperCase())].join("."));
    } else if ((x = c("av1C"))) {
      const p = b[x[1] + 1], q = b[x[1] + 2];
      codecs.push(`av01.${p >> 5}.${dd(p & 31)}${q & 128 ? "H" : "M"}.${q & 64 ? (q & 32 ? "12" : "10") : "08"}`);
    } else if ((x = c("vpcC"))) {
      const o = x[1] + 4;
      codecs.push(`vp09.${dd(b[o])}.${dd(b[o + 1])}.${dd(b[o + 2] >> 4)}`);
    } else codecs.push(fmt);
  }
  return `video/mp4; codecs="${codecs.join(",")}"`;
}

/** Источник MSE одного файла: MediaSource + SourceBuffer. Потоки /transcode — по одному: stream(src, k) — поток с
 *  секунды k (время внутри потока — от нуля, timestampOffset = k); from — конец куска, который он продолжает.
 *  hooks: duration, change() — кусок принят или поток кончился, unsupported(mime), error(текст). */
function mseSource(video, hooks) {
  const ms = new MSE(), url = URL.createObjectURL(ms);
  let sb = null, cur = null, dead = false;
  let quotaAt = -Infinity, quotaN = 0;  // журнал «quota»: когда последняя запись, сколько случаев с неё
  if (MSE_KIND === "MMS") video.disableRemotePlayback = true;  // иначе iPhone MediaSource не открывает (нужен AirPlay)
  const opened = new Promise((ok) => ms.addEventListener("sourceopen", ok, { once: true }));
  video.src = url;
  // Ждущие потоки просыпаются, когда что-то сдвинулось: позиция, перемотка, iPhone разрешил качать
  const waiters = [];
  const kick = () => waiters.splice(0).forEach((f) => f());
  const nap = (t) => new Promise((ok) => { waiters.push(ok); setTimeout(ok, t); });
  const subs = [[video, "timeupdate"], [video, "seeking"], [ms, "startstreaming"]];
  subs.forEach(([o, t]) => o.addEventListener(t, kick));
  const settle = () => new Promise((ok) => (sb?.updating ? sb.addEventListener("updateend", ok, { once: true }) : ok()));
  const ranges = () => {
    const b = video.buffered, out = [];
    for (let i = 0; i < b.length; i++) out.push([b.start(i), b.end(i)]);
    return out;
  };
  const rangeAt = (t) => ranges().find(([s, e]) => s - 0.3 <= t && t < e) || null;
  // Впереди достаточно (по секундам и байтам — bps, байт на секунду фильма по последнему потоку), а iPhone ещё и сам
  // говорит, когда качать (streaming — экономия батареи)
  let bps = 0, cap = MSE_AHEAD;  // cap — потолок запаса впереди, с: меньше, если браузер сам выбрасывал скачанное
  const limit = () => Math.min(cap, bps ? Math.max(MSE_AHEAD_MIN, (MSE_AHEAD_MB << 20) / bps) : MSE_AHEAD);
  const full = (s) => {
    const ahead = (s.front ?? s.k) - video.currentTime;
    return ahead > limit() || (ms.streaming === false && ahead > 5);
  };
  // Браузер сам выбросил скачанное впереди (места в буфере меньше, чем запас: iPhone 26.10 — «1+1», BDRemux ~4 МБ/с):
  // запас — 80 % того, что браузер оставил впереди. Иначе поток за потоком: плеер докачивает выброшенное, буфер
  // переполняется, браузер выбрасывает снова — новый поток каждые ~2 с, а при перемотке — зависание (имитация в Chrome:
  // выброс дальше 12 с — 28 потоков за 45 с; так — 3–4 в начале, дальше один). Секундами, а не байтами: скорость потока
  // (bps) у коротких потоков не успевает посчитаться.
  const evicted = (s) => {
    if (s?.front == null || s.evicted || s.front - video.currentTime < 1 || rangeAt(s.front - 0.05)) return;
    s.evicted = true;  // один раз на поток: до продолжения (keepFeeding) он ещё допишет кусок
    const kept = (rangeAt(video.currentTime)?.[1] ?? video.currentTime) - video.currentTime;
    cap = Math.max(4, Math.min(cap, kept) * 0.8);
    hooks.log?.("evict", { front: +(s.front - video.currentTime).toFixed(1), kept: +kept.toFixed(1), cap: +cap.toFixed(1),
      ranges: ranges().map(([a, b]) => [+a.toFixed(1), +b.toFixed(1)]) });
  };
  // Конец непрерывного куска, который дописывает поток s
  const advance = (s) => {
    evicted(s);
    const r = s.front == null ? ranges().find(([a, b]) => a <= s.k + 1 && s.k - 0.3 < b) : rangeAt(s.front - 0.05);
    if (r) s.front = Math.max(s.front ?? 0, r[1]);
  };
  async function put(s, buf) {  // false — поток уже не нужен
    for (;;) {
      await settle();
      if (s !== cur || dead) return false;
      const old = video.currentTime - MSE_BACK, first = ranges()[0];
      if (first && old - first[0] > 10) {  // просмотренное старше MSE_BACK — долой (кусками, не на каждом добавлении)
        sb.remove(0, old);
        await settle();
        if (s !== cur || dead) return false;
      }
      try {
        sb.appendBuffer(buf);
        await settle();
        return s === cur && !dead;
      } catch (err) {
        if (err.name !== "QuotaExceededError") throw err;
        // Буфер полон бывает подолгу (4K — 20–30 с впереди), а nap просыпается на каждом timeupdate (~4 раза в секунду):
        // в журнал — не чаще раза в 30 с, n — сколько раз с прошлой записи (03.11, «Гладиатор II»: 470 записей за вечер)
        quotaN++;
        if (performance.now() - quotaAt > 30000) {
          hooks.log?.("quota", { n: quotaN, ranges: ranges().map(([a, b]) => [+a.toFixed(1), +b.toFixed(1)]) });
          quotaAt = performance.now();
          quotaN = 0;
        }
        await nap(1000);  // места нет, просмотренное браузер уже выбросил сам — ждём, пока позиция уйдёт вперёд
      }
    }
  }
  async function stream(src, k, from = null) {
    cur?.ctrl.abort();
    const s = (cur = { k, from, src, ctrl: new AbortController(), front: null, bytes: 0, done: false });
    kick();
    try {
      await opened;
      if (s !== cur || dead) return;
      if (hooks.duration && Number.isNaN(ms.duration)) ms.duration = hooks.duration;
      if (sb) {
        await settle();
        if (s !== cur || dead) return;
        if (ms.readyState === "open") sb.abort();  // прежний поток мог оборваться посреди фрагмента
        // Поток с места перемотки: скачанное впереди него выбросить — иначе, догнав его, поток переписывал бы кадры
        // внахлёст (и под текущей позицией); позади — остаётся для перемотки назад
        if (from == null && ranges().some(([, e]) => e > k) && k < ms.duration) {
          sb.remove(k, ms.duration);
          await settle();
          if (s !== cur || dead) return;
        }
        sb.timestampOffset = k;
      }
      const res = await fetch(src, { signal: s.ctrl.signal, cache: "no-store" });
      if (!res.ok) {
        throw Object.assign(new Error((await res.json().catch(() => null))?.error || `Ошибка сервера ${res.status}`), { http: true });
      }
      const rd = res.body.getReader();
      let head = sb ? null : new Uint8Array(0), queue = [], queued = 0, chain = Promise.resolve(true);
      // Куски, пришедшие, пока браузер разбирает предыдущий, уходят одним appendBuffer
      const flush = () => (chain = chain.then(async (ok) => {
        if (!ok || !queue.length) return ok;
        const buf = u8cat(queue.splice(0));
        queued = 0;
        if (!(await put(s, buf))) return false;
        s.bytes += buf.byteLength;
        advance(s);
        if (s.front - s.k > 10) bps = s.bytes / (s.front - s.k);
        hooks.change();
        return true;
      }));
      for (;;) {
        while (full(s) || queued > MSE_QUEUE) {
          await nap(1000);
          if (s !== cur || dead) return rd.cancel().catch(() => {});
        }
        const { done, value } = await rd.read();
        if (s !== cur || dead) return rd.cancel().catch(() => {});
        if (done) break;
        let chunk = value;
        if (head) {  // первый поток: SourceBuffer — по кодекам из заголовка
          head = u8cat([head, value]);
          if (!mp4HeadDone(head)) continue;
          [chunk, head] = [head, null];
          const mime = mp4Mime(chunk);
          if (!MSE.isTypeSupported(mime)) {
            rd.cancel().catch(() => {});
            return hooks.unsupported(mime);
          }
          sb = ms.addSourceBuffer(mime);
          sb.timestampOffset = k;
          sb.addEventListener("bufferedchange", () => { evicted(cur); kick(); hooks.change(); });  // iPhone выбросил часть буфера
        }
        queue.push(chunk);
        queued += chunk.byteLength;
        flush();
      }
      await flush();
    } catch (err) {
      if (s !== cur || dead) return;
      // Ответ сервера с ошибкой — показать; обрыв сети — поток продолжит плеер; ошибка разбора видео — её покажет
      // событие error у <video> (MediaSource тогда закрыт)
      if (err.http || (err.name !== "TypeError" && err.name !== "AbortError" && ms.readyState !== "closed")) return hooks.error(err.message);
    }
    if (s !== cur || dead) return;
    s.done = true;
    hooks.change();
  }
  return {
    stream, rangeAt, ranges,
    /** Есть место для продолжения с end: запас впереди меньше потолка. */
    room: (end) => end - video.currentTime < limit(),
    get cur() { return cur; },
    alive: () => !dead && ms.readyState !== "closed",
    stop() { cur?.ctrl.abort(); cur = null; },
    /** Скачано до конца файла: браузер доиграет и выдаст ended. */
    finish() {
      if (!dead && sb && !sb.updating && ms.readyState === "open" && (!cur || cur.done)) try { ms.endOfStream(); } catch { /* уже нельзя */ }
    },
    destroy() {
      dead = true;
      cur?.ctrl.abort();
      cur = null;
      kick();
      subs.forEach(([o, t]) => o.removeEventListener(t, kick));
      URL.revokeObjectURL(url);
    },
  };
}

/** f — какой файл (часть) смотреть, version — какую версию; без них — версия по умолчанию с места, где остановились. */
/** Файл кнопки «Смотреть / Продолжить» сервер готовит заранее, пока смотрят карточку (сведения о дорожках, индекс
 *  ключевых кадров): первый старт фильма — без 0,1–1 с этой подготовки. Ответ не нужен. */
function warmPlay(e) {
  let f;
  if (isSeries(e)) f = seriesStart(e).f;
  else {
    const v = defaultVersion(e, versionsOf(e)), r = state.positions[e.key];
    f = v && (v.files.find((x) => fileKey(x) === r?.file) || v.files[0]);
  }
  if (f) fetch(`/api/warm/${encodePath(fileKey(f))}`).catch(() => {});
}

function openPlayer(e, f = null, version = null) {
  // Сериал: «части» — серии по порядку (⏮ ⏭ — предыдущая / следующая серия), версия одна.
  const series = isSeries(e);
  const startAt = series && !f ? seriesStart(e) : null;
  const vs = series ? [seriesPlaylist(e, f || startAt.f)] : versionsOf(e);
  let ver = version || (f && vs.find((v) => v.files.includes(f))) || (series ? vs[0] : defaultVersion(e, vs));
  let files = ver.files;
  const saved = state.positions[e.key];
  let idx, resume;
  if (series) {  // серия — выбранная (с места в ней, если не досмотрена) или та, что на кнопке «Смотреть» (seriesStart)
    idx = Math.max(0, files.indexOf(f || startAt.f));
    resume = f ? epPos(e, files[idx]) : startAt.resume;
  } else {
    resume = saved && (!f || fileKey(f) === saved.file) && files.some((x) => fileKey(x) === saved.file) ? saved : null;
    idx = resume ? files.findIndex((x) => fileKey(x) === resume.file) : Math.max(0, files.indexOf(f));
  }
  let info = null, audio = 0, offset = 0, dragging = false, hideTimer, seekTimer, pendingSeek = null;
  let title = null;  // Blu-ray: какой плейлист (фильм) диска играть
  // Субтитры идут вместе с потоком: сеанс (sid) — один запуск ffmpeg; его WebVTT-файлы растут по ходу фильма.
  let sid = null, subTrack = null, subBytes = 0, subBuf = "", cues = [], decoder = null, startToken = 0;
  let compat = false, framesChecked = false;  // совместимое видео; проверка «кадры пошли» после старта
  let brokeAt = -1;  // где поток последний раз оборвался посреди просмотра (перезапускали с этого места)
  let switching = false;  // load() / start(): новый поток ещё не назначен — запас старого на полосе не показываем
  let loaded = { sid: null, t: 0 };  // докуда поток сеанса sid уже скачан (с от начала потока) — /api/loaded
  let nextTimer = null;  // сериал: отсчёт до следующей серии
  // Плеер: "classic" — <video src> с потоком (время — offset + currentTime), "mse" — новый (время — currentTime):
  // выбор в админке (/api/player), нет MediaSource в браузере — classic. Узнаётся при первом старте.
  // "pc" в админке — новый плеер с прокси ПК: ищется сразу, вместе с плеером (pc — найденный, null — нет или отказал).
  const playerReq = api("/api/player").catch(() => ({ engine: "classic" }));
  // Прокси ставится только на Windows (настройка — PowerShell): на телефонах, Mac и Linux его не ищем — иначе вне
  // домашней сети Chrome спрашивает разрешение на доступ к устройствам (17.11, телефон пользователя), а дома — лишняя
  // попытка соединения при каждом старте. Плеер там — новый, как без прокси.
  const pcReq = playerReq.then((r) => (r.engine === "pc" && MSE && IS_WIN ? findPc(r) : null));
  let engine = null, engineNote = "", pc = null, wantPc = false, pcNote = "", pcMissing = false;
  let subHost = "";  // откуда субтитры текущего сеанса: сервер ("") или прокси ПК
  // Журнал нового плеера на сервере (/api/plog → журнал movie-db): старты и продолжения потоков, выброс буфера браузером,
  // концы потоков, подвисания — чтобы по жалобе (iPhone 26.10: «при перемотке завис») было видно, что происходило
  const rng = () => (feed ? feed.ranges().map(([a, b]) => [+a.toFixed(1), +b.toFixed(1)]) : []);
  // keepalive — только когда вкладка уходит (закрытие): у Chrome на такие запросы общий лимит ~64 КБ в полёте, сверх —
  // «Failed to fetch» (замер 04.11: ~720 записей подряд). 03.11 на pc-living записи перестали доходить совсем после шквала
  // «quota» («Гладиатор II»), хотя позиция (обычный fetch) сохранялась. Не дошедшие — числом (lost) в следующей записи.
  let plogLost = 0;
  function plog(ev, data = {}) {
    if (engine !== "mse") return;
    const lost = plogLost;
    plogLost = 0;
    fetch("/api/plog", {
      method: "POST", headers: { "Content-Type": "application/json" }, keepalive: document.visibilityState === "hidden",
      body: JSON.stringify({ ev, view: viewId, kind: MSE_KIND, t: +video.currentTime.toFixed(1), ...data, ...(lost ? { lost } : {}) }),
    }).then((r) => { if (!r.ok) plogLost += 1 + lost; }, () => { plogLost += 1 + lost; });
  }
  let feed = null;  // mse: источник текущего файла (mseSource)
  let target = null;  // mse: куда перематываем, пока ищется ключевой кадр, — для шкалы
  let startK = 0;  // mse: откуда начат последний поток start() (не продолжение) — сколько он уже играет
  let subBase = 0;  // mse: с какой секунды фильма поток сеанса субтитров (их время — от начала потока)
  let feedFails = 0, eofAt = null, contReq = null;  // mse: продолжения без данных подряд; где кончился файл; продолжение в пути
  const cueKeys = new Set();  // mse: реплики уже есть (потоки внахлёст дают их дважды)
  const marked = new Set();  // сериал: серии (номера в files), уже отмеченные просмотренными в этом сеансе
  let filmMarked = false;  // фильм: уже отмечен просмотренным в этом сеансе
  let startNoted = false, openedIdx = -1;  // «просмотр начат» уже отправлен; какой файл записан в «Последний просмотр»
  const viewId = Math.random().toString(36).slice(2, 10);  // сеанс плеера — в журнале просмотров открытие и закрытие вместе
  // «Последний просмотр» — сейчас (у сериала — текущая серия): при открытии плеера, смене серии и при закрытии;
  // ev — событие для журнала просмотров (open / close), при закрытии — ещё и где остановились
  const noteLast = (ev, beacon = false) => noteMark(e, {
    opened: series ? fileEps(files[idx])[0] || "" : "",
    view: { ev, sid: viewId, file: fileKey(files[idx]), ...(ev === "close" ? { pos: pos(), dur: dur() || null } : {}) },
  }, beacon);
  const el = document.createElement("div");
  el.className = "player";
  el.innerHTML = `
    <video playsinline preload="auto"></video>
    <div class="pl-cue" aria-live="off"></div>
    <div class="pl-osd" aria-live="polite"></div>
    <div class="pl-spin" hidden></div>
    <div class="pl-msg" hidden></div>
    <div class="pl-top">
      <div class="pl-title"><b>${esc(e._title)}<span class="pl-ep"></span></b><span class="pl-sub"></span></div>
      <button class="pl-btn" data-a="close" title="Закрыть (Esc)">${ICON.x}</button>
    </div>
    <div class="pl-bottom">
      <div class="pl-seek"><input type="range" min="0" max="1" step="1" value="0" aria-label="Позиция"><output></output></div>
      <div class="pl-row">
        <button class="pl-btn big" data-a="toggle" title="Пауза / воспроизведение (пробел)">${PL.pause}</button>
        <button class="pl-btn" data-a="back" title="Назад 10 с (←)">${PL.back10}</button>
        <button class="pl-btn" data-a="fwd" title="Вперёд 10 с (→)">${PL.fwd10}</button>
        <button class="pl-btn pl-part" data-a="prevpart" title="Предыдущая часть (Shift+P)" hidden>${PL.prev}</button>
        <button class="pl-btn pl-part" data-a="nextpart" title="Следующая часть (Shift+N)" hidden>${PL.next}</button>
        <span class="pl-time">0:00 / 0:00</span>
        <span class="pl-gap"></span>
        <div class="pl-opts" hidden>
        <label class="pl-audio pl-version" title="Версия фильма" ${vs.length > 1 ? "" : "hidden"}>${ICON.folder}<select aria-label="Версия">
          ${vs.map((v, i) => `<option value="${i}"${v === ver ? " selected" : ""}>${esc(v.label)} · ${esc(v.info)}</option>`).join("")}</select></label>
        <label class="pl-audio pl-title-sel" title="Что смотреть на диске" hidden>${ICON.folder}<select aria-label="Фильм на диске"></select></label>
        <label class="pl-audio pl-track" title="Звуковая дорожка">${PL.audio}<select aria-label="Звуковая дорожка"></select></label>
        <label class="pl-audio pl-norm" title="Громкость: исходная (как в фильме), нормализованная (громче и ровнее) или погромче (как громкие ролики YouTube)">${PL.vol}<select aria-label="Громкость">
          <option value="0">Исходный</option><option value="1">Нормализованный</option><option value="2">Погромче</option></select></label>
        <label class="pl-audio pl-vmode" title="Видео: как есть или совместимое (если вместо картинки чёрный экран)" hidden>${PL.full}<select aria-label="Видео">
          <option value="orig">Оригинал</option><option value="compat">Совместимое · H.264 1080p</option></select></label>
        <label class="pl-audio pl-subs" title="Субтитры" hidden>${PL.subs}<select aria-label="Субтитры"></select></label>
        <label class="pl-audio pl-speed" title="Скорость (Shift+&gt; / Shift+&lt;)">${PL.speed}<select aria-label="Скорость">
          ${SPEEDS.map((r) => `<option value="${r}"${r === 1 ? " selected" : ""}>${r === 1 ? "Обычная" : `${String(r).replace(".", ",")}×`}</option>`).join("")}</select></label>
        </div>
        <button class="pl-btn" data-a="mute" title="Звук (M)">${PL.vol}</button>
        <input class="pl-vol" type="range" min="0" max="1" step="0.05" aria-label="Громкость">
        <button class="pl-btn pl-cc" data-a="cc" title="Субтитры (C)" aria-haspopup="menu" aria-expanded="false" hidden>${PL.cc}</button>
        <button class="pl-btn" data-a="more" title="Настройки: звуковая дорожка (A), громкость, скорость" aria-haspopup="menu" aria-expanded="false">${PL.more}</button>
        <button class="pl-btn pl-zoom" data-a="zoomout" title="Чуть меньше (−); удерживать — плавно" hidden>${PL.zout}</button>
        <button class="pl-btn pl-zoom" data-a="wide" title="Во всю ширину экрана: полосы сверху и снизу уходят за край (Z)" hidden>${PL.wide}</button>
        <button class="pl-btn pl-zoom" data-a="zoomin" title="Чуть больше (+); удерживать — плавно" hidden>${PL.zin}</button>
        <button class="pl-btn" data-a="full" title="Во весь экран (F)">${PL.full}</button>
      </div>
    </div>
    <div class="pl-menu" role="menu" hidden></div>`;
  const video = $("video", el), seek = $(".pl-seek input", el), tip = $(".pl-seek output", el);
  const sel = $(".pl-track select", el), vol = $(".pl-vol", el);  // у каждого списка свой класс — не по порядку
  const nsel = $(".pl-norm select", el);
  // Громкость: "0" — исходный, "1" — нормализованный (по умолчанию), "2" — погромче; выбор запоминается в браузере
  let norm = ["0", "1", "2"].includes(store("loudnorm")) ? store("loudnorm") : "1";
  nsel.value = norm;
  const tsel = $(".pl-title-sel select", el), ssel = $(".pl-subs select", el), cueBox = $(".pl-cue", el);
  const vsel = $(".pl-vmode select", el), rsel = $(".pl-speed select", el), versel = $(".pl-version select", el);

  // Скорость — как на YouTube. defaultPlaybackRate — чтобы не сбрасывалась при новом потоке (перемотка, дорожка).
  let osdTimer;
  function osd(text) {
    const o = $(".pl-osd", el);
    o.textContent = text;
    o.classList.add("show");
    clearTimeout(osdTimer);
    osdTimer = setTimeout(() => o.classList.remove("show"), 900);
  }
  function setRate(r) {
    video.defaultPlaybackRate = video.playbackRate = r;
    rsel.value = String(r);
    osd(r === 1 ? "Обычная скорость" : `${String(r).replace(".", ",")}×`);
  }
  const stepRate = (dir) => {
    const i = SPEEDS.indexOf(video.playbackRate);
    setRate(SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, (i < 0 ? SPEEDS.indexOf(1) : i) + dir))]);
  };
  // ↑/↓ — громкость ±5 % (как на YouTube) и звук включается (как ползунком), M — без звука; уровень — на секунду
  // по центру кадра. Округление до шага 5 % — иначе копится ошибка (0,1 + 0,2 = 0,30000000000000004).
  const osdVolume = () => osd(video.muted ? "Без звука" : `Громкость ${Math.round(video.volume * 100)} %`);
  function stepVolume(d) {
    video.volume = vol.value = Math.min(1, Math.max(0, Math.round((video.volume + d) * 20) / 20));
    video.muted = false;
    osdVolume();
  }
  const spin = (on) => ($(".pl-spin", el).hidden = !on);
  const msg = (html) => { const m = $(".pl-msg", el); m.hidden = !html; m.innerHTML = html || ""; };
  const pos = () => (engine === "mse" ? target ?? video.currentTime ?? 0 : offset + (video.currentTime || 0));
  const dur = () => info?.duration || 0;
  const played = () => (engine === "mse" ? video.currentTime - startK : video.currentTime);  // с начала текущего потока

  video.volume = +(store("volume") ?? 1);
  video.muted = store("muted") === "1";
  vol.value = video.volume;

  async function pickEngine() {
    const want = (await playerReq).engine;
    if (want !== "mse" && want !== "pc") return "classic";
    wantPc = want === "pc" && IS_WIN;
    const found = await pcReq;
    pc = found?.base ? found : null;
    pcNote = found?.err || "";
    pcMissing = !!found?.missing;  // не поставлен или не запущен — в строке под названием «Как поставить прокси»
    if (MSE) return "mse";
    engineNote = "новый плеер в этом браузере недоступен";
    return "classic";
  }
  const filePath = () => encodePath(`${files[idx].src}/${files[idx].rel}`);
  // Не дольше 4 с (обычно ~0,1): зависший запрос не должен держать старт или продолжение потока.
  // Прокси ПК (tc): перекодирование тоже от ключевого кадра источника — ffmpeg не декодирует впустую весь GOP до t
  const keyframeAt = async (t) => {
    try {
      const req = api(`/api/keyframe/${filePath()}?t=${t.toFixed(3)}${title ? `&pl=${title}` : ""}${compat ? "&v=h264" : ""}`
        + `${compat && pc ? "&tc=1" : ""}`);
      return (await Promise.race([req, new Promise((_, no) => setTimeout(no, 4000))])).t;
    } catch { return t; }  // как есть
  };
  const newSid = () => {
    subHost = compat && pc ? pc.base : "";
    return (sid = Math.random().toString(36).slice(2, 12).padEnd(8, "0"));
  };
  const streamUrl = (k) => `${subHost}/transcode/${filePath()}?a=${audio}&t=${k.toFixed(3)}${title ? `&pl=${title}` : ""}&sid=${sid}`
    + `${compat ? "&v=h264" : ""}${norm !== "0" ? `&norm=${norm}` : ""}${engine === "mse" ? "&mse=1" : ""}`
    + `${subHost && pc?.tok ? `&tok=${encodeURIComponent(pc.tok)}` : ""}`;

  // Старт — ровно с ключевого кадра (его подсказывает сервер): тогда время и субтитры совпадают с картинкой.
  // flush — другой файл, дорожка, громкость, видео: у нового плеера скачанное выбрасывается; перемотка (seekTo) — нет.
  async function start(t, flush = true) {
    cancelNext();
    switching = true;
    const token = ++startToken;
    const want = Math.max(0, Math.min(t, Math.max(0, dur() - 3)));
    msg("");
    spin(true);
    offset = target = want;
    paint();
    if (!engine) {
      engine = await pickEngine();
      describe();
    }
    const k = want > 0 ? await keyframeAt(want) : want;
    if (token !== startToken) return;  // пока ждали — перемотали ещё раз
    offset = k;
    newSid();
    framesChecked = false;
    if (engine === "mse") {
      if (flush || !feed?.alive()) newFeed();
      resetSubs(true);  // реплики прежних потоков этого файла остаются — перемотка назад внутри скачанного
      subBase = startK = k;
      eofAt = contReq = null;
      feed.stream(streamUrl(k), k);
      plog("start", { k, flush, pc: !!subHost, file: files[idx].rel.split("/").pop() });
      video.currentTime = k;
      target = null;
    } else {
      resetSubs();
      video.src = streamUrl(k);
    }
    switching = false;
    video.play().catch(() => {});
    paint();
  }

  // Перемотка: новый плеер внутри скачанного — сразу, без нового потока (как на YouTube); иначе — поток с этого места
  function seekTo(t) {
    if (engine !== "mse" || !feed?.alive()) return start(t);
    const want = Math.max(0, Math.min(t, Math.max(0, dur() - 3)));
    if (!feed.rangeAt(want)) return start(want, false);
    cancelNext();
    startToken++;  // отложенный старт (ищется ключевой кадр) больше не нужен
    if (switching) {  // ...и он уже не снимет switching — иначе keepFeeding молчал бы до следующего старта
      switching = false;
      spin(false);
    }
    target = null;
    video.currentTime = want;
    paint();
    keepFeeding();
  }

  function newFeed() {
    feed?.destroy();
    feedFails = 0;
    cueKeys.clear();
    cues = [];
    feed = mseSource(video, {
      duration: dur(),
      change: keepFeeding,
      log: plog,
      unsupported: (mime) => {  // браузер не умеет кодек потока — совместимое видео сразу, без чёрного экрана
        if (!compat && info?.video && !plainVideo(info.video)) return toCompat();
        spin(false);
        msg(`Браузер не может показать это видео (${esc(mime.replace(/^.*codecs=/, ""))}). ${extLink("note")}`);
      },
      error: (text) => {
        plog("error", { text });
        if (fromPc(feed?.cur)) return pcFailed(text);
        spin(false);
        msg(`${esc(text)}. ${extLink("note")}`);
      },
    });
  }

  // Прокси ПК не отдал видео (не запущен, ffmpeg не справился): до закрытия плеера — совместимое с сервера
  const fromPc = (s) => !!(pc && s?.src?.startsWith(pc.base));
  function pcFailed(why = "") {
    pc = null;
    pcNote = "прокси ПК не отдал видео";
    note(`Прокси компьютера не отдал видео${why ? ` (${why})` : ""} — совместимое с сервера, H.264 1080p`);
    vmodeLabels();
    describe();
    start(pos());
  }

  // Новый плеер: поток дописывает тот скачанный кусок, где сейчас позиция. Перемотали в другой кусок или поток
  // оборвался (пауза дольше, чем Caddy ждёт, сеть, лишний поток погашен) — новый поток с конца куска; скачано до
  // конца файла — endOfStream (тогда браузер выдаст ended). Щель меньше 2 с перед позицией — перескакиваем.
  // Поток дописывает кусок, если его конец (front) внутри куска: не только у самого конца — пока браузер разбирает
  // добавленное, video.buffered уже длиннее front (Chrome, 30.10: на 10–20 с), и поток считался чужим и останавливался.
  const feeds = (s, r) => s.front == null || (r[0] - 0.3 <= s.front && s.front < r[1] + 1.5);
  function keepFeeding() {
    if (engine !== "mse" || !feed || switching) return;
    const s = feed.cur;
    if (s?.done && !s.seen) {  // поток кончился: файл до конца, обрыв или сервер не отдал ничего
      s.seen = true;
      plog("done", { k: s.k, mb: Math.floor(s.bytes / 1048576), front: s.front && +s.front.toFixed(1), fails: feedFails, ranges: rng() });
      if (!s.bytes && fromPc(s)) return pcFailed();
      feedFails = s.bytes ? 0 : feedFails + 1;
      if (s.front != null && (s.front >= dur() - 1 || (s.from != null && s.front < s.from + 0.5))) eofAt = s.front;
      if (!s.bytes && s.from == null) {  // поток с места перемотки не дал ничего — как ошибка у текущего плеера
        spin(false);
        return msg(`Сервер не отдал видео. ${extLink("note")}`);
      }
    }
    const t = video.currentTime, r = feed.rangeAt(t);
    if (!r || t < r[0]) {  // и позиция чуть раньше начала куска (rangeAt прощает 0,3 с) — сама браузер не сдвинется
      const next = feed.ranges().find(([a]) => a > t && a - t < 2);
      if (next) video.currentTime = next[0] + 0.01;
      if (!r) return;  // иначе данных у позиции ещё нет — их ждёт поток, запущенный start()
    }
    if (s && !s.done && feeds(s, r)) return;  // этот кусок и дописывается
    if (r[1] >= dur() - 1 || (eofAt != null && Math.abs(r[1] - eofAt) < 1)) {
      feed.stop();
      return feed.finish();
    }
    // Запас впереди и так полон (браузер выбросил то, что дописывал поток, или поток кончился раньше) — поток не нужен,
    // продолжение — когда позиция подойдёт: иначе первый же кусок нового потока переполнит буфер снова
    if (!feed.room(r[1])) {
      if (s && !s.done) feed.stop();
      return;
    }
    if (feedFails < 3) continueAt(r[1]);
  }

  // Продолжение куска новым потоком — с ключевого кадра на пару секунд раньше его конца (кадры внахлёст браузер
  // заменит; у перекодируемого видео поток начнётся ровно там же — без нахлёста могла бы остаться щель).
  // Перемотали, пока искали ключевой кадр, — запрос забывается целиком, решит следующий keepFeeding (30.10: запрос
  // оставался «в пути», продолжение этого места больше не запрашивалось, и плеер вставал в конце скачанного).
  async function continueAt(end) {
    if (contReq && contReq.token === startToken && Math.abs(contReq.end - end) < 0.5) return;  // уже запрашиваем
    const req = (contReq = { end, token: startToken });
    const k = Math.min(end, await keyframeAt(Math.max(0, end - 2)));
    if (contReq !== req) return;  // запрошено другое продолжение или новый старт
    contReq = null;
    if (req.token !== startToken || !feed) return;
    newSid();
    resetSubs(true);
    subBase = k;
    const prev = feed.cur;
    feed.stream(streamUrl(k), k, end);
    plog("cont", { end: +end.toFixed(1), k, prev: prev && { k: prev.k, front: prev.front && +prev.front.toFixed(1), mb: Math.floor(prev.bytes / 1048576), done: prev.done }, ranges: rng() });
  }

  function resetSubs(keep = false) {
    subBytes = 0;
    subBuf = "";
    decoder = new TextDecoder();
    if (keep) return;
    cues = [];
    cueKeys.clear();
    cueBox.innerHTML = "";
  }

  async function pullSubs() {
    if (subTrack === null || !sid) return;
    const mine = sid, track = subTrack, base = engine === "mse" ? subBase : 0;
    try {
      const r = await fetch(`${subHost}/subs/${mine}/${track}.vtt?from=${subBytes}`, { cache: "no-store" });
      if (!r.ok || mine !== sid || track !== subTrack) return;
      if (+r.headers.get("X-Vtt-Size") < subBytes) return resetSubs(engine === "mse");  // файл начат заново
      const buf = await r.arrayBuffer();
      if (!buf.byteLength) return;
      subBytes += buf.byteLength;
      subBuf += decoder.decode(buf, { stream: true });
      const cut = subBuf.lastIndexOf("\n\n");  // последняя реплика может быть дописана не до конца
      if (cut < 0) return;
      // Время реплик — от начала потока; у нового плеера — от начала фильма (+ base), повторы потоков внахлёст — один раз
      for (const c of parseCues(subBuf.slice(0, cut))) {
        const key = `${Math.round((c.start + base) * 10)}|${c.html}`;
        if (cueKeys.has(key)) continue;
        cueKeys.add(key);
        cues.push({ ...c, start: c.start + base, end: c.end + base });
      }
      subBuf = subBuf.slice(cut + 2);
    } catch { /* сеть — попробуем на следующем круге */ }
  }

  function showCue() {
    const now = video.currentTime || 0;
    const html = subTrack === null ? "" : cues.filter((c) => c.start <= now && now < c.end).map((c) => `<span>${c.html}</span>`).join("");
    if (cueBox.innerHTML !== html) cueBox.innerHTML = html;
  }
  const subsTimer = setInterval(pullSubs, 1000), cueTimer = setInterval(showCue, 120);

  async function pullLoaded() {
    const s = sid;
    if (!s || switching || document.hidden || engine === "mse") return;  // у нового плеера скачанное — в video.buffered
    try {
      const { t } = await api(`/api/loaded/${s}`);
      if (s === sid && t != null) { loaded = { sid: s, t }; paint(); }
    } catch (err) {
      if (err.status === 404) clearInterval(loadedTimer);  // сервер без /api/loaded (старый, не перезапущен) — не спрашиваем
    }
  }
  const loadedTimer = setInterval(pullLoaded, 2000);

  async function load(i, t = 0, pl = null) {
    switching = true;
    if (i !== idx) pl = null;
    idx = i;
    const cur = files[idx];
    if (openedIdx !== idx) {  // «Последний просмотр»: открыт плеер или переключена серия / часть (и закрыт — см. close)
      openedIdx = idx;
      noteLast("open");
    }
    spin(true);
    msg(cur.disc && !info ? "Читаю плейлисты диска…" : "");
    try {
      info = await api(`/api/probe/${encodePath(`${cur.src}/${cur.rel}`)}${pl ? `?pl=${pl}` : ""}`);
    } catch (err) {
      spin(false);
      return msg(`${esc(err.message)}. ${extLink("note")}`);
    }
    audio = series ? seriesAudio(info.audio) : pickAudio(info.audio);
    if (info.video?.dv5) dvWarning();
    sel.innerHTML = info.audio.length
      ? info.audio.map((a) => {
          // Одинаковые подписи (на дисках дорожки без названий: 6× «Русский · DTS-HD MA 7.1» у «Титаника») — с номером
          const label = audioLabel(a), same = info.audio.filter((x) => audioLabel(x) === label).length > 1;
          return `<option value="${a.i}"${a.i === audio ? " selected" : ""}>${esc(label)}${same ? ` · №${a.i + 1}` : ""}</option>`;
        }).join("")
      : "<option>Без звука</option>";
    sel.disabled = info.audio.length < 2;
    title = info.title || null;
    const titles = info.titles || [];
    $(".pl-title-sel", el).hidden = titles.length < 2;
    tsel.innerHTML = titles.map((x, n) => `<option value="${esc(x.id)}"${x.id === title ? " selected" : ""}>`
      + `${n ? `Плейлист ${esc(x.id)}` : "Фильм"} · ${clock(x.duration)}${x.parts > 1 ? ` · ${x.parts} ${plural(x.parts, "часть", "части", "частей")}` : ""}</option>`).join("");
    const text = (info.subs || []).filter((s) => s.text), images = (info.subs || []).filter((s) => !s.text);
    $(".pl-subs", el).hidden = !info.subs?.length;
    $(".pl-cc", el).hidden = !text.length;
    // Сериал — дорожка, выбранная в нём (или «без субтитров»), иначе язык, выбранный в прошлый раз где угодно, или «off»
    const want = seriesSubs();
    const auto = want ? (want.off ? null : matchSubs(text, want)) : matchSubs(text, { lang: store("subs") });
    subTrack = auto ? auto.i : null;
    $(".pl-cc", el).classList.toggle("on", subTrack !== null);
    ssel.innerHTML = `<option value="">Без субтитров</option>`
      + text.map((s) => `<option value="${s.i}"${s.i === subTrack ? " selected" : ""}>${esc(subsLabel(s))}</option>`).join("")
      + (images.length ? `<option disabled>Картинками (${esc([...new Set(images.map((s) => (s.codec || "").replace("hdmv_pgs_subtitle", "PGS").replace("dvd_subtitle", "VobSub")))].join(", "))}) — только в VLC</option>` : "");
    seek.max = Math.floor(dur());
    const v = info.video;
    if (!engine) engine = await pickEngine();  // прокси ПК нужен уже для выбора видео
    compat = wantCompat(v, !!pc);
    $(".pl-vmode", el).hidden = plainVideo(v);
    vmodeLabels();
    vsel.value = compat ? "compat" : "orig";
    describe();
    start(t);
  }

  // Сериал: дорожка, выбранная в прошлый раз, — во всех сериях (у разных сезонов номера дорожек бывают разными,
  // поэтому ищем по языку и названию: «Русский · LostFilm»).
  function seriesAudio(list) {
    let want = null;
    try { want = JSON.parse(store(`audio:${e.key}`) || "null"); } catch { /* нет — как обычно */ }
    const same = want && (list.find((a) => a.lang === want.lang && (a.title || "") === want.title) || list.find((a) => a.lang === want.lang));
    return same ? same.i : pickAudio(list);
  }
  // Так же субтитры: {lang, forced, sdh, title} (subsKind), выключены — ещё off: true; раньше помнился только язык, и в
  // следующей серии бралась первая дорожка этого языка («Русский» → «Русский · Forced», «English · SDH» → «English»).
  function seriesSubs() {
    try { return series ? JSON.parse(store(`subs:${e.key}`) || "null") : null; } catch { return null; }
  }

  // Сериал: в конце серии — «Следующая серия через 10 с» (можно сразу или отменить).
  function cancelNext() {
    clearInterval(nextTimer);
    nextTimer = null;
    $(".pl-next", el)?.remove();
  }
  function nextCountdown() {
    persist(true);
    let left = 10;
    const box = Object.assign(document.createElement("div"), { className: "pl-next" });
    const draw = () => (box.innerHTML = `<span>Следующая: <b>${esc(epLine(e, files[idx + 1]))}</b> — через ${left} с</span>
      <button class="btn small" data-n="now">Смотреть</button><button class="btn ghost small" data-n="cancel">Отмена</button>`);
    const go = () => { cancelNext(); loadEpisode(idx + 1); };
    draw();
    el.append(box);
    el.classList.remove("idle");
    nextTimer = setInterval(() => (--left <= 0 ? go() : draw()), 1000);
    box.addEventListener("click", (ev) => {
      const n = ev.target.closest("[data-n]")?.dataset.n;
      if (n === "now") go();
      else if (n === "cancel") cancelNext();
    });
  }

  // Части версии: ⏮ ⏭ (и Shift+P / Shift+N), видны только когда частей несколько.
  function partButtons() {
    const many = files.length > 1;
    $$(".pl-part", el).forEach((b) => (b.hidden = !many));
    $('[data-a="prevpart"]', el).disabled = idx === 0;
    $('[data-a="nextpart"]', el).disabled = idx >= files.length - 1;
  }
  function gotoPart(i) {
    if (i < 0 || i >= files.length || i === idx) return;
    persist(true);
    if (series) return loadEpisode(i);
    note(`Часть ${i + 1} из ${files.length}`);
    load(i);
  }

  // Сериал: другая серия — с места, где в ней остановились (если не досмотрена и не только начата).
  function loadEpisode(i) {
    const r = epPos(e, files[i]);
    load(i, r?.pos || 0, r?.pl || null);
    if (r) resumeNote(r.pos);
    else note(epLine(e, files[i]));
  }

  function resumeNote(t) {
    $(".pl-resume", el)?.remove();
    const n = Object.assign(document.createElement("div"), { className: "pl-resume" });
    n.innerHTML = `${series ? `${esc(epLine(e, files[idx]))} — п` : "П"}родолжаю с ${clock(t)}${!series && files.length > 1 ? `, часть ${idx + 1}` : ""}
      <button class="btn ghost small">С начала</button>`;
    $("button", n).addEventListener("click", () => { n.remove(); toStart(); });
    el.append(n);
    setTimeout(() => n.remove(), 9000);
  }

  // Dolby Vision профиля 5 без HDR10-основы: цвета правильно восстанавливает только плеер с Dolby Vision. Сервер это
  // умеет (libplacebo), но без видеокарты — 0,5× реального времени, для просмотра мало. Показываем один раз за просмотр.
  // Текущий файл во внешнем плеере — когда браузер его не показывает
  function extLink(cls) {
    return IS_WIN ? openLink(e, files[idx], cls, "Открыть в плеере компьютера")
      : `<a class="${cls}" href="/play/${encodeURIComponent(e.key)}.m3u">Открыть в VLC</a>`;
  }
  let dvWarned = false;
  function dvWarning() {
    if (dvWarned) return;
    dvWarned = true;
    const n = Object.assign(document.createElement("div"), { className: "pl-warn" });
    n.innerHTML = `<span><b>Dolby Vision, профиль 5</b> — в браузере цвета будут зелёно-фиолетовыми.
      Правильно — в PotPlayer, mpv или на телевизоре с Dolby Vision.</span>
      ${IS_WIN ? openLink(e, files[idx], "btn ghost small", "Открыть") : `<a class="btn ghost small" href="/play/${encodeURIComponent(e.key)}.m3u" title="Плейлист для mpv / VLC">Плейлист</a>`}
      <button class="btn ghost small" title="Закрыть">✕</button>`;
    $("button", n).addEventListener("click", () => n.remove());
    el.append(n);
  }

  // Во всю ширину (Z): у широкоэкранного фильма в кадре 16:9 полосы вшиты сверху и снизу, и на мониторе 21:9 кадр
  // упирается в верх и низ экрана — рамка со всех сторон. Растягиваем кадр (от центра) до левого и правого края —
  // полосы уходят за верх и низ. Кадр и так во всю ширину — ничего не меняется. + / − — тонкая подгонка поверх
  // (остались тонкие полосы): шаг 0,25 %, удержание — плавно. Только в полноэкранном режиме (кнопки видны только
  // в нём); режим и подгонка запоминаются для фильма (сериала). Z, выключая режим, сбрасывает и подгонку.
  let wide = store(`wide:${e.key}`) === "1", fine = +store(`zoom:${e.key}`) || 1, holdTimer;
  function wideScale() {
    const vw = video.videoWidth, vh = video.videoHeight, W = el.clientWidth, H = el.clientHeight;
    const z = wide && vw && vh && W && H ? W / (vw * Math.min(W / vw, H / vh)) : 1;
    return z > 1.01 ? z : 1;
  }
  function applyWide() {
    const full = !!document.fullscreenElement;
    const z = full ? Math.max(1, wideScale() * fine) : 1;
    video.style.transform = z > 1.0005 ? `scale(${z.toFixed(4)})` : "";
    $$(".pl-zoom", el).forEach((b) => (b.hidden = !full));
    $('[data-a="wide"]', el).classList.toggle("on", wide);
  }
  function toggleWide() {
    if (!document.fullscreenElement) return;
    wide = !wide;
    fine = 1;
    store(`wide:${e.key}`, wide ? "1" : "");
    store(`zoom:${e.key}`, "");
    osd(wide ? "Во всю ширину" : "Весь кадр");
    video.style.transitionDuration = "";  // переход плавный (0,6 с)
    applyWide();
  }
  function zoomStep(d) {
    if (!document.fullscreenElement) return;
    const base = wideScale();
    fine = Math.round(Math.min(2 / base, Math.max(1 / base, fine + d)) * 10000) / 10000;  // итог — от 100 до 200 %
    store(`zoom:${e.key}`, fine === 1 ? "" : String(fine));
    osd(`Масштаб ${(base * fine * 100).toFixed(1).replace(".", ",")}\u00a0%`);
    video.style.transitionDuration = ".1s";  // подгонка на глаз — без задержки
    applyWide();
  }
  // Экранные − / +: удержание — повтор, как у клавиш
  for (const [a, d] of [["zoomout", -ZOOM_STEP], ["zoomin", ZOOM_STEP]]) {
    const b = $(`[data-a="${a}"]`, el), release = () => clearTimeout(holdTimer);
    b.addEventListener("pointerdown", (ev) => {
      ev.preventDefault();
      zoomStep(d);
      holdTimer = setTimeout(function again() { zoomStep(d); holdTimer = setTimeout(again, 60); }, 400);
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach((t) => b.addEventListener(t, release));
  }
  const onResize = () => { if (menuOpen) closeMenu(); applyWide(); };
  window.addEventListener("resize", onResize);
  document.addEventListener("fullscreenchange", onResize);

  // Настройки (⋮), как у YouTube: дорожка, громкость, скорость, видео, версия, фильм на диске; субтитры — кнопка CC
  // (сразу список). Логика — в списках <select> (они скрыты): меню показывает их пункты и выбирает в них (событие
  // change). Пункт скрытого списка не показывается, отключённого (одна дорожка) — без выбора. Выбрал — меню закрыто.
  const MENU = [
    [".pl-track", "Звуковая дорожка", PL.audio], [".pl-norm", "Громкость", PL.vol], [".pl-speed", "Скорость", PL.speed],
    [".pl-vmode", "Видео", PL.full], [".pl-version", "Версия", ICON.folder], [".pl-title-sel", "Фильм на диске", ICON.folder],
  ];
  const menu = $(".pl-menu", el), moreBtn = $('[data-a="more"]', el), ccBtn = $('[data-a="cc"]', el);
  let menuOpen = false, menuBtn = moreBtn;  // от какой кнопки открыто
  function openMenu(sub = "", btn = moreBtn, keys = false) {
    if (menuOpen && menuBtn !== btn) menuBtn.setAttribute("aria-expanded", "false");
    moreBtn.classList.toggle("on", btn === moreBtn);
    menuOpen = true;
    menuBtn = btn;
    btn.setAttribute("aria-expanded", "true");
    const r = btn.getBoundingClientRect(), box = el.getBoundingClientRect();
    Object.assign(menu.style, {  // над кнопкой, правым краем по ней
      right: `${Math.max(8, box.right - r.right)}px`,
      bottom: `${box.bottom - r.top + 8}px`,
      maxHeight: `${Math.max(160, r.top - box.top - 16)}px`,
    });
    if (sub) {
      const opts = [...$(`${sub} select`, el).options];
      const title = sub === ".pl-subs" ? "Субтитры" : MENU.find((m) => m[0] === sub)[1];
      menu.innerHTML = (btn === moreBtn ? `<button class="pl-mi back" data-back>${PL.back}<span>${title}</span></button>` : `<div class="pl-mh">${title}</div>`)
        + opts.map((o, i) => `<button class="pl-mi opt${o.selected ? " sel" : ""}" data-i="${i}"${o.disabled ? " disabled" : ""}>${esc(o.textContent)}</button>`).join("");
    } else {
      menu.innerHTML = MENU.filter(([c]) => !$(c, el).hidden).map(([c, title, icon]) => {
        const sl = $(`${c} select`, el);
        const o = sl.options[sl.selectedIndex];
        return `<button class="pl-mi" data-sub="${c}"${sl.disabled ? " disabled" : ""}>${icon}<span>${title}</span>`
          + `<small>${esc(o?.dataset.short || o?.textContent || "")}</small></button>`;
      }).join("");
    }
    menu.dataset.sub = sub;
    menu.hidden = false;
    // Esc во весь экран: браузер сам выходит из полноэкранного режима, страница помешать не может — кроме Keyboard Lock
    // (тогда Esc достаётся меню, выйти — удерживая Esc). Он есть только у сайта по https (с 31.10 —
    // https://kino.example.ru) и localhost: по http navigator.keyboard нет — Esc закрыл бы и меню, и полноэкранный режим.
    if (document.fullscreenElement) navigator.keyboard?.lock?.(["Escape"]).catch(() => {});
    if (keys) ($(".pl-mi.sel", menu) || $(".pl-mi.opt:not([disabled])", menu))?.focus();  // с клавиатуры: ↑ ↓, Enter
  }
  // ↑ / ↓ в открытом меню — по пунктам (а не громкость)
  function menuStep(d) {
    const items = $$(".pl-mi:not([disabled])", menu), i = items.indexOf(document.activeElement);
    items[i < 0 ? (d > 0 ? 0 : items.length - 1) : (i + d + items.length) % items.length]?.focus();
  }
  function closeMenu() {
    // фокус на пункте скрытого меню глотал бы клавиши плеера (Esc, пробел — onKey: «выбор в меню»)
    if (menu.contains(document.activeElement)) document.activeElement.blur();
    menuOpen = false;
    menu.hidden = true;
    navigator.keyboard?.unlock?.();
    moreBtn.classList.remove("on");
    menuBtn.setAttribute("aria-expanded", "false");
    wake();
  }
  menu.addEventListener("click", (ev) => {
    ev.stopPropagation();  // не до плеера: там клик вне меню закрывает его
    const b = ev.target.closest("button");
    if (!b || b.disabled) return;
    if (b.dataset.sub) return openMenu(b.dataset.sub);
    if (b.hasAttribute("data-back")) return openMenu();
    const sl = $(`${menu.dataset.sub} select`, el);
    closeMenu();
    if (sl.selectedIndex === +b.dataset.i) return;
    sl.selectedIndex = +b.dataset.i;
    sl.dispatchEvent(new Event("change"));
  });

  // «Видео»: кто перекодирует совместимое — сервер или этот компьютер (прокси ПК, и чем: видеокарта или процессор);
  // в главном меню — коротко (data-short)
  const pcHow = (v) => `${PC_ENC[pc.enc] || pc.enc}${v.hdr ? `, HDR → SDR — ${PC_PIPE[pc.pipe] || pc.pipe}` : ""}`;
  function vmodeLabels() {
    const v = info.video;
    if (!v) return;
    const [orig, comp] = vsel.options;
    orig.textContent = `Оригинал · ${(v.codec || "").toUpperCase()}${v.width > 1920 ? " 4K" : ""}${v.hdr ? " HDR" : ""}`;
    orig.dataset.short = "Оригинал";
    comp.textContent = `Совместимое · H.264 ${compatSize(v, pc)} · ${pc ? `перекодирует этот компьютер (${pcHow(v)})` : "перекодирует сервер"}`;
    comp.dataset.short = `Совместимое · ${pc ? "этот компьютер" : "сервер"}`;
  }

  function describe() {
    partButtons();
    if (series) $(".pl-ep", el).textContent = epNumber(e, files[idx]);  // номер серии — сразу после названия сериала
    const v = info.video;
    $(".pl-sub", el).textContent = [
      series ? epTitle(e, files[idx]) : files.length > 1 ? `часть ${idx + 1} из ${files.length}` : "",
      info.titles ? "Blu-ray" : "",
      v ? `${v.width}×${v.height} · ${(v.codec || "").toUpperCase()}${v.hdr ? " · HDR" : ""}` : "",
      compat ? `показ: H.264 ${compatSize(v || {}, pc)}${pc ? ` · прокси ПК (${PC_ENC[pc.enc] || pc.enc}${v?.hdr ? `, ${PC_PIPE[pc.pipe] || pc.pipe}` : ""})` : ""}` : "",
      engine === "mse" ? `новый плеер (${MSE_KIND})${wantPc ? (pc ? (compat ? "" : " + прокси ПК") : ` · ${pcNote || "прокси ПК не найден"}`) : ""}` : engineNote,
    ].filter(Boolean).join(" · ");
    if (engine === "mse" && wantPc && !pc && pcMissing) {  // прокси не ответил — как поставить или запустить (pcHelp)
      $(".pl-sub", el).insertAdjacentHTML("beforeend", ' · <button class="pl-link" type="button" data-a="pchelp">Как поставить прокси</button>');
    }
  }

  // Кадров нет, а время идёт — браузер видео не декодирует (чёрный экран): переходим на совместимое и запоминаем.
  function checkFrames() {
    if (framesChecked || compat || !info?.video || plainVideo(info.video) || played() < 2) return;
    framesChecked = true;
    const q = video.getVideoPlaybackQuality?.();
    if (video.videoWidth && (!q || q.totalVideoFrames > 0)) return;
    toCompat();
  }
  function toCompat() {
    compat = true;
    store(`vmode:${videoKind(info.video)}`, "compat");
    vsel.value = "compat";
    describe();
    note(`Браузер не показывает ${(info.video.codec || "").toUpperCase()} — включено совместимое видео (H.264 ${compatSize(info.video, pc)})`);
    start(pos());
  }

  function note(text) {
    $(".pl-resume", el)?.remove();
    const n = Object.assign(document.createElement("div"), { className: "pl-resume", textContent: text });
    el.append(n);
    setTimeout(() => n.remove(), 7000);
  }

  function paint() {
    const p = dragging ? +seek.value : pos();
    if (!dragging) seek.value = Math.floor(p);
    seek.style.setProperty("--p", `${dur() ? (p / dur()) * 100 : 0}%`);
    // Загружено впереди — светлый кусок после позиции, как на YouTube. video.buffered тут не годится: для потока без
    // длины Chrome показывает в нём ~2 с (что разобрал), а скачивает впрок десятки секунд — это знает сервер
    // (pullLoaded). Пока перематывают или запускается новый поток — не показываем: перемотка начинает поток заново.
    // Новый плеер — скачанный кусок, где позиция (video.buffered: поток в нём весь, а не только разобранное).
    const end = engine === "mse" ? feed?.rangeAt(p)?.[1] ?? 0 : !dragging && !switching && loaded.sid === sid ? offset + loaded.t : 0;
    seek.style.setProperty("--b", `${dur() ? Math.min(100, (Math.max(p, end) / dur()) * 100) : 0}%`);
    $(".pl-time", el).textContent = `${clock(p)} / ${clock(dur())}`;
    $('[data-a="toggle"]', el).innerHTML = video.paused ? PL.play : PL.pause;
    $('[data-a="mute"]', el).innerHTML = video.muted || video.volume === 0 ? PL.mute : PL.vol;
  }

  // К началу фильма (с первой части) или серии — клавиша 0, «С начала»; отложенный переход ←/→ отменяется.
  function toStart() {
    clearTimeout(seekTimer);
    pendingSeek = null;
    dragging = false;
    $(".pl-resume", el)?.remove();
    osd("В начало");
    idx === 0 || series ? seekTo(0) : load(0);
  }

  // Несколько нажатий ←/→ подряд — один перезапуск потока. По центру кадра — на сколько всего (как на YouTube):
  // одно нажатие — «+10 с», три подряд — «+30 с».
  let jumpSum = 0;
  function jump(delta) {
    jumpSum = (pendingSeek === null ? 0 : jumpSum) + delta;
    osd(`${jumpSum > 0 ? "+" : jumpSum < 0 ? "−" : ""}${Math.abs(jumpSum)} с`);
    pendingSeek = (pendingSeek ?? pos()) + delta;
    seek.value = Math.floor(pendingSeek);
    dragging = true;
    paint();
    clearTimeout(seekTimer);
    seekTimer = setTimeout(() => { dragging = false; seekTo(pendingSeek); pendingSeek = null; }, 450);
  }
  const toggle = () => (video.paused ? video.play().catch(() => {}) : video.pause());
  // iPhone не умеет во весь экран элемент (плеер с панелями) — только само видео, системным плеером
  const fullscreen = () => (document.fullscreenElement ? document.exitFullscreen()
    : el.requestFullscreen ? el.requestFullscreen().catch(() => {}) : video.webkitEnterFullscreen?.());
  const wake = () => {
    el.classList.remove("idle");
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => !video.paused && !menuOpen && el.classList.add("idle"), 2800);
  };

  // Позиция — раз в 10 с во время просмотра, на паузе, при закрытии плеера и вкладки.
  let lastSave = 0;
  function persist(force = false, beacon = false) {
    if (!info || !files[idx] || dragging) return;
    if (!force && Date.now() - lastSave < 10000) return;
    lastSave = Date.now();
    const p = pos(), d = dur(), last = idx === files.length - 1;
    if (!startNoted && p >= RESUME_MIN && viewState(e) === "none") {  // 30 с просмотра — «просмотр начат»
      startNoted = true;
      noteMark(e, { started: true });
    }
    if (series) {
      // Позиция серии: на титрах (последние 10 %) — серия просмотрена, «Продолжить» — со следующей, а своя позиция
      // остаётся (открыть серию из списка — с того же места); до самого конца — забыть; только начата — забыть.
      const fk = fileKey(files[idx]), body = { key: e.key, file: fk, pl: title, dur: d };
      if (nearEnd(p, d)) {
        if (!marked.has(idx)) {
          marked.add(idx);
          markEps(e, fileEps(files[idx]), true);
        }
        Object.assign(body, { pos: atEnd(p, d) ? null : Math.max(1, p), cur: last ? null : fileKey(files[idx + 1]) });
      } else if (p < RESUME_MIN) {
        Object.assign(body, { pos: null, cur: idx === 0 ? null : fk });  // открыли первую и закрыли — не «начат»
      } else {
        Object.assign(body, { pos: Math.max(1, p), cur: fk });
      }
      return savePosition(e, body, beacon);
    }
    // Фильм: титры последней части (последние 10 %) — просмотрен, позиция остаётся; до самого конца — забыть
    if (last && nearEnd(p, d) && !mark(e.key).watched && !filmMarked) {
      filmMarked = true;
      markWatched(e);
    }
    const forget = (idx === 0 && p < RESUME_MIN) || (last && atEnd(p, d));
    savePosition(e, { key: e.key, file: fileKey(files[idx]), pl: title, pos: forget ? null : Math.max(1, p), dur: d }, beacon);
  }
  const onHide = () => {
    persist(true, true);
    if (openedIdx >= 0) noteLast("close", true);
  };
  window.addEventListener("pagehide", onHide);

  function close() {
    persist(true);  // до сброса src: потом currentTime — 0
    if (openedIdx >= 0) noteLast("close");  // «Последний просмотр» — время закрытия; карточка обновится по ответу
    window.removeEventListener("pagehide", onHide);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("fullscreenchange", onResize);
    clearTimeout(holdTimer);
    clearTimeout(tapTimer);
    clearTimeout(stallTimer);
    cancelNext();
    clearTimeout(hideTimer);
    clearTimeout(seekTimer);
    clearInterval(subsTimer);
    clearInterval(loadedTimer);
    clearInterval(cueTimer);
    startToken++;
    const label = $('#view-page [data-act="play"] span');
    if (label) label.textContent = playLabel(e);
    refreshViewing(e);  // состояние и «Последний просмотр»
    if (series) state.redrawSeries?.();
    else if (filmMarked && location.hash === filmHref(e)) showFilm(e.key);  // «Просмотрено» на карточке
    video.pause();
    feed?.destroy();  // новый плеер: обрывает чтение потока
    feed = null;
    video.removeAttribute("src");  // обрывает поток — сервер останавливает ffmpeg
    video.load();
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    document.removeEventListener("keydown", onKey);
    el.remove();
  }

  function onKey(ev) {
    if ([sel, tsel, ssel, vsel, rsel, versel, nsel].includes(ev.target)) return;
    if (menuOpen && ev.key === "Escape") { closeMenu(); ev.preventDefault(); return; }
    if (ev.key === "Escape" && $(".open-help", el)) { $(".open-help", el).remove(); ev.preventDefault(); return; }
    if (menuOpen && (ev.key === "ArrowDown" || ev.key === "ArrowUp")) { menuStep(ev.key === "ArrowDown" ? 1 : -1); ev.preventDefault(); return; }
    // A — меню звуковых дорожек, C — субтитров (по коду — и в русской раскладке; Ctrl+C — копирование); ещё раз — закрыть
    const keyMenu = !ev.shiftKey && !ev.ctrlKey && !ev.metaKey && !ev.altKey && { KeyA: ".pl-track", KeyC: ".pl-subs" }[ev.code];
    if (keyMenu) {
      if (menuOpen && menu.dataset.sub === keyMenu) closeMenu();
      else if (keyMenu === ".pl-subs" && ccBtn.hidden) osd(info?.subs?.length ? "Субтитры только картинками — в VLC" : "Субтитров нет");
      else openMenu(keyMenu, keyMenu === ".pl-subs" ? ccBtn : moreBtn, true);
      ev.preventDefault();
      return wake();
    }
    if (menu.contains(ev.target)) return;  // пробел / Enter — выбор в меню
    // Shift+> / Shift+< — по коду клавиши: в русской раскладке это Shift+Ю / Shift+Б
    if (ev.shiftKey && (ev.code === "Period" || ev.key === ">")) { stepRate(1); ev.preventDefault(); return wake(); }
    if (ev.shiftKey && (ev.code === "Comma" || ev.key === "<")) { stepRate(-1); ev.preventDefault(); return wake(); }
    if (ev.shiftKey && ev.code === "KeyN") { gotoPart(idx + 1); ev.preventDefault(); return wake(); }
    if (ev.shiftKey && ev.code === "KeyP") { gotoPart(idx - 1); ev.preventDefault(); return wake(); }
    const k = ev.key.toLowerCase();
    if (k === " " || k === "k" || k === "л") toggle();
    else if (ev.key === "ArrowLeft") jump(-10);
    else if (ev.key === "ArrowRight") jump(10);
    else if (ev.key === "ArrowUp") stepVolume(0.05);
    else if (ev.key === "ArrowDown") stepVolume(-0.05);
    else if (k === "f" || k === "а") fullscreen();
    else if (k === "m" || k === "ь") { video.muted = !video.muted; osdVolume(); }
    else if ((ev.key === "0" || ev.code === "Numpad0") && !ev.ctrlKey && !ev.metaKey && !ev.altKey) toStart();  // Ctrl+0 — масштаб браузера
    else if (ev.code === "KeyZ" && document.fullscreenElement && !ev.ctrlKey && !ev.metaKey && !ev.altKey) toggleWide();  // по коду — и в русской раскладке
    else if ((ev.code === "Equal" || ev.code === "NumpadAdd") && document.fullscreenElement && !ev.ctrlKey && !ev.metaKey && !ev.altKey) zoomStep(ZOOM_STEP);
    else if ((ev.code === "Minus" || ev.code === "NumpadSubtract") && document.fullscreenElement && !ev.ctrlKey && !ev.metaKey && !ev.altKey) zoomStep(-ZOOM_STEP);
    else if (ev.key === "Escape" && !document.fullscreenElement) close();
    else return;
    ev.preventDefault();
    wake();
  }

  el.addEventListener("click", (ev) => {
    if (ev.target.closest(".open-help")) return;  // подсказка «Как поставить прокси» — внутри плеера (во весь экран)
    const a = ev.target.closest("[data-a]")?.dataset.a;
    if (a === "pchelp") return pcHelp(el);
    if (a === "more") return menuOpen && menuBtn === moreBtn ? closeMenu() : openMenu();
    if (a === "cc") return menuOpen && menuBtn === ccBtn ? closeMenu() : openMenu(".pl-subs", ccBtn);  // CC — список субтитров
    if (menuOpen) return closeMenu();  // клик мимо меню только закрывает его (не пауза)
    if (a === "close") close();
    else if (a === "toggle") toggle();
    else if (a === "back") jump(-10);
    else if (a === "fwd") jump(10);
    else if (a === "prevpart") gotoPart(idx - 1);
    else if (a === "nextpart") gotoPart(idx + 1);
    else if (a === "mute") video.muted = !video.muted;
    else if (a === "full") fullscreen();
    else if (a === "wide") toggleWide();
    else if (ev.target === video) pointer === "touch" ? tap(ev) : toggle();
  });
  video.addEventListener("dblclick", () => pointer !== "touch" && fullscreen());  // пальцем — tap()
  el.addEventListener("pointerdown", (ev) => (pointer = ev.pointerType), true);

  // Пальцем, как на YouTube (просьба пользователя 26.10): двойной тап в левой трети кадра — назад 10 с, в правой —
  // вперёд, тапы там же сразу после — ещё по 10 с (jump копит, «+30 с» по центру); в средней — во весь экран.
  // Одиночный тап — пауза, как мышью, но через TAP_GAP: вдруг это начало двойного.
  let pointer = "", lastTap = null, tapTimer;
  const TAP_GAP = 300, TAP_MORE = 700;  // мс: между тапами двойного; после перемотки — ещё тап туда же
  function tap(ev) {
    const r = video.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width;
    const zone = x < 1 / 3 ? -1 : x > 2 / 3 ? 1 : 0, now = performance.now();
    const again = lastTap && lastTap.zone === zone && now - lastTap.t < (lastTap.seek ? TAP_MORE : TAP_GAP);
    clearTimeout(tapTimer);
    if (again && zone) {
      jump(zone * 10);
      lastTap = { t: now, zone, seek: true };
    } else if (again) {
      lastTap = null;
      fullscreen();
    } else {
      lastTap = { t: now, zone, seek: false };
      tapTimer = setTimeout(() => { lastTap = null; toggle(); }, TAP_GAP);
    }
  }
  el.addEventListener("mousemove", wake);
  seek.addEventListener("input", () => {
    dragging = true;
    tip.textContent = clock(+seek.value);
    tip.style.left = `${(seek.value / (seek.max || 1)) * 100}%`;
    paint();
  });
  seek.addEventListener("change", () => { dragging = false; seekTo(+seek.value); });
  sel.addEventListener("change", () => {
    audio = +sel.value;
    const a = info.audio.find((x) => x.i === audio);
    if (series && a) store(`audio:${e.key}`, JSON.stringify({ lang: a.lang, title: a.title || "" }));
    start(pos());
  });
  tsel.addEventListener("change", () => load(idx, 0, tsel.value));
  rsel.addEventListener("change", () => setRate(+rsel.value));
  nsel.addEventListener("change", () => {
    norm = nsel.value;
    store("loudnorm", norm);
    note({ 0: "Звук исходный — как в фильме", 1: "Звук нормализованный — громче и ровнее", 2: "Звук погромче" }[norm]);
    start(pos());
  });
  // Другая версия: однофайловая — с того же места (тот же фильм в другом качестве), из частей — с начала.
  versel.addEventListener("change", () => {
    const t = pos();
    persist(true);
    ver = vs[+versel.value];
    files = ver.files;
    info = null;
    load(0, files.length === 1 ? t : 0);
  });
  vsel.addEventListener("change", () => {
    compat = vsel.value === "compat";
    if (!(pc && info.video.hdr)) store(`vmode:${videoKind(info.video)}`, vsel.value);  // для такого видео (кодек, разрядность, HDR)
    note(!compat ? "Оригинал: видео как есть, показывает браузер"
      : pc ? `Совместимое H.264 ${compatSize(info.video, pc)} перекодирует этот компьютер: ${pcHow(info.video)}`
        : "Совместимое H.264 1080p перекодирует сервер");
    describe();
    start(pos());
  });
  ssel.addEventListener("change", () => {
    subTrack = ssel.value === "" ? null : +ssel.value;
    const s = info.subs.find((x) => x.i === subTrack);
    store("subs", s ? s.lang || "und" : "off");
    if (series) store(`subs:${e.key}`, JSON.stringify(s ? subsKind(s) : { ...seriesSubs(), off: true }));  // C включит её же
    $(".pl-cc", el).classList.toggle("on", subTrack !== null);
    resetSubs();  // все дорожки сеанса уже пишутся — перезапуск потока не нужен, читаем выбранную с начала
    pullSubs();
  });
  vol.addEventListener("input", () => { video.volume = +vol.value; video.muted = false; });
  video.addEventListener("volumechange", () => {
    store("volume", video.volume);
    store("muted", video.muted ? "1" : "0");
    paint();
  });
  video.addEventListener("timeupdate", () => { paint(); checkFrames(); keepFeeding(); if (!video.paused) persist(); });
  video.addEventListener("seeked", keepFeeding);
  video.addEventListener("resize", applyWide);  // размер кадра известен (новый поток, другой файл)
  video.addEventListener("play", () => { paint(); wake(); });
  video.addEventListener("pause", () => { paint(); el.classList.remove("idle"); if (video.getAttribute("src")) persist(true); });
  let stallTimer;  // новый плеер: ждёт данных дольше 5 с — в журнал (что скачано, что делает поток)
  video.addEventListener("waiting", () => {
    spin(true);
    keepFeeding();  // новый плеер: может, щель — перескочить
    clearTimeout(stallTimer);
    stallTimer = setTimeout(() => {
      const c = feed?.cur;
      if (video.readyState >= 3 || video.paused) return;
      plog("stall", { ranges: rng(), cur: c && { k: c.k, front: c.front && +c.front.toFixed(1), mb: Math.floor(c.bytes / 1048576), done: c.done } });
      // Новый плеер ждёт, а потока нет (не запущен или кончился не в конце файла) — ждать нечего: с этого места заново.
      // Страховка на случай, если продолжение где-то не запросилось (30.10 — так плеер стоял до закрытия).
      const atEnd = eofAt != null && video.currentTime > eofAt - 2;
      if (engine === "mse" && feed?.alive() && !switching && (!c || c.done) && !atEnd && feedFails < 3) start(pos(), false);
    }, 5000);
  });
  video.addEventListener("playing", () => spin(false));
  video.addEventListener("ended", () => {
    // Поток оборвался раньше конца — продолжаем (а не следующая часть); новый плеер — если сервер вообще отдаёт поток
    if (pos() < dur() - 30) return engine !== "mse" ? start(pos()) : feedFails < 3 ? start(pos(), false) : null;
    if (idx < files.length - 1) return series ? nextCountdown() : load(idx + 1);
    persist(true);  // досмотрел — позицию забываем
  });
  video.addEventListener("error", () => {
    if (!video.getAttribute("src")) return;
    plog("media-error", { code: video.error?.code, text: video.error?.message });
    // Поток оборвался посреди просмотра (пауза дольше, чем Caddy держит соединение, сеть): браузер доиграл полученное
    // и споткнулся о недокачанный кусок (ошибка декодирования) — продолжаем новым потоком с этого места. Ошибка в начале
    // потока или снова там же — браузер действительно не может показать видео.
    // Новый плеер так не спотыкается (поток читает сам): у него ошибка — всегда настоящая.
    if (engine !== "mse" && video.currentTime > 3 && Math.abs(pos() - brokeAt) > 30) {
      brokeAt = pos();
      return start(brokeAt);
    }
    spin(false);
    const v = info?.video;
    msg(`Браузер не смог показать видео${v ? ` (${esc((v.codec || "").toUpperCase())}${v.hdr ? ", HDR" : ""})` : ""}.
      ${extLink("note")}`);
  });
  document.addEventListener("keydown", onKey);
  document.body.append(el);
  // iPhone: play() со звуком разрешён только по нажатию, а поток стартует после ответов сервера. Вызов прямо здесь,
  // ещё по нажатию «Смотреть», снимает запрет для этого <video> (в WebKit — навсегда для элемента).
  if (IS_IOS) video.play().catch(() => {});
  wake();
  applyWide();
  load(idx, resume?.pos || 0, resume?.pl || null);
  if (resume) resumeNote(resume.pos);
}

// ---------------------------------------------------------------- карточка персоны

function profLabel(key, sex) {
  if (key === "ACTOR") return sex === "FEMALE" ? "Актриса" : "Актёр";
  return PROF[key] || "Прочее";
}

/** Фильмы персоны в нашей коллекции: из съёмочных групп каталога и из фильмографии (если загружена). */
function personCollection(pid, bio) {
  const seen = new Map();
  for (const { e, g, role } of state.personFilms.get(pid) || []) {
    const it = seen.get(e.key) || { e, roles: new Set() };
    if (g === "a" && role) it.roles.add(role);
    else if (g !== "a") it.roles.add(CREW_LABELS[g][0].toLowerCase());
    seen.set(e.key, it);
  }
  for (const [fid, , , , , prof, desc] of bio?.films || []) {
    const e = state.byId.get(fid);
    if (!e) continue;
    const it = seen.get(e.key) || { e, roles: new Set() };
    if (prof === "ACTOR" && desc) it.roles.add(desc);
    else if (prof !== "ACTOR" && !it.roles.size) it.roles.add(profLabel(prof, bio.sex).toLowerCase());
    seen.set(e.key, it);
  }
  return [...seen.values()].sort((a, b) => (b.e.year || 0) - (a.e.year || 0));
}

// Длинные сетки — сразу полными рядами (сколько карточек в ряду — по ширине экрана), остальное — кнопкой «Показать все»:
// «В нашей коллекции» у персоны — два ряда, «В ролях» у фильма и сериала — ряд, но не меньше 12 фото (на узком
// экране — несколько полных рядов). count(cols) — сколько показать свёрнутой. При смене ширины свёрнутая сетка
// пересчитывается.
const foldObservers = {};  // по id сетки: наблюдатель прежней страницы отключается при следующей
function foldGrid(grid, btn, count, label) {
  const cards = [...grid.children];
  let open = !!visit[grid.id];
  const fit = () => {
    // Браузер отдаёт размеры столбцов («168px 168px …»); нет раскладки (тест, скрытая вкладка) — 6
    const cols = getComputedStyle(grid).gridTemplateColumns.split(" ").filter((x) => x.endsWith("px")).length || 6;
    const shown = open ? cards.length : count(cols);
    cards.forEach((c, i) => (c.hidden = i >= shown));
    btn.hidden = open || cards.length <= shown;
    btn.textContent = label(cards.length);
  };
  btn.addEventListener("click", () => { open = visit[grid.id] = true; fit(); });
  foldObservers[grid.id]?.disconnect();
  if (window.ResizeObserver) {
    foldObservers[grid.id] = new ResizeObserver(() => !open && fit());
    foldObservers[grid.id].observe(grid);
  }
  fit();
}
function foldCast(page) {
  foldGrid($("#cast", page), $("#more-cast", page), (cols) => cols * Math.ceil(12 / cols), (n) => `Показать всех ${n}`);
}

function collectionStrip(items) {
  return items.map(({ e, roles }) => {
    const p = posterUrl(e);
    return `<a class="card${mark(e.key).watched ? " seen-it" : ""}" href="${filmHref(e)}">
      <div class="frame">${p ? `<img class="poster" src="${p}" alt="" loading="lazy">` : `<div class="slate"><b>${esc(e._title)}</b></div>`}${posterMarks(e)}</div>
      <div class="t">${esc(e.ru || e._title)}</div>
      <div class="m"><span>${esc(e.year || "")}</span>${e.kp ? `<span class="r">${fmtRating(e.kp)}</span>` : ""}</div>
      ${roles.size ? `<div class="role">${esc([...roles].slice(0, 2).join(", "))}</div>` : ""}</a>`;
  }).join("");
}

async function showPerson(pid, refresh = false) {
  const [ru, en] = state.persons[pid] || [];
  const draw = (bio, status) => {
    const name = bio?.nameRu || ru || bio?.nameEn || en || `Персона ${pid}`;
    const other = bio?.nameEn || en;
    const coll = personCollection(pid, bio);
    const age = bio && ageText(bio), death = bio && deathOf(bio), birth = bio && birthOf(bio);
    const wd = "— по данным Wikidata";
    const facts = bio ? [
      ["Профессия", bio.profession],
      [bio.sex === "FEMALE" ? "Родилась" : "Родился", birth ? [fmtBirth(birth), death ? "" : age, bio.birthday ? "" : wd].filter(Boolean).join(" ") : ""],
      ["Место рождения", bio.birthplace],
      [bio.sex === "FEMALE" ? "Умерла" : "Умер", death ? [fmtBirth(death), age, bio.death ? "" : wd].filter(Boolean).join(" ") : ""],
      ["Место смерти", bio.deathplace || (!bio.death && bio.wd?.place)],
      ["Рост", bio.growth ? `${(bio.growth / 100).toFixed(2)} м` : ""],
    ].filter(([, v]) => v) : [];
    openPage(`
      <article class="page">
        ${crumbs()}
        <div class="hero person">
          ${posterBig(`/photos/${pid}.jpg${refresh ? `?t=${Date.now()}` : ""}`, "person", pid)}
          <div>
            <div class="kicker">${esc(bio?.profession?.split(",").slice(0, 3).join(" · ") || "В нашей коллекции")}</div>
            <h1>${esc(name)}</h1>
            ${other && other !== name ? `<div class="orig">${esc(other)}</div>` : ""}
            <div class="actions">
              <a class="btn ghost" href="https://www.kinopoisk.ru/name/${pid}/" target="_blank" rel="noopener">${ICON.ext}<span>Кинопоиск</span></a>
              <button class="btn ghost" data-act="refresh" title="Запросить карточку заново (1 запрос к API)">${ICON.refresh}<span>Обновить</span></button>
            </div>
            ${status || ""}
            ${facts.length ? `<dl class="facts">${facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>` : ""}
            ${bio?.facts?.length ? `<ul class="trivia" id="trivia">${bio.facts.slice(0, visit.facts ? undefined : 4).map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
              ${bio.facts.length > 4 && !visit.facts ? `<button class="btn ghost small more-btn" id="more-facts">Ещё ${bio.facts.length - 4}</button>` : ""}` : ""}
          </div>
        </div>
        ${coll.length ? `<section class="section"><h2>В нашей коллекции <small>${filmsWord(coll.length)}</small></h2>
          <div class="grid coll-grid" id="coll">${collectionStrip(coll)}</div>
          <button class="btn ghost small more-btn" id="coll-more" hidden></button></section>` : ""}
        ${bio?.films?.length ? `<section class="section" id="filmo"><h2>Фильмография</h2><div id="filmo-body"></div></section>` : ""}
      </article>`, name);
    const page = pageView;
    $("#more-facts", page)?.addEventListener("click", (ev) => {
      visit.facts = true;
      $("#trivia", page).innerHTML = bio.facts.map((f) => `<li>${esc(f)}</li>`).join("");
      ev.currentTarget.remove();
    });
    page.querySelector('[data-act="refresh"]').addEventListener("click", (ev) => {
      ev.currentTarget.classList.add("busy");
      ev.currentTarget.disabled = true;
      showPerson(pid, true);
    });
    if (coll.length) foldGrid($("#coll"), $("#coll-more"), (cols) => cols * 2, (n) => `Показать все ${n}`);
    if (bio?.films?.length) renderFilmography(bio);
  };

  draw(null, `<div class="loading-line">${refresh ? "Обновляю" : "Загружаю"} биографию и фильмографию с Кинопоиска…</div>`);
  try {
    const bio = refresh ? await api("/api/refresh/person", { id: pid }) : await api(`/api/person/${pid}`);
    if (location.hash !== `#/person/${pid}`) return;
    draw(bio);
    if (refresh) toast("Карточка обновлена с Кинопоиска");
    pollStatus();
  } catch (err) {
    if (location.hash !== `#/person/${pid}`) return;
    draw(null, `<p class="err">${esc(err.message)}${err.status === 503 ? " — биография загрузится, когда лимит восстановится." : ""}</p>`);
  }
}

function renderFilmography(bio) {
  const groups = new Map();
  for (const [fid, ru, en, year, rating, prof, desc] of bio.films) {
    const label = profLabel(prof, bio.sex);
    if (!groups.has(label)) groups.set(label, new Map());
    const g = groups.get(label);
    const row = g.get(fid) || { fid, ru, en, year, rating, roles: new Set(), e: state.byId.get(fid) };
    if (desc) row.roles.add(desc);
    g.set(fid, row);
  }
  const tabs = [...groups].map(([label, rows]) => {
    const list = [...rows.values()];
    list.forEach((r) => (r.y = parseInt(r.year, 10) || r.e?.year || 0));
    // Без года — планируемые фильмы: вверху, как на Кинопоиске (между собой — в его порядке; сортировка устойчивая)
    const sortYear = (r) => r.y || 1e9;
    list.sort((a, b) => sortYear(b) - sortYear(a));
    return { label, list, ours: list.filter((r) => r.e).length };
  }).sort((a, b) => b.ours - a.ours || b.list.length - a.list.length);
  let { active, onlyOurs, limit } = visit.filmo || { active: 0, onlyOurs: false, limit: 60 };
  const body = $("#filmo-body");
  const draw = () => {
    visit.filmo = { active, onlyOurs, limit };
    const t = tabs[active];
    const rows = onlyOurs ? t.list.filter((r) => r.e) : t.list;
    body.innerHTML = `
      <div class="tabs">
        ${tabs.map((x, i) => `<button data-i="${i}" class="${i === active ? "active" : ""}">${esc(x.label)}<b>${x.list.length}</b></button>`).join("")}
        <label><input type="checkbox" id="only-ours"${onlyOurs ? " checked" : ""}> только из коллекции (${t.ours})</label>
      </div>
      <table class="filmo"><tbody>${rows.slice(0, limit).map((r) => {
        const title = r.ru || r.en || "—";
        const sub = r.ru && r.en && r.en !== r.ru ? r.en : "";
        const name = `<b>${esc(title)}</b>${sub ? `<span>${esc(sub)}</span>` : ""}`;
        return `<tr class="${r.e ? "ours" : ""}">
          <td class="y">${r.y || "—"}</td>
          <td class="ttl">${r.e ? `<a href="${filmHref(r.e)}">${name}</a>`
            : r.fid ? `<a class="kp" href="https://www.kinopoisk.ru/film/${r.fid}/" target="_blank" rel="noopener" title="Открыть на Кинопоиске">${name}</a>` : name}</td>
          <td class="role">${esc([...r.roles].join(", "))}</td>
          <td class="rt">${r.rating && !isNaN(r.rating) ? Number(r.rating).toFixed(1) : ""}</td></tr>`;
      }).join("")}</tbody></table>
      ${rows.length > limit ? `<button class="btn ghost small more-btn" id="filmo-more">Показать все ${rows.length}</button>` : ""}`;
    $$(".tabs button", body).forEach((b) => b.addEventListener("click", () => { active = +b.dataset.i; limit = 60; draw(); }));
    $("#only-ours", body).addEventListener("change", (ev) => { onlyOurs = ev.target.checked; draw(); });
    $("#filmo-more", body)?.addEventListener("click", () => { limit = Infinity; draw(); });
  };
  draw();
}

// ---------------------------------------------------------------- обновление каталога и журнал

/** report — ещё и Markdown-отчёт в reports/ (кнопка «Сформировать отчёт»); без него — только каталог. */
async function startScan(report = false) {
  try {
    const s = await api("/api/scan", { report });
    state.scan = s;
    state.scanLines = [];
    state.scanTotal = 0;
    location.hash = "#/updates";
    pollStatus();
  } catch (err) {
    toast(err.message, true);
  }
}

async function showUpdates() {
  openPage(`
    ${crumbs()}
    <div class="marquee"><div><h1>Обновление <em>каталога</em></h1>
      <div class="sub">Поиск новых и удалённых файлов в сетевых папках, сопоставление с Кинопоиском, догрузка данных</div></div></div>
    <div class="upd">
      <div class="box">
        <h3>Сетевые папки</h3>
        <p>${state.cat.sources.map((s) => `\\\\${esc(state.cat.server)}\\${esc(s.share)}`).join(" · ")}</p>
        <div class="state" id="scan-state"><i></i><span>—</span></div>
        <div class="actions" style="margin-top:0">
          <button class="btn" id="scan-start">${ICON.refresh}<span>Найти изменения</span></button>
          <button class="btn ghost" id="report-start" title="То же обновление и Markdown-отчёт в reports/">${ICON.edit}<span>Сформировать отчёт</span></button>
        </div>
        <p>«Сформировать отчёт» — обновление и MD-файл в <code>reports/</code> с изменениями с прошлого отчёта.</p>
        <pre class="log" id="scan-log"></pre>
      </div>
      <div>
        <div class="box" id="quota-box"><h3>Лимит Кинопоиска</h3><p>Загрузка…</p></div>
        <div class="box" style="margin-top:20px" id="data-box"></div>
      </div>
    </div>
    <section class="section"><h2>Журнал</h2><div class="history" id="history"><div class="loading-line">Загрузка…</div></div></section>`,
  "Обновление каталога");
  $("#scan-start").addEventListener("click", () => startScan(false));
  $("#report-start").addEventListener("click", () => startScan(true));
  renderDataBox();
  renderScan();
  renderQuotaBox();
  try {
    renderHistory(await api("/api/history"));
  } catch (err) {
    $("#history").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}

function renderDataBox() {
  const box = $("#data-box");
  if (!box) return;
  const films = state.films.filter((e) => e.id), series = state.series.filter((e) => e.id);
  const crew = (e) => e.staff ?? Object.keys(e.crew || {}).length, ext = (e) => e.ext ?? e.len;
  const is = state.cat.issues || {};
  const auto = state.auto, bioStats = auto?.stats;
  const list = (title, items) => (items?.length ? `<p><b>${title}: ${items.length}</b></p><ul class="issue-list">${items.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>` : "");
  const meter = (label, n, total, note = "") => `<p>${label}: <b>${n}</b> из ${total}${note}</p>
    <div class="meter"><i style="width:${total ? (n / total) * 100 : 0}%"></i></div>`;
  box.innerHTML = `
    <h3>Полнота данных</h3>
    <h4>Фильмы</h4>
    ${meter("Съёмочная группа", films.filter(crew).length, films.length)}
    ${meter("Страна, длительность, слоган", films.filter(ext).length, films.length)}
    <h4>Сериалы</h4>
    ${series.length < state.series.length ? meter("Найдены на Кинопоиске", series.length, state.series.length) : ""}
    ${meter("Список серий с Кинопоиска", series.filter((e) => e.eps).length, series.length,  // {} — запрошен, а на Кинопоиске пуст
      ((n) => (n ? ` <span class="note">(у ${n} на Кинопоиске списка нет)</span>` : ""))(series.filter((e) => e.eps && !Object.keys(e.eps).length).length))}
    ${meter("Съёмочная группа", series.filter(crew).length, series.length)}
    ${meter("Страна, длительность серии, слоган", series.filter(ext).length, series.length)}
    ${bioStats ? `<h4>Персоны</h4>
    ${meter("Биографии (режиссёры, главные роли фильмов и сериалов, кто в 2+ фильмах)", bioStats.cached, bioStats.priority)}` : ""}
    <p><b>Автодогрузка включена:</b> раз в ${auto?.checkMin || 15} мин сайт смотрит остаток лимита и после его суточного сброса
      сам обновляет каталог (без отчёта) и догружает данные на остаток, оставляя ${state.quota?.reserve ?? 50} запросов для работы сайта.
      ${auto?.lastRun ? `Последний автозапуск: ${esc(auto.lastRun)}.` : "Автозапусков ещё не было."}
      ${auto?.bios?.running ? `<br><span class="note">Сейчас загружаются биографии: ${auto.bios.done} готово, осталось ${auto.bios.left}.</span>` : ""}
      ${auto?.pending ? "<br>Ждёт окончания текущего обновления." : ""}</p>
    ${list("Не найдено на Кинопоиске", is.unmatched)}
    ${list("Не обработано (кончился лимит)", is.pending)}
    ${list("Сериалы не найдены на Кинопоиске (папки)", is.unmatchedShows)}
    ${list("Сериалы не обработаны (кончился лимит)", is.pendingShows)}
    ${list("Устаревшие записи overrides.json", is.stale)}`;
}

function renderQuotaBox() {
  const box = $("#quota-box");
  if (!box) return;
  const q = state.quota;
  if (!q) return (box.innerHTML = "<h3>Лимит Кинопоиска</h3><p>Нет данных — Кинопоиск не отвечает.</p>");
  const left = Math.max(0, q.limit - q.used);
  box.innerHTML = `
    <h3>Лимит Кинопоиска</h3>
    <div class="big-num">${left}<small>осталось из ${q.limit} на сутки</small></div>
    <div class="meter"><i style="width:${(left / q.limit) * 100}%"></i></div>
    ${(q.keys || []).length > 1 ? `<p>${q.keys.map((k, i) => `Ключ ${i + 1}: осталось ${Math.max(0, k.limit - k.used)} из ${k.limit}`).join(" · ")}</p>` : ""}
    <p>Израсходовано сегодня: ${q.used}. Фоновая догрузка оставляет ${q.reserve ?? 50} запросов для сайта:
      биография персоны — 1 запрос (один раз), «Обновить» в карточке фильма — 2, сериала — 3.</p>`;
}

function renderScan() {
  const s = state.scan;
  const st = $("#scan-state");
  if (!st || !s) return;
  const what = s.report ? "Обновление и отчёт" : s.auto ? "Автоматическое обновление" : "Обновление";
  const [cls, text] = s.running ? ["run", `${what} · начато ${s.started}`]
    : s.external ? ["run", "Идёт обновление, запущенное из консоли"]
    : s.finished ? [s.code === 0 ? "ok" : "fail", s.code === 0 ? `${what} — готово · ${s.finished}` : `Ошибка (код ${s.code}) · ${s.finished}`]
    : ["", "Можно запускать"];
  st.className = `state ${cls}`;
  st.querySelector("span").textContent = text;
  $("#scan-start").disabled = $("#report-start").disabled = s.running || s.external;
  const log = $("#scan-log");
  const lines = state.scanLines || [];
  log.innerHTML = esc(lines.join("\n")) + (s.running ? '\n<span class="cur"></span>' : "");
  log.scrollTop = log.scrollHeight;
}

function renderHistory(history) {
  const box = $("#history");
  if (!box) return;
  if (!history.length) return (box.innerHTML = '<p class="note">Журнал пуст — он пополняется с каждым обновлением каталога.</p>');
  // Сериалы — по папкам: {title, folder, key, n — файлов, eps — «2 сезон: 1–7», from — откуда перенесли}.
  const show = (cls, g, share) => {
    const e = cls !== "del" && g.key && state.byKey.get(g.key);
    const what = [g.eps, `${g.n} ${plural(g.n, "файл", "файла", "файлов")}`].filter(Boolean).join(", ");
    const from = g.from?.startsWith(`${share}/`) ? g.from.slice(share.length + 1) : g.from;  // из другого источника — с его именем
    const where = from ? `<code>${esc(from)}</code> → <code>${esc(g.folder)}</code>` : `<code>${esc(g.folder)}</code>`;
    return `<li class="${cls}">${e ? `<a href="${filmHref(e)}">${esc(g.title)}</a>` : esc(g.title)} · ${esc(what)} ${where}</li>`;
  };
  box.innerHTML = history.map((h) => {
    const sa = (c) => c.seriesAdded || [], sr = (c) => c.seriesRemoved || [], sm = (c) => c.seriesMoved || [];
    const changed = (h.changes || []).filter((c) => c.added.length || c.removed.length || sa(c).length || sr(c).length || sm(c).length);
    const [date, time] = h.time.split(" ");
    const item = (cls, [title, key]) => {
      const e = cls === "add" ? state.films.find((x) => x.files.some((f) => `${f.src}/${f.rel}` === key)) : null;
      const rel = key.split("/").slice(1).join("/");
      return `<li class="${cls}">${e ? `<a href="${filmHref(e)}">${esc(title)}</a>` : esc(title)} <code>${esc(rel)}</code></li>`;
    };
    return `<div class="run">
      <div class="when"><b>${esc(date)}</b><span>${esc(time)} · запросов к API: ${h.requests}${h.auto ? " · авто" : ""}</span></div>
      <div class="what">
        ${changed.length ? changed.map((c) => `<h4>${esc(c.share)}: +${c.added.length + sa(c).length} / −${c.removed.length + sr(c).length}${sm(c).length ? ` / перенесено ${sm(c).length}` : ""}</h4>
          <ul>${c.added.map((x) => item("add", x)).join("")}${sa(c).map((g) => show("add", g, c.share)).join("")}${c.removed.map((x) => item("del", x)).join("")}${sr(c).map((g) => show("del", g, c.share)).join("")}${sm(c).map((g) => show("move", g, c.share)).join("")}</ul>`).join("")
          : `<p>Изменений нет. ${Object.entries(h.counts).map(([s, n]) => `${esc(s)}: ${n}`).join(" · ")}</p>`}
        ${h.report ? `<p>Сформирован отчёт: <code>reports/${esc(h.report)}</code></p>` : ""}
      </div></div>`;
  }).join("");
}

// Состояние обновления и лимита: раз в 30 секунд, во время обновления — каждые 1,5 секунды.
async function pollStatus() {
  clearTimeout(pollStatus.timer);
  let running = false;
  try {
    const wasRunning = state.scan?.running || state.scan?.external;
    const s = await api(`/api/status?since=${state.scanTotal}`);
    if (s.scan.started !== state.scan?.started) {
      state.scanLines = [];
      state.scanTotal = 0;
    }
    state.scanLines = [...(state.scanLines || []), ...s.scan.lines].slice(-800);
    state.scanTotal = s.scan.total;
    state.scan = s.scan;
    state.quota = s.quota;
    const autoChanged = JSON.stringify(s.auto) !== JSON.stringify(state.auto);
    state.auto = s.auto;
    if (autoChanged) renderDataBox();
    running = s.scan.running || s.scan.external;
    renderHeader();
    renderScan();
    renderQuotaBox();
    if (wasRunning && !running) {
      await loadCatalog();
      cards.clear();
      toast(s.scan.code === 0 || s.scan.external ? "Каталог обновлён" : "Обновление завершилось с ошибкой", s.scan.code > 0);
      if (location.hash === "#/updates") showUpdates();
    }
  } catch { /* сервер недоступен — попробуем позже */ }
  pollStatus.timer = setTimeout(pollStatus, running ? 1500 : state.auto?.bios?.running ? 5000 : 30000);
}

function renderHeader() {
  const q = state.quota;
  const el = $("#quota");
  if (q && !q.limit) {  // ключей API нет
    $(".quota-num", el).textContent = "нет ключа";
    $(".quota-bar i", el).style.width = "0";
    el.title = "Ключа API Кинопоиска нет — админка → «Ключи API»";
  } else if (q) {
    const left = Math.max(0, q.limit - q.used);
    $(".quota-num", el).textContent = `${left}/${q.limit}`;
    $(".quota-bar i", el).style.width = `${(left / q.limit) * 100}%`;
    el.classList.toggle("low", left <= (q.reserve ?? 50));
    el.title = `Осталось запросов к Кинопоиску: ${left} из ${q.limit} на сутки`
      + ((q.keys || []).length > 1 ? ` (${q.keys.map((k, i) => `ключ ${i + 1}: ${Math.max(0, k.limit - k.used)}`).join(", ")})` : "");
  }
  const running = state.scan?.running || state.scan?.external;
  const btn = $("#scan-btn");
  btn.classList.toggle("running", !!running);
  $("span", btn).textContent = running ? "Обновляется…" : "Обновить";
}

// ---------------------------------------------------------------- админка

const ADMIN_TABS = [["views", "Журнал просмотров"], ["machines", "Компьютеры"], ["player", "Плеер"], ["sources", "Сетевые папки"], ["keys", "Ключи API"], ["users", "Доступ снаружи"], ["access", "Вход"]];
const PLAYERS = [["classic", "Текущий"], ["mse", "Новый (MSE)"], ["pc", "Новый + прокси ПК"]];
const PERIODS = [["1", "Сегодня"], ["7", "За неделю"], ["30", "За месяц"], ["", "За всё время"]];

/** Админка (#/admin/<вкладка>): вход по логину и паролю (cookie на 30 дней), дальше — журнал просмотров и настройки
 *  из config.json. Пароль шары и ключи API сервер целиком не отдаёт — только «задан» и маску. */
async function showAdmin(tab = "views") {
  const hash = location.hash;
  let me;
  try {
    me = await api("/api/admin");
  } catch (err) {
    return openPage(`${crumbs()}<p class="err adm-gap">${esc(err.message)}</p>`, "Админка");
  }
  if (location.hash !== hash) return;  // ушли, пока ждали ответа
  if (!me.auth) return adminLogin();
  if (!ADMIN_TABS.some(([k]) => k === tab)) tab = "views";
  openPage(`
    ${crumbs()}
    <div class="marquee"><div><h1>Админка <em>Кинотеки</em></h1>
      <div class="sub">Кто, где и что смотрел, сетевые папки, ключи Кинопоиска</div></div></div>
    <nav class="tabs adm-tabs">${ADMIN_TABS.map(([k, l]) => `<a href="#/admin/${k}" class="${k === tab ? "active" : ""}">${l}</a>`).join("")}
      <span class="adm-me">${esc(me.user)}${me.outside ? '<span class="tag" title="Вне домашней сети админка открыта по учётке, с которой вошли">снаружи</span>'
        : '<button class="btn ghost small" id="adm-logout">Выйти</button>'}</span></nav>
    <div id="adm-body"><div class="loading-line">Загрузка…</div></div>`, "Админка");
  $("#adm-logout")?.addEventListener("click", async () => {
    await api("/api/admin/logout", {}).catch(() => {});
    showAdmin(tab);
  });
  const body = $("#adm-body");
  try {
    await ADMIN_VIEWS[tab](body);
  } catch (err) {
    if (err.status === 401) return showAdmin(tab);  // вход истёк
    body.innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}

function adminLogin() {
  openPage(`
    ${crumbs()}
    <div class="adm-login-wrap">
      <form class="box adm-form adm-login" id="adm-login">
        <h3>Вход <em>в админку</em></h3>
        <p>Журнал просмотров и настройки каталога</p>
        <label><span>Логин</span><input class="field" name="user" autocomplete="username" required></label>
        <label><span>Пароль</span><input class="field" name="password" type="password" autocomplete="current-password" required></label>
        <button class="btn">Войти</button>
        <p class="err" hidden></p>
      </form>
    </div>`, "Вход в админку");
  const form = $("#adm-login"), f = form.elements;
  f.user.focus();
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    admTry(form, async () => {
      await api("/api/admin/login", { user: f.user.value, password: f.password.value });
      route();
    }).then((ok) => ok || f.password.select());
  });
}

/** Действие в админке: кнопки заняты, ошибка — в .err внутри el; вход истёк — снова форма входа. true — получилось. */
async function admTry(el, fn) {
  const err = $(".err", el), btns = $$("button", el);
  if (err) err.hidden = true;
  btns.forEach((b) => (b.disabled = true));
  try {
    await fn();
    return true;
  } catch (e) {
    if (e.status === 401) {
      route();
    } else if (err) {
      err.textContent = e.message;
      err.hidden = false;
    } else {
      toast(e.message, true);
    }
    return false;
  } finally {
    btns.forEach((b) => (b.disabled = false));
  }
}

const admSecs = (a, b) => (new Date(b.replace(" ", "T")) - new Date(a.replace(" ", "T"))) / 1000;
const admSpan = (sec) => (sec < 60 ? "меньше минуты" : fmtLen(Math.round(sec / 60)));
const admDay = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("ru", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
};
const isoDaysAgo = (n) => {
  const d = new Date(Date.now() - n * 864e5);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const lines = (text) => text.split("\n").map((x) => x.trim()).filter(Boolean);

const ADMIN_VIEWS = {
  /** Журнал просмотров: по дням, свежие сверху; сверху — кто смотрит прямо сейчас. */
  async views(body) {
    const d = await api("/api/admin/views");
    const name = new Map(d.machines.map((p) => [p.id, p.name || p.id]));
    const f = { pc: store("adm.pc") || "", days: store("adm.days") ?? "30", short: store("adm.short") === "1" };
    let limit = 150;
    const what = (r) => {
      const e = state.byKey.get(r.key);
      return `${e ? `<a href="${filmHref(e)}">${esc(e._title)}</a>` : `<b>${esc(r.title)}</b>`}${r.ep ? `<span>${esc(epText(r.ep))}</span>` : ""}`;
    };
    const stop = (r) => (r.pos ? `${clock(r.pos)}${r.dur ? ` из ${clock(r.dur)}` : ""}` : "");
    const pcCell = (r) => `<span title="${esc(r.pc === r.ip ? r.ip : `${r.pc} · ${r.ip}`)}">${esc(name.get(r.pc) || r.pc)}</span>`;
    const draw = () => {
      const since = f.days ? isoDaysAgo(+f.days - 1) : "";
      const rows = d.rows.filter((r) => (!f.pc || r.pc === f.pc) && r.start >= since
        && !(f.short && r.end && admSecs(r.start, r.end) < 60));
      const live = d.rows.filter((r) => r.live);
      let day = "";
      const tr = rows.slice(0, limit).map((r) => {
        const date = r.start.slice(0, 10), head = date !== day ? `<tr class="day"><td colspan="5">${esc(admDay(date))}</td></tr>` : "";
        day = date;
        const end = r.end ? `–${r.end.slice(0, 10) === date ? r.end.slice(11, 16) : `${fmtDate(r.end.slice(0, 10)).slice(0, 5)} ${r.end.slice(11, 16)}`}` : "";
        const how = r.vlc ? '<span class="tag vlc" title="Открыт в плеере компьютера («Открыть») или скачан плейлист для VLC: сколько смотрели, не видно">плеер ПК</span>'
          : r.live ? '<span class="tag live">смотрит сейчас</span>'
          : r.end ? esc(admSpan(admSecs(r.start, r.end)))
          : '<span class="tag" title="Закрытие не дошло: вкладку закрыли без сигнала или сайт перезапускался">не закрыт</span>';
        return `${head}<tr><td class="t">${r.start.slice(11, 16)}${end}</td><td class="pc">${pcCell(r)}</td>
          <td class="what">${what(r)}</td><td class="num">${how}</td><td class="num">${stop(r)}</td></tr>`;
      }).join("");
      body.innerHTML = `
        ${live.length ? `<div class="box adm-live"><h3>Сейчас смотрят</h3><ul>${live.map((r) => `<li>${pcCell(r)} — ${what(r)}${stop(r) ? ` · ${stop(r)}` : ""}</li>`).join("")}</ul></div>` : ""}
        <div class="filters adm-filters">
          <span class="sel"><select data-k="pc" aria-label="Компьютер" class="${f.pc ? "set" : ""}">${options([["", "Все компьютеры"], ...d.machines.filter((p) => p.n).map((p) => [p.id, name.get(p.id)])], f.pc)}</select></span>
          <span class="sel"><select data-k="days" aria-label="Период" class="${f.days ? "set" : ""}">${options(PERIODS, f.days)}</select></span>
          <label class="check"><input type="checkbox" data-k="short"${f.short ? " checked" : ""}>Скрыть короче минуты</label>
          <span class="spacer"></span>
          <span class="count"><b>${rows.length}</b> ${plural(rows.length, "просмотр", "просмотра", "просмотров")}</span>
        </div>
        ${rows.length ? `<div class="table-wrap"><table class="adm-log">
          <thead><tr><th>Время</th><th>Компьютер</th><th>Что смотрели</th><th>Сколько</th><th>Остановились</th></tr></thead>
          <tbody>${tr}</tbody></table></div>
          ${rows.length > limit ? `<button class="btn ghost small more-btn" id="adm-more">Показать ещё ${Math.min(150, rows.length - limit)}</button>` : ""}`
        : `<p class="adm-gap">${d.rows.length ? "За этот период просмотров нет." : "Журнал пуст: он пополняется, когда фильм или серию открывают во встроенном плеере или в плеере компьютера."}</p>`}`;
      $$("[data-k]", body).forEach((el) => el.addEventListener("change", () => {
        const k = el.dataset.k;
        f[k] = k === "short" ? el.checked : el.value;
        store(`adm.${k}`, k === "short" ? (el.checked ? "1" : "0") : el.value);
        limit = 150;
        draw();
      }));
      $("#adm-more", body)?.addEventListener("click", () => { limit += 150; draw(); });
    };
    draw();
  },

  /** Компьютеры: свои имена (видны в журнале и в «Последнем просмотре» на карточке). */
  async machines(body) {
    const d = await api("/api/admin/views");
    body.innerHTML = `<div class="box adm-form adm-wide">
      <h3>Компьютеры</h3>
      <p>Компьютер узнаётся по имени в домашней сети (его выдаёт роутер), без имени — по IP-адресу. Своё имя видно в журнале
        и в «Последнем просмотре» на карточке; пустое — как в сети.</p>
      ${d.machines.length ? `<div class="table-wrap"><table class="adm-log adm-pcs"><thead><tr><th>Своё имя</th><th>В сети</th><th>IP</th><th>Последний просмотр</th><th>Просмотров</th></tr></thead>
        <tbody>${d.machines.map((p) => `<tr data-id="${esc(p.id)}"><td><input class="field" value="${esc(p.name)}" placeholder="${esc(p.id)}" maxlength="60" aria-label="Своё имя"></td>
          <td>${esc(p.id)}</td><td class="num">${esc(p.ip || "")}</td><td class="num">${p.last ? esc(fmtAt(p.last.slice(0, 16))) : "—"}</td><td class="num">${p.n}</td></tr>`).join("")}</tbody></table></div>`
        : "<p>Просмотров ещё не было — компьютеры появятся здесь после первого.</p>"}
      <p class="err" hidden></p>
    </div>`;
    $$("tr[data-id] input", body).forEach((input) => input.addEventListener("change", () => admTry(body, async () => {
      await api("/api/admin/machine", { id: input.closest("tr").dataset.id, name: input.value });
      state.marks = await api("/api/marks");  // «Последний просмотр» — с новым именем
      cards.clear();
      toast("Имя сохранено");
    })));
  },

  /** Встроенный плеер: текущий или новый (MSE) — по умолчанию и для отдельных компьютеров (пока новый испытывается). */
  async player(body) {
    const [s, d, me] = await Promise.all([api("/api/admin/settings"), api("/api/admin/views"), api("/api/player")]);
    const pcs = { ...s.player_pcs };
    const list = d.machines.some((p) => p.id === me.pc) ? d.machines : [{ id: me.pc, name: "", n: 0 }, ...d.machines];
    // вне домашней сети «компьютер» — учётка («<имя> · снаружи», server.py Handler.pc): плеер для неё — тут же
    for (const id of [...Object.keys(pcs), ...s.users.map((u) => `${u.name} · снаружи`)]) {
      if (!list.some((p) => p.id === id)) list.push({ id, name: "", n: 0 });
    }
    body.innerHTML = `<div class="box adm-form adm-wide" id="adm-player">
      <h3>Встроенный плеер</h3>
      <p><b>Текущий</b> — браузер сам берёт видеопоток с сервера. Работает в Chrome, Opera и Edge на компьютере; любая
        перемотка — новый поток (около секунды).</p>
      <p><b>Новый (MSE)</b> — поток скачивает сама страница и отдаёт видео браузеру кусками: перемотка внутри уже скачанного
        (до 2 минут вперёд и 20 секунд назад) — сразу; работает и на iPhone (iOS 17.1 и новее).
        Пока испытывается — лучше включать его отдельным компьютерам.</p>
      <p><b>Новый + прокси ПК</b> — как новый, но совместимое видео делает видеокарта самого компьютера: HDR → SDR и
        H.264 — в 4K, без нагрузки на сервер (HDR тогда по умолчанию идёт совместимым). На компьютер (Windows) прокси
        ставится один раз: скопировать настройку, «Пуск» → <kbd>PowerShell</kbd> → вставить и нажать <kbd>Enter</kbd>.
        Скачаются Python и ffmpeg (~200 МБ), в конце — зелёное «Готово» с найденными кодером и переводом HDR. Прокси —
        значок в трее (жёлтый — готов, зелёный — идёт поток; в меню — состояние, «О программе» с проверками видеокарты,
        запуск при входе в Windows — по умолчанию выключен) и ярлык «Кинотека прокси» в меню «Пуск». Повторная вставка —
        обновление прокси. Прокси не запущен — совместимое видео, как раньше, с сервера.</p>
      <div class="row"><button class="btn small" type="button" id="adm-pc-copy" disabled>${ICON.copy}<span>Копировать настройку</span></button>
        <a href="/static/kinoteka-proxy-setup.txt" target="_blank">Что будет вставлено</a></div>
      <label><span>По умолчанию</span><span class="sel"><select data-pc="">${options(PLAYERS, s.player)}</select></span></label>
      <div class="table-wrap"><table class="adm-log adm-pcs"><thead><tr><th>Компьютер</th><th>IP</th><th>Плеер</th></tr></thead>
        <tbody>${list.map((p) => `<tr><td>${esc(p.name || p.id)}${p.id === me.pc ? ' <span class="tag">это устройство</span>' : ""}</td>
          <td class="num">${esc(p.ip || "")}</td><td><span class="sel"><select data-pc="${esc(p.id)}" aria-label="Плеер">${options([["", "По умолчанию"], ...PLAYERS], pcs[p.id] || "")}</select></span></td></tr>`).join("")}</tbody></table></div>
      <p class="err" hidden></p>
      <p class="adm-hint">Применяется при следующем открытии плеера. Какой плеер играет, видно в плеере под названием
        («новый плеер (MSE)», на iPhone — «(MMS)»; «+ прокси ПК» или почему прокси не найден). Если браузер нового не умеет,
        играет текущий.</p>
    </div>`;
    const box = $("#adm-player", body), copy = $("#adm-pc-copy", box);
    let setup = null;
    fetch("/static/kinoteka-proxy-setup.txt").then((r) => (r.ok ? r.text() : Promise.reject())).then((t) => {
      // По адресу страницы — https: прокси с 3-й версии проверяет сертификат (корни Let's Encrypt зашиты в него), его
      // ffmpeg читает файл по той же схеме. Прежние прокси (--server http://…) работают через Caddy :80.
      setup = t.replaceAll("%SITE%", location.origin);
      copy.disabled = false;
    }, () => ($("span", copy).textContent = "Не загрузилось — обновите страницу"));
    copy.addEventListener("click", () => {  // текст уже загружен: копирование — прямо в нажатии (иначе браузер не даст)
      copyText(setup).then(() => ($("span", copy).textContent = "Скопировано"), () => toast("Не удалось скопировать", true));
    });
    box.addEventListener("change", (ev) => {
      const pc = ev.target.dataset.pc;
      if (pc === undefined) return;
      if (pc) {
        if (ev.target.value) pcs[pc] = ev.target.value;
        else delete pcs[pc];
      }
      admTry(box, async () => {
        await api("/api/admin/player", { default: $('select[data-pc=""]', box).value, pcs });
        toast("Сохранено");
      });
    });
  },

  /** Сервер, учётная запись шары, сетевые папки (порядок — порядок таблиц в отчёте), исключения, папки сериалов. */
  async sources(body) {
    const s = await api("/api/admin/settings");
    const src = s.sources.map((x) => ({ ...x }));
    body.innerHTML = `<form class="box adm-form adm-wide" id="adm-src">
      <h3>Сервер и учётная запись</h3>
      <label><span>Сервер</span><input class="field" name="server" value="${esc(s.server)}" required spellcheck="false"></label>
      <label><span>Пользователь</span><input class="field" name="username" value="${esc(s.username)}" autocomplete="off" required spellcheck="false"></label>
      <label><span>Пароль</span><span class="pw"><input class="field" name="password" type="password" autocomplete="new-password"
        placeholder="${s.hasPassword ? "сохранён — пустое поле его не меняет" : "не задан"}"><button type="button" class="ib" id="adm-eye" title="Показать">${ICON.eye}</button></span></label>
      <h4>Сетевые папки</h4>
      <p>Порядок — порядок таблиц в отчёте. Выключенная папка не сканируется: её фильмы уйдут из каталога при следующем обновлении.</p>
      <div class="adm-shares" id="adm-shares"></div>
      <button type="button" class="btn ghost small" id="adm-add-share">+ Добавить папку</button>
      <h4>Не сканировать</h4>
      <p>Папки с этими именами пропускаются в любом месте шар — по одной в строке.</p>
      <textarea class="field" name="exclude" rows="3" spellcheck="false">${esc(s.exclude.join("\n"))}</textarea>
      <h4>Папки сериалов</h4>
      <p>Каждая папка внутри — сериал или его сезон.</p>
      <textarea class="field" name="series_dirs" rows="2" spellcheck="false">${esc(s.series_dirs.join("\n"))}</textarea>
      <div class="row">
        <button class="btn">Сохранить</button>
        <button type="button" class="btn ghost" id="adm-check" title="Подключиться к каждой папке с этими сервером, пользователем и паролем">Проверить доступ</button>
        <p class="err" hidden></p>
      </div>
      <div id="adm-check-out"></div>
      <p class="adm-hint">Учётная запись применяется сразу (идущие просмотры не прерываются), папки и исключения — при следующем
        обновлении каталога.</p>
    </form>`;
    const form = $("#adm-src", body), f = form.elements;
    const drawShares = () => {
      $("#adm-shares", form).innerHTML = src.map((x, i) => `<div class="adm-share${x.enabled ? "" : " off"}" data-i="${i}">
        <input type="checkbox" data-a="on" title="Сканировать"${x.enabled ? " checked" : ""}>
        <span class="unc">\\\\${esc(f.server.value)}\\</span>
        <input class="field" data-a="name" value="${esc(x.share)}" placeholder="Имя шары" spellcheck="false" aria-label="Имя шары">
        <span class="cnt">${x.count != null ? `в каталоге ${x.count}` : "новая"}</span>
        <button type="button" class="ib" data-a="up" title="Выше"${i ? "" : " disabled"}>${ICON.up}</button>
        <button type="button" class="ib" data-a="down" title="Ниже"${i < src.length - 1 ? "" : " disabled"}>${ICON.down}</button>
        <button type="button" class="ib" data-a="del" title="Убрать"${src.length > 1 ? "" : " disabled"}>${ICON.x}</button>
      </div>`).join("");
    };
    drawShares();
    f.server.addEventListener("input", () => $$(".unc", form).forEach((el) => (el.textContent = `\\\\${f.server.value}\\`)));
    $("#adm-shares", form).addEventListener("input", (ev) => {
      const i = +ev.target.closest("[data-i]").dataset.i;
      if (ev.target.dataset.a === "name") src[i].share = ev.target.value;
      if (ev.target.dataset.a === "on") {
        src[i].enabled = ev.target.checked;
        ev.target.parentElement.classList.toggle("off", !ev.target.checked);
      }
    });
    $("#adm-shares", form).addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-a]");
      if (!b) return;
      const i = +b.closest("[data-i]").dataset.i, j = b.dataset.a === "up" ? i - 1 : i + 1;
      if (b.dataset.a === "del") src.splice(i, 1);
      else [src[i], src[j]] = [src[j], src[i]];
      drawShares();
    });
    $("#adm-add-share", form).addEventListener("click", () => {
      src.push({ share: "", enabled: true, count: null });
      drawShares();
      $$('[data-a="name"]', form).at(-1).focus();
    });
    $("#adm-eye", form).addEventListener("click", () => (f.password.type = f.password.type === "password" ? "text" : "password"));
    const creds = () => ({ server: f.server.value.trim(), username: f.username.value.trim(), password: f.password.value });
    $("#adm-check", form).addEventListener("click", () => {
      const out = $("#adm-check-out", form);
      out.innerHTML = '<div class="loading-line">Подключаюсь…</div>';
      admTry(form, async () => {
        const r = await api("/api/admin/check", { ...creds(), shares: src.map((x) => x.share.trim()).filter(Boolean) });
        const unc = (share) => `\\\\${esc(creds().server)}\\${esc(share)}`;
        out.innerHTML = r.error ? `<ul class="adm-checks"><li class="bad">${esc(creds().server)}: ${esc(r.error)}</li></ul>`
          : `<ul class="adm-checks">${r.shares.map((x) => `<li class="${x.ok ? "ok" : "bad"}"><code>${unc(x.share)}</code> — ${x.ok
            ? `доступна, в корне ${x.n} ${plural(x.n, "элемент", "элемента", "элементов")}` : esc(x.error)}</li>`).join("")}</ul>`;
      }).then((ok) => ok || (out.innerHTML = ""));
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const lost = s.sources.filter((o) => o.enabled && o.count && !src.some((x) => x.enabled && x.share.trim() === o.share));
      if (lost.length && !confirm(`${lost.map((o) => o.share).join(", ")} — не сканировать? Их фильмы уйдут из каталога при следующем обновлении.`)) return;
      admTry(form, async () => {
        await api("/api/admin/sources", { ...creds(), sources: src.map((x) => ({ share: x.share.trim(), enabled: x.enabled })),
          exclude: lines(f.exclude.value), series_dirs: lines(f.series_dirs.value) });
        toast("Настройки сохранены");
        await ADMIN_VIEWS.sources(body);
      });
    });
  },

  /** Ключи Kinopoisk API Unofficial: добавить, заменить, удалить; лимит на ключ и запас для сайта. */
  async keys(body, s) {
    s ||= await api("/api/admin/settings");
    body.innerHTML = `<div class="box adm-form adm-wide" id="adm-keys">
      <h3>Ключи Kinopoisk API Unofficial</h3>
      <p>Запрос идёт с ключа, у которого больше остаток. Новый ключ проверяется бесплатным запросом к Кинопоиску.</p>
      <div class="table-wrap"><table class="adm-log"><thead><tr><th>№</th><th>Ключ</th><th>Сегодня</th><th></th></tr></thead><tbody>
      ${s.keys.map((k, i) => `<tr data-i="${i}"><td class="num">${i + 1}</td><td class="key"><code>${esc(k.mask)}</code></td>
        <td class="use">${k.limit ? `<div class="meter"><i style="width:${Math.min(100, (k.used / k.limit) * 100)}%"></i></div>
          <small>израсходовано ${k.used} из ${k.limit}</small>` : '<small>нет данных</small>'}</td>
        <td class="ops"><button class="btn ghost small" data-a="set">Заменить</button>
          <button class="btn ghost small" data-a="del"${s.keys.length > 1 ? "" : ' disabled title="Без ключа каталог не обновится"'}>Удалить</button></td></tr>`).join("")}
      </tbody></table></div>
      <form class="row" id="adm-key-add"><input class="field" name="key" placeholder="Новый ключ" autocomplete="off" spellcheck="false" required>
        <button class="btn">Добавить</button></form>
      <p class="err" hidden></p>
    </div>
    <form class="box adm-form adm-wide" id="adm-limits">
      <h3>Лимиты</h3>
      <label><span>Запросов на ключ в сутки</span><input class="field" name="daily_limit" type="number" min="1" value="${s.daily_limit}" required></label>
      <label><span>Запас для сайта</span><input class="field" name="site_reserve" type="number" min="0" value="${s.site_reserve}" required></label>
      <p class="adm-hint">Фоновая догрузка оставляет этот запас (всего по ключам) для сайта: биографии персон, «Обновить» в карточке.</p>
      <div class="row"><button class="btn">Сохранить</button><p class="err" hidden></p></div>
    </form>`;
    const box = $("#adm-keys", body);
    const send = (el, req) => admTry(el, async () => {
      const r = await api("/api/admin/keys", req);
      toast("Сохранено");
      pollStatus();  // остаток лимита в шапке — по новым ключам
      await ADMIN_VIEWS.keys(body, r);
    });
    box.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-a]");
      if (!b) return;
      const i = +b.closest("tr").dataset.i;
      if (b.dataset.a === "del") {
        if (confirm(`Удалить ключ ${s.keys[i].mask}?`)) send(box, { action: "delete", index: i });
        return;
      }
      const cell = b.closest("tr").querySelector(".key");  // «Заменить» — поле на месте маски
      cell.innerHTML = `<form class="row adm-inline"><input class="field" placeholder="Новый ключ вместо ${esc(s.keys[i].mask)}" autocomplete="off" spellcheck="false" required>
        <button class="btn small">Сохранить</button><button type="button" class="btn ghost small">Отмена</button></form>`;
      const form = $("form", cell);
      $("input", form).focus();
      $('button[type="button"]', form).addEventListener("click", () => ADMIN_VIEWS.keys(body, s));
      form.addEventListener("submit", (e2) => {
        e2.preventDefault();
        send(box, { action: "set", index: i, key: $("input", form).value.trim() });
      });
    });
    $("#adm-key-add", box).addEventListener("submit", (ev) => {
      ev.preventDefault();
      send(box, { action: "add", key: ev.target.elements.key.value.trim() });
    });
    const lim = $("#adm-limits", body);
    lim.addEventListener("submit", (ev) => {
      ev.preventDefault();
      send(lim, { action: "limits", daily_limit: +lim.elements.daily_limit.value, site_reserve: +lim.elements.site_reserve.value });
    });
  },

  /** Учётки для входа вне домашней сети и журнал входов. */
  async users(body) {
    const [s, lg] = await Promise.all([api("/api/admin/settings"), api("/api/admin/logins")]);
    const when = (r) => (r ? `${esc(r.t.slice(0, 16))} <span class="adm-dim">${esc(r.ip)}</span>` : '<span class="adm-dim">не входил</span>');
    body.innerHTML = `<div class="box adm-form adm-wide" id="adm-users">
      <h3>Доступ снаружи</h3>
      <p>Из домашней сети сайт открывается без входа, как раньше. Из интернета — только по учётной записи: имя и пароль
        спрашиваются один раз на устройстве, вход помнится 90 дней. С флагом <b>«Админка»</b> учётка открывает снаружи и
        админку — без пароля админки. Плеер для просмотра снаружи — на вкладке «Плеер», строка «<i>имя</i> · снаружи».</p>
      <p>Без флага <b>«Своя история»</b> учётка видит общую историю — позиции, «Начатые», «Просмотрено», избранное —
        как дома, и пишет в неё. С флагом — у неё своя, сначала пустая: видит только то, что смотрела сама, и своё
        избранное, а всё, что она смотрит, дома тоже видно — в общей истории («<i>имя</i> · снаружи»). Её «Не смотрел» и
        снятые отметки серий общую историю не трогают. Флаг сняли — своя история хранится, вернули — снова она.</p>
      <div class="table-wrap"><table class="adm-log adm-users"><thead><tr><th>Имя</th><th>Админка</th><th>Своя история</th><th>Последний вход</th><th></th></tr></thead>
        <tbody>${s.users.map((u) => `<tr data-name="${esc(u.name)}"><td>${esc(u.name)}</td>
          <td><input type="checkbox" data-a="admin" aria-label="Админка снаружи"${u.admin ? " checked" : ""}></td>
          <td><input type="checkbox" data-a="own_history" aria-label="Отдельная история просмотра"${u.own_history ? " checked" : ""}></td>
          <td class="num">${when(lg.last[u.name])}</td>
          <td class="adm-acts"><button class="btn ghost small" type="button" data-a="pw">Пароль</button>
            <button class="btn ghost small" type="button" data-a="logout" title="Сбросить вход на всех устройствах этой учётки">Выйти везде</button>
            <button class="btn ghost small" type="button" data-a="delete">Удалить</button></td></tr>`).join("")
          || '<tr><td colspan="5" class="adm-dim">Учёток пока нет — снаружи никто не войдёт</td></tr>'}</tbody></table></div>
      <h4>Новая учётка</h4>
      <form class="row" id="adm-user-new">
        <input class="field" name="name" placeholder="Имя" autocomplete="off" maxlength="40" required>
        <input class="field" name="password" type="password" placeholder="Пароль — от 8 символов" autocomplete="new-password" minlength="8" required>
        <label class="check"><input type="checkbox" name="admin">Админка</label>
        <label class="check" title="Отдельная история просмотра"><input type="checkbox" name="own_history">Своя история</label>
        <button class="btn">Добавить</button>
      </form>
      <p class="err" hidden></p>
      <h4>Журнал входов</h4>
      ${lg.rows.length ? `<div class="table-wrap"><table class="adm-log"><thead><tr><th>Когда</th><th>Имя</th><th>Адрес</th><th></th></tr></thead>
        <tbody>${lg.rows.map((r) => `<tr><td class="num">${esc(r.t)}</td><td>${esc(r.user)}</td><td class="num">${esc(r.ip)}</td>
          <td>${r.ok ? '<span class="tag ok">вошёл</span>' : '<span class="tag bad">неверный пароль</span>'}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="adm-dim">Входов снаружи ещё не было.</p>'}
      <p class="adm-hint">Неверный пароль — ответ через секунду; после 10 ошибок с одного адреса или 20 в одну учётку за
        15 минут вход с них приостанавливается на 15 минут.</p>
    </div>`;
    const box = $("#adm-users", body);
    const save = (req, done) => admTry(box, async () => {
      await api("/api/admin/users", req);
      toast(done);
      await ADMIN_VIEWS.users(body);
    });
    const form = $("#adm-user-new", box), f = form.elements;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (s.users.some((u) => u.name === f.name.value.trim())) return toast("Такая учётка уже есть — смените ей пароль в таблице", true);
      save({ action: "save", name: f.name.value.trim(), password: f.password.value, admin: f.admin.checked,
        own_history: f.own_history.checked }, "Учётка добавлена");
    });
    box.addEventListener("change", (ev) => {
      const flag = ev.target.dataset.a;
      if (flag !== "admin" && flag !== "own_history") return;
      save({ action: "save", name: ev.target.closest("tr").dataset.name, [flag]: ev.target.checked }, "Сохранено");
    });
    box.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-a]");
      if (!b) return;
      const tr = b.closest("tr"), name = tr.dataset.name;
      const own = s.users.find((u) => u.name === name)?.own_history;
      if (b.dataset.a === "delete" && confirm(`Удалить учётку «${name}»? Снаружи по ней больше не войти${own ? ", её своя история просмотра удалится (в общей истории её просмотры останутся)" : ""}.`)) {
        save({ action: "delete", name }, "Учётка удалена");
      } else if (b.dataset.a === "logout" && confirm(`Сбросить вход «${name}» на всех устройствах? Пароль останется прежним.`)) {
        save({ action: "logout", name }, "Вход сброшен");
      } else if (b.dataset.a === "pw") {  // новый пароль — прямо в строке
        const cell = b.closest("td");
        cell.innerHTML = `<form class="adm-pw-row"><input class="field" name="password" type="password" placeholder="Новый пароль"
          autocomplete="new-password" minlength="8" required><button class="btn small">Сохранить</button>
          <button class="btn ghost small" type="button" data-a="cancel">Отмена</button></form>`;
        const pf = $("form", cell);
        pf.elements.password.focus();
        $('[data-a="cancel"]', pf).addEventListener("click", () => ADMIN_VIEWS.users(body));
        pf.addEventListener("submit", (e2) => {
          e2.preventDefault();
          save({ action: "save", name, password: pf.elements.password.value }, "Пароль сменён — прежние входы сброшены");
        });
      }
    });
  },

  /** Логин и пароль админки. */
  async access(body) {
    const s = await api("/api/admin/settings");
    body.innerHTML = `<form class="box adm-form adm-wide" id="adm-pass">
      <h3>Логин и пароль</h3>
      ${s.defaultPassword ? '<p class="note">Сейчас вход по паролю по умолчанию — смените его.</p>' : ""}
      <label><span>Логин</span><input class="field" name="user" value="${esc(s.user)}" autocomplete="username" required></label>
      <label><span>Текущий пароль</span><input class="field" name="old" type="password" autocomplete="current-password" required></label>
      <label><span>Новый пароль</span><input class="field" name="new" type="password" autocomplete="new-password" minlength="4" required></label>
      <label><span>Ещё раз</span><input class="field" name="again" type="password" autocomplete="new-password" required></label>
      <div class="row"><button class="btn">Сменить</button><p class="err" hidden></p></div>
      <p class="adm-hint">После смены вход на других компьютерах сбрасывается.</p>
    </form>`;
    const form = $("#adm-pass", body), f = form.elements;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      admTry(form, async () => {
        if (f.new.value !== f.again.value) throw new Error("Новый пароль и повтор не совпадают");
        await api("/api/admin/password", { user: f.user.value.trim(), old: f.old.value, new: f.new.value });
        toast("Пароль сменён");
        await showAdmin("access");
      });
    });
  },
};

// ---------------------------------------------------------------- мастер первой настройки

/** Новая установка (каталога ещё нет — /api/catalog с empty): пароль админки, сетевые папки, ключ Кинопоиска и первое
 *  обновление. Те же запросы, что в админке; пока пароль admin / admin не сменён, в админку входит сам. */
const SETUP_STEPS = [["password", "Пароль"], ["sources", "Сетевые папки"], ["key", "Кинопоиск"], ["start", "Каталог"]];

async function showSetup(step) {
  const hash = location.hash;
  let me, s;
  try {
    me = await api("/api/admin");
    if (!me.auth && !me.outside) me = await api("/api/admin/login", { user: "admin", password: "admin" }).catch(() => me);
    if (me.auth) s = await api("/api/admin/settings");
  } catch (err) {
    return openPage(`${crumbs()}<p class="err adm-gap">${esc(err.message)}</p>`, "Настройка");
  }
  if (location.hash !== hash) return;  // ушли, пока ждали ответа
  if (!me.auth) return adminLogin();   // пароль уже свой (или задан при установке) — обычный вход, потом сюда же
  const done = { password: !s.defaultPassword, sources: !!(s.server && s.sources.length), key: s.keys.length > 0 };
  if (!SETUP_STEPS.some(([k]) => k === step)) step = SETUP_STEPS.find(([k]) => !done[k])?.[0] || "start";
  const n = SETUP_STEPS.findIndex(([k]) => k === step);
  const next = `#/setup/${SETUP_STEPS[n + 1]?.[0] || "start"}`;
  openPage(`
    ${crumbs()}
    <div class="marquee"><div><h1>Настройка <em>Кинотеки</em></h1>
      <div class="sub">Четыре шага — и каталог начнёт собираться. Потом всё это меняется в админке (шестерёнка вверху)</div></div></div>
    <ol class="setup-steps">${SETUP_STEPS.map(([k, l], i) => `<li class="${k === step ? "cur" : done[k] ? "done" : ""}">
      <a href="#/setup/${k}"><b>${k !== step && done[k] ? "✓" : i + 1}</b><span>${l}</span></a></li>`).join("")}</ol>
    <div id="setup-body"></div>`, "Настройка");
  const body = $("#setup-body");
  const go = () => { location.hash = next; };
  const skip = (label = "Пропустить") => `<a class="btn ghost" href="${next}">${label}</a>`;

  if (step === "password") {
    body.innerHTML = done.password
      ? `<div class="box adm-form setup-box"><h3>Пароль админки</h3>
          <ul class="adm-checks"><li class="ok">Свой пароль уже задан — сменить его можно в админке → «Вход»</li></ul>
          <div class="row"><a class="btn" href="${next}">Дальше</a></div></div>`
      : `<form class="box adm-form setup-box">
          <h3>Пароль админки</h3>
          <p>Сейчас в админку входят по <b>admin / admin</b> — так может любой в домашней сети. А в админке — пароль
            сетевой папки и ключи, поэтому лучше задать свой.</p>
          <label><span>Логин</span><input class="field" name="user" value="${esc(s.user)}" autocomplete="username" required></label>
          <label><span>Новый пароль</span><input class="field" name="new" type="password" autocomplete="new-password" minlength="4" required></label>
          <label><span>Ещё раз</span><input class="field" name="again" type="password" autocomplete="new-password" required></label>
          <div class="row"><button class="btn">Сохранить и дальше</button>${skip("Оставить admin / admin")}<p class="err" hidden></p></div>
        </form>`;
    const form = $("form", body);
    form?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const f = form.elements;
      admTry(form, async () => {
        if (f.new.value !== f.again.value) throw new Error("Новый пароль и повтор не совпадают");
        await api("/api/admin/password", { user: f.user.value.trim(), old: "admin", new: f.new.value });
        toast("Пароль сохранён");
        go();
      });
    });
    form?.elements.new.focus();
  }

  if (step === "sources") {
    body.innerHTML = `<form class="box adm-form setup-box">
      <h3>Где лежат фильмы</h3>
      <p>Кинотека читает видео с сетевых папок (SMB): NAS, общая папка Windows, диск у роутера. Файлы не копируются и не
        меняются — только читаются.</p>
      <label><span>Сервер</span><input class="field" name="server" value="${esc(s.server)}" placeholder="IP-адрес или имя, например 192.168.1.10" required spellcheck="false"></label>
      <label><span>Пользователь</span><input class="field" name="username" value="${esc(s.username)}" autocomplete="off" required spellcheck="false"></label>
      <label><span>Пароль</span><span class="pw"><input class="field" name="password" type="password" autocomplete="new-password"
        placeholder="${s.hasPassword ? "сохранён — пустое поле его не меняет" : ""}"><button type="button" class="ib" data-eye title="Показать">${ICON.eye}</button></span></label>
      <label><span>Сетевые папки</span><input class="field" name="shares" value="${esc(s.sources.map((x) => x.share).join(", "))}"
        placeholder="Movie, Video" required spellcheck="false"></label>
      <label><span>Папки сериалов <small class="adm-dim">необязательно</small></span><input class="field" name="series"
        value="${esc(s.series_dirs.join(", "))}" placeholder="Сериалы" spellcheck="false"></label>
      <p class="adm-hint">Сетевые папки — имена шар через запятую: для <code>\\\\NAS\\Movie</code> — <b>Movie</b>. Папки сериалов —
        папки внутри шар, где каждая папка — сериал или его сезон; сериалы находятся и без них, по номерам серий в именах файлов.</p>
      <div class="row"><button class="btn">Проверить и дальше</button><p class="err" hidden></p></div>
      <div class="setup-out"></div>
    </form>`;
    const form = $("form", body), f = form.elements, out = $(".setup-out", form);
    const list = (v) => [...new Set(v.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean))];
    // Шара — и из полного пути: «\\NAS\Movie\Фильмы» → Movie (сервер из пути — в поле «Сервер», если оно пустое)
    const share = (x) => {
      const parts = x.split(/[\\/]+/).filter(Boolean);
      if (parts.length > 1 && /^[\\/]{2}/.test(x)) {
        if (!f.server.value.trim()) f.server.value = parts[0];
        return parts[1];
      }
      return parts[0];
    };
    $("[data-eye]", form).addEventListener("click", () => (f.password.type = f.password.type === "password" ? "text" : "password"));
    f.shares.addEventListener("change", () => list(f.shares.value).forEach(share));  // вставили путь — сервер из него
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const shares = [...new Set(list(f.shares.value).map(share))];  // до creds: сервер мог прийти из пути
      const creds = { server: f.server.value.trim().replace(/^[\\/]+/, ""), username: f.username.value.trim(), password: f.password.value };
      out.innerHTML = '<div class="loading-line">Подключаюсь…</div>';
      admTry(form, async () => {
        const r = await api("/api/admin/check", { ...creds, shares });
        const unc = (share) => `\\\\${esc(creds.server)}\\${esc(share)}`;
        out.innerHTML = r.error ? `<ul class="adm-checks"><li class="bad">${esc(creds.server)}: ${esc(r.error)}</li></ul>`
          : `<ul class="adm-checks">${r.shares.map((x) => `<li class="${x.ok ? "ok" : "bad"}"><code>${unc(x.share)}</code> — ${x.ok
            ? `доступна, в корне ${x.n} ${plural(x.n, "элемент", "элемента", "элементов")}` : esc(x.error)}</li>`).join("")}</ul>`;
        if (r.error || r.shares.some((x) => !x.ok)) return;
        await api("/api/admin/sources", { ...creds, sources: shares.map((share) => ({ share, enabled: true })),
          exclude: s.exclude, series_dirs: list(f.series.value) });
        toast("Сетевые папки сохранены");
        go();
      }).then((ok) => ok || (out.innerHTML = ""));
    });
    (done.sources ? f.password : f.server).focus();
  }

  if (step === "key") {
    body.innerHTML = done.key
      ? `<div class="box adm-form setup-box"><h3>Ключ Кинопоиска</h3>
          <ul class="adm-checks"><li class="ok">Ключ есть: <code>${esc(s.keys[0].mask)}</code>${s.keys.length > 1 ? ` и ещё ${s.keys.length - 1}` : ""}</li></ul>
          <div class="row"><a class="btn" href="${next}">Дальше</a></div></div>`
      : `<form class="box adm-form setup-box">
          <h3>Ключ Кинопоиска</h3>
          <p>По ключу Kinopoisk API Unofficial подтягиваются постеры, описания, рейтинги и актёры. Ключ бесплатный:
            зарегистрируйтесь на <a href="https://kinopoiskapiunofficial.tech" target="_blank" rel="noopener">kinopoiskapiunofficial.tech</a>
            — он будет в профиле.</p>
          <label><span>Ключ</span><input class="field" name="key" autocomplete="off" spellcheck="false" required></label>
          <div class="row"><button class="btn">Проверить и дальше</button>${skip()}<p class="err" hidden></p></div>
          <p class="adm-hint">Бесплатно — 500 запросов в сутки: большая коллекция догружается несколько дней, сама. Без ключа
            каталог соберётся из имён файлов, без постеров и описаний; ключ можно добавить потом — админка → «Ключи API».</p>
        </form>`;
    const form = $("form", body);
    form?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      admTry(form, async () => {
        await api("/api/admin/keys", { action: "add", key: form.elements.key.value.trim() });
        toast("Ключ сохранён");
        pollStatus();  // остаток лимита в шапке
        go();
      });
    });
    form?.elements.key.focus();
  }

  if (step === "start") {
    const running = state.scan?.running || state.scan?.external;
    const shares = s.sources.filter((x) => x.enabled).map((x) => `<code>\\\\${esc(s.server)}\\${esc(x.share)}</code>`).join(", ");
    body.innerHTML = `<div class="box adm-form setup-box">
      <h3>${running ? "Каталог собирается" : "Собрать каталог"}</h3>
      <ul class="adm-checks">
        <li class="${done.password ? "ok" : "warn"}">Пароль админки — ${done.password ? "свой" : "по умолчанию, admin / admin"}</li>
        <li class="${done.sources ? "ok" : "bad"}">Сетевые папки — ${done.sources ? shares : 'не заданы: <a href="#/setup/sources">задать</a>'}</li>
        <li class="${done.key ? "ok" : "warn"}">Ключ Кинопоиска — ${done.key ? "есть" : "нет: каталог будет без постеров и описаний"}</li>
      </ul>
      <p>Первое обновление обходит сетевые папки и ищет каждый фильм на Кинопоиске — от нескольких минут до часа на большую
        коллекцию. Ход виден на странице обновления, каталог появится в конце.</p>
      <div class="row">${running ? '<a class="btn" href="#/updates">Смотреть ход обновления</a>'
        : `<button class="btn" data-start${done.sources ? "" : " disabled"}>Собрать каталог</button>`}</div>
      <p class="adm-hint">Потом, в админке: учётки для входа вне дома — «Доступ снаружи», встроенный плеер — «Плеер»,
        исключения из сканирования — «Сетевые папки».</p>
    </div>`;
    $("[data-start]", body)?.addEventListener("click", () => startScan());
  }
}

// ---------------------------------------------------------------- обложка и фото в полном размере

/** Обложка на странице фильма (сериала) и фото на странице персоны — кнопка: клик открывает оригинал (openFull). */
const posterBig = (src, kind, id) => src && `<button class="poster-big${kind === "person" ? " portrait" : ""}" data-full="/full/${kind}/${id}.jpg" title="Открыть в полном размере"><img src="${src}" alt=""></button>`;

/** Просьба пользователя 29.12: картинка поверх страницы — сразу та, что на странице (360px), затем вместо неё оригинал
 *  с Кинопоиска. Он крупнее окна — клик переключает «по окну» / 1:1. Закрыть — клик мимо, Esc, «Назад». */
function openFull(btn) {
  const d = document.createElement("dialog"), full = new Image();
  d.className = "fullimg";
  d.innerHTML = `<img src="${esc($("img", btn).src)}" alt=""><p>Загружаю оригинал…</p>`;
  full.onload = () => {
    $("img", d).replaceWith(full);
    $("p", d).remove();
    d.classList.toggle("zoomable", full.naturalWidth > full.clientWidth);
  };
  full.onerror = () => ($("p", d).textContent = "Кинопоиск не отдал картинку в полном размере");
  full.src = btn.dataset.full;
  d.addEventListener("click", (ev) => {
    if (ev.target !== full || !d.classList.contains("zoomable")) return d.close();
    const r = full.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
    if (d.classList.toggle("actual")) d.scrollTo(full.offsetWidth * x - d.clientWidth / 2, full.offsetHeight * y - d.clientHeight / 2);
  });
  d.addEventListener("close", () => d.remove());
  document.body.append(d);
  d.showModal();
}
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest?.("[data-full]");
  if (btn && $("img", btn).src !== NO_PHOTO) openFull(btn);
});

// ---------------------------------------------------------------- маршруты и общие обработчики

function route() {
  $("dialog.fullimg")?.close();
  const h = location.hash || "#/";
  const [path, query] = h.slice(1).split("?");
  $("#admin-btn").classList.toggle("active", path.startsWith("/admin"));
  if (!state.cat) return;
  const v = enterVisit(), y = v.y;
  if (path === "/" || path === "") return showCatalog(new URLSearchParams(query || ""));
  const drawn = showPage(path);  // персона, админка — после ответа сервера
  if (y) Promise.resolve(drawn).then(() => visit === v && window.scrollTo(0, y));
}

function showPage(path) {
  let m;
  if ((m = /^\/film\/(.+)$/.exec(path))) return showFilm(decodeURIComponent(m[1]));
  if ((m = /^\/series\/(.+)$/.exec(path))) return showSeries(decodeURIComponent(m[1]));
  if ((m = /^\/person\/(\d+)$/.exec(path))) return showPerson(+m[1]);
  if (path === "/updates") return showUpdates();
  if ((m = /^\/admin(?:\/(\w+))?$/.exec(path))) return showAdmin(m[1]);
  if ((m = /^\/setup(?:\/(\w+))?$/.exec(path))) return showSetup(m[1]);
  location.hash = "#/";
}

let searchTimer;
$("#q").addEventListener("input", (ev) => {
  state.filter.q = ev.target.value;
  if (!catalogView.hidden) {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { window.scrollTo(0, 0); applyFilters(); }, 90);
  } else {
    state.catalogScroll = 0;
    writeFilter();
    location.hash = state.catalogHash;
  }
});
$("#q").addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") {
    ev.target.value = "";
    ev.target.dispatchEvent(new Event("input"));
    ev.target.blur();
  }
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName)) {
    ev.preventDefault();
    $("#q").focus();
  }
});
$("#random").addEventListener("click", () => {
  const pool = state.shown.length ? state.shown : state.films;
  const e = pool[Math.floor(Math.random() * pool.length)];
  if (e) location.hash = filmHref(e);
});

// Постеры проявляются по загрузке, битые фото персон заменяются силуэтом (load/error не всплывают — ловим на захвате).
document.addEventListener("load", (ev) => {
  if (ev.target.tagName === "IMG") ev.target.classList.add("loaded");
}, true);
document.addEventListener("error", (ev) => {
  const img = ev.target;
  if (img.tagName === "IMG" && img.src !== NO_PHOTO && img.src.includes("/photos/")) img.src = NO_PHOTO;
}, true);

// «Открыть» (ссылка kinoteka:): плеер открылся — окно браузера теряет фокус; тогда — в журнал просмотров (событие vlc,
// как у плейлиста: его пишет /play/<key>.m3u?f=<файл>). Не потеряло за 5 с — на компьютере нет обработчика (Chrome
// такую ссылку молча пропускает) — подсказка, как его поставить.
document.addEventListener("click", (ev) => {
  const a = ev.target.closest?.("a[data-open]");
  if (!a) return;
  const log = `/play/${encodeURIComponent(a.dataset.open)}.m3u?f=${a.getAttribute("href").slice("kinoteka:".length)}`;
  let left = false;
  const onBlur = () => { left = true; fetch(log).catch(() => {}); };
  window.addEventListener("blur", onBlur, { once: true });
  setTimeout(() => {
    window.removeEventListener("blur", onBlur);
    if (!left) openHelp();
  }, 5000);
});

/** Подсказка-окошко с настройкой для окна PowerShell (openHelp, pcHelp): html — текст с кнопкой [data-c], она копирует
 *  текст url (fill — подстановка адреса). parent — куда: плеер во весь экран показывает только своё содержимое. */
function setupHelp(html, url, fill, parent = document.body) {
  $(".open-help")?.remove();
  let setup = null;
  const n = Object.assign(document.createElement("div"), { className: "open-help" });
  n.innerHTML = `<button class="ib" data-x title="Закрыть (Esc)">${ICON.x}</button>${html}`;
  const btn = $("[data-c]", n);
  fetch(url).then((r) => (r.ok ? r.text() : Promise.reject())).then((t) => {
    setup = fill(t);
    btn.disabled = false;
  }, () => ($("span", btn).textContent = "Не загрузилось — обновите страницу"));
  $("[data-x]", n).addEventListener("click", () => n.remove());
  btn.addEventListener("click", () => {  // текст уже загружен: копирование — прямо в нажатии (иначе браузер не даст)
    copyText(setup).then(() => ($("span", btn).textContent = "Скопировано"), () => toast("Не удалось скопировать", true));
  });
  parent.append(n);
}
const PASTE_STEPS = `<li>«Пуск» → наберите <kbd>PowerShell</kbd> → откройте «Windows PowerShell».</li>
      <li>Вставьте (<kbd>Ctrl</kbd>+<kbd>V</kbd> или правой кнопкой мыши) и нажмите <kbd>Enter</kbd>. Предупреждение
        о нескольких строках — «Вставить всё равно».`;

// Настройка — текст web/kinoteka-setup.txt (%SERVER% — сервер каталога) для вставки в окно PowerShell. Не командой
// «irm … | iex» из Win+R: «скачать и выполнить» Windows Defender блокирует как вирус (24.10).
function openHelp() {
  const server = state.cat.server;
  setupHelp(`<b>Плеер не открылся?</b>
    <p>Чтобы «Открыть» запускала файл с <code>\\\\${esc(server)}</code>, как двойной щелчок в проводнике, этот компьютер нужно
      один раз настроить (права администратора не нужны):</p>
    <ol>
      <li>Нажмите <button class="btn small" data-c disabled>${ICON.copy}<span>Копировать настройку</span></button></li>
      ${PASTE_STEPS} Появится зелёное «Готово».</li>
    </ol>
    <small>Потом снова «Открыть»: Chrome спросит разрешение — если есть галочка «Всегда разрешать», отметьте её.
      <a href="/static/kinoteka-setup.txt" target="_blank">Что будет вставлено</a></small>`,
  "/static/kinoteka-setup.txt", (t) => t.replaceAll("%SERVER%", server));
}

// Прокси ПК не ответил (не поставлен или не запущен) — из строки под названием в плеере: как запустить или поставить.
// Та же настройка, что в админке → «Плеер» (web/kinoteka-proxy-setup.txt, %SITE% — адрес этой страницы), — любому
// зрителю на Windows, и вне дома: текст и сам прокси сервер отдаёт без входа (PowerShell скачивает его без cookie).
function pcHelp(parent) {
  const outside = document.body.classList.contains("outside");
  setupHelp(`<b>Прокси ПК не найден</b>
    <p>Совместимое видео (H.264, HDR → SDR) сейчас делает сервер — до 1080p. С прокси его делает видеокарта этого
      компьютера, в 4K. Прокси уже стоит — запустите ярлык «Кинотека прокси» в меню «Пуск» (значок появится в трее,
      возле часов) и откройте фильм заново. Нет — поставьте его один раз (права администратора не нужны):</p>
    <ol>
      <li>Нажмите <button class="btn small" data-c disabled>${ICON.copy}<span>Копировать настройку</span></button></li>
      ${PASTE_STEPS} Скачаются Python и ffmpeg (~200 МБ); Windows спросит про доступ Python к сети — разрешите. В конце —
        зелёное «Готово».</li>
      <li>Закройте плеер и откройте фильм снова.</li>
    </ol>
    <small>${outside ? "Вне дома Chrome при первом открытии спросит разрешение на доступ к устройствам в сети — разрешите: так страница находит прокси на этом компьютере. Прокси скачивает файл как есть, поэтому для 4K нужен быстрый интернет. " : ""}Повторная вставка обновляет прокси.
      <a href="/static/kinoteka-proxy-setup.txt" target="_blank">Что будет вставлено</a></small>`,
  "/static/kinoteka-proxy-setup.txt", (t) => t.replaceAll("%SITE%", location.origin), parent);
}

window.addEventListener("hashchange", route);

(async function init() {
  const me = await api("/api/me").catch(() => ({ home: true }));
  if (!me.home && !me.user) return toLogin();  // вход истёк, пока страница была открыта в другой вкладке
  if (!me.home) applyOutside(me);
  try {
    await loadCatalog();
  } catch (err) {
    catalogView.innerHTML = `<div class="empty"><b>Каталог не загружен</b>${esc(err.message)} — запустите обновление каталога</div>`;
    return;
  }
  // Новая установка: с главной — в мастер настройки (из дома; снаружи настраивать некому — учёток ещё нет)
  if (state.cat.empty && me.home && ["", "#", "#/"].includes(location.hash)) history.replaceState(null, "", "#/setup");
  route();
  pollStatus();
})();
