# Карта репозитория

Номера строк меняются — искать по именам: `grep -n "def api_marks" server.py`, `grep -n "^function showFilm" web/app.js`.
Разделы внутри больших файлов отмечены строками-разделителями: в Python `# ------… <название>`,
в JS `// ------… <название>` — список: `grep -n -- "-----------" server.py web/app.js movie_db.py`.

## Как всё связано

```
NAS (SMB) ──smbprotocol──► movie_db.py ──► cache/catalog.json (+ кэш ответов Kinopoisk API)
                                              │
            server.py (stdlib) ◄──────────────┘   читает каталог при каждом изменении файла (mtime)
              │  /api/* — JSON, /stream — файл с шары, /transcode — ffmpeg, /api/proxy — прокси ПК
              ▼
            web/ (index.html + app.js + style.css, без сборки) — браузер
              ▲
            data/ — то, что вводят люди (отметки, позиции, коллекции, журналы), config.json — настройки
Caddy: https; из дома — без входа, снаружи — forward_auth → /api/auth/check (учётки config.json → users)
```

## Файлы

| Файл | Что внутри | Читать перед правкой |
|---|---|---|
| `movie_db.py` | сканер: `parse_name` (разбор имён), `Scanner`, `Show` (сериалы), `Kinopoisk` (API, ключи, лимит), `score` (выбор фильма), отчёт, `build_catalog`, `main` | `docs/matching.md`, `docs/report-format.md`, `docs/kinopoisk-api.md` |
| `server.py` | сайт и API — разделы ниже | `docs/site.md` |
| `web/app.js` | весь интерфейс — разделы ниже | `docs/site.md` |
| `web/style.css` | стили; цвета и размеры — переменные в `:root` | — |
| `web/search.js` | поиск (нормализация, варианты запроса, ранжирование) | — |
| `web/index.html`, `login.html` | каркас страницы; страница входа вне дома (свои стили, открыта без входа) | `docs/site.md` → «Доступ снаружи» |
| `web/kinoteka-proxy.py`, `kinoteka-proxy-setup.txt` | прокси ПК для Windows (stdlib, трей) и его установка через PowerShell; оба отдаются без входа | `docs/site.md` → «Прокси ПК» |
| `web/kinoteka-setup.txt` | настройка Windows для кнопки «Открыть» (ссылка `kinoteka:`) | — |
| `probe.py` | длительность и язык дорожек файла (MKV/AVI/Blu-ray) | — |
| `Dockerfile`, `docker-compose.yml`, `docker/entrypoint.sh`, `.dockerignore` | Docker для чужих установок: образ (код в `/app`, данные — том `/data` через `KINOTEKA_DATA`), переменные окружения; здесь сайт без Docker | `docs/site.md` → «Запуск и адрес» |
| `overrides.json` | ручные исправления сопоставления — формат в `CLAUDE.md` | `CLAUDE.md` |
| `.claude/skills/dev-changelog/` | changelog: правила записи и сборка PDF | его `SKILL.md` |
| `presentation/` | презентация для людей (PPTX/PDF, скриншоты, генератор `build/`) | — |

## server.py по разделам

| Раздел | Главное |
|---|---|
| начало | константы путей (`ROOT` — код, `mdb.VAR_DIR` — данные и `config.json`; `DATA_DIR`, `MARKS_FILE`, `POSITIONS_FILE`, `USERS_DIR`, `CONFIG_FILE`), `load_config` (первый запуск — `first_config`; переменные окружения `ENV_NETS`, `UTC_OFFSET`/`TZ`), `config_text`, `CFG`, `PORT`, `KEYS` |
| Кинопоиск | `api_get`, `quota`, `person` (биография), Wikidata (`wd_*`), `kp_film` |
| данные сайта | `catalog_files` / `catalog_entry` (кэш каталога; при перечитывании берут `data_lock`), отметки и позиции: `history_files`, `own_user` (своя история учётки), `load_positions`, `positions_out`, `rebind_positions`, `move_aliases`, `unmark_new_episodes` |
| плеер | Blu-ray (`parse_mpls`, `disc_titles`), `probe`, ключевые кадры MKV/Blu-ray (`mkv_keyframes`, `disc_keyframes`), `transcode_cmd`, `warm` |
| обновление каталога | `ScanRunner` — запуск `movie_db.py` из сайта |
| автодогрузка | `AutoFill` — догрузка с Кинопоиска по расписанию в пределах лимита |
| SMB | чтение файлов с шары |
| журнал просмотров | `log_view`, `apply_mark` (логика отметок), `shared_mark`, компьютеры (`machines.json`) |
| админка | `hash_password`, `admin_check`, cookie `kino_admin` |
| доступ снаружи | `HOME_NETS`, `NOT_HOME`, `TRUSTED_PROXIES`, `is_home`, `Handler.client_ip` / `foreign_proxy`, учётки (`users`, `user_sig`, `user_token`, `token_user`), `OPEN_PATHS`, `allowed` (то же решение — и для Caddy через `/api/auth/check`) |
| HTTP | `Handler`: `gate` (кто пришёл, пускать ли), `do_GET` / `do_POST` — маршруты, `api_*` — обработчики POST, `send_json` / `send_body` |

Блокировки: `data_lock` (отметки, позиции, коллекции) — обычный `Lock`, вложенно не брать; `views_lock`,
`admin_lock`, `persons_lock` — свои файлы. Запись JSON — через `mdb.save_json` (атомарно, через временный файл).

## web/app.js по разделам

| Раздел | Главное |
|---|---|
| данные | загрузка `/api/catalog`, отметки, позиции, коллекции |
| форматирование | размеры, длительности, качество файла (`fileTag`), `IS_WIN`, `IS_IOS` |
| каталог | сетка и таблица, фильтры, сортировка, поиск |
| карточка фильма | `showFilm`, `showSeries` (сезоны, серии, отметки), `openPlayer` — встроенный плеер: выбор движка (`pickEngine`: classic / MSE / прокси ПК), `findPc`, дорожки, субтитры, клавиши (`onKey`), подсказки `setupHelp` |
| карточка персоны | `showPerson` |
| обновление каталога и журнал | страница `#/updates` |
| админка | `#/admin/…`: журнал просмотров, сетевые папки, ключи API, плеер, вход, доступ снаружи (учётки и флаги) |
| мастер первой настройки | `showSetup` — `#/setup/<шаг>`: пароль, сетевые папки, ключ, первое обновление; только админские запросы |
| маршруты | `route()` — разбор `location.hash`, общие обработчики клавиш и нажатий; запуск: `/api/me` (дома или снаружи, какая учётка) → `applyOutside`; каталога нет (`empty`) — в мастер |

`app.js` — ES-модуль (`import … from "./search.js"`), отдаётся как `/static/app.js`.

## Данные и настройки

| Где | Что | Можно ли трогать |
|---|---|---|
| `config.json` | все настройки, пароли, ключи API, учётки | правка — с копией; **не публиковать** |
| `cache/` | каталог и ответы API (пишет `movie_db.py`, частично сайт) | пересобирается, но ответы API = потраченный лимит — не удалять |
| `data/` | отметки, позиции, коллекции, журналы, фото персон, `users/<имя>/` — своя история учёток | **не удалять**; тесты — на копии |
| `reports/` | Markdown-отчёты и постеры | не удалять и не перезаписывать |
| `logs/` | журналы прогонов сканера | — |
| `tmp/` | резервные копии `*.bak-*`, снимки, временное | своё временное — удалять; `*.bak*` — с вопросом |
| `snapshots/` | снимки перед большими изменениями (с README и откатом) | не удалять |

## Документация

| Файл | Для кого | Что там |
|---|---|---|
| `README.md` | человек со стороны | что умеет, установка, как устроено (кратко) |
| `CLAUDE.md` | Claude | правила работы, источники, запуск, `overrides.json` |
| `NOTES.md` | Claude и пользователь | состояние, открытые вопросы, решения пользователя, история |
| `docs/site.md` | разработчик | всё о сайте: API (полная таблица), плеер, доступ снаружи, данные, причины решений |
| `docs/matching.md`, `report-format.md`, `kinopoisk-api.md` | разработчик | сканер, сопоставление, лимит |
| `changelog/CHANGELOG.md` (+ PDF) | пользователь | что изменилось — skill `dev-changelog` |
