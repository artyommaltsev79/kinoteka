// Поиск по каталогу: без учёта регистра, ё/е и диакритики; понимает неправильную раскладку («vfnhbwf» → «матрица»)
// и транслит («brat» найдёт «Брат»).

const EN = "qwertyuiop[]asdfghjkl;'zxcvbnm,.`";
const RU = "йцукенгшщзхъфывапролджэячсмитьбюё";
const EN_RU = new Map([...EN].map((c, i) => [c, RU[i]]));
const RU_EN = new Map([...RU].map((c, i) => [c, EN[i]]));

const TRANSLIT = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ж: "zh", з: "z", и: "i", й: "i", к: "k", л: "l", м: "m",
  н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts", ч: "ch", ш: "sh", щ: "sch",
  ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya",
};

export function norm(s) {
  return String(s ?? "")
    .toLowerCase()
    .replace(/ё/g, "е")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

export function translit(s) {
  return [...s].map((c) => TRANSLIT[c] ?? c).join("");
}

function swapLayout(s) {
  const lower = s.toLowerCase();
  const toRu = [...lower].filter((c) => EN_RU.has(c)).length >= [...lower].filter((c) => RU_EN.has(c)).length;
  return [...lower].map((c) => (toRu ? EN_RU.get(c) : RU_EN.get(c)) ?? c).join("");
}

/** Запрос как набран и он же в другой раскладке (null, если совпадает). Каждый — список слов.
 *  Другую раскладку пробовать, только если по набранному ничего нет: иначе «ёжик» → «br» найдёт «Braveheart». */
export function queryVariants(q) {
  const typed = norm(q), swapped = norm(swapLayout(q));
  // Настоящая ошибка раскладки букв не теряет («ghbrk.xtybz» → «приключения»), а «ёжик» → «`;br» теряет.
  const letters = (s) => s.replace(/ /g, "").length;
  return {
    typed: typed ? typed.split(" ") : null,
    swapped: swapped && swapped !== typed && letters(swapped) >= letters(typed) ? swapped.split(" ") : null,
  };
}

const hasAll = (hay, words) => words.every((w) => hay.includes(w));

/** Поисковые строки фильма: названия (+ транслит русского, + год) и люди — все имена (русское и английское).
 *  У сериала ещё и названия из имён папок и файлов (alt): «House MD», «Lekvidacija». */
export function filmHay(e, personNames) {
  const ru = norm(e.ru), orig = norm(e.orig);
  const tr = translit(ru);
  const alt = (e.alt || []).map(norm).join(" | ");
  const title = ` ${ru} | ${orig} | ${tr} | ${e.year ?? ""} ${alt ? `| ${alt} ` : ""}`;
  const crew = e.crew || {};
  const ids = [...(crew.d || []), ...(crew.a || []).map((a) => a[0])];
  const people = " " + ids.map((id) => norm(personNames(id))).join(" | ") + " ";
  return { title, people, starts: [` ${ru}`, ` ${orig}`, ` ${tr}`] };
}

/** Релевантность фильма: 0 — не подходит. Название важнее людей; целое слово — важнее начала слова,
 *  начало — важнее середины; плюс — если с запроса начинается само название. */
export function scoreFilm(hay, words) {
  const phrase = words.join(" ");
  if (hasAll(hay.title, words)) {
    let s = 40;
    if (hay.title.includes(" " + phrase)) s = 60;
    if (hay.title.includes(" " + phrase + " ")) s = 75;
    if (hay.starts.some((t) => t.startsWith(" " + phrase))) s += 20;
    return s;
  }
  if (hasAll(hay.title + hay.people, words)) return hasAll(hay.people, words) ? 30 : 20;
  return 0;
}

/** Персона: 0 — не подходит; 3 — запрос совпал с целыми словами имени подряд («иван», «sylvester stallone»),
 *  2 — подряд, но последнее слово — начало («иван» в «Ивана»), 1 — словами вразбивку. */
export function scorePerson(hay, words) {
  if (!words.every((w) => hay.includes(" " + w))) return 0;
  const phrase = " " + words.join(" ");
  return hay.includes(phrase + " ") ? 3 : hay.includes(phrase) ? 2 : 1;
}
