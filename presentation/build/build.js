// Презентация «Кинотека» → presentation/Кинотека.pptx (оформление «Кинозал», как у сайта).
// Пересборка: pptxgenjs ставится во временную папку, не в проект —
//   mkdir -p ../../tmp/pptx-build && (cd ../../tmp/pptx-build && npm install pptxgenjs@3.12.0)
//   NODE_PATH=../../tmp/pptx-build/node_modules node build.js     (в конце сам вызывает python3 embed_fonts.py)
// Проверка и PDF для отправки (../Кинотека.pdf — открывается везде, без аккаунтов): soffice --headless --convert-to pdf
//   --outdir .. ../Кинотека.pptx (Impress стоит глобально, с 16.11.2026; шрифты берёт встроенные из PPTX).
// Фоны bg-*.jpg — градиенты сайта и затемнённые постеры (обложка); скриншоты — ../screenshots/.
// apply_theme.js — из skill pptx: записывает цвета темы в ppt/theme/theme1.xml.
// embed_fonts.py — встраивает шрифты из ../fonts (EOT, как LibreOffice/PowerPoint) и помечает текст русским.
const pptxgen = require("pptxgenjs");
const { applyTheme } = require("./apply_theme.js");

const OUT = __dirname + "/../Кинотека.pptx";
const SHOTS = __dirname + "/../screenshots/";
const BG = __dirname + "/";

const THEME = {
  name: "Кинотека",
  headFontFace: "Oranienbaum",
  bodyFontFace: "Golos Text",
  colors: {
    dk1: "0C0A08", lt1: "EFE6D6", dk2: "1A1611", lt2: "A39680",
    accent1: "F3A83B", accent2: "FFCF7A", accent3: "9CC58A", accent4: "2A1F12", accent5: "3D3427", accent6: "6F6452",
    hlink: "F3A83B", folHlink: "FFCF7A",
  },
};
const CAPS = "Sofia Sans Extra Condensed";   // капитель подписей, как на сайте
const MONO = "Courier New";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";                  // 13.333" × 7.5"
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Кинотека — домашний кинозал из сетевой папки";
pres.subject = "Movie DB: возможности проекта";
pres.author = "Movie DB";
const C = pres.SchemeColor;
const TEXT = C.background1, MUTED = C.background2, AMBER = C.accent1, AMBER_HI = C.accent2;
const SURFACE = C.text2, HOT = C.accent4, LINE = C.accent5, DIM = C.accent6;

const M = 0.89;                                 // поля, как 128 px на 1920
const W = 13.333 - 2 * M;                       // 11.55"

// --- Макеты -------------------------------------------------------------------------------
const headPh = () => [
  { placeholder: { options: { name: "eyebrow", type: "body", x: M, y: 0.72, w: W, h: 0.32, margin: 0,
      fontFace: CAPS, fontSize: 14, bold: true, color: AMBER, charSpacing: 4, valign: "top" }, text: "" } },
  { placeholder: { options: { name: "title", type: "title", x: M, y: 1.04, w: W, h: 0.8, margin: 0,
      fontSize: 40, color: TEXT, align: "left", valign: "top" }, text: "" } },
];
pres.defineSlideMaster({ title: "CONTENT", background: { path: BG + "bg-main.jpg" }, objects: headPh() });
pres.defineSlideMaster({ title: "CONTENT_DEEP", background: { path: BG + "bg-deep.jpg" }, objects: headPh() });
pres.defineSlideMaster({ title: "COVER", background: { path: BG + "bg-cover.jpg" }, objects: [] });

// --- Помощники ---------------------------------------------------------------------------
let n = 0;
const id = (s) => `${s}-${++n}`;
const shadow = () => ({ type: "outer", color: "000000", blur: 18, offset: 6, angle: 90, opacity: 0.55 });

// скриншот в рамке: тёмная подложка с тонкой линией и тенью, картинка вписана целиком
function shot(slide, file, x, y, w, h, alt, r = 0.08) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, rectRadius: r,
    fill: { color: C.text1 }, line: { color: LINE, width: 0.75 }, shadow: shadow(), objectName: id("frame") });
  slide.addImage({ path: SHOTS + file, x, y, w, h, sizing: { type: "contain", w, h }, altText: alt, objectName: id("shot") });
}

function dot(slide, x, y) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.1, h: 0.1, fill: { color: AMBER }, line: { color: AMBER, width: 0 },
    objectName: id("dot") });
}

// пункт: точка, жирный заголовок, серый пояснительный текст
function point(slide, x, y, w, title, text, textH = 0.5) {
  dot(slide, x, y + 0.1);
  slide.addText(title, { x: x + 0.28, y, w: w - 0.28, h: 0.32, margin: 0, fontSize: 16, bold: true, color: TEXT,
    valign: "top", isTextBox: true, objectName: id("pt-title") });
  slide.addText(text, { x: x + 0.28, y: y + 0.34, w: w - 0.28, h: textH, margin: 0, fontSize: 14, color: MUTED,
    valign: "top", lineSpacingMultiple: 1.05, isTextBox: true, objectName: id("pt-text") });
}

function caps(slide, text, opt) {
  slide.addText(text.toUpperCase(), { margin: 0, fontFace: CAPS, bold: true, charSpacing: 3, valign: "top",
    isTextBox: true, ...opt });
}

function head(slide, eyebrow, title) {
  slide.addText(eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  slide.addText(title, { placeholder: "title" });
}

// --- 1. Обложка ---------------------------------------------------------------------------
pres.addSection({ title: "Что такое Кинотека" });
{
  const s = pres.addSlide({ masterName: "COVER", sectionTitle: "Что такое Кинотека" });
  caps(s, "Домашний кинотеатр · дома и в поездке", { x: M, y: 0.85, w: 8, h: 0.32, fontSize: 14, color: AMBER, charSpacing: 4,
    objectName: "eyebrow" });
  s.addText("КИНОТЕКА", { x: M - 0.05, y: 1.2, w: 9, h: 1.55, margin: 0, fontFace: CAPS, fontSize: 104, bold: true,
    color: AMBER_HI, charSpacing: 14, valign: "top", glow: { size: 14, opacity: 0.35, color: "F3A83B" },
    isTextBox: true, objectName: "logo" });
  s.addText([
    { text: "Фильмы и сериалы с сетевой папки — " },
    { text: "как в онлайн-кинотеатре", options: { color: AMBER } },
    { text: ", только всё своё" },
  ], { x: M, y: 2.95, w: 8.2, h: 1.25, margin: 0, fontFace: THEME.headFontFace, fontSize: 32, color: TEXT,
    valign: "top", isTextBox: true, objectName: "tagline" });
  const stats = [["948", "фильмов", 1.45], ["66", "сериалов", 1.25], ["33 ТБ", "видео", 1.9], ["21 тыс.", "актёров и режиссёров", 3.2]];
  let x = M;
  for (const [num, label, w] of stats) {
    s.addText(num, { x, y: 5.15, w, h: 0.8, margin: 0, fontFace: THEME.headFontFace, fontSize: 48, color: AMBER,
      valign: "bottom", isTextBox: true, objectName: id("stat-num") });
    caps(s, label, { x, y: 6.0, w, h: 0.3, fontSize: 13, color: MUTED, objectName: id("stat-label") });
    x += w + 0.45;
  }
  s.addNotes("Кинотека — это наш домашний онлайн-кинотеатр. Все фильмы лежат на сетевом хранилище в виде обычных файлов, а сайт сам превращает их в красивый каталог с постерами, описаниями и плеером. Дома открывается сразу, а в поездке — из любого места по своему логину и паролю. Сейчас в нём почти тысяча фильмов, 66 сериалов и больше 20 тысяч людей из кино.");
}

// --- 2. Каталог ---------------------------------------------------------------------------
pres.addSection({ title: "Что видит зритель" });
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Что видит зритель" });
  head(s, "Каталог", "Как в онлайн-кинотеатре — только всё своё");
  const pts = [
    ["Постеры и рейтинги", "Описание, актёры и оценки Кинопоиска и IMDb подтягиваются сами"],
    ["Поиск и фильтры", "По названию, актёру, режиссёру и году; жанры, десятилетия, рейтинг"],
    ["Свои коллекции", "«Star Wars», «James Bond», «Marvel» — фильмы и сериалы вместе"],
    ["Отметки на постерах", "Просмотрено, избранное, «досмотрено до…» и новинки месяца"],
  ];
  pts.forEach(([t, d], i) => point(s, M, 2.25 + i * 1.05, 4.2, t, d));
  shot(s, "collection.jpg", 5.45, 2.45, 6.3, 2.87, "Коллекция Star Wars в каталоге: фильтры и постеры");
  shot(s, "phone-catalog.jpg", 10.3, 2.15, 2.06, 4.46, "Каталог на экране телефона", 0.12);
  s.addNotes("Главный экран похож на привычные онлайн-кинотеатры: постеры, рейтинги, жанры. Можно искать не только по названию, но и по актёру или режиссёру. Фильмы собираются в свои подборки — например, все «Звёздные войны» или весь Джеймс Бонд. На постерах сразу видно, что уже посмотрели. На телефоне всё то же самое.");
}

// --- 3. Карточки --------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Что видит зритель" });
  head(s, "Карточки", "Всё о фильме — на одной странице");
  const tiles = [
    ["film-card.jpg", "Карточка фильма «Аватар» с кнопкой «Продолжить» и последним просмотром", "Фильм",
      "«Продолжить» с того места, где остановились, и кто смотрел последним. UHD, 1080p и части — в одной карточке"],
    ["series-episodes.jpg", "Список серий сериала «Ход королевы» с прогрессом просмотра", "Сериал",
      "Сезоны и все серии с Кинопоиска; досмотренные отмечаются сами, «Смотреть» открывает следующую"],
    ["person.jpg", "Карточка актёра Брэда Питта с биографией", "Актёр или режиссёр",
      "Фото, биография, интересные факты и все его фильмы из нашей коллекции"],
  ];
  const tw = 3.67, gap = (W - 3 * tw) / 2;
  tiles.forEach(([f, alt, t, d], i) => {
    const x = M + i * (tw + gap);
    shot(s, f, x, 2.2, tw, tw * 9 / 16, alt);
    s.addText(t, { x, y: 4.5, w: tw, h: 0.36, margin: 0, fontSize: 18, bold: true, color: TEXT, valign: "top",
      isTextBox: true, objectName: id("tile-title") });
    s.addText(d, { x, y: 4.92, w: tw, h: 1.3, margin: 0, fontSize: 14, color: MUTED, valign: "top",
      lineSpacingMultiple: 1.05, isTextBox: true, objectName: id("tile-text") });
  });
  s.addNotes("У каждого фильма — своя страница: описание, рейтинги, создатели и актёры с фотографиями. Главная кнопка — «Продолжить»: плеер помнит, где вы остановились, причём на любом устройстве. Видно, когда и на каком компьютере смотрели последний раз. У сериала — все сезоны и серии, а кнопка «Смотреть» сама включает следующую непросмотренную. Щёлкнув на актёра, попадаем на его страницу с биографией и фильмами из нашей коллекции.");
}

// --- 4. Плеер ------------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Что видит зритель" });
  head(s, "Встроенный плеер", "Любой файл — прямо в браузере");
  shot(s, "player-hdr.jpg", M, 2.2, 7.3, 4.11, "Плеер: «Интерстеллар» 4K HDR показан как H.264 1080p, открыто меню звука, громкости и видео");
  const pts = [
    ["4K HDR на любом экране", "Сервер на лету переводит в H.264 и обычный цвет"],
    ["Дорожки и субтитры", "Перевод, оригинал, комментарии — клавиши A и C"],
    ["Ровная громкость", "Звук 5.1 на обычных колонках больше не тихий"],
    ["Как на YouTube", "Клавиши, скорость, 21:9 во всю ширину, двойной тап"],
    ["С того же места", "Начали на компьютере — досмотрели на планшете"],
  ];
  pts.forEach(([t, d], i) => point(s, 8.55, 2.15 + i * 0.88, 3.89, t, d, 0.48));
  s.addNotes("Самое важное — фильм включается прямо в браузере, без программ. Обычно браузер не умеет ни звук DTS, ни выбор дорожки, ни HDR. Здесь всё это делает сервер: на скриншоте фильм в 4K HDR, а браузер получает обычное видео 1080p в правильных цветах. Можно переключить перевод и субтитры, выровнять громкость, растянуть картинку на широкий монитор. И продолжить с того же места на другом устройстве.");
}

// --- 5. Вне дома ---------------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Что видит зритель" });
  head(s, "Вне дома", "В поездке — как дома, только по паролю");
  const pts = [
    ["Вход по своей учётке", "Пароль спрашивается один раз — дальше 90 дней без вопросов. Дома вход не нужен"],
    ["Своя история — для гостя", "Свои «Продолжить» и избранное с чистого листа, а дома его просмотры тоже видны"],
    ["Плеер и прокси ПК", "Всё смотрится как дома, а прокси ставится прямо из плеера"],
    ["Под замком", "Защищённое соединение, журнал входов, подбор пароля замедлен"],
  ];
  pts.forEach(([t, d], i) => point(s, M, 2.25 + i * 1.05, 4.9, t, d));
  const ax = 6.2, aw = 13.333 - M - ax, ah = aw * 514 / 980;
  shot(s, "admin-access-own.jpg", ax, 2.25, aw, ah, "Админка, «Доступ снаружи»: у Анны флаг «Админка», у Гостя — «Своя история»");
  s.addText("Админка → «Доступ снаружи»: у Анны — «Админка», у Гостя — «Своя история», Мария видит общую историю, как дома",
    { x: ax, y: 2.25 + ah + 0.2, w: aw, h: 0.7, margin: 0, fontSize: 14, color: MUTED, valign: "top", lineSpacingMultiple: 1.05,
      isTextBox: true, objectName: "access-caption" });
  s.addNotes("Кинотеку можно смотреть и в поездке — без VPN и без программ, просто открыть сайт. Из интернета он сначала спросит логин и пароль, а потом запомнит устройство на три месяца. Дома всё по-прежнему, без входа. Если Кинотекой пользуется гость — например, родственник у себя дома, — ему можно включить «Свою историю»: тогда «Продолжить», просмотренное и избранное у него свои и начинаются с чистого листа, а наши домашние отметки он не видит и не путает. При этом всё, что он смотрит, дома тоже видно. Плеер работает так же, как дома, а прокси для 4K ставится прямо из плеера. Вход защищён: соединение шифруется, все входы записываются, а подбирать пароль бесполезно — после нескольких ошибок вход приостанавливается.");
}

// --- 6. Автоматика -----------------------------------------------------------------------
pres.addSection({ title: "Что работает за кадром" });
{
  const s = pres.addSlide({ masterName: "CONTENT_DEEP", sectionTitle: "Что работает за кадром" });
  head(s, "Автоматика", "Само находит, узнаёт и дозагружает");
  const steps = [
    ["Смотрит в сетевые папки", "Находит новые, удалённые и перенесённые файлы: фильмы, серии, диски Blu-ray"],
    ["Читает имя файла", "Понимает «Оригинал (Русское)», скачанные релизы и даже транслит"],
    ["Узнаёт фильм на Кинопоиске", "По названию, году и номеру части — не путая тёзок и короткометражки"],
    ["Дозагружает каждый день", "Описания, серии, биографии — в рамках бесплатного суточного лимита"],
  ];
  steps.forEach(([t, d], i) => {
    const y = 2.2 + i * 1.08;
    s.addText(String(i + 1), { x: M, y: y - 0.08, w: 0.45, h: 0.6, margin: 0, fontFace: THEME.headFontFace, fontSize: 36,
      color: AMBER, valign: "top", isTextBox: true, objectName: id("step-num") });
    s.addText(t, { x: M + 0.55, y, w: 4.6, h: 0.32, margin: 0, fontSize: 16, bold: true, color: TEXT, valign: "top",
      isTextBox: true, objectName: id("step-title") });
    s.addText(d, { x: M + 0.55, y: y + 0.34, w: 4.6, h: 0.5, margin: 0, fontSize: 14, color: MUTED, valign: "top",
      lineSpacingMultiple: 1.05, isTextBox: true, objectName: id("step-text") });
  });
  shot(s, "updates.jpg", 6.75, 2.2, 5.5, 3.09, "Страница «Обновление каталога»: лог сопоставления, лимит Кинопоиска и полнота данных");
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.73, y: 5.47, w: 5.54, h: 1.1, rectRadius: 0.08, fill: { color: SURFACE },
    line: { color: LINE, width: 0.75 }, objectName: "parse-card" });
  s.addText([
    { text: "Heat.1995.BDREMUX.2160p.HDR.seleZen.mkv", options: { fontFace: MONO, fontSize: 12, color: MUTED, breakLine: true } },
    { text: "→ ", options: { color: TEXT } }, { text: "«Схватка»", options: { color: AMBER } },
    { text: ", 1995 · Кинопоиск 8.1", options: { color: TEXT, breakLine: true } },
    { text: "12.Stuliev-1.DivX.DVDRip-kinozal.tv.avi", options: { fontFace: MONO, fontSize: 12, color: MUTED, breakLine: true } },
    { text: "→ ", options: { color: TEXT } }, { text: "«12 стульев»", options: { color: AMBER } },
    { text: ", 1971 · часть 1 из 2", options: { color: TEXT } },
  ], { x: 6.93, y: 5.55, w: 5.2, h: 0.95, margin: 0, fontSize: 13, valign: "middle", isTextBox: true, objectName: "parse-text" });
  s.addNotes("Всё это не нужно заполнять руками. Раз в сутки система сама просматривает сетевые папки, видит новые файлы и по имени файла понимает, что это за фильм — даже если имя английское, сокращённое или написано транслитом. Затем находит его на Кинопоиске и скачивает постер, описание, актёров. Справа — реальные примеры: «Heat» стал «Схваткой», а «12.Stuliev» — первой частью «12 стульев». Бесплатный лимит Кинопоиска небольшой, поэтому догрузка идёт понемногу каждый день.");
}

// --- 7. Админка и прокси ПК ---------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Что работает за кадром" });
  head(s, "Админка и прокси ПК", "Кто что смотрит — и видеокарта в помощь");
  shot(s, "admin-views.jpg", M, 2.2, 6.25, 3.52, "Журнал просмотров в админке: время, компьютер, фильм, сколько смотрели и где остановились");
  s.addText("Журнал просмотров: на каком компьютере, когда, что, сколько смотрели и где остановились. Здесь же — папки, ключи, плеер и учётки для входа снаружи",
    { x: M, y: 5.88, w: 6.25, h: 0.7, margin: 0, fontSize: 14, color: MUTED, valign: "top", lineSpacingMultiple: 1.05,
      isTextBox: true, objectName: "admin-caption" });
  const fx = 7.55, fw = 4.89;
  s.addText("Прокси ПК — для 4K HDR", { x: fx, y: 2.2, w: fw, h: 0.36, margin: 0, fontSize: 18, bold: true, color: TEXT,
    valign: "top", isTextBox: true, objectName: "flow-head" });
  const boxes = [
    ["Сервер", "Отдаёт файл как есть — 4K HDR, без перекодирования", false],
    ["Компьютер зрителя", "Его видеокарта переводит HDR в обычный цвет — в полном 4K", true],
    ["Браузер", "Картинка в 4K, а сервер свободен", false],
  ];
  let y = 2.7;
  boxes.forEach(([label, text, hot], i) => {
    const h = 1.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: fx, y, w: fw, h, rectRadius: 0.1, fill: { color: hot ? HOT : SURFACE },
      line: { color: hot ? AMBER : LINE, width: hot ? 1.25 : 0.75 }, objectName: id("flow-box") });
    caps(s, label, { x: fx + 0.22, y: y + 0.14, w: fw - 0.44, h: 0.28, fontSize: 13, color: AMBER, objectName: id("flow-label") });
    s.addText(text, { x: fx + 0.22, y: y + 0.44, w: fw - 0.44, h: 0.48, margin: 0, fontSize: 14, color: TEXT, valign: "top",
      isTextBox: true, objectName: id("flow-text") });
    y += h;
    if (i < boxes.length - 1) {
      s.addShape(pres.shapes.DOWN_ARROW, { x: fx + 0.3, y: y + 0.05, w: 0.2, h: 0.3, fill: { color: DIM },
        line: { color: DIM, width: 0 }, objectName: id("flow-arrow") });
      y += 0.4;
    }
  });
  s.addNotes("Для хозяина есть админка: журнал, кто что смотрел, на каком компьютере и где остановился, плюс все настройки — сетевые папки, ключи Кинопоиска, какой плеер на каком компьютере, а ещё учётки для входа из интернета: кто может смотреть Кинотеку в поездке, кому можно в админку и у кого своя история просмотра, а у кого — общая с домом. Отдельная фишка — прокси ПК. Перевести 4K HDR в обычный цвет — тяжёлая работа, процессор сервера тянет только 1080p. Поэтому на компьютер с хорошей видеокартой ставится маленькая программа: сервер отдаёт ей файл как есть, а видеокарта сама делает картинку для обычного монитора, в полном 4K и без нагрузки на сервер.");
}

// --- 8. Как устроено ----------------------------------------------------------------------
{
  const s = pres.addSlide({ masterName: "CONTENT_DEEP", sectionTitle: "Что работает за кадром" });
  head(s, "Как устроено", "Просто внутри — и только для своих");
  const nodes = [
    ["Сетевые папки", "Хранилище NAS, ~33 ТБ"],
    ["Сканер", "Имена файлов → Кинопоиск"],
    ["Каталог", "Файлы JSON, без базы данных"],
    ["Сайт", "Python и ffmpeg, снаружи — по паролю"],
    ["Зритель", "ПК, планшет, телефон — дома и в поездке"],
  ];
  const nw = 1.92, aw = 0.3, ag = (W - 5 * nw - 4 * aw) / 8;
  let x = M;
  nodes.forEach(([t, d], i) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.25, w: nw, h: 1.55, rectRadius: 0.1, fill: { color: SURFACE },
      line: { color: LINE, width: 0.75 }, objectName: id("node") });
    s.addText(t, { x: x + 0.16, y: 2.4, w: nw - 0.32, h: 0.34, margin: 0, fontSize: 15, bold: true, color: TEXT,
      valign: "top", isTextBox: true, objectName: id("node-title") });
    s.addText(d, { x: x + 0.16, y: 2.78, w: nw - 0.32, h: 0.95, margin: 0, fontSize: 13, color: MUTED, valign: "top",
      isTextBox: true, objectName: id("node-text") });
    x += nw;
    if (i < nodes.length - 1) {
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + ag, y: 2.9, w: aw, h: 0.24, fill: { color: AMBER },
        line: { color: AMBER, width: 0 }, objectName: id("arch-arrow") });
      x += aw + 2 * ag;
    }
  });
  const facts = [["~10 тыс.", "строк кода", 2.4], ["1", "внешняя библиотека", 2.4], ["0", "подписок и рекламы", 2.4]];
  x = M;
  for (const [num, label, w] of facts) {
    s.addText(num, { x, y: 4.2, w, h: 0.8, margin: 0, fontFace: THEME.headFontFace, fontSize: 48, color: AMBER,
      valign: "bottom", isTextBox: true, objectName: id("fact-num") });
    caps(s, label, { x, y: 5.05, w, h: 0.3, fontSize: 13, color: MUTED, objectName: id("fact-label") });
    x += w + 0.6;
  }
  s.addText("Чтобы включить кино было так же просто, как его выбрать", { x: M, y: 5.8, w: W, h: 0.55, margin: 0,
    fontFace: THEME.headFontFace, fontSize: 24, color: TEXT, valign: "top", isTextBox: true, objectName: "closing" });
  s.addNotes("Внутри всё устроено просто. Фильмы лежат на домашнем хранилище. Сканер на Python раз в сутки читает имена файлов и сверяется с Кинопоиском. Результат — обычные JSON-файлы, без отдельной базы данных. Сайт тоже на Python, видео готовит ffmpeg. Весь проект — около десяти тысяч строк и одна внешняя библиотека, без подписок и рекламы. Дома сайт открывается сразу, а из интернета — только по своему логину и паролю и по защищённому соединению.");
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  // шрифты внутрь файла, текст — русский (иначе без установленных шрифтов PowerPoint рисует «квадратики»)
  require("child_process").execFileSync("python3", [__dirname + "/embed_fonts.py", OUT], { stdio: "inherit" });
  console.log("written", OUT);
})();
