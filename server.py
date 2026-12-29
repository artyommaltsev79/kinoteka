#!/usr/bin/env python3
"""Сайт базы фильмов: каталог из cache/catalog.json, карточки персон, обновление каталога, просмотр файлов.

Только стандартная библиотека (+ smbclient из movie_db). Описание — docs/site.md.
"""

import bisect
import difflib
import gzip
import hashlib
import hmac
import html
import http.cookies
import ipaddress
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import smbclient

import movie_db as mdb

ROOT = mdb.ROOT
WEB_DIR = ROOT / "web"
DATA_DIR = mdb.VAR_DIR / "data"              # то, что вводит пользователь, и фото персон — не кэш, не удалять
PHOTOS_DIR = DATA_DIR / "photos"
MARKS_FILE = DATA_DIR / "marks.json"
POSITIONS_FILE = DATA_DIR / "positions.json"  # где остановился просмотр во встроенном плеере: key фильма → позиция
USERS_DIR = DATA_DIR / "users"               # отдельная история просмотра учёток с флагом own_history: <имя>/marks.json,
                                             # <имя>/positions.json — как общие (history_files)
COLLECTIONS_FILE = DATA_DIR / "collections.json"  # свои коллекции: id → {name, items: [key записи], created}
PERSONS_FILE = mdb.PERSONS_FILE
AUTO_FILE = mdb.CACHE_DIR / "auto.json"      # состояние автодогрузки: когда запускалась, сколько было израсходовано
OVERRIDES_FILE = mdb.VAR_DIR / "overrides.json"
LOGS_DIR = mdb.VAR_DIR / "logs"
VIEWS_FILE = DATA_DIR / "views.jsonl"        # журнал просмотров: событие плеера (открыт / закрыт) — строка JSON
MACHINES_FILE = DATA_DIR / "machines.json"   # имена компьютеров, заданные в админке: имя в сети или IP → своё имя
CONFIG_FILE = mdb.VAR_DIR / "config.json"    # меняется и из админки (источники, учётная запись, ключи API, вход)
# Переменные окружения (Docker: docker-compose.yml). Сеть — при каждом запуске (в админке её нет): заданная переменная
# заменяет поле config.json. Остальное — только начальные значения, при первом запуске: дальше — админка.
ENV_NETS = {"HOME_NETS": "home_nets", "NOT_HOME": "not_home", "TRUSTED_PROXIES": "trusted_proxies"}
FIRST_HOME_NETS = ["192.168.0.0/16", "10.0.0.0/8"]  # домашняя сеть без настройки — обычные частные сети


def hash_password(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    return f"pbkdf2_sha256${salt}${hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 200_000).hex()}"


def env_list(name):
    return [x for x in re.split(r"[\s,;]+", os.environ.get(name, "")) if x]


def local_offset():
    """Часовой пояс для дат на сайте: UTC_OFFSET (часы), иначе — пояс системы (в Docker — из переменной TZ)."""
    try:
        off = float(os.environ["UTC_OFFSET"])
    except (KeyError, ValueError):
        off = datetime.now().astimezone().utcoffset().total_seconds() / 3600
    return int(off) if off == int(off) else off


def config_text(cfg):
    """Тот же вид, что при ручной правке: параметр — строка, списки строк — в строку, источники — по одному в строке."""
    def val(v):
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            return "[\n" + ",\n".join(f"    {json.dumps(x, ensure_ascii=False)}" for x in v) + "\n  ]"
        return json.dumps(v, ensure_ascii=False)
    return "{\n" + ",\n".join(f"  {json.dumps(k)}: {val(v)}" for k, v in cfg.items()) + "\n}\n"


def first_config():
    """config.json первого запуска: сетевые папки и ключ API — из переменных окружения или потом в админке; вход в
    админку — admin / admin (или ADMIN_PASSWORD); дом — частные сети (HOME_NETS)."""
    cfg = {"server": os.environ.get("SMB_SERVER", ""), "username": os.environ.get("SMB_USER", ""),
           "password": os.environ.get("SMB_PASSWORD", ""), "api_keys": env_list("KINOPOISK_KEYS"),
           "daily_limit": 500, "site_reserve": mdb.SITE_RESERVE, "utc_offset": local_offset(),
           "web_port": int(os.environ.get("WEB_PORT") or 8080),
           "home_nets": FIRST_HOME_NETS, "sources": [{"share": s} for s in env_list("SMB_SHARES")],
           "exclude": [], "series_dirs": env_list("SERIES_DIRS")}
    if pw := os.environ.get("ADMIN_PASSWORD"):
        cfg["admin"] = {"user": "admin", "password": hash_password(pw)}
    return cfg


def load_config():
    """config.json; нет — создаётся (первый запуск). Сеть и часовой пояс из окружения — поверх файла."""
    if not CONFIG_FILE.exists():
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(config_text(first_config()), encoding="utf-8")
        CONFIG_FILE.chmod(0o600)  # пароль шары и ключи API — открытым текстом
        print(f"Первый запуск: создан {CONFIG_FILE} — настройки в админке (шестерёнка), вход admin / admin", flush=True)
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    env = {key: env_list(name) for name, key in ENV_NETS.items() if name in os.environ}
    if "UTC_OFFSET" in os.environ or "TZ" in os.environ:
        env["utc_offset"] = local_offset()
    if any(cfg.get(k) != v for k, v in env.items()):
        cfg.update(env)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(config_text(cfg), encoding="utf-8")
        shutil.copymode(CONFIG_FILE, tmp)
        tmp.replace(CONFIG_FILE)
    return cfg


CFG = load_config()
PORT = CFG.get("web_port", 8080)
KEYS = mdb.api_keys(CFG)
KEY_LIMIT = CFG["daily_limit"]                     # на каждый ключ
RESERVE = CFG.get("site_reserve", mdb.SITE_RESERVE)  # столько запросов (всего) фоновая догрузка оставляет сайту
AUTO_CHECK = 15 * 60       # как часто автодогрузка смотрит остаток лимита (бесплатный запрос)
AUTO_STALE = 20 * 3600     # не было автозапуска дольше — запустить, если есть лимит (сброс мог пройти незамеченным)
TZ = timezone(timedelta(hours=CFG.get("utc_offset", 0)))
CHUNK = 1 << 20
# Ответ /stream начинается с маленьких кусков (64 КБ, дальше вдвое больше до CHUNK): ffmpeg, открывая AVI больше 4 ГБ
# (OpenDML), читает индекс по 64 КБ из ~80 мест в конце файла, каждый раз новым запросом (152 у «Годзиллы»). 1 МБ с шары —
# 15 мс, 64 КБ — 3; брошенный запрос, дочитывая 1 МБ, ещё и задерживал следующий (соединение с шарой одно).
FIRST_CHUNK = 1 << 16
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
COPY_VIDEO = {"h264", "hevc", "vp9", "av1"}  # браузер показывает как есть; остальное (XviD, MPEG-2, VC-1) — в H.264
# Совместимое видео (?v=h264) — для браузеров без HEVC/AV1 (иначе звук есть, а вместо картинки чёрный экран):
# H.264 до 1080p, HDR → SDR. Без видеокарты, на процессоре: 4K HEVC HDR → 1080p — ~1,3× реального времени
# (узкое место — декодирование 4K, preset почти не влияет). Ключевой кадр раз в 2 с — фрагменты fMP4 короткие, старт быстрый.
# HDR → SDR: mobius — до 30 нит как есть, выше — плавно прижимает света к пику из метаданных. hable был тёмным
# («Ход королевы»: белый 100 нит → 34 %, полутона — в 2–2,5 раза темнее SDR-версии); libplacebo (bt.2390 / spline) — так же.
TONEMAP = "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv"
MAX_TRANSCODES = 3
TEXT_SUBS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text", "microdvd", "subviewer", "sami", "realtext"}
SUBS_DIR = Path(tempfile.gettempdir()) / "movie-db-subs"  # субтитры идущих сеансов плеера (WebVTT, растут по ходу)
SUBS_KEEP = 6 * 3600  # сеансы старше — удаляются при старте нового
COMPRESSIBLE = {".html", ".js", ".css", ".json", ".svg"}
VIDEO_TYPES = {
    ".mkv": "video/x-matroska", ".mp4": "video/mp4", ".m4v": "video/mp4", ".avi": "video/x-msvideo",
    ".mov": "video/quicktime", ".wmv": "video/x-ms-wmv", ".mpg": "video/mpeg", ".mpeg": "video/mpeg",
    ".ts": "video/mp2t", ".m2ts": "video/mp2t", ".vob": "video/mpeg",
}


def now_str():
    return f"{datetime.now(TZ):%d.%m.%Y %H:%M:%S}"


# ---------------------------------------------------------------- Кинопоиск

class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _request(key, path):
    req = urllib.request.Request(mdb.API + path, headers={"X-API-KEY": key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def api_get(path):
    """Один запрос к API — с ключа, у которого больше остаток; у ключа кончился лимит (402) — следующим.
    Ключи с исчерпанным лимитом не трогаем: Кинопоиск пропускает запросы и сверх лимита (20.10 было 501/500 на
    обоих ключах — сайт не проверял остаток), а за превышение бесплатный ключ могут заблокировать.
    None — 404; ApiError — лимит всех ключей или ошибка."""
    if not KEYS:
        raise ApiError(503, "Нет ключа API Кинопоиска — добавьте его в админке → «Ключи API»")
    q = quota(60)  # остаток — бесплатный запрос; свои запросы досчитываем сами (ниже)
    known = q and len(q["keys"]) == len(KEYS)
    used = [k["used"] for k in q["keys"]] if known else [0] * len(KEYS)
    order = [i for i in sorted(range(len(KEYS)), key=lambda i: used[i]) if not known or used[i] < KEY_LIMIT]
    if not order:
        raise ApiError(503, "Лимит запросов к Кинопоиску на сегодня исчерпан")

    def spent(i):  # запрос (и 404) расходует лимит — сразу видно в /api/status
        if known:
            q["keys"][i]["used"] += 1
            q["used"] += 1

    for i in order:
        try:
            d = _request(KEYS[i], path)
            spent(i)
            return d
        except urllib.error.HTTPError as e:
            if e.code == 404:
                spent(i)
                return None
            if e.code in (402, 429):
                continue
            raise ApiError(502, f"Кинопоиск ответил ошибкой {e.code}") from None
        except (urllib.error.URLError, TimeoutError):
            raise ApiError(502, "Кинопоиск не отвечает") from None
    raise ApiError(503, "Лимит запросов к Кинопоиску на сегодня исчерпан")


_quota = {"at": 0, "value": None}


def quota(max_age=30):
    """Остаток лимита, суммарно по ключам (и по каждому) — бесплатные запросы, не чаще раза в max_age секунд
    (и сразу после запросов сайта к API)."""
    if time.time() - _quota["at"] > max_age:
        try:
            used = [_request(k, f"/api/v1/api_keys/{k}")["dailyQuota"]["used"] for k in KEYS]
            _quota["value"] = {"used": sum(used), "limit": KEY_LIMIT * len(KEYS), "reserve": RESERVE,
                               "keys": [{"used": u, "limit": KEY_LIMIT} for u in used]}
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError):
            pass
        _quota["at"] = time.time()
    return _quota["value"]


def download(url, path):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = r.read()
    except (urllib.error.URLError, TimeoutError):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def original_image(kind, kp_id):
    """Адрес обложки (film) или фото персоны (person) в полном размере. st.kp.yandex.net переадресует на хранилище
    картинок Яндекса, последняя часть адреса там — размер (x1000, 360); «orig» — загруженный оригинал. Лимит API не тратит."""
    name = {"film": f"film_big/{kp_id}.jpg", "person": f"actor_iphone/iphone360_{kp_id}.jpg"}[kind]
    req = urllib.request.Request(f"https://st.kp.yandex.net/images/{name}", method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            url = r.url
    except (urllib.error.URLError, TimeoutError) as e:
        raise ApiError(502, f"Кинопоиск не отдал картинку: {e}")
    if "/get-kinopoisk-image/" not in url:  # заглушка no-poster.gif
        raise ApiError(404, "На Кинопоиске нет этой картинки")
    return url.rsplit("/", 1)[0] + "/orig"


# -- факты биографии без повторов. Кинопоиск отдаёт и точные повторы, и почти точные (другие кавычки, точка в
# конце, одна буква: «Даг»/«Дуг» у Брэда Питта), и пересказ — короткую версию, целиком вошедшую в более полный факт
# (у ДиКаприо). Разные, но похожие факты («Заслуженный артист РСФСР» и «Народный артист РСФСР») — не повтор.

def _fact_text(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).lower().replace("ё", "е")
    return " ".join(re.findall(r"\w+", s))


def same_fact(a, b):
    ta, tb = _fact_text(a), _fact_text(b)
    if not ta or not tb:
        return ta == tb
    if ta in tb or tb in ta:
        return True
    m = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    if m.quick_ratio() >= 0.9 and m.ratio() >= 0.9:
        return True
    wa, wb = ({w for w in t.split() if len(w) > 2} for t in (ta, tb))
    short = min(len(wa), len(wb))
    return short >= 6 and len(wa & wb) / short >= 0.9


def dedupe_facts(facts):
    """Из повторов остаётся более полный (длиннее на 15%+), на месте первого; иначе — первый."""
    out = []
    for f in (x.strip() for x in facts or []):
        if not f:
            continue
        for i, g in enumerate(out):
            if same_fact(f, g):
                if len(_fact_text(f)) > len(_fact_text(g)) * 1.15:
                    out[i] = f
                break
        else:
            out.append(f)
    return out


persons_lock = threading.Lock()
persons = mdb.load_json(PERSONS_FILE, {})
# Уже загруженные карточки — один раз (пометка "facts1"), дальше чистятся при каждом запросе с Кинопоиска.
_dupes = _todo = 0
for _p in persons.values():
    if not _p.get("missing") and not _p.get("facts1"):
        _clean = dedupe_facts(_p.get("facts"))
        _dupes += len(_p.get("facts") or []) - len(_clean)
        _todo += 1
        _p.update(facts=_clean, facts1=True)
if _todo:
    mdb.save_json(PERSONS_FILE, persons, compact=True)
    print(f"Факты персон: проверено карточек {_todo}, убрано повторов {_dupes}", flush=True)


def person(pid, refresh=False):
    """Карточка персоны: из кэша или 1 запрос /api/v1/staff/{id}. Фото — локально, один раз
    (кнопка «Обновить» — refresh — запрашивает карточку и перекачивает фото заново)."""
    key = str(pid)
    with persons_lock:
        if key in persons and not refresh:
            return persons[key]
    d = api_get(f"/api/v1/staff/{pid}")
    if d is None:  # на Кинопоиске нет — запоминаем, чтобы фоновая догрузка не спрашивала снова
        with persons_lock:
            persons[key] = {"id": pid, "missing": True}
            mdb.save_json(PERSONS_FILE, persons, compact=True)
        return None
    p = {k: d.get(k) for k in ("nameRu", "nameEn", "sex", "growth", "birthday", "death", "age",
                               "birthplace", "deathplace", "profession", "hasAwards")}
    p["id"] = pid
    p["facts"] = dedupe_facts(d.get("facts"))
    p["facts1"] = True
    # [id фильма, ru, en, год, рейтинг, профессия, роль/пометка]
    p["films"] = [[f.get("filmId"), f.get("nameRu"), f.get("nameEn"), f.get("year"), f.get("rating"),
                   f.get("professionKey"), f.get("description")] for f in d.get("films") or []]
    photo = PHOTOS_DIR / f"{pid}.jpg"
    if (refresh or not photo.exists()) and d.get("posterUrl"):
        download(d["posterUrl"], photo)
    with persons_lock:
        if "wd" in persons.get(key, {}):  # «Обновить» не стирает даты из Wikidata
            p["wd"] = persons[key]["wd"]
        persons[key] = p
        mdb.save_json(PERSONS_FILE, persons, compact=True)
    return p


WD_RECHECK = 7 * 86400  # персон без дат на Кинопоиске — в Wikidata заново не чаще раза в неделю
WD_SINCE = 1793451600   # 31.10.2026 13:00 UTC — с этого времени ищутся и даты рождения: проверенных раньше — заново
WD_BATCH = 400          # id Кинопоиска в одном запросе
WD_UA = "movie-db/1.0 (personal film catalog)"
WD_QUERY = """SELECT ?kp ?item ?d ?prec ?rank ?src WHERE {
  VALUES ?kp { %s }
  ?item wdt:P2604 ?kp ; p:%s ?st .
  ?st psv:%s [ wikibase:timeValue ?d ; wikibase:timePrecision ?prec ] ; wikibase:rank ?rank .
  FILTER(?rank != wikibase:DeprecatedRank)
  BIND(EXISTS { ?st prov:wasDerivedFrom/(pr:P854|pr:P248) [] } AS ?src)
}"""
WD_PLACE = """SELECT ?kp ?place WHERE {
  VALUES ?kp { %s }
  ?item wdt:P2604 ?kp ; wdt:P20 ?p . ?p rdfs:label ?place FILTER(lang(?place) = "ru")
}"""


def wd_sparql(query):
    req = urllib.request.Request("https://query.wikidata.org/sparql", data=urllib.parse.urlencode({"query": query}).encode(),
                                 headers={"Accept": "application/sparql-results+json", "User-Agent": WD_UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["results"]["bindings"]


def wd_dates(ids, prop, sourced):
    """{id: (дата, Q)} — дата свойства prop (P569 рождение, P570 смерть) у персон по id Кинопоиска (P2604), с точностью
    Wikidata: день, месяц или год (десятилетие, век — не дата). sourced — только утверждения с источником: ссылкой (P854)
    или «утверждается в» (P248). Из нескольких — предпочтительное, с источником, точнее, раньше (у Стюарта 28 и 29.10)."""
    best = {}
    for i in range(0, len(ids), WD_BATCH):
        for b in wd_sparql(WD_QUERY % (" ".join(f'"{k}"' for k in ids[i:i + WD_BATCH]), prop, prop)):
            prec, v, src = int(b["prec"]["value"]), b["d"]["value"], b["src"]["value"] == "true"
            if prec < 9 or v.startswith("-") or (sourced and not src):
                continue
            d = v[:{9: 4, 10: 7}.get(prec, 10)]
            rank = (not b["rank"]["value"].endswith("PreferredRank"), not src, -prec, d)
            kp = b["kp"]["value"]
            if kp not in best or rank < best[kp][0]:
                best[kp] = (rank, (d, b["item"]["value"].rsplit("/", 1)[1]))
        time.sleep(1)
    return {kp: v for kp, (_, v) in best.items()}


def wd_persons(no_death, no_birth):
    """Даты, которых нет на Кинопоиске, — из Wikidata: карточки персон в API Кинопоиска не обновляются (31.10 у 23 из 4684
    «живых» дата смерти была в Wikidata, у 18 — 2026 года), а у 565 нет даты рождения (в Wikidata — у ~90).
    Смерть — только с источником: правка без него (так обычно выглядит вандализм) не «похоронит» живого;
    рождение — любое (ошибка — только неверный возраст; с источником в Wikidata их меньше половины).
    Место смерти — русская подпись P20. {id: {"death", "birth", "place", "q"}}"""
    out = {}
    for key, ids, prop, sourced in (("death", no_death, "P570", True), ("birth", no_birth, "P569", False)):
        for kp, (d, q) in wd_dates(ids, prop, sourced).items():
            out.setdefault(kp, {"q": q})[key] = d
    dead = [kp for kp, v in out.items() if "death" in v]
    for i in range(0, len(dead), WD_BATCH):
        for b in wd_sparql(WD_PLACE % " ".join(f'"{k}"' for k in dead[i:i + WD_BATCH])):
            out[b["kp"]["value"]]["place"] = b["place"]["value"]
    return out


def kp_film(kp_id):
    """Фильм по id — для проверки перед ручным исправлением. Из кэша, иначе 1 запрос (в кэш не пишется:
    его ведёт movie_db.py, он и запросит карточку при следующем обновлении)."""
    f = mdb.load_json(mdb.CACHE_DIR / "films.json", {}).get(str(kp_id))
    if not f:
        d = api_get(f"/api/v2.2/films/{kp_id}")
        f = d and mdb.compact_film(d, kp_id)
    return f and {k: f.get(k) for k in ("id", "nameRu", "nameOriginal", "nameEn", "year", "poster", "type")}


# ---------------------------------------------------------------- данные сайта

data_lock = threading.Lock()


def load_overrides():
    return mdb.load_json(OVERRIDES_FILE, {})


def save_overrides(ov):
    """Тот же вид, что и при ручной правке: одна запись — одна строка."""
    lines = [f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in ov.items()]
    tmp = OVERRIDES_FILE.with_suffix(".tmp")
    tmp.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    tmp.replace(OVERRIDES_FILE)


_catalog = {"mtime": None, "files": {}}


def catalog_files():
    """Файлы каталога: «Movie/путь» → запись фильма или сериала. Только они разрешены для просмотра по HTTP."""
    try:
        mtime = mdb.CATALOG_FILE.stat().st_mtime
    except FileNotFoundError:
        return {}
    if mtime != _catalog["mtime"]:
        cat = mdb.load_json(mdb.CATALOG_FILE, {})
        entries = cat.get("films", []) + cat.get("series", [])
        _catalog["files"] = {f"{f['src']}/{f['rel']}": e for e in entries for f in e["files"]}
        _catalog["entries"] = {e["key"]: e for e in entries}
        _catalog["sources"] = cat.get("sources", [])
        _catalog["mtime"] = mtime
        move_aliases(cat.get("series", []))
        rebind_positions(entries)
        unmark_new_episodes(cat.get("series", []))
    return _catalog["files"]


def episode_codes(e):
    """Серии с файлами: «1-3» — 1 сезон, 3 серия («x-3» — сезон не определён), как epKey в app.js."""
    return sorted({f"{'x' if f.get('s') is None else f['s']}-{n}" for f in e["files"] for n in f.get("e") or []})


def unmark_new_episodes(series):
    """Сериал «просмотрен полностью», а в коллекции появились новые серии (новый сезон или серии в сезоне) — он
    становится «просмотр начат», отметки серий остаются (решение пользователя 22.10). Сравнение — с сериями на момент
    отметки (have в marks.json; не уменьшается: сезон убрали и положили заново другой версией — не новые серии);
    скачали серии, уже отмеченные просмотренными (смотрели раньше, файлов не было), — тоже не новые."""
    have = {e["key"]: episode_codes(e) for e in series}
    with data_lock:
        for marks_file, _ in all_history_files():  # общая история и отдельные учёток
            marks = mdb.load_json(marks_file, {})
            changed = False
            for key, m in marks.items():
                if not have.get(key) or not m.get("watched"):
                    continue
                if "have" not in m:  # отметка до 22.10 — относится к сериям, которые есть сейчас
                    m["have"] = have[key]
                elif new := set(have[key]) - set(m["have"]) - set(m.get("eps", [])):  # уже отмеченные — не новые
                    print(f"Новые серии {key} ({', '.join(sorted(new))}) — «просмотрено полностью» → «начат»"
                          f"{'' if marks_file == MARKS_FILE else f' ({marks_file.parent.name})'}", flush=True)
                    del m["watched"], m["have"]
                    m["started"] = f"{datetime.now(TZ):%Y-%m-%d}"
                else:
                    continue
                changed = True
            if changed:
                mdb.save_json(marks_file, marks)


def own_user(who):
    """Учётка с флагом «Отдельная история просмотра» (own_history) — её имя, иначе None (общая история). Имя — только
    такое, какое заводит админка (USER_NAME: без «/», не с точки) — из него папка в data/users."""
    return who if who and (users().get(who) or {}).get("own_history") and USER_NAME.fullmatch(who) else None


def history_files(own=None):
    """(отметки, позиции): общие (own = None) или отдельные учётки own (решение пользователя 18.11)."""
    if own:
        return USERS_DIR / own / "marks.json", USERS_DIR / own / "positions.json"
    return MARKS_FILE, POSITIONS_FILE


def all_history_files():
    """Общая история и все отдельные (папки data/users — и учёток, у которых флаг сняли: история хранится, флаг
    вернули — снова их)."""
    users_dirs = sorted(d for d in USERS_DIR.iterdir() if d.is_dir()) if USERS_DIR.is_dir() else []
    return [history_files()] + [(d / "marks.json", d / "positions.json") for d in users_dirs]


# Позиция просмотра привязана к карточке (фильм / сериал) и имени файла, а не к пути: папку перенесли в другое место или
# источник — позиция на месте (решение пользователя 21.10). Сайту отдаются пути «Movie/…» по текущему каталогу.
def file_name(path):
    return path.rsplit("/", 1)[-1] if isinstance(path, str) else path


def load_positions(path=POSITIONS_FILE):
    """positions.json: ключ карточки → {file: имя файла, pos, dur, pl, at}, у сериала ещё eps: {имя файла: …}.
    Записи до 21.10 (полные пути) приводятся к именам. path — общие или отдельные учётки (history_files)."""
    data = mdb.load_json(path, {})
    for rec in data.values():
        if rec.get("file"):
            rec["file"] = file_name(rec["file"])
        if "eps" in rec:
            rec["eps"] = {file_name(k): v for k, v in rec["eps"].items()}
    return data


def positions_out(key, rec):
    """Запись для сайта: имена файлов → пути в текущем каталоге (файла с таким именем нет — без него)."""
    e = catalog_entry(key)
    if not e or not rec:
        return rec
    paths = {}
    for f in e["files"]:
        paths.setdefault(file_name(f["rel"]), f"{f['src']}/{f['rel']}")
    out = dict(rec)
    if "file" in rec:
        out["file"] = paths.get(rec["file"])
    if "eps" in rec:
        out["eps"] = {paths[k]: v for k, v in rec["eps"].items() if k in paths}
    return out


def rebind_positions(entries):
    """У карточки, не найденной на Кинопоиске, ключ — от пути: папку перенесли — ключ сменился. Позиция со старого
    ключа переезжает к карточке, где есть файлы с теми же именами, если такая карточка одна."""
    by_name = {}
    for e in entries:
        for f in e["files"]:
            by_name.setdefault(file_name(f["rel"]), set()).add(e["key"])
    keys = {e["key"] for e in entries}
    with data_lock:
        for _, positions_file in all_history_files():
            data = load_positions(positions_file)
            moved = False
            for key in [k for k in data if k not in keys]:
                names = {data[key].get("file"), *data[key].get("eps", {})} - {None}
                found = set.intersection(*(by_name.get(n, set()) for n in names)) if names else set()
                if len(found) == 1 and (new := found.pop()) not in data:
                    data[new] = data.pop(key)
                    moved = True
            if moved:
                mdb.save_json(positions_file, data)


def series_position(rec, files, file, pos, dur, pl, cur, now):
    """Позиция сериала: в каждой серии своя (eps: имя файла → {pos, dur, pl}) — переключился на другую серию посреди
    просмотра и вернулся — с того же места; file/pos — серия, на которой остановились (кнопка «Продолжить»).
    pos = null — серию досмотрели или только начали: её позиция забывается. cur — на какой серии остановились
    (после досмотренной — следующая; null — нигде: досмотрен последний или только открыли первую)."""
    rec = rec or {}
    eps = dict(rec.get("eps") or {})
    if "eps" not in rec and rec.get("file") in files:  # запись до позиций по сериям
        eps[rec["file"]] = {"pos": rec.get("pos"), "dur": rec.get("dur"), "pl": rec.get("pl")}
    if isinstance(pos, (int, float)) and pos > 0:
        eps[file] = {"pos": round(pos, 1), "dur": round(dur) if isinstance(dur, (int, float)) else None, "pl": pl}
    else:
        eps.pop(file, None)
    eps = {k: v for k, v in eps.items() if k in files}
    if cur not in files:
        cur = None
    if not cur and not eps:
        return None
    out = {"eps": eps, "at": now}
    if cur:
        p = eps.get(cur, {})
        out.update(file=cur, pl=p.get("pl"), pos=p.get("pos") or 1, dur=p.get("dur"))
    return out


def move_aliases(series):
    """Сериал нашёлся на Кинопоиске — ключ записи сменился («s-<хэш папки>» → «s<id>»): позиция просмотра и отметки
    переезжают со старых ключей (alias в каталоге) на новый."""
    moves = {a: e["key"] for e in series for a in e.get("alias", []) if a != e["key"]}
    if not moves:
        return
    with data_lock:
        for marks_file, positions_file in all_history_files():  # общая история и отдельные учёток
            for path in (positions_file, marks_file):
                data = mdb.load_json(path, {})
                changed = False
                for old, new in moves.items():
                    if old not in data:
                        continue
                    value = data.pop(old)
                    if path == marks_file:
                        data[new] = {**value, **data.get(new, {})}  # отметки сливаются, у нового ключа — важнее
                    else:
                        data.setdefault(new, value)  # позиция у нового ключа — свежее
                    changed = True
                if changed:
                    mdb.save_json(path, data)
        colls = mdb.load_json(COLLECTIONS_FILE, {})  # и в своих коллекциях
        changed = False
        for c in colls.values():
            items = list(dict.fromkeys(moves.get(k, k) for k in c["items"]))
            if items != c["items"]:
                c["items"], changed = items, True
        if changed:
            mdb.save_json(COLLECTIONS_FILE, colls)


def catalog_entry(key):
    catalog_files()
    return _catalog.get("entries", {}).get(key)


def catalog_file(key):
    """Файл каталога по ключу «Movie/путь» — {src, rel, disc, size, mtime, …} или None."""
    entry = catalog_files().get(key)
    return entry and next(f for f in entry["files"] if f"{f['src']}/{f['rel']}" == key)


# ---------------------------------------------------------------- плеер: дорожки и перекодирование звука
# Браузер не играет AC3/E-AC3/DTS/TrueHD и не даёт выбрать дорожку в MKV. Поэтому плеер на сайте берёт поток
# у ffmpeg: видео как есть (без перекодирования), выбранная звуковая дорожка — в AAC stereo, контейнер — fMP4.
# Перемотка — перезапуск потока с нужной секунды (-ss).

def local_url(key, base=None, tok=None):
    """ffmpeg читает файл через наш же /stream (Range — быстрая перемотка), а не сам с шары. base — адрес сервера,
    каким его видит прокси ПК (его ffmpeg читает файл по сети); tok — токен прокси вне домашней сети (proxy_cmd)."""
    return (f"{base or f'http://127.0.0.1:{PORT}'}/stream/" + urllib.parse.quote(key)
            + (f"?tok={urllib.parse.quote(tok, safe='')}" if tok else ""))


# -- Blu-ray: что смотреть на диске
# Фильм на диске — плейлист BDMV/PLAYLIST/*.mpls: список клипов BDMV/STREAM/*.m2ts и языки звуковых дорожек (STN).
# «Самый длинный плейлист» не годится: на полных дисках есть петли из сотен повторов одного клипа (меню, защита
# от копирования) — их отбрасываем, одинаковые по составу плейлисты оставляем один раз (с большим числом дорожек).

BD_AUDIO = {0x80: "lpcm", 0x81: "ac3", 0x82: "dts", 0x83: "truehd", 0x84: "eac3", 0x85: "dts-hd", 0x86: "dts-hd ma",
            0xA1: "eac3", 0xA2: "dts-hd"}
BD_MIN_TITLE = 600  # секунд: короче — допы и трейлеры


def parse_mpls(data):
    """[(клип, секунд)] и звуковые дорожки {PID: {"lang", "codec"}} из STN первого элемента плейлиста."""
    pl = struct.unpack(">I", data[8:12])[0]
    n_items = struct.unpack(">H", data[pl + 6:pl + 8])[0]
    pos, items, audio = pl + 10, [], {}
    for k in range(n_items):
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        clip = data[pos + 2:pos + 7].decode("ascii", "replace")
        multi_angle = (data[pos + 12] >> 4) & 1
        t_in, t_out = struct.unpack(">II", data[pos + 14:pos + 22])
        items.append((clip, (t_out - t_in) / 45000))
        if k == 0:
            p = pos + 34
            if multi_angle:
                p += 2 + (data[p] - 1) * 10
            n_video, n_audio = data[p + 4], data[p + 5]
            q = p + 16
            for i in range(n_video + n_audio):
                entry_len, stype = data[q], data[q + 1]
                off = {1: 2, 2: 4, 3: 3, 4: 4}.get(stype, 2)
                pid = struct.unpack(">H", data[q + off:q + off + 2])[0]
                q += 1 + entry_len
                attr_len, coding = data[q], data[q + 1]
                if i >= n_video:
                    audio[pid] = {"lang": data[q + 3:q + 6].decode("ascii", "replace"), "codec": BD_AUDIO.get(coding)}
                q += 1 + attr_len
        pos += 2 + length
    return items, audio


_discs = {}


def disc_titles(key):
    """Фильмы на диске Blu-ray (первый — главный): [{"id", "duration", "items": [[файл .m2ts, секунд]], "audio"}].
    None — не Blu-ray (DVD и т.п.)."""
    f = catalog_file(key)
    if not f or not f["disc"]:
        return None
    ck = (key, f["mtime"])
    if ck in _discs:
        return _discs[ck]
    base = smb_path(f["src"], f["rel"])
    try:
        streams = {e.name.rsplit(".", 1)[0]: e for e in smbclient.scandir(base + r"\BDMV\STREAM", **smb_auth())
                   if e.name.lower().endswith(".m2ts")}
    except OSError:
        return None
    try:
        playlists = sorted((e for e in smbclient.scandir(base + r"\BDMV\PLAYLIST", **smb_auth())
                            if e.name.lower().endswith(".mpls")),
                           key=lambda e: e.name)
    except OSError:
        playlists = []
    found = {}
    for e in playlists:
        try:
            with smbclient.open_file(base + r"\BDMV\PLAYLIST" + "\\" + e.name, mode="rb", share_access="r",
                                     **smb_auth()) as fh:
                items, audio = parse_mpls(fh.read())
        except (OSError, struct.error, IndexError):
            continue
        clips = [c for c, _ in items]
        duration = sum(d for _, d in items)
        if not clips or any(c not in streams for c in clips) or duration < BD_MIN_TITLE or len(clips) > 2 * len(set(clips)):
            continue
        t = {"id": e.name.rsplit(".", 1)[0], "duration": duration, "items": [[streams[c].name, d] for c, d in items],
             "audio": audio}
        sig = tuple(clips)
        if sig not in found or len(audio) > len(found[sig]["audio"]):
            found[sig] = t
    titles = sorted(found.values(), key=lambda t: -t["duration"])
    if not titles and streams:  # плейлистов нет — самый большой клип
        big = max(streams.values(), key=lambda e: e.stat().st_size)
        titles = [{"id": big.name.rsplit(".", 1)[0], "duration": 0, "items": [[big.name, 0]], "audio": {}}]
    _discs[ck] = titles or None
    return _discs[ck]


def disc_title(key, title_id=None):
    titles = disc_titles(key) or []
    return next((t for t in titles if t["id"] == title_id), titles[0] if titles else None)


def clip_key(key, name):
    return f"{key}/BDMV/STREAM/{name}"


_probes = {}


def probe(key, title_id=None):
    """Дорожки (ffprobe): длительность, видео, звук, субтитры. Для Blu-ray — по первому клипу фильма, длительность
    и языки — из плейлиста, плюс список фильмов на диске (titles). Кэш в памяти — до перезапуска сервера."""
    f = catalog_file(key)
    if not f or not FFPROBE:
        return None
    title = disc_title(key, title_id) if f["disc"] else None
    if f["disc"] and not title:
        return None
    src = clip_key(key, title["items"][0][0]) if title else key
    ck = (src, f["size"], f["mtime"])
    if ck not in _probes:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries",
             "format=duration,start_time:stream=index,id,codec_type,codec_name,profile,channels,width,height,color_transfer,pix_fmt,extradata_size,field_order"
             ":stream_tags=language,title:stream_disposition=default,forced,attached_pic:stream_side_data=dv_profile",
             "-of", "json", local_url(src)],
            capture_output=True, text=True, timeout=120,
        )
        d = json.loads(out.stdout or "{}")
        fmt = d.get("format", {})
        info = {"duration": float(fmt.get("duration") or 0), "start": float(fmt.get("start_time") or 0),
                "video": None, "audio": [], "subs": []}
        for s in d.get("streams", []):
            tags, disp = s.get("tags", {}), s.get("disposition", {})
            kind = s.get("codec_type")
            if kind == "video" and not disp.get("attached_pic") and not info["video"]:
                pix = s.get("pix_fmt") or ""
                info["video"] = {"codec": s.get("codec_name"), "width": s.get("width"), "height": s.get("height"),
                                 "hdr": s.get("color_transfer") in ("smpte2084", "arib-std-b67"),
                                 "bits": 12 if "12" in pix else 10 if "10" in pix else 8,
                                 # HEVC с параметрами кодека только в потоке: в MP4 с пометкой hev1/dvhe заголовок
                                 # hvcC пустой (23 байта) — «Гринч», «Алита», «Тёмные начала»; см. transcode_cmd
                                 "inband": s.get("codec_name") == "hevc" and int(s.get("extradata_size") or 0) <= 23,
                                 # Через строку (1080i из эфира, DVD): браузер покажет «гребёнку», а H.264 с полями
                                 # отдельными кадрами (PAFF — «Бен и Холли» HDTV 1080i) не покажет вовсе — секунда
                                 # картинки и ошибка. Такое видео перекодируем с устранением чересстрочности.
                                 "interlaced": s.get("field_order") in ("tt", "bb", "tb", "bt")}
                # Dolby Vision профиля 5 без HDR10-основы (IPT, полный диапазон — «Тёмные начала» S02): браузер и
                # перекодирование покажут зелёно-фиолетовые цвета. У «Алиты» профиль 5 в метаданных, но картинка —
                # обычный HDR10 (PQ): показывается правильно, её не помечаем.
                dv = {x.get("dv_profile") for x in s.get("side_data_list") or []}
                info["video"]["dv5"] = 5 in dv and not info["video"]["hdr"]
            elif kind in ("audio", "subtitle"):
                lst = info["audio" if kind == "audio" else "subs"]
                lst.append({"i": len(lst), "codec": s.get("codec_name"), "profile": s.get("profile"),
                            "channels": s.get("channels"), "lang": tags.get("language"), "title": tags.get("title"),
                            "default": bool(disp.get("default")), "forced": bool(disp.get("forced")),
                            "pid": s.get("id"), "text": s.get("codec_name") in TEXT_SUBS})
        _probes[ck] = info
    info = _probes[ck]
    if title and len(title["items"]) > 1:
        info = {**info, "start": 0.0}  # вход — concat: время от начала плейлиста
    if title:
        info = {**info, "duration": title["duration"] or info["duration"], "title": title["id"],
                "titles": [{"id": t["id"], "duration": t["duration"], "parts": len(t["items"])} for t in disc_titles(key)],
                "audio": [{**a, "lang": a["lang"] or title["audio"].get(int(a["pid"] or "0", 16), {}).get("lang")}
                          for a in info["audio"]]}
    return info


_transcodes = {}  # ffmpeg → когда последний раз отдал кусок потока (time.monotonic)
_transcodes_lock = threading.Lock()
_sessions = {}  # sid → ffmpeg: повторный запрос того же сеанса гасит прежний (оба писали бы одни файлы субтитров)
_loaded = {}  # ffmpeg → до какой секунды потока уже отдал (-progress); браузер не читает — ffmpeg стоит, значит,
              # это ≈ сколько браузер скачал впрок (+ буферы сокетов). Плеер показывает это на полосе прогресса.


def read_progress(fd, proc):
    """Строки ffmpeg -progress (out_time_us=…) → _loaded[proc], пока ffmpeg не закроет канал."""
    with open(fd, encoding="ascii", errors="replace") as f:
        for line in f:
            if line.startswith("out_time_us=") and (us := line[12:].strip()).isdigit():
                _loaded[proc] = int(us) / 1e6


def transcode_input(key, info, base=None, tok=None):
    """Вход ffmpeg: файл; клип фильма с Blu-ray; несколько клипов — список concat (с длительностями из плейлиста,
    чтобы перемотка не открывала каждый клип). Второе значение — временный файл списка, удалить после.
    base — для прокси ПК (см. local_url): список тогда не файлом, а текстом (второе значение) — файл пишет прокси,
    в команде вместо пути — {CONCAT}. tok — токен прокси вне домашней сети: в каждой ссылке."""
    title = disc_title(key, info.get("title")) if info.get("titles") else None
    if not title:
        return ["-i", local_url(key, base, tok)], None
    if len(title["items"]) == 1:
        return ["-i", local_url(clip_key(key, title["items"][0][0]), base, tok)], None
    text = "ffconcat version 1.0\n" + "".join(f"file '{local_url(clip_key(key, name), base, tok)}'\nduration {duration:.3f}\n"
                                              for name, duration in title["items"])
    args = ["-f", "concat", "-safe", "0", "-protocol_whitelist", "file,http,https,tcp,tls", "-i"]
    if base:
        return [*args, "{CONCAT}"], text
    with tempfile.NamedTemporaryFile("w", suffix=".ffconcat", delete=False, encoding="utf-8") as tmp:
        tmp.write(text)
    return [*args, tmp.name], tmp.name


def copy_video(info, compat=False):
    """Видео идёт в поток как есть: браузер его покажет (compat — только H.264 8 бит SDR); иначе — перекодирование
    (и всегда — видео через строку)."""
    v = info.get("video") or {}
    plain = v.get("codec") == "h264" and v.get("bits", 8) == 8 and not v.get("hdr")
    return v.get("codec") in COPY_VIDEO and not v.get("interlaced") and (plain or not compat)


# -- Ключевые кадры MKV по индексу (Cues): ffprobe ищет их, читая файл от предыдущего ключевого кадра (в среднем
# 0,54 с на каждый старт и перемотку, у 4K — до 1,3 с), а индекс — сотни КБ один раз на файл (0,03–0,2 с). По нему же
# перематывает ffmpeg. Проверено 31.10: на 9 файлах (4K, BDRemux, WEB-DL, HDTV) кадры около точки — те же, что у
# ffprobe; для копирования — 120 случайных точек на 15 файлах, ответ keyframe() совпал везде.
_cues = {}  # (файл, размер, время) → секунды ключевых кадров видео; None — индекса нет


def read_range(key, start, length):
    req = urllib.request.Request(local_url(key), headers={"Range": f"bytes={start}-{start + length - 1}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def ebml_children(b, s, e):
    """(id, начало данных, конец) элементов EBML в b[s:e]; id — 1–4 байта, размер — 1–8 (длина — по ведущим нулям)."""
    o = s
    while o < e and o + 2 <= len(b):
        if not b[o]:  # нулевой первый байт — не EBML (или кончились прочитанные данные)
            return
        n = 9 - b[o].bit_length()
        i, o = int.from_bytes(b[o:o + n], "big"), o + n
        if o >= len(b) or not b[o]:
            return
        n = 9 - b[o].bit_length()
        size, o = int.from_bytes(b[o:o + n], "big") & ((1 << (7 * n)) - 1), o + n
        end = len(b) if size == (1 << (7 * n)) - 1 else o + size  # все единицы — размер неизвестен (до конца)
        yield i, o, end
        o = end


def mkv_keyframes(key):
    """Секунды ключевых кадров видео из индекса MKV (Segment → SeekHead → Cues; масштаб — Info, дорожка — Tracks)."""
    f = catalog_file(key)
    ck = (key, f and f["size"], f and f["mtime"])
    if ck in _cues:
        return _cues[ck]
    keys = None
    try:
        head = read_range(key, 0, 256 << 10)
        seg = next((s for i, s, _ in ebml_children(head, 0, len(head)) if i == 0x18538067), None)
        seek, scale, video = {}, 1_000_000, None
        for i, s, e in ebml_children(head, seg, len(head)) if seg else ():
            if i == 0x114D9B74:  # SeekHead: Seek (SeekID, SeekPosition от начала Segment)
                for _, s2, e2 in ebml_children(head, s, e):
                    x = {j: int.from_bytes(head[s3:e3], "big") for j, s3, e3 in ebml_children(head, s2, e2)}
                    if 0x53AB in x and 0x53AC in x:
                        seek.setdefault(x[0x53AB], x[0x53AC])
            elif i == 0x1549A966:  # Info: TimestampScale (нс)
                scale = next((int.from_bytes(head[s2:e2], "big") for j, s2, e2 in ebml_children(head, s, e) if j == 0x2AD7B1), scale)
            elif i == 0x1654AE6B:  # Tracks: первая видеодорожка (TrackType 1) — её номер
                for _, s2, e2 in ebml_children(head, s, e):
                    x = {j: int.from_bytes(head[s3:e3], "big") for j, s3, e3 in ebml_children(head, s2, e2)}
                    if x.get(0x83) == 1 and video is None:
                        video = x.get(0xD7)
            elif i == 0x1F43B675:  # Cluster — дальше только видео
                break
        if seg is not None and 0x1C53BB6B in seek and video is not None:
            pos = seg + seek[0x1C53BB6B]
            h = read_range(key, pos, 16)
            i, s, e = next(ebml_children(h, 0, len(h)))
            if i == 0x1C53BB6B and e - s < 16 << 20:
                cues = read_range(key, pos + s, e - s)
                keys = []
                for i, s, e in ebml_children(cues, 0, len(cues)):  # CuePoint: CueTime, CueTrackPositions → CueTrack
                    if i != 0xBB:
                        continue
                    x = {j: (s2, e2) for j, s2, e2 in ebml_children(cues, s, e)}
                    tracks = [int.from_bytes(cues[s3:e3], "big") for j2, s2, e2 in ebml_children(cues, s, e) if j2 == 0xB7
                              for j, s3, e3 in ebml_children(cues, s2, e2) if j == 0xF7]
                    if 0xB3 in x and video in tracks:
                        keys.append(int.from_bytes(cues[x[0xB3][0]:x[0xB3][1]], "big") * scale / 1e9)
                keys = sorted(keys) or None
    except (OSError, ValueError, StopIteration, IndexError):
        keys = None
    _cues[ck] = keys
    return keys


# -- Ключевые кадры Blu-ray по индексу диска: BDMV/CLIPINF/<клип>.clpi → CPI → EP_map — точки входа видео, это те же
# ключевые кадры, что видит ffprobe (время — с шагом формата 2^9 / 90 кГц = 5,7 мс, округлено вниз). ffprobe ищет
# в .m2ts 1,2–1,4 с на каждый старт и перемотку (UHD), индекс — 40–170 КБ один раз на клип (0,03–0,2 с). Проверено
# 31.10 на 10 дисках (5 UHD, 5 1080p) по 5 случайных точек: точки входа = ключевые кадры ffprobe везде.

def bit_reader(b, pos):
    """Чтение по битам с байта pos: read(n) — следующие n бит числом."""
    p = pos * 8

    def read(n):
        nonlocal p
        first, last = p >> 3, (p + n - 1) >> 3
        v = int.from_bytes(b[first:last + 1], "big") >> ((last + 1) * 8 - (p + n))
        p += n
        return v & ((1 << n) - 1)
    return read


def parse_clpi_ep(data, spn=False):
    """Секунды (PTS) точек входа видео из EP_map файла .clpi — как libbluray (_parse_cpi, _parse_ep_map_stream).
    PTS 90 кГц: грубая запись — биты 32..19, точная — 19..9 (бит 19 у обеих, у грубой его отбрасывают).
    spn — пары (секунды, номер пакета): точка входа начинается в .m2ts с байта SPN × 192."""
    cpi = struct.unpack(">I", data[16:20])[0]
    if not struct.unpack(">I", data[cpi:cpi + 4])[0]:
        return None
    ep = cpi + 6  # после длины CPI (32 бита) и типа (16)
    rd = bit_reader(data, ep)
    rd(8)
    streams = []
    for _ in range(rd(8)):
        pid = rd(16)
        rd(14)
        streams.append((pid, rd(16), rd(18), rd(32) + ep))  # PID, грубых, точных, начало записей
    best = None
    for _, n_coarse, n_fine, addr in streams:  # видео — дорожка с большим числом точек входа
        rd = bit_reader(data, addr)
        fine_at = rd(32)
        coarse = [(rd(18), rd(14), rd(32)) for _ in range(n_coarse)]  # (первая точная, PTS, SPN)
        rd = bit_reader(data, addr + fine_at)
        fine = []
        for _ in range(n_fine):
            rd(4)
            fine.append((rd(11), rd(17)))  # (PTS, SPN — младшие 17 бит)
        keys, c = [], 0
        for i, (f, s) in enumerate(fine):
            while c + 1 < n_coarse and coarse[c + 1][0] <= i:
                c += 1
            n = (coarse[c][2] & ~0x1FFFF) + s + (0x20000 if (coarse[c][2] & 0x1FFFF) > s else 0)  # как libbluray
            keys.append(((((coarse[c][1] & ~1) << 19) + (f << 9)) / 90000, n))
        if keys and (best is None or len(keys) > len(best)):
            best = keys
    if not best:
        return None
    best.sort()
    return best if spn else [p for p, _ in best]


def disc_keyframes(key, clip):
    """Точки входа клипа диска Blu-ray (секунды PTS) из BDMV/CLIPINF; кэш — в _cues."""
    f = catalog_file(key)
    ck = (key, clip, f and f["mtime"])
    if ck in _cues:
        return _cues[ck]
    keys = None
    try:
        path = smb_path(f["src"], f["rel"]) + r"\BDMV\CLIPINF" + "\\" + clip.rsplit(".", 1)[0] + ".clpi"
        with smbclient.open_file(path, mode="rb", share_access="r", **smb_auth()) as fh:
            pairs = parse_clpi_ep(fh.read(), spn=True)
        keys = [p for p, _ in pairs] if pairs else None
        _disc_spn[ck] = [n for _, n in pairs] if pairs else None
    except (OSError, TypeError, struct.error, IndexError, ValueError):
        keys = None
    _cues[ck] = keys
    return keys


_disc_spn = {}  # (key, clip, mtime) → номера пакетов точек входа, по порядку disc_keyframes
_disc_sps = {}  # (key, clip, SPN) → есть ли у ключевого кадра свои SPS/PPS


def disc_entry_sps(key, clip, n):
    """Начинается ли ключевой кадр в точке входа (пакет n клипа .m2ts) со своими SPS/PPS. На Blu-ray бывают IDR без них
    — им нужен PPS прошлого ключевого кадра, а PPS на дисках меняется почти в каждой группе кадров (pic_init_qp). Поток,
    начатый с такого кадра, декодируется с чужим PPS: Chrome — ошибка, видеокарта — цветные полосы («Город грехов»,
    662,41 с; 04.11). Читаем 24 пакета (4,6 КБ): NAL SPS (7) раньше среза (1, 5) — да. None — не разобрать."""
    ck = (key, clip, n)
    if ck in _disc_sps:
        return _disc_sps[ck]
    f = catalog_file(key)
    res = None
    try:
        path = smb_path(f["src"], f["rel"]) + r"\BDMV\STREAM" + "\\" + clip
        with smbclient.open_file(path, mode="rb", share_access="r", **smb_auth()) as fh:
            fh.seek(n * 192)
            data = fh.read(192 * 24)
        pid, es = None, bytearray()
        for o in range(0, len(data) - 191, 192):
            p = data[o + 4:o + 192]  # 4 байта TP_extra_header, дальше пакет TS
            if p[0] != 0x47 or not p[3] & 0x10:
                continue
            start, this = 4 + (p[4] + 1 if p[3] & 0x20 else 0), ((p[1] & 0x1F) << 8) | p[2]
            if pid is None and p[1] & 0x40 and p[start:start + 3] == b"\0\0\1" and 0xE0 <= p[start + 3] <= 0xEF:
                pid = this
                start += 9 + p[start + 8]  # заголовок PES
            if this == pid:
                es += p[start:]
        i = es.find(b"\0\0\1")
        while 0 <= i < len(es) - 3:
            t = es[i + 3] & 0x1F
            if t == 7:
                res = True
                break
            if t in (1, 5):
                res = False
                break
            i = es.find(b"\0\0\1", i + 3)
    except (OSError, TypeError, IndexError, ValueError):
        res = None
    _disc_sps[ck] = res
    return res


_warming = set()  # файлы, которые сейчас готовятся заранее (warm)
_warming_lock = threading.Lock()


def warm(key):
    """Открыта карточка — файл кнопки «Смотреть / Продолжить» готовится заранее, в фоне: сведения о дорожках (probe —
    при первом обращении 0,1–1 с) и индекс ключевых кадров (MKV, Blu-ray — 0,03–0,2 с). К нажатию они уже в памяти."""
    with _warming_lock:
        if key in _warming:
            return
        _warming.add(key)

    def run():
        try:
            info = probe(key)
            if info and info.get("titles"):
                title = disc_title(key, info.get("title"))
                if title:
                    disc_keyframes(key, title["items"][0][0])
            elif info and key.lower().endswith((".mkv", ".webm")):
                mkv_keyframes(key)
        except Exception:  # подготовка — не обязательна: не вышло — всё сделается при запуске, как раньше
            pass
        finally:
            with _warming_lock:
                _warming.discard(key)

    threading.Thread(target=run, daemon=True).start()


# Старт перекодирования прокси ПК от ключевого кадра источника (tc_start): ffmpeg перед перемоткой отступает на 3/23 с
# (поправка на B-кадры), поэтому -ss k + 0,15 попадает ровно на ключевой кадр k и выбрасывает 0,15 с, а не весь GOP
TC_SEEK = 0.15


def tc_start(keys, t):
    """Перекодирование с точной секунды t: ffmpeg декодирует от предыдущего ключевого кадра и выбрасывает всё до t —
    у 4K с редкими ключевыми кадрами это секунды (у «Аватара» они через 2,5–10 с; замер 31.10 на процессоре сервера:
    до первого фрагмента 3,56 → 2,62 с). Поэтому старт — от ближайшего ключевого кадра (k + TC_SEEK), если он не
    раньше t больше чем на 3 с (продолжение с чуть более раннего места) и не позже чем на 1,5 с (пропуск); иначе — t."""
    starts = [k + TC_SEEK for k in keys if -3 <= k + TC_SEEK - t <= 1.5]
    return math.floor(min(starts, key=lambda x: abs(x - t)) * 1000) / 1000 if starts else t


def keyframe(key, info, t, compat=False, tc=False):
    """Ключевой кадр видео около t (секунды от начала): ffmpeg с копированием видео всё равно начнёт с ключевого
    кадра, поэтому старт ровно с него — тогда время на шкале и субтитры совпадают с картинкой точно (иначе — до
    нескольких секунд разницы). Не нашёлся — t как есть. Перекодируемое видео начинается ровно с t — искать нечего
    (а поиск у больших AVI — лишнее открытие файла); кроме прокси ПК (tc) у файлов с индексом ключевых кадров
    (MKV, Blu-ray): там старт — tc_start."""
    title = disc_title(key, info.get("title")) if info.get("titles") else None
    mkv = not title and key.lower().endswith((".mkv", ".webm"))
    # копия начинается ровно с ключевого кадра — ей tc_start нельзя
    tc = tc and (mkv or bool(title)) and not copy_video(info, compat)
    if t <= 0 or not info.get("video"):
        return 0.0
    if not copy_video(info, compat) and not tc:
        return t
    source, tmp = transcode_input(key, info)
    base, shift = info.get("start") or 0, 0.0
    name = title["items"][0][0] if title else None  # клип диска, в котором точка t
    if title and len(title["items"]) > 1:
        # Склейку клипов ffprobe перематывать не умеет — ищем в нужном клипе. ffmpeg (concat) кладёт клип i на шкалу
        # с суммы длительностей предыдущих (из плейлиста), вычитая его собственное начало (start_time).
        if tmp:
            Path(tmp).unlink(missing_ok=True)
        tmp = None
        for name, duration in title["items"]:
            if t < shift + duration or name == title["items"][-1][0]:
                break
            shift += duration
        clip = clip_key(key, name)
        out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", local_url(clip)],
                             capture_output=True, text=True, timeout=30)
        try:
            base = float(out.stdout.strip()) - shift
        except ValueError:
            return t
        source = ["-i", local_url(clip)]
    if keys := (mkv_keyframes(key) if mkv else disc_keyframes(key, name) if title else None):
        if tmp:
            Path(tmp).unlink(missing_ok=True)
        if tc:
            return tc_start([k - base for k in keys], t)
        if title:  # Blu-ray: как ffprobe в .m2ts — первый ключевой кадр после t (тот выбирал иногда следующий за ним)
            i = bisect.bisect_right(keys, t + base - 0.003)
            if i >= len(keys):
                return t
            # H.264: ключевой кадр без своих SPS/PPS — шаг назад, к ближайшему с ними (не дальше 8 точек и 5 с):
            # продолжение и старт чуть раньше t плеер принимает (k ≤ end)
            spns = _disc_spn.get((key, name, (catalog_file(key) or {}).get("mtime")))
            if spns and len(spns) == len(keys) and (info.get("video") or {}).get("codec") == "h264":
                for j in range(i, max(-1, i - 9), -1):
                    if keys[i] - keys[j] > 5:
                        break
                    if disc_entry_sps(key, name, spns[j]) is not False:
                        i = j
                        break
            k = keys[i] - base
        else:  # MKV: как ffprobe — последний ключевой кадр не позже t (t раньше первого — первый)
            k = keys[max(0, bisect.bisect_right(keys, t + base + 0.0005) - 1)] - base
        return max(0.0, math.floor(k * 1000) / 1000) if abs(k - t) < 30 else t
    if tc:  # индекса нет — точно с t: поиск ffprobe (0,5–1,4 с) съел бы выигрыш
        if tmp:
            Path(tmp).unlink(missing_ok=True)
        return t
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
             "-read_intervals", f"{t + base:.3f}%+3", "-show_entries", "frame=pts_time", "-of", "csv=p=0", *source],
            capture_output=True, text=True, timeout=30,
        )
        k = float(out.stdout.split()[0].strip(",")) - base
    except (subprocess.TimeoutExpired, IndexError, ValueError):
        return t
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)
    return max(0.0, math.floor(k * 1000) / 1000) if abs(k - t) < 30 else t


def subs_outputs(info, sid, pc=False):
    """Выходы ffmpeg для текстовых субтитров сеанса: каждая дорожка — свой WebVTT-файл, пишется по мере чтения
    фильма (тем же ffmpeg, что и видео, — время совпадает). Картинки (PGS, VobSub) в текст не переводятся.
    pc — для прокси ПК: файлы пишет он, вместо папки сеанса — {SUBS}."""
    subs = [s for s in info.get("subs", []) if s.get("text")]
    if not sid or not subs:
        return []
    if pc:
        return [a for s in subs for a in
                ("-map", f"0:s:{s['i']}", "-c:s", "webvtt", "-flush_packets", "1", "-f", "webvtt", f"{{SUBS}}/{s['i']}.vtt")]
    now = time.time()
    for d in SUBS_DIR.glob("*") if SUBS_DIR.exists() else []:
        if now - d.stat().st_mtime > SUBS_KEEP:
            shutil.rmtree(d, ignore_errors=True)
    out = SUBS_DIR / sid
    out.mkdir(parents=True, exist_ok=True)
    args = []
    for s in subs:
        args += ["-map", f"0:s:{s['i']}", "-c:s", "webvtt", "-flush_packets", "1", "-f", "webvtt", str(out / f"{s['i']}.vtt")]
    return args


# Громкость для обычных колонок. Звук кино сведён для зала (тихие диалоги, громкие пики), после сведения 5.1 → стерео
# кажется тихим (~−18,5 LUFS). Сначала — в стерео, потом выравнивание.
# dynaudnorm, а не loudnorm: однопроходный loudnorm подбирает усиление по звуку от точки старта потока и меняет его
# медленно (~30–40 с), а каждая перемотка/переключение — новый поток: тихая сцена «Титаника» в «Погромче» звучала на
# −27 LUFS при старте с громкого места и на −13 при старте изнутри неё. dynaudnorm считает по окну ~4 с (f×g) с
# упреждением — от точки старта не зависит (разница ≤ 0,3 дБ). alimiter — от перегрузки, latency — без сдвига звука.
# Подобрано на «Воспоминаниях» / «Титанике» (минута обычных сцен): нормализованный −15,2 / −15,5 LUFS,
# погромче −11,9 / −12,5 LUFS (пики ≤ −0,7 дБ) — уровень громких роликов YouTube / VK Видео.
LOUDNORM = {
    "1": "aresample=ochl=stereo,dynaudnorm=f=250:g=15:p=0.9:m=14:r=0.2,alimiter=limit=0.84:level=false:latency=true",  # «Нормализованный»
    "2": "aresample=ochl=stereo,dynaudnorm=f=250:g=15:p=0.98:m=30:r=0.5:s=8,alimiter=limit=0.89:level=false:latency=true",  # «Погромче»
}


# -- Прокси ПК (web/kinoteka-proxy.py): совместимое видео делает видеокарта компьютера зрителя — в исходном размере
# (4K), без нагрузки на сервер. Команду ffmpeg собирает сервер (здесь), прокси только запускает её: какие кодер и
# перевод HDR есть на его видеокарте, он узнаёт при запуске проверками pc_tests — первый сработавший по порядку.
# Кодер H.264: NVIDIA, Intel, AMD; ни одного — процессор (тогда до 1080p, как на сервере).
# forced idr — принудительные ключевые кадры (см. PC_FIRST_KEYS) делать IDR: иначе это просто I-кадры без пометки
# «ключевой», и фрагмент на них не начинается. У AMF такого ключа в сборках нет — у него первый фрагмент как раньше.
PC_ENCODERS = {
    "h264_nvenc": ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-profile:v", "high", "-forced-idr", "1"],
    "h264_qsv": ["-c:v", "h264_qsv", "-preset", "medium", "-profile:v", "high", "-forced_idr", "1"],
    "h264_amf": ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "vbr_peak", "-profile:v", "high"],
    "libx264": ["-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high"],
}
# HDR → SDR: (параметры ffmpeg до входа, фильтр). libplacebo (Vulkan) — mobius, как у сервера, но белый SDR у него
# 203 нит, темнее (средняя яркость кадров «Хода королевы» — 42 против 63); gamma=1.3 возвращает её (66 / 45 / 40
# против 63 / 45 / 41 на трёх кадрах). OpenCL — только запасной: tonemap_opencl сам меряет пик и среднюю яркость
# сцены (выключить нельзя) и в светлых сценах зовёт кривую с пиком меньше 1 — mobius при этом ломается: светá
# выбеливаются пятнами или уходят в чёрное («Человек-паук: Новый день», 02.11 — заставки в начале); reinhard так не
# ломается (param=1 — средняя яркость трёх кадров ближе к серверу: 61 / 148 / 101 против 54 / 152 / 87).
# Процессор — до 1080p.
PC_TONEMAP = {
    "placebo": (["-init_hw_device", "vulkan"],
                "libplacebo=tonemapping=mobius:peak_detect=0:gamma=1.3:colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv:format=nv12"),
    "opencl": (["-init_hw_device", "opencl=ocl", "-filter_hw_device", "ocl"],
               # формат после hwdownload — обязательно: иначе ffmpeg выбирает любой (в проверке с null — monow) и не может
               "format=p010le,hwupload,tonemap_opencl=tonemap=reinhard:param=1:desat=0:t=bt709:m=bt709:p=bt709:r=tv:format=nv12,hwdownload,format=nv12"),
    "cpu": ([], TONEMAP),
}
PC_PORT = 47800  # порт прокси на компьютере зрителя (тот же — в web/kinoteka-proxy.py и web/app.js)
# Первые 2 с — ключевой кадр каждые 0,5 с: поток fMP4 режется на фрагменты по ключевым кадрам, и первый уходит в плеер,
# только когда закодировано всё до второго ключевого (при -g 48 — 2 с 4K через декодирование, перевод HDR и кодер).
# Замер 31.10 («Аватар» 4K HDR, процессор сервера вместо видеокарты): до первого фрагмента 4,17 → 3,56 с.
PC_FIRST_KEYS = ["-force_key_frames", "expr:lt(t,2)*gte(t,n_forced*0.5)"]


def pc_tests():
    """Проверки прокси при запуске (команды ffmpeg без пути к нему): кодер — на кадрах 4K, перевод HDR — на кадрах PQ."""
    base = ["-hide_banner", "-loglevel", "error", "-nostdin"]
    src = ["-f", "lavfi", "-i", "color=c=gray:s=3840x2160:r=24"]
    hdr = ["-f", "lavfi", "-i", "color=c=gray:s=640x360:r=24,format=p010le,"
           "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc"]
    return {
        "enc": [[e, [*base, *src, "-vf", "format=yuv420p" if e == "libx264" else "format=nv12", *args, "-frames:v", "3", "-f", "null", "-"]]
                for e, args in PC_ENCODERS.items()],
        "pipe": [[p, [*base, *hw, *hdr, "-vf", tm, "-frames:v", "3", "-f", "null", "-"]] for p, (hw, tm) in PC_TONEMAP.items()],
    }


def pc_cpu(v, pc):
    """Прокси ПК перекодирует процессором (кодер или перевод HDR) — тогда до 1080p, как сервер."""
    return pc["enc"] == "libx264" or (bool(v.get("hdr")) and pc["pipe"] == "cpu")


def pc_video(v, pc):
    """Перекодирование видео прокси ПК: (параметры до входа, параметры видео). Видеокарта — в исходном размере,
    битрейт с запасом (поток не идёт по сети); процессор (кодер или перевод HDR) — до 1080p, как сервер."""
    hdr = bool(v.get("hdr"))
    pre, tm = PC_TONEMAP[pc["pipe"]] if hdr else ([], None)
    cpu = pc_cpu(v, pc)
    h = min(1080, v.get("height") or 1080) if cpu else v.get("height") or 1080
    rate = 30 if h > 1440 else 12 if h > 720 else 6  # Мбит/с: 4K — ~4 МБ/с, в буфер нового плеера (~110 МБ) — ~30 с
    vf = [*(["bwdif=mode=send_frame:deint=interlaced"] if v.get("interlaced") else []),
          *(["scale='min(1920,iw)':-2:flags=bilinear"] if cpu else []), *([tm] if tm else []),
          "format=yuv420p" if pc["enc"] == "libx264" else "format=nv12"]
    rc = ["-crf", "21"] if pc["enc"] == "libx264" else ["-b:v", f"{rate}M", "-maxrate", f"{rate * 3 // 2}M", "-bufsize", f"{rate * 2}M"]
    return ["-hwaccel", "auto", *pre], ["-vf", ",".join(vf), *PC_ENCODERS[pc["enc"]], *rc, *PC_FIRST_KEYS,
                                        "-g", "48", "-keyint_min", "24"]


def transcode_cmd(key, info, audio, start, source, sid=None, compat=False, norm=None, progress_fd=None, mse=False, pc=None):
    """compat — совместимое видео: H.264 8 бит до 1080p, SDR (то, что показывает любой браузер).
    progress_fd — канал для -progress (докуда поток уже отдан, раз в секунду).
    mse — для нового плеера (MSE): без edit list, см. ниже.
    pc — для прокси ПК ({enc, pipe} — его кодер и перевод HDR): команда без пути к ffmpeg, перекодирует видеокарта."""
    v = info.get("video") or {}
    pre = []
    if copy_video(info, compat):
        # Перед перемоткой ffmpeg сам отступает на 0,13 с (поправка на B-кадры) и попадает на ПРЕДЫДУЩИЙ ключевой
        # кадр — с копированием видео пошло бы оттуда (на целый GOP раньше), а звук — с нужной секунды; fMP4 начинает
        # каждую дорожку с нуля, и картинка отставала бы на эти секунды («300 спартанцев: Расцвет империи» — ~8 с).
        # copypriorss 0 выбрасывает видео до точки старта: поток начинается с ключевого кадра start (-ss чуть раньше него).
        # hvc1 — пометка HEVC, которую понимают все браузеры (Safari — только её); но она требует параметры кодека
        # (VPS/SPS/PPS) в заголовке. Если в исходном MP4 они только в потоке (inband), заголовок вышел бы пустым и поток
        # не разобрал бы никто — ни браузер (висел на открытии), ни ffmpeg. Через Annex B муксер берёт их из первого кадра.
        # H.264: h264_redundant_pps — на Blu-ray PPS (всегда id 0) меняется почти в каждой группе кадров (pic_init_qp),
        # а Chrome перед каждым ключевым кадром MP4 подставляет SPS/PPS из заголовка (avcC — из начала потока). Ключевой
        # кадр без своего PPS декодировался с чужим: программный декодер — ошибка, видеокарта — цветные полосы во весь
        # экран («Город грехов» с 661,7 с, 04.11). Фильтр делает все PPS одинаковыми, пересчитывая QP в заголовках
        # срезов; картинка та же до бита (framemd5), процессор — +0,5 % ядра на 1080p.
        vargs = ["-c:v", "copy", "-copypriorss:v", "0", *(["-bsf:v", "hevc_mp4toannexb"] if v.get("inband") else []),
                 *(["-bsf:v", "h264_redundant_pps"] if v["codec"] == "h264" else []),
                 *(["-tag:v", "hvc1"] if v["codec"] == "hevc" else [])]
    else:
        # bwdif — устранение чересстрочности (кадр на кадр: 25i → 25p); кадры без пометки «через строку» — как есть
        vf = [*(["bwdif=mode=send_frame:deint=interlaced"] if v.get("interlaced") else []),
              "scale='min(1920,iw)':-2:flags=bilinear", *([TONEMAP] if v.get("hdr") else []), "format=yuv420p"]
        vargs = ["-vf", ",".join(vf), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-g", "48", "-keyint_min", "24"]
        if pc:
            pre, vargs = pc_video(v, pc)
    return [
        *([] if pc else [FFMPEG]), "-hide_banner", "-loglevel", "error", "-nostdin",
        *(["-progress", f"pipe:{progress_fd}", "-stats_period", "1"] if progress_fd is not None else []),
        *pre, "-ss", f"{max(0.0, start - 0.001):.3f}", *source,
        "-map", "0:V:0?", "-map", f"0:a:{audio}?", *vargs,
        *(["-af", LOUDNORM[norm]] if norm in LOUDNORM else []), "-c:a", "aac", "-b:a", "224k", "-ac", "2",
        "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1", "-max_muxing_queue_size", "4096",
        # delay_moov + use_editlist: заголовок пишется после первого фрагмента и с edit list — иначе fMP4 начинает каждую
        # дорожку с нуля, и видео с B-кадрами отставало бы от звука на задержку переупорядочивания (~2 кадра, 83 мс).
        # MSE (новый плеер) edit list не обязан понимать — там вместо него отрицательные сдвиги времени показа (trun v1):
        # первый кадр сразу на нуле. Замер на ролике со вспышками и писками (копия и перекодирование): картинка — точно
        # на месте, звук — на ~21 мс позже (задержка кодера AAC, её убирал edit list; на слух не заметно).
        "-use_editlist", "0" if mse else "1",
        "-f", "mp4", "-movflags", f"frag_keyframe+empty_moov+default_base_moof+delay_moov{'+negative_cts_offsets' if mse else ''}",
        "pipe:1",
        *subs_outputs(info, sid, bool(pc)),
    ]


# Обновление одной карточки фильма или сериала пишет в кэш movie_db.py — поэтому не одновременно с прогоном.
refresh_lock = threading.Lock()


def refresh_film(key):
    """Кнопка «Обновить» в карточке фильма или сериала: карточка и съёмочная группа заново (2 запроса), у сериала —
    и список серий (3-й); запись в кэше и в catalog.json — сразу, без прогона по папкам."""
    e = catalog_entry(key)
    if not e or not e.get("id"):
        raise ApiError(404, "Фильм не сопоставлен с Кинопоиском")
    if not refresh_lock.acquire(blocking=False):
        raise ApiError(409, "Карточка уже обновляется")
    try:
        if scan.running() or scan.external():
            raise ApiError(409, "Идёт обновление каталога — попробуйте после него")
        kp_id, series = e["id"], e.get("type") == "series"
        d = api_get(f"/api/v2.2/films/{kp_id}")
        crew = mdb.compact_crew(api_get(f"/api/v1/staff?filmId={kp_id}"))
        eps = mdb.compact_seasons(api_get(f"/api/v2.2/films/{kp_id}/seasons")) if series else None
        films = mdb.load_json(mdb.CACHE_DIR / "films.json", {})
        if d:
            films[str(kp_id)] = mdb.compact_film(d, kp_id, details=True)
        crews = mdb.load_json(mdb.CACHE_DIR / "staff.json", {})
        crews[str(kp_id)] = crew
        mdb.save_json(mdb.CACHE_DIR / "films.json", films)
        mdb.save_json(mdb.CACHE_DIR / "staff.json", crews, compact=True)
        if eps:
            seasons = mdb.load_json(mdb.SEASONS_FILE, {})
            seasons[str(kp_id)] = eps
            mdb.save_json(mdb.SEASONS_FILE, seasons, compact=True)

        cat = mdb.load_json(mdb.CATALOG_FILE, {})
        ov = load_overrides()
        updated = None
        group = "series" if series else "films"
        for i, old in enumerate(cat.get(group, [])):
            if old.get("id") != kp_id or str(kp_id) not in films:
                continue
            film = films[str(kp_id)]
            show = next((o["show"] for f in old["files"] if isinstance(o := ov.get(f"{f['src']}/{f['rel']}"), dict)
                         and o.get("show")), {})
            new = mdb.film_entry(old["key"], kp_id, film, show, crew, cat.setdefault("persons", {}))
            new.update(files=old["files"], added=old.get("added"))
            if series:  # серии раскладываются по новому списку (вышел сезон, Кинопоиск поправил нумерацию)
                new.update(endYear=film.get("endYear"), completed=film.get("completed"), type="series",
                           alt=old.get("alt", []), alias=old.get("alias", []), eps=eps["items"])
                mdb.arrange_episodes(new)
            cat[group][i] = new
            if new["key"] == key:
                updated = new
        mdb.save_json(mdb.CATALOG_FILE, cat, compact=True)
        warm_gzip()
        return updated
    finally:
        refresh_lock.release()


# ---------------------------------------------------------------- обновление каталога

class ScanRunner:
    """Один прогон movie_db.py в фоне; вывод — в logs/web_<время>.txt и в память для страницы."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.lines = []
        self.started = self.finished = self.code = None
        self.report = self.auto = False

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    @staticmethod
    def external():
        """movie_db.py этой установки, запущенный не с сайта (из консоли). Копия Кинотеки в другой папке — не он."""
        mine, script = os.getpid(), ROOT / "movie_db.py"
        for d in Path("/proc").iterdir():
            if not d.name.isdigit() or int(d.name) == mine:
                continue
            try:
                cmd = (d / "cmdline").read_bytes().split(b"\0")
                if b"--dry-run" in cmd:
                    continue
                for c in cmd:
                    if c.endswith(b"movie_db.py") and ((d / "cwd").resolve() / os.fsdecode(c)).resolve() == script:
                        return True
            except OSError:
                continue
        return False

    def start(self, report=False, auto=False):
        """report — ещё и Markdown-отчёт в reports/ (кнопка «Сформировать отчёт»); auto — запуск автодогрузкой."""
        with self.lock:
            if self.running() or self.external() or refresh_lock.locked():
                return False
            self.lines, self.started, self.finished, self.code = [], now_str(), None, None
            self.report, self.auto = report, auto
            LOGS_DIR.mkdir(exist_ok=True)
            log = LOGS_DIR / f"web_{datetime.now(TZ):%Y-%m-%d_%H-%M-%S}.txt"
            self.proc = subprocess.Popen(
                [sys.executable, "-u", str(ROOT / "movie_db.py"), *(["--report"] if report else []),
                 *(["--auto"] if auto else [])], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            )
            threading.Thread(target=self._read, args=(self.proc, log), daemon=True).start()
            return True

    def _read(self, proc, log):
        with open(log, "w", encoding="utf-8") as f:
            for line in proc.stdout:
                self.lines.append(line.rstrip("\n"))
                f.write(line)
                f.flush()
        proc.wait()
        self.code, self.finished = proc.returncode, now_str()
        if self.code == 0:
            warm_gzip()
            autofill.start_bios()  # после обновления — биографии на остаток лимита

    def state(self, since=0):
        running = self.running()
        return {
            "running": running, "external": not running and self.external(),
            "started": self.started, "finished": self.finished, "code": self.code, "report": self.report, "auto": self.auto,
            "lines": self.lines[since:], "total": len(self.lines),
        }


scan = ScanRunner()


# ---------------------------------------------------------------- автодогрузка

_prio = {"mtime": None, "ids": []}


def bios_stats():
    """Сколько приоритетных биографий (mdb.priority_persons) уже загружено."""
    try:
        mtime = mdb.CATALOG_FILE.stat().st_mtime
    except FileNotFoundError:
        return {"priority": 0, "cached": 0}
    if mtime != _prio["mtime"]:
        _prio.update(mtime=mtime, ids=mdb.priority_persons(mdb.load_json(mdb.CATALOG_FILE, {})))
    return {"priority": len(_prio["ids"]), "cached": sum(1 for p in _prio["ids"] if str(p) in persons)}


class AutoFill:
    """Автодогрузка (решение пользователя 20.10). Раз в AUTO_CHECK смотрит остаток лимита; когда суточный счётчик
    обнулился (или автозапуска не было AUTO_STALE, а лимит есть) — один раз запускает movie_db.py --auto: новые файлы,
    состав, страна/длительность/слоган, свежие рейтинги. После любого успешного обновления — биографии приоритетных
    персон с фото. Всё — с запасом RESERVE запросов для сайта."""

    def __init__(self):
        self.state = mdb.load_json(AUTO_FILE, {})
        self.bios = {"running": False, "done": 0, "left": None}
        self.pending = False
        self.lock = threading.Lock()

    def save(self):
        mdb.save_json(AUTO_FILE, self.state)

    def loop(self):
        time.sleep(30)
        while True:
            try:
                self.check()
            except Exception as e:  # noqa: BLE001 — фоновый поток не должен умирать
                sys.stderr.write(f"{now_str()} автодогрузка: {e!r}\n")
            try:
                self.dates()
            except Exception as e:  # noqa: BLE001 — Wikidata недоступна: повторим при следующей проверке
                sys.stderr.write(f"{now_str()} Wikidata: {e!r}\n")
            time.sleep(AUTO_CHECK)

    def check(self):
        q = quota(0)
        if not q:
            return
        last = self.state.get("lastUsed")
        reset = last is not None and q["used"] < last
        stale = time.time() - self.state.get("lastRunTs", 0) > AUTO_STALE and q["limit"] - q["used"] > RESERVE + 50
        self.state["lastUsed"] = q["used"]
        self.save()
        if reset or stale or self.pending:
            if scan.start(auto=True):
                self.pending = False
                self.state.update(lastRun=now_str(), lastRunTs=time.time())
                self.save()
                print(f"{now_str()} автодогрузка: запущено обновление (израсходовано {q['used']} из {q['limit']})", flush=True)
            else:
                self.pending = True  # идёт обновление вручную — попробовать при следующей проверке

    def dates(self):
        """Даты смерти и рождения из Wikidata (wd_persons) — у персон, у которых их нет на Кинопоиске: новые — при
        ближайшей проверке, остальные — раз в WD_RECHECK (кто-то умер, в Wikidata исправили дату). Лимит Кинопоиска
        не тратит. В persons.json — "wd": {"ts", "death", "birth", "place", "q"} (ничего не нашлось — только "ts")."""
        now = int(time.time())
        with persons_lock:
            todo = [k for k, p in persons.items() if not p.get("missing") and not (p.get("death") and p.get("birthday"))
                    and p.get("wd", {}).get("ts", 0) <= max(WD_SINCE, now - WD_RECHECK)]
            no_death = [k for k in todo if not persons[k].get("death")]
            no_birth = [k for k in todo if not persons[k].get("birthday")]
        if not todo:
            return
        found = wd_persons(no_death, no_birth)
        changed, births = [], 0
        with persons_lock:
            for k in todo:
                if not (p := persons.get(k)):
                    continue
                old, new = p.get("wd", {}), found.get(k, {})
                if new.get("death") != old.get("death"):
                    changed.append(f"{p.get('nameRu') or p.get('nameEn') or k} — {new.get('death', 'убрана')}")
                births += new.get("birth") != old.get("birth")
                p["wd"] = {"ts": now, **new}
            mdb.save_json(PERSONS_FILE, persons, compact=True)
        print(f"{now_str()} Wikidata: проверено персон {len(todo)}, найдено дат смерти"
              f" {sum('death' in v for v in found.values())}, рождения {sum('birth' in v for v in found.values())}"
              + (f"; даты рождения новые или изменились: {births}" if births else "")
              + (f"; даты смерти новые или изменились ({len(changed)}): " + "; ".join(changed) if changed else ""), flush=True)

    def start_bios(self):
        with self.lock:
            if self.bios["running"]:
                return
            self.bios["running"] = True
        threading.Thread(target=self._bios, daemon=True).start()

    def _bios(self):
        try:
            todo = [p for p in mdb.priority_persons(mdb.load_json(mdb.CATALOG_FILE, {})) if str(p) not in persons]
            self.bios.update(done=0, left=len(todo))
            budget = 0
            for pid in todo:
                if budget <= 0:  # остаток уточняется каждые 50 запросов
                    q = quota(0)
                    budget = min(50, q["limit"] - q["used"] - RESERVE) if q else 0
                    if budget <= 0:
                        break
                if scan.running():
                    break
                try:
                    person(pid)
                except ApiError:
                    break
                budget -= 1
                self.bios["done"] += 1
                self.bios["left"] -= 1
                time.sleep(0.15)
            if self.bios["done"]:
                print(f"{now_str()} автодогрузка: биографий загружено {self.bios['done']}, осталось {self.bios['left']}", flush=True)
        finally:
            self.bios["running"] = False
            self.state["biosAt"] = now_str()
            self.save()

    def status(self):
        return {"lastRun": self.state.get("lastRun"), "pending": self.pending, "bios": self.bios,
                "stats": bios_stats(), "checkMin": AUTO_CHECK // 60}


autofill = AutoFill()


# ---------------------------------------------------------------- SMB

_smb = {"ok": False}
_smb_lock = threading.Lock()


_sizes = {}  # путь на шаре → (размер, когда узнали): ffmpeg открывает большой AVI полутора сотнями запросов подряд


def file_size(path):
    size, at = _sizes.get(path, (None, 0))
    if time.time() - at > 30:
        size = smbclient.stat(path, **smb_auth()).st_size
        _sizes[path] = (size, time.time())
    return size


def smb_auth():
    """Учётная запись — в каждый вызов smbclient: без неё берётся первый сеанс соединения, и сменённая в админке
    запись не применялась бы до перезапуска. Идущие просмотры остаются на прежнем сеансе."""
    return {"username": CFG["username"], "password": CFG["password"]}


def smb_path(src, rel):
    with _smb_lock:
        if not _smb["ok"]:
            smbclient.register_session(CFG["server"], **smb_auth())
            _smb["ok"] = True
    return f"\\\\{CFG['server']}\\{src}\\" + rel.replace("/", "\\")


# ---------------------------------------------------------------- журнал просмотров, компьютеры

views_lock = threading.Lock()
_hosts = {}  # IP → (имя в сети или None, когда узнали)
_beats = {}  # (компьютер, ключ записи) → (time, pos, dur): позиция приходит раз в 10 с, пока смотрят, — «смотрит сейчас»
BEAT_LIVE = 60


def machine(ip):
    """Компьютер зрителя: имя в сети (DNS роутера: pc-kids.local → pc-kids), нет имени — IP."""
    name, at = _hosts.get(ip, (None, 0))
    if time.time() - at > 600:
        try:
            name = socket.gethostbyaddr(ip)[0].split(".")[0].lower() or None
        except OSError:
            name = None
        _hosts[ip] = (name, time.time())
    return name or ip


def machine_names():
    """Свои имена компьютеров (админка): имя в сети или IP → «Ноутбук в гостиной»."""
    return mdb.load_json(MACHINES_FILE, {})


def mark_out(m, names=None):
    """Отметка для сайта: в «Последний просмотр» — имя компьютера (своё из админки, иначе имя в сети или IP)."""
    pc = (m.get("last") or {}).get("pc")
    if not pc:
        return m
    names = machine_names() if names is None else names
    return {**m, "last": {**m["last"], "pc": names.get(pc) or pc}}


def apply_mark(m, body, e, now, pc):
    """Отметка записи после POST /api/marks (пустая — убрать). Состояние (решение пользователя 22.10): watched —
    «просмотрено полностью», started — «просмотр начат» (или есть отметки серий / позиция — см. viewState в app.js),
    иначе «не смотрел». Позицию при «Не смотрел» забывает api_marks."""
    m, today, state = dict(m), f"{now:%Y-%m-%d}", body.get("state")
    if state == "full" or body.get("watched") is True:
        # у сериала — какие серии были на момент отметки: появятся новые — станет «начат»
        m.update(watched=today, have=episode_codes(e) if e else None, started=None)
        if state == "full" and m["have"]:  # вручную — отмечаются все серии из коллекции
            m["eps"] = sorted(set(m.get("eps", [])) | set(m["have"]))
    elif body.get("watched") is False:
        m.update(watched=None, have=None)
    elif state == "started":  # вручную; reset — сериал из «полностью»: отметки серий снимаются
        m.update(watched=None, have=None, started=today, **({"eps": None} if body.get("reset") else {}))
    elif state == "none":  # вручную — снимается всё
        m.update(watched=None, have=None, started=None, eps=None)
    if body.get("started") and not m.get("watched"):  # 30 с просмотра; у просмотренного — не меняется
        m.setdefault("started", today)
    if "fav" in body:
        m["fav"] = bool(body["fav"])
    if isinstance(body.get("eps"), list):  # просмотренные серии сериала: «1-3» — 1 сезон, 3 серия
        codes = {str(x) for x in body["eps"]}
        eps = set(m.get("eps", []))
        m["eps"] = sorted(eps | codes if body.get("seen") else eps - codes)
        # сняли отметку с серии, которая есть на шаре, — уже не «полностью» (серии без файлов — смотрели раньше
        # где-то ещё — на «полностью» не влияют)
        if not body.get("seen") and (not e or codes & set(episode_codes(e))):
            m.update(watched=None, have=None)
    if "opened" in body:  # открыт или закрыт плеер (у сериала — какая серия): «Последний просмотр» — когда и где
        m["last"] = {"at": f"{now:%Y-%m-%d %H:%M}", **({"ep": str(body["opened"])} if body["opened"] else {}),
                     "pc": pc}
    return {k: v for k, v in m.items() if v}


def shared_mark(body):
    """Что из отметки учётки с отдельной историей пишется и в общую (решение пользователя 18.11: дома видно всё, что
    она смотрит): открыт и закрыт плеер («Последний просмотр» — «<учётка> · снаружи»), «начат», «просмотрено»,
    просмотренные серии, вручную «полностью». Только в её истории: избранное (своё — решение пользователя) и ручные
    сбросы — «Не смотрел», «начат» из «полностью», снятые отметки серий: общей истории она не видит и стирать её не
    должна. Пусто — в общую ничего."""
    out = {k: body[k] for k in ("opened", "started") if k in body}
    if body.get("watched") is True:
        out["watched"] = True
    if body.get("state") == "full":
        out["state"] = "full"
    elif body.get("state") == "started":
        out["started"] = True  # без сброса «полностью» и отметок серий
    if isinstance(body.get("eps"), list) and body.get("seen"):
        out.update(eps=body["eps"], seen=True)
    return out


def ep_code(f):
    """Серия файла: «1-3» (как episode_codes); у файла с несколькими сериями — первая."""
    return f"{'x' if f.get('s') is None else f['s']}-{f['e'][0]}" if f.get("e") else None


def log_view(ev, key, e, ip, pc, **extra):
    """Событие в журнал просмотров (data/views.jsonl): open / close — встроенный плеер, vlc — скачан плейлист.
    pc — компьютер зрителя (Handler.pc: дома — имя в сети, снаружи — «<учётка> · снаружи»)."""
    rec = {"t": f"{datetime.now(TZ):%Y-%m-%d %H:%M:%S}", "ev": ev, "key": key,
           "title": (e or {}).get("ru") or (e or {}).get("orig") or key, "pc": pc, "ip": ip,
           **{k: v for k, v in extra.items() if v not in (None, "")}}
    with views_lock, open(VIEWS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def view_sessions(limit=3000):
    """Журнал для админки — просмотры, свежие сверху. Просмотр — от открытия плеера до закрытия или до другой серии
    (следующая часть фильма — тот же просмотр). Не закрыт (вкладку убили, маяк не дошёл) — без конца; позиция
    приходила только что — «смотрит сейчас»."""
    rows, by_sid = [], {}
    try:
        lines = VIEWS_FILE.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        base = {k: r.get(k) for k in ("key", "title", "ep", "pc", "ip", "file")}
        if r.get("ev") == "vlc":
            rows.append({**base, "start": r["t"], "vlc": True})
            continue
        prev = by_sid.get(r.get("sid"))
        if r.get("ev") == "open":
            if prev and prev["key"] == r["key"] and prev.get("ep") == r.get("ep"):
                prev.update(file=r.get("file"), end=None, closed=False)
                continue
            if prev and not prev.get("end"):
                prev["end"] = r["t"]
            by_sid[r.get("sid")] = row = {**base, "start": r["t"]}
            rows.append(row)
        elif r.get("ev") == "close" and prev:
            prev.update(end=r["t"], pos=r.get("pos"), dur=r.get("dur"), closed=True)
    rows.reverse()
    now, seen = time.time(), set()
    for row in rows:  # «смотрит сейчас» — только самый свежий незакрытый просмотр этой записи с этого компьютера
        if row.get("end") or row.get("vlc") or (row["pc"], row["key"]) in seen:
            continue
        seen.add((row["pc"], row["key"]))
        if (b := _beats.get((row["pc"], row["key"]))) and now - b[0] < BEAT_LIVE:
            row.update(live=True, pos=b[1], dur=b[2])
    return rows[:limit]


# ---------------------------------------------------------------- админка

ADMIN_COOKIE = "kino_admin"
ADMIN_TTL = 30 * 86400               # вход помнится 30 дней
DEFAULT_ADMIN = ("admin", "admin")   # пока пароль не сменён в админке (решение пользователя 22.10)
admin_lock = threading.Lock()


def same(a, b):
    return hmac.compare_digest(str(a).encode(), str(b).encode())


def admin_user():
    return (CFG.get("admin") or {}).get("user") or DEFAULT_ADMIN[0]


def admin_check(user, pw):
    """Логин и пароль админки: в config.json — admin.user и admin.password (PBKDF2), пока не задан — admin / admin."""
    stored = (CFG.get("admin") or {}).get("password")
    if not stored:
        return same(user, DEFAULT_ADMIN[0]) & same(pw, DEFAULT_ADMIN[1])
    return same(user, admin_user()) & same(hash_password(pw, stored.split("$")[1]), stored)


def admin_token(exp=None):
    """Вход — подписанная cookie: срок и HMAC (admin.secret в config.json). Сменили пароль — secret новый,
    прежние входы недействительны."""
    secret = (CFG.get("admin") or {}).get("secret")
    if not secret:
        secret = secrets.token_hex(32)
        update_config(lambda cfg: cfg.setdefault("admin", {}).setdefault("secret", secret))
        secret = CFG["admin"]["secret"]
    exp = exp or int(time.time()) + ADMIN_TTL
    return f"{exp}.{hmac.new(secret.encode(), f'{admin_user()}|{exp}'.encode(), hashlib.sha256).hexdigest()}"


def admin_token_ok(token):
    exp = token.partition(".")[0]
    if not exp.isdigit() or int(exp) < time.time() or not (CFG.get("admin") or {}).get("secret"):
        return False
    return same(admin_token(int(exp)), token)


# ---------------------------------------------------------------- доступ снаружи

# Сайт открыт и вне домашней сети (решение пользователя 17.11): из дома — как раньше, без входа; с остальных адресов —
# только после входа по учётке (config.json → users: имя → {password, secret, admin}). Замков два: Caddy спрашивает
# /api/auth/check перед каждым внешним запросом (forward_auth), и тот же разбор (allowed) — в начале каждого запроса
# здесь (Handler.gate): ошибка в правилах Caddy сайт не открывает. Адрес роутера своим не считается: если роутер
# подменит адрес клиента при пробросе порта (или петлёй NAT), такой запрос — как снаружи, а не как из дома.
# Админка снаружи — по флагу учётки admin, без пароля админки (решение пользователя 17.11); дома — как раньше.
# Домашние сети и «не дом» (роутер) — config.json → home_nets, not_home (тот же список — в правилах Caddy); меняются
# руками (или переменными HOME_NETS, NOT_HOME), с перезапуском. Нет home_nets — домом считается только сам сервер.
# Адрес зрителя за обратным прокси — из X-Forwarded-For, но только от своих прокси: сам сервер (Caddy здесь) и
# trusted_proxies (прокси в соседнем контейнере или на другом компьютере). Заголовки прокси от чужого адреса — запрос
# «не из дома», даже если сам прокси в домашней сети: иначе прокси, выставленный в интернет, открыл бы сайт всем.
# Нет not_home в config.json — «не дом» шлюз по умолчанию: без Docker это роутер, в Docker — шлюз сети контейнера. Через
# шлюз приходят запросы с подменённым адресом (проброс порта с подменой, Docker без root, Docker Desktop, localhost хоста).
def config_addresses(key, parse):
    out = []
    for n in CFG.get(key) or []:
        try:
            out.append(parse(n))
        except ValueError:
            print(f"config.json → {key}: «{n}» — не адрес, пропущен", flush=True)
    return tuple(out)


LOOPBACK = (ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128"))
HOME_NETS = LOOPBACK + config_addresses("home_nets", lambda n: ipaddress.ip_network(n, strict=False))
def default_gateways():
    """Шлюз по умолчанию (IPv4) из /proc/net/route."""
    out = []
    try:
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            f = line.split()
            if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
                out.append(ipaddress.ip_address(socket.inet_ntoa(struct.pack("=I", int(f[2], 16)))))
    except (OSError, ValueError):
        pass
    return tuple(dict.fromkeys(out))


GATEWAYS = default_gateways()
NOT_HOME = config_addresses("not_home", ipaddress.ip_address) if "not_home" in CFG else GATEWAYS
TRUSTED_PROXIES = LOOPBACK + config_addresses("trusted_proxies", lambda n: ipaddress.ip_network(n, strict=False))
PROXY_HEADERS = ("X-Forwarded-For", "X-Real-IP", "Forwarded")
USER_COOKIE = "kino_user"
USER_TTL = 90 * 86400   # вход снаружи помнится 90 дней и продлевается при заходах (не чаще раза в сутки)
PROXY_TTL = 86400       # токен прокси ПК снаружи: его ffmpeg читает /stream по ссылкам с ним (proxy_cmd)
LOGINS_FILE = DATA_DIR / "logins.jsonl"  # журнал входов снаружи: удачных и нет
FAIL_WINDOW, FAIL_IP, FAIL_USER = 900, 10, 20  # неверных входов за 15 минут: с одного адреса / в одну учётку — пауза
# Снаружи без входа: страница входа и её шрифты, сам вход, «кто я» (страница входа спрашивает, не вошли ли уже),
# проверка для Caddy и проверки видеокарты для прокси ПК (он спрашивает их при запуске, до любого входа; в ответе
# только тестовые команды ffmpeg)
# Установка прокси ПК (текст для PowerShell и сам прокси) — тоже без входа: PowerShell скачивает прокси без cookie, а
# ставить его можно и вне дома (18.11); секретов в них нет — адрес сайта подставляет страница, ключей и паролей нет
OPEN_PATHS = {"/login", "/api/login", "/api/logout", "/api/me", "/api/auth/check", "/api/proxy/tests",
              "/static/kinoteka-proxy-setup.txt", "/static/kinoteka-proxy.py"}
OPEN_PREFIXES = ("/static/fonts/",)
PROXY_PATHS = ("/stream/", "/api/proxy/cmd/")  # куда пускает токен прокси (?tok=)
_fails = {}  # ("ip", адрес) / ("user", имя) → времена неверных входов за FAIL_WINDOW
_fails_lock = threading.Lock()


def parse_ip(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return a.ipv4_mapped if a.version == 6 and a.ipv4_mapped else a


def in_nets(ip, nets):
    a = parse_ip(ip)
    return a is not None and any(a in n for n in nets)


def is_home(ip):
    """Адрес из домашней сети (или сам сервер), кроме роутера."""
    a = parse_ip(ip)
    return a is not None and a not in NOT_HOME and any(a in n for n in HOME_NETS)


def users():
    return CFG.get("users") or {}


def user_sig(name, exp, kind):
    """Подпись токена учётки: её secret (новый при смене пароля и «Выйти везде» — прежние входы недействительны)."""
    secret = (users().get(name) or {}).get("secret")
    return secret and hmac.new(secret.encode(), f"{kind}|{name}|{exp}".encode(), hashlib.sha256).hexdigest()


def user_token(name, kind="web", ttl=USER_TTL):
    """Токен входа: «срок.подпись.имя» (имя — в %-кодировке). kind: web — cookie сайта, proxy — ссылки прокси ПК."""
    exp = int(time.time()) + ttl
    return f"{exp}.{user_sig(name, exp, kind)}.{urllib.parse.quote(name, safe='')}"


def token_user(token, kind="web"):
    """Имя учётки по токену; None — нет токена, подпись не та, срок вышел или учётки больше нет."""
    exp, _, rest = (token or "").partition(".")
    sig, _, name = rest.partition(".")
    name = urllib.parse.unquote(name)
    if not exp.isdigit() or int(exp) < time.time() or not name:
        return None
    good = user_sig(name, int(exp), kind)
    return name if good and same(good, sig) else None


def token_exp(token):
    exp = (token or "").partition(".")[0]
    return int(exp) if exp.isdigit() else 0


def user_check(name, pw):
    """Пароль учётки. Нет такой учётки — хэш всё равно считается: по времени ответа не узнать, есть ли имя."""
    stored = (users().get(name) or {}).get("password") or f"pbkdf2_sha256${'0' * 16}$"
    return same(hash_password(pw, stored.split("$")[1]), stored) and name in users()


def login_wait(ip, name):
    """Сколько секунд ждать до следующей попытки входа (0 — можно): FAIL_IP неверных с адреса или FAIL_USER в учётку
    за FAIL_WINDOW — пауза, пока старые попытки не выйдут из окна."""
    now, wait = time.time(), 0
    with _fails_lock:
        for k, limit in ((("ip", ip), FAIL_IP), (("user", name), FAIL_USER)):
            ts = [t for t in _fails.get(k, []) if now - t < FAIL_WINDOW]
            if ts:
                _fails[k] = ts
            else:
                _fails.pop(k, None)
            if len(ts) >= limit:
                wait = max(wait, FAIL_WINDOW - (now - ts[-limit]))
    return int(wait) + (wait > 0)


def login_failed(ip, name):
    now = time.time()
    with _fails_lock:
        if len(_fails) > 5000:  # перебор с тысяч адресов: старое — вон
            for k in [k for k, ts in _fails.items() if now - ts[-1] >= FAIL_WINDOW]:
                del _fails[k]
        for k in (("ip", ip), ("user", name)):
            _fails.setdefault(k, []).append(now)


def log_login(name, ip, ok):
    rec = {"t": f"{datetime.now(TZ):%Y-%m-%d %H:%M:%S}", "user": name[:40], "ip": ip, "ok": ok}
    with views_lock, open(LOGINS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_logins(limit=300):
    """Последние входы, свежие сверху."""
    try:
        tail = LOGINS_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    except FileNotFoundError:
        return []
    out = []
    for line in reversed(tail):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def allowed(path, qs, user):
    """Пускать ли запрос снаружи: вошёл; страница входа и что ей нужно; токен прокси ПК — к файлам и командам."""
    if user or path in OPEN_PATHS or path.startswith(OPEN_PREFIXES):
        return True
    return path.startswith(PROXY_PATHS) and bool(token_user((qs.get("tok") or [""])[0], "proxy"))


def save_config(cfg):
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(config_text(cfg), encoding="utf-8")
    shutil.copymode(CONFIG_FILE, tmp)
    tmp.replace(CONFIG_FILE)


def apply_config(cfg):
    """Новые настройки — работающему сайту, без перезапуска (кроме web_port и utc_offset)."""
    global KEYS, KEY_LIMIT, RESERVE
    smb = any(cfg.get(k) != CFG.get(k) for k in ("server", "username", "password"))
    CFG.clear()
    CFG.update(cfg)
    KEYS, KEY_LIMIT = mdb.api_keys(cfg), cfg["daily_limit"]
    RESERVE = cfg.get("site_reserve", mdb.SITE_RESERVE)
    _quota["at"] = 0
    if smb:
        with _smb_lock:
            _smb["ok"] = False
        _sizes.clear()


def update_config(change):
    """Правка config.json из админки: файл перечитывается (его могли поправить руками), меняется, сохраняется и сразу
    применяется. movie_db.py читает config.json сам при каждом запуске."""
    with admin_lock:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        change(cfg)
        save_config(cfg)
        apply_config(cfg)


class AdminError(Exception):
    pass


def mask_key(k):
    return f"{k[:4]}…{k[-4:]}" if len(k) > 12 else "…"


def admin_settings():
    """Настройки для админки. Пароль шары и ключи API целиком не отдаются: пароль — только «задан», ключ — маской."""
    q = quota(30)
    known = q and len(q["keys"]) == len(KEYS)
    counts = {s["share"]: s.get("count") for s in _catalog.get("sources", [])}
    return {
        "user": admin_user(), "defaultPassword": not (CFG.get("admin") or {}).get("password"),
        "server": CFG["server"], "username": CFG["username"], "hasPassword": bool(CFG.get("password")),
        "sources": [{"share": s["share"], "enabled": s.get("enabled", True), "count": counts.get(s["share"])}
                    for s in CFG["sources"]],
        "exclude": CFG.get("exclude", []), "series_dirs": CFG.get("series_dirs", []),
        "keys": [{"mask": mask_key(k), **(q["keys"][i] if known else {})} for i, k in enumerate(KEYS)],
        "daily_limit": KEY_LIMIT, "site_reserve": RESERVE,
        "player": CFG.get("player") or "classic", "player_pcs": CFG.get("player_pcs") or {},
        "users": [{"name": n, "admin": bool(u.get("admin")), "own_history": bool(u.get("own_history"))}
                  for n, u in sorted(users().items(), key=lambda x: x[0].lower())],
    }


def names_list(v, what):
    """Список имён папок из формы: без пустых и повторов; путь вместо имени — ошибка."""
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise AdminError(f"{what}: нужен список имён")
    out = list(dict.fromkeys(x.strip() for x in v if x.strip()))
    if bad := [x for x in out if re.search(r"[\\/]", x) or len(x) > 120]:
        raise AdminError(f"{what}: «{bad[0]}» — нужно имя папки, без «/» и «\\»")
    return out


def admin_sources(body):
    """Сервер, учётная запись шары, источники (порядок = порядок в отчёте), исключения, папки сериалов.
    Пустой пароль — прежний."""
    server, user, pw = (str(body.get(k) or "").strip() for k in ("server", "username", "password"))
    if not re.fullmatch(r"[\w.-]{1,253}", server):
        raise AdminError("Сервер: имя или IP-адрес, например storage")
    if not user or len(user) > 128:
        raise AdminError("Нужен пользователь шары")
    src = body.get("sources")
    if not isinstance(src, list) or not src:
        raise AdminError("Нужна хотя бы одна сетевая папка")
    sources = []
    for s in src:
        share = str((s or {}).get("share") or "").strip()
        if not share or re.search(r"[\\/]", share) or len(share) > 80:
            raise AdminError(f"Сетевая папка «{share}»: нужно имя шары, например Movie")
        if share.lower() in {x["share"].lower() for x in sources}:
            raise AdminError(f"Сетевая папка «{share}» указана дважды")
        sources.append({"share": share, **({} if s.get("enabled", True) else {"enabled": False})})
    exclude = names_list(body.get("exclude", []), "Исключения")
    series_dirs = names_list(body.get("series_dirs", []), "Папки сериалов")

    def change(cfg):
        cfg.update(server=server, username=user, sources=sources, exclude=exclude, series_dirs=series_dirs)
        if pw:
            cfg["password"] = pw
    update_config(change)


def smb_error(e):
    s = str(e)
    for pattern, text in ((r"LOGON_FAILURE|0xc000006d", "неверный пользователь или пароль"),
                          (r"ACCESS_DENIED|0xc0000022", "нет доступа"),
                          (r"BAD_NETWORK_NAME|0xc00000cc|0xc0000225|No such file", "нет такой папки на сервере"),
                          (r"ACCOUNT_DISABLED|0xc0000072", "учётная запись отключена")):
        if re.search(pattern, s):
            return text
    if re.search(r"name resolution|Name or service not known|nodename nor servname|getaddrinfo", s, re.I):
        return "имя сервера не найдено — укажите IP-адрес или полное имя (в Docker короткие имена сети часто не находятся)"
    if isinstance(e, (OSError, ValueError)) and re.search(r"connect|resolve|timed out|refused|unreachable", s, re.I):
        return "сервер не отвечает"
    return s[:160]


def smb_check(body):
    """«Проверить доступ»: учётная запись из формы (пустой пароль — сохранённый) — к каждой шаре. Отдельным
    соединением: общий пул smbclient (идущие просмотры) не трогается."""
    server = str(body.get("server") or "").strip()
    user = str(body.get("username") or "").strip()
    pw = str(body.get("password") or "") or CFG.get("password", "")
    shares = [str(s).strip() for s in body.get("shares") or [] if str(s).strip()]
    if not re.fullmatch(r"[\w.-]{1,253}", server) or not user:
        raise AdminError("Нужны сервер и пользователь")
    cache = {}
    try:
        try:
            smbclient.register_session(server, username=user, password=pw, connection_cache=cache, connection_timeout=10)
        except Exception as e:  # noqa: BLE001 — любой отказ smbprotocol — текстом в админку
            return {"error": smb_error(e)}
        out = []
        for share in shares:
            try:
                n = len(smbclient.listdir(f"\\\\{server}\\{share}", username=user, password=pw, connection_cache=cache))
                out.append({"share": share, "ok": True, "n": n})
            except Exception as e:  # noqa: BLE001
                out.append({"share": share, "ok": False, "error": smb_error(e)})
        return {"shares": out}
    finally:
        try:
            smbclient.reset_connection_cache(connection_cache=cache)
        except Exception:  # noqa: BLE001
            pass


def check_key(key):
    """Новый ключ — бесплатным запросом остатка: Кинопоиск его знает?"""
    if not re.fullmatch(r"[A-Za-z0-9-]{16,64}", key):
        raise AdminError("Ключ — буквы, цифры и «-», как в личном кабинете Kinopoisk API Unofficial")
    if key in KEYS:
        raise AdminError("Такой ключ уже есть")
    try:
        _request(key, f"/api/v1/api_keys/{key}")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise AdminError("Кинопоиск не принял ключ") from None
        if e.code not in (402, 429):  # лимит ключа на сегодня кончился — ключ всё равно настоящий
            raise AdminError(f"Кинопоиск ответил ошибкой {e.code}, ключ не проверен") from None
    except (urllib.error.URLError, TimeoutError):
        raise AdminError("Кинопоиск не отвечает, ключ не проверен — попробуйте позже") from None


def admin_keys(body):
    """Ключи API: add (key), set (index, key), delete (index); limits — daily_limit и site_reserve."""
    act, i = body.get("action"), body.get("index")
    keys = list(KEYS)
    if act in ("set", "delete") and not (isinstance(i, int) and 0 <= i < len(keys)):
        raise AdminError("Нет такого ключа")
    if act in ("add", "set"):
        key = str(body.get("key") or "").strip()
        check_key(key)
        if act == "add":
            keys.append(key)
        else:
            keys[i] = key
    elif act == "delete":
        if len(keys) == 1:
            raise AdminError("Последний ключ не удалить: без ключа каталог не обновится")
        keys.pop(i)
    elif act == "limits":
        limit, reserve = body.get("daily_limit"), body.get("site_reserve")
        if not isinstance(limit, int) or not 1 <= limit <= 100000:
            raise AdminError("Лимит на ключ — целое число запросов в сутки")
        if not isinstance(reserve, int) or not 0 <= reserve < limit * len(keys):
            raise AdminError("Запас для сайта — целое число, меньше общего лимита")
        return update_config(lambda cfg: cfg.update(daily_limit=limit, site_reserve=reserve))
    else:
        raise AdminError("Неизвестное действие")

    def change(cfg):
        cfg.pop("api_key", None)  # старый вариант — один ключ
        cfg["api_keys"] = keys
    update_config(change)


def admin_password(body):
    user, old, new = (str(body.get(k) or "") for k in ("user", "old", "new"))
    if not admin_check(admin_user(), old):
        time.sleep(1)
        raise AdminError("Текущий пароль неверный")
    if not user.strip() or len(user) > 64:
        raise AdminError("Нужен логин")
    if len(new) < 4:
        raise AdminError("Новый пароль — не короче 4 символов")
    update_config(lambda cfg: cfg.update(admin={"user": user.strip(), "password": hash_password(new),
                                                "secret": secrets.token_hex(32)}))


USER_NAME = re.compile(r"[\w][\w .-]{0,39}")


def admin_users(body):
    """Учётки для входа снаружи: {action: save | delete | logout, name, password?, admin?, own_history?}. save — новая
    (нужен пароль) или правка: пароль (новый — и прежние входы недействительны), флаг admin — админка снаружи,
    own_history — отдельная история просмотра (history_files; флаг сняли — история хранится). delete — и её история."""
    act, name = body.get("action"), str(body.get("name") or "").strip()
    pw = str(body.get("password") or "")
    if not USER_NAME.fullmatch(name):
        raise AdminError("Имя — буквы, цифры, пробел, точка, дефис; до 40 символов")
    if pw and len(pw) < 8:
        raise AdminError("Пароль — не короче 8 символов: с ним входят из интернета")

    def change(cfg):
        us = cfg.setdefault("users", {})
        u = us.get(name)
        if act == "save":
            if u is None and not pw:
                raise AdminError("Для новой учётки нужен пароль")
            u = us[name] = u or {}
            if pw:
                u.update(password=hash_password(pw), secret=secrets.token_hex(32))
            for flag in ("admin", "own_history"):
                if flag in body:
                    u[flag] = bool(body[flag])
        elif u is None:
            raise AdminError("Нет такой учётки")
        elif act == "delete":
            del us[name]
        elif act == "logout":
            u["secret"] = secrets.token_hex(32)
        else:
            raise AdminError("Неизвестное действие")
    update_config(change)
    if act == "delete" and (USERS_DIR / name).is_dir():  # имя проверено USER_NAME: без «/», не с точки
        with data_lock:
            shutil.rmtree(USERS_DIR / name)
        print(f"{now_str()} учётка {name} удалена — и её отдельная история просмотра", file=sys.stderr, flush=True)


def admin_logins():
    """Журнал входов снаружи и последний удачный вход каждой учётки."""
    rows, last = load_logins(), {}
    for r in rows:
        if r.get("ok"):
            last.setdefault(r["user"], r)
    return {"rows": rows[:100], "last": last}


def admin_machine(body):
    """Своё имя компьютера: id — имя в сети или IP; пустое имя — убрать."""
    pc, name = str(body.get("id") or ""), str(body.get("name") or "").strip()[:60]
    if not pc:
        raise AdminError("Нет компьютера")
    with data_lock:
        names = machine_names()
        if name:
            names[pc] = name
        else:
            names.pop(pc, None)
        mdb.save_json(MACHINES_FILE, names)
    return names


# Встроенный плеер: текущий (<video> сам берёт поток), новый (MSE: поток читает сайт) и новый с прокси ПК (совместимое
# видео — с компьютера зрителя, если там запущен web/kinoteka-proxy.py; нет — с сервера, как у нового)
PLAYERS = ("classic", "mse", "pc")
_plog = {}  # адрес → времена записей журнала плеера за минуту (api_plog)


def player_for(pc):
    """Плеер компьютера: выбранный для него в админке, иначе общий (пока новый в разработке — текущий)."""
    p = (CFG.get("player_pcs") or {}).get(pc) or CFG.get("player") or "classic"
    return p if p in PLAYERS else "classic"


def admin_player(body):
    """Плеер по умолчанию и для отдельных компьютеров: {default, pcs: {id: плеер}}; кого нет в pcs — по умолчанию."""
    default, pcs = body.get("default"), body.get("pcs")
    if default not in PLAYERS or not isinstance(pcs, dict) or any(v not in PLAYERS for v in pcs.values()):
        raise AdminError("Неизвестный плеер")
    pcs = {str(k)[:120]: v for k, v in pcs.items() if k}
    update_config(lambda cfg: cfg.update(player=default, player_pcs=pcs))


def admin_views():
    rows, names = view_sessions(), machine_names()
    pcs = {}
    for r in reversed(rows):  # от старых к новым: последний IP и время — свежие
        p = pcs.setdefault(r["pc"], {"id": r["pc"], "n": 0})
        p.update(ip=r["ip"], last=r["start"], n=p["n"] + 1)
    for pc in names:
        pcs.setdefault(pc, {"id": pc, "n": 0})
    for p in pcs.values():
        p["name"] = names.get(p["id"], "")
    return {"rows": rows, "machines": sorted(pcs.values(), key=lambda p: p.get("last") or "", reverse=True)}


# ---------------------------------------------------------------- сжатые файлы

_gz = {}  # путь → ((mtime_ns, размер), сжатое): каталог (4 МБ) сжимается ~0,2 с — один раз на версию файла


def gzipped(path):
    """Файл, сжатый gzip, — из памяти, заново только после изменения файла. None — файла нет."""
    try:
        with open(path, "rb") as fh:  # размер и время — того же файла, что прочитан (каталог подменяется целиком)
            st = os.fstat(fh.fileno())
            sig = (st.st_mtime_ns, st.st_size)
            if (hit := _gz.get(path)) and hit[0] == sig:
                return hit[1]
            body = fh.read()
    except OSError:
        return None
    if len(body) <= 1024:
        return None
    z = gzip.compress(body, 6)
    _gz[path] = (sig, z)
    return z


def warm_gzip(path=mdb.CATALOG_FILE):
    """Сжать заранее, в фоне (при старте, после обновления каталога): первая загрузка сайта не ждёт сжатия."""
    threading.Thread(target=gzipped, args=(path,), daemon=True).start()


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "MovieDB"
    protocol_version = "HTTP/1.1"
    home = False  # запрос из домашней сети — задаёт gate в начале каждого запроса
    who = None    # снаружи — имя учётки, по которой вошли

    def log_message(self, fmt, *args):
        pass

    def log_error(self, fmt, *args):
        sys.stderr.write(f"{now_str()} {self.address_string()} {fmt % args}\n")

    # -- ответы

    def send_body(self, body, ctype, status=200, headers=None, compress=False):
        if compress and len(body) > 1024 and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, 6)
            headers = {**(headers or {}), "Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, data, status=200, headers=None):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_body(body, "application/json; charset=utf-8", status, {"Cache-Control": "no-store", **(headers or {})},
                       compress=True)

    def send_error_json(self, status, message):
        self.send_json({"error": message}, status)

    def send_file(self, path, cache="no-cache"):
        """Файл с диска; If-Modified-Since → 304. Статика — no-cache (всегда свежая), картинки — надолго."""
        try:
            st = path.stat()
        except (FileNotFoundError, NotADirectoryError):
            return self.send_error_json(404, "Не найдено")
        mtime = int(st.st_mtime)
        ims = self.headers.get("If-Modified-Since")
        if ims:
            try:
                if int(datetime.strptime(ims, "%a, %d %b %Y %H:%M:%S GMT").replace(tzinfo=timezone.utc).timestamp()) >= mtime:
                    self.send_response(304)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            except ValueError:
                pass
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        headers = {"Last-Modified": self.date_time_string(mtime), "Cache-Control": cache}
        if path.suffix in COMPRESSIBLE and "gzip" in self.headers.get("Accept-Encoding", ""):
            if body := gzipped(path):
                headers.update({"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
                return self.send_body(body, ctype, 200, headers)
        self.send_body(path.read_bytes(), ctype, 200, headers, compress=path.suffix in COMPRESSIBLE)

    def client_ip(self):
        """Адрес зрителя: через свой прокси (Caddy, trusted_proxies) — из X-Forwarded-For (последний адрес дописал сам
        прокси), иначе — адрес соединения."""
        ip = self.client_address[0]
        if (fwd := self.headers.get("X-Forwarded-For")) and in_nets(ip, TRUSTED_PROXIES):
            ip = fwd.split(",")[-1].strip()
        return ip.removeprefix("::ffff:")

    def foreign_proxy(self):
        """Запрос пришёл через прокси, которого нет в trusted_proxies: настоящий адрес зрителя неизвестен."""
        return any(self.headers.get(h) for h in PROXY_HEADERS) and not in_nets(self.client_address[0], TRUSTED_PROXIES)

    def cookie(self, name):
        c = http.cookies.SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except http.cookies.CookieError:
            return None
        return c[name].value if name in c else None

    def is_admin(self):
        """Дома — вход в админку (cookie kino_admin); снаружи — флаг admin у учётки, без пароля админки."""
        if not self.home:
            return bool(self.who and (users().get(self.who) or {}).get("admin"))
        token = self.cookie(ADMIN_COOKIE)
        return bool(token) and admin_token_ok(token)

    def admin_cookie(self, token, age=ADMIN_TTL):
        return {"Set-Cookie": f"{ADMIN_COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict"}

    def user_cookie(self, token, age=USER_TTL):
        """Вход снаружи. SameSite=Lax — ссылка на сайт из мессенджера открывается без нового входа."""
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return {"Set-Cookie": f"{USER_COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax{secure}"}

    def gate(self, path, qs):
        """Начало каждого запроса: дом или нет, кто вошёл; снаружи без входа — на страницу входа (True — пускать)."""
        self.home = is_home(self.client_ip()) and not self.foreign_proxy()
        self.who = None if self.home else token_user(self.cookie(USER_COOKIE))
        self.own = own_user(self.who)  # отдельная история просмотра учётки (флаг own_history); дома — всегда общая
        if self.home or allowed(path, qs, self.who):
            return True
        self.deny(self.command, self.path)
        return False

    def deny(self, method, uri):
        """Не вошли: страница — переход на вход (после входа — обратно), остальное — 401."""
        if method in ("GET", "HEAD") and "text/html" in (self.headers.get("Accept") or ""):
            target = "/login" + (f"?next={urllib.parse.quote(uri, safe='')}" if uri not in ("/", "/index.html") else "")
            return self.send_body(b"", "text/plain", 302, {"Location": target, "Cache-Control": "no-store"})
        self.send_json({"error": "Нужен вход"}, 401, {"X-Kino-Login": "1"})  # app.js: на страницу входа

    def auth_check(self):
        """Для Caddy (forward_auth): пускать ли внешний запрос — тот же разбор, что в gate. 204 — да, иначе ответ
        отказа (Caddy отдаёт его клиенту как есть). Адрес клиента — из X-Forwarded-For, запрос — X-Forwarded-Uri."""
        uri = self.headers.get("X-Forwarded-Uri") or "/"
        url = urllib.parse.urlsplit(uri)
        if self.home or allowed(urllib.parse.unquote(url.path), urllib.parse.parse_qs(url.query), self.who):
            return self.send_body(b"", "text/plain", 204)
        self.deny(self.headers.get("X-Forwarded-Method") or "GET", uri)

    def pc(self):
        """Компьютер зрителя: дома — имя в сети или IP (machine), снаружи — «<учётка> · снаружи»."""
        ip = self.client_ip()
        if self.home:
            return machine(ip)
        return f"{self.who} · снаружи" if self.who else ip

    def api_me(self):
        """Кто смотрит: дома — {home}; снаружи — учётка (null — не вошли) и флаг админки. Вход снаружи здесь же и
        продлевается (не чаще раза в сутки): сайт спрашивает /api/me при каждой загрузке."""
        if self.home:
            return self.send_json({"home": True})
        if not self.who:
            # Новая установка (учёток нет): страница входа объяснит, почему адрес не домашний
            ip = self.client_ip()
            setup = {} if users() else {"setup": {"ip": ip, "proxy": self.foreign_proxy(), "gateway": parse_ip(ip) in GATEWAYS}}
            return self.send_json({"home": False, "user": None, **setup})
        token, headers = self.cookie(USER_COOKIE), {}
        if token_exp(token) - time.time() < USER_TTL - 86400:
            headers = self.user_cookie(user_token(self.who))
        self.send_json({"home": False, "user": self.who, "admin": self.is_admin(), "own": bool(self.own)}, headers=headers)

    def api_login(self, body):
        name, pw, ip = str(body.get("user") or "").strip(), str(body.get("password") or ""), self.client_ip()
        if wait := login_wait(ip, name):
            return self.send_error_json(429, f"Слишком много неверных попыток — подождите {max(1, round(wait / 60))} мин")
        if not user_check(name, pw):
            login_failed(ip, name)
            log_login(name, ip, False)
            time.sleep(1)  # подбор — не быстрее раза в секунду на соединение
            return self.send_error_json(403, "Неверное имя или пароль")
        log_login(name, ip, True)
        print(f"{now_str()} вход снаружи: {name} ({ip})", file=sys.stderr, flush=True)
        self.send_json({"user": name}, headers=self.user_cookie(user_token(name)))

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return None

    # -- маршруты

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        qs = urllib.parse.parse_qs(url.query)
        try:
            if not self.gate(path, qs):
                return
            if path in ("/", "/index.html"):
                return self.send_file(WEB_DIR / "index.html")
            if path == "/login":
                return self.send_file(WEB_DIR / "login.html")
            if path == "/api/me":
                return self.api_me()
            if path == "/api/auth/check":
                return self.auth_check()
            if path.startswith("/static/"):
                return self.static(path[len("/static/"):])
            if m := re.fullmatch(r"/posters/(\d+)\.jpg", path):
                return self.send_file(mdb.POSTERS_DIR / f"{m[1]}.jpg", "max-age=2592000")
            if m := re.fullmatch(r"/photos/(\d+)\.jpg", path):
                return self.photo(m[1])
            if m := re.fullmatch(r"/full/(film|person)/(\d+)\.jpg", path):
                return self.redirect_image(original_image(m[1], m[2]), "max-age=86400")
            if path == "/api/catalog":
                if not mdb.CATALOG_FILE.exists():  # новая установка: каталог ещё не собирали — сайт покажет, с чего начать
                    return self.send_json({"films": [], "series": [], "sources": [], "persons": {}, "empty": True})
                return self.send_file(mdb.CATALOG_FILE)
            if path == "/api/history":
                return self.send_json(mdb.load_json(mdb.HISTORY_FILE, []))
            if path == "/api/marks":
                catalog_files()  # новый каталог — сначала перенос отметок со старых ключей сериалов
                names = machine_names()
                marks = mdb.load_json(history_files(self.own)[0], {})
                return self.send_json({k: mark_out(m, names) for k, m in marks.items()})
            if path == "/api/collections":
                catalog_files()  # и записей коллекций
                return self.send_json(mdb.load_json(COLLECTIONS_FILE, {}))
            if path == "/api/positions":
                catalog_files()
                positions = load_positions(history_files(self.own)[1])
                return self.send_json({k: positions_out(k, v) for k, v in positions.items()})
            if path == "/api/overrides":
                return self.send_json(load_overrides())
            if path == "/api/player":  # какой плеер у этого компьютера (выбор — в админке), как он узнан и его адрес
                pc = self.pc()          # (по нему плеер ищет прокси ПК)
                if self.home:
                    return self.send_json({"engine": player_for(pc), "pc": pc, "ip": self.client_ip(), "port": PC_PORT})
                # Снаружи адрес — чужой сети (отель): прокси — на этом же компьютере, 127.0.0.1 (Chrome спросит
                # разрешение на доступ к устройствам сети); его ffmpeg читает файлы по https с токеном (proxy_cmd)
                return self.send_json({"engine": player_for(pc), "pc": pc, "ip": "127.0.0.1", "port": PC_PORT,
                                       "tok": user_token(self.who, "proxy", PROXY_TTL) if self.who else None})
            if path == "/api/proxy/tests":
                return self.send_json(pc_tests())
            if path.startswith("/api/proxy/cmd/"):
                return self.proxy_cmd(path[len("/api/proxy/cmd/"):], qs)
            if path == "/api/admin":
                auth = self.is_admin()
                if not self.home:  # снаружи — по учётке, без отдельного входа в админку
                    return self.send_json({"auth": auth, "outside": True, **({"user": self.who} if auth else {})})
                return self.send_json({"auth": auth, **({"user": admin_user()} if auth else {})})
            if path.startswith("/api/admin/"):
                if not self.is_admin():
                    return self.send_error_json(401, "Нужен вход в админку")
                if path == "/api/admin/settings":
                    catalog_files()  # сколько файлов в источниках — по текущему каталогу
                    return self.send_json(admin_settings())
                if path == "/api/admin/views":
                    return self.send_json(admin_views())
                if path == "/api/admin/logins":
                    return self.send_json(admin_logins())
            if path == "/api/status":
                since = int((qs.get("since") or ["0"])[0])
                st = scan.state(since)
                return self.send_json({"scan": st, "quota": quota(5 if st["running"] or st["external"] else 30),
                                       "auto": autofill.status()})
            if m := re.fullmatch(r"/api/person/(\d+)", path):
                return self.api_person(int(m[1]))
            if m := re.fullmatch(r"/api/kpfilm/(\d+)", path):
                f = kp_film(int(m[1]))
                return self.send_json(f) if f else self.send_error_json(404, "На Кинопоиске нет фильма с таким id")
            if path.startswith("/stream/"):
                return self.stream(path[len("/stream/"):])
            if path.startswith("/api/probe/"):
                info = probe(path[len("/api/probe/"):], (qs.get("pl") or [None])[0])
                if not FFMPEG:
                    return self.send_error_json(501, "На сервере не установлен ffmpeg")
                return self.send_json(info) if info else self.send_error_json(404, "Файла нет в каталоге")
            if path.startswith("/transcode/"):
                return self.transcode(path[len("/transcode/"):], qs)
            if path.startswith("/api/warm/"):
                warm(path[len("/api/warm/"):])
                return self.send_json({})
            if path.startswith("/api/keyframe/"):
                k = path[len("/api/keyframe/"):]
                info = probe(k, (qs.get("pl") or [None])[0])
                if not info:
                    return self.send_error_json(404, "Файла нет в каталоге")
                try:
                    t = max(0.0, float((qs.get("t") or ["0"])[0]))
                except ValueError:
                    return self.send_error_json(400, "Неверные параметры")
                return self.send_json({"t": keyframe(k, info, t, (qs.get("v") or [""])[0] == "h264", "tc" in qs)})
            if m := re.fullmatch(r"/subs/([a-z0-9]{6,32})/(\d+)\.vtt", path):
                return self.subs(m[1], m[2], qs)
            if m := re.fullmatch(r"/api/loaded/([a-z0-9]{6,32})", path):  # докуда поток сеанса уже отдан, с от начала потока
                return self.send_json({"t": _loaded.get(_sessions.get(m[1]))})
            if m := re.fullmatch(r"/play/(.+)\.m3u", path):
                return self.playlist(m[1], qs.get("f"))
            self.send_error_json(404, "Не найдено")
        except ApiError as e:
            self.send_error_json(e.status, str(e))
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        body = self.read_json()
        if body is None:
            return self.send_error_json(400, "Неверный запрос")
        try:
            if not self.gate(path, urllib.parse.parse_qs(url.query)):
                return
            if path == "/api/login":
                return self.api_login(body)
            if path == "/api/logout":
                return self.send_json({}, headers=self.user_cookie("", 0))
            if path == "/api/scan":
                if not scan.start(report=bool(body.get("report"))):
                    return self.send_error_json(409, "Обновление уже идёт")
                return self.send_json(scan.state())
            if path == "/api/marks":
                return self.api_marks(body)
            if path.startswith("/api/admin/"):
                return self.api_admin(path[len("/api/admin/"):], body)
            if path == "/api/collections":
                return self.api_collections(body)
            if path == "/api/position":
                return self.api_position(body)
            if path == "/api/plog":
                return self.api_plog(body)
            if path == "/api/override":
                return self.api_override(body)
            if path == "/api/refresh/film":
                e = refresh_film(str(body.get("key")))
                return self.send_json(e) if e else self.send_error_json(404, "Нет данных на Кинопоиске")
            if path == "/api/refresh/person":
                pid = body.get("id")
                if not isinstance(pid, int):
                    return self.send_error_json(400, "Нет id персоны")
                p = person(pid, refresh=True)
                if not p:
                    return self.send_error_json(404, "На Кинопоиске нет такой персоны")
                return self.send_json({**p, "photo": (PHOTOS_DIR / f"{pid}.jpg").exists()})
            self.send_error_json(404, "Не найдено")
        except ApiError as e:
            self.send_error_json(e.status, str(e))

    def static(self, rel):
        p = (WEB_DIR / rel).resolve()
        if not p.is_relative_to(WEB_DIR) or not p.is_file():
            return self.send_error_json(404, "Не найдено")
        cache = "max-age=31536000, immutable" if p.suffix == ".woff2" else "no-cache"
        self.send_file(p, cache)

    def photo(self, pid):
        """Фото персоны: скачанное (для запрошенных карточек), иначе — переадресация на Кинопоиск."""
        p = PHOTOS_DIR / f"{pid}.jpg"
        if p.exists():
            return self.send_file(p, "max-age=2592000")
        self.redirect_image(f"https://st.kp.yandex.net/images/actor_iphone/iphone360_{pid}.jpg")

    def redirect_image(self, url, cache=None):
        self.send_response(302)
        self.send_header("Location", url)
        if cache:
            self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def api_person(self, pid):
        p = person(pid)
        if not p or p.get("missing"):
            return self.send_error_json(404, "На Кинопоиске нет такой персоны")
        self.send_json({**p, "photo": (PHOTOS_DIR / f"{pid}.jpg").exists()})

    def api_position(self, body):
        """Позиция просмотра: {key, file, pl, pos, dur}; pos = null — забыть (досмотрел или только начал).
        У сериала ещё cur — на какой серии остановились (series_position)."""
        key, file = body.get("key"), body.get("file")
        e = catalog_entry(key) if isinstance(key, str) else None
        files = {f"{f['src']}/{f['rel']}" for f in (e or {}).get("files", [])}
        if file not in files:
            return self.send_error_json(400, "Файла нет в каталоге")
        pos, dur = body.get("pos"), body.get("dur")
        pl = body.get("pl") if isinstance(body.get("pl"), str) else None
        now = f"{datetime.now(TZ):%Y-%m-%d %H:%M}"
        names = {file_name(x) for x in files}  # хранятся имена файлов, не пути (load_positions)
        if isinstance(pos, (int, float)) and pos > 0:  # для журнала просмотров: «смотрит сейчас»
            _beats[(self.pc(), key)] = (time.time(), round(pos),
                                                        round(dur) if isinstance(dur, (int, float)) else None)
        mine = ()
        with data_lock:
            # Учётка с отдельной историей — в свою и в общую (решение пользователя 18.11: дома видно, что она смотрит,
            # вместе с позициями); сайту — своя. Остальные — в общую.
            for own in (self.own, None) if self.own else (None,):
                path = history_files(own)[1]
                positions = load_positions(path)
                if e.get("type") == "series":
                    rec = series_position(positions.get(key), names, file_name(file), pos, dur, pl,
                                          file_name(body.get("cur")), now)
                elif isinstance(pos, (int, float)) and pos > 0:
                    rec = {"file": file_name(file), "pl": pl, "pos": round(pos, 1),
                           "dur": round(dur) if isinstance(dur, (int, float)) else None, "at": now}
                else:
                    rec = None
                if rec:
                    positions[key] = rec
                else:
                    positions.pop(key, None)
                mdb.save_json(path, positions)
                if mine == ():
                    mine = positions.get(key)
        self.send_json(positions_out(key, mine) or {})  # после data_lock: catalog_entry может перечитать каталог

    def api_admin(self, act, body):
        """Админка: вход и выход — без cookie, остальное — только после входа."""
        if act == "login":
            if not self.home:  # снаружи админка — по флагу учётки, пароль админки там не действует
                return self.send_error_json(403, "Вне домашней сети админка открывается по учётке, с которой вошли")
            if not admin_check(str(body.get("user") or ""), str(body.get("password") or "")):
                time.sleep(1)  # подбор пароля — не быстрее раза в секунду на соединение
                return self.send_error_json(403, "Неверный логин или пароль")
            return self.send_json({"auth": True, "user": admin_user()}, headers=self.admin_cookie(admin_token()))
        if act == "logout":
            return self.send_json({"auth": False}, headers=self.admin_cookie("", 0))
        if not self.is_admin():
            return self.send_error_json(401, "Нужен вход в админку")
        try:
            if act == "sources":
                admin_sources(body)
            elif act == "check":
                return self.send_json(smb_check(body))
            elif act == "keys":
                admin_keys(body)
            elif act == "password":
                admin_password(body)
                return self.send_json(admin_settings(), headers=self.admin_cookie(admin_token()))
            elif act == "machine":
                return self.send_json(admin_machine(body))
            elif act == "player":
                admin_player(body)
            elif act == "users":
                admin_users(body)
            else:
                return self.send_error_json(404, "Не найдено")
        except AdminError as e:
            return self.send_error_json(400, str(e))
        self.send_json(admin_settings())

    def api_marks(self, body):
        key = body.get("key")
        if not isinstance(key, str) or not key:
            return self.send_error_json(400, "Нет ключа фильма")
        e = catalog_entry(key)  # до data_lock: перечитывание каталога берёт его сам
        now = datetime.now(TZ)
        ip = self.client_ip()
        pc = self.pc() if "opened" in body else None  # до data_lock: имя — запросом к DNS
        # Учётка с отдельной историей — в свою и, кроме избранного и ручных сбросов (shared_mark), в общую; сайту — своя.
        plan = [(self.own, body)]
        if self.own and (shared := shared_mark(body)):
            plan.append((None, shared))
        mine = None
        with data_lock:
            for own, change in plan:
                marks_file, positions_file = history_files(own)
                marks = mdb.load_json(marks_file, {})
                m = apply_mark(marks.get(key, {}), change, e, now, pc)
                if m:
                    marks[key] = m
                else:
                    marks.pop(key, None)
                mdb.save_json(marks_file, marks)
                if change.get("state") == "none":  # «Не смотрел» вручную — забывается и где остановились
                    positions = mdb.load_json(positions_file, {})
                    if positions.pop(key, None) is not None:
                        mdb.save_json(positions_file, positions)
                if mine is None:
                    mine = m
        view = body.get("view")
        if isinstance(view, dict) and view.get("ev") in ("open", "close") and isinstance(view.get("sid"), str):
            num = lambda x: round(x) if isinstance(x, (int, float)) and x >= 0 else None  # noqa: E731
            log_view(view["ev"], key, e, ip, pc or self.pc(), sid=view["sid"][:32], ep=str(body.get("opened") or "") or None,
                     file=file_name(view.get("file")) if isinstance(view.get("file"), str) else None,
                     pos=num(view.get("pos")), dur=num(view.get("dur")))
        self.send_json(mark_out(mine))

    def api_collections(self, body):
        """Свои коллекции (решение пользователя 22.10): action create / rename (name), delete, add / remove (keys —
        ключи записей каталога, фильмы и сериалы вперемешку). Ответ — все коллекции и id (у create — новой)."""
        act, cid, name = body.get("action"), body.get("id"), body.get("name")
        name = name.strip()[:80] if isinstance(name, str) else ""
        keys = list(dict.fromkeys(k for k in body.get("keys") or [] if isinstance(k, str)))
        if act == "add":  # добавить — только то, что есть в каталоге (убрать можно и пропавшее)
            catalog_files()  # до data_lock: перечитывание каталога берёт его сам
            keys = [k for k in keys if k in _catalog.get("entries", {})]
        with data_lock:
            colls = mdb.load_json(COLLECTIONS_FILE, {})
            if act in ("create", "rename"):
                if not name:
                    return self.send_error_json(400, "Нужно название коллекции")
                if any(c["name"].casefold() == name.casefold() for i, c in colls.items() if i != cid):
                    return self.send_error_json(400, f"Коллекция «{name}» уже есть")
            if act == "create":
                cid = f"c{time.time_ns() // 1_000_000:x}"
                colls[cid] = {"name": name, "items": [], "created": f"{datetime.now(TZ):%Y-%m-%d}"}
            elif cid not in colls:
                return self.send_error_json(404, "Коллекция не найдена")
            elif act == "rename":
                colls[cid]["name"] = name
            elif act == "delete":
                del colls[cid]
            elif act == "add":
                items = colls[cid]["items"]
                items += [k for k in keys if k not in items]
            elif act == "remove":
                colls[cid]["items"] = [k for k in colls[cid]["items"] if k not in keys]
            else:
                return self.send_error_json(400, "Неизвестное действие")
            mdb.save_json(COLLECTIONS_FILE, colls)
        self.send_json({"collections": colls, "id": cid})

    def api_override(self, body):
        """Ручное исправление для файлов фильма: id Кинопоиска, "skip" или null (убрать исправление)."""
        keys, value = body.get("keys"), body.get("value")
        files = catalog_files()
        if not isinstance(keys, list) or not keys or any(k not in files for k in keys):
            return self.send_error_json(400, "Файлы не найдены в каталоге")
        if not (value is None or value == "skip" or (isinstance(value, int) and value > 0)):
            return self.send_error_json(400, "Нужен id фильма на Кинопоиске")
        with data_lock:
            ov = load_overrides()
            for k in keys:
                old = ov.get(k)
                if value is None:
                    ov.pop(k, None)
                elif isinstance(value, int) and isinstance(old, dict) and old.get("show"):
                    ov[k] = {"id": value, "show": old["show"]}  # своя строка с названиями (Гоблин) — сохраняется
                else:
                    ov[k] = value
            save_overrides(ov)
        self.send_json({k: ov.get(k) for k in keys})

    def stream(self, key):
        """Файл с сетевой папки по HTTP с поддержкой Range — для VLC и встроенного плеера. Кроме файлов каталога —
        клипы BDMV/STREAM/*.m2ts его папок Blu-ray."""
        f = catalog_file(key)
        if not f and (m := re.fullmatch(r"(.+)/BDMV/STREAM/([^/]+\.m2ts)", key, re.I)):
            disc = catalog_file(m[1])
            f = disc and disc["disc"] and {"src": disc["src"], "rel": key.split("/", 1)[1], "disc": False}
        if not f or f["disc"]:
            return self.send_error_json(404, "Файла нет в каталоге")
        path = smb_path(f["src"], f["rel"])
        size = file_size(path)
        start, end, status = 0, size - 1, 200
        if m := re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "")):
            if m[1]:
                start, end = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
            elif m[2]:
                start = max(size - int(m[2]), 0)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", VIDEO_TYPES.get(Path(f["rel"]).suffix.lower(), "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        # share_access: браузер и ffmpeg открывают один файл несколькими соединениями сразу (перемотка)
        with smbclient.open_file(path, mode="rb", share_access="r", **smb_auth()) as fh:
            fh.seek(start)
            left, n = end - start + 1, FIRST_CHUNK
            while left > 0:
                chunk = fh.read(min(n, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)
                n = min(n * 2, CHUNK)

    def transcode(self, key, qs):
        """Поток для плеера сайта: ?a=<номер звуковой дорожки>&t=<с какой секунды>. Длина заранее неизвестна —
        ответ без Content-Length, до закрытия соединения; ffmpeg останавливается, когда плеер уходит."""
        # Браузер просит продолжение с байта N (Range: bytes=N-) — прежний ответ оборвался: пауза дольше, чем Caddy ждёт
        # нечитающего клиента (write_idle), сеть, лишний поток погашен. Поток ffmpeg с середины не продолжить: он пошёл бы
        # заново, а браузер читал бы и выбрасывал N байт — гигабайты, десятки секунд, с перекодированием видео — минуты.
        # 416 браузер понимает как «файл кончился на N»: доиграет полученное, и плеер (ended раньше конца фильма)
        # перезапустит поток с этого места.
        rng = re.fullmatch(r"bytes=(\d+)-\d*", self.headers.get("Range", "").strip())
        if rng and int(rng[1]) > 0:
            return self.send_body(b"", "text/plain", 416, {"Content-Range": f"bytes */{rng[1]}"})
        info = probe(key, (qs.get("pl") or [None])[0])
        if not info or not FFMPEG:
            return self.send_error_json(404, "Файла нет в каталоге")
        try:
            audio = max(0, int((qs.get("a") or ["0"])[0]))
            start = max(0.0, float((qs.get("t") or ["0"])[0]))
        except ValueError:
            return self.send_error_json(400, "Неверные параметры")
        sid = (qs.get("sid") or [""])[0]
        sid = sid if re.fullmatch(r"[a-z0-9]{6,32}", sid) else None
        compat = (qs.get("v") or [""])[0] == "h264"
        mse = (qs.get("mse") or [""])[0] == "1"  # новый плеер: поток читает сам сайт и кладёт в MediaSource
        norm = (qs.get("norm") or [""])[0]  # "1" — нормализованный, "2" — погромче, иначе исходный
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if self.command == "HEAD":
            return
        source, tmp = transcode_input(key, info)
        prog_r, prog_w = os.pipe()
        proc = subprocess.Popen(transcode_cmd(key, info, audio, start, source, sid, compat, norm, prog_w, mse),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(prog_w,))
        os.close(prog_w)
        threading.Thread(target=read_progress, args=(prog_r, proc), daemon=True).start()
        err = []
        threading.Thread(target=lambda: err.extend(proc.stderr.read().decode(errors="replace").splitlines()[-5:]),
                         daemon=True).start()
        with _transcodes_lock:
            if sid and (old := _sessions.get(sid)) and old.poll() is None:
                old.kill()
            if sid:
                _sessions[sid] = proc
            _transcodes[proc] = time.monotonic()
            while len(_transcodes) > MAX_TRANSCODES:  # брошенные вкладки и т.п. — гасим поток, который дольше всех стоит
                idle = min(_transcodes, key=_transcodes.get)  # (пауза), а не самый старый: тот, может, сейчас смотрят
                del _transcodes[idle]
                idle.kill()
        try:
            while chunk := proc.stdout.read1(1 << 16):
                self.wfile.write(chunk)
                _transcodes[proc] = time.monotonic()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            proc.kill()
            proc.wait()
            with _transcodes_lock:
                _transcodes.pop(proc, None)
                _loaded.pop(proc, None)
                if sid and _sessions.get(sid) is proc:
                    del _sessions[sid]
            if tmp:
                Path(tmp).unlink(missing_ok=True)
            if err:
                self.log_error("ffmpeg %s: %s", key, " | ".join(err))

    def api_plog(self, body):
        """Журнал нового плеера (MSE): старты и продолжения потоков, выброс буфера браузером, подвисания — в журнал
        movie-db (journalctl -u movie-db | grep плеер), не больше 60 записей в минуту с адреса."""
        ip, now = self.client_ip(), time.monotonic()
        recent = [t for t in _plog.get(ip, []) if now - t < 60]
        if len(recent) < 60:
            recent.append(now)
            text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))[:700]
            print(f"плеер {self.pc()}: {text}", file=sys.stderr, flush=True)
        _plog[ip] = recent
        self.send_json({})

    def proxy_cmd(self, key, qs):
        """Команда ffmpeg для прокси ПК: те же параметры, что у /transcode (только совместимое видео), плюс его кодер
        (enc) и перевод HDR (pipe). Файл его ffmpeg читает с /stream — по имени, по которому прокси обратился сюда.
        Дома — по http, даже если команды прокси берёт по https (решение пользователя 31.10): на каждый старт ffmpeg
        открывает 4+ соединения, и рукопожатие TLS у каждого — +0,3 с (замер); Caddy :80 отдаёт /stream только адресам
        домашней сети. Вне дома (сайт открыт наружу 17.11) — по https и с токеном прокси (?tok= — его выдал браузеру
        /api/player, прокси передал сюда в параметрах запроса): входа по cookie у ffmpeg нет. Список concat https пускает."""
        info = probe(key, (qs.get("pl") or [None])[0])
        if not info:
            return self.send_error_json(404, "Файла нет в каталоге")
        pc = {"enc": (qs.get("enc") or [""])[0], "pipe": (qs.get("pipe") or [""])[0]}
        host = self.headers.get("Host", "")
        try:
            audio = max(0, int((qs.get("a") or ["0"])[0]))
            start = max(0.0, float((qs.get("t") or ["0"])[0]))
        except ValueError:
            return self.send_error_json(400, "Неверные параметры")
        if pc["enc"] not in PC_ENCODERS or pc["pipe"] not in PC_TONEMAP or not re.fullmatch(r"[\w.:\[\]-]{1,260}", host):
            return self.send_error_json(400, "Неверные параметры")
        sid = (qs.get("sid") or [""])[0]
        sid = sid if re.fullmatch(r"[a-z0-9]{6,32}", sid) else None
        norm = (qs.get("norm") or [""])[0]
        # вне дома — схема запроса прокси (Caddy: X-Forwarded-Proto; снаружи открыт только 443, т. е. https)
        scheme, tok = ("http", None) if self.home else (self.headers.get("X-Forwarded-Proto") or "https", (qs.get("tok") or [None])[0])
        source, concat = transcode_input(key, info, f"{scheme}://{host}", tok)
        args = transcode_cmd(key, info, audio, start, source, sid, True, norm, mse=True, pc=pc)
        v = info.get("video") or {}  # что во что — для окна «Состояние» прокси
        h = min(1080, v.get("height") or 1080) if pc_cpu(v, pc) else v.get("height")
        what = (f"{v.get('width')}×{v.get('height')} {(v.get('codec') or '').upper()}{' HDR' if v.get('hdr') else ''} → "
                f"{'H.264 ' + str(h) + 'p' if not copy_video(info, True) else 'как есть'}") if v else ""
        self.send_json({"args": args, "concat": concat, "what": what})

    def subs(self, sid, track, qs):
        """Субтитры сеанса плеера с байта ?from=N — только новое (файл растёт, пока идёт фильм)."""
        p = SUBS_DIR / sid / f"{track}.vtt"
        try:
            pos = max(0, int((qs.get("from") or ["0"])[0]))
            with open(p, "rb") as fh:
                size = fh.seek(0, os.SEEK_END)  # меньше pos — файл начат заново (новый ffmpeg сеанса)
                fh.seek(min(pos, size))
                data = fh.read()
        except (OSError, ValueError):
            return self.send_error_json(404, "Субтитров нет")
        self.send_body(data, "text/vtt; charset=utf-8", headers={"Cache-Control": "no-store", "X-Vtt-Size": str(size)})

    def playlist(self, key, only=None):
        """Плейлист .m3u со всеми частями фильма (для Blu-ray — клипы главного плейлиста) — открывается в VLC.
        only — файлы одной версии (?f=…&f=…), иначе все."""
        e = catalog_entry(key)
        keys = []
        for f in (e or {}).get("files", []):
            fk = f"{f['src']}/{f['rel']}"
            if only and fk not in only:
                continue
            if not f["disc"]:
                keys.append(fk)
            elif t := disc_title(fk):
                keys += [clip_key(fk, name) for name, _ in t["items"]]
        if not keys:
            return self.send_error_json(404, "Нет файлов для просмотра")
        one = only and len(only) == 1 and next((f for f in e["files"] if f"{f['src']}/{f['rel']}" == only[0]), None)
        log_view("vlc", key, e, self.client_ip(), self.pc(), ep=ep_code(one) if one and e.get("type") == "series" else None,
                 file=file_name(only[0]) if one else None)
        host = self.headers.get("Host") or f"{self.server.server_address[0]}:{self.server.server_address[1]}"
        title = e.get("ru") or e.get("orig") or key
        lines = ["#EXTM3U"]
        for k in keys:
            lines += [f"#EXTINF:-1,{title}", f"http://{host}/stream/" + urllib.parse.quote(k)]
        name = urllib.parse.quote(f"{title}.m3u")
        self.send_body(("\n".join(lines) + "\n").encode(), "audio/x-mpegurl; charset=utf-8",
                       headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    # В контейнере сайт — процесс 1: без своего обработчика SIGTERM он не останавливается (docker stop ждёт 10 с и убивает)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    httpd = Server(("0.0.0.0", PORT), Handler)
    threading.Thread(target=autofill.loop, daemon=True).start()
    warm_gzip()
    print(f"{now_str()} Movie DB: http://0.0.0.0:{PORT}/ (ключей API: {len(KEYS)}, запас для сайта: {RESERVE})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
