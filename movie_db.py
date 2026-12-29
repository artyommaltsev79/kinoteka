#!/usr/bin/env python3
"""Сканирует сетевые папки с фильмами, обновляет каталог для сайта; с --report — ещё и Markdown-отчёт. Правила — в CLAUDE.md."""

import argparse
import difflib
from collections import Counter
import json
import os
import re
import statistics
import time
import unicodedata
import zlib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import smbclient

ROOT = Path(__file__).resolve().parent
# Настройки и данные — config.json, overrides.json, cache/, data/, reports/, logs/: рядом с кодом, а если задана
# переменная KINOTEKA_DATA — в этой папке (в Docker — том /data, код — отдельно, в образе)
VAR_DIR = Path(os.environ.get("KINOTEKA_DATA") or ROOT).resolve()
CACHE_DIR = VAR_DIR / "cache"
REPORTS_DIR = VAR_DIR / "reports"
POSTERS_DIR = REPORTS_DIR / "posters"
STATE_FILE = CACHE_DIR / "last_report.json"  # файлы прошлого отчёта — для раздела «Изменения»
CATALOG_FILE = CACHE_DIR / "catalog.json"    # данные для сайта (server.py)
HISTORY_FILE = CACHE_DIR / "history.json"    # журнал прогонов для сайта: что добавилось и пропало
SEEN_FILE = CACHE_DIR / "seen.json"          # когда файл впервые появился в каталоге
PERSONS_FILE = CACHE_DIR / "persons.json"    # биографии персон — ведёт server.py, здесь только читается
LAST_RUN_FILE = CACHE_DIR / "last_run.json"  # файлы прошлого прогона — для журнала сайта (отчёт сравнивается с прошлым отчётом)
SEASONS_FILE = CACHE_DIR / "seasons.json"    # сезоны и серии сериалов с Кинопоиска
API = "https://kinopoiskapiunofficial.tech"

VIDEO_EXT = {".mkv", ".avi", ".mp4", ".m4v", ".mov", ".wmv", ".mpg", ".mpeg", ".ts", ".m2ts", ".vob", ".iso"}
DISC_DIRS = {"BDMV", "VIDEO_TS"}
# Видеофайл меньше — не фильм: клипы и CD-Extra из музыкальных альбомов, ролики. Самый мелкий файл фильма — 417 МБ
# (часть «Антикиллера 2»), самый крупный клип — 111 МБ (замер 26.12). Серий не касается: у «Бена и Холли» — 127 МБ.
FILM_MIN_SIZE = 200 * 10**6
TYPE_PENALTY = {"VIDEO": 0.1, "TV_SERIES": 0.2, "MINI_SERIES": 0.2, "TV_SHOW": 0.2}
SERIES_TYPES = {"TV_SERIES", "MINI_SERIES", "TV_SHOW"}  # для папки с сериями остальные типы — со штрафом 0.2
MATCH_THRESHOLD = 0.75  # ниже — «не найдено»
STRONG_MATCH = 0.9      # выше — дальше не ищем
SITE_RESERVE = 50  # запросов API (всего по ключам), которые фоновые этапы оставляют сайту; site_reserve в config.json
CARD_MAX_AGE = 30  # дней: карточки старше — запрашиваются заново ради свежих рейтингов (когда всё остальное загружено)
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}

JUNK_RE = re.compile(r"(?i)(?<![a-z])(sample|trailer)(?![a-z])")
SYSTEM_DIR_RE = re.compile(r"(?i)^([.@$]|#recycle|system volume information)")

# Признаки сериалов: нумерация серий в именах файлов и папки сезонов.
EPISODE_RE = re.compile(
    r"(?i)(?<![a-z0-9])(s\d{1,2}[ ._-]?e[ ._-]?\d{1,3}|v\d{1,2}e\d{1,3}|\d{1,2}x\d{2,3}|e\d{2,3}|ep\.?\s?\d{1,3}|seriya)"
    r"(?![a-z])|сери[яи]"
)
SEASON_RE = re.compile(r"(?i)(season|сезон)\s*\d+|(?<![a-z0-9])s\d{2}(?![0-9e])")
SEASON_DIR_RE = re.compile(r"(?i)^\s*(season|сезон|s)[\s_.]*\d+")
# Много небольших файлов — сериал, только если они пронумерованы («01. Название», «(01)»);
# иначе это просто коллекция DVDRip по ~1.4 ГБ.
SERIES_MIN_FILES = 8
SERIES_MAX_MEDIAN = 2.5 * 2**30
NUMBERED_RE = re.compile(r"^\s*\d{1,3}(?=\D)|\(\d{1,3}\)")

QUALITY = (
    r"uhd|bdremux|bdremix|bdrip|bd|blu-?ray|remux|web-?dl(?:rip)?|webdl|webrip|hdtv(?:rip)?|hddvdrip|hdrip"
    r"|fullhd|dvdrip|dvb|2160p|2060p|1080[pрi]t?|720p|480p|hevc|x26[45]|h\.?264|hdr|avc|vc1|dts|ac3|flac|repack"
    r"|divx|xvid"
)
QUALITY_RE = re.compile(rf"(?i)(?<![a-zа-яё0-9])({QUALITY})(?![a-zа-яё])")
QUALITY_LOOSE_RE = re.compile(rf"(?i)({QUALITY})|\d+")
EDITION_RE = re.compile(
    r"(?i)\b(unrated|extended(\s+(cut|version|edition))?|director'?s\s+cut|dir\s+cut|(the\s+)?ultimate\s+cut"
    r"|theatrical\s+cut|special\s+edition|imax)\b"
)
PART_RE = re.compile(
    r"(?i)(?<![a-z0-9])(cd|dvd|disc|disk|part|pt|p|d)[ ._-]?\d{1,2}(?![a-z0-9])"  # CD1, Part.2, D3
    r"|\(?\b\d{1,2}\s+of\s+\d{1,2}\)?"                                            # (1 of 3)
    r"|\b\d{1,2}[ _-]?(серия|seriya)\b|\b(серия|seriya)[ _-]?\d{1,2}\b"            # 1 серия
    r"|(?<=[^\W\d_]{2})-\d$|[\s_-]+0\d$"                                           # Stuliev-1 (но не K-9), Карнавал 01
)
YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
CYRILLIC_RE = re.compile(r"[а-яё]", re.I)
LATIN_RE = re.compile(r"[a-z]", re.I)


# ---------------------------------------------------------------- разбор имён

@dataclass
class Parsed:
    orig: str | None
    ru: str | None
    year: int | None

    @property
    def key(self):
        return norm(self.orig or self.ru or "")


def clean_title(s, keep_part=False):
    """keep_part — «Part N» словом — часть названия, а не номер куска файла (см. parse_name)."""
    s = EDITION_RE.sub(" ", s)
    s = re.sub(r"\b(DC|SE)\b", " ", s)
    s = re.sub(r"(?i)\s+-\s+by\s+.*$", "", s)  # «Jurassic Park (1993) - By Wild Cat»
    s = PART_RE.sub(lambda m: m.group(0) if keep_part and re.match(r"(?i)\s*part\b", m.group(0)) else " ", s.strip())
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,-_–—#") or None


def parse_name(name, is_file):
    s = name.rsplit(".", 1)[0] if is_file else name
    year = None
    keep_part = False

    if not re.search(r"[ ._]", s):  # «RozhdestvenskieKanikulyBDRip2160p» → слова
        s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)

    m = re.search(r"[\[(]((?:19|20)\d{2})[\])]", s)
    if m:
        year = int(m.group(1))
        s = s[:m.start()] + " " + s[m.end():]
    m = re.search(r"(?<!\d)((?:19|20)\d{2})\s*г\.", s)  # «(комедия, реж. Эльдар Рязанов, 1979 г.)»
    if m and not year:
        year = int(m.group(1))
    m = re.match(r"^\s*((?:19|20)\d{2})\s+-\s+", s)
    if m:
        year = int(m.group(1))
        s = s[m.end():]

    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"(?i)^\s*\d{1,2}[ _.-]*(серия|seriya)\s*$", "", s)  # «1_серия.avi» — только номер части
    # Номер по порядку: «1. How to Train…», «01, Dr. No», «#1 Малефисента», «2_BLADE_2»;
    # но «12.Stuliev» (12 стульев) — часть названия.
    s = re.sub(r"^\s*(#\d{1,2}\s*|\d{1,2}\s*[.,]\s+|\d{1,2}_)(?=\D)", "", s)

    # Скобки, в которых только качество/разрешение — убираем.
    def drop_quality(m):
        rest = QUALITY_LOOSE_RE.sub("", m.group(1))
        return " " if not re.search(r"[a-zа-яё]", rest, re.I) else m.group(0)
    s = re.sub(r"\(([^()]*)\)", drop_quality, s)

    orig = ru = None
    m = re.search(r"\(([^()]*[а-яё][^()]*)\)", s, re.I)
    if m:
        before, inside = s[:m.start()], m.group(1)
        if CYRILLIC_RE.search(before):
            ru = before
        elif before.strip():
            orig, ru = before, inside
        else:
            ru = inside
    else:
        if s.count(".") + s.count("_") > s.count(" "):  # scene-имя: Title.Name.2008.1080p.BluRay
            s = re.sub(r"[._]", " ", s)
            q = QUALITY_RE.search(s)
            head = s[:q.start()] if q else s
            years = [y for y in YEAR_RE.finditer(head) if y.start() > 0]
            if years:
                year = year or int(years[-1].group(1))
                head = head[:years[-1].start()]
                # «Part N» словом ДО года — часть названия: «Harry.Potter.and.the.Deathly.Hallows.Part.1.2010» — это
                # «Часть 1», а не первый кусок файла (те — после года или коротко: «P1», «CD1», «D2»). Иначе обе
                # «Дары Смерти» становились одним фильмом.
                keep_part = bool(re.search(r"(?i)\bpart\s?\d{1,2}\b", head))
            s = head
        else:
            q = QUALITY_RE.search(s)
            if q:
                s = s[:q.start()]
            m = re.search(r"\.((?:19|20)\d{2})[\s.]*$", s)  # «Rosencrantz Guildenstern Are Dead.1990.BDRip»
            if m and m.start() > 0:
                year = year or int(m.group(1))
                s = s[:m.start()]
        if CYRILLIC_RE.search(s):
            ru = s
        else:
            orig = s

    if orig:
        orig = re.sub(r"\([^()]*\)", " ", orig)  # оставшиеся латинские скобки: «(ExtendedFanCut)»
    orig = clean_title(orig, keep_part) if orig else None
    ru = clean_title(ru, keep_part) if ru else None
    if orig and not ru and re.fullmatch(r"\d{1,2}", orig):  # «01.avi» — номер части, а не название
        orig = None
    return Parsed(orig, ru, year)


TRANSLIT = [
    ("shch", "щ"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"),
    ("yu", "ю"), ("ju", "ю"), ("ya", "я"), ("ja", "я"), ("yo", "ё"), ("jo", "ё"),
    ("a", "а"), ("b", "б"), ("v", "в"), ("g", "г"), ("d", "д"), ("e", "е"), ("z", "з"), ("i", "и"),
    ("j", "й"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("r", "р"),
    ("s", "с"), ("t", "т"), ("u", "у"), ("f", "ф"), ("h", "х"), ("c", "ц"), ("y", "ы"), ("w", "в"),
    ("x", "кс"), ("q", "к"), ("'", "ь"),
]


def to_cyrillic(s):
    """Обратный транслит для имён вида «Kalina.krasnaya» → «Калина красная» (последняя попытка поиска)."""
    s, out, i = s.lower(), [], 0
    while i < len(s):
        for lat, cyr in TRANSLIT:
            if s.startswith(lat, i):
                out.append(cyr)
                i += len(lat)
                break
        else:
            out.append(s[i])
            i += 1
    res = re.sub(r"([аоеуиы])ы\b", r"\1й", "".join(out))  # «-iy», «-ey», «-yy» на конце → «-ий», «-ей», «-ый»
    return res[:1].upper() + res[1:]


def norm(s):
    s = (s or "").casefold().replace("ё", "е").replace("&", " and ")
    # Диакритика у латиницы не важна: «Fantômas» = «Fantomas», «Zatôichi» = «Zatoichi» (й и ё не трогаем).
    out = []
    for ch in unicodedata.normalize("NFD", s):
        if not (unicodedata.combining(ch) and out and out[-1].isascii()):
            out.append(ch)
    s = unicodedata.normalize("NFC", "".join(out))
    return " ".join(re.sub(r"[^\w]+", " ", s).split())


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    # «Терминатор 3» — начало «Терминатор 3: Восстание машин». Ниже STRONG_MATCH, чтобы поиск продолжался:
    # иначе «Железный человек 3» останавливается на «Железный человек 3: Пролог».
    if b.startswith(a + " "):
        r = max(r, 0.85)
    return r


def keyword_head(title):
    """Первая часть названия до «. » / «: » — для точного поиска по подстроке."""
    head = re.split(r"\.\s|:\s?|\s[-–—]\s", title)[0].strip()
    return head if len(head) >= 4 else title


# ---------------------------------------------------------------- разбор имён серий

# Номер серии в имени файла — по порядку попыток. Группы: s — сезон, e — серия, e2 — последняя серия, если в файле
# их несколько («01-02.seriya.iz.22»), v — том: у «Бена и Холли» в папке 1 сезона «v1e01…v5e10» — серии сезона
# по томам, поэтому они нумеруются подряд (renumber_volumes).
EPISODE_PATTERNS = [re.compile(p, re.I) for p in (
    r"(?<![a-z0-9])s(?P<s>\d{1,2})[ ._-]?e[ ._-]?(?P<e>\d{1,3})(?:-?e(?P<e2>\d{1,3}))?(?!\d)",       # S01E01, s2.e01, S01E.01
    r"(?<![a-z0-9])(?P<s>\d{1,2})x(?P<e>\d{2,3})(?!\d)",                                            # 1x01
    r"(?<![a-z0-9])v(?P<v>\d{1,2})e(?P<e>\d{1,3})(?!\d)",                                           # v1e01
    r"(?:sezon|сезон)[ ._-]*(?P<s>\d{1,2})[ ._-]*(?:seriya|serija|seria|серия)[ ._-]*(?P<e>\d{1,3})",  # Sezon.3.Seriya.1
    r"(?<![a-z0-9])(?P<e>\d{1,3})(?:-(?P<e2>\d{1,3}))?[ ._-]*(?:seriya|serija|seria|серия)",        # 01.serija, 01-02.seriya
    r"(?:seriya|serija|seria|серия)[ ._-]*(?P<e>\d{1,3})(?!\d)",                                    # Seria1, Серия 01
    r"(?<![a-z0-9])(?P<e>\d{1,3})(?:-(?P<e2>\d{1,3}))?of\d{1,3}(?!\d)",                             # 01of24, 13-14of24
    r"(?<![a-z0-9])ep?[ .]*(?P<e>\d{1,3})(?!\d)",                                                   # E01, Ep. 1
    r"\((?P<e>\d{1,3})\)",                                                                          # (01)
    r"^\s*(?P<e>\d{1,3})(?=\s*[-.,_]?\s+\D|[-._]\D)",                                               # 01 - Пилот, 01. Название
)]
# Номер сезона в имени папки (или файла без номера серии): «Season 1», «2_сезон», «S03», «(s11)»,
# «Series.1» (британские «series» — это сезоны).
SEASON_PATTERNS = [re.compile(p, re.I) for p in (
    r"(?:season|сезон|sezon)[ ._-]*(?P<s>\d{1,2})(?!\d)",
    r"(?<![a-z0-9])(?P<s>\d{1,2})[ ._-]*(?:сезон|season)",
    r"(?<![a-z0-9])s(?P<s>\d{1,2})(?!\d)(?![ ._-]?e[ ._-]?\d)",
    r"(?<![a-z0-9])series[ ._-]*(?P<s>\d{1,2})(?!\d)",
)]
# Метки языка, раздачи и звука — после них в имени файла название серии уже кончилось.
EP_TITLE_END_RE = re.compile(
    r"(?i)(?<![a-zа-яё])(rus|eng|ukr|\dxrus|rhs|sdr|kb|hr|hdclub|lostfilm|newstudio|amzn|nf|dsnp|www|full)(?![a-zа-яё])"
)


def season_mark(name):
    """Самая левая метка сезона в имени: (match с группой s) или None."""
    found = [m for m in (p.search(name) for p in SEASON_PATTERNS) if m]
    return min(found, key=lambda m: m.start()) if found else None


def show_title(name):
    """Название сериала из имени папки или начала имени файла → (Parsed | None, сезон | None).
    Всё после метки сезона — качество и раздача: «Разделение_2_сезон_RHS_1080p» → «Разделение», 2.
    Папка, которая начинается с метки («Season 1 Rus», «S01»), названия не даёт — оно у папки выше.
    Число в конце названия — тоже сезон: «Vosmidesjatye.4.2014.SATRip» → «Vosmidesjatye», 4."""
    season, year = None, None
    m = season_mark(name)
    if m:
        season = int(m.group("s"))
        y = YEAR_RE.search(name[m.end():])
        year = int(y.group(1)) if y else None
        name = name[:m.start()]
    name = re.sub(r"(?i)\((?![^()]*(?:19|20)\d{2})[^()а-яё]*\)", " ", name)  # «(SATRip)», «(Olu6ka)»
    if not re.search(r"[a-zа-яё]", name, re.I):
        return None, season
    p = parse_name(name.rstrip(" ._-([").lstrip(" ._-"), False)
    p.year = p.year or year
    if season is None:
        for attr in ("orig", "ru"):
            t = getattr(p, attr)
            m = re.fullmatch(r"(.*\w{3}.*?)[ ._-]+(\d{1,2})", t or "")
            if m and 0 < int(m.group(2)) <= 30:
                setattr(p, attr, m.group(1))
                season = int(m.group(2))
    return (p if p.orig or p.ru else None), season


def episode_title(tail):
    """Название серии из конца имени файла (после номера): до качества, года и меток языка/раздачи."""
    s = re.sub(r"\[[^\]]*\]", " ", tail)
    for rx in (QUALITY_RE, YEAR_RE, EP_TITLE_END_RE):
        m = rx.search(s)
        if m:
            s = s[:m.start()]
    if s.count(".") + s.count("_") > s.count(" "):
        s = re.sub(r"[._]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .,-_–—()")
    return s if len(re.findall(r"[a-zа-яё]", s, re.I)) >= 3 else None


def parse_episode(stem):
    """Имя файла серии без расширения → (сезон | None, [номера серий], том | None, Parsed сериала | None,
    название серии | None). Без номера (спецвыпуск, фильм документального цикла) — пустой список серий."""
    m = next((m for m in (p.search(stem) for p in EPISODE_PATTERNS) if m), None)
    if not m:
        title, season = show_title(stem)
        special = re.search(r"(?i)(?<![a-z])special(?![a-z])", stem)
        return season, [], None, None, "Спецвыпуск" if special else episode_title(stem)
    g = m.groupdict()
    first = int(g["e"])
    last = int(g["e2"]) if g.get("e2") and int(g["e2"]) > first else first
    season = int(g["s"]) if g.get("s") else None
    head, tail = stem[:m.start()], stem[m.end():]
    if head.strip(" ._-([") or not season_mark(tail):
        show, s2 = show_title(head)
        ep_title = episode_title(tail)
        y = YEAR_RE.search(tail)  # «Domashniy.Arest.e01.(2018)»
        if show and not show.year and y:
            show.year = int(y.group(1))
    else:  # «01. Титаны.S05.2026.WEB-DL» — номер в начале, дальше — название сериала
        show, s2 = show_title(tail)
        ep_title = None
    return season or s2, list(range(first, last + 1)), int(g["v"]) if g.get("v") else None, show, ep_title


# ---------------------------------------------------------------- сканирование

@dataclass
class Item:
    source: str       # имя шары: Movie, Downloads, Video
    rel: str          # путь относительно корня шары, через «/»
    kind: str         # file | disc
    parsed: Parsed
    fallback: Parsed | None = None
    size: int | None = None    # байт; у папок дисков не считается
    mtime: int | None = None

    @property
    def key(self):
        """Ключ в overrides.json и matches.json: «Movie/путь/к/файлу.mkv»."""
        return f"{self.source}/{self.rel}"

    @property
    def name(self):
        return self.rel.rsplit("/", 1)[-1]

    @property
    def parent(self):
        return self.rel.rsplit("/", 1)[0] if "/" in self.rel else ""


@dataclass
class Episode:
    rel: str            # путь файла относительно корня шары
    season: int | None  # None — не указан ни в файле, ни в папках (разложится по списку серий Кинопоиска)
    eps: list           # номера серий (обычно одна); пусто — без номера: спецвыпуск, фильм документального цикла
    title: str | None   # название серии из имени файла
    size: int | None = None
    mtime: int | None = None


@dataclass
class Show:
    """Папка с файлами серий (сезон или весь сериал) — единица сопоставления с Кинопоиском. Сезоны из разных папок
    и источников сводятся в один сериал по id Кинопоиска."""
    source: str
    rel: str        # папка с файлами серий
    root: str       # папка всего сериала
    titles: list    # [Parsed] — варианты названия для поиска, лучшие первыми
    episodes: list  # [Episode]

    @property
    def key(self):
        """Ключ в overrides.json: «Downloads/_Сериалы/Severance/Разделение.S01.WEB-DL.2160p.HDR»."""
        return f"{self.source}/{self.rel}"


def build_show(source, rel, root, files):
    """Серии из папки rel (files — [(имя, размер, mtime)]); root — папка всего сериала."""
    chain, p = [], rel  # (Parsed, сезон) папок от rel вверх до root: ближайшая — первая
    while True:
        chain.append(show_title(p.rsplit("/", 1)[-1]))
        if p == root or "/" not in p:
            break
        p = p.rsplit("/", 1)[0]
    folder_season = next((s for _, s in chain if s), None)
    episodes, vols, file_titles, years, from_title = [], {}, Counter(), Counter(), {}
    for name, size, mtime in files:
        season, nums, vol, show, title = parse_episode(name.rsplit(".", 1)[0])
        ep = Episode(f"{rel}/{name}", season or folder_season, nums, title, size, mtime)
        episodes.append(ep)
        if vol:
            vols[id(ep)] = vol
        if show:
            file_titles[(show.orig, show.ru)] += 1
            years[show.year] += 1
            from_title[id(ep)] = (show.orig, show.ru)
    if vols:  # тома: серии сезона подряд — v1e01…v1e10, v2e01… → 1…N
        for i, ep in enumerate(sorted(episodes, key=lambda e: (vols.get(id(e), 0), e.eps)), 1):
            ep.eps = [i]
    # Файлы другой передачи в той же папке, чьи номера заняты основной («projektoreurovision.(01)» среди
    # «projektorperishilton.(01…113)»), — дополнительные материалы без номера.
    if len(file_titles) > 1:
        main = file_titles.most_common(1)[0][0]
        taken = {(ep.season, n) for ep in episodes if from_title.get(id(ep)) == main for n in ep.eps}
        for ep in episodes:
            other = from_title.get(id(ep))
            if other and other != main and any((ep.season, n) in taken for n in ep.eps):
                ep.title, ep.eps = f"{other[0] or other[1]} {num_ranges(ep.eps)}", []
    folder_titles = [t for t, _ in chain if t]
    titles = [Parsed(o, r, None) for (o, r), _ in file_titles.most_common()] + folder_titles
    # Оригинальное название из одного места, русское из другого («Severance/Разделение.S01») — вместе надёжнее.
    # Кроме транслита: «Domashniy.Arest» — не оригинальное название «Домашнего ареста».
    orig = next((t.orig for t in titles if t.orig), None)
    ru = next((t.ru for t in titles if t.ru), None)
    if orig and ru and not any(t.orig and t.ru for t in titles) and sim(to_cyrillic(orig), ru) < 0.7:
        titles.insert(0, Parsed(orig, ru, None))
    # Год у сериала в имени — обычно год сезона (Resident.Alien.2024.S03), при поиске сверяется с годами выхода.
    year = next((t.year for t in folder_titles if t.year), None) or next((y for y, _ in years.most_common() if y), None)
    unique = []
    for t in titles:
        t.year = t.year or year
        if (t.orig, t.ru) not in {(u.orig, u.ru) for u in unique}:
            unique.append(t)
    episodes.sort(key=lambda e: (e.season or 0, e.eps or [999], e.rel))
    return Show(source, rel, root, unique, episodes)


class Scanner:
    def __init__(self, cfg, share, film_dirs=()):
        """film_dirs — папки («Video/DVD/Антикиллер»), помеченные в overrides.json как фильм, а не сериал."""
        self.share = share
        self.unc = f"\\\\{cfg['server']}\\{share}"
        self.exclude = set(cfg["exclude"])
        self.series_dirs = set(cfg.get("series_dirs", []))
        self.film_dirs = set(film_dirs)
        self.items = []
        self.shows = []   # [Show] — папки с сериями
        self.small = []   # (путь, размер) — видео меньше FILM_MIN_SIZE, в каталог не попадают
        self.loose = []   # файлы прямо в папке сериалов, вне папки сериала — не разбираются
        smbclient.register_session(cfg["server"], username=cfg["username"], password=cfg["password"])

    def path(self, rel):
        return self.unc + ("\\" + rel.replace("/", "\\") if rel else "")

    def is_series(self, rel, dirs, videos):
        if f"{self.share}/{rel}" in self.film_dirs:
            return False
        if rel and SEASON_RE.search(rel.rsplit("/", 1)[-1]):
            return True
        if any(SEASON_DIR_RE.match(d.name) for d in dirs):
            return True
        if sum(1 for f in videos if EPISODE_RE.search(f.name)) >= 2:
            return True
        if len(videos) >= SERIES_MIN_FILES and sum(1 for f in videos if NUMBERED_RE.search(f.name)) >= 0.7 * len(videos):
            return statistics.median(f.stat().st_size for f in videos) < SERIES_MAX_MEDIAN
        return False

    def disc_size(self, rel, dirs):
        """Размер фильма на диске: видеофайлы BDMV/STREAM (Blu-ray) или VIDEO_TS (DVD) — остальное там крохи."""
        total = 0
        try:
            for d in dirs:
                name = d.name.upper()
                if name == "VIDEO_TS":
                    total += sum(e.stat().st_size for e in smbclient.scandir(self.path(f"{rel}/{d.name}")) if e.is_file())
                elif name == "BDMV":
                    stream = next((e for e in smbclient.scandir(self.path(f"{rel}/{d.name}"))
                                   if e.is_dir() and e.name.upper() == "STREAM"), None)
                    if stream:
                        total += sum(e.stat().st_size for e in smbclient.scandir(self.path(f"{rel}/{d.name}/{stream.name}"))
                                     if e.is_file())
        except OSError:
            return None
        return total or None

    def walk(self, rel=""):
        entries = list(smbclient.scandir(self.path(rel)))
        dirs = [e for e in entries if e.is_dir()]
        if rel and any(d.name.upper() in DISC_DIRS for d in dirs):
            mtime = int(smbclient.stat(self.path(rel)).st_mtime)
            self.items.append(Item(self.share, rel, "disc", parse_name(rel.rsplit("/", 1)[-1], False),
                                   size=self.disc_size(rel, dirs), mtime=mtime))
            return
        videos = [
            e for e in entries
            if e.is_file() and Path(e.name).suffix.lower() in VIDEO_EXT and not JUNK_RE.search(e.name)
        ]
        if rel and self.is_series(rel, dirs, videos):
            self.collect_show(rel, rel)
            return
        for f in videos:
            r = f"{rel}/{f.name}" if rel else f.name
            st = f.stat()
            if st.st_size < FILM_MIN_SIZE:
                self.small.append((r, st.st_size))
                continue
            self.items.append(Item(self.share, r, "file", parse_name(f.name, True), size=st.st_size, mtime=int(st.st_mtime)))
        for d in sorted(dirs, key=lambda d: d.name):
            if d.name in self.exclude or SYSTEM_DIR_RE.match(d.name) or JUNK_RE.search(d.name):
                continue
            sub = f"{rel}/{d.name}" if rel else d.name
            if d.name in self.series_dirs:
                self.walk_series_dir(sub)
            else:
                self.walk(sub)

    def walk_series_dir(self, rel):
        """Папка сериалов (series_dirs в config.json — «_Сериалы»): каждая папка в ней — сериал или его сезон,
        признаки сериала не проверяются (у «True Detective» — 8 файлов по 5 ГБ без S01E01)."""
        for e in sorted(smbclient.scandir(self.path(rel)), key=lambda e: e.name):
            sub = f"{rel}/{e.name}"
            if e.is_dir() and not SYSTEM_DIR_RE.match(e.name):
                if f"{self.share}/{sub}" in self.film_dirs:  # фильм в папке сериалов — помечен "film" в overrides.json
                    self.walk(sub)
                else:
                    self.collect_show(sub, sub)
            elif e.is_file() and Path(e.name).suffix.lower() in VIDEO_EXT and not JUNK_RE.search(e.name):
                self.loose.append((sub, "файл вне папки сериала"))

    def collect_show(self, rel, root):
        """Папка сериала root: каждая папка с видео внутри (сезоны, другие версии серий) — отдельный Show."""
        entries = list(smbclient.scandir(self.path(rel)))
        if any(e.is_dir() and e.name.upper() in DISC_DIRS for e in entries):
            self.loose.append((rel, "диск Blu-ray/DVD в сериале — не поддерживается"))
            return
        files = []
        for e in entries:
            if e.is_file() and Path(e.name).suffix.lower() in VIDEO_EXT and not JUNK_RE.search(e.name):
                st = e.stat()
                files.append((e.name, st.st_size, int(st.st_mtime)))
        if files:
            self.shows.append(build_show(self.share, rel, root, sorted(files)))
        for d in sorted((e for e in entries if e.is_dir()), key=lambda e: e.name):
            if not (SYSTEM_DIR_RE.match(d.name) or JUNK_RE.search(d.name)):
                self.collect_show(f"{rel}/{d.name}", root)

    def scan(self):
        self.walk()
        # Если в папке один фильм (или его части) — имя папки годится как запасной вариант для поиска.
        groups = {}
        for it in self.items:
            groups.setdefault(it.parent, []).append(it)
        for parent, group in groups.items():
            if parent and len({it.parsed.key for it in group}) == 1:
                fb = parse_name(parent.rsplit("/", 1)[-1], False)
                for it in group:
                    it.fallback = fb
        return self.items


# ---------------------------------------------------------------- Кинопоиск

class QuotaExceeded(Exception):
    pass


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, data, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(data, ensure_ascii=False, indent=1)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def compact_film(d, kp_id=None, details=False):
    """full — есть рейтинги и постер (поиск v2.2 или карточка); details — есть описание (только карточка);
    ext — карточка запрошена с полным описанием, длительностью, слоганом и возрастом (для сайта);
    fetched — дата запроса карточки (по ней выбираются старые карточки для обновления рейтингов)."""
    f = {
        "id": d.get("kinopoiskId") or kp_id,
        "nameRu": d.get("nameRu"),
        "nameOriginal": d.get("nameOriginal"),
        "nameEn": d.get("nameEn"),
        "year": d.get("year"),
        "type": d.get("type"),
        "ratingImdb": d.get("ratingImdb"),
        "ratingKinopoisk": d.get("ratingKinopoisk"),
        "poster": d.get("posterUrlPreview"),
        "genres": [g["genre"] for g in d.get("genres") or [] if g.get("genre")],
        "countries": [c["country"] for c in d.get("countries") or [] if c.get("country")],
        "full": True,
    }
    if details:
        f["description"] = d.get("shortDescription") or d.get("description")
        f["details"] = True
        f.update({
            "fullDescription": d.get("description"),
            "slogan": d.get("slogan"),
            "filmLength": d.get("filmLength"),
            "ratingAgeLimits": d.get("ratingAgeLimits"),
            "ext": True,
            "fetched": f"{date.today()}",
        })
        if d.get("serial"):  # годы выхода сериала: «2004–2012», «с 2019»
            f.update(startYear=d.get("startYear"), endYear=d.get("endYear"), completed=d.get("completed"))
    return f


def compact_seasons(d):
    """Ответ /api/v2.2/films/{id}/seasons → {fetched, items: {сезон: [[серия, ru, en, дата]]}} (cache/seasons.json)."""
    return {
        "fetched": f"{date.today()}",
        "items": {
            str(s["number"]): [[x.get("episodeNumber"), x.get("nameRu"), x.get("nameEn"), x.get("releaseDate")]
                               for x in s.get("episodes") or []]
            for s in (d or {}).get("items") or []
        },
    }


def compact_crew(d):
    """Съёмочная группа из /api/v1/staff: [[id персоны, ru, en, профессия, роль]] по порядку титров."""
    return [
        [p["staffId"], p.get("nameRu") or None, p.get("nameEn") or None, p.get("professionKey"), p.get("description") or None]
        for p in d or []
    ]


def api_keys(cfg):
    """Ключи API (api_keys в config.json; старый вариант — один api_key). Лимит daily_limit — на каждый ключ."""
    return cfg.get("api_keys") or ([cfg["api_key"]] if cfg.get("api_key") else [])


class Kinopoisk:
    """Запросы идут с первого ключа, пока у него есть лимит, затем со следующего. limit, used_today, requests,
    remaining() — суммарно по всем ключам."""

    def __init__(self, cfg):
        self.keys = api_keys(cfg)
        self.key_limit = cfg["daily_limit"]
        self.limit = self.key_limit * len(self.keys)
        self.queries = load_json(CACHE_DIR / "queries.json", {})
        self.films = load_json(CACHE_DIR / "films.json", {})
        self.crews = load_json(CACHE_DIR / "staff.json", {})  # id фильма → [[id персоны, ru, en, профессия, роль]]
        self.seasons_cache = load_json(SEASONS_FILE, {})  # id сериала → {fetched, items: {сезон: [[серия, ru, en, дата]]}}
        self.requests = 0
        self.used = {k: self.quota_used(k) for k in self.keys}  # израсходовано по ключу (с учётом своих запросов)
        self.used_today = sum(self.used.values())

    def save(self):
        save_json(CACHE_DIR / "queries.json", self.queries)
        save_json(CACHE_DIR / "films.json", self.films)
        save_json(CACHE_DIR / "staff.json", self.crews, compact=True)
        save_json(SEASONS_FILE, self.seasons_cache, compact=True)

    @staticmethod
    def _open(key, path, params=None):
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        req = urllib.request.Request(url, headers={"X-API-KEY": key, "Accept": "application/json"})
        return urllib.request.urlopen(req, timeout=30)

    def quota_used(self, key):
        """Бесплатный запрос: сколько запросов ключа уже израсходовано за сутки."""
        with self._open(key, f"/api/v1/api_keys/{key}") as r:
            return json.load(r)["dailyQuota"]["used"]

    def remaining(self):
        return sum(max(0, self.key_limit - u) for u in self.used.values())

    def get(self, path, params=None):
        attempt = 0
        while attempt < 5:
            key = next((k for k in self.keys if self.used[k] < self.key_limit), None)
            if key is None:
                raise QuotaExceeded
            try:
                with self._open(key, path, params) as r:
                    self.requests += 1
                    self.used[key] += 1
                    if self.requests % 20 == 0:
                        self.save()
                    time.sleep(0.1)
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    attempt += 1
                    time.sleep(2 * attempt)
                    continue
                if e.code == 402:  # лимит ключа кончился раньше, чем мы насчитали, — дальше следующим ключом
                    self.used[key] = self.key_limit
                    continue
                if e.code == 404:
                    self.requests += 1
                    self.used[key] += 1
                    return None
                raise
        raise RuntimeError(f"API не отвечает: {path}")

    def search(self, kind, keyword, cached_only=False):
        """Результаты поиска; None, если cached_only и запроса ещё нет в кэше."""
        if cached_only and f"{kind}|{keyword.casefold()}" not in self.queries:
            return None
        return self.exact_search(keyword) if kind == "v22" else self.fuzzy_search(keyword)

    def exact_search(self, keyword):
        """v2.2: поиск по точной подстроке, сразу с рейтингами и постером (1 запрос)."""
        qkey = "v22|" + keyword.casefold()
        if qkey not in self.queries:
            d = self.get("/api/v2.2/films", {"keyword": keyword, "order": "NUM_VOTE"}) or {}
            ids = []
            for it in d.get("items", []):
                fid = str(it["kinopoiskId"])
                if not self.films.get(fid, {}).get("details"):  # карточку с описанием не затираем
                    self.films[fid] = compact_film(it)
                ids.append(it["kinopoiskId"])
            self.queries[qkey] = ids
        return [self.films[str(i)] for i in self.queries[qkey]]

    def fuzzy_search(self, keyword):
        """v2.1: нечёткий поиск, без рейтинга IMDb — детали дозапрашиваются через film()."""
        qkey = "v21|" + keyword.casefold()
        if qkey not in self.queries:
            d = self.get("/api/v2.1/films/search-by-keyword", {"keyword": keyword}) or {}
            res = []
            for f in d.get("films", []):
                y = re.match(r"\d{4}", str(f.get("year") or ""))
                res.append({
                    "id": f["filmId"], "nameRu": f.get("nameRu"), "nameEn": f.get("nameEn"),
                    "nameOriginal": None, "year": int(y.group()) if y else None, "type": f.get("type"),
                })
            self.queries[qkey] = res
        return self.queries[qkey]

    def film(self, kp_id):
        """Данные для сопоставления и отчёта (рейтинги, постер)."""
        f = self.films.get(str(kp_id))
        return f if f and f.get("full") else self.details(kp_id)

    def details(self, kp_id):
        """Карточка фильма v2.2/films/{id}: всё из film() + описание. 1 запрос, один раз на фильм."""
        f = self.films.get(str(kp_id))
        if not f or not f.get("details"):
            d = self.get(f"/api/v2.2/films/{kp_id}")
            if d:
                self.films[str(kp_id)] = f = compact_film(d, kp_id, details=True)
            elif f:
                f["details"] = True  # карточки нет (404) — не запрашивать повторно
        return f

    def extended(self, kp_id):
        """Карточка заново — ради полей, которых нет в старом кэше (длительность, слоган, страна). 1 запрос, один раз."""
        f = self.films.get(str(kp_id))
        if f and not f.get("ext"):
            d = self.get(f"/api/v2.2/films/{kp_id}")
            if d:
                self.films[str(kp_id)] = f = compact_film(d, kp_id, details=True)
            else:
                f["ext"] = True
        return f

    def refresh(self, kp_id):
        """Карточка заново — свежие рейтинги и описание. 1 запрос."""
        d = self.get(f"/api/v2.2/films/{kp_id}")
        if d:
            self.films[str(kp_id)] = compact_film(d, kp_id, details=True)
        elif str(kp_id) in self.films:
            self.films[str(kp_id)]["fetched"] = f"{date.today()}"  # карточки нет — не запрашивать месяц
        return self.films.get(str(kp_id))

    def crew(self, kp_id):
        """Съёмочная группа /api/v1/staff?filmId= — актёры с ролями, режиссёры и т.д. 1 запрос, один раз на фильм."""
        key = str(kp_id)
        if key not in self.crews:
            self.crews[key] = compact_crew(self.get("/api/v1/staff", {"filmId": kp_id}))
        return self.crews[key]

    def seasons(self, kp_id):
        """Сезоны и серии сериала /api/v2.2/films/{id}/seasons. 1 запрос; заново — см. seasons_stale."""
        self.seasons_cache[str(kp_id)] = compact_seasons(self.get(f"/api/v2.2/films/{kp_id}/seasons"))
        return self.seasons_cache[str(kp_id)]

    def seasons_stale(self, kp_id, files):
        """Список серий надо запросить: его нет, или есть файлы новее него (сезон или серия, которых в нём нет —
        сериал ещё выходит), а запрашивали больше недели назад (неделя — если нумерация файлов просто не совпадает
        с Кинопоиском, не запрашивать каждый день)."""
        c = self.seasons_cache.get(str(kp_id))
        if not c:
            return True
        if c["fetched"] > f"{date.today() - timedelta(days=7)}":
            return False
        known = {(int(s), x[0]) for s, eps in c["items"].items() for x in eps}
        return any(f["s"] is not None and (f["s"], n) not in known for f in files for n in f["e"])


def numbers(*names):
    """Номера частей в названиях (арабские и римские): «Rocky V» → {5}."""
    out = set()
    for n in names:
        for tok in norm(n).split():
            if tok.isdigit():
                out.add(int(tok))
            elif tok in ROMAN:
                out.add(ROMAN[tok])
    return out


def name_sims(parsed, cand):
    """Сходство оригинального и русского названий (без бонусов за год и т.п.)."""
    return (max(sim(parsed.orig, cand.get("nameOriginal")), sim(parsed.orig, cand.get("nameEn"))),
            sim(parsed.ru, cand.get("nameRu")))


def agrees(a, *names, prefix=True):
    """Название из файла совпадает с одним из названий на Кинопоиске точно (≥ 0.9) или (prefix=True) как его начало."""
    a = norm(a)
    return bool(a) and any(
        n and (difflib.SequenceMatcher(None, a, norm(n)).ratio() >= 0.9 or prefix and norm(n).startswith(a + " "))
        for n in names
    )


def score(parsed, cand, series=False):
    """series — ищем сериал (папку с сериями): штраф не сериалам, а фильмам; год в имени — часто год сезона."""
    s_orig, s_ru = name_sims(parsed, cand)
    s = max(s_orig, s_ru)
    # Совпали оба названия (или оба — началом названия) — сильнее одного: «Turist (Турист)» → «The Tourist / Турист» 2010,
    # а не одноимённый «Турист» 2021 без оригинального названия; «Abominable (Эверест)» → мультфильм, а не «Everest».
    # Только точное совпадение или начало: «Intouchables» ≈ «The Untouchables» (0.89) — не совпадение.
    if agrees(parsed.orig, cand.get("nameOriginal"), cand.get("nameEn")) and agrees(parsed.ru, cand.get("nameRu")):
        s += 0.05
    # У файла есть русское название, а у кандидата нет — фильм в России не выходил: «Home Alone 2 (Один Дома 2)»
    # → «Один дома 2: Затерянный в Нью-Йорке», а не безвестный «Home Alone 2» 2012 года.
    if parsed.ru and not cand.get("nameRu"):
        s -= 0.15
    # Коллекция полнометражная; одноимённая короткометражка — почти всегда безвестный тёзка
    # («Mr. and Mrs. Smith» 2007, «Ocean's 11» 2017).
    if "короткометражка" in (cand.get("genres") or []):
        s -= 0.3
    if parsed.year and cand.get("year"):
        if abs(parsed.year - cand["year"]) <= 1:
            s += 0.15
        # У сериала год в имени — обычно год сезона: «Resident.Alien.2024.S03» при начале показа в 2021.
        elif not (series and parsed.year > cand["year"] and parsed.year <= (cand.get("endYear") or 9999) + 1):
            s -= 0.3  # полное совпадение названия с чужим годом < порога
    # «Убийца 2» ≠ «Убийца», «Rocky 1» ≠ «Rocky V»; единица необязательна («Rocky 1» = «Rocky»). И обратно: если номер
    # в имени файла есть, у кандидата не должно быть другого — «Миссия Невыполнима 1» ≠ «Миссия: невыполнима 2»
    # (без этого вторая часть выигрывала у первой по похожести названий). Файлы без номера так не проверяются:
    # у кандидата цифры бывают частью названия («2012», «12 стульев»).
    mine = numbers(parsed.orig, parsed.ru)
    theirs = numbers(cand.get("nameOriginal"), cand.get("nameEn"), cand.get("nameRu"))
    if mine - {1} - theirs or (mine and theirs - mine):
        s -= 0.25
    if series:
        s -= 0 if cand.get("type") in SERIES_TYPES else 0.2
    else:
        s -= TYPE_PENALTY.get(cand.get("type"), 0)
    return s


def find_film(kp, variants, series=False):
    """Перебирает поиски, пока не найдётся уверенное совпадение; возвращает лучшее выше порога.
    variants — варианты названия ([Parsed]): у фильма — из имени файла и папки, у сериала — Show.titles.

    Сначала — только по кэшу (бесплатно), затем с запросами к API.
    """
    variants = [p for p in variants if p and (p.orig or p.ru)]
    steps = [(p, "v22", keyword_head(p.ru), False) for p in variants if p.ru]
    steps += [(p, "v22", keyword_head(p.orig), False) for p in variants if p.orig]
    steps += [(p, "v21", p.orig, False) for p in variants if p.orig]
    steps += [(p, "v21", p.ru, False) for p in variants if p.ru]
    # Последняя попытка, только если ничего не нашлось: латиница без русского названия
    # может быть транслитом — «Kalina krasnaya» → «Калина красная».
    translit = [Parsed(None, to_cyrillic(p.orig), p.year) for p in variants if p.orig and not p.ru]
    steps += [(p, "v22", keyword_head(p.ru), True) for p in translit] + [(p, "v21", p.ru, True) for p in translit]

    def run(cached_only):
        """Уверенно (strong) — высокий итог И почти точное совпадение самого названия: бонус за год
        не должен делать уверенным частичное совпадение («Iron Man 3» → «Iron Man 3: The Prologue»)."""
        best, best_s, strong, seen = None, 0.0, False, set()
        for p, kind, kw, last_resort in steps:
            if (kind, kw.casefold()) in seen or (last_resort and best_s >= MATCH_THRESHOLD):
                continue
            seen.add((kind, kw.casefold()))
            cands = kp.search(kind, kw, cached_only)
            # Кандидаты отсортированы по популярности — при равенстве берём первого (самого известного).
            # Не «по оригинальному названию»: у «Пути дракона» и «Хороший, плохой, злой» на Кинопоиске
            # оригиналы китайский/итальянский, и английское название совпадает только у безвестных тёзок.
            for c in cands or []:
                s = score(p, c, series)
                if s > best_s:
                    best, best_s = c, s
                    # Если в имени файла оба названия — уверенно, только когда совпали оба, и точно, а не началом:
                    # иначе «Golden Eye (Золотой Глаз)» останавливался на «Золотом глазе» 1948 года, а «Pearl Harbor»
                    # — на документальном «Перл Харбор. Эхо трагедии», не доходя до нужного фильма.
                    if p.orig and p.ru:
                        strong = s >= STRONG_MATCH \
                            and agrees(p.orig, c.get("nameOriginal"), c.get("nameEn"), prefix=False) \
                            and agrees(p.ru, c.get("nameRu"), prefix=False)
                    else:
                        strong = s >= STRONG_MATCH and max(name_sims(p, c)) >= 0.9
            if strong:
                break
        return best, best_s, strong

    best, best_s, strong = run(cached_only=True)
    if not strong:
        try:
            best, best_s, _ = run(cached_only=False)
        except QuotaExceeded:
            if best_s < MATCH_THRESHOLD:
                raise
    if best_s < MATCH_THRESHOLD:
        return None
    return best["id"] if kp.film(best["id"]) else None


# ---------------------------------------------------------------- отчёт

def md_escape(s):
    return str(s).replace("|", "\\|").replace("[", "\\[").replace("]", "\\]")


def nobr(s):
    """Запрет переноса внутри ячейки: иначе узкие колонки рвут «2003» на «200 / 3»."""
    return f"<nobr>{s}</nobr>"


def fmt_rating(v):
    return f"{float(v):.1f}" if v not in (None, "", 0) else "—"


def short_text(s, limit=250):
    """Краткое описание: целые предложения до limit символов, иначе обрезка по слову с «…»."""
    s = " ".join((s or "").split())
    if len(s) <= limit:
        return s
    cut = s[:limit]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 100 else cut.rsplit(" ", 1)[0] + "…"


def download_poster(film):
    path = POSTERS_DIR / f"{film['id']}.jpg"
    if path.exists():
        return path
    if not film.get("poster") or "no-poster" in film["poster"]:  # заглушка Кинопоиска — постера нет
        return None
    try:
        with urllib.request.urlopen(film["poster"], timeout=30) as r:
            data = r.read()
    except (urllib.error.URLError, TimeoutError):
        return None
    POSTERS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


TABLE_HEADER = [
    f"| № | {nobr('Постер')} | Оригинальное название | Русское название | Год | Жанр | Описание"
    " | Рейтинг (IMDb / КП) | Файл |",
    "|---|--------|-----------------------|------------------|-----|------|----------|---------------------|------|",
]


def build_table(cfg, items, resolved, films, display):
    """Строки таблицы одного источника. display: ключ → {"orig", "ru"} — своя строка со своими названиями."""
    rows = {}
    for it in items:
        kp_id = resolved.get(it.key)
        key = f"show:{it.key}" if it.key in display else f"kp{kp_id}" if kp_id else f"file:{it.key}"
        rows.setdefault(key, {"id": kp_id, "items": []})["items"].append(it)

    table = []
    for row in rows.values():
        film = films.get(str(row["id"])) if row["id"] else None
        p = row["items"][0].parsed
        show = display.get(row["items"][0].key, {})
        if film:
            orig = show.get("orig") or film.get("nameOriginal") or film.get("nameEn") or film.get("nameRu")
            ru = show.get("ru") or film.get("nameRu")
            year = film.get("year")
            genres = ", ".join(film.get("genres", [])[:3])
            descr = short_text(film.get("description"))
            rating = f"{fmt_rating(film.get('ratingImdb'))} / {fmt_rating(film.get('ratingKinopoisk'))}"
            poster_path = download_poster(film)
            poster = f'<img src="posters/{poster_path.name}" width="60">' if poster_path else "—"
        else:
            orig, ru, year, genres, descr, rating, poster = p.orig or p.ru, p.ru, p.year, "", "", "— / —", "—"
        links = "<br>".join(
            f"[{md_escape(it.name + ('/' if it.kind == 'disc' else ''))}]"
            f"(smb://{cfg['server']}/{urllib.parse.quote(it.key, safe='/')})"
            for it in sorted(row["items"], key=lambda i: i.rel)
        )
        table.append({
            "sort": norm(orig or ru or row["items"][0].name),
            "cells": [
                poster, md_escape(orig or "—"), md_escape(ru or "—"), nobr(year or "—"),
                md_escape(genres or "—"), md_escape(descr or "—"), rating, links,
            ],
        })
    table.sort(key=lambda r: r["sort"])
    return ["| " + " | ".join(str(c) for c in [n, *r["cells"]]) + " |" for n, r in enumerate(table, 1)]


def file_title(films, kp_id, show, fallback):
    """Название файла для раздела «Изменения»: «Титаник (1997)», для ненайденных — имя файла."""
    film = films.get(str(kp_id)) if kp_id else None
    if not film:
        return fallback
    title = (show or {}).get("ru") or film.get("nameRu") or film.get("nameOriginal") or fallback
    return f"{title} ({film['year']})" if film.get("year") else title


def load_prev_state(cfg, films, overrides):
    """Файлы прошлого отчёта. Первый раз — из matches.json прошлого прогона (до его перезаписи)."""
    state = load_json(STATE_FILE, None)
    if state is not None:
        return state
    matches_path = CACHE_DIR / "matches.json"
    if not matches_path.exists():
        return None
    tz = timezone(timedelta(hours=cfg.get("utc_offset", 0)))
    files = {}
    for key, kp_id in load_json(matches_path, {}).items():
        ov = overrides.get(key)
        show = ov.get("show") if isinstance(ov, dict) else None
        files[key] = file_title(films, kp_id, show, key.rsplit("/", 1)[-1])
    return {"time": f"{datetime.fromtimestamp(matches_path.stat().st_mtime, tz):%d.%m.%Y %H:%M}", "files": files}


def changes_lines(cfg, changes, prev_time):
    """Раздел отчёта: какие файлы появились и пропали по сравнению с прошлым отчётом."""
    lines = ["", "## Изменения с прошлого отчёта", "", f"Сравнение с отчётом от {prev_time}."]
    if not any(added or removed for _, added, removed in changes):
        return lines + ["", "Изменений нет."]
    for share, added, removed in changes:
        head = f"**\\\\{cfg['server']}\\{share}:** "
        if not (added or removed):
            lines += ["", head + "без изменений."]
            continue
        lines += ["", head + f"добавлено {len(added)}, удалено {len(removed)}."]
        for label, entries in (("Добавлено", added), ("Удалено", removed)):
            if entries:
                lines += ["", f"{label}:", ""]
                for title, key in entries:
                    rel = key.split("/", 1)[1]
                    same = title == rel.rsplit("/", 1)[-1]  # не найден на Кинопоиске — название = имя файла
                    lines.append(f"- `{rel}`" if same else f"- {md_escape(title)} — `{rel}`")
    return lines


def build_report(cfg, sections, resolved, films, display, now, changes=None, prev_time=None):
    """sections — [(share, items)]: по таблице на каждый источник, формат таблиц одинаковый."""
    tables = [(share, build_table(cfg, items, resolved, films, display)) for share, items in sections]
    total = sum(len(rows) for _, rows in tables)

    lines = ["# База фильмов", "", f"**Отчёт сформирован:** {now:%d.%m.%Y %H:%M}", "", f"**Найдено фильмов:** {total}"]
    if changes is not None:
        lines += changes_lines(cfg, changes, prev_time)
    for share, rows in tables:
        lines += ["", f"## \\\\{cfg['server']}\\{share}", "", f"**Фильмов:** {len(rows)}", "", *TABLE_HEADER, *rows]
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"{now:%Y-%m-%d_%H-%M-%S}_Movie_DB.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, [(share, len(rows)) for share, rows in tables]


# ---------------------------------------------------------------- данные для сайта

# Профессия на Кинопоиске → группа в каталоге; актёров и продюсеров — только первых (по порядку титров).
CREW_GROUPS = {"DIRECTOR": "d", "ACTOR": "a", "WRITER": "w", "OPERATOR": "o", "COMPOSER": "c", "PRODUCER": "p"}
CREW_LIMITS = {"a": 25, "p": 5}


def age_label(v):
    """«age18» → «18+»."""
    m = re.search(r"\d+", v or "")
    return f"{m.group()}+" if m else None


def entry_key(kp_id, show, item_key):
    """Ключ карточки на сайте (в адресе страницы, в отметках «просмотрено»): id Кинопоиска,
    для строк со своими названиями (переводы Гоблина) — id + хэш названий, для ненайденных — хэш пути."""
    if kp_id and show:
        return f"{kp_id}-{zlib.crc32(json.dumps(show, ensure_ascii=False, sort_keys=True).encode()):08x}"
    return str(kp_id) if kp_id else f"f-{zlib.crc32(item_key.encode()):08x}"


def film_entry(key, kp_id, film, show, crew_list, persons):
    """Запись фильма в каталоге сайта (без файлов). Нужна и build_catalog, и server.py (кнопка «Обновить»).
    crew_list — None, если съёмочная группа ещё не запрошена; persons дополняется её участниками: id → [ru, en]."""
    e = {
        "key": key, "id": kp_id,
        "ru": show.get("ru") or film.get("nameRu"),
        "orig": show.get("orig") or film.get("nameOriginal") or film.get("nameEn"),
        "year": film.get("year"), "genres": film.get("genres", []),
        "countries": film.get("countries", []), "len": film.get("filmLength"),
        "slogan": film.get("slogan"), "age": age_label(film.get("ratingAgeLimits")),
        "imdb": film.get("ratingImdb") or None, "kp": film.get("ratingKinopoisk") or None,
        "desc": film.get("fullDescription") or film.get("description"),
        "poster": bool(download_poster(film)),
        "ext": bool(film.get("ext")), "staff": crew_list is not None,
    }
    crew = {}
    for pid, ru, en, prof, role in crew_list or []:
        g = CREW_GROUPS.get(prof)
        lst = crew.setdefault(g, []) if g else None
        if lst is None or len(lst) >= CREW_LIMITS.get(g, 10) or any(x[0] == pid for x in lst):
            continue
        lst.append([pid, role] if g == "a" else [pid])
        persons.setdefault(str(pid), [ru, en])
    e["crew"] = {g: [x if g == "a" else x[0] for x in lst] for g, lst in crew.items()}
    return e


def priority_persons(catalog):
    """Чьи биографии догружать в фоне (server.py): режиссёры, первые 5 актёров каждого фильма (и сериала) и все,
    кто есть в 2+ фильмах коллекции. Порядок: режиссёры, затем по числу фильмов, затем по месту в титрах."""
    count, directors, billing = Counter(), set(), {}
    for e in [*catalog.get("films", []), *catalog.get("series", [])]:
        crew = e.get("crew") or {}
        for pid in set(crew.get("d", [])) | {a[0] for a in crew.get("a", [])}:
            count[pid] += 1
        directors.update(crew.get("d", []))
        for i, a in enumerate(crew.get("a", [])[:5]):
            billing[a[0]] = min(billing.get(a[0], 99), i)
    chosen = directors | set(billing) | {p for p, n in count.items() if n >= 2}
    return sorted(chosen, key=lambda p: (p not in directors, -count[p], billing.get(p, 99), p))


def place_seasons(files, seasons):
    """Сезон файлам без него (s = None) — по списку серий Кинопоиска: один сезон или сквозная нумерация
    («Реальные пацаны» 01–51 → 1–3 сезоны). Без списка — 1-й, если других файлов 1-го сезона у сериала нет."""
    unknown = [f for f in files if f["s"] is None and f["e"]]
    counts = sorted((int(s), len(eps)) for s, eps in (seasons or {}).items() if int(s) > 0)  # 0 — спецвыпуски
    if counts:
        for f in unknown:
            done = 0
            for s, n in counts:
                if f["e"][0] <= done + n:
                    f["s"], f["e"] = s, [x - done for x in f["e"]]
                    break
                done += n
    elif not any(f["s"] == 1 for f in files):
        for f in unknown:
            f["s"] = 1


def match_titles(files, seasons):
    """Номер серии — по названию, если нумерация файлов разошлась со списком Кинопоиска: в 6 сезоне «Доктора Хауса»
    двухчасовой «Broken» в раздаче — серии 1–2, а на Кинопоиске одна, и все следующие файлы на 1 больше; у «Бена и Холли»
    другой порядок серий. Название файла должно однозначно совпасть с другой серией сезона и не совпасть со своей.
    Файл без названия (или не совпавший ни с одной) сдвигается, как соседи, если сдвиг у них с обеих сторон одинаковый."""
    by_season = {}
    for f in files:
        if f["s"] is not None and len(f["e"]) == 1:
            by_season.setdefault(f["s"], []).append(f)
    for s, fs in by_season.items():
        eps = [x for x in (seasons or {}).get(str(s)) or [] if x[0]]  # 0 — спецвыпуск
        if not eps:
            continue
        fs.sort(key=lambda f: f["e"][0])
        shift = [None] * len(fs)  # 0 — название совпало со своей серией
        for i, f in enumerate(fs):
            if not f["t"]:
                continue
            if any(x[0] == f["e"][0] and agrees(f["t"], x[1], x[2]) for x in eps):
                shift[i] = 0
                continue
            hits = [x[0] for x in eps if agrees(f["t"], x[1], x[2])]
            if len(hits) == 1:
                shift[i] = hits[0] - f["e"][0]
        for i in range(len(fs)):
            if shift[i] is None:
                prev = next((d for d in reversed(shift[:i]) if d is not None), None)
                if prev is not None and prev == next((d for d in shift[i + 1:] if d is not None), None):
                    shift[i] = prev
        for f, d in zip(fs, shift):
            if d:
                f["e"] = [f["e"][0] + d]


def arrange_episodes(e):
    """Сезоны и номера файлов сериала — по списку серий Кинопоиска (eps), файлы — по порядку серий. Нужна и server.py
    («Обновить»): там файлы уже разложены по прошлому списку, повторный проход по новому их только поправляет."""
    place_seasons(e["files"], e["eps"])
    match_titles(e["files"], e["eps"])
    e["files"].sort(key=lambda f: (f["s"] is None, f["s"] or 0, f["e"] or [9999], f["src"], f["rel"]))


def series_entries(shows, show_ids, films, crews, seasons, persons, seen, today, first):
    """Записи сериалов для каталога: папки с сериями одного сериала (по id Кинопоиска; не найденные — по папке
    сериала) сводятся в одну. Файл: {src, rel, size, mtime, seen, s — сезон, e — [серии], t — название из имени}.
    eps — список серий с Кинопоиска {сезон: [[серия, ru, en, дата]]} или None. first — первый прогон с сериалами:
    их файлы — не «новинки»."""
    entries = {}
    for sh in shows:
        kp_id = show_ids.get(sh.key)
        folder_key = f"s-{zlib.crc32(f'{sh.source}/{sh.root}'.encode()):08x}"  # пока не найден на Кинопоиске
        key = f"s{kp_id}" if kp_id else folder_key
        e = entries.get(key)
        if e is None:
            film = films.get(str(kp_id)) if kp_id else None
            if film:
                e = film_entry(key, kp_id, film, {}, crews.get(str(kp_id)), persons)
                e.update(endYear=film.get("endYear"), completed=film.get("completed"))
            else:  # не найден (или лимит кончился) — название из имени папки сериала
                name = sh.root.rsplit("/", 1)[-1]
                t = show_title(name)[0] or (sh.titles[0] if sh.titles else Parsed(None, name, None))
                e = {"key": key, "id": None, "ru": t.ru, "orig": t.orig, "year": t.year, "genres": [], "crew": {}}
            e.update(type="series", files=[], alt=[], alias=[],
                     eps=(seasons.get(str(kp_id)) or {}).get("items") if kp_id else None)
            entries[key] = e
        if folder_key != key and folder_key not in e["alias"]:
            e["alias"].append(folder_key)  # прежний ключ: server.py переносит с него позицию и отметки
        for t in sh.titles:  # для поиска на сайте: «House MD», «Lekvidacija», «Severance / Разделение»
            alt = " / ".join(x for x in (t.orig, t.ru) if x)
            if alt not in e["alt"]:
                e["alt"].append(alt)
        for ep in sh.episodes:
            k = f"{sh.source}/{ep.rel}"
            if k not in seen:
                seen[k] = None if first else today
            e["files"].append({"src": sh.source, "rel": ep.rel, "disc": False, "size": ep.size, "mtime": ep.mtime,
                               "seen": seen[k], "s": ep.season, "e": ep.eps, "t": ep.title})
    for e in entries.values():
        e["alias"] = [a for a in e["alias"] if a not in entries]  # часть сериала ещё не найдена — это живая запись
        arrange_episodes(e)
        dates = [f["seen"] for f in e["files"] if f["seen"]]
        e["added"] = min(dates) if dates else None
    return sorted(entries.values(), key=lambda e: norm(e.get("orig") or e.get("ru") or e["files"][0]["rel"]))


def build_catalog(cfg, sections, resolved, films, display, crews, now, prev, issues, shows=(), show_ids=None,
                  seasons=None):
    """cache/catalog.json: один фильм — одна запись (с файлами из всех источников), съёмочная группа, персоны;
    сериалы — отдельным списком series (series_entries)."""
    seen = load_json(SEEN_FILE, None)
    if seen is None:  # первый раз: всё, что было в прошлом отчёте, — «давно», новое — сегодня
        seen = {k: None for k in (prev or {}).get("files", {})}
    today = f"{now:%Y-%m-%d}"
    entries, persons = {}, {}
    for share, section in sections:
        for it in section:
            if it.key not in seen:
                seen[it.key] = today if prev else None
            kp_id = resolved.get(it.key)
            show = display.get(it.key) or {}
            key = entry_key(kp_id, show, it.key)
            if key not in entries:
                film = films.get(str(kp_id)) if kp_id else None
                if film:
                    e = film_entry(key, kp_id, film, show, crews.get(str(kp_id)), persons)
                else:
                    p = it.parsed
                    e = {"key": key, "id": None, "ru": p.ru, "orig": p.orig, "year": p.year, "genres": [], "crew": {}}
                e["files"] = []
                entries[key] = e
            entries[key]["files"].append({
                "src": share, "rel": it.rel, "disc": it.kind == "disc",
                "size": it.size, "mtime": it.mtime, "seen": seen[it.key],
            })
    series = series_entries(shows, show_ids or {}, films, crews, seasons or {}, persons, seen, today,
                            first=not (prev or {}).get("series"))
    # Файлы, которых больше нет, забываем (вернутся — будут новыми); несканированные источники не трогаем.
    scanned = {share for share, _ in sections}
    current = {it.key for _, section in sections for it in section}
    current |= {f"{f['src']}/{f['rel']}" for e in series for f in e["files"]}
    seen = {k: v for k, v in seen.items() if k in current or k.split("/", 1)[0] not in scanned}
    for e in entries.values():
        e["files"].sort(key=lambda f: (f["src"], f["rel"]))
        dates = [f["seen"] for f in e["files"] if f["seen"]]
        e["added"] = min(dates) if dates else None
    count = lambda lst, share: sum(1 for e in lst if any(f["src"] == share for f in e["files"]))
    catalog = {
        "time": f"{now:%d.%m.%Y %H:%M}",
        "server": cfg["server"],
        "sources": [{"share": share, "count": count(entries.values(), share), "series": count(series, share)}
                    for share, _ in sections],
        "films": sorted(entries.values(), key=lambda e: norm(e.get("orig") or e.get("ru") or e["files"][0]["rel"])),
        "series": series,
        "persons": persons,
        "issues": issues,
    }
    save_json(CATALOG_FILE, catalog, compact=True)
    save_json(SEEN_FILE, seen)
    return catalog


def save_history(now, counts, changes, prev_time, requests, report, auto=False, series=None):
    """Журнал прогонов для сайта (свежие сверху). auto — запущен сайтом сам, после сброса лимита.
    series — изменения сериалов по источникам (series_changes)."""
    history = load_json(HISTORY_FILE, [])
    history.insert(0, {
        "time": f"{now:%d.%m.%Y %H:%M}", "prevTime": prev_time, "report": report, "requests": requests, "auto": auto,
        "counts": dict(counts),
        "changes": [{"share": share, "added": added, "removed": removed,
                     **(dict(zip(("seriesAdded", "seriesRemoved", "seriesMoved"), series[share])) if share in (series or {}) else {})}
                    for share, added, removed in changes or []],
    })
    save_json(HISTORY_FILE, history[:200])


def series_file(v):
    """Файл серии в last_run.json → (сериал, сезон, [серии], ключ карточки). До 21.10 там была подпись
    «Доктор Хаус · 6 сезон, 1–2 серия» — из неё берётся что можно (ключа нет)."""
    if isinstance(v, list):
        return tuple(v)
    title, _, rest = v.partition(" · ")
    m = re.fullmatch(r"(\S+) сезон, (.+) серия", rest)
    eps = []
    for part in (m[2] if m else "").split(", "):
        a, _, b = part.partition("–")
        if a.isdigit():
            eps += range(int(a), int(b or a) + 1)
    return title, int(m[1]) if m and m[1].isdigit() else None, eps, None


def series_changes(prev, cur, shares):
    """Что добавилось, пропало и переехало у сериалов — для журнала: источник → (добавлено, удалено, перенесено). Файлы
    серий сводятся по сериалу и папке: {title, folder, key, n — файлов, eps — «2 сезон: 1–7»}; перенос — те же серии
    того же сериала пропали в одной папке и появились в другой (+ from — «Downloads/папка»). Нет прошлого прогона
    с сериалами — None."""
    if not (prev or {}).get("series"):
        return None
    old = {k: series_file(v) for k, v in prev["series"].items()}
    cur = {k: series_file(v) for k, v in cur.items()}

    def groups(keys, files):
        out = {}
        for k in sorted(keys):
            title, season, eps, key = files[k]
            folder = k.split("/", 1)[1].rsplit("/", 1)[0]
            g = out.setdefault((title, folder), {"title": title, "folder": folder, "key": key, "n": 0, "seasons": {}})
            g["n"] += 1
            g["seasons"].setdefault(season, []).extend(eps)
        for g in out.values():
            seasons = g.pop("seasons")
            g["eps"] = "; ".join((f"{s} сезон: " if s is not None else "серии ") + num_ranges(seasons[s])
                                 for s in sorted(seasons, key=lambda s: (s is None, s or 0)) if seasons[s])
        return list(out.values())

    result = {}
    for share in shares:
        was = {k for k in old if k.split("/", 1)[0] == share}
        now = {k for k in cur if k.split("/", 1)[0] == share}
        result[share] = (groups(now - was, cur), groups(was - now, old), [])
    for share, (_, removed, _) in result.items():  # переносы — и между источниками
        for r in removed[:]:
            dest = next(((s, a) for s, (added, _, _) in result.items() for a in added
                         if (a["title"], a["n"], a["eps"]) == (r["title"], r["n"], r["eps"])), None)
            if dest:
                result[dest[0]][0].remove(dest[1])
                removed.remove(r)
                result[dest[0]][2].append({**dest[1], "from": f"{share}/{r['folder']}"})
    return result


# ---------------------------------------------------------------- main

def num_ranges(nums):
    """[1, 2, 3, 5, 6] → «1–3, 5, 6»."""
    runs = []
    for n in sorted(set(nums)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}–{b}" if b > a + 1 else f"{a}, {b}" if b > a else f"{a}" for a, b in runs)


def print_shows(shows, loose):
    """--dry-run: разбор сериалов — по папке сериала: папки с сериями, варианты названия, сезоны и номера серий."""
    roots = {}
    for sh in shows:
        roots.setdefault((sh.source, sh.root), []).append(sh)
    no_season = no_num = dups = 0
    for (source, root), units in roots.items():
        print(f"\nСЕРИАЛ  {source}/{root}")
        for sh in units:
            names = " | ".join(" / ".join(x for x in (t.orig, t.ru) if x) + (f" ({t.year})" if t.year else "")
                               for t in sh.titles)
            seasons = {}
            for ep in sh.episodes:
                seasons.setdefault(ep.season, []).append(ep)
            parts = []
            for s, eps in seasons.items():
                nums = [n for ep in eps for n in ep.eps]
                txt = f"сезон {s if s is not None else '?'}: {num_ranges(nums) or '—'} ({len(eps)} ф.)"
                twice = [n for n, c in Counter(nums).items() if c > 1]
                if twice:
                    txt += f", повторы: {num_ranges(twice)}"
                    dups += 1
                if s is None:
                    no_season += len(eps)
                parts.append(txt)
            sample = next((ep.title for ep in sh.episodes if ep.title), None)
            print(f"  {sh.rel[len(root) + 1:] or '.'}/  [{names}]")
            print(f"      {'; '.join(parts)}" + (f"  — «{sample}»" if sample else ""))
            for ep in sh.episodes:
                if not ep.eps:
                    no_num += 1
                    print(f"      без номера: {ep.rel.rsplit('/', 1)[-1]}" + (f"  — «{ep.title}»" if ep.title else ""))
    for path, why in loose:
        print(f"\nНЕ РАЗОБРАНО  {path} — {why}")
    print(f"\nСериалы: папок сериалов {len(roots)}, папок с сериями {len(shows)}, файлов {sum(len(s.episodes) for s in shows)};"
          f" без сезона {no_season}, без номера {no_num}, папок с повторами номеров {dups}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="только просканировать и показать разбор имён, без API")
    ap.add_argument("--report", action="store_true", help="сформировать Markdown-отчёт в reports/ (без него — только каталог для сайта)")
    ap.add_argument("--auto", action="store_true", help="запуск автодогрузкой сайта (пометка в журнале)")
    args = ap.parse_args()

    cfg = json.loads((VAR_DIR / "config.json").read_text(encoding="utf-8"))
    overrides = load_json(VAR_DIR / "overrides.json", {})
    film_dirs = {k for k, v in overrides.items() if v == "film"}
    sections = []  # [(share, items)] — порядок источников из config.json = порядок таблиц в отчёте
    shows, loose = [], []  # сериалы: [Show], [(путь, почему не разобран)]
    for src in cfg["sources"]:
        if not src.get("enabled", True):
            continue
        scanner = Scanner(cfg, src["share"], film_dirs)
        sections.append((src["share"], scanner.scan()))
        shows += scanner.shows
        loose += [(f"{src['share']}/{rel}", why) for rel, why in scanner.loose]
        print(f"{src['share']}: найдено видео {len(scanner.items)}, серий {sum(len(s.episodes) for s in scanner.shows)}"
              f" (папок с сериями {len(scanner.shows)})")
        if scanner.small:
            print(f"  пропущено видео меньше {FILM_MIN_SIZE // 10**6} МБ (клипы, ролики): {len(scanner.small)}")
            for rel, size in scanner.small:
                print(f"    – {src['share']}/{rel} ({size / 10**6:.0f} МБ)")
        if args.dry_run:
            for it in scanner.items:
                fb = f"  ⇐ {it.fallback}" if it.fallback else ""
                print(f"{it.kind:4}  {it.key}\n      → {it.parsed}{fb}")
    if args.dry_run:
        print_shows(shows, loose)
        return
    items = [it for _, section in sections for it in section]

    kp = Kinopoisk(cfg)
    if kp.keys:
        print(f"Лимит API: израсходовано сегодня {kp.used_today} из {kp.limit}")
    else:
        print("Ключа API Кинопоиска нет — каталог только из файлов, без постеров и описаний "
              "(ключ — админка → «Ключи API», затем обновить каталог ещё раз)")
    prev = load_prev_state(cfg, kp.films, overrides)  # прошлый отчёт; до перезаписи matches.json
    prev_run = load_json(LAST_RUN_FILE, None) or prev  # прошлый прогон (до появления last_run.json — прошлый отчёт)
    # Фильмы и сериалы, сопоставленные прошлым прогоном; остальные — новые, запросы по ним первыми.
    known = {*load_json(CACHE_DIR / "matches.json", {}).values(), *load_json(CACHE_DIR / "series_matches.json", {}).values()}

    # Сопоставление каждый раз пересчитывается: ответы API берутся из кэша, запросы идут только за новым.
    resolved, display, skipped, unmatched, pending = {}, {}, set(), [], []
    all_shows, shows = shows, []  # shows — без помеченных "skip"
    show_ids, unmatched_shows, pending_shows = {}, [], []
    try:
        for it in items:
            ov = overrides.get(it.key)
            if ov == "skip":
                skipped.add(it.key)
                continue
            forced_id = ov if isinstance(ov, int) else ov.get("id") if isinstance(ov, dict) else None
            if isinstance(ov, dict):
                if ov.get("show"):
                    display[it.key] = ov["show"]
                if not forced_id:
                    it.parsed, it.fallback = Parsed(ov.get("orig"), ov.get("ru"), ov.get("year")), None
            try:
                if forced_id:
                    resolved[it.key] = forced_id if kp.film(forced_id) else None
                else:
                    resolved[it.key] = find_film(kp, [it.parsed, it.fallback])
                if not resolved[it.key]:
                    unmatched.append(it)
            except QuotaExceeded:
                pending.append(it)

        # Сериалы: каждая папка с сериями ищется отдельно, сезоны одного сериала сводятся в каталоге по id.
        # Ручное исправление — на папку с сериями или на папку всего сериала (тогда на все её сезоны).
        for sh in all_shows:
            ov = overrides.get(sh.key, overrides.get(f"{sh.source}/{sh.root}"))
            if ov == "skip":
                continue
            shows.append(sh)
            forced_id = ov if isinstance(ov, int) else ov.get("id") if isinstance(ov, dict) else None
            if isinstance(ov, dict) and not forced_id:
                sh.titles = [Parsed(ov.get("orig"), ov.get("ru"), ov.get("year"))]
            try:
                if forced_id:
                    show_ids[sh.key] = forced_id if kp.film(forced_id) else None
                else:
                    show_ids[sh.key] = find_film(kp, sh.titles, series=True)
                if not show_ids[sh.key]:
                    unmatched_shows.append(sh)
            except QuotaExceeded:
                pending_shows.append(sh)

        # Дозапросы — по приоритету (решение пользователя 21.10), сопоставление уже выше:
        #   1) новые фильмы и сериалы (не было в прошлом прогоне) — всё, что по ним нужно;
        #   2) дозаполнение карточек с неполной информацией;
        #   3) биографии персон — server.py после прогона; 4) свежие рейтинги — когда загружено всё остальное.
        # В группе: описание (карточка; первыми — без жанра, старый кэш) → список серий (без него не разложить серии
        # по сезонам и не назвать) → съёмочная группа → карточка заново ради длительности/слогана/страны (старый кэш
        # их не хранил). Описания и списки серий — до нуля, остальное — с запасом site_reserve (SITE_RESERVE) для сайта.
        episodes_of = {}  # id сериала → [(сезон, серии)] файлов: есть ли в списке Кинопоиска всё, что лежит на дисках
        for sh in shows:
            if show_ids.get(sh.key):
                episodes_of.setdefault(show_ids[sh.key], []).extend({"s": ep.season, "e": ep.eps} for ep in sh.episodes)
        reserve = cfg.get("site_reserve", SITE_RESERVE)

        def fill(todo, fetch, label, reserve=0):
            done = 0
            while todo and kp.remaining() > reserve:
                try:
                    fetch(todo[0])
                except QuotaExceeded:
                    break
                todo.pop(0)
                done += 1
                if done % 50 == 0:
                    print(f"{label}: {done}, осталось {len(todo)}", flush=True)

        ids = sorted({k for k in [*resolved.values(), *show_ids.values()] if k})
        no_details, no_seasons, no_crew, no_ext = [], [], [], []
        for group in ([k for k in ids if k not in known], [k for k in ids if k in known]):
            todo = sorted((k for k in group if not kp.films.get(str(k), {}).get("details")),
                          key=lambda k: (bool(kp.films.get(str(k), {}).get("genres")), k))
            fill(todo, kp.details, "Описания")
            no_details += todo
            todo = [k for k in group if k in episodes_of and kp.seasons_stale(k, episodes_of[k])]
            fill(todo, kp.seasons, "Списки серий")
            no_seasons += todo
            todo = [k for k in group if str(k) not in kp.crews]
            fill(todo, kp.crew, "Съёмочная группа", reserve)
            no_crew += todo
            todo = [k for k in group if not kp.films.get(str(k), {}).get("ext")]
            fill(todo, kp.extended, "Длительность и слоган", reserve)
            no_ext += todo
        # После них server.py догружает биографии (priority_persons). Когда загружено и это, остаток лимита —
        # на свежие рейтинги: карточки старше CARD_MAX_AGE дней, самые старые первыми.
        cached = load_json(PERSONS_FILE, {})
        missing_bios = [p for p in priority_persons(load_json(CATALOG_FILE, {})) if str(p) not in cached]
        cutoff = f"{date.today() - timedelta(days=CARD_MAX_AGE)}"
        fetched = lambda k: kp.films.get(str(k), {}).get("fetched") or ""
        old_cards = sorted((k for k in ids if fetched(k) < cutoff), key=fetched)
        if not (no_crew or no_ext or missing_bios):
            fill(old_cards, kp.refresh, "Обновление карточек (рейтинги)", reserve)
    finally:
        kp.save()
        save_json(CACHE_DIR / "matches.json", resolved)
        save_json(CACHE_DIR / "series_matches.json", show_ids)

    sections = [(share, [it for it in section if it.key not in skipped]) for share, section in sections]

    # Что появилось и пропало — по файлам, в каждом сканируемом источнике: для журнала сайта — с прошлого прогона,
    # для отчёта — с прошлого отчёта.
    current = {
        it.key: file_title(kp.films, resolved.get(it.key), display.get(it.key), it.name)
        for _, section in sections for it in section
    }

    def diff(base):
        if not base:
            return None
        out = []
        for share, section in sections:
            prev_keys = {k for k in base["files"] if k.split("/", 1)[0] == share}
            cur_keys = {it.key for it in section}
            out.append((share,
                        sorted((current[k], k) for k in cur_keys - prev_keys),
                        sorted((base["files"][k], k) for k in prev_keys - cur_keys)))
        return out

    changes = diff(prev_run)
    now = datetime.now(timezone(timedelta(hours=cfg.get("utc_offset", 0))))
    state = {"time": f"{now:%d.%m.%Y %H:%M}", "files": current}
    path = None
    if args.report:
        path, _ = build_report(cfg, sections, resolved, kp.films, display, now, diff(prev), prev and prev["time"])
        save_json(STATE_FILE, state)

    # Ручные исправления, файлов (или папок для "film") которых больше нет: удалены, переименованы или перенесены.
    # У сериалов исправление — на папку с сериями или на папку сериала.
    scanned = {share for share, _ in sections}
    all_keys = {it.key for it in items} | {k for sh in all_shows for k in (sh.key, f"{sh.source}/{sh.root}")}
    all_keys |= {f"{sh.source}/{ep.rel}" for sh in all_shows for ep in sh.episodes}
    stale = [
        k for k, v in overrides.items()
        if k.split("/", 1)[0] in scanned
        and (not any(x.startswith(k + "/") for x in all_keys) if v == "film" else k not in all_keys)
    ]

    issues = {"unmatched": [it.key for it in unmatched], "pending": [it.key for it in pending], "stale": stale,
              "unmatchedShows": [sh.key for sh in unmatched_shows], "pendingShows": [sh.key for sh in pending_shows]}
    catalog = build_catalog(cfg, sections, resolved, kp.films, display, kp.crews, now, prev_run, issues,
                            shows, show_ids, kp.seasons_cache)
    # Файлы серий: файл → [сериал, сезон, [серии], ключ карточки] — для журнала сайта (что добавилось/пропало) и для
    # build_catalog (первый прогон с сериалами — их файлы не «новинки»).
    state["series"] = {f"{f['src']}/{f['rel']}": [e.get("ru") or e.get("orig"), f["s"], f["e"], e["key"]]
                       for e in catalog["series"] for f in e["files"]}
    shows_changed = series_changes(prev_run, state["series"], scanned)
    save_json(LAST_RUN_FILE, state)
    counts = [(s["share"], s["count"]) for s in catalog["sources"]]
    save_history(now, counts, changes, prev_run and prev_run["time"], kp.requests, path and path.name, args.auto,
                 shows_changed)

    print(f"Запросов к API за запуск: {kp.requests} (всего сегодня {kp.used_today + kp.requests} из {kp.limit})")
    print(f"Не найдено на Кинопоиске: {len(unmatched)}")
    for it in unmatched:
        print(f"  ? {it.key}  → {it.parsed}")
    if pending:
        print(f"Лимит исчерпан, не обработано: {len(pending)} — запустите повторно завтра" if kp.keys
              else f"Без ключа API не сопоставлено с Кинопоиском: {len(pending)}")
    if no_details:
        print(f"Без описания: {len(no_details)} фильмов — дозапросятся при следующих запусках")
    if no_crew or no_ext:
        print(f"Для сайта не запрошено: съёмочная группа — {len(no_crew)}, длительность и слоган — {len(no_ext)}"
              " (дозапросятся при следующих запусках)")
    if missing_bios:
        print(f"Биографий без загрузки (приоритетные): {len(missing_bios)} — их догружает сайт после прогона")
    elif old_cards:
        print(f"Карточек старше {CARD_MAX_AGE} дней (рейтинги): {len(old_cards)} — обновятся следующими запусками")
    if changes:
        for share, added, removed in changes:
            if added or removed:
                print(f"Изменения в {share}: добавлено {len(added)}, удалено {len(removed)}")
    for share, (added, removed, moved) in (shows_changed or {}).items():
        for sign, groups in (("+", added), ("−", removed), ("→", moved)):
            for g in groups:
                eps = f", {g['eps']}" if g["eps"] else ""
                where = f"{g['from']} → {g['folder']}" if "from" in g else g["folder"]
                print(f"Сериалы в {share}: {sign} {g['title']} — файлов {g['n']}{eps} ({where})")
    if stale:
        print(f"Устаревшие записи в overrides.json (файла больше нет — удалён, переименован или перенесён): {len(stale)}")
        for k in stale:
            print(f"  ! {k}")
    found = [sh for sh in shows if show_ids.get(sh.key)]
    print(f"Сериалы: папок с сериями {len(shows)}, найдено на Кинопоиске {len(found)}, не найдено {len(unmatched_shows)}"
          + (f", ждут {'лимита' if kp.keys else 'ключа API'} {len(pending_shows)}" if pending_shows else "")
          + (f"; списков серий не запрошено: {len(no_seasons)}" if no_seasons else ""))
    for sh in found:
        f = kp.films.get(str(show_ids[sh.key]), {})
        print(f"  ✓ {sh.key}  → {f.get('nameRu') or f.get('nameOriginal')} ({f.get('year')}, {f.get('type')}) id {show_ids[sh.key]}")
    for sh in unmatched_shows:
        print(f"  ? {sh.key}  → {' | '.join(' / '.join(x for x in (t.orig, t.ru) if x) for t in sh.titles)}")
    print(f"Каталог для сайта: {CATALOG_FILE.relative_to(VAR_DIR)} (фильмов: {len(catalog['films'])}, сериалов: {len(catalog['series'])},"
          f" персон: {len(catalog['persons'])}; " + ", ".join(f"{s} {n}" for s, n in counts) + ")")
    if path:
        print(f"Отчёт: {path.relative_to(VAR_DIR)}")


if __name__ == "__main__":
    main()
